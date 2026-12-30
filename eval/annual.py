"""The 100 golden questions on the annual reports 2022 to 2025 (golden/annual_questions.json).

python -m eval.annual verify    check every expected answer against the report PDFs (no model)
python -m eval.annual ask       put the questions to the running app (slow, saved after each one, continues where it stopped)
python -m eval.annual score     score the saved answers (seconds, no model)"""
import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import datetime

from eval.common import GOLDEN, RESULTS, ROOT, expected, mean, read, share, write
from ubl_eval import REFUSAL, states

QUESTIONS, ANSWERS = GOLDEN / "annual_questions.json", RESULTS / "annual_answers.json"
# The PDF's own text is scrambled on these pages, so their numbers were read from an image of the page.
READ_BY_EYE = {"2025 46L", "2022 13R", "2022 14L"}
UNANSWERABLE = "cannot be answered"
PAUSES = (310, 310, 600)  # seconds before asking again when Google is busy; the app leaves a busy model alone for 300


def questions():
    return read(QUESTIONS)["questions"]


def versions(fact):
    """The expected value, and other printed or equivalent values that are also right (such as a figure restated a year later)."""
    return [fact, *fact.get("also", [])]


def grade(question, answer, checks):
    """What is missing from an answer, and what in it is wrong. `checks` are the app's own checks of the answer against its evidence."""
    missing, wrong = [], [f"number not in the evidence: {n}" for n in checks["unsupported_numbers"]]
    wrong += [w["text"] for w in checks["warnings"] if w["kind"] != "citation"]
    if question["category"] == UNANSWERABLE:
        missing += [] if re.search(REFUSAL, answer, re.I) else ["a clear refusal"]
    else:
        missing += [f"{f['name']} = {expected(f):,.2f} {f['unit']}" for f in question["facts"]
                    if not any(states(answer, expected(v), v["unit"]) for v in versions(f))]
        missing += [f"a mention of: {p}" for p in question["points"] if not re.search(p, answer, re.I)]
    return {"missing": missing, "wrong": wrong, "correct": not missing and not wrong}


# ---------- check the golden answers themselves ----------
def page_text(pdf, page):
    """The text of half a PDF page, such as 44L, as the reader sees it."""
    import pymupdf
    sheet = pdf[int(page.rstrip("LR")) - 1]
    box = pymupdf.Rect(sheet.rect)
    middle = box.x0 + box.width / 2
    box = pymupdf.Rect(box.x0, box.y0, middle, box.y1) if page.endswith("L") else pymupdf.Rect(middle, box.y0, box.x1, box.y1)
    return re.sub(r"\s+", " ", sheet.get_text(clip=box))


def printed_numbers(fact):
    """The numbers of a fact that must be printed in the report. Others, such as the 10% of a what-if, are assumptions."""
    return [fact["printed"].strip("()")] if "printed" in fact else re.findall(r"\d{1,3}(?:,\d{3})+|\d+\.\d{3,}", fact["calc"])


def problems(text_of):
    """Problems in the golden set. `text_of(page)` gives the printed text of a page such as '2025 44L'."""
    found = []
    for q in questions():
        if not grade(q, q["answer"], {"unsupported_numbers": [], "warnings": []})["correct"]:
            found.append(f"{q['id']}: the expected answer does not pass its own test")
        for fact in q["facts"]:
            for version in versions(fact):
                pages = version["page"] if isinstance(version["page"], list) else [version["page"]]
                if READ_BY_EYE & set(pages):
                    continue
                text = " ".join(text_of(p) for p in pages)
                found += [f"{q['id']}: {n} is not printed on {', '.join(pages)}" for n in printed_numbers(version) if n not in text]
        if q["category"] == "text and notes":
            text = " ".join(text_of(p) for p in q["pages"] if p not in READ_BY_EYE)
            found += [f"{q['id']}: its pages do not say: {p}" for p in q["points"] if not re.search(p, text, re.I)]
    return found


def verify():
    import pymupdf
    files = read(QUESTIONS)["files"]
    folder = ROOT / "data" / "reports"
    absent = [name for name in files.values() if not (folder / name).exists()]
    if absent:
        raise SystemExit(f"These reports are not in data/reports: {', '.join(absent)}")
    pdfs, texts = {year: pymupdf.open(folder / name) for year, name in files.items()}, {}

    def text_of(page):
        year, half = page.split()
        if page not in texts:
            texts[page] = page_text(pdfs[year], half)
        return texts[page]

    found = problems(text_of)
    print(*found, sep="\n")
    print(f"{len(questions())} questions checked against {len(pdfs)} reports, {len(found)} problems")
    return bool(found)


# ---------- ask the app ----------
def version():
    """Which code gave an answer."""
    run = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return run("rev-parse", "--short", "HEAD") + ("+changes" if run("status", "--porcelain", "backend") else "")


def post(url, body):
    request = urllib.request.Request(f"{url}/api/ask", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=1800) as reply:
        for line in reply:
            message = json.loads(line)
            if "error" in message:
                raise RuntimeError(message["error"])
            if "answer" in message:
                return message["answer"]
    raise RuntimeError("the app sent no answer")


def ask(url, only=(), limit=None, fresh=False, any_model=False):
    needed = read(QUESTIONS)["reports"]
    with urllib.request.urlopen(f"{url}/api/reports", timeout=30) as reply:
        loaded = [r["name"] for r in json.load(reply) if r["state"] == "ready"]
    if sorted(loaded) != sorted(needed):
        raise SystemExit(f"The expected answers need exactly these reports: {', '.join(needed)}. Ready now: {', '.join(loaded) or 'none'}")
    answers, code = read(ANSWERS, {}), version()
    todo = [q for q in questions() if (not only or q["id"] in only) and (fresh or q["id"] not in answers)][:limit]
    for i, q in enumerate(todo, 1):
        try:
            for wait in (*PAUSES, None):
                started = time.monotonic()
                got = post(url, {"question": q["question"], "history": q.get("history", []), "fresh": True})
                if any_model or not got["online_problem"] or wait is None:
                    break
                print(f"{q['id']}: {got['online_problem']}. Trying again in {wait // 60} minutes.", flush=True)
                time.sleep(wait)
        except (OSError, RuntimeError) as error:
            print(f"{i}/{len(todo)} {q['id']} FAILED: {error}", flush=True)
            continue
        if got["online_problem"] and not any_model:
            print(f"Stopped at {q['id']}: the online model did not answer ({got['online_problem']}). Run this again later: it continues here.", flush=True)
            return
        answers[q["id"]] = {"question": q["question"], "understood": got.get("understood", ""), "answer": got["answer"], "basis": got["basis"], "checks": got["checks"],
                            "passages": [f"{re.search(r'20\d\d', p['report'])[0]} {p['page']}" for p in got["passages"]],
                            "written_by": got["written_by"], "seconds": round(time.monotonic() - started, 1), "code": code}
        write(ANSWERS, answers)
        result = grade(q, got["answer"], got["checks"])
        print(f"{i}/{len(todo)} {q['id']} {'ok' if result['correct'] else 'WRONG ' + '; '.join(result['missing'] + result['wrong'])} ({answers[q['id']]['seconds']}s)", flush=True)


# ---------- score ----------
def score(answers):
    rows = []
    for q in questions():
        if q["id"] in answers:
            a = answers[q["id"]]
            rows.append({"id": q["id"], "category": q["category"], "level": q["level"], "question": q["question"], "expected": q["answer"], "answer": a["answer"],
                         **grade(q, a["answer"], a["checks"]), "seconds": a["seconds"], "written_by": a["written_by"],
                         "page_found": bool(set(q["pages"]) & set(a["passages"])) if q["pages"] else None})
    return rows


def show(rows, answers):
    total = len(questions())
    right = sum(r["correct"] for r in rows)
    given = [r for r in rows if r["category"] != UNANSWERABLE]
    percent = lambda v: "not measured" if v is None else f"{v:.1%}"
    texts = [r["page_found"] for r in rows if r["category"] == "text and notes"]
    lines = ["# 100 golden questions on the annual reports 2022 to 2025", "",
             f"Answered: {len(rows)} of {total}. Written by: {', '.join(sorted({r['written_by'] for r in rows})) or 'nobody yet'}. "
             f"Code: {', '.join(sorted({answers[r['id']]['code'] for r in rows})) or '-'}.", "",
             f"**Fully correct: {right} of {len(rows)} ({percent(share(right, len(rows)))})**", "",
             "| Measure | Result |", "|---|---|",
             f"| Everything asked for is given | {percent(mean(not r['missing'] for r in given))} of {len(given)} |",
             f"| No unsupported number, wrong label or wrong direction | {percent(mean(not r['wrong'] for r in rows))} of {len(rows)} |",
             f"| A correct page was found, text questions | {percent(mean(texts))} of {len(texts)} |",
             f"| Average time per answer | {mean(r['seconds'] for r in rows) or 0:.0f} s |", ""]
    for name in ("category", "level"):
        groups = defaultdict(list)
        for r in rows:
            groups[r[name]].append(r["correct"])
        lines += [f"| {name.capitalize()} | Correct | Share |", "|---|---|---|", *(f"| {k} | {sum(v)} of {len(v)} | {percent(mean(v))} |" for k, v in groups.items()), ""]
    failed = [r for r in rows if not r["correct"]]
    lines += ["## Answers that failed", ""] if failed else []
    for r in failed:
        lines += [f"**{r['id']} {r['question']}**", "", f"- Expected: {r['expected']}", *(f"- Missing: {m}" for m in r["missing"]), *(f"- Wrong: {w}" for w in r["wrong"]), ""]
    return "\n".join(lines).rstrip() + "\n"


def main():
    parser = argparse.ArgumentParser(prog="python -m eval.annual", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["verify", "ask", "score"])
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="ask: address of the running app")
    parser.add_argument("--only", nargs="+", default=[], metavar="ID", help="ask: only these questions, such as A01 G05")
    parser.add_argument("--limit", type=int, help="ask: at most this many questions")
    parser.add_argument("--fresh", action="store_true", help="ask: ask again even if there is a saved answer")
    parser.add_argument("--any-model", action="store_true", help="ask: also accept answers from the model on this computer")
    args = parser.parse_args()
    if args.command == "verify":
        return verify()
    if args.command == "ask":
        ask(args.url.rstrip("/"), args.only, args.limit, args.fresh, args.any_model)
    answers = read(ANSWERS, {})
    rows = score(answers)
    card = show(rows, answers)
    write(RESULTS / "annual_details.json", {"scored_at": datetime.now().astimezone().isoformat(timespec="seconds"), "questions": rows})
    (RESULTS / "annual_scorecard.md").write_text(card, encoding="utf-8", newline="\n")
    print(card)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
