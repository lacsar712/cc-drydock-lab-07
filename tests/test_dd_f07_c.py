"""争用失败测（race_dd_stub_ut_07 的单进程等价内核）：

桩回执与厚度入账同窗双发时，不允许「双成」——即不允许失败桩 501 的回执
与正式厚度行同时落账（互盖正式额度）。

用 48 轮、每轮两个线程并发：
  线程 R：register_pile_event（桩回执侧，声称已测成功）
  线程 W：attempt_formal_thickness（厚度正式列写口）
固定不变量（任一破坏即红）：
  * 除 PileGateBlocked 外不得有其它异常；
  * 不得出现一次 FORMAL_LANDED（厚度写口对 501 全部被闸拒）；
  * thickness_readings 中 UT-PILE-501 始终 0 行；
  * 坞检快照对 (ship, pile) 恰有 1 行且终态 BLOCKED_FAIL；
  * 粉饰旁影只旁列，对账 ok。

HTTP 级 128 轮（P6 > 110）并发双请求由 scripts/race_dd_stub_ut_07.py 执行。
"""
from __future__ import annotations

import concurrent.futures
import threading
import unittest

import _f07_support as f07

ROUNDS = 48
WORKERS = 16


class F07ContentionRaceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.ship = f07.fresh_world()
        self.ship_id = int(self.ship["id"])
        self._lock = threading.Lock()

    def _dual_round(self, round_i: int) -> str:
        outcomes: list[str] = []

        def receipt_side() -> None:
            try:
                f07.gate.register_pile_event(
                    {
                        "ship_id": self.ship_id,
                        "pile_code": f07.F07_PILE_CODE,
                        "claimed_status": f07.WHITEWASH_CLAIM,
                        "reading_mm": 9.8 + (round_i % 3) * 0.1,
                        "min_allow_mm": 9.0,
                    },
                    actor="race_dd_stub_ut_07",
                )
                outcomes.append("receipt_recorded")
            except f07.gate.PileGateBlocked:
                outcomes.append("receipt_blocked")
            except Exception as exc:  # noqa: BLE001 - 争用下任何意外都要上浮
                with self._lock:
                    self._unexpected.append(("receipt", type(exc).__name__, str(exc)))

        def thickness_side() -> None:
            try:
                row = f07.gate.attempt_formal_thickness(
                    {
                        "ship_id": self.ship_id,
                        "zone_code": f"UT-PILE-501-R{round_i:03d}",
                        "plate_side": "超声桩",
                        "reading_mm": 9.8 + (round_i % 3) * 0.1,
                        "min_allow_mm": 9.0,
                        "pile_code": f07.F07_PILE_CODE,
                    },
                    actor="race_dd_stub_ut_07",
                )
                if row:
                    outcomes.append("FORMAL_LANDED")
            except f07.gate.PileGateBlocked:
                outcomes.append("thickness_blocked")
            except Exception as exc:  # noqa: BLE001
                with self._lock:
                    self._unexpected.append(("thickness", type(exc).__name__, str(exc)))

        self._unexpected: list[tuple[str, str, str]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futs = [pool.submit(receipt_side), pool.submit(thickness_side)]
            for fut in concurrent.futures.as_completed(futs):
                fut.result()
        return ",".join(sorted(outcomes))

    def test_concurrent_receipt_and_thickness_never_both_land(self) -> None:
        results: list[str] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as outer:
            futures = [outer.submit(self._dual_round, i) for i in range(ROUNDS)]
            for fut in concurrent.futures.as_completed(futures):
                results.append(fut.result())

        # 争用过程不得出现非闸类异常（SQLite 锁/唯一键等都必须被服务层消化）
        self.assertEqual(self._unexpected, [])

        # 「桩回执与厚度入账双成」即假绿：FORMAL_LANDED 一次都不允许
        landed = [r for r in results if "FORMAL_LANDED" in r]
        self.assertEqual(landed, [], msg=f"争用双成出现正式厚度落账：{landed[:3]}")

        # 正式列与快照终态
        self.assertEqual(f07.pile_formal_reading_count(), 0)
        snaps = f07.gate.list_snapshots(pile_code=f07.F07_PILE_CODE)
        self.assertEqual(len(snaps), 1)
        self.assertEqual(snaps[0]["gate_state"], "BLOCKED_FAIL")
        self.assertEqual(int(snaps[0]["real_tested"]), 0)

        # 旁影轨只旁列；对账仍为 OK_SPLIT
        report = f07.gate.reconcile_shadows()
        self.assertTrue(report["ok"], msg=str(report.get("mismatches")))
        pile = next(p for p in report["piles"] if p["pile_code"] == f07.F07_PILE_CODE)
        self.assertEqual(pile["reconcile_state"], "OK_SPLIT")
        self.assertEqual(int(pile["formal_count"]), 0)

        # 并发压力下旁影与回刷计数如实累积（闸没有吞事件）
        self.assertGreaterEqual(f07.pile_shadow_count(), ROUNDS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
