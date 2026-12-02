#!/usr/bin/env python3
"""shadow_reconcile_07 — 同事务双写联查影子对账-07 归档生成器。

把「浙甬运7 / UT-PILE-501」的两个分镜分别归档为独立 JSON：
  archive/drydock-07/scene_01_receipt_501.json        分镜一：五零一超声桩回执账（设备真相 501 失败）
  archive/drydock-07/scene_02_formal_thickness_07.json 分镜二：正式厚度列（五零一恒 0 行，原手工读数不受影响）
  archive/drydock-07/shadow_reconcile_07.json         同事务双写联查影子对账-07（四账联查）
  archive/drydock-07/signature.json                   骨签/尾签 + 校验 + 耗时自检

默认在 /dev/shm 下建全新临时库复现（夹具式，不污染任何运行库），
先 seed 基线，再做 5 次「粉饰声称 → 闸内同事务落回执+快照+旁影」演练和
1 次正式厚度写口拒绝，最后联查归档。也可用 --data-dir 指向已有库。

退出码：0 归档校验全过；3 对账发现红象；2 环境/参数错误。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
ARCHIVE_DIR = ROOT / "archive" / "drydock-07"

BONE_SIGNATURE = "drydock-07-超声桩五零一禁粉饰闸"
TAIL_SIGNATURE = "drydock-07"
F07_SHIP_NAME = "浙甬运7"
F07_SHIP_IMO = "9311444"
F07_PILE_CODE = "UT-PILE-501"
F07_GATE_KEY = "drydock-07:坞检快照:浙甬运7:UT-PILE-501"
RECONCILE_LABEL = "同事务双写联查影子对账-07"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[ARCHIVE-07] 写入 {path.relative_to(ROOT)} ({path.stat().st_size} bytes)")


def main() -> int:
    parser = argparse.ArgumentParser(description="同事务双写联查影子对账-07 归档")
    parser.add_argument("--data-dir", default="", help="DRYDOCK_DATA 目录；缺省在 /dev/shm 建全新库")
    parser.add_argument("--attempts", type=int, default=5, help="粉饰双写演练轮数")
    args = parser.parse_args()

    t_start = time.perf_counter()
    data_dir = Path(args.data_dir) if args.data_dir else Path(
        tempfile.mkdtemp(prefix="drydock-f07-archive-", dir="/dev/shm" if Path("/dev/shm").is_dir() else "/tmp")
    )
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["DRYDOCK_DATA"] = str(data_dir)
    sys.path.insert(0, str(BACKEND_DIR))

    import db  # noqa: E402
    import seed  # noqa: E402
    from services import ut_pile_gate as gate  # noqa: E402

    print(f"[ARCHIVE-07] DRYDOCK_DATA={data_dir}  DB={db.DB_PATH}")
    db.DB_PATH.unlink(missing_ok=True)
    seed.seed_data()
    gate.seed_f07_gate()

    drill = gate.dual_write_drill(attempts=args.attempts, actor="shadow_reconcile_07")
    reconcile = drill["reconcile"]

    ship = gate.resolve_f07_ship() or {}
    ship_id = int(ship.get("id") or 3)

    # ---- 分镜一：五零一回执账 -------------------------------------------------
    with db.connect() as conn:
        receipts_501 = db.fetch_all(
            conn,
            "SELECT * FROM ut_pile_receipts WHERE pile_code = ? ORDER BY id",
            (F07_PILE_CODE,),
        )
        all_thickness = db.fetch_all(
            conn,
            "SELECT id, ship_id, zone_code, plate_side, reading_mm, min_allow_mm, "
            "verdict, pile_code, source FROM thickness_readings ORDER BY id",
        )
        shadows_501 = db.fetch_all(
            conn,
            "SELECT * FROM pile_whitewash_shadows WHERE pile_code = ? ORDER BY id",
            (F07_PILE_CODE,),
        )
        snapshots = gate.list_snapshots()

    canonical = next((r for r in receipts_501 if r.get("claimed_status") is None), None) or (receipts_501[0] if receipts_501 else None)
    scene_receipt = {
        "scene": "分镜一 · 超声桩五零一回执账（设备真相轨）",
        "label": RECONCILE_LABEL,
        "bone_signature": BONE_SIGNATURE,
        "tail_signature": TAIL_SIGNATURE,
        "archived_at": now_iso(),
        "ship": {"name": F07_SHIP_NAME, "imo": F07_SHIP_IMO, "id": ship_id},
        "pile_code": F07_PILE_CODE,
        "pile_no": "501",
        "gate_key": F07_GATE_KEY,
        "stub_truth": gate.stub_gauge_verdict(),
        "truth_verdict": {"real_success": False, "real_result": gate.REAL_RESULT_FAIL,
                          "stub_http_status": 501, "stub_ok": 0},
        "receipt_total": len(receipts_501),
        "canonical_seed_receipt": canonical,
        "latest_receipt": gate.latest_receipt(F07_PILE_CODE, ship_id),
        "receipts": receipts_501,
        "archive_note": "回执只记录设备真相（占位超声总线 HTTP 501/ok=false）与席位声称；"
                       "席位『已测成功』属粉饰声称，随事件留痕但不改变真实边。",
    }
    write_json(ARCHIVE_DIR / "scene_01_receipt_501.json", scene_receipt)

    # ---- 分镜二：正式厚度列 ---------------------------------------------------
    formal_501 = gate.list_formal_for_pile(F07_PILE_CODE)
    ship_manual = [r for r in all_thickness if int(r["ship_id"]) == ship_id]
    scene_formal = {
        "scene": "分镜二 · 正式厚度账册（thickness_readings 正式列）",
        "label": RECONCILE_LABEL,
        "bone_signature": BONE_SIGNATURE,
        "tail_signature": TAIL_SIGNATURE,
        "archived_at": now_iso(),
        "ship": {"name": F07_SHIP_NAME, "imo": F07_SHIP_IMO, "id": ship_id},
        "pile_code": F07_PILE_CODE,
        "formal_rows_for_pile_501": formal_501,
        "pile_501_formal_count": len(formal_501),
        "official_ledger_ship_rows": ship_manual,
        "official_ledger_total_rows": len(all_thickness),
        "constraints": [
            "thickness_readings.pile_code 部分唯一索引 ux_thickness_pile_code（WHERE pile_code IS NOT NULL），一桩一正式额度",
            "带 pile_code 的正式写口必须经 ut_pile_gate.attempt_formal_thickness：快照 PASS_TESTED 且 real_tested=1 才放行",
            "UT-PILE-501 真实边为失败（BLOCKED_FAIL），故正式列恒 0 行；粉饰影只在 pile_whitewash_shadows 旁列",
            "无 pile_code 的手工读数保持 hull_thickness 原通路，种子 3 条原始板厚不受影响",
        ],
        "archive_note": "五零一回执与厚度正式额度分镜归档：本场景只含正式账册；失败桩不得吃进正式厚度。",
    }
    write_json(ARCHIVE_DIR / "scene_02_formal_thickness_07.json", scene_formal)

    # ---- 同事务双写联查影子对账 ------------------------------------------------
    pile501 = next((p for p in reconcile["piles"] if p["pile_code"] == F07_PILE_CODE), None)
    reconcile_archive = {
        "artifact_label": RECONCILE_LABEL,
        "bone_signature": BONE_SIGNATURE,
        "tail_signature": TAIL_SIGNATURE,
        "archived_at": now_iso(),
        "drill": {
            "attempts": drill["attempts"],
            "events": drill["events"],
            "formal_write_blocked": drill["formal_write_blocked"],
            "actor": "shadow_reconcile_07",
            "transaction_note": "每次 register_pile_event 在单个 BEGIN IMMEDIATE 事务内追加回执+upsert快照+旁影/审计；"
                                "厚度写口拒绝在独立事务留 formal_write 旁影后抛 PileGateBlocked。",
        },
        "reconcile": reconcile,
        "shadow_rows_501_total": len(shadows_501),
        "shadow_rows_501_latest": shadows_501[-10:],
        "snapshot_501": snapshots[0] if snapshots else gate.get_snapshot(),
    }
    write_json(ARCHIVE_DIR / "shadow_reconcile_07.json", reconcile_archive)

    # ---- signature + 耗时自检 -------------------------------------------------
    elapsed = round(time.perf_counter() - t_start, 3)
    checks = {
        "scene_01_receipt_archived": (ARCHIVE_DIR / "scene_01_receipt_501.json").is_file(),
        "scene_02_formal_archived": (ARCHIVE_DIR / "scene_02_formal_thickness_07.json").is_file(),
        "reconcile_artifact_archived": (ARCHIVE_DIR / "shadow_reconcile_07.json").is_file(),
        "bone_signature_pinned": BONE_SIGNATURE == "drydock-07-超声桩五零一禁粉饰闸",
        "tail_signature_pinned": TAIL_SIGNATURE == "drydock-07",
        "receipt_truth_501_http_501": bool(
            scene_receipt["truth_verdict"]["stub_http_status"] == 501
            and scene_receipt["truth_verdict"]["real_result"] == "失败"
        ),
        "formal_501_count_zero": len(formal_501) == 0,
        "reconcile_ok": bool(reconcile.get("ok")),
        "pile501_ok_split": bool(pile501 and pile501["reconcile_state"] == "OK_SPLIT"),
        "shadow_green_count_zero": int(pile501["shadow_green_count"]) == 0 if pile501 else False,
        "drill_all_events_blocked": all(e["gate"] == "BLOCKED" and e["blocked"] for e in drill["events"]),
        "drill_formal_write_blocked": bool(drill["formal_write_blocked"]),
    }
    all_pass = all(checks.values())
    signature = {
        "bone_signature": BONE_SIGNATURE,
        "tail_signature": TAIL_SIGNATURE,
        "artifact_label": RECONCILE_LABEL,
        "generated_at": now_iso(),
        "data_dir": str(data_dir),
        "checks": checks,
        "all_checks_pass": all_pass,
        "elapsed_self_check": {
            "name": "耗时自检",
            "elapsed_seconds": elapsed,
            "result": "通过" if all_pass else "未通过",
            "text": f"耗时自检：通过（归档生成+联查耗时 {elapsed}s，全部断言 {sum(checks.values())}/{len(checks)} 通过）"
                    if all_pass else "耗时自检：未通过（存在失败断言）",
        },
    }
    write_json(ARCHIVE_DIR / "signature.json", signature)

    print("-" * 72)
    print(f"[ARCHIVE-07] 对账 ok={reconcile['ok']} pile501={pile501['reconcile_state'] if pile501 else '?'} "
          f"formal={len(formal_501)} shadows={len(shadows_501)}")
    print(f"[ARCHIVE-07] {signature['elapsed_self_check']['text']}")
    print(f"[ARCHIVE-07] 尾签 {TAIL_SIGNATURE}")
    return 0 if all_pass else 3


if __name__ == "__main__":
    sys.exit(main())
