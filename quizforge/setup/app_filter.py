# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""app_filter.py — 覆寫 frappe.apps.get_apps（override_whitelisted_methods）。

對非 System Manager 使用者，App 清單（/apps 相關 API）只顯示 quizforge。
System Manager 全放行（鐵律：admin 不鎖死自己）。

v15 已知限制：frappe/www/apps.py、frappe/sessions.py（bootinfo.apps_data）、
frappe/website/utils.py 於模組層級 `from frappe.apps import get_apps` 直接綁定原函式，
不經 whitelisted method dispatch，本 override 不影響其行為 → 見報告已知限制。
"""

import frappe
from frappe.apps import get_apps as _original_get_apps

# 角色 → 允許顯示的 app（union，最寬者勝）
_ROLE_APP_WHITELIST = {
    "LMS Student": {"quizforge"},
}
_DEFAULT_ALLOWED = {"quizforge"}


@frappe.whitelist(allow_guest=False)
def get_apps():
    """依角色白名單過濾 App 清單。"""
    roles = set(frappe.get_roles())

    # System Manager 全放行
    if "System Manager" in roles:
        return _original_get_apps()

    allowed = set(_DEFAULT_ALLOWED)
    for role in roles:
        allowed |= _ROLE_APP_WHITELIST.get(role, set())
    # quizforge 恆在白名單
    allowed.add("quizforge")

    return [a for a in _original_get_apps() if a.get("name") in allowed]
