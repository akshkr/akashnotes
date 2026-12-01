# atlas/actions.py: the ONLY module that writes. Mock tracker, audit log, scopes and apply_action().
# Install: nothing beyond pydantic · Env: ATLAS_STATE_DIR · Services: none
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from atlas.config import STATE_DIR
from atlas.schemas import ProposedAction


class MockTracker:  # built on Day 37, reshaped for R4: each write is a JSONL line carrying its idempotency key
    def __init__(self, path: str | Path = STATE_DIR / "tracker_actions.jsonl") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def actions(self) -> list[dict]:
        return [json.loads(x) for x in self.path.read_text().splitlines()] if self.path.exists() else []

    def keys(self) -> set[str]:
        return {a["key"] for a in self.actions()}

    def _write(self, **action: object) -> dict:
        with self.path.open("a") as f:
            f.write(json.dumps(action) + "\n")
        return action

    def add_labels(self, issue_id: int, labels: list[str], *, key: str) -> dict:
        return self._write(action="add_labels", issue_id=issue_id, labels=labels, key=key)

    def link_duplicate(self, issue_id: int, duplicate_of: int, *, key: str) -> dict:  # NEW in R4
        return self._write(action="link_duplicate", issue_id=issue_id, duplicate_of=duplicate_of, key=key)

    def post_comment(self, issue_id: int, body: str, *, key: str) -> dict:
        return self._write(action="post_comment", issue_id=issue_id, body=body, key=key)


NEVER_LOG = {"token", "authorization", "api_key", "password", "secret"}


class AuditLog:  # built on Day 55: append-only JSON Lines, one line per decision; secrets never written
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, **event: object) -> None:
        clean = {k: "[REDACTED]" if k.lower() in NEVER_LOG else v for k, v in event.items()}
        line = {"ts": datetime.now(UTC).isoformat(timespec="seconds"), **clean}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, default=str) + "\n")

    def entries(self) -> list[dict]:
        return [json.loads(x) for x in self.path.read_text().splitlines()] if self.path.exists() else []


ROLE_SCOPES = {"investigator": frozenset({"atlas:read", "atlas:ask"}),  # Day 74's matrix
               "triager": frozenset({"atlas:read", "tracker:label"}),
               "responder": frozenset({"atlas:read", "atlas:ask", "tracker:comment"})}
KIND_SCOPE = {"add_labels": ("triager", "tracker:label"), "link_duplicate": ("triager", "tracker:label"),
              "post_comment": ("responder", "tracker:comment")}


def apply_action(action: ProposedAction, *, approved_by: str,
                 tracker: MockTracker, audit: AuditLog,
                 expected_issue: int | None = None) -> dict:
    """Approve, then act exactly once. Check the role's scope and the
    approver, allow one issue per approval and one write per idempotency
    key, and write one audit line on every exit."""
    # TODO: Approve, then act exactly once. Build one record for the audit log (key, kind, issue_id,
    #       principal, approved_by, args_sha) and log every exit. Deny when the role lacks the scope or
    #       nobody approved ("denied:scope_or_approver"), or the action is for another issue
    #       ("denied:other_issue"). If the key is already in tracker.keys(), return "duplicate".
    #       Otherwise call the tracker method named by action.kind with key=, audit "ok", return "applied".
    raise NotImplementedError("starter: write apply_action()")
