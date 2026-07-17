# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""單元測試：quiz_importer 純邏輯層（_map_row / _validate / COL_MAP）"""

import unittest
from unittest.mock import MagicMock, patch


class TestColMap(unittest.TestCase):
    """COL_MAP 欄位對應完整性"""

    def setUp(self):
        # 透過 mock 避免 Frappe 初始化依賴
        self.frappe_mock = MagicMock()
        self.frappe_mock.throw = lambda msg: (_ for _ in ()).throw(ValueError(msg))

    def _get_module(self):
        with patch.dict("sys.modules", {"frappe": self.frappe_mock, "frappe.utils": MagicMock(), "frappe._": str}):
            import importlib
            import quizforge.utils.quiz_importer as mod
            importlib.reload(mod)
            return mod

    def test_required_col_map_keys(self):
        """COL_MAP 必須包含核心中文欄位"""
        import quizforge.utils.quiz_importer as mod
        required_keys = ["題目", "題型", "選項A", "選項B", "選項C", "選項D"]
        for key in required_keys:
            self.assertIn(key, mod.COL_MAP, f"COL_MAP 缺少必要欄位：{key}")

    def test_correct_answer_variants(self):
        """正確答案欄位支援繁簡體容錯"""
        import quizforge.utils.quiz_importer as mod
        answer_variants = ["正确答案?", "正確答案?", "正確答案", "正确答案"]
        for key in answer_variants:
            self.assertIn(key, mod.COL_MAP, f"COL_MAP 缺少容錯欄位：{key}")
            self.assertEqual(mod.COL_MAP[key], "correct_answer")

    def test_question_type_map_coverage(self):
        """QUESTION_TYPE_MAP 涵蓋所有合法題型（含帶「題」字）"""
        import quizforge.utils.quiz_importer as mod
        expected = {
            "單選題": "Single Correct",
            "多選題": "Multiple Correct",
            "是非題": "True / False",
            "Single Correct": "Single Correct",
        }
        for k, v in expected.items():
            self.assertEqual(mod.QUESTION_TYPE_MAP.get(k), v)


class TestMapRow(unittest.TestCase):
    """_map_row：欄位轉換邏輯"""

    def _map_row(self, row):
        import quizforge.utils.quiz_importer as mod
        with patch.object(mod, "_map_row", wraps=mod._map_row):
            return mod._map_row(row)

    def test_basic_single_correct(self):
        row = {
            "題目": "2+2 等於多少？",
            "題型": "單選題",
            "選項A": "3",
            "選項B": "4",
            "選項C": "5",
            "選項D": "6",
            "正确答案?": "B",
            "解析": "基本加法",
        }
        import quizforge.utils.quiz_importer as mod
        result = mod._map_row(row)
        self.assertEqual(result["question_text"], "2+2 等於多少？")
        self.assertEqual(result["question_type"], "Single Correct")
        self.assertEqual(result["option_b"], "4")
        self.assertEqual(result["correct_answer"], "B")
        self.assertEqual(result["mark"], 1)

    def test_difficulty_mapping(self):
        row = {"題目": "X", "題型": "單選題", "正确答案?": "A", "難度": "困難"}
        import quizforge.utils.quiz_importer as mod
        result = mod._map_row(row)
        self.assertEqual(result["difficulty"], "Hard")

    def test_difficulty_default_medium(self):
        row = {"題目": "X", "題型": "單選題", "正确答案?": "A"}
        import quizforge.utils.quiz_importer as mod
        result = mod._map_row(row)
        self.assertEqual(result["difficulty"], "Medium")

    def test_mark_default_one(self):
        row = {"題目": "X", "題型": "單選題", "正确答案?": "A"}
        import quizforge.utils.quiz_importer as mod
        result = mod._map_row(row)
        self.assertEqual(result["mark"], 1)

    def test_mark_invalid_string_defaults_to_one(self):
        row = {"題目": "X", "題型": "單選題", "正确答案?": "A", "分數": "abc"}
        import quizforge.utils.quiz_importer as mod
        result = mod._map_row(row)
        self.assertEqual(result["mark"], 1)

    def test_true_false_type(self):
        row = {"題目": "地球是平的？", "題型": "是非題", "正确答案?": "False"}
        import quizforge.utils.quiz_importer as mod
        result = mod._map_row(row)
        self.assertEqual(result["question_type"], "True / False")

    def test_category_maps_to_topic_full_value(self):
        """「分類」欄全值進 topic（不再映射至 category Link）"""
        row = {"題目": "X", "題型": "單選題", "正确答案?": "A", "分類": "L111人工智慧概念"}
        import quizforge.utils.quiz_importer as mod
        result = mod._map_row(row)
        self.assertEqual(result["topic"], "L111人工智慧概念")
        self.assertNotIn("category", result)

    def test_subject_derived_from_category_prefix(self):
        """L11* → 科目1、L12* → 科目2、L13* → 科目3"""
        import quizforge.utils.quiz_importer as mod
        cases = {
            "L111人工智慧概念": "科目1",
            "L123生成式AI導入評估規劃": "科目2",
            "L131某科目三分類": "科目3",
        }
        for cat, expected in cases.items():
            row = {"題目": "X", "題型": "單選題", "正确答案?": "A", "分類": cat}
            result = mod._map_row(row)
            self.assertEqual(result.get("subject"), expected, f"分類 {cat} 應推導為 {expected}")

    def test_subject_left_empty_for_unknown_prefix(self):
        """前綴無法辨識 → subject 留空（不猜測）"""
        import quizforge.utils.quiz_importer as mod
        for cat in ("其他分類", "L211不在值域", "L141超出範圍"):
            row = {"題目": "X", "題型": "單選題", "正确答案?": "A", "分類": cat}
            result = mod._map_row(row)
            self.assertNotIn("subject", result, f"分類 {cat} 不應推導出 subject")

    def test_tags_from_label_column(self):
        """「標籤」欄 → tags（level 值來源）"""
        row = {"題目": "X", "題型": "單選題", "正确答案?": "A", "標籤": "初級仿真題"}
        import quizforge.utils.quiz_importer as mod
        result = mod._map_row(row)
        self.assertEqual(result["tags"], "初級仿真題")

    def test_derive_subject_pure(self):
        import quizforge.utils.quiz_importer as mod
        self.assertEqual(mod.derive_subject("L111人工智慧概念"), "科目1")
        self.assertEqual(mod.derive_subject("L122生成式AI應用領域與工具使用"), "科目2")
        self.assertIsNone(mod.derive_subject(""))
        self.assertIsNone(mod.derive_subject(None))
        self.assertIsNone(mod.derive_subject("人工智慧概念"))


class TestValidate(unittest.TestCase):
    """_validate：必填欄位 + 值域檢查"""

    def _validate(self, row, row_num=2, valid_categories=None):
        import quizforge.utils.quiz_importer as mod
        with patch("frappe.db.exists", return_value=False):
            return mod._validate(row, row_num, valid_categories or set())

    def _good_row(self):
        return {
            "題目": "測試題目",
            "題型": "單選題",
            "選項A": "A選項",
            "選項B": "B選項",
            "正确答案?": "A",
        }

    def test_valid_row_no_errors(self):
        _, errors, _ = self._validate(self._good_row())
        self.assertEqual(errors, [])

    def test_missing_question_text(self):
        row = self._good_row()
        row["題目"] = ""
        _, errors, _ = self._validate(row)
        self.assertTrue(any("題目" in e for e in errors))

    def test_missing_correct_answer(self):
        row = self._good_row()
        row["正确答案?"] = ""
        _, errors, _ = self._validate(row)
        self.assertTrue(len(errors) > 0)

    def test_invalid_question_type(self):
        row = self._good_row()
        row["題型"] = "填空題"
        _, errors, _ = self._validate(row)
        self.assertTrue(any("題型" in e for e in errors))

    def test_unknown_difficulty_is_warning(self):
        row = self._good_row()
        row["難度"] = "超難"
        _, errors, warnings = self._validate(row)
        self.assertEqual(errors, [])
        self.assertTrue(any("難度" in w for w in warnings))

    def test_category_unknown_prefix_is_warning(self):
        """「分類」前綴無法推導科目 → warning（subject 留空），非 error"""
        row = self._good_row()
        row["分類"] = "不存在的分類"
        _, errors, warnings = self._validate(row, valid_categories=set())
        self.assertEqual(errors, [])
        self.assertTrue(any("分類" in w for w in warnings))

    def test_category_known_prefix_no_warning(self):
        """合法 L11*/L12* 前綴 → 無 warning"""
        row = self._good_row()
        row["分類"] = "L111人工智慧概念"
        _, errors, warnings = self._validate(row, valid_categories=set())
        self.assertEqual(errors, [])
        self.assertFalse(any("分類" in w for w in warnings))
