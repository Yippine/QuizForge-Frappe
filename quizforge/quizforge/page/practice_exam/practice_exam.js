// Copyright (c) 2026, Yippine and contributors
// For license information, please see license.txt

frappe.pages["practice-exam"].on_page_load = function (wrapper) {
  frappe.ui.make_app_page({
    parent: wrapper,
    title: "測驗進行中",
    single_column: true,
  });

  const $body = $(wrapper).find(".page-content");
  const esc = frappe.utils.escape_html;

  // 先 escape 再轉換行，順序不可反（防 XSS）：
  // 字面 "\n" token（來源 CSV 殘留的反斜線+n）與真正換行符都轉 <br>
  function fmt_multiline(text) {
    return esc(String(text == null ? "" : text))
      .replace(/\\n/g, "<br>")
      .replace(/\n/g, "<br>");
  }

  // ── State Closure ─────────────────────────────────────
  let state = {
    session: null,       // 場次 name
    questions: [],       // [{seq, question_text, option_a~d}]
    answers: {},         // {seq: "A"}（記憶體 + localStorage 雙存）
    current: 0,          // 目前題目 index（0-based）
    remaining: 0,        // 剩餘秒數（以 server 為準）
    timer_id: null,
    submitting: false,
    guard_on: false,     // beforeunload 是否已掛
  };

  function _answers_key() {
    return "qf_answers_" + state.session;
  }

  // ── beforeunload 離開警告 ─────────────────────────────
  function _beforeunload_handler(e) {
    e.preventDefault();
    e.returnValue = "";
    return "";
  }

  function _guard_on() {
    if (!state.guard_on) {
      window.addEventListener("beforeunload", _beforeunload_handler);
      state.guard_on = true;
    }
  }

  function _guard_off() {
    if (state.guard_on) {
      window.removeEventListener("beforeunload", _beforeunload_handler);
      state.guard_on = false;
    }
  }

  // ── 協調層 ────────────────────────────────────────────
  function _init_page() {
    _stop_timer();
    _guard_off();
    state.questions = [];
    state.answers = {};
    state.current = 0;
    state.submitting = false;

    state.session =
      (frappe.route_options && frappe.route_options.session) ||
      localStorage.getItem("qf_active_session") ||
      null;
    frappe.route_options = {};

    if (!state.session) {
      _render_empty();
      return;
    }

    _load_session()
      .then(function (r) {
        const m = r.message;
        if (m.status !== "In Progress") {
          // 已結束的場次 → 直接導向成績頁
          frappe.route_options = { session: state.session };
          frappe.set_route("practice-result");
          return;
        }
        state.questions = m.questions || [];
        state.remaining = m.remaining_seconds || 0;
        _restore_answers();
        _render_shell();
        _render_all();
        _guard_on();
        _start_timer();
      })
      .catch(function () {
        _render_empty("場次載入失敗（可能不存在或無權限）。");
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

  function _load_submit() {
    return frappe.call({
      method: "quizforge.practice.submit_session",
      freeze: false,
      args: {
        session: state.session,
        answers: JSON.stringify(state.answers),
      },
    });
  }

  // ── localStorage 作答保存 ─────────────────────────────
  function _restore_answers() {
    try {
      const raw = localStorage.getItem(_answers_key());
      const saved = raw ? JSON.parse(raw) : {};
      state.answers = saved && typeof saved === "object" ? saved : {};
    } catch (e) {
      state.answers = {};
    }
  }

  function _save_answers() {
    try {
      localStorage.setItem(_answers_key(), JSON.stringify(state.answers));
    } catch (e) {
      // localStorage 滿載時降級為純記憶體
    }
  }

  // ── 渲染層 ────────────────────────────────────────────
  function _render_empty(msg) {
    _stop_timer();
    _guard_off();
    $body.html(`
      <div class="container" style="max-width:760px;padding:24px 0;">
        <div class="card">
          <div class="card-body text-center">
            <p class="mb-3">${esc(msg || "目前沒有進行中的測驗場次。")}</p>
            <button class="btn btn-primary" id="btn-goto-setup">前往開始練習</button>
          </div>
        </div>
      </div>
    `);
  }

  function _render_shell() {
    $body.html(`
      <div class="container" style="max-width:860px;padding:16px 0;">
        <div id="exam-topbar"
             class="d-flex justify-content-between align-items-center border rounded p-2 mb-3 sticky-top"
             style="top:60px;z-index:5;background:var(--card-bg, #fff);">
          <div>
            <span class="text-muted mr-1">剩餘時間</span>
            <strong id="exam-timer" style="font-size:1.4rem;">--:--</strong>
          </div>
          <div id="exam-progress" class="text-muted"></div>
          <div class="d-flex align-items-center">
            <button type="button" class="btn btn-sm text-muted mr-2" id="btn-kbd-hint"
                    aria-label="鍵盤快捷鍵說明" style="font-size:1.15rem;padding:0 6px;line-height:1;">⌨</button>
            <button class="btn btn-danger btn-sm" id="btn-submit">交卷</button>
          </div>
        </div>

        <div class="card mb-3">
          <div class="card-body" id="question-area"></div>
        </div>

        <div class="card">
          <div class="card-body">
            <div class="d-flex justify-content-between align-items-center mb-2">
              <button class="btn btn-default btn-sm" id="btn-prev">← 上一題</button>
              <span class="text-muted small">
                題號導航（<span class="badge badge-success">已答</span>
                <span class="badge badge-light border">未答</span>
                <span class="badge badge-primary">當前</span>）
              </span>
              <button class="btn btn-default btn-sm" id="btn-next">下一題 →</button>
            </div>
            <div id="nav-grid" class="d-flex flex-wrap"></div>
          </div>
        </div>
      </div>
    `);

    // 快捷鍵提示：角落 ⌨ icon，hover/focus 彈出清單（不佔版面）
    const hint_rows = KBD_HINTS.map(function (pair) {
      return `<div class="d-flex justify-content-between align-items-center mb-1" style="gap:16px;">
                <kbd>${pair[0]}</kbd><span class="small">${pair[1]}</span>
              </div>`;
    }).join("");
    $body.find("#btn-kbd-hint").popover({
      trigger: "hover focus",
      html: true,
      sanitize: false, // Bootstrap 預設 sanitizer 會剝掉 <kbd>；內容為自寫靜態字串，無注入面
      placement: "bottom",
      container: "body",
      title: "鍵盤快捷鍵",
      content: `<div style="min-width:220px;">${hint_rows}</div>`,
    });
  }

  function _render_all() {
    _render_question();
    _render_nav();
    _render_progress();
    _render_timer();
  }

  function _render_question() {
    const q = state.questions[state.current];
    if (!q) return;

    const options = [
      ["A", q.option_a],
      ["B", q.option_b],
      ["C", q.option_c],
      ["D", q.option_d],
    ].filter(function (pair) {
      // True/False 題 option_c/d 為空 → 自動隱藏
      return pair[1] != null && String(pair[1]).trim() !== "";
    });

    const picked = state.answers[q.seq];
    const opts_html = options
      .map(function (pair) {
        const selected = picked === pair[0];
        return `
          <button type="button"
                  class="btn btn-block text-left mb-2 qf-answer ${selected ? "btn-primary" : "btn-outline-secondary"}"
                  data-seq="${q.seq}" data-opt="${pair[0]}">
            <strong>${pair[0]}.</strong> ${fmt_multiline(pair[1])}
          </button>`;
      })
      .join("");

    $body.find("#question-area").html(`
      <div class="text-muted small mb-2">第 ${q.seq} 題／共 ${state.questions.length} 題</div>
      <div class="mb-3" style="font-size:1.1rem;">${fmt_multiline(q.question_text)}</div>
      ${opts_html}
    `);

    $body.find("#btn-prev").prop("disabled", state.current <= 0);
    $body.find("#btn-next").prop("disabled", state.current >= state.questions.length - 1);
  }

  function _render_nav() {
    const cells = state.questions
      .map(function (q, idx) {
        let cls = "btn-light border"; // 未答
        if (state.answers[q.seq] != null) cls = "btn-success"; // 已答
        if (idx === state.current) cls = "btn-primary"; // 當前
        return `
          <button type="button"
                  class="btn btn-sm ${cls} qf-nav-seq mr-1 mb-1"
                  style="min-width:38px;" data-idx="${idx}">
            ${q.seq}
          </button>`;
      })
      .join("");
    $body.find("#nav-grid").html(cells);
  }

  function _render_progress() {
    const answered = Object.keys(state.answers).length;
    $body.find("#exam-progress").text(`已答 ${answered}/${state.questions.length}`);
  }

  function _render_timer() {
    const secs = Math.max(0, state.remaining);
    const mm = Math.floor(secs / 60);
    const ss = secs % 60;
    const text = `${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}`;
    $body
      .find("#exam-timer")
      .text(text)
      .toggleClass("text-danger", secs <= 60);
  }

  // ── 倒數計時 ──────────────────────────────────────────
  function _start_timer() {
    _stop_timer();
    _render_timer();
    if (state.remaining <= 0) {
      _do_submit(true);
      return;
    }
    state.timer_id = setInterval(function () {
      state.remaining -= 1;
      _render_timer();
      if (state.remaining <= 0) {
        _stop_timer();
        _do_submit(true); // 倒數到 0：自動交卷，不彈確認
      }
    }, 1000);
  }

  function _stop_timer() {
    if (state.timer_id) {
      clearInterval(state.timer_id);
      state.timer_id = null;
    }
  }

  // ── 交卷 ──────────────────────────────────────────────
  function _do_submit(auto) {
    if (state.submitting) return;
    state.submitting = true;
    _stop_timer();
    _guard_off();

    _load_submit()
      .then(function () {
        localStorage.removeItem(_answers_key());
        // 僅當使用者仍停在本頁時才導頁（避免背景自動交卷干擾其他頁面）
        if (frappe.get_route()[0] === "practice-exam") {
          frappe.route_options = { session: state.session };
          frappe.set_route("practice-result");
        }
      })
      .catch(function () {
        state.submitting = false;
        if (auto) {
          // 自動交卷失敗（如已被新場次作廢）→ 顯示提示，不無限重試
          _render_empty("自動交卷失敗，此場次可能已結束。");
        } else {
          _guard_on();
          _start_timer();
        }
      });
  }

  // ── 鍵盤快捷鍵 ────────────────────────────────────────
  const KBD_HINTS = [
    ["A – D", "選擇對應選項"],
    ["← / →", "上一題／下一題"],
    ["Enter", "下一題（最後一題＝交卷）"],
    ["Space", "清空本題作答"],
  ];

  function _visible_opts(q) {
    return [
      ["A", q.option_a],
      ["B", q.option_b],
      ["C", q.option_c],
      ["D", q.option_d],
    ]
      .filter(function (pair) {
        return pair[1] != null && String(pair[1]).trim() !== "";
      })
      .map(function (pair) {
        return pair[0];
      });
  }

  function _kbd_handler(e) {
    if (frappe.get_route()[0] !== "practice-exam") return;
    if (!state.session || !state.questions.length || state.submitting) return;
    // 修飾鍵組合（Ctrl/Cmd/Alt）交還瀏覽器與 Frappe 既有快捷鍵
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    // 對話框開啟時（如交卷確認）交還控制權，Enter 由 modal 處理
    if ($(".modal:visible").length) return;
    // 輸入元件 focus 時不攔截（無障礙與表單相容）
    const t = e.target;
    if (t && (/^(input|textarea|select)$/i.test(t.tagName) || t.isContentEditable)) return;

    const q = state.questions[state.current];
    if (!q) return;

    if (/^[a-dA-D]$/.test(e.key)) {
      const opt = e.key.toUpperCase();
      if (_visible_opts(q).indexOf(opt) === -1) return; // 是非題無 C/D
      e.preventDefault();
      state.answers[q.seq] = opt;
      _save_answers();
      _render_question();
      _render_nav();
      _render_progress();
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (state.current < state.questions.length - 1) {
        state.current += 1;
        _render_question();
        _render_nav();
      } else {
        $body.find("#btn-submit").trigger("click"); // 最後一題：走同一條交卷確認流程
      }
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      if (state.current > 0) {
        state.current -= 1;
        _render_question();
        _render_nav();
      }
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      if (state.current < state.questions.length - 1) {
        state.current += 1;
        _render_question();
        _render_nav();
      } else {
        $body.find("#btn-submit").trigger("click"); // 最後一題：走同一條交卷確認流程
      }
    } else if (e.key === " " || e.key === "Spacebar") {
      e.preventDefault(); // 阻止空白鍵捲動頁面
      if (state.answers[q.seq] != null) {
        delete state.answers[q.seq];
        _save_answers();
        _render_question();
        _render_nav();
        _render_progress();
      }
    }
  }

  // ── 事件層 ────────────────────────────────────────────
  function _bind_events() {
    $(document).off("keydown.qf_exam").on("keydown.qf_exam", _kbd_handler);
    $body.on("click", ".qf-answer", function () {
      const seq = $(this).data("seq");
      const opt = $(this).data("opt");
      state.answers[seq] = opt;
      _save_answers();
      _render_question();
      _render_nav();
      _render_progress();
    });

    $body.on("click", ".qf-nav-seq", function () {
      state.current = parseInt($(this).data("idx"), 10);
      _render_question();
      _render_nav();
    });

    $body.on("click", "#btn-prev", function () {
      if (state.current > 0) {
        state.current -= 1;
        _render_question();
        _render_nav();
      }
    });

    $body.on("click", "#btn-next", function () {
      if (state.current < state.questions.length - 1) {
        state.current += 1;
        _render_question();
        _render_nav();
      }
    });

    $body.on("click", "#btn-submit", function () {
      if (state.submitting) return;
      const answered = Object.keys(state.answers).length;
      const total = state.questions.length;
      frappe.confirm(
        `確定要交卷嗎？（已答 <strong>${answered}</strong>／${total} 題，交卷後不可修改）`,
        function () {
          _do_submit(false);
        }
      );
    });

    $body.on("click", "#btn-goto-setup", function () {
      frappe.set_route("practice-setup");
    });
  }

  wrapper.qf_refresh = _init_page;
  wrapper.__qf_skip_first_show = true;
  _bind_events();
  _init_page();
};

frappe.pages["practice-exam"].on_page_show = function (wrapper) {
  if (wrapper.__qf_skip_first_show) {
    wrapper.__qf_skip_first_show = false;
    return;
  }
  if (wrapper.qf_refresh) wrapper.qf_refresh();
};
