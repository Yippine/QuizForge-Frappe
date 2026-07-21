app_name = "quizforge"
app_title = "QuizForge"
app_publisher = "Yippine"
app_description = "Frappe-based quiz and question bank management system"
app_email = "Olange.stone@gmail.com"
app_license = "mit"

# Fixtures（Workspace + Quiz Category Map + 預設學員帳號）
fixtures = [
    {
        # Workspace — iPAS Exam（唯一入口，public=1）+ QuizForge（隱不刪）
        # + 需持久化 public=0 的原生 Workspace 名單（S3：原生全隱不刪）
        "dt": "Workspace",
        "filters": [["name", "in", [
            # 白名單（public=1）
            "iPAS Exam",
            # 自家舊 Workspace（public=0，隱不刪）
            "QuizForge",
            # 原生 Workspace（public=0，隱不刪）
            "Exam Pro",       # exampro
            "Learning",       # lms
            "Users",          # frappe/Core
            "Website",        # frappe/Website
            "Tools",          # frappe/Automation
            "Integrations",   # frappe/Integrations
            "Welcome Workspace",  # frappe/Core
            "Build",          # frappe/Core
        ]]],
    },
    {
        "dt": "Quiz Category Map",
    },
    {
        "dt": "User",
        "filters": [["name", "=", "yippine@leosys.com"]],
    },
]

# Boot Session（S3 唯一入口：Workspace 白名單動態同步，Layer B）
boot_session = "quizforge.setup.boot_session.boot_session"

# Apps
# ------------------

# required_apps = []

# 登入後導流：System User 無 default_workspace 時由 get_default_path()
# （System Settings.default_app=quizforge → add_to_apps_screen.route）導向 iPAS Exam
# v15 desk 路由 = /app/{workspace-slug}（slug 全小寫）
home_page = "app/ipas-exam"

# 根路徑 "/" 強制導向 /app（Desk）：其他 app（如 LMS）在 website route "" 註冊了
# 自己的首頁，優先序高於 home_page hook，導致根路徑被搶走。website_redirects 在
# frappe.website.path_resolver.PathResolver.resolve() 一開始就呼叫
# resolve_redirect()（早於任何 route/page 解析），是唯一能在 route 解析前
# 攔截 "/" 的官方機制。source "/" 經 path_resolver 的 path.strip("/ ") 處理後
# 會比對空字串，只精準命中根路徑，不影響其他頁面。
website_redirects = [
    {"source": "/", "target": "/app"},
]

# Each item in the list will be shown as an app in the apps page
add_to_apps_screen = [
    {
        "name": "quizforge",
        "title": "iPAS Exam",
        "route": "/app/ipas-exam",
    }
]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/quizforge/css/quizforge.css"
# app_include_js = "/assets/quizforge/js/quizforge.js"

# include js, css files in header of web template
# web_include_css = "/assets/quizforge/css/quizforge.css"
# web_include_js = "/assets/quizforge/js/quizforge.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "quizforge/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "quizforge/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "quizforge.utils.jinja_methods",
# 	"filters": "quizforge.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "quizforge.install.before_install"
after_install = "quizforge.install.after_install"

# zh-TW Layer D：sites/assets/locale 重建後補回 zh_TW 空 .mo stub
# （阻斷 gettext zh_TW → 簡體 zh.mo fallback，冪等僅補缺），見 setup/i18n.py
after_migrate = "quizforge.setup.i18n.after_migrate"

# Uninstallation
# ------------

# before_uninstall = "quizforge.uninstall.before_uninstall"
# after_uninstall = "quizforge.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "quizforge.utils.before_app_install"
# after_app_install = "quizforge.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "quizforge.utils.before_app_uninstall"
# after_app_uninstall = "quizforge.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "quizforge.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
    "Question Bank": {
        "after_insert": "quizforge.quizforge.sync.on_question_bank_save",
        "on_update":    "quizforge.quizforge.sync.on_question_bank_save",
        "on_trash":     "quizforge.quizforge.sync.on_question_bank_trash",
    }
}

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"quizforge.tasks.all"
# 	],
# 	"daily": [
# 		"quizforge.tasks.daily"
# 	],
# 	"hourly": [
# 		"quizforge.tasks.hourly"
# 	],
# 	"weekly": [
# 		"quizforge.tasks.weekly"
# 	],
# 	"monthly": [
# 		"quizforge.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "quizforge.install.before_tests"

# Overriding Methods
# ------------------------------

# /apps 相關 API 只顯示 quizforge（System Manager 放行），見 setup/app_filter.py
override_whitelisted_methods = {
    "frappe.apps.get_apps": "quizforge.setup.app_filter.get_apps",
}

#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "quizforge.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "quizforge.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["quizforge.utils.before_request"]
# after_request = ["quizforge.utils.after_request"]

# Job Events
# ----------
# before_job = ["quizforge.utils.before_job"]
# after_job = ["quizforge.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"quizforge.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

