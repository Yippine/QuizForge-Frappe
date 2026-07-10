# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""既有站台導流設定改指向 iPAS Exam（冪等）。

- System Settings.default_app = quizforge：get_default_path() 依此對應
  add_to_apps_screen.route（/app/ipas-exam），無 default_workspace 的
  System User 登入後直達 iPAS Exam。
- Administrator.default_workspace = iPAS Exam：install.py 舊值為 QuizForge，
  既有站台由本 patch 更正。
"""

import frappe


def execute():
    if frappe.get_meta("System Settings").get_field("default_app"):
        frappe.db.set_single_value("System Settings", "default_app", "quizforge")

    if frappe.db.exists("User", "Administrator"):
        frappe.db.set_value("User", "Administrator", "default_workspace", "iPAS Exam")
