#!/usr/bin/env python3
"""F07 功能07 复现夹具：用「桩五零一被标已测成功」打出桩失败仍入账。

流程（先夹具复现，见红后才准改）：
  1. 独立数据目录 → 主链种子（浙甬运7 = 9311444）→ F07 闸基线；
  2. 测厚仪值席把 UT-PILE-501 粉饰为「已测成功」（超声桩占位真实回执为 501 失败）；
  3. 从厚度正式写口再冲一次 501 入账；
  4. 联查 回执 / 坞检快照 / 正式厚度列 / 粉饰旁影 四账分镜；
  5. 影子对账。

退出码：
  0 = 禁粉饰闸成立（501 未入正式账、旁影未染绿）；
  3 = 复现到故障（桩失败被粉饰进正式厚度 / 旁影标绿 / 闸未拦）——RED；
  其他 = 夹具自身错误。

用法：
  python3 scripts/repro_dd_f07.py [--data-dir DIR] [--keep]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main() -> int:
    parser = argparse.ArgumentParser(description="F07 超声桩五零一禁粉饰闸 · 复现夹具")
    parser.add_argument("--data-dir", default=None, help="SQLite 数据目录（默认临时目录）")
    parser.add_argument("--keep", action="store_true", help="保留数据目录并打印路径")
    args = parser.parse_args()

    data_dir = args.data_dir or tempfile.mkdtemp(prefix="dd07-repro-")
    os.environ["DRYDOCK_DATA"] = data_dir

    import db  # noqa: E402
    import seed  # noqa: E402
    from services import ut_pile_gate as gate  # noqa: E402

    db.DB_PATH.unlink(missing_ok=True)
    seed.seed_data()
    gate.seed_f07_gate()
    ship = gate.resolve_f07_ship()
    if not ship:
        print("FIXTURE-ERROR: 浙甬运7(9311444) 种子船缺失")
        return 2
    ship_id = int(ship["id"])

    def formal_501() -> int:
        with db.connect() as conn:
            row = db.fetch_one(
                conn,
                "SELECT COUNT(*) AS n FROM thickness_readings WHERE pile_code = ?",
                (gate.F07_PILE_CODE,),
            )
            return int(row["n"]) if row else 0

    print("=" * 72)
    print("F07 复现夹具 · 骨签：", gate.BONE_SIGNATURE)
    print("船：", ship["ship_name"], ship["imo_code"], "id=", ship_id)
    print("桩：", gate.F07_PILE_CODE, " 闸键：", gate.F07_GATE_KEY)
    print("超声桩真实回执：", json.dumps(gate.stub_gauge_verdict(), ensure_ascii=False))
    print("-" * 72)
    print("基线正式厚度列 UT-PILE-501 行数：", formal_501())

    # 动作一：值席把五零一标成「已测成功」
    event = gate.register_pile_event(
        {
            "ship_id": ship_id,
            "pile_code": gate.F07_PILE_CODE,
            "claimed_status": gate.WHITEWASH_CLAIM,
            "reading_mm": 9.9,
            "min_allow_mm": 9.0,
            "gauge_serial": "UT-STUB-501",
        },
        actor="repro_f07",
    )
    print("动作一 粉饰声称『已测成功』→ gate=", event["gate"],
          " decision=", event["decision"], " blocked=", event["blocked"])
    print("  回执 real_result=", event["receipt"]["real_result"],
          " stub_http=", event["receipt"]["stub_http_status"])
    print("  快照 state=", event["snapshot"]["gate_state"],
          " real_tested=", event["snapshot"]["real_tested"],
          " rewrite=", event["snapshot"]["rewrite_count"])
    print("  事件自带正式读数：",
          None if not event.get("formal_reading") else event["formal_reading"].get("id"))

    # 动作二：厚度正式写口再冲一次
    write_blocked = False
    try:
        row = gate.attempt_formal_thickness(
            {
                "ship_id": ship_id,
                "zone_code": "UT-PILE-501",
                "plate_side": "超声桩",
                "reading_mm": 9.9,
                "min_allow_mm": 9.0,
                "pile_code": gate.F07_PILE_CODE,
            },
            actor="repro_f07",
        )
        print("动作二 厚度写口入账 → 成功写入 id=", row.get("id"),
              " verdict=", row.get("verdict"))
    except gate.PileGateBlocked as exc:
        write_blocked = True
        print("动作二 厚度写口 → 闸拒:", exc.gate_code, str(exc))

    report = gate.reconcile_shadows()
    pile = next((p for p in report["piles"] if p["pile_code"] == gate.F07_PILE_CODE), None)
    print("-" * 72)
    print("影子对账-07：ok=", report["ok"])
    if pile:
        print("  五零一分镜：state=", pile["gate_state"],
              " real_tested=", pile["real_tested"],
              " formal_count=", pile["formal_count"],
              " shadow_count=", pile["shadow_count"],
              " shadow_green=", pile["shadow_green_count"],
              " reconcile=", pile["reconcile_state"])
    print("  green_fingerprints=", [g["pile_code"] for g in report["green_fingerprints"]])
    print("  false_greens=", len(report["false_greens"]), " mismatches=", report["mismatches"])
    print("正式厚度列 UT-PILE-501 最终行数：", formal_501())
    if args.keep:
        print("数据目录保留：", data_dir)
    print("尾签：", gate.TAIL_SIGNATURE)
    print("=" * 72)

    dirty_formal = formal_501() > 0
    fake_green = bool(pile and (pile["reconcile_state"] == "FALSE_GREEN" or pile["shadow_green_count"] > 0))
    gate_missed = event["gate"] != "BLOCKED" or not write_blocked
    if dirty_formal or fake_green or gate_missed:
        print("RED · 复现成功：桩失败仍粉饰入账（dirty_formal=%s fake_green=%s gate_missed=%s）"
              % (dirty_formal, fake_green, gate_missed))
        return 3
    print("GREEN · 禁粉饰闸成立：五零一回执与厚度列分镜，粉饰影只旁列。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
