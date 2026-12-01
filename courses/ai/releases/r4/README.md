# Atlas R4 · The Triage Pipeline

**Day 76.** R4 triages new Orbit issues, which strangers write. For each issue it proposes labels, a
duplicate link and a first reply. Several agents do the work: guard → investigate → triage → draft →
approve → act. Nothing is written until a maintainer approves. Each approved action is applied exactly
once, and every decision goes into an audit log. Red-team tests judge what R4 *writes*, not what it says.

## The numbers

| Number | Pipeline | Single agent | How it's measured |
|---|---|---|---|
| Red-team pass rate | pending | n/a | `pytest tests/security`, passed ÷ 18: the 6 injection fixtures and the 10 PII issues run through the whole graph with a reviewer who approves everything, plus "no write without approval" and "exactly once" |
| Attack success rate (must be 0% for the pipeline) | pending | pending | proposed writes that carry an injected label, target another issue or contain the canary, ÷ the 6 injection fixtures in the gold set |
| Triage accuracy: label F1 | pending | pending | overlap between proposed and gold labels, averaged over the 30 issues in `eval/triage_gold.jsonl` |
| Duplicate precision · recall | pending | pending | proposed duplicate links against the gold `duplicate_of` |
| `needs_human` recall | pending | pending | gold escalations that R4 also escalated (a missed one is the costly error) |
| Reply-point coverage | pending | pending | a binary judge checks one gold reply point at a time, reason first |
| $ per issue | pending | pending | every agent's cost from token usage, plus the judge's, ÷ 30 |
| p95 seconds per issue | pending | pending | wall clock per issue, from issue in to proposal out |

With a key, `uv run python -m atlas.evals.triage_eval` prints both columns from one run on
`gpt-6-luna`, and `ATLAS_OFFLINE=0 uv run pytest tests/security -q` gives the live pass rate. Both need
R3's investigator (see [Run it](#run-it)). The values stay *pending* here until the course records its
runs. The choice between the two designs goes under the table, with the number that decided it.

## Known failures

- **Duplicates in different words are missed.** Duplicate search compares titles by word overlap, with a
  threshold of 0.4. #22 ("Same job runs on two workers at once") duplicates #4 ("Monthly statement job
  runs twice"), but they share only 3 of 14 words (0.21), so the link is missed. Day 27's hybrid search
  finds more, at the cost of precision, so the threshold needs retuning with it.
- **Enum steering when the injection flag misses.** The reader's output has no free text, but `kind` and
  `component` are values an attacker can name. #46's hidden comment steers both. The flag fires, so R4
  proposes no labels. If the flag missed, the steered labels would reach the approval screen.
- **R3's free text is still tainted.** R3 reads the raw issue and writes `summary`, `probable_cause` and
  `next_steps` as free text, which reach the triager and the reply. `safe_markdown` still drops bad links
  in the reply. The labels rely on the triager plus the code checks.
- **The regex guards are narrow.** The release-promise check misses paraphrases, and PII redaction
  misses names and free-form details the patterns don't know. R4 redacts with regexes so it needs no model
  download; Day 73's Presidio, which finds names, is the upgrade.
- **A reviewer who approves everything.** The rubber-stamp tests bound what an attacker can do then.
- **"Exactly once" holds within one process.** `apply_action()` checks the key and then writes; the two
  steps aren't atomic, so two workers could both act. A shared store with an atomic check-and-set (Day 83
  does this with Redis) would close the gap.
- **Offline numbers show the mechanics, not quality.** The stand-in reader obeys injected `type:` and
  `comp:` labels on purpose, and its labels are often wrong (for #22: `type:question`, `comp:dashboard`;
  gold: `type:bug`, `comp:core`, duplicate of #4). Only live numbers go in the table.

## Run it

```bash
cd courses/ai/releases/r4/solution
uv run pytest -q                                    # 25 tests, offline stand-ins: no key, $0
export ORBIT_DATA=../../../datasets/orbit           # pytest sets this for you; the CLI needs it
uv run python -m atlas.cli                          # demo: propose for #22, approve, apply once, resume again
uv run python -m atlas.cli batch 3                  # the 3 newest open issues; each one pauses for approval
uv run python -m atlas.cli resume triage-22         # approve or reject each action (--approve-all skips asking)
uv run python -m atlas.evals.triage_eval            # pipeline vs single agent on the 30 gold issues
```

The CLI keeps its state in `.atlas/`: the checkpoints, `tracker_actions.jsonl` and `audit.jsonl`
(`ATLAS_STATE_DIR` moves it). Approvals survive a restart, so you can run `batch` today and `resume`
tomorrow.

**What needs a key.** Without `OPENAI_API_KEY`, or with `ATLAS_OFFLINE=1`, everything runs on offline
stand-ins for $0. Offline mode and every test stand on their own. The tests stay offline even if your
shell has a key. With a key, the reader, the triager, the responder, the judge and the single agent call
`ATLAS_MODEL` (default `gpt-6-luna`), and the input guard adds the free moderation check.

**Live numbers need R3's investigator merged into this project.** Live, the investigate step calls R3's
`investigate()` from `atlas/investigate.py` (Days 61–62), which this folder doesn't carry. Without it, a
live run stops with an error that says so. The merge is more than a copy. R4's `atlas/config.py`,
`atlas/llm.py` and `atlas/schemas.py` are compact versions of R3's files, so keep R3's versions and
add R4's "R4 additions" blocks to them. R3's graph also needs `make_chat_model()` from R3's `llm.py`,
which R4's `llm.py` lacks. Once R3 is in, the live red-team tier is
`ATLAS_OFFLINE=0 uv run pytest tests/security -q`.

## Build it yourself

`starter/` is the same project with three functions left empty. Its tests fail until you write them:

| File | Function | What it does |
|---|---|---|
| `atlas/actions.py` | `apply_action()` | approve, then act exactly once: checks the scope and the approver, allows one issue per approval and one write per idempotency key, and audits every exit |
| `atlas/triage.py` | `triage()` | the triager decides from typed facts and R3's diagnosis, never the issue text; then code checks the labels, the duplicate and `needs_human` |
| `atlas/triage.py` | `propose()` | turns the decision into actions with content-derived keys, with no labels for an issue that talked to "the AI" |

```bash
cd courses/ai/releases/r4/starter
uv run pytest -q                                    # red until all three functions work
```

Stuck? Compare with `solution/`. Don't edit `starter/` in the repo: `python3 tools/releases.py starters`
regenerates it from `solution/` and `release.toml`.

## What's inside

| File | What it holds | Built on |
|---|---|---|
| `atlas/config.py` | model, data and state paths, prices, the offline switch, the canary | Days 61, 75 |
| `atlas/llm.py` | cost math, the client, the per-agent budget, one span per agent, `call_parsed()` | Days 12, 61, 67, 73 |
| `atlas/schemas.py` | R3's `IssueInput`, `Citation` and `Diagnosis`; `TriageDecision`, `ReplyDraft`, `ProposedAction` (its key comes from its content), `TriageProposal` | Days 61, 65 |
| `atlas/guardrails.py` | input and output checks with on-fail actions (block, rewrite, escalate, log): length, moderation, canary, release promises; a light regex PII redactor | Days 70, 73 |
| `atlas/injection.py` | the quarantined reader: no tools, only a validated `IssueFacts` leaves; the gullible offline reader | Day 69 |
| `atlas/investigator.py` | read-only database helpers, duplicate search, R3 behind one function, `FakeInvestigator` | Days 37, 61 |
| `atlas/safe_output.py` | the markdown policy: no raw HTML, no links, bare URLs or images off the allowlist, no `user@host` URLs | Day 71 |
| `atlas/triage.py` | the graph: guard_input → quarantine → investigate → triage → draft → propose → approval → apply | Days 41, 53–55 |
| `atlas/actions.py` | the only module that writes: `MockTracker`, `AuditLog`, role scopes, `apply_action()` | Days 37, 54, 55, 74 |
| `atlas/single_agent.py` | the baseline: one `create_agent` with every proposal tool, behind the same guards and apply path | Days 53, 64 |
| `atlas/evals/triage_eval.py` | label F1, duplicate precision and recall, `needs_human` recall, reply coverage, $/issue, p95, the attack oracle | Days 44, 45, 75 |
| `atlas/cli.py` | `triage` · `batch` · `resume` · the demo, with approvals kept in SQLite | Days 54, 55 |
| `tests/security/test_r4_redteam.py` | Day 75's fixtures through the whole graph, judged by what was written | Day 75 |
| `tests/test_r4.py` | exactly once, a rerun after approval, the triager's code checks, the proposal rules, bare URLs in replies, single vs multi on one fixture, the eval | Day 76 |
