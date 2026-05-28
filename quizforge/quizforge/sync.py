# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""
sync.py — Question Bank ↔ LMS 三層 Hook 同步

三層架構：
  Layer 1: after_insert / on_update  → push_to_lms()   寫入/更新 LMS Question
  Layer 2: on_trash                  → remove_from_lms() 刪除 LMS Question（可選）
  Layer 3: _writeback()              → 回寫 lms_question_id / sync_status / last_synced_at

公開 Hook（由 hooks.py doc_events 呼叫）：
  on_question_bank_save(doc, method)
  on_question_bank_trash(doc, method)

工具 API（@frappe.whitelist）：
  sync_all_pending()   → 重新同步所有 sync_status = Pending 的題目
"""

import frappe
from frappe import _
from frappe.utils import now_datetime

# ── 題型對映 ─────────────────────────────────────────────────────────────────

# QuizForge question_type → LMS Question type
TYPE_MAP = {
    "Single Correct":   "Choices",
    "Multiple Correct": "Choices",
    "True / False":     "Choices",
}

# QuizForge question_type → LMS multiple flag
MULTIPLE_MAP = {
    "Single Correct":   0,
    "Multiple Correct": 1,
    "True / False":     0,
}

# correct_answer 字母 → option slot index（1-based）
LETTER_IDX = {"A": 1, "B": 2, "C": 3, "D": 4}


# ── Layer 1 & 3：Push to LMS ─────────────────────────────────────────────────

def on_question_bank_save(doc, method):
    """after_insert / on_update Hook 入口。"""
    try:
        _push_to_lms(doc)
    except Exception as e:
        # 不中斷主流程；失敗紀錄至 sync_status
        frappe.log_error(frappe.get_traceback(), f"QuizForge sync failed: {doc.name}")
        _writeback(doc, status="Failed", lms_id=doc.get("lms_question_id"))


def _push_to_lms(doc):
    """建立或更新對應的 LMS Question，並回寫 sync 欄位。"""
    payload = _build_lms_payload(doc)

    existing_id = doc.get("lms_question_id")
    if existing_id and frappe.db.exists("LMS Question", existing_id):
        # 更新現有 LMS Question
        lms_doc = frappe.get_doc("LMS Question", existing_id)
        lms_doc.update(payload)
        lms_doc.save(ignore_permissions=True)
        lms_id = existing_id
    else:
        # 新建 LMS Question
        lms_doc = frappe.new_doc("LMS Question")
        lms_doc.update(payload)
        lms_doc.insert(ignore_permissions=True)
        lms_id = lms_doc.name

    frappe.db.commit()
    _writeback(doc, status="Synced", lms_id=lms_id)


def _build_lms_payload(doc):
    """將 Question Bank 欄位轉換為 LMS Question 欄位字典。"""
    qtype = doc.question_type or "Single Correct"
    lms_type = TYPE_MAP.get(qtype, "Choices")
    multiple = MULTIPLE_MAP.get(qtype, 0)

    payload = {
        "question": doc.question_text or "",
        "type":     lms_type,
        "multiple": multiple,
    }

    # ── True/False 特殊處理 ───────────────────────────────────────────────────
    if qtype == "True / False":
        payload.update({
            "option_1": "True",
            "option_2": "False",
            "option_3": "",
            "option_4": "",
        })
        ans = (doc.correct_answer or "").strip().upper()
        payload["is_correct_1"] = 1 if ans in ("TRUE", "A") else 0
        payload["is_correct_2"] = 1 if ans in ("FALSE", "B") else 0
        payload["is_correct_3"] = 0
        payload["is_correct_4"] = 0
        exp = doc.explanation or ""
        payload["explanation_1"] = exp
        payload["explanation_2"] = exp
        payload["explanation_3"] = ""
        payload["explanation_4"] = ""
        return payload

    # ── Choices（Single / Multiple）────────────────────────────────────────────
    options = [
        doc.get("option_a") or "",
        doc.get("option_b") or "",
        doc.get("option_c") or "",
        doc.get("option_d") or "",
    ]
    for i, opt in enumerate(options, start=1):
        payload[f"option_{i}"] = opt

    # 解析正確答案字母：支援 "A"、"A,B" 等格式
    correct_letters = {
        c.strip().upper()
        for c in (doc.correct_answer or "").split(",")
        if c.strip()
    }
    for letter, idx in LETTER_IDX.items():
        payload[f"is_correct_{idx}"] = 1 if letter in correct_letters else 0

    # 解析欄位：所有選項共用同一解析文字
    exp = doc.explanation or ""
    for i in range(1, 5):
        payload[f"explanation_{i}"] = exp if payload.get(f"is_correct_{i}") else ""

    return payload


# ── Layer 3：回寫 ─────────────────────────────────────────────────────────────

def _writeback(doc, status, lms_id=None):
    """直接 db.set_value 回寫，避免觸發 on_update 遞迴。"""
    updates = {
        "sync_status":    status,
        "last_synced_at": now_datetime(),
    }
    if lms_id:
        updates["lms_question_id"] = lms_id

    frappe.db.set_value(
        "Question Bank",
        doc.name,
        updates,
        update_modified=False,
    )
    # 同步更新 in-memory doc 避免後續使用舊值
    doc.sync_status = status
    doc.last_synced_at = updates["last_synced_at"]
    if lms_id:
        doc.lms_question_id = lms_id


# ── Layer 2：刪除 ─────────────────────────────────────────────────────────────

def on_question_bank_trash(doc, method):
    """on_trash Hook：刪除對應 LMS Question（若存在）。"""
    lms_id = doc.get("lms_question_id")
    if not lms_id:
        return
    try:
        if frappe.db.exists("LMS Question", lms_id):
            frappe.delete_doc("LMS Question", lms_id, ignore_permissions=True)
            frappe.db.commit()
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"QuizForge sync trash failed: {doc.name}")


# ── 工具 API ──────────────────────────────────────────────────────────────────

@frappe.whitelist()
def sync_all_pending():
    """
    重新同步所有 sync_status = Pending 或 Failed 的 Question Bank 題目。
    適合初次部署後批次補同步。
    """
    docs = frappe.get_all(
        "Question Bank",
        filters={"sync_status": ["in", ["Pending", "Failed"]]},
        fields=["name"],
        ignore_permissions=True,
    )
    results = {"synced": 0, "failed": 0}
    for row in docs:
        try:
            doc = frappe.get_doc("Question Bank", row["name"])
            _push_to_lms(doc)
            results["synced"] += 1
        except Exception:
            frappe.log_error(frappe.get_traceback(), f"sync_all_pending: {row['name']}")
            results["failed"] += 1

    frappe.db.commit()
    return results
