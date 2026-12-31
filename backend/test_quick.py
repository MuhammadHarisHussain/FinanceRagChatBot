"""Tests for instant figures and saved answers. No language model or report is needed.
Run in the backend folder:  .venv\\Scripts\\python -m unittest test_quick"""
import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import settings

settings.GEMINI_API_KEY = ""  # tests never use the real key

FOLDER = tempfile.TemporaryDirectory()
DATA = Path(FOLDER.name)
settings.REPORTS, settings.CACHE, settings.INDEX, settings.ANSWERS = DATA / "reports", DATA / "cache", DATA / "index", DATA / "answers.json"

import pymupdf  # noqa: E402
import requests  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from service import Cancelled, Service  # noqa: E402
from checks import small_numbers, warnings  # noqa: E402
from ubl_rag import (Assistant, Figures, OnlineError, gemini, KeywordIndex, advances_note, analyse, asked_period, differences, extract, figures_table, follows_up, small_talk, keywords,  # noqa: E402
                     newest_reports, period_reports, quick_figures, read_table, relevant_rows, report_key, scenario, standalone, straighten, subject, tidy, unsupported_numbers)


def figure(metric, year, month, months, value, doc="Annual Dec-2025", basis="unconsolidated"):
    return {"metric": metric, "basis": basis, "year": year, "month": month, "months": months, "value": value,
            "label": metric, "doc": doc, "file": "report.pdf", "page": "9"}


INFO = {"id": "Annual Dec-2025", "file": "report.pdf", "year": 2025, "month": 12, "months": 12}
FIGURES = [figure(m, y, 12, 12, v) for m, now, before in (
    ("profit_after_tax", 120e6, 80e6), ("profit_before_tax", 240e6, 160e6), ("taxation", 120e6, 80e6),
    ("total_income", 400e6, 300e6), ("net_interest_income", 300e6, 200e6), ("operating_expenses", 100e6, 90e6))
    for y, v in ((2025, now), (2024, before))]
FIGURES += [figure("profit_after_tax", 2025, 3, 3, 30e6), figure("deposits", 2025, 3, 0, 9e9), figure("deposits", 2024, 12, 0, 8e9),
            figure("capital_adequacy", 2025, 12, 0, .21), figure("capital_adequacy", 2024, 12, 0, .20)]


class FakeRetriever:
    def search(self, *_, **__):
        return [{"text": "head\nProfit rose.", "doc": "Annual Dec-2025", "page": "9", "type": "text"}]

    def remove(self, key):
        pass

    def add(self, report, info):
        return 3


def make_service():
    settings.ANSWERS.unlink(missing_ok=True)
    calls = []

    def llm(system, prompt, on_token=None):
        calls.append(prompt)
        if on_token:
            on_token("Profit was ")
        return "Profit was Rs 120.0 billion [F]."

    service = Service(load_models=lambda: None, llm=llm)
    service.retriever = FakeRetriever()
    service.reports["k1"] = {"key": "k1", "file": "report.pdf", "path": DATA / "report.pdf", "state": "ready", "done": 1, "total": 1, "error": "",
                             "warnings": [], "info": INFO, "data": {"pages": []}, "figures": FIGURES}
    service._rebuild()
    return service, calls


class QuickFigures(unittest.TestCase):
    def setUp(self):
        store = Figures()
        store.add(INFO, FIGURES)
        self.rows = analyse(store, "unconsolidated")

    def first(self, question, previous=""):
        return quick_figures(question, self.rows, previous)["items"][0]

    def test_profit_with_last_year(self):
        item = self.first("Why did UBL's profit increase in 2025?")
        self.assertEqual((item["now"]["name"], item["now"]["text"], item["before"]["text"], item["change"]),
                         ("Profit after taxation", "Rs 120.0 billion", "Rs 80.0 billion", "+50.00%"))

    def test_never_compares_periods_of_different_length(self):
        item = self.first("What was profit in the first quarter of 2025?")
        self.assertEqual((item["now"]["period"], item["before"], item["change"]), ("3M to Mar-2025", None, ""))

    def test_interim_balance_sheet_compares_with_december(self):
        item = self.first("How much are deposits?")
        self.assertEqual((item["now"]["period"], item["before"]["period"], item["change"]), ("Mar-2025", "Dec-2024", "+12.50%"))

    def test_ratio_change_is_in_points(self):
        self.assertEqual(self.first("What is the capital adequacy ratio?")["change"], "+1.00 points")

    def test_profit_before_tax_comes_first(self):
        self.assertEqual(self.first("What is profit before tax?")["now"]["name"], "Profit before taxation")

    def test_part_of_a_year_is_said(self):
        rows = [r for r in self.rows if r["order"][2] != 12]
        self.assertIn("3M to Mar-2025 is not the full year: it covers 3 months.", quick_figures("What was profit in 2025?", rows)["notes"])
        for question, all_rows in (("What was profit in 2025?", self.rows), ("What was profit in January-March 2025?", rows)):
            self.assertFalse(any("not the full year" in n for n in quick_figures(question, all_rows)["notes"]))

    def test_missing_year_is_said(self):
        found = quick_figures("What was profit in 2019?", self.rows)
        self.assertIn("no such figures for the period", found["notes"][0])

    def test_missing_figure_is_said(self):
        notes = quick_figures("What are UBL's operating expenses and NPL ratio?", self.rows)["notes"]
        self.assertTrue(any("NPL ratio" in n for n in notes))

    def test_unrelated_question_gives_no_figures(self):
        self.assertEqual(quick_figures("Who is the chairman of the board of directors?", self.rows)["items"], [])
        self.assertEqual(quick_figures("Who is the chairman of the board of directors?", self.rows, "What was profit?")["items"], [])

    def test_what_if(self):
        found = quick_figures("What if operating expenses increase by 10% in 2025?", self.rows)
        texts = {i["now"]["name"]: i["now"]["text"] for i in found["items"]}
        self.assertEqual(texts["SCENARIO Profit after taxation"], "Rs 115.0 billion")
        self.assertIn("not a forecast", found["notes"][0])

    def what_if(self, question):
        return {r["name"].removeprefix("SCENARIO "): r["text"] for r in scenario(question, self.rows)}

    def test_what_if_total_income(self):
        self.assertEqual(self.what_if("What would happen to profit if total income rose by 5%?")["Profit before taxation"], "Rs 260.0 billion")
        self.assertEqual(self.what_if("What if total income fell by 5%?")["Profit before taxation"], "Rs 220.0 billion")

    def test_what_if_in_words(self):
        self.assertEqual(self.what_if("What if operating expenses doubled?")["Operating expenses"], "Rs 200.0 billion")
        self.assertEqual(self.what_if("What if operating expenses were halved?")["Profit after taxation"], "Rs 145.0 billion")

    def test_question_about_what_happened_is_no_what_if(self):
        for question in ("Why did total income rise by 33% in 2025?", "Why have operating expenses doubled since 2020?"):
            self.assertEqual(scenario(question, self.rows), [])

    def test_shares(self):
        texts = {(r["name"], r["period"]): r["text"] for r in self.rows}
        self.assertEqual(texts["Net mark-up / interest income share of total income", "FY2025"], "75.00%")
        store = Figures()
        store.add(INFO, FIGURES + [figure("staff_cost", 2025, 12, 12, 40e6)])
        shown = relevant_rows("What share of 2025 operating expenses was staff compensation?", analyse(store, "unconsolidated"))
        self.assertIn(("Staff compensation share of operating expenses", "40.00%"), [(r["name"], r["text"]) for r in shown])

    def test_difference_in_rupees(self):
        for question in ("What was the difference between profit after tax in 2025 and 2024?", "How much did profit rise in 2025?", "By how many rupees did profit grow?"):
            found = {r["name"]: (r["period"], r["text"], r["note"]) for r in differences(question, self.rows)}
            self.assertEqual(found["Profit after taxation change from FY2024"], ("FY2025", "Rs 40.0 billion", "an increase"), question)
        rows = self.rows + differences(question, self.rows)
        self.assertIn("Profit after taxation change from FY2024 | FY2025 | Rs 40.0 billion", figures_table(relevant_rows(question, rows)))

    def test_no_difference_when_not_asked_or_nothing_to_compare(self):
        for question in ("What was profit in 2025?", "How much are deposits?", "How much did profit rise in the first quarter of 2025?"):
            self.assertEqual(differences(question, self.rows), [], question)

    def test_correct_share_and_difference_raise_no_warning(self):
        evidence = ("FIGURES [F] (x)\nTotal income | FY2025 | Rs 400.0 billion\nNet mark-up / interest income | FY2024 | Rs 200.0 billion\n"
                    "Net mark-up / interest income | FY2025 | Rs 300.0 billion\nNet mark-up / interest income share of total income | FY2024 | 66.67%\n"
                    "Net mark-up / interest income share of total income | FY2025 | 75.00%\nNet mark-up / interest income change from FY2024 | FY2025 | Rs 100.0 billion | an increase\n"
                    "Net mark-up / interest income growth, year on year | FY2025 | +50.00%"
                    "\n\nYEAR-ON-YEAR SIGNALS [F]\n\n\nPASSAGES\n")
        check = lambda answer: [w["kind"] for w in warnings("", answer, evidence, unsupported_numbers)]
        self.assertEqual(check("Net mark-up income was 75.00% of total income in FY2025 [F]."), [])
        self.assertEqual(check("Net mark-up income rose by Rs 100.0 billion from FY2024 to FY2025 [F]."), [])
        self.assertEqual(check("Net mark-up income fell in FY2025 to Rs 300.0 billion [F]."), ["direction"])
        self.assertEqual(check("Net mark-up income was 66.67% of total income in FY2025 [F]."), ["period"])
        self.assertEqual(check("Net mark-up income rose +50.00% compared to FY2024, resulting in a share of 75.00% [F]."), [])
        self.assertEqual(check("In 2025 this was an increase of +50.00% year on year [F] (noted as a 50% increase over 2024 [F])."), [])
        self.assertEqual(check("This was an increase of +50.00% (a 50% increase over 2024) [F]."), [])
        self.assertEqual(check("The share changed from 66.67% (as restated) for the period ended December 31, 2024, to 75.00% for the period ended December 31, 2025 [F]."), [])
        self.assertEqual(check("Net mark-up income was 66.67% of total income for the year ended December 31, 2025 [F]."), ["period"])
        self.assertEqual(check("For years ending December 31, net mark-up income was Rs 300.0 billion [F]."), [])

    def test_follow_up(self):
        self.assertTrue(follows_up("And in 2024?"))
        self.assertTrue(follows_up("Why did it fall?"))
        self.assertFalse(follows_up("Has asset quality improved?"))
        self.assertEqual(self.first("And in 2024?", "What was profit?")["now"]["period"], "FY2024")


class FollowUps(unittest.TestCase):
    """A follow-up is understood from the whole conversation, not only from the question before it."""
    TALK = [{"question": "What was profit in 2025?", "answer": "Profit was Rs 999.0 billion [F]. Costs rose [S1, S2]."}]

    def test_which_questions_need_the_conversation(self):
        for q in ("Why?", "Explain the second point in simple words please", "Which one grew faster?", "What did I ask you first?", "What caused the increase?",
                  "Can you give me more detail on the main reason?"):
            self.assertTrue(follows_up(q), q)
        for q in ("Why did UBL's profit increase in 2025?", "What are UBL's major financial risks in 2025?", "What was net interest income?",
                  "What does UBL's cash flow statement for 2025 indicate?", "When was the Silk Bank merger?"):
            self.assertFalse(follows_up(q), q)

    def test_rules_carry_the_subject_over_several_follow_ups(self):
        self.assertEqual(subject(["What was profit?", "And in 2024?", "Why?"])[0], "What was profit? in 2024")
        topic, _ = subject(["What was profit in 2025?", "And in 2024?", "What about deposits?"])
        self.assertIn("deposits", topic)
        self.assertEqual(asked_period(topic)[0], [2024])
        self.assertEqual(subject(["What was profit in 2024?", "What are the total assets?"])[0], "What are the total assets?")
        self.assertEqual(subject(["What was the group's profit?", "And in 2024?"], "unconsolidated")[1], "consolidated")

    def test_rewritten_question_is_only_used_if_it_keeps_what_was_asked(self):
        ask = lambda reply: standalone("And in 2024?", self.TALK, lambda system, prompt: reply)
        self.assertEqual(ask('"What was profit in 2024?"\n'), "What was profit in 2024?")
        self.assertIsNone(ask("What was profit in 2023?"))
        self.assertIsNone(ask("Profit in 2024:\nRs 5 billion"))

    def online(self, reply):
        service, calls = make_service()
        service.online, service.asked = service.model, []
        def rewrite(system, prompt):
            service.asked.append(prompt)
            if isinstance(reply, Exception):
                raise reply
            return reply
        service.rewrite = rewrite
        return service, calls

    def test_answer_uses_the_conversation_but_not_its_numbers(self):
        service, calls = self.online("What was UBL's profit in 2024?")
        answer = service.ask("And in 2024?", history=self.TALK)
        self.assertEqual(answer["understood"], "What was UBL's profit in 2024?")
        self.assertEqual(answer["quick"]["items"][0]["now"]["period"], "FY2024")
        self.assertIn("Answer: Profit was Rs 999.0 billion. Costs rose.", calls[0])
        self.assertIn("THIS MEANS: What was UBL's profit in 2024?", calls[0])
        service.llm = lambda system, prompt, on_token=None: "Profit was Rs 999.0 billion [F]."
        self.assertIn("999.0", service.ask("And in 2024?", history=self.TALK, fresh=True)["checks"]["unsupported_numbers"])

    def test_answer_is_saved_for_the_same_conversation_only(self):
        service, calls = self.online("What was UBL's profit in 2024?")
        first = service.ask("And in 2024?", history=self.TALK)
        self.assertEqual(service.quick("And in 2024?", history=self.TALK)["saved"], first)
        self.assertIsNone(service.quick("And in 2024?", history=[{"question": "What are the total assets?", "answer": ""}])["saved"])

    def test_question_about_the_conversation_keeps_it(self):
        service, calls = self.online("What did I ask you first?")
        service.ask("What did I ask you first?", history=self.TALK)
        self.assertIn("Reader: What was profit in 2025?", calls[0])
        service.llm = lambda *_: "You first asked what if operating expenses increase by 13%."
        asked = [{"question": "What if operating expenses increase by 13%?", "answer": ""}]
        self.assertEqual(service.ask("What did I ask you first?", history=asked)["status"], "passed")
        service.llm = lambda *_: "Profit was Rs 77.7 billion."
        self.assertEqual(service.ask("What did I say about it?", history=asked)["status"], "needs_review")

    def test_scenario_rows_are_cited_as_figures(self):
        service, _ = self.online("What if operating expenses increase by 20% in 2025?")
        service.llm = lambda *_: "Operating expenses would be higher [SCENARIO]."
        self.assertEqual(service.ask("And if it was 20%?", history=self.TALK)["answer"][-4:], "[F].")
        service.llm = lambda *_: "Profit would be lower [SCENARIO Profit after taxation | FY2025, SCENARIO Taxation | FY2025]."
        self.assertEqual(service.ask("And if it was 25%?", history=self.TALK)["answer"], "Profit would be lower [F].")

    def test_rules_take_over_when_the_model_fails(self):
        service, calls = self.online(OnlineError("busy"))
        answer = service.ask("And in 2024?", history=self.TALK)
        self.assertEqual((answer["understood"], answer["quick"]["items"][0]["now"]["period"]), ("", "FY2024"))
        self.assertIsNone(service.quick("And in 2024?", history=self.TALK)["saved"])

    def test_new_subject_is_answered_without_the_conversation(self):
        service, calls = self.online("Who is the chairman?")
        service.ask("Who is the chairman?", history=self.TALK)
        self.assertNotIn("CONVERSATION", calls[0])
        service.ask("What was profit?", history=self.TALK)  # complete: not even a request
        self.assertEqual(len(service.asked), 1)


class SmallTalk(unittest.TestCase):
    """'Hi' gets a reply, not the figures of the question before it."""
    def test_messages(self):
        for text in ("hi", "bye", "hi 2024", "Hello there!", "ok thanks", "Thank you so much", "Assalam o alaikum", "AOA", "how are you?", "what can you do?", "good", "What's up", "Heyyy", "good bye"):
            self.assertTrue(small_talk(text), text)
        for text in ("And in 2024?", "2024", "Why?", "hi, what was profit in 2024?", "ok, and 2023?", "no 2024", "explain more", "Is it good?", "What was goodwill?", "thanks, now show deposits",
                     "all", "UBL", "What are the total assets?", "Is UBL doing good?"):
            self.assertEqual(small_talk(text), "", text)

    def test_no_figures_and_no_model(self):
        service, calls = make_service()
        talk = [{"question": "What were operating expenses?", "answer": "Rs 60.0 billion [F]."}]
        for text in ("bye", "hi 2024"):
            quick = service.quick(text, history=talk)
            self.assertEqual((quick["items"], quick["saved"]["answer"], quick["saved"]["talk"]), ([], small_talk(text), True))
            self.assertEqual(service.ask(text, history=talk, fresh=True)["quick"]["items"], [])
        self.assertEqual(calls, [])

    def test_the_subject_before_it_stays(self):
        service, _ = make_service()
        talk = [{"question": "What was profit after tax in 2025?", "answer": ""}]
        after = talk + [{"question": "thanks", "answer": ""}, {"question": "hi", "answer": ""}]
        self.assertEqual(service.quick("And in 2024?", history=after), service.quick("And in 2024?", history=talk))


class Corrections(unittest.TestCase):
    """An answer with mistakes is written once more, and kept only if that removed them."""
    WRONG, RIGHT = "Profit after taxation fell to Rs 120.0 billion in FY2025 [F].", "Profit after taxation rose to Rs 120.0 billion in FY2025 [F]."

    def answer(self, first, second):
        store = Figures()
        store.add(INFO, FIGURES)
        self.asked = []

        def corrector(system, prompt):
            self.asked.append(prompt)
            if isinstance(second, Exception):
                raise second
            return second
        return Assistant(store, FakeRetriever(), lambda *_: first, [INFO], lambda: corrector if second else None).ask("Why did profit after tax rise in 2025?")

    def test_mistake_is_corrected(self):
        result = self.answer(self.WRONG, self.RIGHT)
        self.assertEqual((result["answer"], result["warnings"], len(self.asked)), (self.RIGHT, [], 1))
        self.assertIn('the answer says "fell"', self.asked[0])

    def test_first_answer_stays_with_its_warning(self):
        for second in (self.WRONG, "Profit after taxation rose to Rs 777.0 billion in FY2025 [F].", "Yes.", OnlineError("busy"), None):
            result = self.answer(self.WRONG, second)
            self.assertEqual((result["raw"], [w["kind"] for w in result["warnings"]]), (self.WRONG, ["direction"]), second)
            self.assertIn("Check before use", result["answer"])

    def test_right_answer_is_not_written_again(self):
        self.answer(self.RIGHT, self.WRONG)
        self.assertEqual(self.asked, [])

    def test_only_an_online_model_corrects(self):
        service, _ = make_service()
        self.assertIsNone(service.assistant().corrector())
        service.llm, service.remotes, service.writer = service._write, [("online", len)], {"model": "online", "problem": ""}
        self.assertIs(service.assistant().corrector(), len)
        service.writer = {"model": "local", "problem": "busy"}
        self.assertIsNone(service.assistant().corrector())

    def test_rules_are_not_part_of_an_answer(self):
        self.assertEqual(tidy("If the evidence does not contain the answer, say so plainly. Do not estimate or forecast.\n\nThe reports do not say this."),
                         "The reports do not say this.")
        self.assertEqual(tidy("<think>x</think>This is an illustration, not a forecast [7]. Profit was Rs 1.5 billion [F, S1] in [2025]."),
                         "This is an illustration, not a forecast. Profit was Rs 1.5 billion [F, S1] in [2025].")

    def test_question_about_a_change_asks_for_the_direction(self):
        store, asked = Figures(), []
        store.add(INFO, FIGURES)
        assistant = Assistant(store, FakeRetriever(), lambda system, prompt, *_: asked.append(prompt) or "Yes.", [INFO])
        for question in ("How did profit after tax change from 2024 to 2025?", "What was profit after tax in 2025?"):
            assistant.ask(question)
        self.assertEqual(["rose or fell" in prompt for prompt in asked], [True, False])

    def test_broad_risk_question_covers_each_kind(self):
        store, prompts = Figures(), []
        store.add(INFO, FIGURES)
        assistant = Assistant(store, FakeRetriever(), lambda _, prompt: prompts.append(prompt) or "None.", [INFO])
        for question in ("What are UBL's major financial risks?", "How large is the credit risk?", "What was profit?"):
            assistant.ask(question)
        self.assertEqual(["Cover each main kind of risk" in p for p in prompts], [True, False, False])


class ShiftedLabels(unittest.TestCase):
    def test_amounts_go_back_to_their_labels(self):
        table = "head\n | Note | 2022 | 2021\nLendings |  | (33,595) | (31,741)\n |  | (272,926) | (117,393)\nAdvances |  | (32,715) | \nOther assets |  |  | (8,290)\n |  | (291,915) | (229,269)\n"
        self.assertEqual(straighten(table), "head\n | Note | 2022 | 2021\nLendings |  | (33,595) | (31,741)\nAdvances |  | (272,926) | (117,393)\n"
                                            "Other assets |  | (32,715) | (8,290)\n |  | (291,915) | (229,269)\n")

    def test_other_tables_stay_as_they_are(self):
        for table in ("a |  | 1,000 | 2,000\n |  | 3,000 | 4,000\nDeposits |  | 5,000 | 6,000\nBills |  | 7,000 | 8,000\n",
                      " |  | 3,000 | 4,000\nBad debts |  | 5,000 | \nOther |  | 7,000 | 8,000\n", "text only"):
            self.assertEqual(straighten(table), table)


class MissingFigures(unittest.TestCase):
    """The advances note is laid out differently in every report. The sums show which number is which."""
    P1, N1, T1, P2, N2, T2 = "900,000", "100,000", "1,000,000", "700,000", "50,000", "750,000"
    EXPECTED = {"gross_advances": [1e6, 75e4], "stage3_allowance": [9e4, 4e4]}

    def note(self, *rows, text=""):
        return advances_note({"text": text, "tables": [{"headers": [], "rows": [list(r) for r in rows]}]})

    def test_grouped_by_date(self):
        self.assertEqual(self.note(("Advances - gross", "9.1", self.P1, self.N1, self.T1, self.P2, self.N2, self.T2),
                                   ("-Stage 3", "", "-", "(90,000)", "(90,000)", "-", "(40,000)", "(40,000)")), self.EXPECTED)

    def test_grouped_by_category(self):
        self.assertEqual(self.note(("Advances - gross", "", self.P1, self.P2, self.N1, self.N2, self.T1, self.T2),
                                   ("-Stage 3", "", "", "", "(90,000)", "(40,000)", "(90,000)", "(40,000)")), self.EXPECTED)

    def test_one_block_per_date(self):
        self.assertEqual(self.note(("Advances - gross", "", self.P1, self.N1, self.T1), ("-Stage 3", "", "-", "(90,000)", "(90,000)"),
                                   ("Advances - gross", "", self.P2, self.N2, self.T2), ("-Specific", "", "-", "(40,000)", "(40,000)")),
                         {"gross_advances": [1e6, 75e4], "stage3_allowance": [9e4, None]})

    def test_from_the_page_text_when_the_table_was_missed(self):
        lines = ["Advances - gross", self.P1, self.P2, self.N1, self.N2, self.T1, self.T2, "-Stage 3", "- ", "(90,000)", "(40,000)", "(90,000)", "(40,000)", "(8,000)"]
        self.assertEqual(self.note(text="\n".join(lines)), self.EXPECTED)

    def test_numbers_that_do_not_add_up_are_not_used(self):
        self.assertEqual(self.note(("Advances - gross", "", "1,000", "2,000", "9,000", "1,000", "2,000", "9,000")), {})

    def test_dashes_beside_earnings_per_share(self):
        table = {"headers": ["", "Note", "2025", "2024"], "rows": [["Earnings per share", "36", "51.33 ------- (Rupees)", "32.89 -------"]]}
        self.assertEqual([v[0] for v in read_table(table, (2025, 12, 12))[0][1]], [51.33, 32.89])


class Years(unittest.TestCase):
    REPORTS = [{"id": i, "year": y, "month": m, "months": n} for i, y, m, n in
               (("A24", 2024, 12, 12), ("Q25", 2025, 3, 3), ("A25", 2025, 12, 12))]

    def rows(self, *extra):
        store = Figures()
        store.add(INFO, FIGURES + list(extra))
        return analyse(store, "unconsolidated")

    def test_old_figure_is_not_shown_as_now(self):
        rows = self.rows(figure("npl", 2023, 12, 0, 1e6), figure("gross_advances", 2023, 12, 0, 1e7), figure("total_assets", 2023, 12, 0, 1e8))
        found = quick_figures("What is the NPL ratio?", rows)
        self.assertNotIn("NPL ratio", [i["now"]["name"] for i in found["items"]])
        self.assertIn("NPL ratio is not available for Dec-2025. The newest is 10.00% for Dec-2023.", found["notes"])
        self.assertIn("10.00%", [i["now"]["text"] for i in quick_figures("What was the NPL ratio in 2023?", rows)["items"]])

    def test_newest_reports_without_a_year(self):
        self.assertEqual(newest_reports("Has asset quality improved?", self.REPORTS), ["A25"])
        self.assertEqual(newest_reports("Has asset quality improved?", self.REPORTS[:2]), None)  # the annual one and a later quarter: all
        for question in ("How has profit changed over the years?", "Which year had the highest profit?", "What was profit in the first quarter?"):
            self.assertIsNone(newest_reports(question, self.REPORTS))

    def test_earnings_per_share_before_a_split(self):
        store = Figures()
        store.add({**INFO, "year": 2024}, [figure("eps", 2024, 12, 12, 60, "Annual Dec-2024"), figure("eps", 2023, 12, 12, 40, "Annual Dec-2024")])
        store.add(INFO, [figure("eps", 2025, 12, 12, 45), figure("eps", 2024, 12, 12, 30)])
        rows = analyse(store, "unconsolidated")
        old = quick_figures("What was earnings per share in 2023?", rows)["items"][0]["now"]
        self.assertEqual(old["text"], "Rs 40.00")
        self.assertIn("not comparable", old["note"])
        self.assertEqual([r["period"] for r in rows if "growth" in r["name"]], ["FY2025"])
        self.assertIsNone(quick_figures("What was earnings per share in 2024?", rows)["items"][0]["before"])

    def test_range_of_years(self):
        self.assertEqual(asked_period("Profit from 2021 to 2024?")[0], [2021, 2022, 2023, 2024])
        self.assertEqual(asked_period("Profit between 2023 and 2025?")[0], [2023, 2024, 2025])
        self.assertEqual(asked_period("Compare 2021 and 2024")[0], [2021, 2024])

    def test_the_model_gets_the_year_asked_about(self):
        rows = self.rows(*[figure("deposits", y, 12, 0, y * 1e6) for y in range(2018, 2024)])
        self.assertNotIn("Deposits and other accounts | Dec-2019", figures_table(rows))
        self.assertIn("Deposits and other accounts | Dec-2019", figures_table(rows, years=[2019]))


class Evidence(unittest.TestCase):
    def test_only_the_figures_the_question_needs(self):
        store = Figures()
        store.add(INFO, FIGURES)
        rows = analyse(store, "unconsolidated")
        self.assertEqual({r["name"] for r in relevant_rows("How much are deposits?", rows)}, {"Deposits and other accounts"})
        names = {r["name"] for r in relevant_rows("Who is the chairman?", rows)}
        self.assertIn("Profit after taxation", names)
        self.assertNotIn("Taxation", names)
        self.assertIn("Total capital adequacy ratio", {r["name"] for r in relevant_rows("Why did it rise?", rows, "What is the capital adequacy ratio? Why did it rise?")})


class Answers(unittest.TestCase):
    """Wrong answers must be flagged, and correct ones must not."""
    EVIDENCE = """REPORTS LOADED: Quarterly Mar-2025
BASIS: unconsolidated

FIGURES [F] (calculated in Python; name | period | value)
Profit after taxation | 3M to Mar-2024 | Rs 15.6 billion
Profit after taxation | 3M to Mar-2025 | Rs 35.6 billion
Profit after taxation growth, year on year | 3M to Mar-2025 | +128.35%
Non-performing loans | Dec-2024 | Rs 116.0 billion
Non-performing loans | Mar-2025 | Rs 162.1 billion
NPL ratio | Dec-2024 | 7.41%
NPL ratio | Mar-2025 | 14.74%
Stage 3 coverage of NPLs | Dec-2024 | 93.02%
Stage 3 coverage of NPLs | Mar-2025 | 88.15%

YEAR-ON-YEAR SIGNALS [F]


PASSAGES
[S1] [UBL Quarterly Mar-2025 | unconsolidated | p.5]
Staff costs were Rs. 9.7 billion, 30% higher. Profit after tax was 35,595,618."""

    def kinds(self, answer, question="How have non-performing loans changed?"):
        found = [w["kind"] for w in warnings(question, answer, self.EVIDENCE, unsupported_numbers)]
        return sorted(set(found + ["number"] * bool(small_numbers(answer, self.EVIDENCE))))

    def test_wrong_answers(self):
        for kind, answer in (
                ("period", "Non-performing loans were Rs 116.0 billion at March 2025 [F]."),
                ("period", "* **March 31, 2025:** Rs 116.0 billion [F]"),
                ("period", "In Q1 2025, profit after tax was Rs 15.6 billion [F]."),
                ("period", "The NPL ratio rose to 7.41% in Mar-2025 from 14.74% in Dec-2024 [F]."),
                ("period", "Profit after tax was Rs 35.6 billion (Q1'25: Rs 15.6 billion) [F]."),
                ("item", "The NPL ratio was 88.15% at March 2025 [F]."),
                ("unit", "Non-performing loans were Rs 162.1 million at March 2025 [F]."),
                ("unit", "Profit after tax was Rs 35,595,618 [S1]."),
                ("direction", "Non-performing loans fell to Rs 162.1 billion at March 2025 [F]."),
                ("direction", "Coverage of non-performing loans improved. Stage 3 coverage rose to 88.15% [F]."),
                ("direction", "Profit after tax was higher in Q1 2024 (Rs 15.6 billion) compared to Q1 2025 (Rs 35.6 billion) [F]."),
                ("direction", "Profit after tax was lower in Q1 2025 (Rs 35.6 billion) than in Q1 2024 (Rs 15.6 billion) [F]."),
                ("citation", "Non-performing loans were Rs 162.1 billion at March 2025 [S9]."),
                ("citation", "Non-performing loans were Rs 162.1 billion at March 2025 [S1]."),
                ("citation", "Non-performing loans were Rs 162.1 billion at March 2025."),
                ("number", "Non-performing loans rose by 9 percent [F].")):
            with self.subTest(answer):
                self.assertIn(kind, self.kinds(answer))

    def test_correct_answers(self):
        for answer in (
                "Non-performing loans rose to Rs 162.1 billion at March 31, 2025, from Rs 116.0 billion at December 31, 2024 [F].",
                "Non-performing loans were Rs 162.1 billion in Mar-2025, up from Rs 116.0 billion [F].",
                "Between Dec-2024 and Mar-2025 the NPL ratio increased from 7.41% to 14.74% [F].",
                "Profit after tax grew by 128.35% to Rs 35.6 billion compared to Rs 15.6 billion for the 3 months ended March 31, 2024 [F].",
                "Profit after tax was Rs 35.6 billion (Rs 35,595,618 thousand) for Q1 2025 [F, S1].",
                "Stage 3 coverage fell from 93.02% to 88.15%, and staff costs rose 30% to Rs. 9.7 billion [F, S1].",
                "Profit after tax was Rs 35.6 billion (Q1'24: Rs 15.6 billion) [F].",
                "Profit after tax was lower in Q1 2024 (Rs 15.6 billion) compared to Q1 2025 (Rs 35.6 billion) [F].",
                "Profit after tax was higher in Q1 2025 (Rs 35.6 billion) than in Q1 2024 (Rs 15.6 billion) [F].",
                "The evidence does not contain the share price."):
            with self.subTest(answer):
                self.assertEqual(self.kinds(answer), [])

    def test_reasons_in_a_comparison_with_a_later_year(self):
        evidence = ("REPORTS LOADED: Annual Dec-2024\nBASIS: unconsolidated\n\nFIGURES [F] (calculated in Python; name | period | value)\n"
                    "Profit after taxation | FY2023 | Rs 53.2 billion\nProfit after taxation | FY2024 | Rs 80.5 billion\n"
                    "Total income | FY2023 | Rs 176.1 billion\nTotal income | FY2024 | Rs 260.9 billion\n"
                    "Profit before taxation | FY2023 | Rs 108.1 billion\nProfit before taxation | FY2024 | Rs 150.2 billion\n\nPASSAGES\n")
        check = lambda answer: [w["text"] for w in warnings("Why was profit lower in 2023 than in 2024?", answer, evidence, unsupported_numbers)]
        right = ("Unconsolidated profit after taxation was lower in 2023 (Rs 53.2 billion) than in 2024 (Rs 80.5 billion) [F] primarily due to lower "
                 "total income and lower profit before taxation in 2023 [F].")
        self.assertEqual(check(right), [])
        self.assertEqual(check("On an unconsolidated basis for the years ended December 31, 2023, and December 31, 2024, profit after taxation was lower in FY2023 "
                               "(Rs 53.2 billion) [F] than in FY2024 (Rs 80.5 billion) [F] primarily due to lower total income and earnings components:"), [])
        self.assertEqual(len(check(right.replace("due to lower total", "due to higher total"))), 1)
        self.assertEqual(len(check("Total income was lower in 2024 (Rs 260.9 billion) than in 2023 (Rs 176.1 billion) [F].")), 1)

    def test_a_what_if_is_not_a_wrong_direction(self):
        evidence = self.EVIDENCE.replace("\n\nYEAR", "\nSCENARIO Profit after taxation | 3M to Mar-2025 | Rs 28.9 billion\n\nYEAR")
        self.assertEqual(warnings("What if income falls by 15%?", "Profit after tax decreases to Rs 28.9 billion [F].", evidence, unsupported_numbers), [])

    def test_the_reader_is_told(self):
        service, _ = make_service()
        service.llm = lambda *_: "In 2025 profit after tax was Rs 80.0 billion [F]."
        answer = service.ask("What was profit?")
        self.assertEqual((answer["status"], [w["kind"] for w in answer["checks"]["warnings"]]), ("needs_review", ["period"]))
        self.assertIn("80.0 billion is Profit after taxation for FY2024, not FY2025", answer["checks"]["warnings"][0]["text"])


class PeriodFilter(unittest.TestCase):
    REPORTS = [{"id": i, "year": y, "month": m, "months": n} for i, y, m, n in (
        ("A24", 2024, 12, 12), ("A25", 2025, 12, 12), ("Q24", 2024, 3, 3), ("Q25", 2025, 3, 3))]

    def test_reports_for_the_period_named(self):
        for question, wanted in (("What was profit in the first quarter of 2025?", ["Q25"]), ("Profit in Q1 2024", ["Q24", "Q25"]),
                                 ("What was the NPL ratio at March 2025?", ["Q25"]), ("What was full year 2025 profit?", ["A25"]),
                                 ("Deposits at December 31, 2025", ["A25"]), ("What was profit in 2025?", None),
                                 ("What was profit in Q3 2025?", None), ("NPLs from December 2024 to March 2025", None)):
            with self.subTest(question):
                self.assertEqual(period_reports(question, self.REPORTS), wanted)

    def test_the_search_uses_them(self):
        seen = {}

        class Search:
            def search(self, question, basis, years=None, **more):
                seen.update(years=years, docs=more["docs"])
                return []
        store = Figures()
        store.add(INFO, FIGURES)
        assistant = Assistant(store, Search(), None, self.REPORTS)
        assistant.evidence("What was profit in the first quarter of 2025?")
        self.assertEqual(seen, {"years": None, "docs": ["Q25"]})
        assistant.evidence("What was profit in 2025?")
        self.assertEqual(seen, {"years": [2025], "docs": None})


class Keywords(unittest.TestCase):
    def test_same_word_in_different_spelling(self):
        self.assertEqual(keywords("CET-1 ratios"), keywords("the CET 1 ratio"))

    def test_rare_words_and_filter(self):
        texts = ["The board met and the bank discussed profit"] * 5 + ["Mr. Howlett joined the board", "Mr. Howlett left"]
        index = KeywordIndex(texts, [{"n": i} for i in range(7)])
        self.assertEqual({h["n"] for h in index.search("Who is Howlett?", lambda m: True, 3)}, {5, 6})
        self.assertEqual([h["n"] for h in index.search("Howlett", lambda m: m["n"] == 6, 3)], [6])
        self.assertEqual(index.search("zebra", lambda m: True, 3), [])


class FakeGoogle(BaseHTTPRequestHandler):
    """Answers like Google's streaming API, so the real request code is tested without a key or internet."""
    reply, status, seen, delay = [], 200, [], 0

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.seen.append((self.path, dict(self.headers), body))
        self.send_response(self.status)
        self.end_headers()
        self.wfile.flush()
        time.sleep(self.delay)
        if self.delay:
            return  # the caller has given up by now
        try:
            for event in self.reply:
                self.wfile.write(f"event: {event['event_type']}\ndata: {json.dumps(event)}\n\n".encode())
            self.wfile.write(b"event: done\ndata: [DONE]\n\n")
        except ConnectionError:
            pass  # the reader stopped the answer

    def log_message(self, *_):
        pass


class Online(unittest.TestCase):
    TEXT = [{"event_type": "step.delta", "index": 0, "delta": {"type": "thought_signature", "signature": "x"}},
            {"event_type": "step.delta", "index": 1, "delta": {"type": "text", "text": "Profit was "}},
            {"event_type": "step.delta", "index": 1, "delta": {"type": "text", "text": "Rs 120.0 billion [F]."}}]
    DONE = [{"event_type": "interaction.completed", "interaction": {"status": "completed"}}]

    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGoogle)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        FakeGoogle.reply, FakeGoogle.status, FakeGoogle.seen, FakeGoogle.delay = self.TEXT + self.DONE, 200, [], 0
        self.call = gemini("test-key", "gemini-test", f"http://127.0.0.1:{self.server.server_port}/v1beta/interactions")

    def test_streams_the_text_only(self):
        pieces = []
        self.assertEqual(self.call("rules", "question", pieces.append), "Profit was Rs 120.0 billion [F].")
        self.assertEqual(len(pieces), 2)
        path, headers, body = FakeGoogle.seen[0]
        self.assertNotIn("test-key", path)
        self.assertEqual(headers["x-goog-api-key"], "test-key")
        self.assertIs(body["store"], False)
        self.assertEqual((body["system_instruction"], body["input"]), ("rules", "question"))

    def test_problems_are_named_without_the_key(self):
        for status, reply, words in ((429, [], "limit"), (503, [], "too busy"), (403, [], "key was not accepted"), (200, self.TEXT, "not finished"),
                                     (200, self.TEXT + [{"event_type": "error", "error": {"message": "x"}}], "error")):
            FakeGoogle.status, FakeGoogle.reply = status, reply
            with self.assertRaises(OnlineError) as caught:
                self.call("s", "p")
            self.assertIn(words, str(caught.exception))
            self.assertNotIn("test-key", str(caught.exception))

    def service(self, local):
        service, _ = make_service()
        service.online = service.model = "gemini-test"
        service.remotes, service.local, service.llm = [("gemini-test", self.call)], local, service._write
        return service

    def test_online_answer_is_saved(self):
        service = self.service(lambda *_: self.fail("the local model was used"))
        self.assertEqual(service.ask("What was profit?")["written_by"], "gemini-test")
        self.assertIsNotNone(service.quick("What was profit?")["saved"])

    def test_second_online_model_when_the_first_is_busy(self):
        FakeGoogle.status, FakeGoogle.reply = 503, []
        service = self.service(lambda *_: self.fail("the local model was used"))
        service.remotes.append(("gemini-light", lambda *_: "Light answer [F]."))
        answer = service.ask("What was profit?")
        self.assertEqual((answer["written_by"], answer["online_problem"]), ("gemini-light", ""))
        service.ask("What was tax?")
        self.assertEqual(len(FakeGoogle.seen), 1)  # the busy model is left out for a few minutes

    def test_gives_up_on_a_hanging_model(self):
        FakeGoogle.delay = 4
        started = time.monotonic()
        with self.assertRaisesRegex(OnlineError, "too long"):
            gemini("k", "m", f"http://127.0.0.1:{self.server.server_port}/", limit=1)("s", "p")
        self.assertLess(time.monotonic() - started, 3)

    def test_local_model_takes_over(self):
        FakeGoogle.status, FakeGoogle.reply = 429, []
        service = self.service(lambda *_: "Local answer [F].")
        answer = service.ask("What was profit?")
        self.assertEqual((answer["answer"], answer["written_by"]), ("Local answer [F].", settings.LLM_MODEL))
        self.assertIn("limit", answer["online_problem"])
        self.assertIsNone(service.quick("What was profit?")["saved"])

    def test_stop_does_not_start_the_local_model(self):
        def stop(piece):
            if piece:
                raise Cancelled
        with self.assertRaises(Cancelled):
            self.service(lambda *_: self.fail("the local model was used")).ask("What was profit?", on_token=stop)

    def test_neither_available(self):
        FakeGoogle.status, FakeGoogle.reply = 403, []

        def local(*_):
            raise requests.ConnectionError
        with self.assertRaisesRegex(RuntimeError, "Gemini did not answer .*key was not accepted"):
            self.service(local).ask("What was profit?")


class SavedAnswers(unittest.TestCase):
    def test_second_time_is_saved(self):
        service, calls = make_service()
        self.assertIsNone(service.quick("What was profit?")["saved"])
        first = service.ask("What was profit?")
        self.assertEqual(service.quick("  what was PROFIT ")["saved"], first)
        service.ask("What was profit?", previous="Something else entirely about deposits?")
        self.assertEqual(len(calls), 1)
        service.ask("What was profit?", fresh=True)
        self.assertEqual(len(calls), 2)

    def test_survives_a_restart(self):
        service, _ = make_service()
        service.ask("What was profit?")
        again = Service(load_models=lambda: None, llm=None)
        self.assertEqual(again.saved.items, service.saved.items)

    def test_not_reused_for_another_basis_model_or_figures(self):
        service, _ = make_service()
        service.ask("What was profit?", basis="unconsolidated")
        self.assertIsNone(service.quick("What was profit?", basis="consolidated")["saved"])
        service.model = "another"
        self.assertIsNone(service.quick("What was profit?")["saved"])
        service.model = settings.LLM_MODEL
        self.assertIsNotNone(service.quick("What was profit?")["saved"])
        service.reports["k1"]["figures"] = [{**f, "value": f["value"] * 2} for f in FIGURES]
        service._rebuild()
        self.assertIsNone(service.quick("What was profit?")["saved"])

    def test_cleared_when_reports_change(self):
        service, _ = make_service()
        service.ask("What was profit?")
        service._index(service.reports["k1"])
        self.assertEqual(service.saved.items, {})
        service.ask("What was profit?")
        service.remove("k1")
        self.assertFalse(settings.ANSWERS.exists())

    def test_remove_keeps_what_docling_read(self):
        service, _ = make_service()
        pdf = DATA / "report.pdf"
        with pymupdf.open() as document:
            document.new_page().insert_text((72, 100), "Report")
            document.save(pdf)
        key = report_key(pdf)
        service.reports[key] = {**service.reports.pop("k1"), "key": key}
        done, part, prepared = (settings.CACHE / f"{key}{end}" for end in (".json", "_21.json", ".pdf"))
        done.write_text('{"pages": [], "failed": []}', encoding="utf-8")
        part.write_text("[]", encoding="utf-8")
        prepared.write_bytes(b"")
        content = pdf.read_bytes()
        service.remove(key)
        self.assertEqual([p.exists() for p in (pdf, done, part, prepared)], [False, True, True, False])
        again = DATA / "renamed.pdf"
        again.write_bytes(content)
        self.assertEqual(extract(again, settings.CACHE, converter=mock.Mock(side_effect=AssertionError("Docling ran")))["pages"], [])

    def test_unreadable_file_is_ignored(self):
        settings.ANSWERS.write_text("{broken", encoding="utf-8")
        self.assertEqual(Service(load_models=lambda: None, llm=None).saved.items, {})


class Api(unittest.TestCase):
    def test_quick_then_ask(self):
        service, calls = make_service()
        with mock.patch.object(main, "service", service):
            client = TestClient(main.app)
            body = {"question": "What was profit in 2025?"}
            reply = client.post("/api/quick", json=body).json()
            self.assertEqual(reply["items"][0]["now"]["sources"], [{"report": "Annual Dec-2025", "page": "9", "key": "k1"}])
            self.assertEqual(calls, [])
            self.assertIn('"answer"', client.post("/api/ask", json=body).text)
            self.assertEqual(client.post("/api/quick", json=body).json()["saved"]["answer"], "Profit was Rs 120.0 billion [F].")

    def test_browser_checks_for_a_newer_page(self):
        self.assertEqual(TestClient(main.app).get("/").headers["cache-control"], "no-cache")

    def test_no_report(self):
        with mock.patch.object(main, "service", Service(load_models=lambda: None, llm=None)):
            self.assertEqual(TestClient(main.app).post("/api/quick", json={"question": "What was profit?"}).status_code, 409)


if __name__ == "__main__":
    unittest.main()
