"""Generator: is each written answer faithful, grounded in the source it cites, and cited at all?

These are fixed rules, not a second language model. They check numbers, their period, item and unit, and stated directions
(rose, fell). They cannot judge other reasoning, so read a sample of answers as well."""
import re

from eval.common import metric, questions, share
from checks import CITE, DOWN, NAMES, UP, sentences, small_numbers, sources, wrong_labels
from ubl_eval import REFUSAL
from ubl_rag import unsupported_numbers


def movements(evidence):
    """Figure name -> +1 or -1, from the two newest comparable values in the figures table."""
    table = evidence.partition("FIGURES [F]")[2].partition("YEAR-ON-YEAR SIGNALS")[0]
    values = {}
    for line in table.splitlines():
        parts = [p.strip() for p in line.split(" | ")]
        if len(parts) >= 3 and (m := re.search(r"-?[\d,]+(?:\.\d+)?", parts[2])):
            values.setdefault((parts[0], parts[1].startswith("3M")), []).append(float(m[0].replace(",", "")))
    return {name: 1 if v[-1] > v[-2] else -1 for (name, _), v in values.items() if len(v) >= 2 and v[-1] != v[-2]}


def directions(answer, evidence):
    """Clauses that name one figure and one direction: [(clause, is it true)]."""
    moved, found = movements(evidence), []
    for clause in re.split(r"[;,\n]|(?<!\d)\.\s|\b(?:and|but|while|whereas|despite|although|partly offset by|offset by)\b", CITE.sub("", answer)):
        left, names = clause.lower(), []
        for name, pattern in NAMES:
            if re.search(pattern, left):
                names.append(name)
                left = re.sub(pattern, " ", left)
        up, down = bool(re.search(UP, left)), bool(re.search(DOWN, left))
        if len(names) == 1 and up != down and names[0] in moved:
            found.append((clause.strip(), (1 if up else -1) == moved[names[0]]))
    return found


def grade(record):
    answer, evidence, given = record["answer"], record["evidence"], sources(record["evidence"])
    numbers = lambda text: re.findall(r"\d[\d,]*(?:\.\d+)?", re.sub(r"\[[^\]]*\]|\b(?:19|20)\d\d\b", " ", text))
    known = evidence + " " + record["question"]
    invented = unsupported_numbers(answer, known) + small_numbers(answer, known)
    mislabelled = [w["text"] for w in wrong_labels(record["question"], answer, evidence)]
    stated = directions(answer, evidence)
    claims, supported = len(numbers(answer)) + len(stated), 0
    supported = claims - len(invented) - len(mislabelled) - sum(not ok for _, ok in stated)
    checked = grounded = cited = factual = 0
    ungrounded = []
    for sentence in sentences(answer):
        marks = re.findall(r"\b(F|S\d+)\b", " ".join(CITE.findall(sentence)))
        valid = [m for m in marks if m in given]
        if not re.search(REFUSAL, sentence, re.I):
            factual += 1
            cited += bool(valid) and len(valid) == len(marks)
        if valid and numbers(sentence):
            checked += 1
            missing = unsupported_numbers(sentence, " ".join(given[m] for m in valid))
            grounded += not missing
            if missing:
                ungrounded.append({"sentence": sentence, "not_in_cited_source": missing})
    return {"id": record["id"], "claims": claims, "supported": max(supported, 0), "invented_numbers": invented, "mislabelled": mislabelled,
            "wrong_directions": [c for c, ok in stated if not ok], "checked": checked, "grounded": grounded, "ungrounded": ungrounded,
            "factual": factual, "cited": cited}


def score(answers):
    rows = [grade(answers[q["id"]]) for q in questions() if q["kind"] != "unanswerable" and q["id"] in answers]
    total = lambda key: sum(r[key] for r in rows)
    return [metric("Faithfulness (numbers and directions supported)", share(total("supported"), total("claims")), .99, n=total("claims")),
            metric("Grounding (numbers found in the cited source)", share(total("grounded"), total("checked")), .95, n=total("checked")),
            metric("Citation (statements with a valid citation)", share(total("cited"), total("factual")), .9, n=total("factual"))], rows
