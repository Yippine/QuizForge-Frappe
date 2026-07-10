# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""既有站台全量切換 zh-TW 繁體中文（冪等）。

- System Settings.language = zh-TW（doc.save 觸發 set_defaults → defaults.lang）
- 全部 System User.language = zh-TW
- Layer D .mo stub（阻斷 gettext zh_TW → 簡體 zh.mo fallback）

新站由 install.after_install 走相同函式；本 patch 讓既有站台等效。
"""

from quizforge.setup.i18n import ensure_zh_tw_mo_stubs, set_default_language


def execute():
    set_default_language()
    ensure_zh_tw_mo_stubs()
