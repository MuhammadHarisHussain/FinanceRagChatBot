"""Retriever: recall and precision of the six passages, against the pages that hold the answer."""
from eval.common import mean, metric, questions

FULL = 6  # passages the app gives the model


def grade(question, hits):
    good, pages = set(question["pages"]), [h["page"] for h in hits]
    ranks = [i for i, page in enumerate(pages, 1) if page in good]
    return {"id": question["id"], "correct_pages": " ".join(question["pages"]), "retrieved_pages": " ".join(pages), "hit": bool(ranks),
            "recall": len(good & set(pages)) / min(len(good), FULL), "precision": len(ranks) / max(len(pages), 1),
            "reciprocal_rank": 1 / ranks[0] if ranks else 0}


def score(recorded):
    rows = [grade(q, recorded[q["id"]]["hits"]) for q in questions() if q["pages"] and q["id"] in recorded]
    notes = [r for r in rows if r["id"].startswith("N")]
    n = len(rows)
    return [metric("Recall@6", mean(r["recall"] for r in rows), .8, n=n),
            metric("Precision@6", mean(r["precision"] for r in rows), .3, n=n),
            metric("Hit@6 (a correct page was found)", mean(r["hit"] for r in rows), .9, n=n),
            metric("Hit@6, text questions only", mean(r["hit"] for r in notes), .9, n=len(notes)),
            metric("Mean reciprocal rank", mean(r["reciprocal_rank"] for r in rows), .7, n=n)], rows
