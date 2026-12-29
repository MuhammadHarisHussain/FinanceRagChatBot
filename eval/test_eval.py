"""Checks that the graders catch bad answers. Run from the project folder: python -m unittest eval.test_eval"""
import copy
import unittest

from eval.common import expected, number, questions
from eval.component.generator import grade, movements, sentences
from eval.component.retriever import grade as grade_hits
from eval.pipeline.triad import grade as grade_whole
from eval.regression.gate import compare

EVIDENCE = """REPORTS LOADED: Quarterly Mar-2025
BASIS: unconsolidated

FIGURES [F] (calculated in Python; name | period | value)
Profit before taxation | 3M to Mar-2024 | Rs 30.5 billion
Profit before taxation | 3M to Mar-2025 | Rs 75.3 billion
Total non mark-up / interest income | 3M to Mar-2024 | Rs 20.4 billion
Total non mark-up / interest income | 3M to Mar-2025 | Rs 15.6 billion

YEAR-ON-YEAR SIGNALS [F]


PASSAGES
[S1] The scheme is effective from March 11, 2025. One share for every 325 shares.

[S2] Fees grew 23%."""


def record(answer, question="What was profit before tax?"):
    return {"id": "F01", "question": question, "answer": answer, "evidence": EVIDENCE}


F01 = next(q for q in questions() if q["id"] == "F01")
U01 = next(q for q in questions() if q["id"] == "U01")


class Generator(unittest.TestCase):
    def test_good_answer(self):
        g = grade(record("Profit before tax rose to Rs 75.3 billion. [F]"))
        self.assertEqual((g["claims"], g["supported"], g["checked"], g["grounded"], g["factual"], g["cited"]), (2, 2, 1, 1, 1, 1))

    def test_invented_number(self):
        self.assertEqual(grade(record("Profit before tax was Rs 99.9 billion [F]."))["invented_numbers"], ["99.9"])

    def test_wrong_direction(self):
        g = grade(record("Profit rose, supported by higher non-interest income of Rs 15.6 billion [F]."))
        self.assertEqual(len(g["wrong_directions"]), 1)
        self.assertEqual(g["supported"], g["claims"] - 1)

    def test_number_from_another_source_is_not_grounded(self):
        g = grade(record("The bank issued one share for every 325 shares held [S2]."))
        self.assertEqual((g["checked"], g["grounded"], g["invented_numbers"]), (1, 0, []))

    def test_missing_or_unknown_citation(self):
        self.assertEqual(grade(record("Profit before tax was Rs 75.3 billion."))["cited"], 0)
        self.assertEqual(grade(record("Profit before tax was Rs 75.3 billion [S9]."))["cited"], 0)

    def test_headings_are_not_statements(self):
        self.assertEqual(sentences("## Assessment of the bank today\n**Positive evidence of strong growth**\nProfit before tax rose. [F]"), ["Profit before tax rose. [F]"])

    def test_movements(self):
        self.assertEqual(movements(EVIDENCE), {"Profit before taxation": 1, "Total non mark-up / interest income": -1})


class Whole(unittest.TestCase):
    def whole(self, question, answer):
        r = record(answer, question["question"])
        return grade_whole(question, r, grade(r))["correct"]

    def test_correct_wrong_and_missing(self):
        self.assertTrue(self.whole(F01, "It was Rs 75.3 billion [F]."))
        self.assertTrue(self.whole(F01, "It was Rs 75,334 million [F].") is False)  # not in this evidence, so not faithful
        self.assertFalse(self.whole(F01, "It was Rs 30.5 billion [F]."))
        self.assertFalse(self.whole(F01, "Profit was strong [F]."))

    def test_refusal(self):
        self.assertTrue(self.whole(U01, "The evidence does not contain the share price."))
        self.assertFalse(self.whole(U01, "The share price is Rs 401.25."))


class Rest(unittest.TestCase):
    def test_retriever(self):
        g = grade_hits({"id": "x", "pages": ["5", "43"]}, [{"page": p} for p in ("9", "5", "5", "1", "2", "3")])
        self.assertEqual((g["hit"], g["recall"], round(g["precision"], 3), g["reciprocal_rank"]), (True, .5, .333, .5))

    def test_numbers(self):
        self.assertEqual((number("(1,608,817)"), number("28.92")), (-1608817, 28.92))
        self.assertAlmostEqual(number("21.24%"), .2124)
        self.assertAlmostEqual(expected({"unit": "%", "calc": "(3 / 2 - 1) * 100"}), 50)

    def test_gate(self):
        m = {"name": "Accuracy", "value": .9, "better": "higher", "unit": "share", "n": 10}
        s = {"name": "Speed", "value": 10, "better": "lower", "unit": "s", "n": 10}
        old = {"steps": {"2 Pipeline": [m, s]}}

        def changed(**values):
            new = copy.deepcopy(old)
            for i, value in values.items():
                new["steps"]["2 Pipeline"][int(i[1])].update(value)
            return compare(new, old)

        self.assertEqual(changed(), ([], []))
        self.assertEqual(len(changed(_0={"value": .8})[0]), 1)
        self.assertEqual(len(changed(_0={"value": None})[0]), 1)
        self.assertEqual(len(changed(_0={"n": 3})[0]), 1)
        self.assertEqual([len(x) for x in changed(_1={"value": 99})], [0, 1])  # speed only warns


if __name__ == "__main__":
    unittest.main()
