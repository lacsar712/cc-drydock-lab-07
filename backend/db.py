"""SQLite connection and schema helpers for 坞检台."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

DATA_DIR = Path(os.environ.get("DRYDOCK_DATA", "/data"))
DB_PATH = DATA_DIR / "drydock.sqlite3"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    imo_code TEXT NOT NULL UNIQUE,
    ship_name TEXT NOT NULL,
    ship_type TEXT NOT NULL,
    gross_tonnage REAL NOT NULL,
    flag_state TEXT NOT NULL,
    dock_status TEXT NOT NULL DEFAULT '在港待坞',
    last_drydock_at TEXT,
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dock_applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ship_id INTEGER NOT NULL REFERENCES ships(id),
    apply_no TEXT NOT NULL UNIQUE,
    planned_berth TEXT NOT NULL,
    planned_start TEXT NOT NULL,
    planned_end TEXT NOT NULL,
    priority TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '待排坞',
    applicant TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS thickness_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ship_id INTEGER NOT NULL REFERENCES ships(id),
    zone_code TEXT NOT NULL,
    plate_side TEXT NOT NULL,
    reading_mm REAL NOT NULL,
    min_allow_mm REAL NOT NULL,
    gauge_serial TEXT,
    taken_at TEXT NOT NULL,
    measured_by TEXT NOT NULL,
    verdict TEXT NOT NULL,
    pile_code TEXT,
    source TEXT NOT NULL DEFAULT 'manual'
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_thickness_pile_code
    ON thickness_readings(pile_code) WHERE pile_code IS NOT NULL;

CREATE TABLE IF NOT EXISTS defect_grades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ship_id INTEGER NOT NULL REFERENCES ships(id),
    defect_code TEXT NOT NULL,
    location TEXT NOT NULL,
    grade TEXT NOT NULL,
    description TEXT NOT NULL,
    linked_reading_id INTEGER REFERENCES thickness_readings(id),
    status TEXT NOT NULL DEFAULT '待复核',
    graded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS repair_work_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ship_id INTEGER NOT NULL REFERENCES ships(id),
    wo_no TEXT NOT NULL UNIQUE,
    defect_id INTEGER REFERENCES defect_grades(id),
    trade TEXT NOT NULL,
    scope_text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '待派发',
    dispatcher TEXT,
    started_at TEXT,
    closed_at TEXT
);

CREATE TABLE IF NOT EXISTS seaworth_certificates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ship_id INTEGER NOT NULL REFERENCES ships(id),
    cert_no TEXT NOT NULL UNIQUE,
    cert_kind TEXT NOT NULL,
    issued_at TEXT,
    issued_by TEXT,
    void_reason TEXT,
    superseded_by INTEGER REFERENCES seaworth_certificates(id),
    status TEXT NOT NULL DEFAULT '草案',
    remarks TEXT
);

CREATE TABLE IF NOT EXISTS detention_vault (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ship_id INTEGER NOT NULL REFERENCES ships(id),
    vault_tag TEXT NOT NULL UNIQUE,
    reason TEXT NOT NULL,
    held_items TEXT NOT NULL,
    placed_at TEXT NOT NULL,
    released_at TEXT,
    status TEXT NOT NULL DEFAULT '扣留中'
);

CREATE TABLE IF NOT EXISTS exit_surveys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ship_id INTEGER NOT NULL REFERENCES ships(id),
    survey_no TEXT NOT NULL UNIQUE,
    checklist_json TEXT NOT NULL,
    result TEXT NOT NULL DEFAULT '待贯验',
    surveyed_by TEXT,
    surveyed_at TEXT,
    gate_clearance TEXT NOT NULL DEFAULT '未放行'
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id INTEGER,
    detail TEXT,
    created_at TEXT NOT NULL
);

-- F07 超声桩回执账（分镜一：设备真实回执，只认真实总线结果）
CREATE TABLE IF NOT EXISTS ut_pile_receipts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ship_id INTEGER NOT NULL REFERENCES ships(id),
    pile_code TEXT NOT NULL,
    pile_no TEXT,
    gate_key TEXT NOT NULL,
    gauge_serial TEXT,
    stub_http_status INTEGER NOT NULL,
    stub_ok INTEGER NOT NULL,
    real_result TEXT NOT NULL,
    claimed_status TEXT,
    reading_mm REAL,
    min_allow_mm REAL,
    fingerprint TEXT NOT NULL,
    raw_json TEXT,
    received_at TEXT NOT NULL
);

-- F07 坞检快照表：桩失败闸键落此表，BLOCKED_FAIL 拒回刷
CREATE TABLE IF NOT EXISTS dock_inspection_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    gate_key TEXT NOT NULL UNIQUE,
    ship_id INTEGER NOT NULL REFERENCES ships(id),
    ship_name TEXT,
    pile_code TEXT NOT NULL,
    pile_no TEXT,
    gate_state TEXT NOT NULL,
    real_tested INTEGER NOT NULL DEFAULT 0,
    real_result TEXT,
    receipt_fingerprint TEXT,
    rewrite_count INTEGER NOT NULL DEFAULT 0,
    last_event TEXT,
    bone_signature TEXT,
    updated_at TEXT NOT NULL,
    UNIQUE(ship_id, pile_code)
);

-- F07 坞旁旁路账册：粉饰旁影只旁列，永不入正式 thickness_readings
CREATE TABLE IF NOT EXISTS pile_whitewash_shadows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    gate_key TEXT NOT NULL,
    ship_id INTEGER NOT NULL REFERENCES ships(id),
    pile_code TEXT NOT NULL,
    claim_kind TEXT NOT NULL,
    claimed_status TEXT,
    claimed_reading_mm REAL,
    real_result TEXT NOT NULL,
    fingerprint TEXT,
    reconcile_state TEXT NOT NULL DEFAULT '旁影',
    detail TEXT,
    actor TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_pile_shadows_pile ON pile_whitewash_shadows(pile_code);
CREATE INDEX IF NOT EXISTS idx_pile_receipts_pile ON ut_pile_receipts(pile_code);
"""


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {k: row[k] for k in row.keys()}


@contextmanager
def connect(immediate: bool = False) -> Iterator[sqlite3.Connection]:
    """打开连接。immediate=True 时以 BEGIN IMMEDIATE 取写锁，
    供 F07 闸的「回执+快照+旁影/正式列」同事务双写做争用串行化。"""
    ensure_data_dir()
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    if immediate:
        conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _migrate(conn: sqlite3.Connection) -> None:
    """旧库补列（CREATE TABLE IF NOT EXISTS 不会改已存在的表）。"""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(thickness_readings)").fetchall()}
    if "pile_code" not in cols:
        conn.execute("ALTER TABLE thickness_readings ADD COLUMN pile_code TEXT")
    if "source" not in cols:
        conn.execute("ALTER TABLE thickness_readings ADD COLUMN source TEXT NOT NULL DEFAULT 'manual'")


def init_schema() -> None:
    # 显式单事务执行整段 DDL：慢 fsync 介质上避免每条 CREATE 各自提交（每次 commit 都 fsync）。
    ensure_data_dir()
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.executescript("BEGIN;\n" + SCHEMA_SQL + "\nCOMMIT;")
        _migrate(conn)
    finally:
        conn.close()


def fetch_all(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    cur = conn.execute(sql, params)
    return [row_to_dict(r) for r in cur.fetchall()]


def fetch_one(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> dict[str, Any] | None:
    cur = conn.execute(sql, params)
    row = cur.fetchone()
    return row_to_dict(row) if row else None


def execute(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> int:
    cur = conn.execute(sql, params)
    return int(cur.lastrowid or 0)
