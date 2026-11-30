# tests/test_acl.py: NEW. Proves permission-filtered retrieval offline: hashed vectors, BM25, no key, $0.
# Install: uv add --dev pytest · Run from the project root: uv run pytest -q
import json

import pytest

from atlas.embed import hash_embed
from atlas.index import where_clause
from atlas.ingest import build_corpus, issue_to_document
from atlas.memory_index import MemoryIndex, export_snapshot
from atlas.rag import check_claims
from atlas.schemas import Claim, DocChunk, Hit, IssueRecord, load_issues

ANON, MAINTAINER = ("public",), ("public", "maintainers")
ISSUES = load_issues()
PROBES = [i.title for i in ISSUES[:20]]     # issue titles: the queries most likely to surface issues


@pytest.fixture(scope="module")
def index() -> MemoryIndex:
    idx = MemoryIndex(hash_embed, embed_model="hash-test")
    idx.upsert(build_corpus(records={}))     # {} = label fallback, so CI needs no R1 file
    return idx


@pytest.mark.parametrize("probe", PROBES)
def test_anonymous_never_sees_issue_chunks(index, probe):
    hits = index.hybrid_search(probe, k=10, groups=ANON)
    assert hits and all("public" in h.chunk.metadata["allowed_groups"] for h in hits)


def test_maintainer_does_see_issues(index):
    hits = index.hybrid_search(PROBES[0], k=10, groups=MAINTAINER)
    assert any(h.chunk.metadata["source"] == "issue" for h in hits)


def test_public_snapshot_holds_docs_only(index, tmp_path):
    n = export_snapshot(index, tmp_path / "snap", groups=ANON)
    snap = MemoryIndex.load_snapshot(tmp_path / "snap", embed_fn=hash_embed, embed_model="hash-test")
    assert n == snap.count() > 0
    assert {c.metadata["source"] for c in snap.rows} == {"docs"}
    assert all(h.chunk.metadata["source"] == "docs" for h in snap.hybrid_search(PROBES[0], k=10, groups=MAINTAINER))


def test_snapshot_keeps_what_its_groups_may_read(index, tmp_path):
    n = export_snapshot(index, tmp_path / "all", groups=MAINTAINER)    # local evals only; never deploy it
    manifest = json.loads((tmp_path / "all" / "manifest.json").read_text(encoding="utf-8"))
    assert n == index.count() and manifest["groups"] == list(MAINTAINER)


def test_array_filter_is_contains_any(index):
    sql, params = where_clause({"applies_to": "3.x", "error_codes": ["ORB-1101"]}, ANON)
    assert "error_codes && %(f1)s::text[]" in sql and params["f1"] == ["ORB-1101"]
    hits = index.keyword_search("lease worker job", k=10, groups=MAINTAINER, filters={"error_codes": ["ORB-1101"]})
    assert hits and all("ORB-1101" in h.chunk.metadata["error_codes"] for h in hits)


def test_issue_to_document_prefers_the_r1_record():
    record = IssueRecord(type="bug", components=["cli"], severity="S3", orbit_version="2.8.0",
                         python_version="3.11.9", error_codes=[],
                         summary="On 2.8.0 the --concurrency flag is ignored when ORBIT_CONCURRENCY is set.")
    doc = issue_to_document(ISSUES[0], record)
    assert (doc.source, doc.metadata["applies_to"], doc.metadata["components"]) == ("issue", "2.x", ["cli"])
    assert record.summary in doc.metadata["header"]
    assert issue_to_document(ISSUES[0]).metadata["r1"] is False    # no record: labels instead


def test_check_claims_keeps_exact_quotes_and_strikes_the_rest(index):
    hit = index.keyword_search("lease_seconds heartbeat_seconds", k=1)[0]
    real = " ".join(hit.chunk.text.split()[2:10])
    claims = [Claim(sentence="kept", doc_id=hit.chunk.doc_id, quote=real),
              Claim(sentence="case and spacing", doc_id=hit.chunk.doc_id, quote=f"  {real.upper()} "),
              Claim(sentence="invented", doc_id=hit.chunk.doc_id, quote="leases never expire"),
              Claim(sentence="wrong page", doc_id="no-such-page", quote=real),
              Claim(sentence="empty quote", doc_id=hit.chunk.doc_id, quote="  ")]
    kept, struck = check_claims(claims, [hit])
    assert [c.sentence for c in kept] == ["kept", "case and spacing"]
    assert [c.sentence for c in struck] == ["invented", "wrong page", "empty quote"]


def test_check_claims_ignores_curly_quotes():
    chunk = DocChunk(id="faq#0", doc_id="faq", section="FAQ", applies_to="3.x",
                     text="Run `orbit doctor` if a job \"never starts\".")
    curly = Claim(sentence="s", doc_id="faq", quote="if a job \u201cnever starts\u201d")
    assert check_claims([curly], [Hit(chunk, 1.0)]) == ([curly], [])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
