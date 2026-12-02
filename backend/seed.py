"""Populate business tables for first-run demo of 坞检台."""
from __future__ import annotations

from datetime import datetime, timedelta

from db import connect, execute, fetch_one, init_schema
from services.ut_pile_gate import seed_f07_gate

NOW = datetime(2026, 5, 12, 9, 30, 0)


def _ts(offset_hours: int = 0) -> str:
    return (NOW + timedelta(hours=offset_hours)).strftime("%Y-%m-%d %H:%M:%S")


def seed_counts() -> dict[str, int]:
    with connect() as conn:
        tables = [
            "ships",
            "dock_applications",
            "thickness_readings",
            "defect_grades",
            "repair_work_orders",
            "seaworth_certificates",
            "detention_vault",
            "exit_surveys",
        ]
        out: dict[str, int] = {}
        for name in tables:
            row = fetch_one(conn, f"SELECT COUNT(*) AS n FROM {name}")
            out[name] = int(row["n"]) if row else 0
        return out


def needs_seed() -> bool:
    counts = seed_counts()
    return counts.get("ships", 0) < 1


def seed_data() -> None:
    init_schema()
    if needs_seed():
        with connect() as conn:
            ship_ids: list[int] = []
            ships = [
                ("9870123", "海岚号", "散货船", 58200.0, "中国", "坞内检修", _ts(-120)),
                ("9456677", "远航十八", "油化船", 42800.0, "巴拿马", "在港待坞", None),
                ("9311444", "浙甬运7", "多用途", 12600.0, "中国", "适航待证", _ts(-400)),
                ("9022881", "恒岳粮运", "散货船", 36500.0, "利比里亚", "扣留复核", _ts(-80)),
            ]
            for imo, name, typ, gt, flag, status, last_dk in ships:
                sid = execute(
                    conn,
                    """
                    INSERT INTO ships (imo_code, ship_name, ship_type, gross_tonnage, flag_state,
                                       dock_status, last_drydock_at, notes, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (imo, name, typ, gt, flag, status, last_dk, "坞检台种子", _ts(-200)),
                )
                ship_ids.append(sid)

            apps = [
                (ship_ids[1], "DA-2026-051", "3号坞位", _ts(24), _ts(240), "高", "待排坞"),
                (ship_ids[0], "DA-2026-044", "2号坞位", _ts(-72), _ts(120), "紧急", "进坞中"),
            ]
            for ship_id, apply_no, berth, start, end, pri, status in apps:
                execute(
                    conn,
                    """
                    INSERT INTO dock_applications
                    (ship_id, apply_no, planned_berth, planned_start, planned_end,
                     priority, status, applicant, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (ship_id, apply_no, berth, start, end, pri, status, "dispatcher", _ts(-48)),
                )

            readings = [
                (ship_ids[0], "B-PORT-14", "左舷", 11.2, 10.0, "UT-4412", _ts(-20), "dispatcher", "临界"),
                (ship_ids[0], "B-STB-14", "右舷", 12.8, 10.0, "UT-4412", _ts(-18), "dispatcher", "合格"),
                (ship_ids[2], "D-BOT-03", "底板", 8.6, 9.0, "UT-5510", _ts(-5), "dispatcher", "不合格"),
            ]
            reading_ids: list[int] = []
            for row in readings:
                rid = execute(
                    conn,
                    """
                    INSERT INTO thickness_readings
                    (ship_id, zone_code, plate_side, reading_mm, min_allow_mm, gauge_serial,
                     taken_at, measured_by, verdict)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    row,
                )
                reading_ids.append(rid)

            defects = [
                (ship_ids[0], "DEF-HULL-01", "球鼻艏左舷", "B", "局部减薄需补强", reading_ids[0], "已确认"),
                (ship_ids[2], "DEF-HULL-09", "双层底中游", "C", "底板低于最小板厚", reading_ids[2], "待复核"),
            ]
            defect_ids: list[int] = []
            for ship_id, code, loc, grade, desc, link, status in defects:
                did = execute(
                    conn,
                    """
                    INSERT INTO defect_grades
                    (ship_id, defect_code, location, grade, description, linked_reading_id, status, graded_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (ship_id, code, loc, grade, desc, link, status, _ts(-10)),
                )
                defect_ids.append(did)

            execute(
                conn,
                """
                INSERT INTO repair_work_orders
                (ship_id, wo_no, defect_id, trade, scope_text, status, dispatcher, started_at, closed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ship_ids[0],
                    "WO-2026-118",
                    defect_ids[0],
                    "船体",
                    "球鼻艏肋板换板+涂料恢复",
                    "施工中",
                    "dispatcher",
                    _ts(-6),
                    None,
                ),
            )

            # F07 收工切口：浙甬运7 五零一桩关联修复工单（修复工单页可见 07 切口）
            execute(
                conn,
                """
                INSERT INTO repair_work_orders
                (ship_id, wo_no, defect_id, trade, scope_text, status, dispatcher, started_at, closed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ship_ids[2],
                    "WO-2026-F07-501",
                    defect_ids[1],
                    "船体",
                    "浙甬运7 双层底中游 DEF-HULL-09 换板补强；超声桩 UT-PILE-501 真实回执为 501 失败，"
                    "「超声桩五零一禁粉饰闸」BLOCKED_FAIL 拒回刷，复测真实已测前不得结算正式厚度、不得签发适航证；"
                    "粉饰影只旁列影子对账账册。骨签 drydock-07-超声桩五零一禁粉饰闸",
                    "待复测",
                    "dispatcher",
                    _ts(-4),
                    None,
                ),
            )

            draft_cert = execute(
                conn,
                """
                INSERT INTO seaworth_certificates
                (ship_id, cert_no, cert_kind, issued_at, issued_by, void_reason, superseded_by, status, remarks)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ship_ids[2],
                    "SWC-2026-033-DR",
                    "适航",
                    None,
                    None,
                    None,
                    None,
                    "草案",
                    "待缺陷闭环后正式签发（F07：超声桩501禁粉饰闸未过）",
                ),
            )
            execute(
                conn,
                """
                INSERT INTO seaworth_certificates
                (ship_id, cert_no, cert_kind, issued_at, issued_by, void_reason, superseded_by, status, remarks)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ship_ids[3],
                    "SWC-2025-901-FM",
                    "适航",
                    _ts(-400),
                    "dispatcher",
                    None,
                    None,
                    "正式",
                    "上一坞期已签发",
                ),
            )
            execute(
                conn,
                """
                INSERT INTO seaworth_certificates
                (ship_id, cert_no, cert_kind, issued_at, issued_by, void_reason, superseded_by, status, remarks)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ship_ids[3],
                    "SWC-2026-044-DR",
                    "适航",
                    None,
                    None,
                    None,
                    None,
                    "草案",
                    "拟替代旧正式证",
                ),
            )

            execute(
                conn,
                """
                INSERT INTO detention_vault
                (ship_id, vault_tag, reason, held_items, placed_at, released_at, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ship_ids[3],
                    "VAULT-HOLD-07",
                    "船级重点项目未闭环",
                    "旧适航证正本;坞检报告草稿",
                    _ts(-30),
                    None,
                    "扣留中",
                ),
            )

            execute(
                conn,
                """
                INSERT INTO exit_surveys
                (ship_id, survey_no, checklist_json, result, surveyed_by, surveyed_at, gate_clearance)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ship_ids[0],
                    "EX-2026-077",
                    '{"hull_repair": true, "thickness_ok": false, "cert_ready": false}',
                    "待贯验",
                    None,
                    None,
                    "未放行",
                ),
            )

            execute(
                conn,
                """
                INSERT INTO audit_log (actor, action, entity, entity_id, detail, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("system", "seed", "drydock", 0, "坞检台种子加载完成（含 F07 五零一闸切口）", _ts(-200)),
            )
            _ = draft_cert

    # F07 主能力基线：浙甬运7 / UT-PILE-501 失败闸键写入坞检快照表（幂等，新旧库均补）
    seed_f07_gate()
