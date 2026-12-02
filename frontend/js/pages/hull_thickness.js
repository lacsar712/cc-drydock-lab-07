(function () {
  "use strict";
  var PAGE = "hull_thickness.js";
  var UI = window.DrydockUI;
  function loadRows() {
    return UI.apiGet("/api/thickness").then(function (payload) {
      var items = payload.items || [];
      if (payload.alerts && payload.alerts.length) {
        console.info(PAGE, "alerts", payload.alerts.length);
      }
      return items;
    });
  }
  function pileCell(value) {
    if (!value) {
      return document.createTextNode("—");
    }
    var span = document.createElement("span");
    if (value === "UT-PILE-501") {
      span.className = "pill f07-pill-block";
      span.textContent = value + " · 禁粉饰闸";
      span.title = "失败桩（HTTP 501）：正式列仅在真实已测后允许写入";
    } else {
      span.className = "pill";
      span.textContent = value;
    }
    return span;
  }
  function render() {
    loadRows().then(function (items) {
      UI.renderTable("data-table", [
        { key: 'ship_name', label: '船名' },
        { key: 'zone_code', label: '测区' },
        { key: 'pile_code', label: '桩码（F07分镜）', render: function (val) { return pileCell(val); } },
        { key: 'reading_mm', label: '读数mm' },
        { key: 'min_allow_mm', label: '最小允许' },
        { key: 'verdict', label: '判定' },
        { key: 'source', label: '入账来源' },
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
      lbl.textContent = "船舶ID ";
      var input = document.createElement("input");
      input.type = "number";
      input.name = "ship_id";
      input.dataset.key = "ship_id";
      lbl.appendChild(input);
      host.appendChild(lbl);
    })();
    (function () {
      var lbl = document.createElement("label");
      lbl.textContent = "桩码（可空；UT-PILE-501 走禁粉饰闸） ";
      var input = document.createElement("input");
      input.type = "text";
      input.name = "pile_code";
      input.dataset.key = "pile_code";
      input.placeholder = "留空=手工读数；UT-PILE-501=过07闸";
      lbl.appendChild(input);
      host.appendChild(lbl);
    })();
    (function () {
      var lbl = document.createElement("label");
      lbl.textContent = "测区编码 ";
      var input = document.createElement("input");
      input.type = "text";
      input.name = "zone_code";
      input.dataset.key = "zone_code";
      lbl.appendChild(input);
      host.appendChild(lbl);
    })();
    (function () {
      var lbl = document.createElement("label");
      lbl.textContent = "舷侧 ";
      var input = document.createElement("input");
      input.type = "text";
      input.name = "plate_side";
      input.dataset.key = "plate_side";
      lbl.appendChild(input);
      host.appendChild(lbl);
    })();
    (function () {
      var lbl = document.createElement("label");
      lbl.textContent = "测厚读数 ";
      var input = document.createElement("input");
      input.type = "number";
      input.name = "reading_mm";
      input.dataset.key = "reading_mm";
      lbl.appendChild(input);
      host.appendChild(lbl);
    })();
    (function () {
      var lbl = document.createElement("label");
      lbl.textContent = "最小板厚 ";
      var input = document.createElement("input");
      input.type = "number";
      input.name = "min_allow_mm";
      input.dataset.key = "min_allow_mm";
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
    UI.apiPost("/api/thickness", body).then(function () {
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
