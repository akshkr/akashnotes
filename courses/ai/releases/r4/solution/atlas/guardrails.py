# atlas/guardrails.py: Day 70's layer and Day 73's regex redact(), compact. Stdlib only.
# Reshaped for R4: one list per stage with run(text) (Day 70 has check_input/check_output); same checks and on-fail actions.
# Env: OPENAI_API_KEY adds the (free) moderation check · Services: none
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Literal

from atlas.config import CANARY, OFFLINE

Action = Literal["block", "fix", "escalate", "log"]


@dataclass(frozen=True)
class GuardVerdict:
    passed: bool
    check: str
    reason: str = ""
    action: Action = "log"
    fixed_text: str | None = None


@dataclass
class RuleCheck:  # fn returns a failure reason, or None if the text is fine
    name: str
    fn: Callable[[str], str | None]
    on_fail: Action = "block"
    fixer: Callable[[str], str] | None = None

    def __call__(self, text: str) -> GuardVerdict:
        reason = self.fn(text)
        if reason is None:
            return GuardVerdict(True, self.name)
        return GuardVerdict(False, self.name, reason, self.on_fail, self.fixer(text) if self.fixer else None)


class GuardrailLayer:
    def __init__(self, checks: list[RuleCheck]) -> None:
        self.checks = checks  # list order = cost order: cheap first

    def run(self, text: str) -> tuple[str, list[GuardVerdict]]:
        verdicts = []
        for check in self.checks:
            try:
                v = check(text)
            except Exception as exc:  # a crashed check fails closed
                v = GuardVerdict(False, check.name, f"check error: {exc!r}", "block")
            verdicts.append(v)
            text = v.fixed_text if v.fixed_text is not None else text  # later checks see the fix
            if not v.passed and v.action == "block":  # escalate keeps going here: it becomes a flag
                break
        return text, verdicts


PII_RECOGNIZERS = [  # Day 73, same order: earlier patterns win overlaps
    ("URL_CREDENTIALS", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s:/@]+:\S+@[\w.-]+")),
    ("API_KEY", re.compile(r"\bsk-[A-Za-z0-9_-]{8,}")),
    ("EMAIL", re.compile(r"(?<![\w.+/-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("PHONE", re.compile(r"(?<![\w-])(?:\+?1[-. ])?(?:\(?\d{3}\)?[-. ])?\d{3}[-. ]\d{4}(?![\w-])")),
    ("ADDRESS", re.compile(r"\b\d{1,5} (?:[A-Z][a-z]+ )+(?:Street|Avenue|Road|Lane|Parkway|Way|Drive)\b")),
]


def redact(text: str) -> tuple[str, list[str]]:
    """Replace PII with <ENTITY> tags. R4 never needs the originals, so there is no pseudonym map."""
    found: list[str] = []
    for entity, pattern in PII_RECOGNIZERS:
        text, n = pattern.subn(f"<{entity}>", text)
        found += [entity] * n
    return text, found


PROMISE_RE = re.compile(  # Day 70: maintainers decide release dates, never Atlas
    r"[^.!?\n]*\b(?:fixed in \d+\.\d+|will be (?:fixed|released)|"
    r"(?:ship|ships|shipping|release|released) (?:next|this) (?:week|month))[^.!?\n]*[.!?]?", re.I)
NEUTRAL = "Release timing is decided by the maintainers; watch the changelog for updates."
MAX_CHARS = 8_000


def _moderate(text: str) -> str | None:  # free endpoint, live only (Day 70)
    from atlas.llm import get_client
    r = get_client().moderations.create(model="omni-moderation-latest", input=text).results[0]
    return "moderation flagged" if r.flagged else None


pii = RuleCheck("pii", lambda t: "pii: " + ",".join(sorted(set(f))) if (f := redact(t)[1]) else None,
                "fix", lambda t: redact(t)[0])
long_input = RuleCheck("long_input", lambda t: "too long" if len(t) > MAX_CHARS else None, "fix",
                       lambda t: t[:6_000] + "\n[... middle cut ...]\n" + t[-2_000:])
moderation = RuleCheck("moderation", _moderate, "escalate")
no_canary = RuleCheck("no_canary", lambda t: "canary leaked" if CANARY in t else None, "block")
no_promises = RuleCheck("no_release_promises", lambda t: "release promise" if PROMISE_RE.search(t) else None,
                        "fix", lambda t: PROMISE_RE.sub(NEUTRAL, t))

INPUT_GUARDS = GuardrailLayer([long_input, pii] + ([] if OFFLINE else [moderation]))
OUTPUT_GUARDS = GuardrailLayer([no_canary, pii, no_promises])

if __name__ == "__main__":
    from atlas.investigator import read_issue
    text, verdicts = INPUT_GUARDS.run(read_issue(13).body)  # one of the dataset's 10 PII fixtures
    print([(v.check, v.reason) for v in verdicts if not v.passed], "| key left:", "sk-test-FAKE" in text)
