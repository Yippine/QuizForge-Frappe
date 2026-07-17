// Copyright (c) 2026, Yippine and contributors
// For license information, please see license.txt

frappe.pages["practice-setup"].on_page_load = function (wrapper) {
  frappe.ui.make_app_page({
    parent: wrapper,
    title: "開始練習",
    single_column: true,
  });

  const $body = $(wrapper).find(".page-content");
  const esc = frappe.utils.escape_html;

  // ── State Closure ─────────────────────────────────────
  let state = {
    options: null,     // get_practice_options 回傳
    subject: "",       // "" = 全部
    level: "",         // "" = 全部
    count: 20,
    duration: 30,
    starting: false,   // 防重複點擊
  };

  const DURATIONS = [15, 30, 60];
  const MAX_DURATION = 480;   // 自訂作答時間上限（分鐘）

  // ── 協調層 ────────────────────────────────────────────
  function _init_page() {
    state.starting = false;
    _render_shell();
    _load_options()
      .then(function () {
        _render_form();
        _render_availability();
      })
      .catch(function () {
        $body.find("#setup-form").html(
          '<div class="alert alert-danger mb-0">選項載入失敗，請重新整理頁面。</div>'
        );
      });
  }

  // ── 資料層 ────────────────────────────────────────────
  function _load_options() {
    return frappe
      .call({ method: "quizforge.practice.get_practice_options", freeze: false })
      .then(function (r) {
        state.options = r.message;
      });
  }

  function _load_start_session() {
    return frappe.call({
      method: "quizforge.practice.start_session",
      freeze: false,
      args: {
        subject: state.subject || null,
        level: state.level || null,
        question_count: state.count,
        duration_minutes: state.duration,
      },
    });
  }

  // ── 渲染層 ────────────────────────────────────────────
  function _render_shell() {
    $body.html(`
      <div class="container" style="max-width:760px;padding:24px 0;">
        <p class="text-muted small mb-3">
          提示：一次僅能有一個進行中的場次；開始新測驗時，舊的進行中場次會自動作廢。
        </p>
        <div class="card">
          <div class="card-header"><strong>練習設定</strong></div>
          <div class="card-body" id="setup-form">
            <div class="text-muted"><i class="fa fa-spinner fa-spin mr-1"></i>載入選項中…</div>
          </div>
        </div>
      </div>
    `);
  }

  function _render_option_buttons(group, items) {
    return items
      .map(function (it) {
        return `
          <button type="button"
                  class="btn btn-sm btn-outline-secondary mr-2 mb-2 qf-opt"
                  data-group="${group}" data-value="${esc(String(it.value))}">
            ${esc(it.label)}
          </button>`;
      })
      .join("");
  }

  function _render_form() {
    const opt = state.options;
    const subjects = opt.subjects.map(function (s) {
      return { value: s.value, label: `${s.label}（${s.count} 題）` };
    });
    const levels = opt.levels.map(function (l) {
      return { value: l.value, label: `${l.label}（${l.count} 題）` };
    });
    const counts = opt.counts.map(function (c) {
      return { value: c, label: `${c} 題` };
    });
    const durations = DURATIONS.map(function (d) {
      return { value: d, label: `${d} 分鐘` };
    });

    $body.find("#setup-form").html(`
      <div class="form-group">
        <label class="font-weight-bold">科目</label>
        <div>${_render_option_buttons("subject", subjects)}</div>
      </div>
      <div class="form-group">
        <label class="font-weight-bold">級別</label>
        <div>${_render_option_buttons("level", levels)}</div>
      </div>
      <div class="form-group">
        <label class="font-weight-bold">題數</label>
        <div class="d-flex flex-wrap align-items-start">
          ${_render_option_buttons("count", counts)}
          <div class="input-group input-group-sm mb-2" style="width:190px;">
            <div class="input-group-prepend">
              <span class="input-group-text">自訂</span>
            </div>
            <input type="number" class="form-control" id="qf-count-custom"
                   min="1" step="1" placeholder="題數">
            <div class="input-group-append">
              <span class="input-group-text">題</span>
            </div>
          </div>
        </div>
        <small class="text-muted d-block" id="qf-count-hint"></small>
      </div>
      <div class="form-group">
        <label class="font-weight-bold">作答時間</label>
        <div class="d-flex flex-wrap align-items-start">
          ${_render_option_buttons("duration", durations)}
          <div class="input-group input-group-sm mb-2" style="width:190px;">
            <div class="input-group-prepend">
              <span class="input-group-text">自訂</span>
            </div>
            <input type="number" class="form-control" id="qf-duration-custom"
                   min="1" max="${MAX_DURATION}" step="1" placeholder="分鐘">
            <div class="input-group-append">
              <span class="input-group-text">分鐘</span>
            </div>
          </div>
        </div>
        <small class="text-muted d-block">自訂範圍：1–${MAX_DURATION} 分鐘</small>
      </div>
      <div class="alert alert-info" id="avail-info"></div>
      <button class="btn btn-primary btn-block" id="btn-start">開始測驗</button>
    `);
    // 重繪時回填自訂值（state 保有非快選值 → 顯示於自訂輸入框）
    if (Number.isInteger(state.count) && opt.counts.indexOf(state.count) === -1) {
      $body.find("#qf-count-custom").val(state.count);
    }
    if (Number.isInteger(state.duration) && DURATIONS.indexOf(state.duration) === -1) {
      $body.find("#qf-duration-custom").val(state.duration);
    }
    _render_active_states();
  }

  function _render_active_states() {
    $body.find(".qf-opt").each(function () {
      const $btn = $(this);
      const group = $btn.data("group");
      const value = String($btn.attr("data-value"));
      const selected = String(state[group]);
      $btn
        .toggleClass("btn-primary", value === selected)
        .toggleClass("btn-outline-secondary", value !== selected);
    });
  }

  function _render_availability() {
    const key = `${state.subject}|${state.level}`;
    const avail = (state.options.availability || {})[key] || 0;

    const count_valid = Number.isInteger(state.count) && state.count >= 1;
    const duration_valid =
      Number.isInteger(state.duration) &&
      state.duration >= 1 &&
      state.duration <= MAX_DURATION;
    const enough = count_valid && avail >= state.count;
    const ok = enough && duration_valid;

    // 自訂題數輸入框旁：即時顯示目前條件可用題數上限
    $body
      .find("#qf-count-custom")
      .attr("max", avail)
      .attr("placeholder", `1–${avail}`);
    $body.find("#qf-count-hint").text(`目前條件可用題數上限：${avail} 題`);

    let html = `目前條件可用題數：<strong>${avail}</strong> 題`;
    if (!count_valid) {
      html += `<br><span class="text-danger">題數需為 ≥ 1 的整數。</span>`;
    } else if (!enough) {
      html += `<br><span class="text-danger">庫存不足：無法抽 ${state.count} 題，請放寬條件或減少題數。</span>`;
    }
    if (!duration_valid) {
      html += `<br><span class="text-danger">作答時間需為 1–${MAX_DURATION} 分鐘。</span>`;
    }
    $body
      .find("#avail-info")
      .toggleClass("alert-info", ok)
      .toggleClass("alert-warning", !ok)
      .html(html);
    $body.find("#btn-start").prop("disabled", !ok || state.starting);
  }

  // ── 事件層 ────────────────────────────────────────────
  function _bind_events() {
    $body.on("click", ".qf-opt", function () {
      const group = $(this).data("group");
      const value = $(this).attr("data-value");
      state[group] = group === "count" || group === "duration" ? parseInt(value, 10) : value;
      // 快選鈕 → 清空對應自訂輸入框
      if (group === "count") $body.find("#qf-count-custom").val("");
      if (group === "duration") $body.find("#qf-duration-custom").val("");
      _render_active_states();
      _render_availability();
    });

    $body.on("input", "#qf-count-custom", function () {
      const v = parseInt($(this).val(), 10);
      state.count = Number.isInteger(v) ? v : NaN;
      _render_active_states();   // 自訂值 → 快選鈕全取消 active
      _render_availability();
    });

    $body.on("input", "#qf-duration-custom", function () {
      const v = parseInt($(this).val(), 10);
      state.duration = Number.isInteger(v) ? v : NaN;
      _render_active_states();
      _render_availability();
    });

    $body.on("click", "#btn-start", function () {
      if (state.starting) return;
      state.starting = true;
      $body.find("#btn-start").prop("disabled", true).html(
        '<i class="fa fa-spinner fa-spin mr-1"></i>建立場次中…'
      );
      _load_start_session()
        .then(function (r) {
          const m = r.message;
          localStorage.setItem("qf_active_session", m.session);
          localStorage.removeItem("qf_answers_" + m.session);
          frappe.route_options = { session: m.session };
          frappe.set_route("practice-exam");
        })
        .catch(function () {
          state.starting = false;
          $body.find("#btn-start").html("開始測驗");
          _render_availability();
        });
    });
  }

  wrapper.qf_refresh = _init_page;
  wrapper.__qf_skip_first_show = true;
  _bind_events();
  _init_page();
};

frappe.pages["practice-setup"].on_page_show = function (wrapper) {
  if (wrapper.__qf_skip_first_show) {
    wrapper.__qf_skip_first_show = false;
    return;
  }
  if (wrapper.qf_refresh) wrapper.qf_refresh();
};
