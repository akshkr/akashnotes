# scripts/build_index.py: NEW. Docs (public) + issues (maintainers, R1 metadata) -> the index, then
# a public-only snapshot for the demo. Run: uv run python -m scripts.build_index [--backend memory]
# Env: OPENAI_API_KEY, DATABASE_URL (pg), ATLAS_R1_RECORDS · ≈ $0.01 the first time, ~$0 after (cache)
import argparse
from pathlib import Path

from atlas.config import EMBED_MODEL, SNAPSHOT_DIR
from atlas.embed import meter
from atlas.ingest import build_corpus, load_r1_records
from atlas.memory_index import MemoryIndex, export_snapshot


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=["pg", "memory"], default="pg")
    backend = parser.parse_args().backend
    records = load_r1_records()
    chunks = build_corpus(records=records)
    n_docs = sum(c.metadata["source"] == "docs" for c in chunks)
    print(f"chunks: {n_docs} docs + {len(chunks) - n_docs} issue · R1 records attached: {len(records)}")
    if backend == "pg":
        from atlas.index import Index, connect          # Postgres only when asked for
        index = Index(connect())
        index.create()
    else:
        index = MemoryIndex()
    index.upsert(chunks)
    print(f"indexed {index.count()} chunks · ${meter.usd:.4f} ({meter.tokens:,} new tokens, {EMBED_MODEL})")
    print(f"snapshot: {export_snapshot(index, SNAPSHOT_DIR, groups=('public',))} public chunks -> {SNAPSHOT_DIR}")
    if backend == "memory":                             # local evals need issues too; never deploy this
        export_snapshot(index, Path("snapshots/all"), groups=("public", "maintainers"))


if __name__ == "__main__":
    main()
