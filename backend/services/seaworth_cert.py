"""适航放行证 service — draft/formal，正式签发作废草案."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from db import connect, execute, fetch_all, fetch_one
from services.ut_pile_gate import PileGateBlocked, ship_gate_summary


def list_certificates(ship_id: int | None = None) -> list[dict[str, Any]]:
    with connect() as conn:
        sql = """
        SELECT c.*, s.ship_name, s.imo_code
        FROM seaworth_certificates c
        JOIN ships s ON s.id = c.ship_id
        """
        if ship_id:
            return fetch_all(conn, sql + " WHERE c.ship_id = ? ORDER BY c.id DESC", (ship_id,))
        return fetch_all(conn, sql + " ORDER BY c.id DESC")


def create_draft(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    with connect() as conn:
        cid = execute(
            conn,
            """
            INSERT INTO seaworth_certificates
            (ship_id, cert_no, cert_kind, issued_at, issued_by, void_reason, superseded_by, status, remarks)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(payload["ship_id"]),
                payload["cert_no"],
                payload.get("cert_kind", "适航"),
                None,
                None,
                None,
                None,
                "草案",
                payload.get("remarks", ""),
            ),
        )
        execute(
            conn,
            "INSERT INTO audit_log (actor, action, entity, entity_id, detail, created_at) VALUES (?,?,?,?,?,?)",
            (actor, "draft", "seaworth_certificates", cid, payload["cert_no"], now),
        )
    with connect() as conn:
        return fetch_one(conn, "SELECT * FROM seaworth_certificates WHERE id = ?", (cid,)) or {}


def hull_clearance(ship_id: int) -> dict[str, Any]:
    """F07 适航业务页读口：船体超声桩闸是否放行（五零一失败闸未过则不得凭证放行）。"""
    return ship_gate_summary(int(ship_id))


def issue_formal_from_draft(
    draft_id: int,
    formal_cert_no: str,
    actor: str,
    enforce_pile_gate: bool = False,
) -> dict[str, Any]:
    """正式签发作废同船草案：草案 status→作废，新正式证入账.

    enforce_pile_gate=True 时（07 业务页闸核验签发），先过超声桩五零一禁粉饰闸：
    失败桩粉饰成已测不得换发适航正式证。默认 False 以保持主链既有签发语义。
    """
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    with connect() as conn:
        draft = fetch_one(conn, "SELECT * FROM seaworth_certificates WHERE id = ?", (draft_id,))
        if not draft or draft["status"] != "草案":
            raise ValueError("只能由草案转正")
        ship_id = int(draft["ship_id"])

        if enforce_pile_gate:
            clearance = ship_gate_summary(ship_id)
            if not clearance.get("f07_gate_open"):
                raise PileGateBlocked(
                    clearance.get("block_reason")
                    or "超声桩五零一禁粉饰闸未过，禁止凭粉饰签发适航放行证",
                    gate_code="F07-CERT-GATE-BLOCKED",
                    gate_key=clearance.get("gate_key")
                    or "drydock-07:坞检快照:浙甬运7:UT-PILE-501",
                )

        execute(
            conn,
            """
            UPDATE seaworth_certificates
            SET status = '作废', void_reason = '正式证签发替代'
            WHERE ship_id = ? AND status = '草案' AND id != ?
            """,
            (ship_id, draft_id),
        )
        execute(
            conn,
            "UPDATE seaworth_certificates SET status = '作废', void_reason = '已转正' WHERE id = ?",
            (draft_id,),
        )
        formal_id = execute(
            conn,
            """
            INSERT INTO seaworth_certificates
            (ship_id, cert_no, cert_kind, issued_at, issued_by, void_reason, superseded_by, status, remarks)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ship_id,
                formal_cert_no,
                draft["cert_kind"],
                now,
                actor,
                None,
                draft_id,
                "正式",
                "由草案签发" + ("（07 桩闸核验通过）" if enforce_pile_gate else ""),
            ),
        )
        execute(
            conn,
            "UPDATE ships SET dock_status = '适航待证' WHERE id = ?",
            (ship_id,),
        )
        execute(
            conn,
            "INSERT INTO audit_log (actor, action, entity, entity_id, detail, created_at) VALUES (?,?,?,?,?,?)",
            (actor, "issue_formal", "seaworth_certificates", formal_id, formal_cert_no, now),
        )
    with connect() as conn:
        row = fetch_one(conn, "SELECT * FROM seaworth_certificates WHERE id = ?", (formal_id,))
        return row or {}
