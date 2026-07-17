// Copyright (c) 2026, Yippine and contributors
// For license information, please see license.txt

frappe.pages["practice-result"].on_page_load = function (wrapper) {
  frappe.ui.make_app_page({
    parent: wrapper,
    title: "測驗成績",
    single_column: true,
  });

  const $body = $(wrapper).find(".page-content");
  const esc = frappe.utils.escape_html;

  // 先 escape 再轉換行（防 XSS）：字面 "\n" token 與真正換行符都轉 <br>
  function fmt_multiline(text) {
    return esc(String(text == null ? "" : text))
      .replace(/\\n/g, "<br>")
      .replace(/\n/g, "<br>");
  }

  const STATUS_LABEL = {
    Submitted: { text: "已完成", cls: "badge-success" },
    Expired: { text: "逾時", cls: "badge-warning" },
  };

  // ── State Closure ─────────────────────────────────────
  let state = {
    session: null,
    summary: null,
  };

  // ── 協調層 ────────────────────────────────────────────
  function _init_page() {
    state.session =
      (frappe.route_options && frappe.route_options.session) ||
      localStorage.getItem("qf_active_session") ||
      null;
    frappe.route_options = {};

    if (!state.session) {
      _render_empty("找不到成績場次。");
      return;
    }

    _load_session()
      .then(function (r) {
        const m = r.message;
        if (m.status === "In Progress") {
          // 場次尚未結束 → 回作答頁
          frappe.route_options = { session: state.session };
          frappe.set_route("practice-exam");
          return;
        }
        state.summary = m;
        _render_result();
      })
      .catch(function () {
        _render_empty("成績載入失敗（場次可能不存在或無權限）。");
      });
  }

  // ── 資料層 ────────────────────────────────────────────
  function _load_session() {
    return frappe.call({
      method: "quizforge.practice.get_session",
      freeze: false,
      args: { session: state.session },
    });
  }

  // ── 渲染層 ────────────────────────────────────────────
  function _render_empty(msg) {
    $body.html(`
      <div class="container" style="max-width:760px;padding:24px 0;">
        <div class="card">
          <div class="card-body text-center">
            <p class="mb-3">${esc(msg)}</p>
            <button class="btn btn-primary" id="btn-retry">前往開始練習</button>
          </div>
        </div>
      </div>
    `);
  }

  function _format_elapsed(m) {
    if (!m.started_at || !m.submitted_at) return "—";
    const start = frappe.datetime.str_to_obj(m.started_at);
    const end = frappe.datetime.str_to_obj(m.submitted_at);
    const secs = Math.max(0, Math.round((end - start) / 1000));
    return `${Math.floor(secs / 60)} 分 ${secs % 60} 秒`;
  }

  function _render_result() {
    const m = state.summary;
    const st = STATUS_LABEL[m.status] || { text: m.status, cls: "badge-secondary" };
    const pct = Math.round((m.percentage || 0) * 10) / 10;

    const filters = [];
    if (m.subject) filters.push(esc(m.subject));
    if (m.level) filters.push(esc(m.level));

    $body.html(`
      <div class="container" style="max-width:860px;padding:24px 0;">

        <div class="card mb-4">
          <div class="card-body">
            <div class="d-flex justify-content-between align-items-center mb-3">
              <h4 class="mb-0">測驗成績${filters.length ? `<small class="text-muted ml-2">${filters.join("／")}</small>` : ""}</h4>
              <span class="badge ${st.cls}" style="font-size:0.9rem;">${esc(st.text)}</span>
            </div>
            <div class="row text-center">
              <div class="col-md-4">
                <div class="border rounded p-3">
                  <div style="font-size:2rem;font-weight:bold;">${m.score ?? 0} / ${m.total_marks ?? 0}</div>
                  <div class="text-muted">得分／總分</div>
                </div>
              </div>
              <div class="col-md-4">
                <div class="border rounded p-3">
                  <div style="font-size:2rem;font-weight:bold;" class="${pct >= 60 ? "text-success" : "text-danger"}">${pct}%</div>
                  <div class="text-muted">百分比</div>
                </div>
              </div>
              <div class="col-md-4">
                <div class="border rounded p-3">
                  <div style="font-size:2rem;font-weight:bold;">${_format_elapsed(m)}</div>
                  <div class="text-muted">用時</div>
                </div>
              </div>
            </div>
            <div class="mt-3 text-center">
              <button class="btn btn-primary mr-2" id="btn-retry">再測一次</button>
              <button class="btn btn-default" id="btn-leaderboard">查看排行榜</button>
            </div>
          </div>
        </div>

        <h5 class="mb-3">逐題結果</h5>
        <div id="review-list">${_render_review_list(m.questions || [])}</div>
      </div>
    `);
  }

  function _render_review_list(questions) {
    return questions.map(_render_review_item).join("");
  }

  function _render_review_item(q) {
    let badge;
    if (!q.user_answer) {
      badge = '<span class="badge badge-secondary">未作答</span>';
    } else if (q.is_correct) {
      badge = '<span class="badge badge-success">正確</span>';
    } else {
      badge = '<span class="badge badge-danger">錯誤</span>';
    }

    const options = [
      ["A", q.option_a],
      ["B", q.option_b],
      ["C", q.option_c],
      ["D", q.option_d],
    ].filter(function (pair) {
      return pair[1] != null && String(pair[1]).trim() !== "";
    });

    const opts_html = options
      .map(function (pair) {
        const is_correct_opt = pair[0] === (q.correct_answer || "").toUpperCase();
        const is_user_opt = pair[0] === (q.user_answer || "").toUpperCase();
        let cls = "";
        let mark = "";
        if (is_correct_opt) {
          cls = "text-success font-weight-bold";
          mark = " ✓";
        } else if (is_user_opt) {
          cls = "text-danger";
          mark = " ✗";
        }
        return `<div class="${cls}"><strong>${pair[0]}.</strong> ${fmt_multiline(pair[1])}${mark}</div>`;
      })
      .join("");

    const answer_line = `
      <div class="mt-2 small">
        你的答案：<span class="${q.is_correct ? "text-success" : "text-danger"} font-weight-bold">${esc(q.user_answer || "未作答")}</span>
        ／正確答案：<span class="text-success font-weight-bold">${esc(q.correct_answer || "—")}</span>
      </div>`;

    const explanation = (q.explanation || "").trim()
      ? `<details class="mt-2">
           <summary class="text-primary" style="cursor:pointer;">查看解析</summary>
           <div class="border rounded p-2 mt-1 small" style="white-space:pre-wrap;">${fmt_multiline(q.explanation)}</div>
         </details>`
      : "";

    return `
      <div class="card mb-2">
        <div class="card-body">
          <div class="d-flex justify-content-between align-items-start mb-2">
            <strong>第 ${q.seq} 題</strong>
            ${badge}
          </div>
          <div class="mb-2">${fmt_multiline(q.question_text)}</div>
          ${opts_html}
          ${answer_line}
          ${explanation}
        </div>
      </div>`;
  }

  // ── 事件層 ────────────────────────────────────────────
  function _bind_events() {
    $body.on("click", "#btn-retry", function () {
      frappe.set_route("practice-setup");
    });
    $body.on("click", "#btn-leaderboard", function () {
      frappe.set_route("practice-leaderboard");
    });
  }

  wrapper.qf_refresh = _init_page;
  wrapper.__qf_skip_first_show = true;
  _bind_events();
  _init_page();
};

frappe.pages["practice-result"].on_page_show = function (wrapper) {
  if (wrapper.__qf_skip_first_show) {
    wrapper.__qf_skip_first_show = false;
    return;
  }
  if (wrapper.qf_refresh) wrapper.qf_refresh();
};
