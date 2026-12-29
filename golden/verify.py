"""Checks the golden set against the PDF's own text layer, never against the app's output.
Run from the project folder:  backend\\.venv\\Scripts\\python golden\\verify.py [report.pdf]"""
import json
import re
import sys
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent


def page_texts(path):
    with pymupdf.open(path) as pdf:
        return {str(i): re.sub(r"\s+", " ", page.get_text()) for i, page in enumerate(pdf, 1)}


def verify(pages, questions, figures):
    problems, hints = [], []
    for basis, name, page, *printed in figures["figures"]:
        if page not in figures["image_pages"]:
            problems += [f"{basis} {name}: {n} is not printed on page {page}" for n in printed if n.strip("()") not in pages[page]]
    for q in questions["questions"]:
        for fact in q["facts"]:
            for number in re.findall(r"\d[\d,.]*\d%?", fact.get("printed") or re.sub(r"\b100?\b", "", fact["calc"])):
                if number not in pages[fact["page"]]:
                    problems.append(f"{q['id']}: {number} is not printed on page {fact['page']}")
        has = {p for p, text in pages.items() if any(re.search(x, text, re.I) for x in q["proof"])}
        problems += [f"{q['id']}: page {p} does not contain the proof" for p in q["pages"] if p not in has]
        # The other half of the report (bank or group) is never searched, so only same-side pages matter.
        side = range(1, 45) if q["basis"] == "unconsolidated" else [*range(1, 7), *range(44, 83)]
        missed = sorted((p for p in has - set(q["pages"]) if int(p) in side), key=int)
        if missed:
            hints.append(f"{q['id']}: the proof is also on page {', '.join(missed)}")
    return problems, hints


if __name__ == "__main__":
    load = lambda name: json.loads((HERE / name).read_text(encoding="utf-8"))
    questions = load("questions.json")
    path = sys.argv[1] if len(sys.argv) > 1 else HERE.parent / "data" / "reports" / questions["file"]
    problems, hints = verify(page_texts(path), questions, load("figures.json"))
    print(*hints, *problems, sep="\n")
    print(f"{len(questions['questions'])} questions checked, {len(problems)} problems")
    sys.exit(bool(problems))
