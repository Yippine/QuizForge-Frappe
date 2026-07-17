# Copyright (c) 2026, Yippine and contributors
# For license information, please see license.txt
"""
quiz_importer.py — CSV/XLSX 雙格式題庫解析器

公開 API（@frappe.whitelist）：
  parse_file(file_url)              → {valid, invalid, warnings}  預覽用
  import_file(file_url, category)   → {success, failed, warnings} 實際匯入

內部函式：
  _read_csv(file_path)  → list[dict]
  _read_xlsx(file_path) → list[dict]
  _validate(row, row_num) → (is_valid, errors, warnings)
  _map_row(row)           → dict（DocType 欄位）
"""

import csv
import io
import os
import re

import frappe
from frappe import _

# ── 欄位對應表 ──────────────────────────────────────────────────────────────

COL_MAP = {
    "題目":    "question_text",
    "題型":    "question_type",
    "選項A":   "option_a",
    "選項B":   "option_b",
    "選項C":   "option_c",
    "選項D":   "option_d",
    # CSV 實際欄位：簡體「确」+ 問號
    "正确答案?": "correct_answer",
    "正確答案?": "correct_answer",   # 繁體帶問號（容錯）
    "正確答案":  "correct_answer",   # 繁體無問號（容錯）
    "正确答案":  "correct_answer",   # 簡體無問號（容錯）
    "解析":    "explanation",
    "分數":    "mark",
    "難度":    "difficulty",
    # 「分類」全值進 topic（如 L111人工智慧概念）；subject 由前綴推導（見 derive_subject）
    "分類":    "topic",
    "主題":    "topic",
    "標籤":    "tags",              # 初級仿真題 / 中級強化題 / 高級挑戰題 → level
    "來源":    "source",
    "出題參考": "source",            # ipas-quiz-complete.csv 實際欄位
}

# 「分類」代碼前綴 → 科目：L11* → 科目1、L12* → 科目2、L13* → 科目3
SUBJECT_PREFIX_RE = re.compile(r"^L1([1-3])")

# 多行文字欄位：匯入時把字面 "\n" token（反斜線+n）與 CRLF 正規化為真正換行符，
# 不讓字面 \n 進資料庫（顯示層另有防禦性處理既有殘留）
MULTILINE_FIELDS = {"question_text", "option_a", "option_b", "option_c", "option_d", "explanation"}


def _normalize_newlines(value):
    return value.replace("\r\n", "\n").replace("\\n", "\n")


def derive_subject(topic_value):
    """由「分類」欄位值前綴推導 subject。

    L11xxx → 科目1；L12xxx → 科目2；L13xxx → 科目3；
    無法辨識前綴 → None（subject 留空）。
    """
    m = SUBJECT_PREFIX_RE.match((topic_value or "").strip())
    return f"科目{m.group(1)}" if m else None

QUESTION_TYPE_MAP = {
    # CSV 實際值（帶「題」字）
    "單選題": "Single Correct",
    "多選題": "Multiple Correct",
    "是非題": "True / False",
    # 簡短形式（容錯）
    "單選":   "Single Correct",
    "多選":   "Multiple Correct",
    "是非":   "True / False",
    # 英文原值直接通過
    "Single Correct":   "Single Correct",
    "Multiple Correct": "Multiple Correct",
    "True / False":     "True / False",
}

DIFFICULTY_MAP = {
    "簡單": "Easy",
    "中等": "Medium",
    "困難": "Hard",
    "Easy":   "Easy",
    "Medium": "Medium",
    "Hard":   "Hard",
}

# REQUIRED_COLS 用 COL_MAP 的 key 集合動態解析（見 _validate）
# 核心必填：題目 + 題型 + 任一正確答案欄位
REQUIRED_FIELD_TARGETS = {"question_text", "question_type", "correct_answer"}
DETECTION_COL = "題目"   # 此欄存在 = 正確格式


# ── 公開 API ─────────────────────────────────────────────────────────────────

@frappe.whitelist()
def parse_file(file_url):
    """
    預覽解析：enqueue 背景 job，立即回傳 job_id。
    前端輪詢 get_parse_result() 取結果（同 import_file 模式，避免 UI 鎖住）。
    """
    job = frappe.enqueue(
        "quizforge.utils.quiz_importer._run_parse",
        queue="short",
        timeout=120,
        file_url=file_url,
        now=False,
    )
    return {"queued": True, "job_id": job.id}


@frappe.whitelist()
def get_parse_result():
    """前端輪詢：取得背景解析結果。"""
    result = frappe.cache().get_value("quiz_parse_done")
    if result:
        frappe.cache().delete_value("quiz_parse_done")
        return {"done": True, **result}
    return {"done": False}


def _run_parse(file_url):
    """背景執行：解析檔案，結果寫入 cache。"""
    try:
        file_path = _resolve_file_path(file_url)
        rows = _read_file(file_path)
        valid_categories = _load_valid_categories()
        valid, invalid, warnings = [], [], []
        for i, row in enumerate(rows, start=2):
            is_valid, errors, warns = _validate(row, i, valid_categories)
            if errors:
                invalid.append({"row_num": i, "errors": errors})
            else:
                mapped = _map_row(row)
                mapped["row_num"] = i
                valid.append(mapped)
            if warns:
                warnings.append({"row_num": i, "messages": warns})
        result = {"valid": valid, "invalid": invalid, "warnings": warnings, "error": None}
    except Exception as e:
        result = {"valid": [], "invalid": [], "warnings": [], "error": str(e)}

    frappe.cache().set_value("quiz_parse_done", result, expires_in_sec=300)
    return result


@frappe.whitelist()
def import_file(file_url, category=None):
    """enqueue 背景 job，以 job.id 為 cache key 隔離每次匯入。"""
    job = frappe.enqueue(
        "quizforge.utils.quiz_importer._run_import",
        queue="long",
        timeout=600,
        file_url=file_url,
        category=category or "",
        now=False,
    )
    return {"queued": True, "job_id": job.id}


def _run_import(file_url, category="", job_id=None):
    """背景執行：去重後 insert，結果以 job_id 為 cache key。"""
    import rq
    _job_id = job_id or rq.get_current_job().id if _safe_rq_job() else "fallback"

    file_path = _resolve_file_path(file_url)
    rows = _read_file(file_path)

    valid_categories = _load_valid_categories()
    success_count = 0
    skipped_count = 0
    failed_count = 0
    all_warnings = []

    for i, row in enumerate(rows, start=2):
        is_valid, errors, warns = _validate(row, i, valid_categories)
        if warns:
            all_warnings.extend([f"第 {i} 行：{w}" for w in warns])

        if errors:
            failed_count += 1
            all_warnings.append(f"第 {i} 行跳過：{'; '.join(errors)}")
            continue

        try:
            mapped = _map_row(row)
            if category:
                mapped["category"] = category

            if mapped.get("category") and mapped["category"] not in valid_categories:
                mapped.pop("category", None)

            # 去重：以 question_text 判斷是否已存在
            q_text = mapped.get("question_text", "").strip()
            if q_text and frappe.db.exists("Question Bank", {"question_text": q_text}):
                skipped_count += 1
                continue

            doc = frappe.new_doc("Question Bank")
            doc.update(mapped)
            doc.insert(ignore_permissions=True)
            success_count += 1
        except Exception as e:
            failed_count += 1
            all_warnings.append(f"第 {i} 行儲存失敗：{str(e)}")

    frappe.db.commit()

    result = {
        "success": success_count,
        "skipped": skipped_count,
        "failed": failed_count,
        "warnings": all_warnings[:50],
    }
    cache_key = f"quiz_import_done_{_job_id}"
    frappe.cache().set_value(cache_key, result, expires_in_sec=3600)
    return result


def _safe_rq_job():
    try:
        import rq
        return rq.get_current_job() is not None
    except Exception:
        return False


@frappe.whitelist()
def get_import_status(job_id=None):
    """前端輪詢：以 job_id 為 key 取結果，避免 singleton race。"""
    if not job_id:
        return {"done": False}
    cache_key = f"quiz_import_done_{job_id}"
    result = frappe.cache().get_value(cache_key)
    if result:
        frappe.cache().delete_value(cache_key)
        return {"done": True, **result}
    return {"done": False}


# ── 舊版同步介面（保留供小批量使用）──────────────────────────────────────────
def _import_file_sync(file_url, category=None):
    """同步版本，僅適合小批量（< 50 筆）。"""
    file_path = _resolve_file_path(file_url)
    rows = _read_file(file_path)

    success_count = 0
    failed_count = 0
    all_warnings = []

    for i, row in enumerate(rows, start=2):
        is_valid, errors, warns = _validate(row, i)
        if warns:
            all_warnings.extend([f"第 {i} 行：{w}" for w in warns])
        if errors:
            failed_count += 1
            continue
        try:
            mapped = _map_row(row)
            if category:
                mapped["category"] = category
            if mapped.get("category") and not frappe.db.exists("Quiz Category Map", mapped["category"]):
                mapped.pop("category", None)
            doc = frappe.new_doc("Question Bank")
            doc.update(mapped)
            doc.insert(ignore_permissions=True)
            success_count += 1
        except Exception as e:
            failed_count += 1
            all_warnings.append(f"第 {i} 行儲存失敗：{str(e)}")

    frappe.db.commit()
    return {
        "success": success_count,
        "failed": failed_count,
        "warnings": all_warnings,
    }


# ── 內部：檔案讀取 ────────────────────────────────────────────────────────────

def _resolve_file_path(file_url):
    """將 Frappe file_url 轉為本地絕對路徑。

    優先從 file_url 路徑前綴直接推算（無 DB query）；
    無法識別時 fallback 至 DB get_value + 雙路徑掃描。
    """
    site_path = frappe.get_site_path()

    # 快速路徑：從 URL 前綴直接推算，避免 DB query 掛起
    if file_url.startswith("/private/files/"):
        path = os.path.join(site_path, "private", "files",
                            os.path.basename(file_url))
        if os.path.exists(path):
            return path
    elif file_url.startswith("/files/"):
        path = os.path.join(site_path, "public", "files",
                            os.path.basename(file_url))
        if os.path.exists(path):
            return path

    # Fallback：DB 查詢 + 雙路徑掃描
    file_name = frappe.db.get_value("File", {"file_url": file_url}, "file_name")
    if not file_name:
        frappe.throw(_(f"找不到檔案記錄：{file_url}"))
    for base in ("public/files", "private/files"):
        path = os.path.join(site_path, base, os.path.basename(file_name))
        if os.path.exists(path):
            return path
    frappe.throw(_(f"檔案不存在於磁碟：{file_name}"))


def _read_file(file_path):
    """依副檔名分派至 CSV 或 XLSX 讀取器。"""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        return _read_csv(file_path)
    elif ext in (".xlsx", ".xls"):
        return _read_xlsx(file_path)
    frappe.throw(_("不支援的檔案格式：{0}，請上傳 .csv 或 .xlsx").format(ext))


def _read_csv(file_path):
    """讀取 CSV，回傳 list[dict]（header → value）。"""
    with open(file_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = [dict(row) for row in reader]
    _check_format(rows, file_path)
    return rows


def _read_xlsx(file_path):
    """讀取 XLSX 第一個工作表，回傳 list[dict]。"""
    from openpyxl import load_workbook
    wb = load_workbook(file_path, read_only=True, data_only=True)
    ws = wb.active
    headers = [str(cell.value).strip() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        row_dict = {headers[i]: (str(v).strip() if v is not None else "") for i, v in enumerate(row)}
        # 跳過全空行
        if any(v for v in row_dict.values()):
            rows.append(row_dict)
    wb.close()
    _check_format(rows, file_path)
    return rows


def _check_format(rows, file_path):
    """偵測欄位格式：DETECTION_COL 存在 = 正確格式。"""
    if not rows:
        frappe.throw(_("檔案為空：{0}").format(os.path.basename(file_path)))
    first_keys = set(rows[0].keys())
    if DETECTION_COL not in first_keys:
        frappe.throw(
            _("格式錯誤：找不到「{0}」欄位。請確認使用標準題庫範本（需含：題目、題型、選項A~D、正確答案）。").format(DETECTION_COL)
        )


# ── 內部：欄位映射 ────────────────────────────────────────────────────────────

def _map_row(row):
    """將原始 dict（中文 key）對映至 Question Bank DocType 欄位。"""
    mapped = {}
    for zh_col, field in COL_MAP.items():
        raw = row.get(zh_col, "").strip()
        if not raw:
            continue

        if field == "question_type":
            mapped[field] = QUESTION_TYPE_MAP.get(raw, raw)
        elif field == "difficulty":
            mapped[field] = DIFFICULTY_MAP.get(raw, "Medium")
        elif field == "mark":
            try:
                mapped[field] = int(raw)
            except ValueError:
                mapped[field] = 1   # 預設 1 分
        elif field in MULTILINE_FIELDS:
            mapped[field] = _normalize_newlines(raw)
        else:
            mapped[field] = raw

    # 必填預設補齊
    if "mark" not in mapped:
        mapped["mark"] = 1
    if "difficulty" not in mapped:
        mapped["difficulty"] = "Medium"

    # subject：由「分類」代碼前綴推導（L11* → 科目1、L12* → 科目2、L13* → 科目3）
    if "subject" not in mapped:
        subject = derive_subject(mapped.get("topic"))
        if subject:
            mapped["subject"] = subject

    return mapped


# ── 內部：驗證 ───────────────────────────────────────────────────────────────

def _load_valid_categories():
    """一次撈所有 Quiz Category Map name，回傳 set（供迴圈 in-memory 檢查）。"""
    rows = frappe.get_all("Quiz Category Map", fields=["name"], ignore_permissions=True)
    return {r["name"] for r in rows}


def _validate(row, row_num, valid_categories=None):
    """
    驗證單列資料。

    Args:
        valid_categories: set of valid Quiz Category Map names。
            保留參數以維持呼叫介面相容；「分類」欄已改映射至 topic +
            subject 前綴推導，不再對 Quiz Category Map 驗證。

    回傳：(is_valid: bool, errors: list[str], warnings: list[str])
    """
    errors = []
    warnings = []

    # 必填欄位：透過 COL_MAP 反查 → 以 mapped field 為目標驗證
    mapped_preview = _map_row(row)
    for target_field in REQUIRED_FIELD_TARGETS:
        if not mapped_preview.get(target_field, ""):
            zh_names = [k for k, v in COL_MAP.items() if v == target_field]
            label = "／".join(zh_names) if zh_names else target_field
            errors.append(f"「{label}」必填")

    # 題型值域
    raw_type = row.get("題型", "").strip()
    if raw_type and raw_type not in QUESTION_TYPE_MAP:
        errors.append(f"「題型」值不合法：{raw_type}（允許：單選題/多選題/是非題）")

    # 難度值域
    raw_diff = row.get("難度", "").strip()
    if raw_diff and raw_diff not in DIFFICULTY_MAP:
        warnings.append(f"「難度」值不認識：{raw_diff}，已自動設為 Medium")

    # 分數數字驗證
    raw_mark = row.get("分數", "").strip()
    if raw_mark:
        try:
            m = int(raw_mark)
            if m <= 0:
                warnings.append(f"「分數」為 {m}，已自動設為 1")
        except ValueError:
            warnings.append(f"「分數」非整數：{raw_mark}，已自動設為 1")

    # 分類 → subject 推導檢查：前綴無法辨識時提醒（subject 將留空）
    raw_cat = row.get("分類", "").strip()
    if raw_cat and not derive_subject(raw_cat):
        warnings.append(f"「分類」{raw_cat} 前綴無法推導科目（預期 L11*/L12*/L13*），subject 將留空")

    is_valid = len(errors) == 0
    return is_valid, errors, warnings
