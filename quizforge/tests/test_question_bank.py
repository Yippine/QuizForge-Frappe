# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""整合測試：Question Bank DocType CRUD（需 Frappe DB）"""

import frappe
from frappe.tests.utils import FrappeTestCase


class TestQuestionBankDocType(FrappeTestCase):

    def setUp(self):
        self._created = []

    def _make_qb(self, suffix=""):
        doc = frappe.get_doc({
            "doctype": "Question Bank",
            "question_text": f"整合測試題目{suffix}",
            "question_type": "Single Correct",
            "option_a": "選項A",
            "option_b": "選項B",
            "option_c": "選項C",
            "option_d": "選項D",
            "correct_answer": "A",
            "difficulty": "Medium",
            "mark": 1,
        })
        doc.insert(ignore_permissions=True)
        self._created.append(doc.name)
        return doc

    def test_insert_and_fetch(self):
        doc = self._make_qb("-001")
        fetched = frappe.get_doc("Question Bank", doc.name)
        self.assertEqual(fetched.question_text, "整合測試題目-001")
        self.assertEqual(fetched.question_type, "Single Correct")

    def test_sync_status_set_after_insert(self):
        """after_insert hook 應設定 sync_status"""
        doc = self._make_qb("-002")
        # Hook 是非同步寫回，直接從 DB 讀取
        frappe.db.commit()
        status = frappe.db.get_value("Question Bank", doc.name, "sync_status")
        self.assertIn(status, ["Synced", "Pending", "Failed"],
                      f"sync_status 不合法：{status}")

    def test_update_question_text(self):
        doc = self._make_qb("-003")
        frappe.db.set_value("Question Bank", doc.name, "question_text", "更新後題目-003")
        updated = frappe.db.get_value("Question Bank", doc.name, "question_text")
        self.assertEqual(updated, "更新後題目-003")

    def test_required_fields_present(self):
        """確認 DocType 包含必要欄位"""
        meta = frappe.get_meta("Question Bank")
        field_names = [f.fieldname for f in meta.fields]
        for f in ["question_text", "question_type", "correct_answer",
                  "sync_status", "lms_question_id", "last_synced_at"]:
            self.assertIn(f, field_names, f"Question Bank 缺少欄位：{f}")

    def tearDown(self):
        # 依追蹤的 doc names 清理（改名測試不會漏網），含 LMS Question 連帶清理
        for name in self._created:
            lms_id = frappe.db.get_value("Question Bank", name, "lms_question_id")
            if lms_id:
                frappe.db.delete("LMS Question", lms_id)
            frappe.db.delete("Question Bank", name)
        frappe.db.commit()
