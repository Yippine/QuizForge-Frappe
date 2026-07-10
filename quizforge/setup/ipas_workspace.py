# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""ipas_workspace.py — 建立/重建「iPAS Exam」Workspace 並收束 S3 唯一入口。

用法：bench --site {site} execute quizforge.setup.ipas_workspace.run

- iPAS Exam：public=1、sequence_id=0.5、module=QuizForge
  （name/title 用英文防 slug 問題；顯示中文由 zh-TW 翻譯層處理，禁改 title）
- 其餘 Workspace（QuizForge + 原生）→ public=0（隱不刪）
- v15 Workspace 渲染依賴 content JSON blocks；links/shortcuts child table
  僅為 metadata，不會自動生成 content，故必須顯式寫入。

執行後 MUST：bench --site {site} export-fixtures --app quizforge（持久化律）
"""

import json

import frappe

WS_NAME = "iPAS Exam"

# S3：除 iPAS Exam 外全部 public=0（隱不刪）；名單與 hooks.py fixtures filter 同步
HIDDEN_WORKSPACES = [
    "QuizForge",
    "Exam Pro",
    "Learning",
    "Users",
    "Website",
    "Tools",
    "Integrations",
    "Welcome Workspace",
    "Build",
]

CONTENT = [
    {"id": "ipas_hdr01", "type": "header",
     "data": {"text": "<span class=\"h4\"><b>iPAS 測驗</b></span>", "col": 12}},
    {"id": "ipas_sc001", "type": "shortcut", "data": {"shortcut_name": "開始練習", "col": 4}},
    {"id": "ipas_sc002", "type": "shortcut", "data": {"shortcut_name": "測驗成績", "col": 4}},
    {"id": "ipas_sc003", "type": "shortcut", "data": {"shortcut_name": "排行榜", "col": 4}},
    {"id": "ipas_cd001", "type": "card", "data": {"card_name": "題庫管理", "col": 4}},
]

SHORTCUTS = [
    {"label": "開始練習", "type": "Page", "link_to": "practice-setup"},
    {"label": "測驗成績", "type": "DocType", "link_to": "Practice Session", "doc_view": "List"},
    {"label": "排行榜", "type": "Page", "link_to": "practice-leaderboard"},
]

LINKS = [
    {"label": "題庫管理", "type": "Card Break", "link_type": "DocType", "link_count": 4},
    {"label": "題庫匯入", "type": "Link", "link_type": "Page", "link_to": "bank-import"},
    {"label": "Question Bank", "type": "Link", "link_type": "DocType", "link_to": "Question Bank"},
    {"label": "Quiz Category Map", "type": "Link", "link_type": "DocType", "link_to": "Quiz Category Map"},
    {"label": "Practice Session", "type": "Link", "link_type": "DocType", "link_to": "Practice Session"},
]


def run():
    _create_ipas_workspace()
    _hide_other_workspaces()
    frappe.db.commit()
    frappe.clear_cache()
    print("iPAS Exam workspace ready; other workspaces hidden (public=0)")


def _create_ipas_workspace():
    """建立（或重建）iPAS Exam Workspace。冪等：存在則刪除重建。"""
    if frappe.db.exists("Workspace", WS_NAME):
        frappe.delete_doc("Workspace", WS_NAME, force=True, ignore_permissions=True)

    ws = frappe.new_doc("Workspace")
    ws.label = WS_NAME
    ws.title = WS_NAME  # 建立後絕不改（v16 URL 路由 bug ABORT 律）
    ws.module = "QuizForge"
    ws.icon = "education"
    ws.public = 1
    ws.sequence_id = 0.5  # 恆排最前
    ws.content = json.dumps(CONTENT, ensure_ascii=False)
    for sc in SHORTCUTS:
        ws.append("shortcuts", sc)
    for link in LINKS:
        ws.append("links", link)
    ws.insert(set_name=WS_NAME, ignore_permissions=True)


def _hide_other_workspaces():
    """其餘 Workspace public=0（隱不刪）。"""
    for name in HIDDEN_WORKSPACES:
        if (
            frappe.db.exists("Workspace", name)
            and frappe.db.get_value("Workspace", name, "public") == 1
        ):
            frappe.db.set_value("Workspace", name, "public", 0, update_modified=False)
