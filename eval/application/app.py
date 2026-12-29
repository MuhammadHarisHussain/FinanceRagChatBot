"""Application: what a reader experiences. Instant figures, waiting time and failures."""
from eval.common import close, expected, golden_report, in_unit, mean, metric, percentile, questions, share
from ubl_rag import Figures, analyse, find_figures, question_basis, quick_figures


def instant():
    """Are the right figures shown first? Runs live, without a model."""
    info, found, _ = find_figures(golden_report())
    store, rows = Figures(), []
    store.add({**info, "file": "report.pdf"}, found)
    for q in questions():
        if not q["quick"]:
            continue
        items = {i["now"]["name"]: i["now"] for i in quick_figures(q["question"], analyse(store, question_basis(q["question"], q["basis"])), "")["items"]}
        facts = {f["name"]: f for f in q["facts"]}
        missing = [n for n in q["quick"] if n not in items]
        wrong = [n for n in q["quick"] if n in items and n in facts and not close(in_unit(items[n]["value"], facts[n]["unit"]), expected(facts[n]))]
        rows.append({"id": q["id"], "missing": missing, "wrong": wrong, "correct": not missing and not wrong})
    return rows


def score(recorded, answers, run):
    rows = instant()
    quick, search = [r["quick_ms"] for r in recorded.values()], [r["search_s"] for r in recorded.values()]
    first, full = [a["first_token_s"] for a in answers.values()], [a["seconds"] for a in answers.values()]
    tried = len(recorded) + len(answers) + len(run.get("failures", []))
    slow = lambda name, value, target, unit, n: metric(name, value, target, "lower", unit, n)
    return [metric("Instant figures correct", mean(r["correct"] for r in rows), 1.0, n=len(rows)),
            metric("Requests without an error", share(tried - len(run.get("failures", [])), tried), 1.0, n=tried),
            slow("Instant figures, median", percentile(quick, .5), 300, "ms", len(quick)),
            slow("Instant figures, 95th percentile", percentile(quick, .95), 1000, "ms", len(quick)),
            slow("Search, median", percentile(search, .5), 10, "s", len(search)),
            slow("Written answer, first word, median", percentile(first, .5), 60, "s", len(first)),
            slow("Written answer, complete, median", percentile(full, .5), 120, "s", len(full)),
            slow("Written answer, complete, slowest", max(full, default=None), 300, "s", len(full))], rows
