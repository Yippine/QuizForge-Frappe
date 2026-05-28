// Copyright (c) 2026, Yippine and contributors
// For license information, please see license.txt

frappe.pages["bank-import"].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: "題庫匯入",
    single_column: true,
  });

  // FileUploader 是 lazy bundle，需先載入
  frappe.require("file_uploader.bundle.js", function () {
    _init_page(wrapper, page);
  });
};

function _init_page(wrapper, page) {

  // ── 狀態 ──────────────────────────────────────────────
  let uploaded_file_url = null;
  let preview_valid = [];

  // ── 版面 ──────────────────────────────────────────────
  const $body = $(wrapper).find(".page-content");
  $body.html(`
    <div class="container" style="max-width:860px; padding:24px 0;">

      <!-- Step 1: 上傳 -->
      <div class="card mb-4" id="step-upload">
        <div class="card-header"><strong>Step 1：選擇檔案（.csv / .xlsx）</strong></div>
        <div class="card-body">
          <div id="upload-area"></div>
          <p class="text-muted small mt-2">
            必要欄位：題目、題型、正確答案。選填：選項A~D、解析、分數、難度、分類、主題、標籤、來源
          </p>
        </div>
      </div>

      <!-- Step 2: 預覽 -->
      <div class="card mb-4 d-none" id="step-preview">
        <div class="card-header"><strong>Step 2：解析預覽</strong></div>
        <div class="card-body">
          <div id="preview-summary" class="mb-3"></div>
          <div id="preview-warnings" class="mb-3"></div>
          <div id="preview-invalid" class="mb-3"></div>
          <div id="preview-table-wrap" class="table-responsive"></div>
        </div>
      </div>

      <!-- Step 3: 匯入 -->
      <div class="card mb-4 d-none" id="step-import">
        <div class="card-header"><strong>Step 3：確認匯入</strong></div>
        <div class="card-body">
          <div class="form-group row align-items-center">
            <label class="col-sm-3 col-form-label">覆蓋分類（選填）</label>
            <div class="col-sm-5">
              <input type="text" id="override-category" class="form-control"
                placeholder="留空 = 使用檔案內 分類 欄位">
            </div>
          </div>
          <button class="btn btn-primary" id="btn-import">
            <i class="fa fa-upload mr-1"></i>確認匯入
          </button>
          <button class="btn btn-default ml-2" id="btn-reset">重新選擇</button>
        </div>
      </div>

      <!-- Step 4: 結果 -->
      <div class="card mb-4 d-none" id="step-result">
        <div class="card-header"><strong>匯入結果</strong></div>
        <div class="card-body">
          <div id="result-content"></div>
          <button class="btn btn-default mt-3" id="btn-new-import">繼續匯入</button>
        </div>
      </div>

    </div>
  `);

  // ── FileUploader ──────────────────────────────────────
  const uploader = new frappe.ui.FileUploader({
    wrapper: $body.find("#upload-area")[0],
    allow_multiple: false,
    restrictions: {
      allowed_file_types: [".csv", ".xlsx", ".xls"],
    },
    on_success: function (file_doc) {
      uploaded_file_url = file_doc.file_url;
      _do_parse(uploaded_file_url);
    },
  });

  // ── 解析預覽（enqueue 模式，不鎖畫面）──────────────────
  function _do_parse(file_url) {
    // 非鎖畫面的輕量提示
    $body.find("#step-preview").addClass("d-none");
    $body.find("#upload-area").after(
      '<div id="parse-loading" class="text-muted mt-3">' +
      '<i class="fa fa-spinner fa-spin mr-1"></i>解析中，請稍候…</div>'
    );

    frappe.call({
      method: "quizforge.utils.quiz_importer.parse_file",
      args: { file_url: file_url },
      freeze: false,        // ← 不鎖畫面
      callback: function (r) {
        if (r.exc || !r.message) {
          $body.find("#parse-loading").remove();
          console.error("[bank-import] parse_file failed:", r.exc);
          frappe.msgprint({ title: "排程失敗", message: String(r.exc || "未知錯誤"), indicator: "red" });
          return;
        }
        const { queued, job_id } = r.message;
        if (queued) {
          _poll_parse(job_id, 0);
        } else {
          // fallback：同步回傳（不應發生）
          $body.find("#parse-loading").remove();
          _render_preview(r.message.valid, r.message.invalid, r.message.warnings);
        }
      },
      error: function () {
        $body.find("#parse-loading").remove();
        frappe.msgprint({ title: "網路錯誤", message: "無法連線至伺服器，請重新整理頁面。", indicator: "red" });
      },
    });
  }

  function _poll_parse(job_id, attempt) {
    if (attempt > 40) {   // 最多 40 × 3s = 120s
      $body.find("#parse-loading").remove();
      frappe.msgprint({ title: "解析超時", message: "背景解析超過 2 分鐘，請確認檔案格式並重試。", indicator: "red" });
      return;
    }
    setTimeout(function () {
      frappe.call({
        method: "quizforge.utils.quiz_importer.get_parse_result",
        freeze: false,
        callback: function (r) {
          if (r.exc || !r.message) { _poll_parse(job_id, attempt + 1); return; }
          const res = r.message;
          if (res.done) {
            $body.find("#parse-loading").remove();
            if (res.error) {
              frappe.msgprint({ title: "解析錯誤", message: frappe.utils.escape_html(res.error), indicator: "red" });
              return;
            }
            preview_valid = res.valid;
            _render_preview(res.valid, res.invalid, res.warnings);
          } else {
            _poll_parse(job_id, attempt + 1);
          }
        },
      });
    }, 3000);
  }

  function _render_preview(valid, invalid, warnings) {
    // 摘要
    $body.find("#preview-summary").html(`
      <div class="row">
        <div class="col-md-4">
          <div class="stat-box text-success border rounded p-3 text-center">
            <div style="font-size:2rem;font-weight:bold">${valid.length}</div>
            <div>可匯入</div>
          </div>
        </div>
        <div class="col-md-4">
          <div class="stat-box text-danger border rounded p-3 text-center">
            <div style="font-size:2rem;font-weight:bold">${invalid.length}</div>
            <div>格式錯誤（跳過）</div>
          </div>
        </div>
        <div class="col-md-4">
          <div class="stat-box text-warning border rounded p-3 text-center">
            <div style="font-size:2rem;font-weight:bold">${warnings.length}</div>
            <div>警告</div>
          </div>
        </div>
      </div>
    `);

    // 警告列表
    if (warnings.length) {
      const items = warnings
        .map((w) => `<li>第 ${w.row_num} 行：${w.messages.join("；")}</li>`)
        .join("");
      $body.find("#preview-warnings").html(
        `<div class="alert alert-warning"><strong>警告</strong><ul class="mb-0 mt-1">${items}</ul></div>`
      );
    }

    // 錯誤列表
    if (invalid.length) {
      const items = invalid
        .map((e) => `<li>第 ${e.row_num} 行：${e.errors.join("；")}</li>`)
        .join("");
      $body.find("#preview-invalid").html(
        `<div class="alert alert-danger"><strong>格式錯誤（將跳過）</strong><ul class="mb-0 mt-1">${items}</ul></div>`
      );
    }

    // 預覽表格（前 20 筆）
    if (valid.length) {
      const preview = valid.slice(0, 20);
      const rows = preview
        .map(
          (r) => `
          <tr>
            <td>${r.row_num}</td>
            <td style="max-width:240px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis"
                title="${frappe.utils.escape_html(r.question_text || "")}">${frappe.utils.escape_html((r.question_text || "").substring(0, 40))}${(r.question_text || "").length > 40 ? "…" : ""}</td>
            <td>${r.question_type || ""}</td>
            <td>${r.difficulty || ""}</td>
            <td>${r.correct_answer || ""}</td>
            <td>${r.mark || 1}</td>
            <td>${r.category || ""}</td>
          </tr>`
        )
        .join("");

      $body.find("#preview-table-wrap").html(`
        <p class="text-muted small">顯示前 ${preview.length} 筆（共 ${valid.length} 筆有效資料）</p>
        <table class="table table-bordered table-sm">
          <thead class="thead-light">
            <tr><th>行</th><th>題目</th><th>題型</th><th>難度</th><th>答案</th><th>分</th><th>分類</th></tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      `);
    }

    // 顯示 Step 2 + Step 3
    $body.find("#step-preview").removeClass("d-none");
    if (valid.length > 0) {
      $body.find("#step-import").removeClass("d-none");
    }
  }

  // ── 匯入（背景 job + 輪詢，不鎖畫面）──────────────────────
  $body.on("click", "#btn-import", function () {
    if (!uploaded_file_url) return;
    const override_cat = $body.find("#override-category").val().trim();

    frappe.confirm(
      `確定匯入 <strong>${preview_valid.length}</strong> 筆有效題目？（大批量會在背景執行）`,
      function () {
        // 非鎖畫面：在按鈕旁顯示 spinner
        $("#btn-import").prop("disabled", true).html(
          '<i class="fa fa-spinner fa-spin mr-1"></i>排入佇列…'
        );
        frappe.call({
          method: "quizforge.utils.quiz_importer.import_file",
          freeze: false,
          args: {
            file_url: uploaded_file_url,
            category: override_cat || null,
          },
          callback: function (r) {
            if (r.exc || !r.message) {
              $("#btn-import").prop("disabled", false).html('<i class="fa fa-upload mr-1"></i>確認匯入');
              return;
            }
            const { queued, job_id } = r.message;
            if (queued) {
              $("#btn-import").html('<i class="fa fa-spinner fa-spin mr-1"></i>背景匯入中…');
              _poll_import(0, job_id);
            } else {
              $("#btn-import").prop("disabled", false).html('<i class="fa fa-upload mr-1"></i>確認匯入');
              _render_result(r.message);
            }
          },
          error: function () {
            $("#btn-import").prop("disabled", false).html('<i class="fa fa-upload mr-1"></i>確認匯入');
          },
        });
      }
    );
  });

  function _poll_import(attempt, job_id) {
    if (attempt > 120) {   // 最多等 120 × 3s = 6 分鐘
      $("#btn-import").prop("disabled", false).html('<i class="fa fa-upload mr-1"></i>確認匯入');
      frappe.msgprint({
        title: "匯入逾時",
        message: "背景 job 超過 6 分鐘未回應。<br>請至 <a href='/app/question-bank'>Question Bank</a> 確認實際匯入筆數，或重試。",
        indicator: "orange",
      });
      return;
    }
    setTimeout(function () {
      frappe.call({
        method: "quizforge.utils.quiz_importer.get_import_status",
        args: { job_id: job_id },
        freeze: false,
        callback: function (r) {
          if (r.exc || !r.message) { _poll_import(attempt + 1, job_id); return; }
          const res = r.message;
          if (res.done) {
            $("#btn-import").prop("disabled", false).html('<i class="fa fa-upload mr-1"></i>確認匯入');
            _render_result(res);
          } else {
            const pct = Math.min(30 + attempt, 95);
            $("#btn-import").html(`<i class="fa fa-spinner fa-spin mr-1"></i>匯入中 ${pct}%…`);
            _poll_import(attempt + 1, job_id);
          }
        },
      });
    }, 3000);
  }

  function _render_result(result) {
    const { success, skipped = 0, failed, warnings } = result;
    let html = `
      <div class="row mb-3">
        <div class="col-md-4">
          <div class="alert alert-success mb-0">
            <strong>✅ 成功匯入：${success} 筆</strong>
          </div>
        </div>
        <div class="col-md-4">
          <div class="alert alert-info mb-0">
            <strong>⏭ 已存在跳過：${skipped} 筆</strong>
          </div>
        </div>
        <div class="col-md-4">
          <div class="alert alert-${failed > 0 ? "danger" : "secondary"} mb-0">
            <strong>${failed > 0 ? "❌" : "—"} 失敗：${failed} 筆</strong>
          </div>
        </div>
      </div>
    `;
    if (warnings && warnings.length) {
      const items = warnings.map((w) => `<li>${frappe.utils.escape_html(w)}</li>`).join("");
      html += `<div class="alert alert-warning"><strong>備註</strong><ul class="mb-0 mt-1">${items}</ul></div>`;
    }
    if (success > 0) {
      html += `<a href="/app/question-bank" class="btn btn-sm btn-outline-primary mt-2">
        前往 Question Bank 查看 →
      </a>`;
    }
    $body.find("#result-content").html(html);
    $body.find("#step-result").removeClass("d-none");
    $body.find("#step-import").addClass("d-none");
  }

  // ── 重置 ──────────────────────────────────────────────
  function _reset() {
    uploaded_file_url = null;
    preview_valid = [];
    $body.find("#step-preview, #step-import, #step-result").addClass("d-none");
    $body.find("#preview-summary, #preview-warnings, #preview-invalid, #preview-table-wrap").html("");
    $body.find("#override-category").val("");
    // 重新掛載 uploader
    $body.find("#upload-area").html("");
    new frappe.ui.FileUploader({
      wrapper: $body.find("#upload-area")[0],
      allow_multiple: false,
      restrictions: { allowed_file_types: [".csv", ".xlsx", ".xls"] },
      on_success: function (file_doc) {
        uploaded_file_url = file_doc.file_url;
        _do_parse(uploaded_file_url);
      },
    });
  }

  $body.on("click", "#btn-reset, #btn-new-import", _reset);
}
