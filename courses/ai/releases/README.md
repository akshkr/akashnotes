# Atlas releases

The five releases of **Atlas**, the assistant learners build for Orbit's maintainers. Each capstone lesson
shows the architecture, one key block and the numbers, and links here for the full code.

| Release | Days | What it is |
|---|---|---|
| [R1 · The Extractor](r1/README.md) | 22 | Orbit's issues and docs → typed, checked records, with a budget and an eval gate |
| [R2 · Ask](r2/README.md) | 34 | a cited RAG assistant with a UI, measured before and after each retrieval fix |
| [R3 · The Issue Investigator](r3/README.md) | 61–62 | a LangGraph agent that diagnoses new issues; durable, approved, gated by trajectory evals |
| [R4 · The Triage Pipeline](r4/README.md) | 76 | several agents triage untrusted issues, and act only after approval, exactly once |
| [R5 · Launch](r5/README.md) | 89–90 | R2–R4 behind one API, with auth, quotas, caching, resilience, a load test and SLOs |

**Each release folder** holds:
- `solution/`: the complete project and its tests. They run offline with fake clients: no key, $0.
- `starter/`: the same project with 2–3 key functions left empty. Its tests fail until you write them.
- `README.md`: the release's numbers, how to run it, the starter's functions, and a map of the files.

Each folder stands on its own, so you can start at any release. Where a release uses an earlier one, it
carries the compact version it needs. Two exceptions, both for live runs only: R4's investigate step calls
R3's agent, and R5's `reference` backend calls R2–R4's modules. Their tests and offline modes stand alone;
each README says what a live run needs.

```bash
cd courses/ai/releases/r1/starter
uv run pytest -q          # red: write the empty functions until it's green
```

## For maintainers
- **Edit only `solution/` and `release.toml`.** `starter/` is generated:
  `python3 tools/releases.py starters` rewrites it.
- **Check every release:** `python3 tools/releases.py check`. Every solution test must pass. Every starter
  test must fail, and only with `NotImplementedError`. The starter must match what `starters` would write.
- Pins in each `pyproject.toml` are the versions the course verified (`../REFERENCE.md`, `../docs/facts_pack/`). Bump them together, then rerun the check.
- The numbers stay *pending* until the course records real runs.
