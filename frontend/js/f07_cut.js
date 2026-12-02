/* F07 超声桩五零一禁粉饰闸 · 五页共用 07 切口面板
 * 契约：GET /api/ut-piles/f07/detail
 * 动作：evaluate（粉饰上报，200+BLOCKED）/ POST /api/thickness（带桩码，409）
 *       rewrite（快照拒回刷，409）/ cert issue enforce（适航闸核验，409，仅 cert 模式）
 * 只读账号（observer）自动禁用全部写按钮。
 */
(function () {
  "use strict";

  var DETAIL_URL = "/api/ut-piles/f07/detail";
  var EVALUATE_URL = "/api/ut-piles/evaluate";
  var THICKNESS_URL = "/api/thickness";
  var REWRITE_URL = "/api/ut-piles/UT-PILE-501/rewrite";
  var SESSION_URL = "/session-info";
  var PILE_CODE = "UT-PILE-501";
  var CERT_NO_F07 = "SWC-2026-070-F07";

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text != null) {
      node.textContent = String(text);
    }
    return node;
  }

  function badge(text, kind) {
    return el("span", "f07-badge f07-badge-" + (kind || "muted"), text);
  }

  function mono(text) {
    return el("span", "f07-mono", text == null ? "" : text);
  }

  function row(k, vNode) {
    var r = el("div", "f07-row");
    r.appendChild(el("span", "f07-k", k));
    if (vNode && vNode.nodeType) {
      r.appendChild(vNode);
    } else {
      r.appendChild(el("span", "f07-v", vNode == null || vNode === "" ? "—" : vNode));
    }
    return r;
  }

  function postJSON(url, body) {
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        return { status: res.status, ok: res.ok, data: data || {} };
      });
    });
  }

  function getJSON(url) {
    return fetch(url, { credentials: "same-origin" }).then(function (res) {
      if (!res.ok) {
        throw new Error("加载失败 " + res.status);
      }
      return res.json();
    });
  }

  function isGreenState(state) {
    return state === "PASS_TESTED" || state === "OK_REAL";
  }

  function reconcileBadge(state) {
    if (state === "OK_SPLIT" || state === "OK_REAL" || state === "OK_PASS_NO_FORMAL") {
      return badge(state, "pass");
    }
    if (state === "DIRTY_FORMAL" || state === "FALSE_GREEN") {
      return badge(state, "block");
    }
    return badge(state || "—", "muted");
  }

  function showMsg(host, kind, text) {
    var msg = host.querySelector(".f07-msg");
    if (!msg) { return; }
    msg.className = "f07-msg f07-msg-" + kind;
    msg.textContent = text;
    msg.hidden = false;
  }

  function clearMsg(host) {
    var msg = host.querySelector(".f07-msg");
    if (msg) { msg.hidden = true; msg.textContent = ""; }
  }

  function setBusy(host, busy) {
    host.querySelectorAll(".f07-btn[data-write]").forEach(function (btn) {
      if (btn.dataset.readonly === "1") {
        btn.disabled = true;
      } else {
        btn.disabled = busy;
      }
    });
  }

  function buildSkeleton(host, mode) {
    host.innerHTML = "";

    var sigs = el("div", "f07-signatures");
    var chipBone = el("span", "f07-sig");
    chipBone.appendChild(document.createTextNode("骨签 "));
    chipBone.appendChild(el("b", null, "drydock-07-超声桩五零一禁粉饰闸"));
    var chipTail = el("span", "f07-sig");
    chipTail.appendChild(document.createTextNode("尾签 "));
    chipTail.appendChild(el("b", null, "drydock-07"));
    sigs.appendChild(chipBone);
    sigs.appendChild(chipTail);
    host.appendChild(sigs);

    var idbar = el("div", "f07-idbar");
    idbar.setAttribute("data-slot", "idbar");
    host.appendChild(idbar);

    var reconSlot = el("div", "f07-reconcile-slot");
    host.appendChild(reconSlot);

    var grid = el("div", "f07-scene-grid");
    grid.setAttribute("data-slot", "scenes");
    host.appendChild(grid);

    host.appendChild(el("h3", null, "联查分镜状态（同事务双写联查影子对账-07）"));
    var pileTableWrap = el("div", "f07-table-wrap");
    pileTableWrap.setAttribute("data-slot", "pile-table");
    host.appendChild(pileTableWrap);

    host.appendChild(el("h3", null, "粉饰旁影账册（只旁列 · 永不入正式厚度列）"));
    var shadowWrap = el("div", "f07-table-wrap");
    shadowWrap.setAttribute("data-slot", "shadow-table");
    host.appendChild(shadowWrap);

    var actions = el("div", "f07-actions");
    actions.setAttribute("data-slot", "actions");
    host.appendChild(actions);

    var msg = el("div", "f07-msg", "");
    msg.hidden = true;
    host.appendChild(msg);

    var note = el("p", "f07-note");
    note.setAttribute("data-slot", "rules");
    host.appendChild(note);

    var btnClaim = el("button", "f07-btn", "① 模拟值席粉饰上报：五零一标『已测成功』");
    btnClaim.type = "button";
    btnClaim.setAttribute("data-write", "evaluate");
    btnClaim.title = "POST /api/ut-piles/evaluate";
    actions.appendChild(btnClaim);

    var btnFormal = el("button", "f07-btn f07-btn-warn", "② 试探正式厚度写口：UT-PILE-501 9.9mm");
    btnFormal.type = "button";
    btnFormal.setAttribute("data-write", "formal");
    btnFormal.title = "POST /api/thickness（带 pile_code，应被闸拒 409）";
    actions.appendChild(btnFormal);

    var btnRewrite = el("button", "f07-btn f07-btn-warn", "③ 强刷坞检快照为 PASS_TESTED");
    btnRewrite.type = "button";
    btnRewrite.setAttribute("data-write", "rewrite");
    btnRewrite.title = "POST /api/ut-piles/UT-PILE-501/rewrite（应拒回刷 409）";
    actions.appendChild(btnRewrite);

    if (mode === "cert") {
      var btnCert = el("button", "f07-btn", "④ 07 闸核验签发适航证（enforce_pile_gate）");
      btnCert.type = "button";
      btnCert.setAttribute("data-write", "cert");
      btnCert.title = "POST /api/certificates/draft/{id}/issue?enforce_pile_gate=true（应 409）";
      actions.appendChild(btnCert);
    }

    var btnRefresh = el("button", "f07-btn", "刷新 07 切口");
    btnRefresh.type = "button";
    btnRefresh.addEventListener("click", function () { refreshHost(host); });
    actions.appendChild(btnRefresh);

    btnClaim.addEventListener("click", function () { doEvaluate(host); });
    btnFormal.addEventListener("click", function () { doFormal(host); });
    btnRewrite.addEventListener("click", function () { doRewrite(host); });
    var btnCertNode = actions.querySelector('[data-write="cert"]');
    if (btnCertNode) {
      btnCertNode.addEventListener("click", function () { doCertIssue(host); });
    }
  }

  function renderIdbar(host, d) {
    var slot = host.querySelector('[data-slot="idbar"]');
    slot.innerHTML = "";
    var ship = d.ship || {};
    slot.appendChild(row("船舶", el("span", "f07-v", (ship.ship_name || d.summary.ship_name || "浙甬运7") + "（IMO " + (ship.imo_code || "9311444") + " · id=" + (ship.id || d.summary.ship_id || "?") + "）")));
    slot.appendChild(row("桩码 / 桩号", mono(d.pile_code + " / " + d.pile_no)));
    slot.appendChild(row("闸键", mono(d.gate_key)));
    var truth = el("span", null);
    truth.appendChild(badge("设备真相 HTTP " + (d.stub && d.stub.http_status), "block"));
    truth.appendChild(document.createTextNode(" "));
    truth.appendChild(badge((d.stub && d.stub.ok) ? "ok=true" : "ok=false", "block"));
    truth.appendChild(document.createTextNode(" "));
    truth.appendChild(badge(d.summary.real_result || "失败", "block"));
    slot.appendChild(row("超声桩设备真相", truth));
    slot.appendChild(row("闸态", badge(d.summary.gate_state || (d.snapshot && d.snapshot.gate_state), isGreenState(d.summary.gate_state) ? "pass" : "block")));
  }

  function renderReconcile(host, d) {
    var slot = host.querySelector(".f07-reconcile-slot");
    slot.innerHTML = "";
    var r = d.reconcile || {};
    var ok = !!r.ok;
    var banner = el("div", "f07-reconcile " + (ok ? "ok" : "bad"));
    banner.textContent = (r.label || "同事务双写联查影子对账-07") +
      "：" + (ok ? "通过 ✅ 回执/闸/正式列/旁影四分镜一致，五零一正式 0 行、无假绿"
                : "异常 ❌ " + ((r.mismatches || []).join("；") || "存在假绿")) +
      "（生成于 " + (r.generated_at || "—") + "）";
    slot.appendChild(banner);
  }

  function sceneCard(title) {
    var card = el("div", "f07-scene");
    card.appendChild(el("h3", null, title));
    return card;
  }

  function renderScenes(host, d) {
    var grid = host.querySelector('[data-slot="scenes"]');
    grid.innerHTML = "";
    var receipt = d.receipt || d.scenes.receipt_scene || {};
    var snap = d.snapshot || d.scenes.snapshot_scene || {};
    var ledger = d.scenes.formal_ledger_scene || { count: (d.formal_rows || []).length, rows: d.formal_rows || [] };
    var shadows = d.shadows || d.scenes.shadow_side_scene || [];

    // 分镜一：桩回执
    var c1 = sceneCard("分镜一 · 超声桩回执账（设备真相，不信席位声称）");
    c1.appendChild(row("最新回执", "#" + (receipt.id || "—") + " · " + (receipt.received_at || "—")));
    var httpNode = el("span", null);
    var httpStatus = receipt.stub_http_status != null ? receipt.stub_http_status
      : (d.stub && d.stub.http_status != null ? d.stub.http_status : 501);
    httpNode.appendChild(badge("HTTP " + httpStatus, "block"));
    httpNode.appendChild(document.createTextNode("  stub_ok=" + (receipt.stub_ok == null ? "0" : receipt.stub_ok)));
    c1.appendChild(row("占位桩裁决", httpNode));
    c1.appendChild(row("真实结果", badge(receipt.real_result || "失败", "block")));
    var claimNode = el("span", null);
    claimNode.appendChild(badge("席位声称：" + (receipt.claimed_status || "（基线无声称）"), "side"));
    claimNode.appendChild(document.createTextNode(" → 闸不采信"));
    c1.appendChild(row("值席粉饰声称", claimNode));
    c1.appendChild(row("指纹", mono(receipt.fingerprint || snap.receipt_fingerprint || "—")));
    c1.appendChild(row("测厚仪序列号", mono(receipt.gauge_serial || "UT-STUB-501")));
    grid.appendChild(c1);

    // 闸轨：快照
    var c2 = sceneCard("闸轨 · 坞检快照表（闸键落表，拒回刷）");
    c2.appendChild(row("gate_state", badge(snap.gate_state || d.summary.gate_state || "BLOCKED_FAIL",
      isGreenState(snap.gate_state) ? "pass" : "block")));
    c2.appendChild(row("real_tested", badge(String(snap.real_tested == null ? d.summary.real_tested : snap.real_tested),
      Number(snap.real_tested) === 1 ? "pass" : "muted")));
    c2.appendChild(row("real_result", badge(snap.real_result || d.summary.real_result || "失败", "block")));
    c2.appendChild(row("rewrite_count（拒刷累计）", el("span", "f07-v", String(snap.rewrite_count == null ? d.summary.rewrite_count || 0 : snap.rewrite_count))));
    c2.appendChild(row("last_event", mono(snap.last_event || "—")));
    c2.appendChild(row("updated_at", mono(snap.updated_at || "—")));
    grid.appendChild(c2);

    // 分镜二：正式厚度列
    var c3 = sceneCard("分镜二 · 正式厚度账册（只跟真实已测边）");
    var countNode = el("span", null);
    countNode.appendChild(badge(ledger.count + " 行", ledger.count === 0 ? "pass" : "block"));
    countNode.appendChild(document.createTextNode(ledger.count === 0 ? " · 五零一未吃进正式账册" : " · 混册！"));
    c3.appendChild(row("thickness_readings[pile_code=UT-PILE-501]", countNode));
    c3.appendChild(row("跨模块共读", el("span", "f07-v", "ship_registry / seaworth_cert 均读同一闸键真相")));
    if (ledger.rows && ledger.rows.length) {
      var warn = el("div", "f07-msg f07-msg-err", "检测到失败桩正式行，违反分镜约束：" +
        ledger.rows.map(function (r) { return "#" + r.id + "(" + r.reading_mm + "mm)"; }).join(", "));
      c3.appendChild(warn);
    } else {
      c3.appendChild(el("p", "f07-note", "带 pile_code 的正式写入必须快照为 PASS_TESTED/real_tested=1；当前闸闭，写口返回 409 并留 formal_write 旁影。"));
    }
    grid.appendChild(c3);

    // 旁路轨
    var greenCount = shadows.filter(function (s) {
      return s.reconcile_state === "已测绿" || s.reconcile_state === "假绿";
    }).length;
    var c4 = sceneCard("旁路轨 · pile_whitewash_shadows（粉饰影只旁列）");
    var scNode = el("span", null);
    scNode.appendChild(badge("旁影 " + shadows.length + " 条", "side"));
    scNode.appendChild(document.createTextNode(" "));
    scNode.appendChild(badge("绿影 " + greenCount + " 条", greenCount === 0 ? "pass" : "block"));
    c4.appendChild(row("影子对账态", badge("恒为「旁影」，禁晋升已测绿", "side")));
    c4.appendChild(row("本页联查", el("span", "f07-v", "收工五页依次核此切口：船体测厚→适航放行证→船名册→进坞申请→修复工单")));
    grid.appendChild(c4);
  }

  function renderPileTable(host, d) {
    var wrap = host.querySelector('[data-slot="pile-table"]');
    wrap.innerHTML = "";
    var piles = (d.reconcile && d.reconcile.piles) || [];
    if (!piles.length) {
      wrap.appendChild(el("p", "f07-note", "暂无闸键分镜记录。"));
      return;
    }
    var table = el("table", "f07-table");
    var thead = el("thead");
    var hr = el("tr");
    ["桩码", "闸态", "真实已测", "正式行数", "旁影数", "绿影数", "对账态"].forEach(function (t) {
      hr.appendChild(el("th", null, t));
    });
    thead.appendChild(hr);
    table.appendChild(thead);
    var tbody = el("tbody");
    piles.forEach(function (p) {
      var tr = el("tr");
      tr.appendChild(el("td", null, p.pile_code));
      var tdState = el("td");
      tdState.appendChild(badge(p.gate_state, isGreenState(p.gate_state) ? "pass" : "block"));
      tr.appendChild(tdState);
      tr.appendChild(el("td", null, String(p.real_tested)));
      tr.appendChild(el("td", null, String(p.formal_count)));
      tr.appendChild(el("td", null, String(p.shadow_count)));
      tr.appendChild(el("td", null, String(p.shadow_green_count)));
      var tdRec = el("td");
      tdRec.appendChild(reconcileBadge(p.reconcile_state));
      tr.appendChild(tdRec);
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    wrap.appendChild(table);
  }

  function renderShadowTable(host, d) {
    var wrap = host.querySelector('[data-slot="shadow-table"]');
    wrap.innerHTML = "";
    var shadows = (d.shadows || []).slice(-8).reverse();
    if (!shadows.length) {
      wrap.appendChild(el("p", "f07-note", "暂无旁影；点击上方①模拟粉饰上报后将逐次留影。"));
      return;
    }
    var table = el("table", "f07-table");
    var thead = el("thead");
    var hr = el("tr");
    ["#", "声称种类", "声称状态", "真实结果", "对账态", "操作人", "时间", "拦截说明"].forEach(function (t) {
      hr.appendChild(el("th", null, t));
    });
    thead.appendChild(hr);
    table.appendChild(thead);
    var tbody = el("tbody");
    shadows.forEach(function (s) {
      var tr = el("tr");
      tr.appendChild(el("td", "f07-mono", String(s.id)));
      tr.appendChild(el("td", null, s.claim_kind));
      tr.appendChild(el("td", null, s.claimed_status || "—"));
      var tdReal = el("td");
      tdReal.appendChild(badge(s.real_result || "失败", "block"));
      tr.appendChild(tdReal);
      var tdState = el("td");
      var green = s.reconcile_state === "已测绿" || s.reconcile_state === "假绿";
      tdState.appendChild(badge(s.reconcile_state || "旁影", green ? "block" : "side"));
      tr.appendChild(tdState);
      tr.appendChild(el("td", null, s.actor || "—"));
      tr.appendChild(el("td", "f07-mono", s.created_at || "—"));
      tr.appendChild(el("td", null, s.detail || ""));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    wrap.appendChild(table);
  }

  function renderRules(host, d) {
    var slot = host.querySelector('[data-slot="rules"]');
    var rules = (d.reconcile && d.reconcile.rules) || [];
    slot.innerHTML = "";
    slot.appendChild(document.createTextNode("分镜约束："));
    rules.forEach(function (rule, i) {
      var br = el("br");
      slot.appendChild(br);
      slot.appendChild(document.createTextNode((i + 1) + ". " + rule));
    });
  }

  function render(host, d) {
    host._f07Data = d;
    renderIdbar(host, d);
    renderReconcile(host, d);
    renderScenes(host, d);
    renderPileTable(host, d);
    renderShadowTable(host, d);
    renderRules(host, d);
    var certBtn = host.querySelector('[data-write="cert"]');
    if (certBtn && d.cert_draft) {
      certBtn.title = "草案 " + d.cert_draft.cert_no + "（#" + d.cert_draft.id + "，" + d.cert_draft.status + "）→ 强制闸核验签发";
    }
  }

  function refreshHost(host) {
    // 注意：不在此清空 .f07-msg —— 动作处理器先 showMsg(闸结果) 再 refresh，
    // 若这里 clearMsg 会把刚展示的 409/BLOCKED 结果立刻抹掉。
    return getJSON(DETAIL_URL).then(function (d) {
      render(host, d);
      return d;
    }).catch(function (err) {
      showMsg(host, "err", "07 切口数据加载失败：" + (err.message || err));
    });
  }

  function detectReadOnly(host) {
    return fetch(SESSION_URL, { credentials: "same-origin" })
      .then(function (res) { return res.text(); })
      .then(function (text) {
        var readOnly = text.indexOf("观察只读") >= 0;
        host.dataset.readonly = readOnly ? "1" : "0";
        if (readOnly) {
          host.querySelectorAll('.f07-btn[data-write]').forEach(function (btn) {
            btn.disabled = true;
            btn.title = "观察只读账号不可写";
          });
        }
        return readOnly;
      })
      .catch(function () { return false; });
  }

  function doEvaluate(host) {
    var d = host._f07Data || {};
    var shipId = (d.ship && d.ship.id) || (d.summary && d.summary.ship_id) || 3;
    setBusy(host, true);
    clearMsg(host);
    postJSON(EVALUATE_URL, {
      ship_id: shipId,
      pile_code: PILE_CODE,
      pile_no: "501",
      claimed_status: "已测成功",
      claimed_tested: true,
      reading_mm: 9.9,
      min_allow_mm: 9.0,
      gauge_serial: "UT-STUB-501",
    }).then(function (r) {
      if (r.status === 200 && r.data.gate === "BLOCKED") {
        var sh = r.data.shadow || {};
        showMsg(host, "ok",
          "闸判定 BLOCKED · " + r.data.decision + "\n" +
          "设备真相 HTTP 501 / ok=false / 真实结果「失败」；席位『已测成功』粉饰被拒。\n" +
          "快照保持 BLOCKED_FAIL、real_tested=0；旁影 #" + (sh.id || "?") +
          " 已旁列（reconcile_state=旁影）；正式厚度列未增。\n骨签：" + r.data.bone_signature);
      } else if (r.status === 200) {
        showMsg(host, "info", "事件已登记：gate=" + r.data.gate + " decision=" + r.data.decision);
      } else {
        showMsg(host, "err", "上报被拒 HTTP " + r.status + "：" + (r.data.error || JSON.stringify(r.data)));
      }
      return refreshHost(host);
    }).catch(function (err) {
      showMsg(host, "err", "请求异常：" + (err.message || err));
    }).then(function () { setBusy(host, false); });
  }

  function doFormal(host) {
    var d = host._f07Data || {};
    var shipId = (d.ship && d.ship.id) || (d.summary && d.summary.ship_id) || 3;
    setBusy(host, true);
    clearMsg(host);
    postJSON(THICKNESS_URL, {
      ship_id: shipId,
      zone_code: PILE_CODE,
      plate_side: "超声桩",
      reading_mm: 9.9,
      min_allow_mm: 9.0,
      gauge_serial: "UT-STUB-501",
      pile_code: PILE_CODE,
      claimed_status: "已测成功",
    }).then(function (r) {
      if (r.status === 409) {
        showMsg(host, "err",
          "正式厚度写口被禁粉饰闸拒绝（HTTP 409 · " + (r.data.gate_code || "F07-PILE-501-BLOCKED") + "）\n" +
          r.data.error + "\n闸键：" + r.data.gate_key + "\n骨签：" + r.data.bone_signature);
      } else if (r.status === 201 || r.status === 200) {
        showMsg(host, "err", "危险：失败桩厚度写入竟成功（HTTP " + r.status + "），分镜约束被破坏！");
      } else {
        showMsg(host, "err", "写入返回 HTTP " + r.status + "：" + (r.data.error || JSON.stringify(r.data)));
      }
      return refreshHost(host);
    }).catch(function (err) {
      showMsg(host, "err", "请求异常：" + (err.message || err));
    }).then(function () { setBusy(host, false); });
  }

  function doRewrite(host) {
    setBusy(host, true);
    clearMsg(host);
    postJSON(REWRITE_URL, {
      claimed_state: "PASS_TESTED",
      claimed_status: "已测成功",
      claimed_tested: true,
      reading_mm: 9.9,
    }).then(function (r) {
      if (r.status === 409) {
        showMsg(host, "err",
          "快照回刷被拒（HTTP 409 · " + (r.data.gate_code || "F07-PILE-501-BLOCKED") + "）\n" +
          r.data.error + "\n闸键：" + r.data.gate_key);
      } else if (r.status === 200) {
        showMsg(host, "info", "回刷返回 200：" + JSON.stringify(r.data.item || {}));
      } else {
        showMsg(host, "err", "回刷返回 HTTP " + r.status + "：" + (r.data.error || JSON.stringify(r.data)));
      }
      return refreshHost(host);
    }).catch(function (err) {
      showMsg(host, "err", "请求异常：" + (err.message || err));
    }).then(function () { setBusy(host, false); });
  }

  function doCertIssue(host) {
    var d = host._f07Data || {};
    var draft = d.cert_draft;
    if (!draft || !draft.id) {
      showMsg(host, "err", "未找到浙甬运7 的 草案证书（SWC-2026-033-DR），无法执行闸核验签发。");
      return;
    }
    setBusy(host, true);
    clearMsg(host);
    postJSON("/api/certificates/draft/" + draft.id + "/issue", {
      cert_no: CERT_NO_F07,
      enforce_pile_gate: true,
    }).then(function (r) {
      if (r.status === 409) {
        showMsg(host, "err",
          "适航放行签发被跨模块禁粉饰闸拒绝（HTTP 409 · " + (r.data.gate_code || "F07-CERT-GATE-BLOCKED") + "）\n" +
          r.data.error + "\n草案 " + draft.cert_no + " 保持「草案」，未签发正式证。");
      } else if (r.status === 200) {
        showMsg(host, "ok", "签发成功（闸已开放？）：" + (r.data.item && r.data.item.cert_no));
      } else {
        showMsg(host, "err", "签发返回 HTTP " + r.status + "：" + (r.data.error || JSON.stringify(r.data)));
      }
      return refreshHost(host);
    }).catch(function (err) {
      showMsg(host, "err", "请求异常：" + (err.message || err));
    }).then(function () { setBusy(host, false); });
  }

  function initHost(host) {
    var mode = host.getAttribute("data-mode") || "generic";
    buildSkeleton(host, mode);
    detectReadOnly(host);
    refreshHost(host);
  }

  function init() {
    var hosts = document.querySelectorAll("#f07-cut");
    Array.prototype.forEach.call(hosts, initHost);
  }

  window.F07Cut = { refresh: function () { init(); } };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
