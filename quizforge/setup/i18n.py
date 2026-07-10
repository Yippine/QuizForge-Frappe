# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""i18n.py — zh-TW 繁體中文全量部署（Layer D .mo stub + 語言預設）。

背景（frappe v15 翻譯查詢鏈，低→高優先）：
    parent zh（CSV+MO 簡體）→ zh-TW CSV → zh_TW MO → user translations

陷阱 A（gettext fallback）：`gettext._expand_lang("zh_TW")` 會展開為
    ['zh_TW.big5', 'zh_TW', 'zh.big5', 'zh']
sites/assets/locale/ 只有 zh/（簡體，frappe.mo + lms.mo），無 zh_TW/，
導致 `get_translations_from_mo("zh-TW", app)` 找到簡體 zh.mo 並「覆蓋」
官方 zh-TW CSV（MO 在 CSV 之後 update）→ 整個 Desk 變簡體。

修法（Layer D）：為每個 installed app 放置空的 babel Catalog stub .mo 至
    sites/assets/locale/zh_TW/LC_MESSAGES/{app}.mo
gettext.find 命中 zh_TW stub（0 筆翻譯）→ 不再 fallback 簡體 zh.mo，
zh-TW CSV（frappe 官方 + quizforge translations/zh-TW.csv）自然生效。

冪等：stub 只在檔案不存在時建立；若日後任一 app 提供真 zh_TW.po 編譯出
非空 .mo，本函式不會覆蓋（僅補缺）。

掛載點：
    - after_install（install.py）
    - after_migrate（hooks.py）— sites/assets/locale 可能被重建，每次補跑
"""

import os

import frappe

STUB_LOCALE = "zh_TW"  # babel/gettext 用底線；Frappe Language code 用連字號
DEFAULT_LANG = "zh-TW"


def after_migrate():
    ensure_zh_tw_mo_stubs()


def ensure_zh_tw_mo_stubs():
    """為所有 installed apps 建立 zh_TW 空 .mo stub（冪等，僅補缺）。"""
    from babel.messages.catalog import Catalog
    from babel.messages.mofile import write_mo

    from frappe.gettext.translate import get_locale_dir

    lc_dir = os.path.join(get_locale_dir(), STUB_LOCALE, "LC_MESSAGES")
    os.makedirs(lc_dir, exist_ok=True)

    created = []
    for app in frappe.get_installed_apps(_ensure_on_bench=True):
        mo_path = os.path.join(lc_dir, f"{app}.mo")
        if os.path.exists(mo_path):
            continue
        with open(mo_path, "wb") as f:
            write_mo(f, Catalog(locale=STUB_LOCALE))
        created.append(app)

    if created:
        # merged_translations 快取殘留簡體 → 清除後重建
        frappe.cache.delete_key("merged_translations")
        frappe.cache.delete_key("translation_assets")

    return created


def set_default_language():
    """System Settings.language + 全部 System User.language → zh-TW（冪等）。

    MUST 走 doc.save：System Settings.on_update → set_defaults → 同步
    defaults 表的 lang（guest / 無個人語言偏好者由此決定）。
    """
    if not frappe.db.exists("Language", DEFAULT_LANG):
        return  # 語言未建（極端情境），不硬塞

    ss = frappe.get_single("System Settings")
    if ss.language != DEFAULT_LANG:
        ss.language = DEFAULT_LANG
        ss.save(ignore_permissions=True)

    users = frappe.get_all(
        "User",
        filters={"user_type": "System User", "language": ["!=", DEFAULT_LANG]},
    )
    for u in users:
        frappe.db.set_value("User", u.name, "language", DEFAULT_LANG)
        frappe.cache.hdel("lang", u.name)
