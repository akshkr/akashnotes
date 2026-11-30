# tests/test_ask.py: ask() end to end with a fake client: hybrid search, rerank, check each claim, abstain. No key, $0.
# Install: uv add --dev pytest · Run from the project root: uv run pytest -q
import re
from types import SimpleNamespace

import pytest

import atlas.rag as rag
from atlas.embed import hash_embed
from atlas.ingest import build_corpus
from atlas.memory_index import MemoryIndex
from atlas.rag import IDK_TEXT, answer_text, ask, normalize, run_rag
from atlas.schemas import Answer, Claim, load_issues

ANON, MAINTAINER = ("public",), ("public", "maintainers")
INVENTED = "orbit keeps every job on the moon"
REAL_SENTENCE, INVENTED_SENTENCE = "Leases expire, so the job runs again.", "Orbit keeps every job on the moon."
SOURCE = re.compile(r'<source n="\d+" doc_id="([^"]+)"[^>]*>\n(.*?)\n</source>', re.S)
ISSUE_TITLE = load_issues()[0].title          # a query most likely to surface issue chunks


def fake_usage() -> SimpleNamespace:
    return SimpleNamespace(input_tokens=3_600, output_tokens=400,
                           input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0))


def first_words(text: str, n: int = 8) -> str:
    return " ".join(normalize(text).split()[:n])                   # copied from the text: checks out


def real_and_invented(sources: list[tuple[str, str]]) -> list[Claim]:
    """The default reply: one claim quoting the first source, one it never says."""
    doc_id, text = sources[0]
    return [Claim(sentence=INVENTED_SENTENCE, doc_id=doc_id, quote=INVENTED),
            Claim(sentence=REAL_SENTENCE, doc_id=doc_id, quote=first_words(text))]


class FakeClient:
    """Stands in for OpenAI. parse() answers with claims(sources), built from the <source> blocks it was sent."""

    def __init__(self, claims=real_and_invented, *, rewrite: str = "") -> None:
        self.claims, self.rewrite = claims, rewrite
        self.parsed, self.created = [], []
        self.responses = SimpleNamespace(parse=self._parse, create=self._create)

    def sources(self, call: int = 0) -> list[tuple[str, str]]:
        """(doc_id, text) of every <source> block in that parse() call, in prompt order."""
        return SOURCE.findall(self.parsed[call]["input"][-1]["content"])

    def _parse(self, **kwargs):
        self.parsed.append(kwargs)
        claims = self.claims(self.sources(len(self.parsed) - 1))
        return SimpleNamespace(model="gpt-6-luna", status="completed", usage=fake_usage(),
                               output_parsed=Answer(claims=claims))

    def _create(self, **kwargs):
        self.created.append(kwargs)
        return SimpleNamespace(model="gpt-6-luna", status="completed", usage=fake_usage(), output_text=self.rewrite)


class SpyIndex(MemoryIndex):
    """A MemoryIndex that records every hybrid_search call."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.calls: list[dict] = []

    def hybrid_search(self, query, k=5, **kwargs):
        self.calls.append({"query": query, "k": k, **kwargs})
        return super().hybrid_search(query, k, **kwargs)


@pytest.fixture(scope="module")
def built() -> SpyIndex:
    idx = SpyIndex(hash_embed, embed_model="hash-test")
    idx.upsert(build_corpus(records={}))        # {} = label fallback, so no R1 file is needed
    return idx


@pytest.fixture
def index(built) -> SpyIndex:
    built.calls.clear()
    return built


@pytest.fixture
def reranks(monkeypatch) -> list[dict]:
    """Replace the reranker with one whose order is easy to spot: the pool's last hit jumps to the front."""
    calls: list[dict] = []

    def fake_rerank(query, hits, *, top_n=5, backend=None):
        hits = list(hits)
        calls.append({"query": query, "pool": [h.chunk.doc_id for h in hits], "top_n": top_n})
        return (hits[-1:] + hits[:-1])[:top_n]
    monkeypatch.setattr(rag, "rerank", fake_rerank)
    return calls


def use(monkeypatch, client: FakeClient) -> FakeClient:
    monkeypatch.setattr(rag, "get_client", lambda: client)
    return client


def test_hybrid_then_rerank_then_cite(monkeypatch, index, reranks):
    fake = use(monkeypatch, FakeClient())
    answer = ask("Why does my job run twice?", index=index)
    assert [c["query"] for c in index.calls] == ["Why does my job run twice?"]   # one hybrid search
    assert len(reranks) == 1 and reranks[0]["top_n"] == 6 and len(reranks[0]["pool"]) > 6
    assert fake.sources()[0][0] == reranks[0]["pool"][-1]          # the reranked order is what the model reads
    assert len(fake.parsed) == 1 and [c.sentence for c in answer.claims] == [REAL_SENTENCE]


def test_one_claim_kept_one_struck_in_the_same_answer(monkeypatch, index, reranks):
    use(monkeypatch, FakeClient())
    run = run_rag("Why does my job run twice?", index=index)
    assert [c.sentence for c in run.answer.claims] == [REAL_SENTENCE]          # the sentence the source backs
    assert [(c.sentence, c.quote) for c in run.struck] == [(INVENTED_SENTENCE, INVENTED)]
    assert answer_text(run.answer) == REAL_SENTENCE                            # the struck sentence is gone


def test_claim_citing_a_chunk_not_in_the_prompt_is_struck(monkeypatch, index, reranks):
    outside: list[Claim] = []

    def claims(sources):
        sent = {doc for doc, _ in sources}
        page = next(c for c in index.rows if c.doc_id not in sent and c.metadata["source"] == "docs")
        outside.append(Claim(sentence="A real line from a page that wasn't sent.", doc_id=page.doc_id,
                             quote=first_words(page.text)))       # a true quote: only its source is wrong
        return [*real_and_invented(sources)[1:], *outside]
    use(monkeypatch, FakeClient(claims))
    run = run_rag("Why does my job run twice?", index=index)
    assert [c.sentence for c in run.answer.claims] == [REAL_SENTENCE] and run.struck == outside


def test_every_claim_struck_means_abstain(monkeypatch, index, reranks):
    use(monkeypatch, FakeClient(lambda sources: real_and_invented(sources)[:1] * 2))   # invented, twice
    run = run_rag("Why does my job run twice?", index=index)
    assert run.answer.claims == [] and len(run.struck) == 2
    assert answer_text(run.answer) == IDK_TEXT


def test_no_claims_means_abstain(monkeypatch, index, reranks):
    use(monkeypatch, FakeClient(lambda sources: []))               # the model followed "return no claims"
    run = run_rag("How do I run Orbit workers on AWS Lambda?", index=index)
    assert (run.answer.claims, run.struck, answer_text(run.answer)) == ([], [], IDK_TEXT)


def test_groups_go_into_the_search(monkeypatch, index, reranks):
    fake = use(monkeypatch, FakeClient())
    ask(ISSUE_TITLE, index=index)                                  # anonymous by default
    ask(ISSUE_TITLE, index=index, groups=MAINTAINER)
    assert [tuple(c["groups"]) for c in index.calls] == [ANON, MAINTAINER]
    anonymous, maintainer = ({doc for doc, _ in fake.sources(i)} for i in (0, 1))
    assert not any(doc.startswith("issue-") for doc in anonymous)
    assert any(doc.startswith("issue-") for doc in maintainer)


def test_follow_up_is_rewritten_before_search(monkeypatch, index, reranks):
    fake = use(monkeypatch, FakeClient(rewrite="Orbit SQS broker duplicate job runs"))
    history = [{"role": "user", "content": "Why does my job run twice?"},
               {"role": "assistant", "content": "Leases expire, so the job runs again."}]
    run = run_rag("and on SQS?", index=index, history=history)
    assert len(fake.created) == 1 and run.query == "Orbit SQS broker duplicate job runs"
    assert index.calls[0]["query"] == run.query and run.hits and run.latency_s > 0


def test_nothing_found_skips_the_model(monkeypatch, index, reranks):
    fake = use(monkeypatch, FakeClient())
    run = run_rag("Why does my job run twice?", index=index, filters={"doc_id": "no-such-page"})
    assert (run.answer.claims, run.struck, run.hits, fake.parsed) == ([], [], [], [])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
