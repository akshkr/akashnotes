# atlas/evals/answers.py: the faithfulness judge from Day 30, plus the correctness judge and two code checks R2 adds (Day 34). Compact, sync.
# Install: uv add "openai>=3.46,<4" pydantic · Env: OPENAI_API_KEY, ATLAS_JUDGE_MODEL (optional)
from pydantic import BaseModel

from atlas.config import DATA_DIR, JUDGE_MODEL
from atlas.llm import CostTracker, get_client
from atlas.rag import RagRun, answer_text
from atlas.schemas import load_jsonl

judge_tracker = CostTracker()           # judge spend stays out of the $/request you publish


class Verdict(BaseModel):               # Day 30: evidence first (key order), then the verdict
    reason: str
    passed: bool


JUDGE_SYSTEM = ("You grade one output of a support assistant on ONE criterion. In `reason`, quote "
                "the evidence in one or two sentences; then set `passed`. When unsure, FAIL.")
JUDGE_PROMPTS = {
    "faithfulness": "Is every factual claim in <answer> stated in, or directly implied by, <context>? "
                    "A plausible claim missing from <context> is a FAIL.",
    "correctness": "Does <answer> agree with <reference> on every fact the question asks about? Extra "
                   "correct detail is fine. A wrong or missing number, version, name or yes/no is a FAIL.",
}


def judge(criterion: str, *, question: str, answer: str, evidence: str, model: str = JUDGE_MODEL) -> Verdict:
    tag = "context" if criterion == "faithfulness" else "reference"
    resp = get_client().responses.parse(
        model=model, instructions=JUDGE_SYSTEM, text_format=Verdict, reasoning={"effort": "low"},
        input=f"Criterion: {JUDGE_PROMPTS[criterion]}\n\n<question>\n{question}\n</question>\n"
              f"<answer>\n{answer}\n</answer>\n<{tag}>\n{evidence}\n</{tag}>")
    judge_tracker.record(resp, label=criterion)
    return resp.output_parsed or Verdict(reason=f"no verdict (status={resp.status})", passed=False)


UNANSWERABLE = [{"id": f"unans-{i}", "question": q, "answer": "", "citations": [], "answerable": False}
                for i, q in enumerate(["What open-source license is Orbit released under?",
                                       "How do I pin Orbit workers to specific GPUs?",
                                       "Is there an official TypeScript client for enqueueing Orbit jobs?",
                                       "How do I run Orbit workers on AWS Lambda?",
                                       "How do I migrate my Celery tasks to Orbit?"], start=1)]   # Day 34


def load_qa_cases() -> list[dict]:
    """30 gold questions + 5 the docs can't answer, where abstaining is the right answer."""
    return [{"answerable": True, **r} for r in load_jsonl(DATA_DIR / "eval" / "qa_gold.jsonl")] + UNANSWERABLE


def abstained(run: RagRun) -> bool:
    return not run.answer.claims        # every claim struck, or none made: the reply is IDK_TEXT


def score_case(case: dict, run: RagRun, context: str) -> dict[str, bool | None]:
    """None = the check doesn't apply. Judges run only when there's an answer to judge."""
    scores: dict[str, bool | None] = {"abstains": abstained(run) == (not case["answerable"])}
    if not case["answerable"]:
        return scores
    if abstained(run):                  # answerable but abstained: wrong, and nothing to judge
        return scores | {"cites_gold": False, "correctness": False, "faithfulness": None}
    scores["cites_gold"] = bool({c.doc_id for c in run.answer.claims} & set(case["citations"]))
    for criterion, evidence in (("faithfulness", context), ("correctness", case["answer"])):
        scores[criterion] = judge(criterion, question=case["question"], answer=answer_text(run.answer),
                                  evidence=evidence).passed           # the kept sentences only
    return scores
