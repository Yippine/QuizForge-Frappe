import frappe

def run():
    if not frappe.db.exists("Workspace", "QuizForge"):
        ws = frappe.new_doc("Workspace")
        ws.label = "QuizForge"
        ws.title = "QuizForge"
        ws.module = "QuizForge"
        ws.icon = "book"
        ws.is_standard = 0
        ws.insert(set_name="QuizForge", ignore_permissions=True)
        frappe.db.commit()
        print("Workspace QuizForge created")
    else:
        print("Workspace QuizForge already exists")
