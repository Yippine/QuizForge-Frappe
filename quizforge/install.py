import frappe


def after_install():
    """新站安裝 quizforge app 後自動執行的初始化設定。"""
    _setup_system_settings()
    _setup_administrator()
    frappe.db.commit()


def _setup_system_settings():
    ss = frappe.get_single("System Settings")
    ss.allow_login_using_user_name = 1
    ss.save(ignore_permissions=True)


def _setup_administrator():
    admin = frappe.get_doc("User", "Administrator")
    admin.username = "admin"
    admin.default_workspace = "QuizForge"
    admin.save(ignore_permissions=True)
