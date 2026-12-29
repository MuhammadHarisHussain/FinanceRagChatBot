"""Pipeline: the user, retriever and generator together.

user -> retriever       context relevance: does the evidence hold what the question needs?
retriever -> generator  faithfulness: does the answer keep to that evidence?
generator -> user       answer relevance: does the answer give what was asked?"""
import re

from eval.common import expected, mean, metric, questions, share
from eval.component.generator import grade as grade_answer
from ubl_eval import REFUSAL, states


def needs(question, record):
    """(what the question needs, what the evidence holds)"""
    table = record["figures_table"].splitlines()
    held = [any(line.startswith(f"{f['name']} |") and states(line, expected(f), f["unit"]) for line in table) for f in question["facts"]]
    if question["kind"] == "note":
        held.append(any(h["page"] in question["pages"] for h in record["hits"]))
    return held


def grade(question, record, made):
    answer = record["answer"]
    if question["kind"] == "unanswerable":
        refused = bool(re.search(REFUSAL, answer, re.I)) and not made["invented_numbers"]
        return {"id": question["id"], "wanted": 1, "given": int(refused), "missing": [] if refused else ["a clear refusal"], "correct": refused}
    missing = [f["name"] for f in question["facts"] if not states(answer, expected(f), f["unit"])]
    missing += [p for p in question["points"] if not re.search(p, answer, re.I)]
    wanted = len(question["facts"]) + len(question["points"])
    return {"id": question["id"], "wanted": wanted, "given": wanted - len(missing), "missing": missing,
            "correct": not missing and not made["invented_numbers"] and not made["wrong_directions"] and not made["mislabelled"]}


def score(recorded, answers):
    asked = {q["id"]: q for q in questions()}
    context = [{"id": i, "complete": all(needs(q, recorded[i]))} for i, q in asked.items() if q["kind"] != "unanswerable" and i in recorded]
    made = {i: grade_answer(a) for i, a in answers.items()}
    rows = [grade(asked[i], answers[i], made[i]) for i in asked if i in answers]
    known = [r for r in rows if asked[r["id"]]["kind"] != "unanswerable"]
    unknown = [r for r in rows if asked[r["id"]]["kind"] == "unanswerable"]
    graded = [made[r["id"]] for r in known]
    return [metric("Context relevance (evidence holds the answer)", mean(c["complete"] for c in context), .95, n=len(context)),
            metric("Faithfulness (answer keeps to the evidence)", share(sum(g["supported"] for g in graded), sum(g["claims"] for g in graded)), .99, n=sum(g["claims"] for g in graded)),
            metric("Answer relevance (what was asked is given)", share(sum(r["given"] for r in known), sum(r["wanted"] for r in known)), .95, n=sum(r["wanted"] for r in known)),
            metric("Unanswerable questions refused", mean(r["correct"] for r in unknown), 1.0, n=len(unknown)),
            metric("ACCURACY: answers fully correct", mean(r["correct"] for r in rows), .9, n=len(rows))], {"context": context, "answers": rows}
