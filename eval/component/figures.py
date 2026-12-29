"""Extraction: are the key figures read from the report correct? Runs live, without a model."""
from eval.common import GOLDEN, golden_report, metric, number, read, share
from ubl_rag import find_figures


def score():
    report = golden_report()
    info, found, _ = find_figures(report)
    got = {(f["basis"], f["metric"], f["year"], f["month"], f["months"]): f for f in found}
    wrong, pages_wrong, total = [], [], 0
    for basis, name, page, now, before in read(GOLDEN / "figures.json")["figures"]:
        for period, printed in (("now", now), ("before", before)):
            total += 1
            flow = [(2025, 3, 3), (2024, 3, 3)]
            balance = [(2025, 3, 0), (2024, 12, 0)]
            row = next((got[basis, name, *x[period == "before"]] for x in (flow, balance) if (basis, name, *x[period == "before"]) in got), None)
            if row is None or abs(row["value"] - number(printed)) > 1e-6 * max(1, abs(row["value"])):
                wrong.append({"figure": f"{basis} {name} ({period})", "expected": printed, "got": row and row["value"]})
            elif row["page"] != page:
                pages_wrong.append({"figure": f"{basis} {name} ({period})", "expected_page": page, "got_page": row["page"]})
    return [metric("Key figures correct", share(total - len(wrong), total), 1.0, n=total),
            metric("Key figures traced to the right page", share(total - len(wrong) - len(pages_wrong), total - len(wrong)), 1.0, n=total - len(wrong))], \
        {"wrong": wrong, "wrong_page": pages_wrong}
