# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""刷題練習引擎測試：純單元（評分/逾時/子集過濾）+ FrappeTestCase 整合"""

import unittest

import frappe
from frappe.tests.utils import FrappeTestCase

from quizforge.practice import (
    build_availability,
    filter_valid_answers,
    get_leaderboard,
    is_answer_correct,
    is_session_expired,
    normalize_answer,
    start_session,
    submit_session,
)

TEST_LEVEL = "單元測試層級"   # 隔離用 tags 值，避免抽到真實題庫


# ── 純單元測試（不需 DB）─────────────────────────────────────────────────────


class TestScoring(unittest.TestCase):
    """評分比對函式"""

    def test_correct_answer(self):
        self.assertTrue(is_answer_correct("A", "A"))

    def test_wrong_answer(self):
        self.assertFalse(is_answer_correct("B", "A"))

    def test_case_insensitive(self):
        self.assertTrue(is_answer_correct("a", "A"))
        self.assertTrue(is_answer_correct("true", "True"))

    def test_whitespace_tolerant(self):
        self.assertTrue(is_answer_correct(" A ", "A"))

    def test_none_or_empty_is_wrong(self):
        self.assertFalse(is_answer_correct(None, "A"))
        self.assertFalse(is_answer_correct("", "A"))
        self.assertFalse(is_answer_correct("A", None))

    def test_normalize_answer(self):
        self.assertEqual(normalize_answer("  b "), "B")
        self.assertEqual(normalize_answer(None), "")


class TestExpiry(unittest.TestCase):
    """逾時判定：now > started_at + duration + 30s 寬限"""

    STARTED = "2026-07-10 10:00:00"

    def test_within_duration(self):
        self.assertFalse(is_session_expired(self.STARTED, 30, "2026-07-10 10:29:59"))

    def test_within_grace(self):
        # 30 分 + 30 秒寬限 → 10:30:30 前都不算逾時
        self.assertFalse(is_session_expired(self.STARTED, 30, "2026-07-10 10:30:29"))

    def test_beyond_grace(self):
        self.assertTrue(is_session_expired(self.STARTED, 30, "2026-07-10 10:30:31"))

    def test_far_beyond(self):
        self.assertTrue(is_session_expired(self.STARTED, 30, "2026-07-10 12:00:00"))


class TestAnswerSubsetFilter(unittest.TestCase):
    """子集完整性：只接受屬於本場次的 seq"""

    def test_extraneous_seq_ignored(self):
        answers = {"1": "A", "2": "B", "999": "C"}
        filtered = filter_valid_answers(answers, {1, 2, 3})
        self.assertEqual(filtered, {1: "A", 2: "B"})

    def test_int_and_str_keys(self):
        filtered = filter_valid_answers({1: "A", "2": "B"}, {1, 2})
        self.assertEqual(filtered, {1: "A", 2: "B"})

    def test_garbage_keys_ignored(self):
        filtered = filter_valid_answers({"abc": "A", None: "B", "1": "C"}, {1})
        self.assertEqual(filtered, {1: "C"})

    def test_empty_answers(self):
        self.assertEqual(filter_valid_answers(None, {1, 2}), {})
        self.assertEqual(filter_valid_answers({}, {1, 2}), {})


class TestBuildAvailability(unittest.TestCase):
    """availability 矩陣聚合：空 subject/level 不得重複計數（灌水 bug 回歸測試）"""

    def test_normal_rows_aggregate_to_four_buckets(self):
        rows = [
            {"subject": "科目1", "level": "初級", "cnt": 3},
            {"subject": "科目2", "level": "初級", "cnt": 5},
        ]
        avail = build_availability(rows)
        self.assertEqual(avail["|"], 8)
        self.assertEqual(avail["科目1|"], 3)
        self.assertEqual(avail["科目2|"], 5)
        self.assertEqual(avail["|初級"], 8)
        self.assertEqual(avail["科目1|初級"], 3)

    def test_empty_subject_not_double_counted(self):
        # subject 為空字串：("", subject) 兩 key 相同，舊邏輯會對 "|level" 疊兩次
        rows = [{"subject": "", "level": "初級", "cnt": 7}]
        avail = build_availability(rows)
        self.assertEqual(avail["|初級"], 7)
        self.assertEqual(avail["|"], 7)

    def test_empty_level_not_double_counted(self):
        rows = [{"subject": "科目1", "level": "", "cnt": 4}]
        avail = build_availability(rows)
        self.assertEqual(avail["科目1|"], 4)
        self.assertEqual(avail["|"], 4)

    def test_both_empty_not_quadruple_counted(self):
        # 兩軸皆空：舊邏輯 2×2 = 疊四次
        rows = [{"subject": "", "level": "", "cnt": 10}]
        avail = build_availability(rows)
        self.assertEqual(avail, {"|": 10})

    def test_none_treated_as_empty(self):
        rows = [{"subject": None, "level": None, "cnt": 2}]
        avail = build_availability(rows)
        self.assertEqual(avail, {"|": 2})

    def test_total_equals_sum_of_counts(self):
        # 核心不變量：availability["|"] = 所有記錄 cnt 總和（真實 is_active 總數）
        rows = [
            {"subject": "科目1", "level": "初級", "cnt": 100},
            {"subject": "科目1", "level": "", "cnt": 20},
            {"subject": "", "level": "中級", "cnt": 30},
            {"subject": "", "level": "", "cnt": 5},
        ]
        avail = build_availability(rows)
        self.assertEqual(avail["|"], 155)


# ── 整合測試（需 Frappe DB）──────────────────────────────────────────────────


class TestPracticeIntegration(FrappeTestCase):

    QB_COUNT = 5

    def setUp(self):
        # 建立隔離題組：tags = TEST_LEVEL，只有本測試會抽到
        self.qb_names = []
        for i in range(1, self.QB_COUNT + 1):
            doc = frappe.get_doc({
                "doctype": "Question Bank",
                "question_text": f"練習引擎測試題{i}",
                "question_type": "Single Correct",
                "option_a": "甲",
                "option_b": "乙",
                "option_c": "丙",
                "option_d": "丁",
                "correct_answer": "A" if i % 2 else "B",
                "difficulty": "Medium",
                "mark": 2,
                "tags": TEST_LEVEL,
                "is_active": 1,
            })
            doc.insert(ignore_permissions=True)
            self.qb_names.append(doc.name)

    def _start(self, count=QB_COUNT):
        return start_session(level=TEST_LEVEL, question_count=count, duration_minutes=30)

    def test_start_session_draws_correct_count_and_leaks_no_answers(self):
        result = self._start()
        self.assertEqual(len(result["questions"]), self.QB_COUNT)
        for q in result["questions"]:
            self.assertNotIn("correct_answer", q, "start_session 回傳外洩 correct_answer")
            self.assertNotIn("explanation", q, "start_session 回傳外洩 explanation")
            self.assertNotIn("is_correct", q, "start_session 回傳外洩 is_correct")
            self.assertIn("question_text", q)
            self.assertIn("option_a", q)

    def test_start_session_insufficient_pool_throws(self):
        with self.assertRaises(frappe.ValidationError):
            self._start(count=self.QB_COUNT + 100)

    def test_start_session_expires_previous_in_progress(self):
        first = self._start()
        self._start()
        status = frappe.db.get_value("Practice Session", first["session"], "status")
        self.assertEqual(status, "Expired")

    def test_submit_scores_correctly(self):
        started = self._start()
        doc = frappe.get_doc("Practice Session", started["session"])

        # 全答 A：奇數題（correct_answer=A）得分，偶數題（B）不得分
        answers = {q.seq: "a" for q in doc.questions}   # 小寫測寬容
        result = submit_session(started["session"], answers)

        expected_correct = sum(
            1 for q in doc.questions if q.correct_answer == "A"
        )
        self.assertEqual(result["status"], "Submitted")
        self.assertEqual(result["score"], expected_correct * 2)
        self.assertEqual(result["total_marks"], self.QB_COUNT * 2)
        self.assertAlmostEqual(
            result["percentage"], expected_correct * 2 / (self.QB_COUNT * 2) * 100
        )
        # 提交後才可見答案與解析
        for q in result["questions"]:
            self.assertIn("correct_answer", q)
            self.assertIn("is_correct", q)

    def test_submit_ignores_extraneous_seqs(self):
        started = self._start()
        result = submit_session(started["session"], {"999": "A", "-1": "B"})
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["status"], "Submitted")

    def test_double_submit_blocked(self):
        started = self._start()
        submit_session(started["session"], {})
        with self.assertRaises(frappe.ValidationError):
            submit_session(started["session"], {"1": "A"})

    def test_leaderboard_aggregates_submitted_only(self):
        s1 = self._start()
        doc1 = frappe.get_doc("Practice Session", s1["session"])
        submit_session(s1["session"], {q.seq: q.correct_answer for q in doc1.questions})

        s2 = self._start()
        doc2 = frappe.get_doc("Practice Session", s2["session"])
        # 只答對第一題
        first = doc2.questions[0]
        submit_session(s2["session"], {first.seq: first.correct_answer})

        board = get_leaderboard(level=TEST_LEVEL)
        me = board["me"]
        self.assertIsNotNone(me, "leaderboard 應包含目前使用者")
        self.assertEqual(me["sessions"], 2)
        expected_total = self.QB_COUNT * 2 + first.marks
        self.assertEqual(me["total_score"], expected_total)
        self.assertEqual(me["total_marks"], self.QB_COUNT * 2 * 2)
        self.assertEqual(me["rank"], 1)
        self.assertTrue(me["is_me"])
        for row in board["leaderboard"]:
            self.assertNotIn("user", row, "leaderboard 不得外洩登入 email")
            self.assertTrue(row["display_name"])

    def test_leaderboard_excludes_in_progress_and_expired(self):
        self._start()   # In Progress，未提交
        board = get_leaderboard(level=TEST_LEVEL)
        self.assertIsNone(board["me"])
        self.assertEqual(len(board["leaderboard"]), 0)

    def tearDown(self):
        # 先清 Practice Session（child rows 連帶），再清 QB（含 LMS Question 連帶）
        sessions = frappe.get_all(
            "Practice Session",
            filters={"level": TEST_LEVEL},
            pluck="name",
            ignore_permissions=True,
        )
        for name in sessions:
            frappe.delete_doc(
                "Practice Session", name,
                force=True, ignore_permissions=True, delete_permanently=True,
            )

        rows = frappe.get_all(
            "Question Bank",
            filters={"question_text": ["like", "練習引擎測試題%"]},
            fields=["name", "lms_question_id"],
            ignore_permissions=True,
        )
        for row in rows:
            if row.get("lms_question_id"):
                frappe.db.delete("LMS Question", row["lms_question_id"])
            frappe.db.delete("Question Bank", row["name"])
        frappe.db.commit()
