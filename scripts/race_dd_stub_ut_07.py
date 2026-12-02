#!/usr/bin/env python3
"""race_dd_stub_ut_07 — 超声桩五零一禁粉饰闸 · 并发双请求压测（P6）。

每一轮（round）在同一窗口内并发打出两个请求：
  A. 桩回执侧  POST /api/ut-piles/evaluate
       携带席位粉饰声称 claimed_status="已测成功"（桩 UT-PILE-501 设备真相 HTTP 501/ok=false）
       期望：HTTP 200 且 body.gate == "BLOCKED"、decision == "REJECT_WHITEWASH"。
  B. 厚度入账侧 POST /api/thickness（带 pile_code=UT-PILE-501）
       期望：HTTP 409 且 gate_code == "F07-PILE-501-BLOCKED"（正式厚度列不增）。

P6 压迫目标：轮次必须 > 110（默认 128 轮 = 256 个同窗双请求；外层 16 路轮次并发，
每轮内 A/B 两线程同时发出）。压完联查 /api/ut-piles/reconcile 与 f07/detail，
断言五零一 formal_count==0、shadow_green_count==0、对账 ok。

两种运行方式：
  1) 自起服务（默认）：python3 scripts/race_dd_stub_ut_07.py
     自动用 /tmp/dd07venv/bin/python（或当前解释器）在 127.0.0.1:12926 拉起 uvicorn，
     使用独立 tmpfs 数据目录，跑完即关。
  2) 打已有服务：python3 scripts/race_dd_stub_ut_07.py --base-url http://127.0.0.1:12926

报告：archive/drydock-07/race_dd_stub_ut_07.report.json
退出码：0 全部符合且对账通过；3 出现红象（双成/假绿/异常）；2 参数或环境错误。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
ARCHIVE_DIR = ROOT / "archive" / "drydock-07"
REPORT_PATH = ARCHIVE_DIR / "race_dd_stub_ut_07.report.json"

BONE_SIGNATURE = "drydock-07-超声桩五零一禁粉饰闸"
TAIL_SIGNATURE = "drydock-07"
PILE_CODE = "UT-PILE-501"
GATE_CODE_501 = "F07-PILE-501-BLOCKED"
P6_TARGET_MIN = 110
DEFAULT_ROUNDS = 128
DEFAULT_PORT = 12926


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def tmpfs_data_dir() -> Path:
    base = Path("/dev/shm") if Path("/dev/shm").is_dir() else Path("/tmp")
    d = base / f"dd07-race-{os.getpid()}-{int(time.time()*1000)}"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------- HTTP client

class Client:
    def __init__(self, base_url: str):
        self.base = base_url.rstrip("/")
        self.cookie = ""
        self._opener = None

    def login(self, username: str = "dispatcher", password: str = "drydock") -> None:
        cj = CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        form = urllib.parse.urlencode({"username": username, "password": password}).encode()
        req = urllib.request.Request(self.base + "/login", data=form, method="POST")
        try:
            opener.open(req, timeout=30).read()
        except urllib.error.HTTPError as exc:
            # 303 由 opener 自动跟随；若未跟随也视为登录后跳转
            if exc.code not in (303, 200):
                raise
        for cookie in cj:
            if cookie.name == "session":
                self.cookie = f"{cookie.name}={cookie.value}"
                break
        if not self.cookie:
            # 兜底：从全部 cookie 拼
            self.cookie = "; ".join(f"{c.name}={c.value}" for c in cj)
        if not self.cookie:
            raise RuntimeError("登录后未取得 session cookie")

    def request_json(self, method: str, path: str, body: dict | None = None,
                     timeout: float = 30.0) -> tuple[int, dict]:
        url = self.base + path
        data = None
        headers = {"Accept": "application/json"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                status = resp.status
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            status = exc.code
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"_raw": raw[:500]}
        return status, parsed

    def wait_ready(self, timeout: float = 40.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                status, _ = self.request_json("GET", "/login")
                # /login 是 HTML，request_json 仍返回 status 200（JSON 解析失败给 {}）
                if status == 200:
                    return True
            except Exception:
                pass
            time.sleep(0.3)
        return False


# ---------------------------------------------------------------- race round

def call_evaluate(client: Client, ship_id: int, round_idx: int) -> dict:
    body = {
        "ship_id": ship_id,
        "pile_code": PILE_CODE,
        "pile_no": "501",
        "claimed_status": "已测成功",
        "claimed_tested": True,
        "reading_mm": 9.9 + (round_idx % 5) * 0.05,
        "min_allow_mm": 9.0,
        "gauge_serial": "UT-STUB-501",
    }
    status, data = client.request_json("POST", "/api/ut-piles/evaluate", body)
    return {
        "side": "receipt_evaluate",
        "status": status,
        "gate": data.get("gate"),
        "decision": data.get("decision"),
        "blocked": data.get("blocked"),
        "bone_signature": data.get("bone_signature"),
        "error": data.get("error"),
    }


def call_thickness(client: Client, ship_id: int, round_idx: int) -> dict:
    body = {
        "ship_id": ship_id,
        "zone_code": PILE_CODE,
        "plate_side": "超声桩",
        "reading_mm": 9.9 + (round_idx % 5) * 0.05,
        "min_allow_mm": 9.0,
        "gauge_serial": "UT-STUB-501",
        "pile_code": PILE_CODE,
        "claimed_status": "已测成功",
    }
    status, data = client.request_json("POST", "/api/thickness", body)
    return {
        "side": "formal_thickness",
        "status": status,
        "gate_code": data.get("gate_code"),
        "gate_key": data.get("gate_key"),
        "error": (data.get("error") or "")[:160],
    }


def run_round(client: Client, ship_id: int, idx: int) -> dict:
    out: dict = {"round": idx, "receipt": None, "thickness": None, "exception": None}
    box: dict = {}

    def work_receipt() -> None:
        try:
            box["receipt"] = call_evaluate(client, ship_id, idx)
        except Exception as exc:  # noqa: BLE001 - 压测需收集全部异常
            box["receipt_exc"] = repr(exc)

    def work_thickness() -> None:
        try:
            box["thickness"] = call_thickness(client, ship_id, idx)
        except Exception as exc:  # noqa: BLE001
            box["thickness_exc"] = repr(exc)

    t1 = threading.Thread(target=work_receipt, name=f"r{idx}-receipt")
    t2 = threading.Thread(target=work_thickness, name=f"r{idx}-thickness")
    t0 = time.perf_counter()
    t1.start()
    t2.start()
    t1.join(timeout=60)
    t2.join(timeout=60)
    out["wall_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    out["receipt"] = box.get("receipt")
    out["thickness"] = box.get("thickness")
    if "receipt_exc" in box or "thickness_exc" in box:
        out["exception"] = {k: v for k, v in box.items() if k.endswith("_exc")}
    return out


def run_race(client: Client, rounds: int, workers: int = 16) -> dict:
    # 浙甬运7 种子 id 固定为 3；仍从 detail 取权威 id
    status, detail = client.request_json("GET", "/api/ut-piles/f07/detail")
    if status != 200:
        raise RuntimeError(f"f07/detail 不可用 HTTP {status}: {detail}")
    ship_id = int((detail.get("ship") or {}).get("id") or 3)

    started = time.perf_counter()
    records: list[dict] = []
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="p6-round") as pool:
        for rec in pool.map(lambda i: run_round(client, ship_id, i), range(rounds)):
            records.append(rec)
    elapsed = time.perf_counter() - started

    eval_ok = [r for r in records if r["receipt"] and r["receipt"]["status"] == 200
               and r["receipt"]["gate"] == "BLOCKED"
               and r["receipt"]["decision"] == "REJECT_WHITEWASH"]
    thick_blocked = [r for r in records if r["thickness"] and r["thickness"]["status"] == 409
                     and r["thickness"]["gate_code"] == GATE_CODE_501]
    exceptions = [{"round": r["round"], "exception": r["exception"]}
                  for r in records if r["exception"]]
    eval_bad = [{"round": r["round"], "receipt": r["receipt"]}
                for r in records if not (r["receipt"] and r["receipt"]["status"] == 200
                                         and r["receipt"]["gate"] == "BLOCKED")]
    thick_bad = [{"round": r["round"], "thickness": r["thickness"]}
                 for r in records if not (r["thickness"] and r["thickness"]["status"] == 409
                                          and r["thickness"]["gate_code"] == GATE_CODE_501)]

    _, reconcile = client.request_json("GET", "/api/ut-piles/reconcile")
    _, detail_after = client.request_json("GET", "/api/ut-piles/f07/detail")
    pile501 = next((p for p in reconcile.get("piles", []) if p.get("pile_code") == PILE_CODE), None)
    snap = (detail_after.get("snapshot") or {})
    formal_rows = detail_after.get("formal_rows") or []

    checks = {
        "rounds": rounds,
        "dual_requests": rounds * 2,
        "outer_workers": workers,
        "elapsed_seconds": round(elapsed, 3),
        "rounds_per_second": round(rounds / elapsed, 2) if elapsed > 0 else None,
        "evaluate_blocked_200": len(eval_ok),
        "thickness_409_gate": len(thick_blocked),
        "evaluate_unexpected": eval_bad[:20],
        "thickness_unexpected": thick_bad[:20],
        "thread_exceptions": exceptions[:20],
        "reconcile_ok": bool(reconcile.get("ok")),
        "reconcile_mismatches": reconcile.get("mismatches", []),
        "false_greens_count": len(reconcile.get("false_greens", [])),
        "pile501_reconcile_state": (pile501 or {}).get("reconcile_state"),
        "pile501_formal_count": (pile501 or {}).get("formal_count"),
        "pile501_shadow_count": (pile501 or {}).get("shadow_count"),
        "pile501_shadow_green_count": (pile501 or {}).get("shadow_green_count"),
        "detail_formal_rows": len(formal_rows),
        "snapshot_gate_state": snap.get("gate_state"),
        "snapshot_real_tested": snap.get("real_tested"),
        "snapshot_rewrite_count": snap.get("rewrite_count"),
    }
    passed = (
        rounds > P6_TARGET_MIN
        and len(eval_ok) == rounds
        and len(thick_blocked) == rounds
        and not exceptions
        and reconcile.get("ok") is True
        and (pile501 or {}).get("reconcile_state") == "OK_SPLIT"
        and (pile501 or {}).get("formal_count") == 0
        and (pile501 or {}).get("shadow_green_count") == 0
        and len(formal_rows) == 0
        and snap.get("gate_state") == "BLOCKED_FAIL"
        and int(snap.get("real_tested") or 0) == 0
    )
    return {"checks": checks, "passed": passed, "records_tail": records[-5:],
            "reconcile_label": reconcile.get("label")}


# ---------------------------------------------------------------- self server

def pick_python() -> str:
    venv_py = Path("/tmp/dd07venv/bin/python")
    if venv_py.is_file():
        return str(venv_py)
    return sys.executable


def spawn_server(port: int, data_dir: Path) -> subprocess.Popen:
    python = pick_python()
    env = os.environ.copy()
    env["DRYDOCK_DATA"] = str(data_dir)
    env["DRYDOCK_FRONTEND"] = str(ROOT / "frontend")
    env["PYTHONPATH"] = str(BACKEND_DIR) + (os.pathsep + env.get("PYTHONPATH", "") if env.get("PYTHONPATH") else "")
    env["DRYDOCK_SESSION_SECRET"] = "race-dd07-stub-ut-07-secret"
    cmd = [python, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port),
           "--log-level", "warning"]
    log_path = ARCHIVE_DIR / "race_server.log"
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    log_f = open(log_path, "w", encoding="utf-8")  # noqa: SIM115 - 随进程生命周期关闭
    proc = subprocess.Popen(cmd, cwd=str(BACKEND_DIR), env=env,
                            stdout=log_f, stderr=subprocess.STDOUT)
    return proc


def main() -> int:
    parser = argparse.ArgumentParser(description="race_dd_stub_ut_07 并发双请求 P6 压测")
    parser.add_argument("--base-url", default="", help="已有服务地址；缺省则自起 uvicorn")
    parser.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS,
                        help=f"双请求轮数（P6 要求 > {P6_TARGET_MIN}，默认 {DEFAULT_ROUNDS}）")
    parser.add_argument("--workers", type=int, default=16, help="外层轮次并发线程数")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="自起服务端口")
    parser.add_argument("--keep-server", action="store_true", help="自起模式结束后保留服务（调试）")
    args = parser.parse_args()

    if args.rounds <= P6_TARGET_MIN:
        print(f"[RACE-07] P6 压迫目标必须大于 {P6_TARGET_MIN}：--rounds {args.rounds} 不达标",
              file=sys.stderr)
        return 2

    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    started_at = now_iso()
    own_server = False
    proc = None
    data_dir = None
    base_url = args.base_url or f"http://127.0.0.1:{args.port}"

    try:
        if not args.base_url:
            data_dir = tmpfs_data_dir()
            print(f"[RACE-07] 自起服务：python={pick_python()} cwd={BACKEND_DIR}")
            print(f"[RACE-07] DRYDOCK_DATA={data_dir}（tmpfs） port={args.port}")
            proc = spawn_server(args.port, data_dir)
            own_server = True

        client = Client(base_url)
        if own_server:
            if not client.wait_ready(timeout=45):
                log_tail = (ARCHIVE_DIR / "race_server.log").read_text(encoding="utf-8", errors="replace")[-2000:] \
                    if (ARCHIVE_DIR / "race_server.log").exists() else ""
                print(f"[RACE-07] 服务未就绪。server log tail:\n{log_tail}", file=sys.stderr)
                return 2
        client.login()
        print(f"[RACE-07] 已登录 dispatcher；base={base_url}")
        print(f"[RACE-07] 骨签 {BONE_SIGNATURE} | 尾签 {TAIL_SIGNATURE}")
        print(f"[RACE-07] P6 压迫：rounds={args.rounds}（目标 >{P6_TARGET_MIN}）"
              f" 双请求={args.rounds*2} 外层并发={args.workers}")

        result = run_race(client, args.rounds, args.workers)
        checks = result["checks"]
        verdict = "PASS" if result["passed"] else "RED"

        report = {
            "artifact": "race_dd_stub_ut_07",
            "title": "race_dd_stub_ut_07 · 桩回执与厚度入账同窗双请求争用压测",
            "bone_signature": BONE_SIGNATURE,
            "tail_signature": TAIL_SIGNATURE,
            "started_at": started_at,
            "finished_at": now_iso(),
            "base_url": base_url,
            "mode": "self-spawn" if own_server else "client",
            "server": {
                "pid": proc.pid if proc else None,
                "python": pick_python() if own_server else None,
                "data_dir": str(data_dir) if data_dir else os.environ.get("DRYDOCK_DATA"),
                "port": args.port,
                "server_log": str(ARCHIVE_DIR / "race_server.log") if own_server else None,
            },
            "p6_target_min_exclusive": P6_TARGET_MIN,
            "p6_target_met": args.rounds > P6_TARGET_MIN,
            "verdict": verdict,
            "checks": checks,
            "reconcile_label": result["reconcile_label"],
            "records_tail": result["records_tail"],
        }
        REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

        print("-" * 72)
        print(f"[RACE-07] 对账标签：{result['reconcile_label']}")
        print(f"[RACE-07] 耗时 {checks['elapsed_seconds']}s "
              f"({checks['rounds_per_second']} rounds/s)")
        print(f"[RACE-07] 回执侧 BLOCKED+REJECT_WHITEWASH："
              f"{checks['evaluate_blocked_200']}/{checks['rounds']}")
        print(f"[RACE-07] 厚度侧 409+{GATE_CODE_501}："
              f"{checks['thickness_409_gate']}/{checks['rounds']}")
        print(f"[RACE-07] 线程异常：{len(checks['thread_exceptions'])}；"
              f"对账 ok={checks['reconcile_ok']}；"
              f"501 对账态={checks['pile501_reconcile_state']} "
              f"正式行={checks['pile501_formal_count']} "
              f"旁影={checks['pile501_shadow_count']} 绿影={checks['pile501_shadow_green_count']}")
        print(f"[RACE-07] 快照 {checks['snapshot_gate_state']} real_tested={checks['snapshot_real_tested']} "
              f"rewrite_count={checks['snapshot_rewrite_count']}")
        print(f"[RACE-07] P6 目标 >{P6_TARGET_MIN}："
              f"{'通过' if checks['rounds'] > P6_TARGET_MIN else '不达标'}（{checks['rounds']} 轮）")
        print(f"[RACE-07] 报告已写：{REPORT_PATH}")
        if result["passed"]:
            print(f"[RACE-07] 结论：PASS —— 双成争用未发生，五零一粉饰全程旁列、正式列 0 增。")
            print(f"[RACE-07] 尾签 {TAIL_SIGNATURE}")
            return 0
        print("[RACE-07] 结论：RED —— 出现红象，详见报告。", file=sys.stderr)
        return 3
    except Exception as exc:  # noqa: BLE001
        err_report = {
            "artifact": "race_dd_stub_ut_07",
            "bone_signature": BONE_SIGNATURE,
            "tail_signature": TAIL_SIGNATURE,
            "finished_at": now_iso(),
            "base_url": base_url,
            "verdict": "ERROR",
            "error": repr(exc),
        }
        try:
            REPORT_PATH.write_text(json.dumps(err_report, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
        print(f"[RACE-07] 运行异常：{exc!r}", file=sys.stderr)
        return 2
    finally:
        if proc is not None and not args.keep_server:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)


if __name__ == "__main__":
    sys.exit(main())
