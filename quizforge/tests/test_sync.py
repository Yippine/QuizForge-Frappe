# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""單元測試：sync._build_lms_payload 欄位轉換邏輯"""

import unittest
from unittest.mock import MagicMock, patch


def _make_doc(**kwargs):
    doc = MagicMock()
    defaults = {
        "question_text": "測試題目",
        "question_type": "Single Correct",
        "option_a": "A選項",
        "option_b": "B選項",
        "option_c": "C選項",
        "option_d": "D選項",
        "correct_answer": "B",
        "explanation": "解析文字",
        "lms_question_id": None,
        "name": "QB-00001",
    }
    defaults.update(kwargs)
    for k, v in defaults.items():
        setattr(doc, k, v)
    doc.get = lambda key, default=None: getattr(doc, key, default)
    return doc


class TestBuildLmsPayload(unittest.TestCase):

    def _build(self, **kwargs):
        import quizforge.quizforge.sync as mod
        doc = _make_doc(**kwargs)
        return mod._build_lms_payload(doc)

    def test_single_correct_type(self):
        p = self._build(question_type="Single Correct", correct_answer="B")
        self.assertEqual(p["type"], "Choices")
        self.assertEqual(p["multiple"], 0)

    def test_multiple_correct_type(self):
        p = self._build(question_type="Multiple Correct", correct_answer="A,C")
        self.assertEqual(p["multiple"], 1)
        self.assertEqual(p["is_correct_1"], 1)
        self.assertEqual(p["is_correct_2"], 0)
        self.assertEqual(p["is_correct_3"], 1)
        self.assertEqual(p["is_correct_4"], 0)

    def test_single_correct_answer_b(self):
        p = self._build(correct_answer="B")
        self.assertEqual(p["is_correct_1"], 0)
        self.assertEqual(p["is_correct_2"], 1)
        self.assertEqual(p["is_correct_3"], 0)
        self.assertEqual(p["is_correct_4"], 0)

    def test_options_mapped_correctly(self):
        p = self._build(option_a="Opt1", option_b="Opt2", option_c="Opt3", option_d="Opt4")
        self.assertEqual(p["option_1"], "Opt1")
        self.assertEqual(p["option_2"], "Opt2")
        self.assertEqual(p["option_3"], "Opt3")
        self.assertEqual(p["option_4"], "Opt4")

    def test_question_text_mapped(self):
        p = self._build(question_text="What is AI?")
        self.assertEqual(p["question"], "What is AI?")

    def test_explanation_on_correct_option_only(self):
        p = self._build(correct_answer="A", explanation="正確解析")
        self.assertEqual(p["explanation_1"], "正確解析")
        self.assertEqual(p["explanation_2"], "")
        self.assertEqual(p["explanation_3"], "")
        self.assertEqual(p["explanation_4"], "")

    def test_true_false_true_answer(self):
        p = self._build(question_type="True / False", correct_answer="TRUE")
        self.assertEqual(p["option_1"], "True")
        self.assertEqual(p["option_2"], "False")
        self.assertEqual(p["is_correct_1"], 1)
        self.assertEqual(p["is_correct_2"], 0)
        self.assertEqual(p["multiple"], 0)

    def test_true_false_false_answer(self):
        p = self._build(question_type="True / False", correct_answer="FALSE")
        self.assertEqual(p["is_correct_1"], 0)
        self.assertEqual(p["is_correct_2"], 1)

    def test_true_false_letter_a(self):
        """correct_answer='A' 等同 True"""
        p = self._build(question_type="True / False", correct_answer="A")
        self.assertEqual(p["is_correct_1"], 1)
        self.assertEqual(p["is_correct_2"], 0)

    def test_empty_explanation_ok(self):
        p = self._build(correct_answer="C", explanation="")
        self.assertEqual(p["explanation_3"], "")

    def test_unknown_type_defaults_choices(self):
        p = self._build(question_type="Unknown")
        self.assertEqual(p["type"], "Choices")


class TestTypeMap(unittest.TestCase):
    def test_all_types_covered(self):
        import quizforge.quizforge.sync as mod
        for t in ["Single Correct", "Multiple Correct", "True / False"]:
            self.assertIn(t, mod.TYPE_MAP)
            self.assertIn(t, mod.MULTIPLE_MAP)
