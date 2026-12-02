/* F07 前端 jsdom 渲染/点击冒烟（可选验证，需 `npm i jsdom` 或 NODE_PATH 指向含 jsdom 的 node_modules）。
 * 用法：
 *   node scripts/frontend_jsdom_smoke_07.js [base-url]
 * 默认 http://127.0.0.1:12926 ；会以 dispatcher 登录拿 cookie，
 * 加载 frontend/js/f07_cut.js 到真实 DOM，断言五页共用切口渲染与三个闸动作的 409/BLOCKED 消息。
 * 产物：archive/drydock-07/frontend_render_smoke.json
 */
const fs = require("fs");
const path = require("path");

let JSDOM;
try {
  ({ JSDOM } = require("jsdom"));
} catch (_e) {
  ({ JSDOM } = require("/tmp/f07jsdom/node_modules/jsdom"));
}

const ROOT = path.resolve(__dirname, "..");
const BASE = process.argv[2] || process.env.F07_BASE_URL || "http://127.0.0.1:12926";
const CUT_JS = path.join(ROOT, "frontend", "js", "f07_cut.js");
const OUT_JSON = path.join(ROOT, "archive", "drydock-07", "frontend_render_smoke.json");

const results = [];
function check(name, cond, detail) {
  results.push({ name, ok: !!cond, detail: detail || null });
  console.log(`${cond ? "PASS" : "FAIL"}  ${name}${detail ? " :: " + String(detail).slice(0, 220) : ""}`);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function waitFor(fn, timeout = 8000, label) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    try { const v = fn(); if (v) return v; } catch (e) {}
    await sleep(100);
  }
  throw new Error("waitFor timeout: " + label);
}

(async () => {
  const loginRes = await fetch(BASE + "/login", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: "username=dispatcher&password=drydock",
    redirect: "manual",
  });
  const setCookies = typeof loginRes.headers.getSetCookie === "function"
    ? loginRes.headers.getSetCookie() : [loginRes.headers.get("set-cookie")];
  const cookie = (setCookies[0] || "").split(";")[0];
  check("dispatcher login cookie obtained", /^session=/.test(cookie), cookie);

  const html = `<!DOCTYPE html><html lang="zh-CN"><head>
    <link rel="stylesheet" href="/static/css/f07_gate.css"></head>
    <body><p id="session-banner">当前：dispatcher（调度写库）</p>
    <div id="flash-bar" class="flash-bar hidden"></div>
    <section class="panel f07-cut-panel">
      <h2>07 切口 <span class="f07-bone-chip">drydock-07-超声桩五零一禁粉饰闸</span></h2>
      <div id="f07-cut" class="f07-cut-host" data-mode="cert"></div>
    </section></body></html>`;

  const dom = new JSDOM(html, { url: BASE + "/seaworth-cert", runScripts: "dangerously", pretendToBeVisual: true });
  const { window } = dom;
  const errors = [];
  window.addEventListener("error", (e) => errors.push("window.error: " + e.message));
  const gFetch = globalThis.fetch;
  window.fetch = (url, opts) => {
    opts = opts || {};
    const fullUrl = typeof url === "string" && url.startsWith("http") ? url : BASE + (url.startsWith("/") ? url : "/" + url);
    const headers = Object.assign({}, opts.headers || {}, { Cookie: cookie });
    return gFetch(fullUrl, Object.assign({}, opts, { headers }));
  };

  const code = fs.readFileSync(CUT_JS, "utf8");
  const scriptEl = window.document.createElement("script");
  scriptEl.textContent = code;
  window.document.body.appendChild(scriptEl);
  check("window.F07Cut exposed", typeof window.F07Cut === "object" && typeof window.F07Cut.refresh === "function");

  const host = window.document.getElementById("f07-cut");
  await waitFor(() => host.textContent.includes("BLOCKED_FAIL") && host.textContent.includes("OK_SPLIT"),
    8000, "initial render");

  const txt = host.textContent;
  check("renders bone signature", txt.includes("drydock-07-超声桩五零一禁粉饰闸"));
  check("renders tail signature", txt.includes("drydock-07"));
  check("renders ship/pile/gate key", txt.includes("浙甬运7") && txt.includes("UT-PILE-501")
    && txt.includes("drydock-07:坞检快照:浙甬运7:UT-PILE-501"));
  check("renders stub 501 truth", txt.includes("HTTP 501") && txt.includes("失败"));
  check("renders reconcile label", txt.includes("同事务双写联查影子对账-07"));
  check("formal ledger shows 0 rows", /正式厚度账册[\s\S]*?0 行/.test(txt));
  check("shadow table has rows", host.querySelectorAll('[data-slot="shadow-table"] table tbody tr').length > 0,
    host.querySelectorAll('[data-slot="shadow-table"] table tbody tr').length + " shadow rows");
  check("pile reconcile table has UT-PILE-501/OK_SPLIT",
    host.querySelector('[data-slot="pile-table"]').textContent.includes("UT-PILE-501")
    && host.querySelector('[data-slot="pile-table"]').textContent.includes("OK_SPLIT"));
  check("cert mode shows 4th cert button", !!host.querySelector('[data-write="cert"]'));
  check("write buttons enabled for dispatcher",
    Array.from(host.querySelectorAll('.f07-btn[data-write]')).every((b) => !b.disabled));
  check("no render error message", !host.querySelector(".f07-msg") || host.querySelector(".f07-msg").hidden
    || !host.querySelector(".f07-msg").textContent.includes("加载失败"),
    host.querySelector(".f07-msg") ? host.querySelector(".f07-msg").textContent.slice(0, 200) : "no msg");

  host.querySelector('[data-write="formal"]').click();
  await waitFor(() => {
    const m = host.querySelector(".f07-msg");
    return m && !m.hidden && m.textContent.includes("409") && m.textContent.includes("F07-PILE-501-BLOCKED");
  }, 10000, "formal click 409 message");
  check("click formal probe shows 409 block",
    host.querySelector(".f07-msg").textContent.includes("禁粉饰闸拒绝正式厚度入账"));

  host.querySelector('[data-write="cert"]').click();
  await waitFor(() => {
    const m = host.querySelector(".f07-msg");
    return m && !m.hidden && m.textContent.includes("F07-CERT-GATE-BLOCKED");
  }, 10000, "cert click 409 message");
  check("click cert enforce shows cross-module 409",
    host.querySelector(".f07-msg").textContent.includes("适航放行签发被跨模块禁粉饰闸拒绝")
    && host.querySelector(".f07-msg").textContent.includes("SWC-2026-033-DR"));

  host.querySelector('[data-write="evaluate"]').click();
  await waitFor(() => {
    const m = host.querySelector(".f07-msg");
    return m && !m.hidden && m.textContent.includes("BLOCKED") && m.textContent.includes("REJECT_WHITEWASH");
  }, 10000, "evaluate click message");
  check("click evaluate shows REJECT_WHITEWASH",
    host.querySelector(".f07-msg").className.includes("f07-msg-ok"));

  await sleep(300);
  check("no uncaught window errors", errors.length === 0, errors.join(" | "));

  const passed = results.every((r) => r.ok);
  const report = {
    artifact: "frontend_render_smoke_07",
    tool: "jsdom",
    harness: "scripts/frontend_jsdom_smoke_07.js",
    base_url: BASE,
    script: "frontend/js/f07_cut.js",
    mode: "cert",
    passed,
    total: results.length,
    failures: results.filter((r) => !r.ok),
    checks: results,
  };
  fs.writeFileSync(OUT_JSON, JSON.stringify(report, null, 2), "utf8");
  console.log(`\nJSDOM_SMOKE_${passed ? "PASS" : "FAIL"} ${results.filter((r) => r.ok).length}/${results.length} -> ${path.relative(ROOT, OUT_JSON)}`);
  process.exit(passed ? 0 : 3);
})().catch((e) => {
  console.error("SMOKE_HARNESS_ERROR", e);
  try {
    fs.writeFileSync(OUT_JSON, JSON.stringify({ passed: false, harness_error: String(e && e.stack || e) }, null, 2), "utf8");
  } catch (_) {}
  process.exit(2);
});
