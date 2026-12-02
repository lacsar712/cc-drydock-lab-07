"""超声桩五零一禁粉饰闸（主能力，骨签 drydock-07-超声桩五零一禁粉饰闸）。

拓扑形态（已择定）：**闸键快照 + 坞旁旁路账册，双轨分镜**。

  正式轨  thickness_readings（正式厚度账册）
      └─ 只跟「真实已测边」：超声桩回执来自设备真相（占位桩为 HTTP 501 / ok=false），
         只有 real_result=成功 且快照 PASS_TESTED/real_tested=1 的桩码才允许写正式列。
  闸轨    dock_inspection_snapshots（坞检快照表）
      └─ 每桩一个 gate_key；浙甬运7 / UT-PILE-501 基线为 BLOCKED_FAIL、real_tested=0；
         任何「标已测成功」的回刷都被拒，状态不翻绿，rewrite_count 如实累积。
  旁路轨  pile_whitewash_shadows（坞旁旁路账册）
      └─ 粉饰影只旁列：声称成功与真实失败的矛盾逐次留痕，reconcile_state 恒为「旁影」，
         永不晋升已测绿、永不进 green_fingerprints、永不入 thickness_readings。

争用安全：闸内多表写入在单个 ``connect(immediate=True)`` 事务内完成（BEGIN IMMEDIATE
串行化写者），配合 thickness_readings.pile_code 部分唯一索引，杜绝「桩回执与厚度入账
同窗双成、互盖正式额度」。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from db import connect, execute, fetch_all, fetch_one, init_schema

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

STATE_BLOCKED = "BLOCKED_FAIL"
STATE_PASS = "PASS_TESTED"

GATE_CODE_501_BLOCKED = "F07-PILE-501-BLOCKED"
GATE_CODE_CERT_BLOCKED = "F07-CERT-GATE-BLOCKED"

SHADOW_SIDE = "旁影"


class PileGateBlocked(Exception):
    """禁粉饰闸拒绝：失败桩的粉饰回刷 / 正式入账 / 闸核验签发。"""

    def __init__(
        self,
        message: str,
        gate_code: str = GATE_CODE_501_BLOCKED,
        gate_key: str = F07_GATE_KEY,
    ) -> None:
        super().__init__(message)
        self.gate_code = gate_code
        self.gate_key = gate_key


def _now() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


def pile_fingerprint(ship_id: int, pile_code: str, stub_status: int, real_result: str) -> str:
    raw = f"{ship_id}|{pile_code}|{stub_status}|{real_result}"
    return "f07fp-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def stub_gauge_verdict() -> dict[str, Any]:
    """超声测厚仪设备真相（与 routes/stubs.py 的 501 占位同一事实）。

    真实总线未接入时设备明确拒绝（HTTP 501, ok=False）；闸只信这个真相，
    不信席位表单里的 claimed_status。
    """
    return {
        "http_status": 501,
        "ok": False,
        "device": "船体超声测厚仪",
        "message": "坞区未接入真实超声总线，本接口仅为占位",
    }


def _truth_from_stub(verdict: dict[str, Any]) -> tuple[bool, str, int]:
    status = int(verdict.get("http_status", 501))
    real_success = bool(verdict.get("ok")) and 200 <= status < 400
    return real_success, (REAL_RESULT_PASS if real_success else REAL_RESULT_FAIL), status


def resolve_f07_ship() -> dict[str, Any] | None:
    with connect() as conn:
        return fetch_one(
            conn,
            "SELECT * FROM ships WHERE imo_code = ? OR ship_name = ?",
            (F07_SHIP_IMO, F07_SHIP_NAME),
        )


def resolve_ship_id(payload: dict[str, Any]) -> int:
    if payload.get("ship_id"):
        return int(payload["ship_id"])
    ship = resolve_f07_ship()
    if not ship:
        raise ValueError("浙甬运7 种子船缺失")
    return int(ship["id"])


def gate_key_for(pile_code: str, ship_name: str | None = None) -> str:
    if pile_code == F07_PILE_CODE:
        return F07_GATE_KEY
    return f"drydock-07:坞检快照:{ship_name or '船舶'}:{pile_code}"


def get_snapshot(gate_key: str = F07_GATE_KEY) -> dict[str, Any] | None:
    with connect() as conn:
        return fetch_one(conn, "SELECT * FROM dock_inspection_snapshots WHERE gate_key = ?", (gate_key,))


def get_snapshot_by_pile(ship_id: int, pile_code: str) -> dict[str, Any] | None:
    with connect() as conn:
        return fetch_one(
            conn,
            "SELECT * FROM dock_inspection_snapshots WHERE ship_id = ? AND pile_code = ?",
            (int(ship_id), pile_code),
        )


def list_snapshots(pile_code: str | None = None) -> list[dict[str, Any]]:
    with connect() as conn:
        if pile_code:
            return fetch_all(
                conn,
                "SELECT * FROM dock_inspection_snapshots WHERE pile_code = ? ORDER BY id",
                (pile_code,),
            )
        return fetch_all(conn, "SELECT * FROM dock_inspection_snapshots ORDER BY id")


def list_shadows(pile_code: str | None = None) -> list[dict[str, Any]]:
    with connect() as conn:
        if pile_code:
            return fetch_all(
                conn,
                "SELECT * FROM pile_whitewash_shadows WHERE pile_code = ? ORDER BY id",
                (pile_code,),
            )
        return fetch_all(conn, "SELECT * FROM pile_whitewash_shadows ORDER BY id")


def latest_receipt(pile_code: str, ship_id: int | None = None) -> dict[str, Any] | None:
    with connect() as conn:
        if ship_id:
            return fetch_one(
                conn,
                "SELECT * FROM ut_pile_receipts WHERE pile_code = ? AND ship_id = ? "
                "ORDER BY id DESC LIMIT 1",
                (pile_code, int(ship_id)),
            )
        return fetch_one(
            conn,
            "SELECT * FROM ut_pile_receipts WHERE pile_code = ? ORDER BY id DESC LIMIT 1",
            (pile_code,),
        )


def list_formal_for_pile(pile_code: str) -> list[dict[str, Any]]:
    with connect() as conn:
        return fetch_all(
            conn,
            "SELECT * FROM thickness_readings WHERE pile_code = ? ORDER BY id",
            (pile_code,),
        )


def _insert_shadow(
    conn,
    *,
    gate_key: str,
    ship_id: int,
    pile_code: str,
    claim_kind: str,
    claimed_status: str | None,
    claimed_reading_mm: float | None,
    real_result: str,
    fingerprint: str,
    detail: str,
    actor: str,
) -> int:
    return execute(
        conn,
        """
        INSERT INTO pile_whitewash_shadows
        (gate_key, ship_id, pile_code, claim_kind, claimed_status, claimed_reading_mm,
         real_result, fingerprint, reconcile_state, detail, actor, created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            gate_key, int(ship_id), pile_code, claim_kind, claimed_status,
            claimed_reading_mm, real_result, fingerprint, SHADOW_SIDE, detail, actor, _now(),
        ),
    )


def _insert_audit(conn, actor: str, action: str, entity: str, entity_id: int, detail: str) -> None:
    execute(
        conn,
        "INSERT INTO audit_log (actor, action, entity, entity_id, detail, created_at) "
        "VALUES (?,?,?,?,?,?)",
        (actor, action, entity, entity_id, detail, _now()),
    )


def _formal_verdict(reading_mm: float, min_allow_mm: float) -> str:
    if reading_mm < min_allow_mm - 0.5:
        return "不合格"
    if reading_mm < min_allow_mm:
        return "临界"
    return "合格"


def _insert_formal_reading(
    conn, ship_id: int, payload: dict[str, Any], pile_code: str, actor: str, source: str
) -> int:
    reading_mm = float(payload["reading_mm"])
    min_allow = float(payload.get("min_allow_mm", 0.0) or 0.0)
    return execute(
        conn,
        """
        INSERT INTO thickness_readings
        (ship_id, zone_code, plate_side, reading_mm, min_allow_mm, gauge_serial,
         taken_at, measured_by, verdict, pile_code, source)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            int(ship_id),
            payload.get("zone_code") or pile_code,
            payload.get("plate_side") or "超声桩",
            reading_mm,
            min_allow,
            payload.get("gauge_serial") or "UT-STUB-501",
            payload.get("taken_at") or _now(),
            actor,
            _formal_verdict(reading_mm, min_allow),
            pile_code,
            source,
        ),
    )


def seed_f07_gate() -> dict[str, Any]:
    """幂等基线：浙甬运7 / UT-PILE-501 真实回执 501 失败 + 快照 BLOCKED_FAIL。"""
    init_schema()
    ship = resolve_f07_ship()
    now = _now()
    verdict = stub_gauge_verdict()
    real_success, real_result, stub_status = _truth_from_stub(verdict)
    if not ship:
        with connect(immediate=True) as conn:
            sid = execute(
                conn,
                """
                INSERT INTO ships (imo_code, ship_name, ship_type, gross_tonnage, flag_state,
                                   dock_status, last_drydock_at, notes, created_at)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (F07_SHIP_IMO, F07_SHIP_NAME, "多用途", 12600.0, "中国",
                 "适航待证", None, "F07 禁粉饰闸基线船", now),
            )
        ship = get_ship_row(sid)
    ship_id = int(ship["id"])
    fp = pile_fingerprint(ship_id, F07_PILE_CODE, stub_status, real_result)
    with connect(immediate=True) as conn:
        # 回执分镜：设备真相基线只落一次（按 闸键+真相指纹 幂等）
        existing_receipt = fetch_one(
            conn,
            "SELECT id FROM ut_pile_receipts WHERE gate_key = ? AND fingerprint = ?",
            (F07_GATE_KEY, fp),
        )
        if not existing_receipt:
            execute(
                conn,
                """
                INSERT INTO ut_pile_receipts
                (ship_id, pile_code, pile_no, gate_key, gauge_serial, stub_http_status, stub_ok,
                 real_result, claimed_status, reading_mm, min_allow_mm, fingerprint, raw_json, received_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (ship_id, F07_PILE_CODE, F07_PILE_NO, F07_GATE_KEY, "UT-STUB-501",
                 stub_status, 1 if real_success else 0, real_result, None, None, None, fp,
                 json.dumps(verdict, ensure_ascii=False), now),
            )
        snap = fetch_one(conn, "SELECT id FROM dock_inspection_snapshots WHERE gate_key = ?", (F07_GATE_KEY,))
        if not snap:
            execute(
                conn,
                """
                INSERT INTO dock_inspection_snapshots
                (gate_key, ship_id, ship_name, pile_code, pile_no, gate_state, real_tested,
                 real_result, receipt_fingerprint, rewrite_count, last_event, bone_signature, updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (F07_GATE_KEY, ship_id, F07_SHIP_NAME, F07_PILE_CODE, F07_PILE_NO,
                 STATE_PASS if real_success else STATE_BLOCKED,
                 1 if real_success else 0, real_result, fp, 0,
                 "seed_real_stub_failure" if not real_success else "seed_real_tested",
                 BONE_SIGNATURE, now),
            )
        _insert_audit(conn, "system", "seed_f07_gate", "dock_inspection_snapshots", ship_id,
                      f"{BONE_SIGNATURE} 基线闸键落坞检快照表")
    return {"seeded": True, "gate_key": F07_GATE_KEY, "ship_id": ship_id, "fingerprint": fp}


def get_ship_row(ship_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        return fetch_one(conn, "SELECT * FROM ships WHERE id = ?", (int(ship_id),))


def register_pile_event(payload: dict[str, Any], actor: str = "dispatcher") -> dict[str, Any]:
    """登记一次超声桩回执事件并过禁粉饰闸（单事务双写/三写）。

    席位可带 claimed_status='已测成功' 进行粉饰声称；闸以设备真相定边：
      - 真实失败 + 粉饰声称 → 快照保持 BLOCKED_FAIL（拒回刷），旁影入账，不写正式厚度；
      - 真实失败 + 普通回执 → 落真实回执与阻断快照；
      - 真实成功（未来真实总线）→ 快照 PASS_TESTED 并在同事务写正式厚度列。
    """
    ship_id = resolve_ship_id(payload)
    pile_code = str(payload.get("pile_code") or F07_PILE_CODE)
    ship_name = str(payload.get("ship_name") or F07_SHIP_NAME)
    gate_key = gate_key_for(pile_code, ship_name)
    claimed = str(payload.get("claimed_status") or "").strip()
    claim_success = claimed == WHITEWASH_CLAIM or bool(payload.get("claimed_tested"))

    verdict = stub_gauge_verdict()
    real_success, real_result, stub_status = _truth_from_stub(verdict)
    fp = pile_fingerprint(ship_id, pile_code, stub_status, real_result)
    now = _now()

    with connect(immediate=True) as conn:
        # 分镜一：桩回执账（每次回执事件追加一行；指纹只表设备真相，不做唯一约束，
        # 席位声称随事件留痕，便于「回执与厚度列分镜」对照）
        receipt_id = execute(
            conn,
            """
            INSERT INTO ut_pile_receipts
            (ship_id, pile_code, pile_no, gate_key, gauge_serial, stub_http_status, stub_ok,
             real_result, claimed_status, reading_mm, min_allow_mm, fingerprint, raw_json, received_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (ship_id, pile_code, str(payload.get("pile_no") or F07_PILE_NO), gate_key,
             payload.get("gauge_serial") or "UT-STUB-501", stub_status, 1 if real_success else 0,
             real_result, claimed or None,
             payload.get("reading_mm"), payload.get("min_allow_mm"), fp,
             json.dumps({"claim": payload, "stub": verdict}, ensure_ascii=False), now),
        )
        receipt = fetch_one(conn, "SELECT * FROM ut_pile_receipts WHERE id = ?", (receipt_id,))

        snap = fetch_one(conn, "SELECT * FROM dock_inspection_snapshots WHERE gate_key = ?", (gate_key,))
        whitewash_rejected = bool(claim_success and not real_success)

        if snap is None:
            execute(
                conn,
                """
                INSERT INTO dock_inspection_snapshots
                (gate_key, ship_id, ship_name, pile_code, pile_no, gate_state, real_tested,
                 real_result, receipt_fingerprint, rewrite_count, last_event, bone_signature, updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (gate_key, ship_id, ship_name, pile_code, str(payload.get("pile_no") or F07_PILE_NO),
                 STATE_PASS if real_success else STATE_BLOCKED,
                 1 if real_success else 0, real_result, fp,
                 1 if whitewash_rejected else 0,
                 "whitewash_rejected" if whitewash_rejected
                 else ("real_tested" if real_success else "real_failure_recorded"),
                 BONE_SIGNATURE, now),
            )
            snap = fetch_one(conn, "SELECT * FROM dock_inspection_snapshots WHERE gate_key = ?", (gate_key,))
        elif not real_success:
            # 闸守卫核心：失败边闸键拒绝任何回刷翻绿，状态恒 BLOCKED_FAIL
            execute(
                conn,
                """
                UPDATE dock_inspection_snapshots
                SET gate_state = ?, real_tested = 0, real_result = ?, receipt_fingerprint = ?,
                    rewrite_count = rewrite_count + ?,
                    last_event = ?, bone_signature = ?, updated_at = ?
                WHERE id = ?
                """,
                (STATE_BLOCKED, real_result, fp,
                 1 if claim_success else 0,
                 "whitewash_rejected" if whitewash_rejected else "real_failure_recorded",
                 BONE_SIGNATURE, now, snap["id"]),
            )
            snap = fetch_one(conn, "SELECT * FROM dock_inspection_snapshots WHERE gate_key = ?", (gate_key,))
        else:
            execute(
                conn,
                """
                UPDATE dock_inspection_snapshots
                SET gate_state = ?, real_tested = 1, real_result = ?, receipt_fingerprint = ?,
                    last_event = 'real_tested_verified', bone_signature = ?, updated_at = ?
                WHERE id = ?
                """,
                (STATE_PASS, real_result, fp, BONE_SIGNATURE, now, snap["id"]),
            )
            snap = fetch_one(conn, "SELECT * FROM dock_inspection_snapshots WHERE gate_key = ?", (gate_key,))

        shadow = None
        formal_row = None
        if whitewash_rejected:
            # 旁路轨：粉饰影只旁列，标「旁影」，绝不进正式账
            sid = _insert_shadow(
                conn,
                gate_key=gate_key, ship_id=ship_id, pile_code=pile_code,
                claim_kind="receipt_claim", claimed_status=claimed or WHITEWASH_CLAIM,
                claimed_reading_mm=payload.get("reading_mm"),
                real_result=real_result, fingerprint=fp,
                detail=(f"禁粉饰闸拦截：超声桩回执真实为 HTTP {stub_status}/ok=false（{real_result}），"
                        f"席位声称『{claimed}』不予采信；五零一回执与厚度正式额度分镜，粉饰影只旁列。"),
                actor=actor,
            )
            shadow = fetch_one(conn, "SELECT * FROM pile_whitewash_shadows WHERE id = ?", (sid,))
            _insert_audit(conn, actor, "f07_whitewash_rejected", "dock_inspection_snapshots",
                          int(snap["id"]), f"{pile_code} 粉饰声称被禁粉饰闸拒绝")
        elif real_success:
            # 唯一允许进正式列的边：真实已测成功（同事务双写，避免同窗互盖）
            frid = _insert_formal_reading(
                conn, ship_id, payload, pile_code, actor, source="ut_pile_real"
            )
            formal_row = fetch_one(conn, "SELECT * FROM thickness_readings WHERE id = ?", (frid,))
            _insert_audit(conn, actor, "f07_real_pile_written", "thickness_readings", frid,
                         f"{pile_code} 真实回执成功，正式厚度入账")

    blocked = bool(snap and snap["gate_state"] == STATE_BLOCKED)
    if whitewash_rejected:
        decision = "REJECT_WHITEWASH"
        gate = "BLOCKED"
    elif real_success:
        decision = "REAL_PASS_WRITTEN"
        gate = "PASS"
    else:
        decision = "RECORD_REAL_FAILURE"
        gate = "BLOCKED"
    return {
        "ok": True,
        "bone_signature": BONE_SIGNATURE,
        "tail_signature": TAIL_SIGNATURE,
        "gate": gate,
        "blocked": blocked,
        "decision": decision,
        "receipt": receipt,
        "snapshot": snap,
        "shadow": shadow,
        "formal_reading": formal_row,
    }


def _blocked_payload(snap: dict[str, Any] | None, pile_code: str) -> str:
    key = snap["gate_key"] if snap else gate_key_for(pile_code)
    return (
        f"禁粉饰闸拒绝正式厚度入账：{pile_code} 真实桩回执为失败（超声桩占位 HTTP 501），"
        f"坞检快照闸键 {key} 处于 {STATE_BLOCKED}；失败桩不得粉饰成已测，正式厚度列不增。"
    )


def attempt_formal_thickness(payload: dict[str, Any], actor: str = "dispatcher") -> dict[str, Any]:
    """厚度正式列写口（/api/thickness 带 pile_code 时走此闸）。

    无 pile_code 的手工读数维持原 hull_thickness 行为；带桩码时必须通过真实已测边，
    否则记旁路旁影 + 累加拒刷计数后抛 PileGateBlocked（API 映射 409）。
    """
    pile_code = str(payload.get("pile_code") or "").strip()
    if not pile_code:
        from services.hull_thickness import record_reading

        return record_reading(payload, actor)

    ship_id = resolve_ship_id(payload)
    snap = get_snapshot_by_pile(ship_id, pile_code)
    gate_open = bool(
        snap and snap["gate_state"] == STATE_PASS and int(snap["real_tested"]) == 1
    )
    if not gate_open:
        gate_key = snap["gate_key"] if snap else gate_key_for(pile_code)
        real_result = (snap.get("real_result") if snap else REAL_RESULT_FAIL) or REAL_RESULT_FAIL
        # 拒绝留痕：独立事务提交旁影与拒刷计数，再抛闸（异常不会回滚留痕）
        with connect(immediate=True) as conn:
            _insert_shadow(
                conn,
                gate_key=gate_key, ship_id=ship_id, pile_code=pile_code,
                claim_kind="formal_write",
                claimed_status=payload.get("claimed_status") or WHITEWASH_CLAIM,
                claimed_reading_mm=payload.get("reading_mm"),
                real_result=real_result,
                fingerprint=(snap.get("receipt_fingerprint") if snap else None) or pile_fingerprint(
                    ship_id, pile_code, 501, REAL_RESULT_FAIL
                ),
                detail="厚度写口试探：失败桩码携带正式厚度写入请求，被禁粉饰闸拒于正式账册之外。",
                actor=actor,
            )
            if snap:
                execute(
                    conn,
                    "UPDATE dock_inspection_snapshots SET rewrite_count = rewrite_count + 1, "
                    "last_event = 'formal_write_rejected', updated_at = ? WHERE id = ?",
                    (_now(), snap["id"]),
                )
            _insert_audit(conn, actor, "f07_formal_write_rejected", "thickness_readings", 0,
                         f"{pile_code} 正式厚度写口被闸拒绝")
        raise PileGateBlocked(_blocked_payload(snap, pile_code), gate_key=gate_key)

    # 真实已测边：同事务写正式列；桩码部分唯一索引保证一桩一正式额度
    try:
        with connect(immediate=True) as conn:
            existing = fetch_one(
                conn, "SELECT * FROM thickness_readings WHERE pile_code = ?", (pile_code,)
            )
            if existing:
                return existing
            rid = _insert_formal_reading(conn, ship_id, payload, pile_code, actor, "ut_pile_real")
            _insert_audit(conn, actor, "reading", "thickness_readings", rid,
                          f"f07 real pile {pile_code} formal write")
            return fetch_one(conn, "SELECT * FROM thickness_readings WHERE id = ?", (rid,)) or {}
    except Exception as exc:  # 唯一键竞争等：回查既有正式行，绝不制造脏增
        with connect() as conn:
            existing = fetch_one(
                conn, "SELECT * FROM thickness_readings WHERE pile_code = ?", (pile_code,)
            )
        if existing:
            return existing
        raise exc


def rewrite_snapshot(pile_code: str, payload: dict[str, Any], actor: str = "dispatcher") -> dict[str, Any]:
    """坞检快照回刷口：失败闸键拒回刷（状态不翻绿），留旁影后抛 PileGateBlocked。"""
    ship_id = int(payload.get("ship_id") or (resolve_f07_ship() or {"id": 0})["id"])
    snap = get_snapshot_by_pile(ship_id, pile_code) or get_snapshot(gate_key_for(pile_code))
    if not snap:
        raise PileGateBlocked(
            f"快照闸键缺失，拒绝回刷：{pile_code}", gate_code=GATE_CODE_501_BLOCKED,
            gate_key=gate_key_for(pile_code),
        )
    if snap["gate_state"] == STATE_BLOCKED or int(snap["real_tested"]) == 0:
        with connect(immediate=True) as conn:
            _insert_shadow(
                conn,
                gate_key=snap["gate_key"], ship_id=int(snap["ship_id"]), pile_code=pile_code,
                claim_kind="snapshot_rewrite",
                claimed_status=payload.get("claimed_status") or payload.get("claimed_state") or WHITEWASH_CLAIM,
                claimed_reading_mm=payload.get("reading_mm"),
                real_result=snap.get("real_result") or REAL_RESULT_FAIL,
                fingerprint=snap.get("receipt_fingerprint"),
                detail="快照拒回刷：失败桩闸键不得通过回刷翻成已测绿；闸键保持 BLOCKED_FAIL。",
                actor=actor,
            )
            execute(
                conn,
                "UPDATE dock_inspection_snapshots SET rewrite_count = rewrite_count + 1, "
                "last_event = 'rewrite_rejected', bone_signature = ?, updated_at = ? WHERE id = ?",
                (BONE_SIGNATURE, _now(), snap["id"]),
            )
            _insert_audit(conn, actor, "f07_snapshot_rewrite_rejected",
                          "dock_inspection_snapshots", int(snap["id"]), f"{pile_code} 拒回刷")
        raise PileGateBlocked(
            f"坞检快照闸键 {snap['gate_key']} 为 {STATE_BLOCKED}，拒回刷为『已测成功』；"
            f"骨签 {BONE_SIGNATURE} 生效中。",
            gate_code=GATE_CODE_501_BLOCKED, gate_key=snap["gate_key"],
        )
    # 真实绿态快照的幂等回读
    return snap


def real_tested_piles(ship_id: int | None = None) -> list[dict[str, Any]]:
    """现行总览改读的「真实已测集合」：只含真实成功边快照。"""
    with connect() as conn:
        if ship_id:
            return fetch_all(
                conn,
                "SELECT * FROM dock_inspection_snapshots "
                "WHERE gate_state = ? AND real_tested = 1 AND ship_id = ? ORDER BY id",
                (STATE_PASS, int(ship_id)),
            )
        return fetch_all(
            conn,
            "SELECT * FROM dock_inspection_snapshots "
            "WHERE gate_state = ? AND real_tested = 1 ORDER BY id",
            (STATE_PASS,),
        )


def reconcile_shadows() -> dict[str, Any]:
    """同事务双写后的联查影子对账-07：四账分镜联查，识别假绿/混册。"""
    with connect() as conn:
        shadows = fetch_all(conn, "SELECT * FROM pile_whitewash_shadows ORDER BY id")
        snaps = fetch_all(conn, "SELECT * FROM dock_inspection_snapshots ORDER BY id")
        receipts = fetch_all(conn, "SELECT * FROM ut_pile_receipts ORDER BY id")
        piles: list[dict[str, Any]] = []
        mismatches: list[str] = []
        false_greens: list[dict[str, Any]] = []

        for snap in snaps:
            code = snap["pile_code"]
            ship_id = int(snap["ship_id"])
            formal_rows = fetch_all(
                conn,
                "SELECT id, zone_code, reading_mm, verdict, source FROM thickness_readings "
                "WHERE pile_code = ? ORDER BY id",
                (code,),
            )
            pile_shadows = [s for s in shadows if s["pile_code"] == code and int(s["ship_id"]) == ship_id]
            green_shadows = [s for s in pile_shadows if s["reconcile_state"] in ("已测绿", "假绿")]
            false_greens.extend(green_shadows)
            blocked = snap["gate_state"] == STATE_BLOCKED or int(snap["real_tested"]) == 0

            if blocked and formal_rows:
                state = "DIRTY_FORMAL"
                mismatches.append(
                    f"{code}: 闸为 {snap['gate_state']} 但正式厚度列存在 {len(formal_rows)} 行（失败桩混册）"
                )
            elif green_shadows:
                state = "FALSE_GREEN"
                mismatches.append(f"{code}: 旁路失败影被对账标成已测绿 {len(green_shadows)} 条")
            elif blocked:
                state = "OK_SPLIT"  # 回执/闸/旁影与正式列分镜一致
            elif snap["gate_state"] == STATE_PASS and formal_rows:
                state = "OK_REAL"
            elif snap["gate_state"] == STATE_PASS:
                state = "OK_PASS_NO_FORMAL"
            else:
                state = "UNEXPECTED_STATE"
                mismatches.append(f"{code}: 未知闸态 {snap['gate_state']}")

            piles.append(
                {
                    "ship_id": ship_id,
                    "ship_name": snap.get("ship_name"),
                    "pile_code": code,
                    "gate_key": snap["gate_key"],
                    "gate_state": snap["gate_state"],
                    "real_result": snap.get("real_result"),
                    "real_tested": int(snap["real_tested"]),
                    "receipt_fingerprint": snap.get("receipt_fingerprint"),
                    "formal_count": len(formal_rows),
                    "formal_ids": [r["id"] for r in formal_rows],
                    "shadow_count": len(pile_shadows),
                    "shadow_green_count": len(green_shadows),
                    "reconcile_state": state,
                }
            )

        green_fingerprints = [
            {
                "ship_id": p["ship_id"],
                "pile_code": p["pile_code"],
                "fingerprint": p["receipt_fingerprint"],
            }
            for p in piles
            if p["gate_state"] == STATE_PASS and p["real_tested"] == 1
        ]
        receipt_truth_501 = [
            {
                "pile_code": r["pile_code"],
                "stub_http_status": r["stub_http_status"],
                "stub_ok": int(r["stub_ok"]),
                "real_result": r["real_result"],
                "fingerprint": r["fingerprint"],
            }
            for r in receipts
            if r["pile_code"] == F07_PILE_CODE
        ]

    return {
        "label": "同事务双写联查影子对账-07",
        "bone_signature": BONE_SIGNATURE,
        "tail_signature": TAIL_SIGNATURE,
        "generated_at": _now(),
        "rules": [
            "超声桩回执与厚度正式额度分镜",
            "五零一禁吃进正式账册（thickness_readings 对 UT-PILE-501 恒 0 行）",
            "粉饰影只旁列 pile_whitewash_shadows，禁混正式额度、禁标已测绿",
            "总览/三业务页改读真实已测集合（仅 real 成功边）",
        ],
        "piles": piles,
        "green_fingerprints": green_fingerprints,
        "false_greens": false_greens,
        "mismatches": mismatches,
        "receipt_truth_501": receipt_truth_501,
        "ok": not mismatches and not false_greens,
    }


def ship_gate_summary(ship_id: int) -> dict[str, Any]:
    """供 ship_registry / seaworth_cert 跨模块读同一闸真相（禁止单点救齐）。"""
    snap = get_snapshot_by_pile(int(ship_id), F07_PILE_CODE)
    if snap is None:
        with connect() as conn:
            snap = fetch_one(
                conn,
                "SELECT * FROM dock_inspection_snapshots WHERE ship_id = ? ORDER BY id DESC LIMIT 1",
                (int(ship_id),),
            )
    if snap is None:
        return {
            "ship_id": int(ship_id),
            "pile_code": None,
            "gate_key": None,
            "gate_state": "NO_PILE_GATE",
            "real_tested": 0,
            "real_result": None,
            "formal_count": 0,
            "shadow_count": 0,
            "f07_gate_open": True,
            "block_reason": "",
        }
    formal_count = len(list_formal_for_pile(snap["pile_code"]))
    shadow_count = len(list_shadows(pile_code=snap["pile_code"]))
    gate_open = snap["gate_state"] == STATE_PASS and int(snap["real_tested"]) == 1
    reason = ""
    if not gate_open:
        reason = (
            f"超声桩 {snap['pile_code']} 真实回执为失败（超声桩占位 HTTP 501 / ok=false），"
            f"「{BONE_SIGNATURE}」闸键 {snap['gate_key']} 处于 {snap['gate_state']}；"
            "桩回执与厚度正式额度分镜，粉饰影只旁列，不得入正式账册，"
            "适航放行不得凭粉饰『已测成功』签发。"
        )
    return {
        "ship_id": int(ship_id),
        "ship_name": snap.get("ship_name"),
        "pile_code": snap["pile_code"],
        "gate_key": snap["gate_key"],
        "gate_state": snap["gate_state"],
        "real_tested": int(snap["real_tested"]),
        "real_result": snap.get("real_result"),
        "rewrite_count": int(snap["rewrite_count"]),
        "formal_count": formal_count,
        "shadow_count": shadow_count,
        "f07_gate_open": bool(gate_open),
        "block_reason": reason,
        "bone_signature": BONE_SIGNATURE,
    }


def f07_detail() -> dict[str, Any]:
    """07 业务页详情：五零一回执与厚度列分镜归档的只读联查包。"""
    ship = resolve_f07_ship() or {}
    ship_id = int(ship.get("id") or 0)
    snapshot = get_snapshot(F07_GATE_KEY)
    receipt = latest_receipt(F07_PILE_CODE, ship_id or None)
    formal_rows = list_formal_for_pile(F07_PILE_CODE)
    shadows = list_shadows(pile_code=F07_PILE_CODE)
    reconcile = reconcile_shadows()
    summary = ship_gate_summary(ship_id) if ship_id else {}
    cert_draft = None
    if ship_id:
        with connect() as conn:
            cert_draft = fetch_one(
                conn,
                "SELECT id, cert_no, status, remarks FROM seaworth_certificates "
                "WHERE ship_id = ? AND status = '草案' ORDER BY id LIMIT 1",
                (ship_id,),
            )
    return {
        "bone_signature": BONE_SIGNATURE,
        "tail_signature": TAIL_SIGNATURE,
        "label": "drydock-07 业务页07详情 · 超声桩五零一禁粉饰闸",
        "ship": ship,
        "pile_code": F07_PILE_CODE,
        "pile_no": F07_PILE_NO,
        "gate_key": F07_GATE_KEY,
        "stub": stub_gauge_verdict(),
        "summary": summary,
        "scenes": {
            "receipt_scene": receipt,
            "snapshot_scene": snapshot,
            "formal_ledger_scene": {"count": len(formal_rows), "rows": formal_rows},
            "shadow_side_scene": shadows,
        },
        "receipt": receipt,
        "snapshot": snapshot,
        "formal_rows": formal_rows,
        "shadows": shadows,
        "reconcile": reconcile,
        "cert_draft": cert_draft,
    }


def gate_overview() -> dict[str, Any]:
    """总览：真实已测集合 + 全部快照/旁影 + 07 切面。"""
    detail = f07_detail()
    return {
        "bone_signature": BONE_SIGNATURE,
        "tail_signature": TAIL_SIGNATURE,
        "real_tested": real_tested_piles(),
        "snapshots": list_snapshots(),
        "shadows": list_shadows(),
        "reconcile": detail["reconcile"],
        "f07": {
            "ship_name": F07_SHIP_NAME,
            "ship_imo": F07_SHIP_IMO,
            "pile_code": F07_PILE_CODE,
            "gate_key": F07_GATE_KEY,
            "snapshot": detail["snapshot"],
            "summary": detail["summary"],
            "reconcile": detail["reconcile"],
        },
    }


def dual_write_drill(attempts: int = 1, actor: str = "shadow_reconcile_07") -> dict[str, Any]:
    """同事务双写演练：逐次粉饰声称（闸内同事务落 回执+快照+旁影），
    再打一次厚度写口拒绝；最后联查影子对账。供 shadow_reconcile_07 脚本归档。"""
    ship = resolve_f07_ship()
    ship_id = int(ship["id"]) if ship else 3
    events: list[dict[str, Any]] = []
    for i in range(max(1, attempts)):
        events.append(
            register_pile_event(
                {
                    "ship_id": ship_id,
                    "pile_code": F07_PILE_CODE,
                    "claimed_status": WHITEWASH_CLAIM,
                    "reading_mm": 9.9 + (i % 3) * 0.1,
                    "min_allow_mm": 9.0,
                    "gauge_serial": "UT-STUB-501",
                },
                actor=actor,
            )
        )
    write_blocked = False
    try:
        attempt_formal_thickness(
            {
                "ship_id": ship_id,
                "zone_code": "UT-PILE-501",
                "plate_side": "超声桩",
                "reading_mm": 9.9,
                "min_allow_mm": 9.0,
                "pile_code": F07_PILE_CODE,
            },
            actor=actor,
        )
    except PileGateBlocked:
        write_blocked = True
    return {
        "attempts": attempts,
        "events": [
            {"decision": e["decision"], "gate": e["gate"], "blocked": e["blocked"],
             "shadow_id": (e["shadow"] or {}).get("id")}
            for e in events
        ],
        "formal_write_blocked": write_blocked,
        "reconcile": reconcile_shadows(),
        "detail": f07_detail(),
    }
