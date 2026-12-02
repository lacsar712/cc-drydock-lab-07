"""F07 超声桩五零一禁粉饰闸 HTTP 路由。

读口（登录即可，observer 可读）：
  GET  /api/ut-piles/overview        总览：真实已测集合 + 快照 + 旁影 + 对账
  GET  /api/ut-piles/f07/detail       07 业务页详情：五零一回执/快照/正式列/旁影分镜
  GET  /api/ut-piles/receipts        桩回执账
  GET  /api/ut-piles/snapshots       坞检快照表（闸键）
  GET  /api/ut-piles/shadows         坞旁旁路账册（粉饰影）
  GET  /api/ut-piles/reconcile       同事务双写联查影子对账-07

写口（dispatcher）：
  POST /api/ut-piles/evaluate              桩回执事件（粉饰声称过闸，拦截留影）
  POST /api/ut-piles/{pile_code}/rewrite    快照回刷（失败闸键拒回刷 → 409）

正式厚度写口复用既有 POST /api/thickness（带 pile_code 自动过闸 → 409）；
适航闸核验签发复用 POST /api/certificates/draft/{id}/issue（enforce_pile_gate=true → 409）。
"""
from __future__ import annotations

import json
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from auth import audit_actor, require_write
from db import connect, fetch_all
from services import ut_pile_gate as gate


async def _parse_json(request: Request) -> dict[str, Any]:
    try:
        body = await request.body()
        if not body:
            return {}
        return json.loads(body.decode("utf-8"))
    except json.JSONDecodeError:
        return {}


async def overview(request: Request) -> JSONResponse:
    return JSONResponse(gate.gate_overview())


async def f07_detail(request: Request) -> JSONResponse:
    return JSONResponse(gate.f07_detail())


async def receipts_list(request: Request) -> JSONResponse:
    ship_id = request.query_params.get("ship_id")
    pile_code = request.query_params.get("pile_code")
    if pile_code:
        receipt = gate.latest_receipt(pile_code, int(ship_id) if ship_id else None)
        return JSONResponse({"items": [receipt] if receipt else []})
    with connect() as conn:
        return JSONResponse({"items": fetch_all(conn, "SELECT * FROM ut_pile_receipts ORDER BY id")})


async def snapshots_list(request: Request) -> JSONResponse:
    pile_code = request.query_params.get("pile_code")
    return JSONResponse({"items": gate.list_snapshots(pile_code)})


async def shadows_list(request: Request) -> JSONResponse:
    pile_code = request.query_params.get("pile_code")
    return JSONResponse({"items": gate.list_shadows(pile_code)})


async def reconcile(request: Request) -> JSONResponse:
    return JSONResponse(gate.reconcile_shadows())


async def evaluate(request: Request) -> JSONResponse:
    # auth.require_write 是同步守卫（返回 JSONResponse|None），不可 await
    denied = require_write(request)
    if denied:
        return denied
    payload = await _parse_json(request)
    try:
        event = gate.register_pile_event(payload, audit_actor(request))
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    # 粉饰被闸拦截是「业务成立」：回执/旁影已落账，返回 200 + gate=BLOCKED 供页面分镜展示
    return JSONResponse({"ok": True, **event}, status_code=200)


async def rewrite_snapshot(request: Request) -> JSONResponse:
    denied = require_write(request)
    if denied:
        return denied
    pile_code = request.path_params["pile_code"]
    payload = await _parse_json(request)
    try:
        row = gate.rewrite_snapshot(pile_code, payload, audit_actor(request))
    except gate.PileGateBlocked as exc:
        return JSONResponse(
            {
                "ok": False,
                "error": str(exc),
                "gate_code": exc.gate_code,
                "gate_key": exc.gate_key,
                "bone_signature": gate.BONE_SIGNATURE,
            },
            status_code=409,
        )
    return JSONResponse({"ok": True, "item": row, "bone_signature": gate.BONE_SIGNATURE})


f07_routes = [
    Route("/api/ut-piles/overview", overview, methods=["GET"]),
    Route("/api/ut-piles/f07/detail", f07_detail, methods=["GET"]),
    Route("/api/ut-piles/receipts", receipts_list, methods=["GET"]),
    Route("/api/ut-piles/snapshots", snapshots_list, methods=["GET"]),
    Route("/api/ut-piles/shadows", shadows_list, methods=["GET"]),
    Route("/api/ut-piles/reconcile", reconcile, methods=["GET"]),
    Route("/api/ut-piles/evaluate", evaluate, methods=["POST"]),
    Route("/api/ut-piles/{pile_code}/rewrite", rewrite_snapshot, methods=["POST"]),
]
