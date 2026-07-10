# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""LMS Student 使用者轉 System User（冪等）。

S3 唯一入口：學員登入後直達 Desk Workspace（/app/ipas-exam），
Website User 無 Desk 存取權，故將所有具 LMS Student 角色的使用者
（含 fixture 使用者 yippine@leosys.com）轉為 System User。

關鍵：User.validate 的 set_system_user() 依「roles 中是否有 desk_access=1
的角色」重算 user_type（frappe/core/doctype/user/user.py:303-314）。
LMS Student 角色 desk_access=0，若只改 user_type 欄位，下次任何完整
doc.save()（含 migrate 的 fixtures sync）會回寫 Website User。
故必須同時掛上 desk_access=1 的內建角色「Desk User」，讓 user_type
推導穩定為 System User。

另設 default_workspace=iPAS Exam：auth.py set_user_info 對 System User
優先採 user.default_workspace 直接導向 /app/{slug}，避免 get_default_path()
在 Layer B 尚未降級 QuizForge（admin boot 會還原其 public=1）的瞬間
把學員導去 /app/quizforge（該 WS 對學員 public=0 → 頁面未找到）。

冪等：三項（Desk User 角色 / user_type / default_workspace）皆已就位者跳過。
"""

import frappe


def execute():
    students = frappe.db.sql(
        """
        select distinct hr.parent
        from `tabHas Role` hr
        where hr.role = 'LMS Student' and hr.parenttype = 'User'
        """,
        pluck=True,
    )

    for name in students:
        user = frappe.get_doc("User", name)
        has_desk_role = any(r.role == "Desk User" for r in user.roles)
        if (
            has_desk_role
            and user.user_type == "System User"
            and user.default_workspace == "iPAS Exam"
        ):
            continue
        if not has_desk_role:
            user.append("roles", {"role": "Desk User"})
        user.user_type = "System User"
        user.default_workspace = "iPAS Exam"
        user.save(ignore_permissions=True)
        frappe.clear_cache(user=name)
