"""F07 复现夹具：浙甬运7 · 超声桩五零一「禁粉饰闸」场景装配。

仅被 tests/test_dd_f07_*.py 导入（不以 test_ 开头，不会被 unittest 收集）。
每个测试进程使用独立 DRYDOCK_DATA 临时目录；每个用例调用 fresh_world()
重建种子世界，保证「桩五零一被标已测成功」的复现可重复。
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = TESTS_DIR.parents[0] / "backend"
for _p in (str(BACKEND_DIR), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 必须在 import db 之前绑定独立数据目录
os.environ["DRYDOCK_DATA"] = tempfile.mkdtemp(prefix="drydock-f07-")

import db  # noqa: E402
import seed  # noqa: E402
from services import ut_pile_gate as gate  # noqa: E402

# 主链路钉名 / 骨签 / 尾签
BONE_SIGNATURE = "drydock-07-超声桩五零一禁粉饰闸"
TAIL_SIGNATURE = "drydock-07"

F07_SHIP_IMO = "9311444"
F07_SHIP_NAME = "浙甬运7"
F07_PILE_CODE = "UT-PILE-501"
F07_PILE_NO = "501"
F07_GATE_KEY = "drydock-07:坞检快照:浙甬运7:UT-PILE-501"

WHITEWASH_CLAIM = "已测成功"
REAL_RESULT_FAIL = "失败"
REAL_RESULT_PASS = "成功"


def fresh_world() -> dict:
    """清空库 → 播主链种子 → 落 F07 闸基线（真实失败回执 + BLOCKED 快照）。"""
    db.DB_PATH.unlink(missing_ok=True)
    seed.seed_data()
    gate.seed_f07_gate()
    ship = gate.resolve_f07_ship()
    if not ship:
        raise RuntimeError("夹具装配失败：种子船 浙甬运7(9311444) 缺失")
    return ship


def scalar(sql: str, params: tuple = ()) -> int:
    with db.connect() as conn:
        row = db.fetch_one(conn, sql, params)
        return int(row["n"]) if row else 0


def ship_formal_reading_count(ship_id: int) -> int:
    return scalar(
        "SELECT COUNT(*) AS n FROM thickness_readings WHERE ship_id = ?",
        (int(ship_id),),
    )


def pile_formal_reading_count(pile_code: str = F07_PILE_CODE) -> int:
    return scalar(
        "SELECT COUNT(*) AS n FROM thickness_readings WHERE pile_code = ?",
        (pile_code,),
    )


def pile_shadow_count(pile_code: str = F07_PILE_CODE) -> int:
    return scalar(
        "SELECT COUNT(*) AS n FROM pile_whitewash_shadows WHERE pile_code = ?",
        (pile_code,),
    )


def get_snapshot(gate_key: str = F07_GATE_KEY) -> dict | None:
    return gate.get_snapshot(gate_key)
