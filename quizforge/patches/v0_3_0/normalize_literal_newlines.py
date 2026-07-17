# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""Question Bank 既有資料字面 "\\n" token 正規化為真正換行符（冪等）。

匯入管線已在 _map_row 正規化（quiz_importer.MULTILINE_FIELDS），
本 patch 讓歷史資料等效；走 doc.save() 觸發 QB→LMS Question 同步 hook。
"""

import frappe

from quizforge.utils.quiz_importer import MULTILINE_FIELDS, _normalize_newlines


def execute():
    names = frappe.get_all(
        "Question Bank",
        or_filters=[["Question Bank", f, "like", "%\\n%"] for f in MULTILINE_FIELDS],
        pluck="name",
    )
    for name in names:
        doc = frappe.get_doc("Question Bank", name)
        changed = False
        for field in MULTILINE_FIELDS:
            value = doc.get(field)
            if value and "\\n" in value:
                doc.set(field, _normalize_newlines(value))
                changed = True
        if changed:
            doc.save(ignore_permissions=True)
    frappe.db.commit()
