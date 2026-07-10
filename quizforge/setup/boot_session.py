# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""boot_session.py — S3 唯一入口：Workspace 白名單動態同步。

每次使用者 boot desk 時由 Frappe 呼叫 boot_session(bootinfo)（hooks.boot_session）。

v15 適配說明（相對 Frappe-MIS smart_management 六層防禦的取捨）：

- Layer B（Workspace public 雙向同步）：本檔實作。
  升：白名單內 public=0 的 Workspace → public=1（讓側邊欄可見）
  降：非白名單 public=1 的 Workspace → public=0（隱藏，隱不刪）
- Layer D（bootinfo.app_data 過濾）：v15 無 bootinfo.app_data；等效結構
  bootinfo.apps_data 由 sessions.get_bootinfo 在 boot_session hook「之後」組裝
  （frappe/boot.py:95 vs frappe/sessions.py:174），boot_session 無法過濾 → 跳過。
  /apps API 由 override_whitelisted_methods(frappe.apps.get_apps) 處理（app_filter.py）。
- Layer E（bootinfo.desktop_icons 過濾）：v15 boot 不含 desktop_icons
  （Desktop Icon 為 legacy DocType，/app 首頁不再渲染 icon 矩陣）→ 跳過。
- Layer F（Workspace Sidebar Page 權限過濾）：v15 無 Workspace Sidebar DocType；
  desk 側欄直接由 public Workspace 清單生成，Layer B 已涵蓋 → 跳過。

鐵律：
- Guest 跳過
- System Manager 放行不降級（admin 不鎖死自己），且還原其白名單 WS public=1
- iPAS Exam 恆在白名單
- update_modified=False：避免污染 Workspace 的 modified，防 fixture 比對抖動
"""

import frappe

# 角色 → 允許可見（public=1）的 Workspace 集合（union，最寬者勝）
_ROLE_WS_WHITELIST = {
    "LMS Student": {"iPAS Exam"},
    "System Manager": {"iPAS Exam", "QuizForge"},
}
_DEFAULT_WS_WHITELIST = {"iPAS Exam"}


def boot_session(bootinfo):
    """Frappe boot_session hook — 每次 desk boot 時執行。"""
    user = frappe.session.user

    # Guest 跳過
    if user == "Guest":
        return

    roles = set(frappe.get_roles(user))

    # System Manager：放行不降級（admin 不鎖死自己），並還原其白名單 WS public=1
    if "System Manager" in roles:
        changed = 0
        for ws_name in sorted(_ROLE_WS_WHITELIST["System Manager"]):
            if (
                frappe.db.exists("Workspace", ws_name)
                and frappe.db.get_value("Workspace", ws_name, "public") == 0
            ):
                frappe.db.set_value(
                    "Workspace", ws_name, "public", 1, update_modified=False
                )
                changed += 1
        if changed:
            frappe.db.commit()
        return

    # ── Layer B：雙向同步 Workspace public 狀態 ──────────────────────────
    _sync_workspace_public(_allowed_workspaces(roles))


def _allowed_workspaces(roles):
    """依角色計算允許可見的 Workspace 集合（union，最寬者勝）。"""
    allowed = set()
    matched = False
    for role in roles:
        if role in _ROLE_WS_WHITELIST:
            allowed |= _ROLE_WS_WHITELIST[role]
            matched = True
    if not matched:
        allowed = set(_DEFAULT_WS_WHITELIST)
    # iPAS Exam 恆在白名單
    allowed.add("iPAS Exam")
    return allowed


def _sync_workspace_public(allowed_ws):
    """Layer B 雙向同步。

    升：白名單內 public=0 → public=1（防跨用戶登入後白名單 WS 永久停在 0）
    降：非白名單 public=1 → public=0（隱不刪；for_user 私有 WS 本即 public=0 不受影響）
    """
    changed = 0
    existing = {r["name"] for r in frappe.db.get_all("Workspace", fields=["name"])}

    for ws_name in allowed_ws & existing:
        if frappe.db.get_value("Workspace", ws_name, "public") == 0:
            frappe.db.set_value("Workspace", ws_name, "public", 1, update_modified=False)
            changed += 1

    for ws in frappe.db.get_all(
        "Workspace",
        filters={"public": 1, "name": ["not in", sorted(allowed_ws)]},
        fields=["name"],
    ):
        frappe.db.set_value("Workspace", ws["name"], "public", 0, update_modified=False)
        changed += 1

    if changed:
        frappe.db.commit()
