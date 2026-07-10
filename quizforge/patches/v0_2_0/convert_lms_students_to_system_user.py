# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""LMS Student 使用者轉 System User（冪等）。

S3 唯一入口：學員登入後直達 Desk Workspace（/app/ipas-exam），
Website User 無 Desk 存取權，故將所有具 LMS Student 角色的使用者
（含 fixture 使用者 yippine@leosys.com）轉為 System User。

冪等：只更新 user_type != 'System User' 的紀錄；重跑無副作用。
"""

import frappe


def execute():
    students = frappe.db.sql(
        """
        select distinct hr.parent
        from `tabHas Role` hr
        join `tabUser` u on u.name = hr.parent
        where hr.role = 'LMS Student'
          and hr.parenttype = 'User'
          and u.user_type != 'System User'
        """,
        pluck=True,
    )

    for name in students:
        frappe.db.set_value("User", name, "user_type", "System User")
        frappe.clear_cache(user=name)
