# tests/test_ui.py: the Gradio chat callback, driven offline with a fake ask() (and once through the real
# ask() with a fake client). No key, no browser, $0.
# Install: uv add --dev pytest · Run from the project root: uv run pytest -q
from collections import deque
from types import SimpleNamespace

import pytest

import atlas.rag as rag
from atlas.embed import hash_embed
from atlas.memory_index import MemoryIndex
from atlas.rag import IDK_TEXT
from atlas.schemas import Answer, Claim, DocChunk
from atlas.ui import app

PUBLIC_INDEX = object()                         # respond() must pass the app's index through untouched
CITED = Answer(claims=[Claim(sentence="A job runs twice when its lease expires before it finishes.",
                             doc_id="leases-and-heartbeats", quote="the lease expires"),
                       Claim(sentence="Raise lease_seconds for long jobs.", doc_id="faq",
                             quote="raise lease_seconds")])
HISTORY = [{"role": "user", "content": [{"type": "text", "text": "Why does my job run twice?"}]},   # Gradio 6:
           {"role": "assistant", "content": [{"type": "text", "text": "Leases expire."}]}]       # parts lists


@pytest.fixture
def fake_ask(monkeypatch):
    """Swap ask() for a stub that records its arguments and returns `fake.answer`."""
    def fake(question, *, index, groups=("public",), history=None, **kwargs):
        fake.calls.append({"question": question, "index": index, "groups": tuple(groups), "history": history})
        return fake.answer
    fake.calls, fake.answer = [], CITED
    monkeypatch.setattr(app, "ask", fake)
    monkeypatch.setattr(app, "INDEX", PUBLIC_INDEX)
    monkeypatch.setattr(app, "_recent", deque())          # a fresh rate-limit window per test
    return fake


def respond_ok(message, history, fake):
    """Call respond() and check it asked over the public index, as an anonymous user."""
    out = app.respond(message, history)
    call = fake.calls[-1]
    assert (call["question"], call["index"], call["groups"]) == (message, PUBLIC_INDEX, ("public",))
    return out


def test_respond_numbers_each_sentence_and_its_source(fake_ask):
    out = respond_ok("and on SQS?", HISTORY, fake_ask)
    assert out.startswith("A job runs twice when its lease expires before it finishes. [1] "
                          "Raise lease_seconds for long jobs. [2]\n\n**Sources**\n")
    assert '1. `leases-and-heartbeats`: "the lease expires"' in out
    assert '2. `faq`: "raise lease_seconds"' in out


def test_respond_flattens_gradio_history(fake_ask):
    respond_ok("and on SQS?", HISTORY, fake_ask)
    assert fake_ask.calls[0]["history"] == [{"role": "user", "content": "Why does my job run twice?"},
                                            {"role": "assistant", "content": "Leases expire."}]


def test_abstention_has_no_sources(fake_ask):
    fake_ask.answer = Answer(claims=[])                   # every claim struck, or none made
    assert respond_ok("How do I run Orbit workers on AWS Lambda?", [], fake_ask) == IDK_TEXT


KEPT = Claim(sentence="A job runs again when its lease expires.", doc_id="leases-and-heartbeats",
             quote="when the lease expires")
STRUCK = Claim(sentence="Orbit waits 10 seconds between attempts.", doc_id="scheduling-delays",
               quote="Orbit waits 10 seconds between attempts")
PAGES = {"leases-and-heartbeats": "A worker holds a lease on each job. The job runs again when the lease expires.",
         "scheduling-delays": "When an attempt fails, Orbit puts the job back on the queue with a delay."}


def test_respond_shows_only_the_kept_sentences(monkeypatch):
    """The real ask(): a two-page public index and a fake model whose second claim the pages don't back."""
    index = MemoryIndex(hash_embed, embed_model="hash-test")
    index.upsert([DocChunk(id=f"{d}#0", doc_id=d, section=d, applies_to="all", text=t,
                           metadata={"source": "docs", "allowed_groups": ["public"]}) for d, t in PAGES.items()])
    usage = SimpleNamespace(input_tokens=500, output_tokens=100,
                            input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0))
    reply = SimpleNamespace(model="gpt-6-luna", status="completed", usage=usage,
                            output_parsed=Answer(claims=[KEPT, STRUCK]))
    monkeypatch.setattr(rag, "get_client", lambda: SimpleNamespace(responses=SimpleNamespace(parse=lambda **_: reply)))
    monkeypatch.setattr(rag, "rerank", lambda query, hits, *, top_n=5, backend=None: list(hits)[:top_n])
    monkeypatch.setattr(app, "INDEX", index)
    monkeypatch.setattr(app, "_recent", deque())
    out = app.respond("Why does my job run twice?", [])
    assert out == f'{KEPT.sentence} [1]\n\n**Sources**\n1. `leases-and-heartbeats`: "when the lease expires"'
    assert STRUCK.sentence not in out and "scheduling-delays" not in out


@pytest.mark.parametrize("message", ["", "   ", "x" * (app.MAX_CHARS + 1)])
def test_guard_refuses_before_ask(fake_ask, message):
    assert f"under {app.MAX_CHARS} characters" in app.respond(message, [])
    assert fake_ask.calls == []


def test_budget_and_rate_limit_stop_spending(fake_ask, monkeypatch):
    for _ in range(app.PER_MINUTE):
        app.respond("Why does my job run twice?", [])
    assert "busy" in app.respond("One more?", []) and len(fake_ask.calls) == app.PER_MINUTE
    monkeypatch.setattr(app, "BUDGET_USD", 0.0)
    assert "budget" in app.respond("Why does my job run twice?", [])
    assert len(fake_ask.calls) == app.PER_MINUTE


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
