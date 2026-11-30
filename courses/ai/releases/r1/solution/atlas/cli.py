# atlas/cli.py: NEW. From the project root:
#   uv run python -m atlas.cli extract issues|docs · eval dev|heldout [--sample N] [--gate 0.6] · report
import argparse
import asyncio
from pathlib import Path

from atlas.evals.runner import EvalReport, evaluate, gate
from atlas.pipeline import RunSummary, run_pipeline
from atlas.prompts.registry import LOCK, PROMPTS_DIR, seed, verify_lock
from atlas.report import build_report
from atlas.schemas import load_jsonl

OUT = Path("out")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="atlas", description="Atlas R1: issues and docs -> typed records")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("extract").add_argument("source", choices=["issues", "docs"])
    ev = sub.add_parser("eval")
    ev.add_argument("split", choices=["dev", "heldout"])
    ev.add_argument("--sample", type=int)
    ev.add_argument("--gate", type=float, metavar="PASS_RATE")
    sub.add_parser("report")
    args = p.parse_args(argv)
    seed()                                       # writes prompt files only if missing
    if (PROMPTS_DIR / LOCK).exists() and (problems := verify_lock()):
        print("prompt lock problems:", problems)  # a published prompt was edited in place (Day 21)
        return 1
    if args.cmd == "extract":
        run = asyncio.run(run_pipeline(args.source, out_dir=OUT))
        print(run.line())
        run.save(OUT / f"run_{args.source}.json")
    elif args.cmd == "eval":
        report = asyncio.run(evaluate(args.split, sample=args.sample))
        report.save(OUT / "eval" / f"{args.split}.json")
        print(f"{args.split}: pass rate {report.pass_rate:.0%} on {len(report.results)}", report.field_accuracy)
        return gate(report, threshold=args.gate) if args.gate is not None else 0
    elif args.cmd == "report":
        docs = OUT / "run_docs.json"
        text = build_report(RunSummary.load(OUT / "run_issues.json"), EvalReport.load(OUT / "eval/dev.json"),
                            EvalReport.load(OUT / "eval/heldout.json"),
                            docs=RunSummary.load(docs) if docs.exists() else None,
                            rows={r["id"]: r for r in load_jsonl(OUT / "issue_records.jsonl")})
        (OUT / "RELEASE.md").write_text(text, encoding="utf-8")
        print(text)
    else:
        p.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
