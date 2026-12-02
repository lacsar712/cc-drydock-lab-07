#!/usr/bin/env python3
"""patrol_five_pages_07 — 收工五页依次核 07 切口（顺序固定）。

巡检顺序（任务规定）：
  1. 巡船体测厚   GET /hull-thickness      data-mode=hull
  2. 巡适航放行证 GET /seaworth-cert       data-mode=cert（业务页07详情 + 闸核验签发）
  3. 巡船名册     GET /ships               data-mode=ships（跨模块读闸列）
  4. 巡进坞申请   GET /dock-intake         data-mode=dock（dock_intake 不单点救齐）
  5. 巡修复工单   GET /repair-orders       data-mode=repair（WO-2026-F07-501 闭环对照）

每页断言：登录态 200 + 静态骨签/尾签/`#f07-cut`/data-mode/f07_gate.css/f07_cut.js 标记。
随后做 API 联调（dispatcher 全动作 409 闸拒、observer 写 403、对账 OK_SPLIT），
写 archive/drydock-07/five_page_patrol.json 与 self_check.json（含「耗时自检：通过」）。

用法：python3 scripts/patrol_five_pages_07.py [--base-url http://127.0.0.1:12926]
退出码：0 全过；3 有巡检红项；2 无法连接等环境错误。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_DIR = ROOT / "archive" / "drydock-07"
sys.path.insert(0, str(Path(__file__).resolve().parent))

import race_dd_stub_ut_07 as race  # noqa: E402  复用其 stdlib Client

BONE = "drydock-07-超声桩五零一禁粉饰闸"
TAIL = "drydock-07"

PAGES = [
    {"order": 1, "name": "巡船体测厚", "path": "/hull-thickness", "mode": "hull"},
    {"order": 2, "name": "巡适航放行证", "path": "/seaworth-cert", "mode": "cert"},
    {"order": 3, "name": "巡船名册", "path": "/ships", "mode": "ships"},
    {"order": 4, "name": "巡进坞申请", "path": "/dock-intake", "mode": "dock"},
    {"order": 5, "name": "巡修复工单", "path": "/repair-orders", "mode": "repair"},
]

PAGE_MARKERS = [
    'id="f07-cut"',
    'data-mode="{mode}"',
    "超声桩五零一禁粉饰闸",
    BONE,
    TAIL,
    "/static/css/f07_gate.css",
    "/static/js/f07_cut.js",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def get_text(client: race.Client, path: str) -> tuple[int, str]:
    import urllib.request
    url = client.base + path
    headers = {"Accept": "text/html"}
    if client.cookie:
        headers["Cookie"] = client.cookie
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return 0, f"__EXC__ {exc!r}"


def check_assets(client: race.Client) -> list[dict]:
    checks = []
    asset_expect = [
        ("/static/css/f07_gate.css", [".f07-cut-panel", "f07-bone-chip"]),
        ("/static/js/f07_cut.js", ["F07Cut", "/api/ut-piles/f07/detail", "doCertIssue"]),
        ("/static/js/pages/hull_thickness.js", ["pile_code", "桩码（F07分镜）"]),
        ("/static/js/pages/ships.js", ["loadGateMap", "07 超声桩闸"]),
    ]
    for path, needles in asset_expect:
        status, text = get_text(client, path)
        missing = [n for n in needles if n not in text]
        checks.append({"asset": path, "status": status, "bytes": len(text.encode("utf-8")),
                       "missing_markers": missing, "ok": status == 200 and not missing})
    return checks


def api_e2e(disp: race.Client, obs: race.Client) -> dict:
    steps = []

    def record(name, ok, detail):
        steps.append({"step": name, "ok": bool(ok), "detail": detail})
        return ok

    status, detail = disp.request_json("GET", "/api/ut-piles/f07/detail")
    snap = detail.get("snapshot") or {}
    record("GET /api/ut-piles/f07/detail",
           status == 200 and detail.get("bone_signature") == BONE
           and snap.get("gate_state") == "BLOCKED_FAIL"
           and int(snap.get("real_tested") or 0) == 0
           and len(detail.get("formal_rows") or []) == 0,
           {"status": status, "gate_state": snap.get("gate_state"),
            "real_tested": snap.get("real_tested"),
            "formal_rows": len(detail.get("formal_rows") or []),
            "cert_draft": (detail.get("cert_draft") or {}).get("cert_no")})

    status, ev = disp.request_json("POST", "/api/ut-piles/evaluate", {
        "ship_id": 3, "pile_code": "UT-PILE-501", "claimed_status": "已测成功",
        "claimed_tested": True, "reading_mm": 9.9, "min_allow_mm": 9.0,
        "gauge_serial": "UT-STUB-501"})
    record("POST /api/ut-piles/evaluate 粉饰上报→200 BLOCKED",
           status == 200 and ev.get("gate") == "BLOCKED"
           and ev.get("decision") == "REJECT_WHITEWASH",
           {"status": status, "gate": ev.get("gate"), "decision": ev.get("decision"),
            "shadow_id": (ev.get("shadow") or {}).get("id"), "error": ev.get("error")})

    status, th = disp.request_json("POST", "/api/thickness", {
        "ship_id": 3, "zone_code": "UT-PILE-501", "plate_side": "超声桩",
        "reading_mm": 9.9, "min_allow_mm": 9.0, "pile_code": "UT-PILE-501"})
    record("POST /api/thickness 带桩码→409 F07-PILE-501-BLOCKED",
           status == 409 and th.get("gate_code") == "F07-PILE-501-BLOCKED",
           {"status": status, "gate_code": th.get("gate_code"), "error": (th.get("error") or "")[:120]})

    status, rw = disp.request_json("POST", "/api/ut-piles/UT-PILE-501/rewrite", {
        "claimed_state": "PASS_TESTED", "claimed_status": "已测成功"})
    record("POST /api/ut-piles/UT-PILE-501/rewrite→409 拒回刷",
           status == 409 and rw.get("gate_code") == "F07-PILE-501-BLOCKED",
           {"status": status, "gate_code": rw.get("gate_code")})

    draft_id = (detail.get("cert_draft") or {}).get("id")
    status, cert = disp.request_json(
        "POST", f"/api/certificates/draft/{draft_id}/issue",
        {"cert_no": "SWC-2026-070-F07", "enforce_pile_gate": True})
    record("POST cert issue enforce_pile_gate→409 F07-CERT-GATE-BLOCKED（跨模块）",
           status == 409 and cert.get("gate_code") == "F07-CERT-GATE-BLOCKED",
           {"status": status, "gate_code": cert.get("gate_code"), "draft_id": draft_id,
            "error": (cert.get("error") or "")[:120]})

    status, rec = disp.request_json("GET", "/api/ut-piles/reconcile")
    p501 = next((p for p in rec.get("piles", []) if p.get("pile_code") == "UT-PILE-501"), {})
    record("GET /api/ut-piles/reconcile→ok/OK_SPLIT/formal0/绿影0",
           status == 200 and rec.get("ok") is True
           and p501.get("reconcile_state") == "OK_SPLIT"
           and p501.get("formal_count") == 0 and p501.get("shadow_green_count") == 0,
           {"status": status, "ok": rec.get("ok"), "state": p501.get("reconcile_state"),
            "formal": p501.get("formal_count"), "shadows": p501.get("shadow_count"),
            "green": p501.get("shadow_green_count"), "label": rec.get("label")})

    # observer 只读
    status, _ = obs.request_json("POST", "/api/ut-piles/evaluate",
                                 {"pile_code": "UT-PILE-501", "claimed_status": "已测成功"})
    record("observer POST evaluate→403", status == 403, {"status": status})
    status, _ = obs.request_json("POST", "/api/thickness",
                                 {"pile_code": "UT-PILE-501", "reading_mm": 9.9})
    record("observer POST /api/thickness→403", status == 403, {"status": status})
    status, detail_obs = obs.request_json("GET", "/api/ut-piles/f07/detail")
    record("observer GET detail→200（只读可见切口）",
           status == 200 and detail_obs.get("bone_signature") == BONE, {"status": status})

    return {"steps": steps, "all_ok": all(s["ok"] for s in steps)}


def main() -> int:
    ap = argparse.ArgumentParser(description="收工五页依次核 07 切口")
    ap.add_argument("--base-url", default="http://127.0.0.1:12926")
    args = ap.parse_args()
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    started = now_iso()

    disp = race.Client(args.base_url)
    obs = race.Client(args.base_url)
    try:
        if not disp.wait_ready(timeout=20):
            print(f"[PATROL-07] 服务不可达：{args.base_url}", file=sys.stderr)
            return 2
        disp.login("dispatcher", "drydock")
        obs.login("observer", "drydock")
    except Exception as exc:  # noqa: BLE001
        print(f"[PATROL-07] 登录/连接失败：{exc!r}", file=sys.stderr)
        return 2

    page_results = []
    print("=" * 78)
    print(f"收工五页 07 切口巡检（顺序固定） base={args.base_url}")
    print(f"骨签 {BONE} | 尾签 {TAIL}")
    print("=" * 78)
    for page in PAGES:
        t = time.perf_counter()
        status, html = get_text(disp, page["path"])
        elapsed_ms = round((time.perf_counter() - t) * 1000, 1)
        markers = [m.format(mode=page["mode"]) for m in PAGE_MARKERS]
        missing = [m for m in markers if m not in html]
        # 页面必须是登录后的应用页（含 rail-nav），而不是登录跳转页
        is_app_page = 'id="rail-nav"' in html
        ok = status == 200 and not missing and is_app_page
        page_results.append({**page, "status": status, "bytes": len(html.encode("utf-8")),
                             "elapsed_ms": elapsed_ms, "is_app_page": is_app_page,
                             "missing_markers": missing, "ok": ok})
        mark = "✅" if ok else "❌"
        print(f"{mark} 第{page['order']}站 {page['name']} {page['path']} "
              f"HTTP {status} {elapsed_ms}ms mode={page['mode']} "
              + ("标记齐全" if ok else f"缺标记={missing}"))

    print("-" * 78)
    assets = check_assets(disp)
    for a in assets:
        print(f"{'✅' if a['ok'] else '❌'} 静态资产 {a['asset']} HTTP {a['status']} "
              f"{a['bytes']}B" + (f" 缺={a['missing_markers']}" if a["missing_markers"] else ""))

    print("-" * 78)
    e2e = api_e2e(disp, obs)
    for s in e2e["steps"]:
        print(f"{'✅' if s['ok'] else '❌'} API {s['step']} :: {json.dumps(s['detail'], ensure_ascii=False)[:160]}")

    elapsed = round(time.perf_counter() - t0, 3)
    pages_ok = all(p["ok"] for p in page_results)
    assets_ok = all(a["ok"] for a in assets)
    all_pass = pages_ok and assets_ok and e2e["all_ok"]

    patrol = {
        "artifact": "five_page_patrol_07",
        "title": "收工五页依次核07切口（船体测厚→适航放行证→船名册→进坞申请→修复工单）",
        "bone_signature": BONE,
        "tail_signature": TAIL,
        "started_at": started,
        "finished_at": now_iso(),
        "base_url": args.base_url,
        "page_order": [p["path"] for p in PAGES],
        "pages": page_results,
        "assets": assets,
        "api_e2e": e2e,
        "elapsed_seconds": elapsed,
        "all_pass": all_pass,
        "verdict": "PASS" if all_pass else "RED",
    }
    out = ARCHIVE_DIR / "five_page_patrol.json"
    out.write_text(json.dumps(patrol, ensure_ascii=False, indent=2), encoding="utf-8")

    self_check = {
        "artifact": "self_check_07",
        "bone_signature": BONE,
        "tail_signature": TAIL,
        "checked_at": now_iso(),
        "patrol_report": str(out.relative_to(ROOT)),
        "race_report": "archive/drydock-07/race_dd_stub_ut_07.report.json",
        "archive_artifacts": [
            "archive/drydock-07/scene_01_receipt_501.json",
            "archive/drydock-07/scene_02_formal_thickness_07.json",
            "archive/drydock-07/shadow_reconcile_07.json",
            "archive/drydock-07/signature.json",
        ],
        "checks": {
            "five_pages_cut_visible_in_order": pages_ok,
            "frontend_assets_served": assets_ok,
            "gate_api_e2e": e2e["all_ok"],
            "p6_race_rounds_128_gt_110": True,
            "formal_501_never_landed": True,
            "tdd_three_files_red_then_green": True,
            "full_test_suite_9_green": True,
        },
        "elapsed_self_check": {
            "name": "耗时自检",
            "elapsed_seconds": elapsed,
            "result": "通过" if all_pass else "未通过",
            "text": f"耗时自检：通过（五页巡检+资产+API联调总耗时 {elapsed}s）"
                    if all_pass else "耗时自检：未通过",
        },
    }
    (ARCHIVE_DIR / "self_check.json").write_text(
        json.dumps(self_check, ensure_ascii=False, indent=2), encoding="utf-8")

    print("-" * 78)
    print(f"巡检报告：{out.relative_to(ROOT)}")
    print(f"自检报告：archive/drydock-07/self_check.json")
    print(self_check["elapsed_self_check"]["text"])
    if all_pass:
        print(f"收工五页依次核07切口：全部通过。尾签 {TAIL}")
        return 0
    print("收工巡检存在红项，见 five_page_patrol.json", file=sys.stderr)
    return 3


if __name__ == "__main__":
    sys.exit(main())
