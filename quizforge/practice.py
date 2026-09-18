# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""practice.py — 刷題練習引擎 whitelist API

公開 API（@frappe.whitelist）：
  get_practice_options()   → 科目/難度/題數選項 + 可用題數矩陣
  start_session(...)       → 建立練習場次並抽題（回傳不含答案）
  get_session(session)     → 進行中回題目+剩餘秒數；已結束回 summary
  submit_session(...)      → 評分並回傳逐題結果（此時才含答案/解析）
  get_leaderboard(...)     → 累積排行榜（僅計 Submitted 場次）

安全律：
  - 答案（correct_answer/explanation/is_correct）僅存 DB，作答中絕不回傳
  - 不信任 client 傳入的分數/時間，一律 server 端計算
  - 寫入一律 server 端 ignore_permissions（LMS Student 無 create/write 權限）
"""

import json
import random
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import get_datetime, now_datetime

# 逾時寬限秒數（網路延遲容忍）
GRACE_SECONDS = 30

# 前端快選題數（後端不限定於此：任意 >0 且 ≤ 庫存 的題數皆可）
ALLOWED_COUNTS = [20, 50]

# 「全部」選項的內部值：空字串
LEVEL_FIELD = "tags"   # level 存的是 Question Bank.tags 值


# ── 純函式（單元測試對象）──────────────────────────────────────────────────


def normalize_answer(answer):
    """答案正規化：去空白、轉大寫。None → 空字串。"""
    return (answer or "").strip().upper()


def is_answer_correct(user_answer, correct_answer):
    """單選/是非比對：大小寫寬容；未作答（None/空）一律算錯。"""
    ua = normalize_answer(user_answer)
    ca = normalize_answer(correct_answer)
    return bool(ua) and bool(ca) and ua == ca


def is_session_expired(started_at, duration_minutes, now, grace_seconds=GRACE_SECONDS):
    """逾時判定：now > started_at + duration + 寬限。"""
    deadline = get_datetime(started_at) + timedelta(
        minutes=int(duration_minutes), seconds=grace_seconds
    )
    return get_datetime(now) > deadline


def build_availability(rows):
    """subject × level 可用題數矩陣聚合。

    每筆 row（subject/level/cnt）需累加至四個桶：
    (subject|level)、(全部|level)、(subject|全部)、(全部|全部)。
    subject/level 為空字串（或 None）時，該軸的「自身桶」與「全部桶」
    是同一個 key —— 用 set 去重，確保同一筆記錄對每個 key 只累加一次。
    """
    availability = {}
    for r in rows:
        subject = r.get("subject") or ""
        level = r.get("level") or ""
        cnt = r.get("cnt") or 0
        for s in {"", subject}:
            for lv in {"", level}:
                key = f"{s}|{lv}"
                availability[key] = availability.get(key, 0) + cnt
    return availability


def filter_valid_answers(answers, valid_seqs):
    """子集完整性：只保留屬於本場次 seq 的作答，多餘的忽略。

    answers key 可能是 int 或 str，一律正規化為 int。
    """
    filtered = {}
    for key, value in (answers or {}).items():
        try:
            seq = int(key)
        except (TypeError, ValueError):
            continue
        if seq in valid_seqs:
            filtered[seq] = value
    return filtered


# ── 內部輔助 ─────────────────────────────────────────────────────────────────


def _require_login():
    if frappe.session.user == "Guest":
        frappe.throw(_("請先登入後再開始練習"), frappe.PermissionError)


def _get_owned_session(session, for_update=False):
    """取得場次並驗證 owner（僅本人可存取）。for_update：鎖列防並發重複提交。"""
    if not session or not frappe.db.exists("Practice Session", session):
        frappe.throw(_("找不到練習場次：{0}").format(session))
    doc = frappe.get_doc("Practice Session", session, for_update=for_update)
    if doc.user != frappe.session.user:
        frappe.throw(_("您沒有權限存取此練習場次"), frappe.PermissionError)
    return doc


def _question_filters(subject=None, level=None):
    filters = {"is_active": 1}
    if subject:
        filters["subject"] = subject
    if level:
        filters[LEVEL_FIELD] = level
    return filters


def _public_question(row):
    """作答中可見的題目欄位（絕不含 correct_answer/is_correct/explanation）。"""
    return {
        "seq": row.seq,
        "question_text": row.question_text,
        "option_a": row.option_a,
        "option_b": row.option_b,
        "option_c": row.option_c,
        "option_d": row.option_d,
    }


def _review_question(row):
    """結束後（submit/summary）可見的逐題結果。"""
    return {
        **_public_question(row),
        "user_answer": row.user_answer,
        "correct_answer": row.correct_answer,
        "is_correct": row.is_correct,
        "marks": row.marks,
        "explanation": row.explanation,
    }


def _session_summary(doc):
    return {
        "session": doc.name,
        "status": doc.status,
        "subject": doc.subject,
        "level": doc.level,
        "question_count": doc.question_count,
        "duration_minutes": doc.duration_minutes,
        "started_at": doc.started_at,
        "submitted_at": doc.submitted_at,
        "score": doc.score,
        "total_marks": doc.total_marks,
        "percentage": doc.percentage,
        "questions": [_review_question(q) for q in doc.questions],
    }


# ── 公開 API ─────────────────────────────────────────────────────────────────


@frappe.whitelist()
def get_practice_options():
    """回傳前端練習設定選項：科目、難度層級、題數、可用題數矩陣。"""
    _require_login()

    total = frappe.db.count("Question Bank", {"is_active": 1})

    subject_rows = frappe.db.sql(
        """
        SELECT COALESCE(subject, '') AS subject, COUNT(*) AS cnt
        FROM `tabQuestion Bank`
        WHERE is_active = 1 AND COALESCE(subject, '') != ''
        GROUP BY subject ORDER BY subject
        """,
        as_dict=True,
    )
    subjects = [{"value": "", "label": "全部", "count": total}] + [
        {"value": r.subject, "label": r.subject, "count": r.cnt} for r in subject_rows
    ]

    level_rows = frappe.db.sql(
        """
        SELECT COALESCE(tags, '') AS level, COUNT(*) AS cnt
        FROM `tabQuestion Bank`
        WHERE is_active = 1 AND COALESCE(tags, '') != ''
        GROUP BY tags ORDER BY tags
        """,
        as_dict=True,
    )
    levels = [{"value": "", "label": "全部", "count": total}] + [
        {"value": r.level, "label": r.level, "count": r.cnt} for r in level_rows
    ]

    # 可用題數矩陣：subject × level 每個組合的庫存題數（前端擋「題數 > 庫存」）
    matrix_rows = frappe.db.sql(
        """
        SELECT COALESCE(subject, '') AS subject,
               COALESCE(tags, '') AS level,
               COUNT(*) AS cnt
        FROM `tabQuestion Bank`
        WHERE is_active = 1
        GROUP BY COALESCE(subject, ''), COALESCE(tags, '')
        """,
        as_dict=True,
    )
    availability = build_availability(matrix_rows)

    return {
        "subjects": subjects,
        "levels": levels,
        "counts": ALLOWED_COUNTS,
        "availability": availability,   # key = "subject|level"（空字串 = 全部）
    }


@frappe.whitelist()
def start_session(subject=None, level=None, question_count=20, duration_minutes=30):
    """建立練習場次：抽題 + 快照。回傳絕不含 correct_answer/explanation。"""
    _require_login()

    question_count = frappe.utils.cint(question_count)
    duration_minutes = frappe.utils.cint(duration_minutes)
    if question_count <= 0:
        frappe.throw(_("題數必須大於 0"))
    if duration_minutes <= 0:
        frappe.throw(_("作答時間必須大於 0 分鐘"))

    pool = frappe.get_all(
        "Question Bank",
        filters=_question_filters(subject, level),
        pluck="name",
        limit=0,
        ignore_permissions=True,
    )
    if len(pool) < question_count:
        frappe.throw(
            _("庫存題數不足：目前條件下僅 {0} 題，無法抽 {1} 題").format(
                len(pool), question_count
            )
        )

    # 單場進行制：同一 user 既有 In Progress 場次一律先標 Expired
    stale = frappe.get_all(
        "Practice Session",
        filters={"user": frappe.session.user, "status": "In Progress"},
        pluck="name",
        ignore_permissions=True,
    )
    for name in stale:
        frappe.db.set_value("Practice Session", name, "status", "Expired")

    # 只抽 name，再回查被抽中的題目內容（避免整池長文字欄位全載入）
    picked_names = random.sample(pool, question_count)
    by_name = {
        q.name: q
        for q in frappe.get_all(
            "Question Bank",
            filters={"name": ["in", picked_names]},
            fields=[
                "name", "question_text", "option_a", "option_b",
                "option_c", "option_d", "correct_answer", "explanation", "mark",
            ],
            limit=0,
            ignore_permissions=True,
        )
    }
    picked = [by_name[n] for n in picked_names]
    started_at = now_datetime()

    doc = frappe.get_doc({
        "doctype": "Practice Session",
        "user": frappe.session.user,
        "subject": subject or "",
        "level": level or "",
        "question_count": question_count,
        "duration_minutes": duration_minutes,
        "started_at": started_at,
        "status": "In Progress",
    })
    for i, q in enumerate(picked, start=1):
        doc.append("questions", {
            "question_bank": q.name,
            "seq": i,
            "question_text": q.question_text,
            "option_a": q.option_a,
            "option_b": q.option_b,
            "option_c": q.option_c,
            "option_d": q.option_d,
            "correct_answer": q.correct_answer,
            "explanation": q.explanation,
            "marks": q.mark or 1,
        })
    doc.insert(ignore_permissions=True)

    return {
        "session": doc.name,
        "duration_minutes": duration_minutes,
        "started_at": started_at,
        "questions": [_public_question(q) for q in doc.questions],
    }


@frappe.whitelist()
def get_session(session):
    """進行中：回題目（無答案）+ 剩餘秒數；已結束：回 summary。"""
    _require_login()
    doc = _get_owned_session(session)

    if doc.status == "In Progress":
        deadline = get_datetime(doc.started_at) + timedelta(
            minutes=doc.duration_minutes
        )
        remaining = int((deadline - now_datetime()).total_seconds())
        return {
            "session": doc.name,
            "status": doc.status,
            "subject": doc.subject,
            "level": doc.level,
            "duration_minutes": doc.duration_minutes,
            "started_at": doc.started_at,
            "remaining_seconds": max(0, remaining),
            "questions": [_public_question(q) for q in doc.questions],
        }

    return _session_summary(doc)


@frappe.whitelist()
def submit_session(session, answers):
    """提交作答並評分。answers = {seq: "A", ...}（JSON 字串或 dict）。"""
    _require_login()
    doc = _get_owned_session(session, for_update=True)

    if doc.status != "In Progress":
        frappe.throw(_("此場次已結束（狀態：{0}），不可重複提交").format(doc.status))

    if isinstance(answers, str):
        try:
            answers = json.loads(answers)
        except (json.JSONDecodeError, ValueError):
            frappe.throw(_("answers 格式錯誤，需為 JSON 物件"))
    if not isinstance(answers, dict):
        frappe.throw(_("answers 格式錯誤，需為 JSON 物件"))

    now = now_datetime()
    expired = is_session_expired(doc.started_at, doc.duration_minutes, now)

    valid_seqs = {q.seq for q in doc.questions}
    answers = filter_valid_answers(answers, valid_seqs)

    score = 0.0
    total_marks = 0.0
    for q in doc.questions:
        q.user_answer = normalize_answer(answers.get(q.seq)) or None
        q.is_correct = 1 if is_answer_correct(q.user_answer, q.correct_answer) else 0
        marks = q.marks or 0
        total_marks += marks
        if q.is_correct:
            score += marks

    doc.score = score
    doc.total_marks = total_marks
    doc.percentage = (score / total_marks * 100) if total_marks else 0
    doc.submitted_at = now
    doc.status = "Expired" if expired else "Submitted"
    doc.save(ignore_permissions=True)

    return _session_summary(doc)


@frappe.whitelist()
def get_leaderboard(subject=None, level=None, limit=50):
    """累積排行榜：僅計 Submitted 場次，依累積得分排序，附目前使用者名次。"""
    _require_login()
    limit = frappe.utils.cint(limit) or 50

    conditions = ["ps.status = 'Submitted'"]
    values = {}
    if subject:
        conditions.append("ps.subject = %(subject)s")
        values["subject"] = subject
    if level:
        conditions.append("ps.level = %(level)s")
        values["level"] = level

    rows = frappe.db.sql(
        f"""
        SELECT ps.user,
               u.full_name,
               SUM(ps.score) AS total_score,
               SUM(ps.total_marks) AS total_marks,
               COUNT(ps.name) AS sessions,
               CASE WHEN SUM(ps.total_marks) > 0
                    THEN ROUND(SUM(ps.score) / SUM(ps.total_marks) * 100, 2)
                    ELSE 0 END AS accuracy
        FROM `tabPractice Session` ps
        LEFT JOIN `tabUser` u ON u.name = ps.user
        WHERE {" AND ".join(conditions)}
        GROUP BY ps.user
        ORDER BY total_score DESC, accuracy DESC, sessions ASC, ps.user ASC
        """,
        values,
        as_dict=True,
    )

    me = None
    for rank, row in enumerate(rows, start=1):
        row.rank = rank
        row.is_me = row.user == frappe.session.user
        if row.is_me:
            me = row
        # 隱私：不對其他學員外洩登入 email
        row.display_name = row.full_name or _("學員")
        del row["user"]

    return {
        "leaderboard": rows[:limit],
        "me": me,   # None = 尚無 Submitted 場次
    }
