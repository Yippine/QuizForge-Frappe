import frappe


def after_install():
    """新站安裝 quizforge app 後自動執行的初始化設定。"""
    _setup_system_settings()
    _setup_administrator()
    _setup_language()
    frappe.db.commit()


def _setup_language():
    """zh-TW 全量部署：語言預設 + Layer D .mo stub（冪等）。"""
    from quizforge.setup.i18n import ensure_zh_tw_mo_stubs, set_default_language

    set_default_language()
    ensure_zh_tw_mo_stubs()


def _setup_system_settings():
    ss = frappe.get_single("System Settings")
    ss.allow_login_using_user_name = 1
    # 登入導流：get_default_path() 以 default_app 對應 add_to_apps_screen.route
    # → /app/ipas-exam（S3 唯一入口）
    ss.default_app = "quizforge"
    ss.save(ignore_permissions=True)


def _setup_administrator():
    admin = frappe.get_doc("User", "Administrator")
    admin.username = "admin"
    admin.default_workspace = "iPAS Exam"
    admin.save(ignore_permissions=True)
