# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class QuestionBank(Document):
    def before_save(self):
        # sync_status 初始化
        if not self.sync_status:
            self.sync_status = "Pending"
