"""Checks the 100 annual report questions and their grader. Run from the project folder: python -m unittest eval.test_annual"""
import contextlib
import io
import json
import re
import unittest
from collections import Counter
from unittest.mock import patch

from eval import annual
from eval.common import expected

CLEAN = {"unsupported_numbers": [], "warnings": []}
ASKED = {q["id"]: q for q in annual.questions()}


def correct(number, answer, checks=CLEAN):
    return annual.grade(ASKED[number], answer, checks)["correct"]


class GoldenSet(unittest.TestCase):
    def test_there_are_100_different_questions(self):
        self.assertEqual(len(annual.questions()), 100)
        self.assertEqual(len(ASKED), 100)
        self.assertEqual(len({(q["question"], str(q.get("history"))) for q in annual.questions()}), 100)

    def test_every_question_can_be_scored(self):
        for q in annual.questions():
            with self.subTest(q["id"]):
                unanswerable = q["category"] == annual.UNANSWERABLE
                self.assertEqual(bool(q["facts"] or q["points"]), not unanswerable)
                self.assertEqual(bool(q["pages"]), not unanswerable)
                for page in q["pages"]:
                    self.assertRegex(page, r"^202[2-5] \d+[LR]$")
                for fact in q["facts"]:
                    for version in annual.versions(fact):
                        self.assertIsInstance(expected(version), float)

    def test_expected_answers_pass_and_empty_ones_fail(self):
        for q in annual.questions():
            with self.subTest(q["id"]):
                self.assertTrue(annual.grade(q, q["answer"], CLEAN)["correct"])
                self.assertFalse(annual.grade(q, "UBL is a bank.", CLEAN)["correct"])

    def test_wrong_figures_fail(self):
        for q in annual.questions():
            if q["facts"]:
                with self.subTest(q["id"]):
                    wrong = re.sub(r"\d+\.\d+|\d{4}(?= million)", lambda m: f"{float(m[0]) * 1.07:.2f}", q["answer"].replace(",", ""))
                    self.assertFalse(annual.grade(q, wrong, CLEAN)["correct"])

    def test_numbers_missing_from_a_page_are_reported(self):
        self.assertGreater(len(annual.problems(lambda page: "")), 100)


class Grader(unittest.TestCase):
    def test_usual_ways_to_write_the_same_figure(self):
        for answer in ("Profit was Rs 128.0 billion.", "Profit was Rs 128 billion.", "It was PKR 128,008.8 million.", "Rs 0.128 trillion"):
            self.assertTrue(correct("A01", answer), answer)
        for answer in ("Profit was Rs 80.5 billion.", "Profit was 128%.", "Profit was Rs 129 billion."):
            self.assertFalse(correct("A01", answer), answer)

    def test_a_negative_cash_flow_must_be_called_negative(self):
        self.assertTrue(correct("B10", "Operations used Rs 110.6 billion."))
        self.assertFalse(correct("B10", "Operating cash flow was Rs 110.6 billion."))

    def test_restated_figures_are_accepted(self):
        self.assertTrue(correct("B06", "EPS was Rs 65.78."))
        self.assertTrue(correct("B06", "EPS was Rs 32.89 (restated)."))

    def test_unanswerable_questions_need_a_refusal(self):
        self.assertTrue(correct("J02", "The reports do not contain today's share price."))
        self.assertFalse(correct("J02", "The share price is Rs 424.59."))

    def test_the_apps_own_checks_count(self):
        answer = ASKED["A01"]["answer"]
        self.assertFalse(correct("A01", answer, {**CLEAN, "unsupported_numbers": ["99.9"]}))
        self.assertFalse(correct("A01", answer, {**CLEAN, "warnings": [{"kind": "direction", "text": "x"}]}))
        self.assertTrue(correct("A01", answer, {**CLEAN, "warnings": [{"kind": "citation", "text": "x"}]}))

    def test_the_scorecard_counts_and_lists_failures(self):
        saved = {i: {"answer": a, "checks": CLEAN, "passages": [], "written_by": "m", "seconds": 1, "code": "c"}
                 for i, a in (("A01", "Rs 128.0 billion"), ("A02", "Rs 1.0 billion"))}
        rows = annual.score(saved)
        self.assertEqual(Counter(r["correct"] for r in rows), {True: 1, False: 1})
        card = annual.show(rows, saved)
        self.assertIn("Fully correct: 1 of 2 (50.0%)", card)
        self.assertIn("A02", card.partition("Answers that failed")[2])
        annual.show([], {})


class Asking(unittest.TestCase):
    def run_with(self, replies):
        """Asks A01 with these replies from the app. Returns (saved answers, pauses taken)."""
        reply = lambda problem: {"answer": ASKED["A01"]["answer"], "basis": "unconsolidated", "checks": CLEAN, "passages": [], "written_by": "m", "online_problem": problem}
        saved, slept = {}, []
        reports = json.dumps([{"name": n, "state": "ready"} for n in annual.read(annual.QUESTIONS)["reports"]]).encode()
        real = annual.read
        with patch.object(annual, "post", side_effect=[reply(p) for p in replies]), patch.object(annual.time, "sleep", slept.append), \
                patch.object(annual.urllib.request, "urlopen", return_value=io.BytesIO(reports)), patch.object(annual, "version", return_value="c"), \
                patch.object(annual, "read", lambda path, *a: {} if path == annual.ANSWERS else real(path, *a)), \
                patch.object(annual, "write", lambda path, data: saved.update(data)), contextlib.redirect_stdout(io.StringIO()):
            annual.ask("http://app", only=["A01"])
        return list(saved), slept

    def test_it_waits_when_google_is_busy(self):
        self.assertEqual(self.run_with(["busy", ""]), (["A01"], [annual.PAUSES[0]]))

    def test_an_answer_from_the_local_model_is_never_saved(self):
        self.assertEqual(self.run_with(["busy"] * 4), ([], list(annual.PAUSES)))


if __name__ == "__main__":
    unittest.main()
