"""Scores the whole system against the UBL Annual Report 2025. Close the app first, then run: python evaluate.py"""
import csv
import json
import sys
import time

import pandas as pd

import settings
from service import Service
from ubl_eval import first_failure, score_answers, score_figures, score_refusals, score_retrieval, score_tables, scorecard
from ubl_rag import METRICS

service = Service()
service.start()
print("Loading reports and models ...")
while not service.reports or any(r["state"] not in ("ready", "error") for r in service.reports.values()):
    if not service.reports:
        sys.exit("Add the UBL Annual Report 2025 in the app first.")
    time.sleep(1)
report = next((r for r in service.reports.values() if r["state"] == "ready" and (r["info"]["year"], r["info"]["months"]) == (2025, 12)), None)
if not report:
    sys.exit("The UBL Annual Report 2025 is not ready. The correct answers were checked against that report.")

folder, name, assistant = settings.ROOT / "backend" / "evaluation", report["info"]["id"], service.assistant()
with open(folder / "answer_key.csv", encoding="utf-8-sig") as file:
    tables = score_tables(list(csv.DictReader(file)), report["data"])
figures = score_figures(service.store, name, json.loads((folder / "verified_figures.json").read_text()), METRICS)
retrieval = score_retrieval(assistant, name)
print(f"Asking {service.model} 35 questions ...")
answers = score_answers(assistant)
refusals = score_refusals(assistant)
card = scorecard(tables, figures, retrieval, answers, refusals)
print(pd.DataFrame(card)[["stage", "metric", "result", "target", "status"]].to_string(index=False))
print("Where missing facts were lost:", first_failure(answers))
with pd.ExcelWriter(settings.DATA / "evaluation.xlsx") as book:
    for sheet, data in (("Scorecard", card), ("Answers", answers), ("Refusals", refusals), ("Retrieval", retrieval), ("Key figures", figures), ("Table values", tables)):
        pd.DataFrame(data).to_excel(book, sheet_name=sheet, index=False)
print("Saved:", settings.DATA / "evaluation.xlsx")
