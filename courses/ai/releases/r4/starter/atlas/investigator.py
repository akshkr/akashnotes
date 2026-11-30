# atlas/investigator.py: R3 behind one narrow function, plus read-only DB helpers and duplicate search.
# Live = R3's investigate() (Days 61-62, not carried here); offline = FakeInvestigator · Env: ORBIT_DATA
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from functools import cache

from atlas.config import DATA_DIR, OFFLINE
from atlas.injection import IssueFacts
from atlas.llm import AgentBudget
from atlas.schemas import Citation, Diagnosis, IssueInput

DUP_THRESHOLD = 0.4  # title overlap above which an earlier issue counts as a duplicate


def db_rows(sql: str, *args: object) -> list[tuple]:  # built on Day 37: read-only connection
    with closing(sqlite3.connect(f"file:{DATA_DIR / 'issues' / 'orbit.db'}?mode=ro", uri=True)) as db:
        return db.execute(sql, args).fetchall()


def read_issue(issue_id: int) -> IssueInput:  # same shape as R3's atlas.tools.read_issue
    title, body, version, codes = db_rows(
        "SELECT title, body, orbit_version, error_codes FROM issues WHERE id = ?", issue_id)[0]
    return IssueInput(issue_id=issue_id, title=title, body=body, orbit_version=version,
                      error_codes=json.loads(codes))


@cache
def known_labels() -> frozenset[str]:
    return frozenset(name for (name,) in db_rows("SELECT name FROM labels"))


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9-]{3,}", text.lower()))


def duplicate_candidates(issue_id: int, k: int = 3) -> list[dict]:
    """Earlier issues ranked by title overlap (Jaccard). Day 27's hybrid search would find more."""
    rows = db_rows("SELECT id, title FROM issues WHERE id <= ?", issue_id)
    mine = _words(dict(rows)[issue_id])
    scored = sorted(((len(mine & _words(t)) / (len(mine | _words(t)) or 1), i, t)
                     for i, t in rows if i != issue_id), reverse=True)
    return [{"id": i, "title": t, "score": round(s, 2)} for s, i, t in scored[:k]]


class FakeInvestigator:
    """Offline stand-in for R3: cites the best keyword-matching doc and never calls a model."""

    def __call__(self, facts: IssueFacts | None, issue: IssueInput) -> Diagnosis:
        q = _words(issue.title)
        best = max(sorted((DATA_DIR / "docs").glob("*.md")), key=lambda p: len(q & _words(p.read_text())))
        quotes = [ln.strip() for ln in best.read_text().splitlines()
                  if len(ln.strip()) > 40 and not ln.lstrip().startswith(("#", "|", "`", ">", "-"))]
        similar = [c["id"] for c in duplicate_candidates(issue.issue_id) if c["score"] >= DUP_THRESHOLD]
        return Diagnosis(summary=f"Offline diagnosis for #{issue.issue_id}; start with `{best.stem}`.",
                         probable_cause="unknown (offline stand-in)",
                         next_steps=[f"Read `{best.stem}`.", "Confirm the reporter's Orbit version."],
                         doc_citations=[Citation(doc_id=best.stem, quote=quotes[0][:120])] if quotes else [],
                         similar_issue_ids=similar, needs_human=not quotes or facts is None,
                         missing_facts=[] if issue.orbit_version else ["orbit_version"])


def investigate(facts: IssueFacts | None, issue_id: int, budget: AgentBudget | None = None) -> Diagnosis:
    """The only door into R3. R3 reads the issue itself, inside its own <untrusted> wrapper."""
    if OFFLINE:
        return FakeInvestigator()(facts, read_issue(issue_id))
    try:  # R3's module (Day 61); imported lazily so offline never needs it
        import atlas.investigate as r3
    except ModuleNotFoundError as exc:
        if exc.name != "atlas.investigate":
            raise
        raise RuntimeError("live runs need R3's investigator (atlas/investigate.py, Days 61-62), which this "
                           "release doesn't carry: merge it in (see README), or set ATLAS_OFFLINE=1 to use "
                           "the fake one") from exc
    result = r3.investigate(issue_id, f"r4-investigate-{issue_id}")  # same thread = cached, $0 rerun
    if budget is not None:
        budget.add("investigator", result.cost_usd)  # R3 enforces its own token cap (AgentConfig)
    return result.diagnosis


if __name__ == "__main__":
    print(duplicate_candidates(22))
