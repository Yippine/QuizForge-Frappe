# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""回填 Question Bank.subject：從 source 欄位以 regex `科目\\s*([123])` 抽取科目標記。

冪等：只更新 subject 為空的紀錄；source 無標記者維持空值。
"""

import re

import frappe

SUBJECT_PATTERN = re.compile(r"科目\s*([123])")


def execute():
    rows = frappe.get_all(
        "Question Bank",
        filters={"subject": ["in", ["", None]]},
        fields=["name", "source"],
        limit=0,
        ignore_permissions=True,
    )

    updated = 0
    for row in rows:
        match = SUBJECT_PATTERN.search(row.source or "")
        if not match:
            continue
        frappe.db.set_value(
            "Question Bank",
            row.name,
            "subject",
            f"科目{match.group(1)}",
            update_modified=False,
        )
        updated += 1

    frappe.db.commit()
    print(f"backfill_subject_from_source：已回填 {updated} 筆 subject")
