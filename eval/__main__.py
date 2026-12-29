"""python -m eval record    ask the golden questions (slow, saved after each one, continues where it stopped)
python -m eval score     score all steps and compare with the baseline (seconds, no model)
python -m eval accept    make the current scores the new baseline"""
import argparse
import sys
from datetime import datetime

from eval.common import BASELINE, RESULTS, fingerprint, read, write

UNITS = {"share": lambda v: f"{v:.1%}", "ms": lambda v: f"{v:.0f} ms", "s": lambda v: f"{v:.1f} s"}


def build():
    from eval.application import app
    from eval.component import figures, generator, retriever
    from eval.pipeline import triad

    run = read(RESULTS / "run.json", {})
    recorded, answers = read(RESULTS / "retrieval.json", {}), read(RESULTS / "answers.json", {})
    steps, details = {}, {}
    for name, (metrics, detail) in (("1 Component: extraction", figures.score()), ("1 Component: retriever", retriever.score(recorded)),
                                    ("1 Component: generator", generator.score(answers)), ("2 Pipeline", triad.score(recorded, answers)),
                                    ("3 Application", app.score(recorded, answers, run))):
        steps[name], details[name] = metrics, detail
    return {"scored_at": datetime.now().astimezone().isoformat(timespec="seconds"), "model": run.get("model"), "recorded_with": run.get("fingerprint"),
            "steps": steps}, details


def show(card):
    lines = [f"# Evaluation scorecard", "", f"Model: {card['model']}. Report: UBL Quarterly March 2025.", ""]
    for step, metrics in card["steps"].items():
        lines += [f"## {step}", "", "| Metric | Result | Target | Status | Measured on |", "|---|---|---|---|---|"]
        for m in metrics:
            text, met = UNITS[m["unit"]], None
            if m["value"] is not None and m["target"] is not None:
                met = m["value"] >= m["target"] - 1e-9 if m["better"] == "higher" else m["value"] <= m["target"]
            lines.append(f"| {m['name']} | {'not measured' if m['value'] is None else text(m['value'])} | {'' if m['target'] is None else text(m['target'])} "
                         f"| {'' if met is None else 'met' if met else 'below target'} | {m['n']} |")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(prog="python -m eval", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["record", "score", "accept"])
    parser.add_argument("--fresh", action="store_true", help="record: ask everything again")
    parser.add_argument("--no-answers", action="store_true", help="record: skip the language model")
    args = parser.parse_args()
    if args.command == "record":
        from eval.record import record
        record(args.fresh, not args.no_answers)
    card, details = build()
    write(RESULTS / "scorecard.json", card)
    write(RESULTS / "details.json", details)
    (RESULTS / "scorecard.md").write_text(show(card), encoding="utf-8", newline="\n")
    print(show(card))
    if card["recorded_with"] != fingerprint():
        print("NOTE: the recorded answers were made with an older version of the code or questions. Run: python -m eval record --fresh")
    if args.command == "accept":
        write(BASELINE, card)
        print(f"Baseline saved: {BASELINE}")
        return 0
    from eval.regression.gate import compare
    baseline = read(BASELINE)
    if not baseline:
        print("## 4 Regression\nNo baseline yet. Run: python -m eval accept")
        return 0
    failures, warnings = compare(card, baseline)
    print("## 4 Regression")
    print(*(f"slower: {w}" for w in warnings), *(f"WORSE: {f}" for f in failures), sep="\n")
    print("FAILED" if failures else "Passed: nothing is worse than the baseline.")
    return bool(failures)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
