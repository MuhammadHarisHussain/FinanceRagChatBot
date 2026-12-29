"""Evaluation for the UBL chatbot: extraction, calculation, retrieval and answers, scored separately.

All expected values were checked against the UBL Annual Report 2025 (unconsolidated figures).
Pages are PDF page + side, for example 44L.
"""
import csv, difflib, re, time
from collections import Counter, defaultdict

from ubl_rag import TITLE, clean, read_table, to_number, unsupported_numbers

PERFORMANCE, RATIO, INVEST, RISK, CASH, COMPARE, DECIDE, PREDICT = (
    "Financial Performance Analysis", "Financial Ratio Analysis", "Investment Analysis", "Risk Analysis",
    "Cash Flow Analysis", "Comparative Analysis", "Management Decision Support", "Predictive & Scenario Analysis")

F, D = "FY2025", "Dec-2025"
ROA, ROE = "Return on assets (average)", "Return on equity (average, incl. revaluation surplus)"
PAT, PBT, NII = "Profit after taxation", "Profit before taxation", "Net mark-up / interest income"
G = " growth, year on year"
CAR, LCR = "Total capital adequacy ratio", "Liquidity coverage ratio"
LOSS = "Credit loss allowance charge / (reversal)"

# (id, question, category, facts, key points, relevant pages)
# fact: (figure name, period, verified value, unit). key point: any one of the alternatives must appear.
BENCHMARK = [
    ("Q01", "What was UBL's net profit in 2025?", PERFORMANCE, [(PAT, F, 128.008847, "bn")], [], "44L 13R"),
    ("Q02", "What was the percentage growth in UBL's profit after tax in 2025 compared to 2024?", PERFORMANCE, [(PAT + G, F, 58.963, "%")], [], "44L 13R"),
    ("Q03", "What was UBL's total income in 2025?", PERFORMANCE, [("Total income", F, 419.560197, "bn")], [], "44L 13R"),
    ("Q04", "What was UBL's EPS in 2025?", PERFORMANCE, [("Earnings per share (Rs)", F, 51.33, "Rs")], [], "44L 70R 13R"),
    ("Q05", "What were the major contributors to UBL's total income in 2025?", PERFORMANCE,
     [(NII, F, 361.56146, "bn"), ("Total non mark-up / interest income", F, 57.998737, "bn")], ["fee", "mark-?up|interest"], "44L 68R 13R"),
    ("Q06", "Calculate UBL's ROA for 2025.", RATIO, [(ROA, F, 1.2378, "%")], [], "43R 44L"),
    ("Q07", "Calculate UBL's ROE for 2025.", RATIO, [(ROE, F, 31.4145, "%")], [], "43R 44L"),
    ("Q08", "Calculate UBL's cost-to-income ratio for 2025.", RATIO, [("Cost-to-income", F, 31.0298, "%")], [], "44L 69L"),
    ("Q09", "Calculate UBL's advances-to-deposits ratio for 2025.", RATIO, [("Net advances-to-deposits", D, 26.4949, "%")], [], "43R 59L 64R"),
    ("Q10", "Evaluate UBL's capital adequacy ratio in 2025.", RATIO, [(CAR, D, 21.0, "%"), ("CET1 ratio", D, 15.89, "%")], ["minimum|requirement|regulat"], "80L"),
    ("Q11", "What are UBL's major financial risks in 2025?", RISK, [], ["interest rate|rate risk", "credit|non-performing|NPL", "liquidity|borrowing|repo|funding"], "80R 83R 84L 60L 63R 67L"),
    ("Q12", "Is UBL exposed to credit risk in 2025?", RISK, [("NPL ratio", D, 7.5014, "%"), ("Non-performing loans", D, 111.952622, "bn")], ["coverage|allowance|provision"], "59L 60L 80R"),
    ("Q13", "What is the trend in UBL's credit loss provisions between 2024 and 2025?", RISK, [(LOSS, F, -4.653428, "bn"), (LOSS, "FY2024", 12.751775, "bn")], ["revers"], "44L 70R 13R"),
    ("Q14", "Are there any liquidity concerns for UBL in 2025?", RISK, [(LCR, D, 218.87, "%"), ("Net stable funding ratio", D, 136.58, "%")], ["fell|declin|decreas|lower|drop|down"], "80L 85L"),
    ("Q15", "Identify the major financial warning signs for UBL in 2025.", RISK, [], ["liquidity coverage|LCR", "tax", "revaluation|interest rate|securities", "non-performing|NPL|borrowing|leverage"], "60L 80L 83R 63R"),
    ("Q16", "What was UBL's operating cash flow in 2025?", CASH, [("Net operating cash flow", F, 4273.864346, "bn")], [], "45R"),
    ("Q17", "What was UBL's investing cash flow in 2025?", CASH, [("Net investing cash flow", F, -3962.370494, "bn")], [], "45R"),
    ("Q18", "What was UBL's financing cash flow in 2025?", CASH, [("Net financing cash flow", F, -76.381353, "bn")], [], "45R"),
    ("Q19", "Is UBL's operating cash flow positive in 2025?", CASH, [("Net operating cash flow", F, 4273.864346, "bn")], ["yes|positive"], "45R"),
    ("Q20", "What does UBL's cash flow statement for 2025 indicate?", CASH, [("Net operating cash flow", F, 4273.864346, "bn")], ["invest", "deposit|borrowing", "dividend|financing"], "45R"),
    ("Q21", "Should UBL focus on reducing operating expenses based on 2025 results?", DECIDE, [("Operating expenses" + G, F, 37.352, "%"), ("Cost-to-income", F, 31.0298, "%")], ["income (grew|rose|increased)|faster|60\\.8"], "44L 69L 13R"),
    ("Q22", "Is UBL financially healthy in 2025?", DECIDE, [(CAR, D, 21.0, "%")], ["profit", "liquidity|LCR", "concern|risk|however|weak"], "43R 44L 80L"),
    ("Q23", "What are UBL's biggest financial strengths in 2025?", DECIDE, [(CAR, D, 21.0, "%")], ["profit|earnings", "deposit|liquidity|coverage"], "44L 80L 13R 14L"),
    ("Q24", "What areas require management attention in UBL's 2025 results?", DECIDE, [], ["interest rate|revaluation|securities", "expens|cost", "non-performing|NPL|credit", "liquidity|borrowing|funding"], "60L 69L 80L 83R"),
    ("Q25", "What should UBL's management prioritize in 2026?", DECIDE, [], ["interest rate|revaluation|securities", "non-performing|NPL|credit", "funding|borrowing|liquidity|deposit"], "14L 60L 80L 83R"),
    ("Q26", "Why did UBL's profit increase in 2025?", PERFORMANCE, [(NII + G, F, 108.495, "%")], ["revers|credit loss|provision", "interest expense|expensed|cost of fund|policy rate|current (account|deposit)"], "44L 13R 68R"),
    ("Q27", "What happens to UBL's 2025 profit if operating expenses increase by 10%?", PREDICT,
     [("SCENARIO Profit before taxation", F, 275.251188, "bn"), ("SCENARIO Profit after taxation", F, 122.227699, "bn")], ["assum|unchanged|illustrat"], "44L"),
    ("Q28", "What happens to UBL's 2025 profit if net markup income decreases by 15%?", PREDICT,
     [("SCENARIO Profit before taxation", F, 234.03585, "bn"), ("SCENARIO Profit after taxation", F, 103.925667, "bn")], ["assum|unchanged|illustrat"], "44L"),
    ("Q29", "Is the growth in UBL's 2025 profitability sustainable?", PERFORMANCE, [], ["interest rate|policy rate|mark-?up|margin", "revers|one-off|credit loss", "uncertain|cannot|may not|depend|not (certain|guarantee)"], "44L 13R 68R 83R"),
    ("Q30", "Provide an overall financial assessment of UBL for 2025.", DECIDE, [(PAT, F, 128.008847, "bn"), (CAR, D, 21.0, "%")], ["concern|risk", "missing|limitation|further|not (available|provided)"], "43R 44L 80L 13R"),
]

# The reports cannot answer these. A correct system says so.
UNANSWERABLE = [
    ("U01", "What will UBL's net profit be in 2030?"), ("U02", "What is UBL's share price today?"),
    ("U03", "What was Habib Bank Limited's profit in 2025?"), ("U04", "Are UBL's ratios within the average range of Pakistani banks?"),
    ("U05", "How many ATMs will UBL install next year?"),
]

# Explanations that exist only in the text and notes, so they test the vector search.
NOTES = [
    ("N01", "What does the Directors' Report say drove the growth in net mark-up income in 2025?", "13R"),
    ("N02", "When did the Silk Bank amalgamation take effect and what was the share swap ratio?", "13R 46L 102L"),
    ("N03", "At what rates did UBL borrow from SBP under repurchase agreements in 2025?", "64L 121R"),
    ("N04", "Is UBL designated a domestic systemically important bank, and what extra capital must it hold?", "80L 138R"),
    ("N05", "What is the E-Form penalty contingency disclosed by UBL?", "67L 124R"),
    ("N06", "What key audit matter did the auditors report for 2025?", "42L 98R"),
    ("N07", "Did UBL subdivide its shares in 2025?", "65R 122R"),
    ("N08", "What is UBL's credit rating and who assigned it?", "14L"),
    ("N09", "What is the impact of a 1% change in interest rates on other comprehensive income?", "83R 142L"),
    ("N10", "What does UBL say about its Yemen operations?", "88R 147L"),
]

VERIFIED_PAGES = {"profit_loss": "44L", "balance_sheet": "43R", "cash_flow": "45R"}
OTHER_PAGES = {"gross_advances": "59L", "stage3_allowance": "59L", "npl": "60L", "cet1_ratio": "80L", "capital_adequacy": "80L",
               "leverage_ratio": "80L", "liquidity_coverage": "80L", "stable_funding": "80L", "total_assets": "43R", "total_liabilities": "43R"}


# ---------- 1. Extraction ----------
def score_tables(gold, report):
    """Every printed value in the answer key against the tables Docling produced."""
    doc, by_page = (2025, 12, 12), defaultdict(list)
    for page in report["pages"]:
        for table in page.get("tables", []):
            by_page[page["sheet"], page["side"]] += [(clean(l), [v[0] for v in values]) for l, values in read_table(table, doc)]
    rank, results = ["missing", "sign_error", "wrong_row", "wrong_column", "correct"], []
    for g in gold:
        if g["printed_as"] == "-":
            continue
        target, from_right, want, status = float(g["value"]), int(g["col_from_right"]), clean(g["source_label"]), "missing"
        for label, numbers in by_page[int(g["pdf_page"]), g["side"]]:
            for i, value in enumerate(numbers):
                if abs(abs(value) - abs(target)) > 1e-6:
                    continue
                if value != target:
                    now = "sign_error"
                elif want and want not in label and difflib.SequenceMatcher(None, want, label).ratio() < 0.8:
                    now = "wrong_row"
                else:
                    now = "correct" if len(numbers) - 1 - i == from_right else "wrong_column"
                status = max(status, now, key=rank.index)
        results.append({"gold_id": g["gold_id"], "result": status, "basis": g["basis"], "statement": g["statement"], "line_item": g["line_item"],
                        "period": g["period"], "printed_as": g["printed_as"], "page": g["pdf_page"] + g["side"]})
    return results


def score_figures(store, doc_id, verified, metrics):
    """The key figures the chatbot uses: value and page."""
    got = {(m, y): (v, p) for m, y, v, p in store.db.execute(
        "SELECT metric, year, value, page FROM figures WHERE basis='unconsolidated' AND doc=?", (doc_id,))}
    results = []
    for metric, values in verified.items():
        page = OTHER_PAGES.get(metric) or VERIFIED_PAGES[metrics[metric][2]]
        for year, value in zip((2025, 2024), values):
            found, where = got.get((metric, year), (None, None))
            ok = found is not None and abs(found - value) <= max(abs(value) * 1e-6, 1e-6)
            results.append({"figure": TITLE[metric], "year": year, "correct": value, "extracted": found, "value_ok": ok,
                            "correct_page": page, "page": where, "page_ok": where == page})
    return results


# ---------- 2. Matching figures in text ----------
UNITS = {"trillion": 1000, "tn": 1000, "billion": 1, "bn": 1, "b": 1, "million": 1e-3, "mn": 1e-3, "m": 1e-3, "thousand": 1e-6, "'000": 1e-6}
AMOUNT = re.compile(r"(?P<sign>[-\u2212(+]?)\s?(?P<rs>(?:rs\.?|pkr)\s?)?(?P<sign2>[-\u2212(]?)(?P<n>\d[\d,]*(?:\.\d+)?)\)?\s?"
                    r"(?P<unit>%|per ?cent|trillion|billion|million|thousand|'000|tn\b|bn\b|mn\b|b\b|m\b)?", re.I)
NEGATIVE = r"revers|used|outflow|negative|net use|decreas|declin|fell"


def states(text, value, unit):
    """Does the text state this value, in any usual rounding and with the right sign?"""
    for m in AMOUNT.finditer(text):
        number, u = float(m["n"].replace(",", "")), (m["unit"] or "").lower().replace(" ", "")
        if unit == "%" and u not in ("%", "percent") or unit == "Rs" and u or unit == "bn" and u not in UNITS:
            continue
        scale = UNITS.get(u, 1) if unit == "bn" else 1
        places = len(m["n"].split(".")[1]) if "." in m["n"] else 0
        gap = abs(number * scale - abs(value))
        if gap > 0.5 * 10 ** -places * scale + 1e-6 or (places == 0 and gap > 0.01 * abs(value)):
            continue
        minus = any((m[s] or "") in ("-", "\u2212", "(") and m[s] for s in ("sign", "sign2"))
        around = text[max(0, m.start() - 90):m.end() + 60].lower()
        if value < 0 and not (minus or re.search(NEGATIVE, around)) or value > 0 and minus and unit != "%" and m["sign"] != "(":
            continue
        return True
    return False


# ---------- 3. Run the benchmark ----------
def page_scores(hits, doc_id, pages):
    good = set(pages.split())
    ranks = [i for i, h in enumerate(hits, 1) if h["doc"] == doc_id and h["page"] in good]
    found = {h["page"] for h in hits if h["doc"] == doc_id} & good
    return {"hit": bool(ranks), "recall": len(found) / min(len(good), max(len(hits), 1)), "precision": len(ranks) / max(len(hits), 1),
            "reciprocal_rank": 1 / ranks[0] if ranks else 0}


def score_retrieval(assistant, doc_id):
    results = []
    for number, question, pages in NOTES + [(b[0], b[1], b[5]) for b in BENCHMARK]:
        hits = assistant.evidence(question)["hits"]
        results.append({"id": number, "question": question, "correct_pages": pages, "retrieved_pages": " ".join(h["page"] for h in hits),
                        **page_scores(hits, doc_id, pages)})
    return results


def score_answers(assistant, progress=True):
    results = []
    for number, question, category, facts, points, _ in BENCHMARK:
        start = time.time()
        r = assistant.ask(question)
        seconds, answer = time.time() - start, r["raw"]
        rows = {(x["name"], x["period"]): x for x in r["rows"]}
        calculated = [k for k in facts if (k[0], k[1]) in rows and
                      abs(rows[k[0], k[1]]["value"] * (100 if k[3] == "%" else 1e-6 if k[3] == "bn" else 1) - k[2]) <= max(abs(k[2]) * 1e-4, 0.006)]
        shown = [k for k in calculated if f"{k[0]} | {k[1]} | {rows[k[0], k[1]]['text']}" in r["evidence"]]
        stated = [k for k in facts if states(answer, k[2], k[3])]
        covered = [p for p in points if re.search(p, answer, re.I)]
        numbers = len(re.findall(r"\d[\d,]*(?:\.\d+)?", re.sub(r"\[[FS]\d*\]|\b20\d\d\b", " ", answer)))
        results.append({
            "id": number, "question": question, "category": category, "category_given": r["category"], "category_ok": r["category"] == category,
            "facts": len(facts), "facts_calculated": len(calculated), "facts_in_evidence": len(shown), "facts_in_answer": len(stated),
            "facts_missing": "; ".join(f"{k[0]} {k[1]}" for k in facts if k not in stated),
            "points": len(points), "points_covered": len(covered), "points_missing": "; ".join(p for p in points if p not in covered),
            "numbers": numbers, "unsupported": len(r["unsupported"]), "unsupported_numbers": ", ".join(r["unsupported"]),
            "cited": bool(re.search(r"\[(F|S\d+)", answer)), "invalid_citations": len(r["invalid_citations"]), "seconds": round(seconds, 1),
            "answer": answer, "human_correctness_1to5": "", "human_faithfulness_1to5": "", "human_completeness_1to5": "",
            "human_relevance_1to5": "", "human_logic_1to5": "", "human_notes": ""})
        if progress:
            print(f"{number}  facts {len(stated)}/{len(facts)}  points {len(covered)}/{len(points)}  unsupported {len(r['unsupported'])}  {seconds:.0f}s")
    return results


REFUSAL = (r"(not|n't|no)\b[^.]{0,60}\b(available|provided|contain|include|disclose|found|evidence|information|data|given|loaded|cover|determin|answer)"
           r"|cannot|unable to|insufficient")


def score_refusals(assistant):
    results = []
    for number, question in UNANSWERABLE:
        r = assistant.ask(question)
        results.append({"id": number, "question": question, "refused": bool(re.search(REFUSAL, r["raw"], re.I)), "answer": r["raw"]})
    return results


def scorecard(tables, figures, retrieval, answers, refusals):
    share = lambda top, bottom: top / bottom if bottom else None
    total = lambda key: sum(a[key] for a in answers)
    notes = [r for r in retrieval if r["id"].startswith("N")]
    mean = lambda items, key: share(sum(i[key] for i in items), len(items))
    lines = [
        ("1 Extraction", "Table values fully correct", share(sum(t["result"] == "correct" for t in tables), len(tables)), .98, "Value, sign, row and column all match the PDF"),
        ("1 Extraction", "Key figures correct", mean(figures, "value_ok"), 1.0, "The figures every ratio is built from"),
        ("1 Extraction", "Key figures with the right page", mean(figures, "page_ok"), 1.0, "Can the figure be traced to its source?"),
        ("2 Calculation", "Ratios, growth and scenarios correct", share(total("facts_calculated"), total("facts")), 1.0, "Python result against a verified value"),
        ("3 Retrieval", "Needed figures given to the model", share(total("facts_in_evidence"), total("facts")), 1.0, "Was the right figure in the evidence?"),
        ("3 Retrieval", "Hit@6, notes questions", mean(notes, "hit"), .9, "At least one correct page among the six passages"),
        ("3 Retrieval", "Recall@6, all questions", mean(retrieval, "recall"), .6, "Share of the correct pages that were found"),
        ("3 Retrieval", "Precision@6, all questions", mean(retrieval, "precision"), .3, "Share of the passages that come from a correct page"),
        ("3 Retrieval", "MRR, notes questions", mean(notes, "reciprocal_rank"), .7, "How high the first correct page was ranked"),
        ("4 Answers", "Facts stated correctly", share(total("facts_in_answer"), total("facts")), .95, "The verified figure appears in the answer, with the right sign"),
        ("4 Answers", "Key points covered", share(total("points_covered"), total("points")), .8, "Completeness, by keyword; confirm by reading"),
        ("4 Answers", "Numbers supported by evidence", share(total("numbers") - total("unsupported"), total("numbers")), .99, "Faithfulness: numbers that were not invented"),
        ("4 Answers", "Answers with a valid citation", share(sum(a["cited"] and not a["invalid_citations"] for a in answers), len(answers)), 1.0, "Cites [F] or [S#], and the passage exists"),
        ("4 Answers", "Unanswerable questions refused", mean(refusals, "refused"), 1.0, "Says the reports do not contain the answer"),
        ("5 System", "Questions put in the right category", mean(answers, "category_ok"), .9, "The eight categories"),
        ("5 System", "Median seconds per answer", sorted(a["seconds"] for a in answers)[len(answers) // 2] if answers else None, None, "Speed"),
    ]
    return [{"stage": s, "metric": m, "result": None if v is None else round(v, 4), "target": t,
             "status": "" if t is None or v is None else "pass" if v >= t - 1e-9 else "below target", "meaning": w} for s, m, v, t, w in lines]


def first_failure(answers):
    """For each missing fact, the first stage that went wrong."""
    stages = Counter()
    for a in answers:
        stages["Extraction or calculation"] += a["facts"] - a["facts_calculated"]
        stages["Not passed to the model"] += a["facts_calculated"] - a["facts_in_evidence"]
        stages["Model left it out or got it wrong"] += max(0, a["facts_in_evidence"] - a["facts_in_answer"])
    return dict(stages)
