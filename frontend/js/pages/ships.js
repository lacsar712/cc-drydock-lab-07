(function () {
  "use strict";
  var PAGE = "ships.js";
  var UI = window.DrydockUI;
  function loadRows() {
    return UI.apiGet("/api/ships").then(function (payload) {
      var items = payload.items || [];
      if (payload.alerts && payload.alerts.length) {
        console.info(PAGE, "alerts", payload.alerts.length);
      }
      return items;
    });
  }
  function loadGateMap() {
    return UI.apiGet("/api/ut-piles/overview").then(function (ov) {
      var map = {};
      (ov.snapshots || []).forEach(function (s) {
        map[s.ship_id] = s;
      });
      if (ov.f07 && ov.f07.summary) {
        map[ov.f07.summary.ship_id] = ov.f07.summary;
      }
      return map;
    }).catch(function () { return {}; });
  }
  function gatePill(row) {
    var g = row._f07Gate;
    var span = document.createElement("span");
    if (!g || !g.pile_code) {
      span.className = "pill";
      span.textContent = "无桩闸";
      return span;
    }
    var open = g.f07_gate_open || g.gate_state === "PASS_TESTED";
    span.className = "pill " + (open ? "f07-pill-pass" : "f07-pill-block");
    span.textContent = g.pile_code + " · " + (open ? "真实已测" : "禁粉饰闸BLOCKED");
    span.title = g.block_reason || ("gate_key=" + g.gate_key);
    return span;
  }
  function render() {
    Promise.all([loadRows(), loadGateMap()]).then(function (results) {
      var items = results[0] || [];
      var gateMap = results[1] || {};
      items.forEach(function (row) {
        row._f07Gate = gateMap[row.id] || null;
      });
      UI.renderTable("data-table", [
        { key: 'ship_name', label: '船名' },
        { key: 'imo_code', label: 'IMO' },
        { key: 'ship_type', label: '类型' },
        { key: 'dock_status', label: '坞修状态' },
        { key: 'gross_tonnage', label: '总吨' },
        { key: '_f07Gate', label: '07 超声桩闸（共享真相）', render: function (_v, row) { return gatePill(row); } },
      ], items);
    }).catch(function (err) {
      UI.flash(err.message || "加载失败", true);
    });
  }
  function buildForm() {
    var host = document.getElementById("form-fields");
    if (!host) { return; }
    host.innerHTML = "";
    (function () {
      var lbl = document.createElement("label");
      lbl.textContent = "IMO编号 ";
      var input = document.createElement("input");
      input.type = "text";
      input.name = "imo_code";
      input.dataset.key = "imo_code";
      lbl.appendChild(input);
      host.appendChild(lbl);
    })();
    (function () {
      var lbl = document.createElement("label");
      lbl.textContent = "船名 ";
      var input = document.createElement("input");
      input.type = "text";
      input.name = "ship_name";
      input.dataset.key = "ship_name";
      lbl.appendChild(input);
      host.appendChild(lbl);
    })();
    (function () {
      var lbl = document.createElement("label");
      lbl.textContent = "船型 ";
      var input = document.createElement("input");
      input.type = "text";
      input.name = "ship_type";
      input.dataset.key = "ship_type";
      lbl.appendChild(input);
      host.appendChild(lbl);
    })();
    (function () {
      var lbl = document.createElement("label");
      lbl.textContent = "总吨 ";
      var input = document.createElement("input");
      input.type = "number";
      input.name = "gross_tonnage";
      input.dataset.key = "gross_tonnage";
      lbl.appendChild(input);
      host.appendChild(lbl);
    })();
    (function () {
      var lbl = document.createElement("label");
      lbl.textContent = "船旗 ";
      var input = document.createElement("input");
      input.type = "text";
      input.name = "flag_state";
      input.dataset.key = "flag_state";
      lbl.appendChild(input);
      host.appendChild(lbl);
    })();
  }
  function readForm() {
    var data = {};
    document.querySelectorAll("[data-key]").forEach(function (node) {
      var key = node.dataset.key;
      if (node.type === "number") {
        data[key] = Number(node.value);
      } else {
        data[key] = node.value;
      }
    });
    return data;
  }
  document.getElementById("action-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var body = readForm();
    UI.apiPost("/api/ships", body).then(function () {
      UI.flash("已写入坞检库", false);
      render();
    }).catch(function (err) {
      UI.flash(err.message, true);
    });
  });
  document.addEventListener('DOMContentLoaded', function () {
    buildForm();
    render();
  });
})();
