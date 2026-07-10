// Copyright (c) 2026, Yippine and contributors
// For license information, please see license.txt

frappe.pages["practice-leaderboard"].on_page_load = function (wrapper) {
  frappe.ui.make_app_page({
    parent: wrapper,
    title: "排行榜",
    single_column: true,
  });

  const $body = $(wrapper).find(".page-content");
  const esc = frappe.utils.escape_html;

  const MEDALS = { 1: "🥇", 2: "🥈", 3: "🥉" };

  // ── State Closure ─────────────────────────────────────
  let state = {
    options: null,
    subject: "",
    level: "",
    loading: false,
  };

  // ── 協調層 ────────────────────────────────────────────
  function _init_page() {
    _render_shell();
    _load_options()
      .then(function () {
        _render_filters();
        return _refresh_board();
      })
      .catch(function () {
        $body.find("#board-area").html(
          '<div class="alert alert-danger mb-0">排行榜載入失敗，請重新整理頁面。</div>'
        );
      });
  }

  function _refresh_board() {
    state.loading = true;
    $body.find("#board-area").html(
      '<div class="text-muted"><i class="fa fa-spinner fa-spin mr-1"></i>載入排行榜中…</div>'
    );
    return _load_board()
      .then(function (r) {
        state.loading = false;
        _render_board(r.message || {});
      })
      .catch(function () {
        state.loading = false;
        $body.find("#board-area").html(
          '<div class="alert alert-danger mb-0">排行榜載入失敗，請稍後重試。</div>'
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

  function _load_board() {
    return frappe.call({
      method: "quizforge.practice.get_leaderboard",
      freeze: false,
      args: {
        subject: state.subject || null,
        level: state.level || null,
        limit: 50,
      },
    });
  }

  // ── 渲染層 ────────────────────────────────────────────
  function _render_shell() {
    $body.html(`
      <div class="container" style="max-width:860px;padding:24px 0;">
        <div class="card mb-3">
          <div class="card-body">
            <div class="form-row" id="filter-row">
              <div class="col-md-4 mb-2">
                <label class="small text-muted mb-1">科目</label>
                <select class="form-control" id="filter-subject"></select>
              </div>
              <div class="col-md-4 mb-2">
                <label class="small text-muted mb-1">級別</label>
                <select class="form-control" id="filter-level"></select>
              </div>
            </div>
          </div>
        </div>
        <div class="card">
          <div class="card-body" id="board-area">
            <div class="text-muted"><i class="fa fa-spinner fa-spin mr-1"></i>載入中…</div>
          </div>
        </div>
      </div>
    `);
  }

  function _render_filters() {
    const subject_opts = (state.options.subjects || [])
      .map(function (s) {
        return `<option value="${esc(s.value)}">${esc(s.label)}</option>`;
      })
      .join("");
    const level_opts = (state.options.levels || [])
      .map(function (l) {
        return `<option value="${esc(l.value)}">${esc(l.label)}</option>`;
      })
      .join("");
    $body.find("#filter-subject").html(subject_opts).val(state.subject);
    $body.find("#filter-level").html(level_opts).val(state.level);
  }

  function _render_board(data) {
    const rows = data.leaderboard || [];
    const me = data.me;

    const me_html = me
      ? `<div class="alert alert-info mb-3">你的名次：<strong>第 ${me.rank} 名</strong>
           （累積 ${me.total_score} 分，正確率 ${me.accuracy}%）</div>`
      : '<div class="alert alert-secondary mb-3">你目前尚無已完成場次，完成一場測驗即可上榜。</div>';

    if (!rows.length) {
      $body.find("#board-area").html(
        me_html + '<div class="text-muted text-center py-4">此條件下尚無任何成績。</div>'
      );
      return;
    }

    const body_rows = rows
      .map(function (row) {
        const is_me = row.user === frappe.session.user;
        const medal = MEDALS[row.rank] ? `${MEDALS[row.rank]} ` : "";
        return `
          <tr class="${is_me ? "table-primary" : ""}">
            <td>${medal}${row.rank}</td>
            <td>${esc(row.full_name || row.user)}${is_me ? '<span class="badge badge-primary ml-2">你</span>' : ""}</td>
            <td>${row.total_score ?? 0}</td>
            <td>${row.sessions ?? 0}</td>
            <td>${row.accuracy ?? 0}%</td>
          </tr>`;
      })
      .join("");

    $body.find("#board-area").html(`
      ${me_html}
      <div class="table-responsive">
        <table class="table table-bordered table-sm mb-0">
          <thead class="thead-light">
            <tr><th>名次</th><th>暱稱</th><th>累積得分</th><th>場次數</th><th>正確率</th></tr>
          </thead>
          <tbody>${body_rows}</tbody>
        </table>
      </div>
    `);
  }

  // ── 事件層 ────────────────────────────────────────────
  function _bind_events() {
    $body.on("change", "#filter-subject", function () {
      state.subject = $(this).val() || "";
      _refresh_board();
    });
    $body.on("change", "#filter-level", function () {
      state.level = $(this).val() || "";
      _refresh_board();
    });
  }

  wrapper.qf_refresh = _init_page;
  wrapper.__qf_skip_first_show = true;
  _bind_events();
  _init_page();
};

frappe.pages["practice-leaderboard"].on_page_show = function (wrapper) {
  if (wrapper.__qf_skip_first_show) {
    wrapper.__qf_skip_first_show = false;
    return;
  }
  if (wrapper.qf_refresh) wrapper.qf_refresh();
};
