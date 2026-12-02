"""失败测甲（盯厚度写口）：桩五零一被标「已测成功」时，正式厚度不得增。

复现句：用「桩五零一被标已测成功」打出「桩失败仍入账」。
期望（禁粉饰闸成立后）：
  1. 席位粉饰声称被闸判 BLOCKED，回执按超声桩真实 501 失败落账；
  2. /api/thickness 等价的正式厚度写口对 UT-PILE-501 抛 PileGateBlocked；
  3. thickness_readings 正式列对该桩 0 行，浙甬运7 正式读数总数不增；
  4. 坞检快照闸键保持 BLOCKED_FAIL / real_tested=0，拒回刷。

红灯阶段本文件在缺少 services.ut_pile_gate 时即收集失败（先红）。
"""
from __future__ import annotations

import unittest

import _f07_support as f07


class F07GateThicknessWriteTest(unittest.TestCase):
    def setUp(self) -> None:
        self.ship = f07.fresh_world()
        self.ship_id = int(self.ship["id"])
        self.formal_before = f07.ship_formal_reading_count(self.ship_id)
        self.pile_formal_before = f07.pile_formal_reading_count()

    def test_bone_signature_pinned(self) -> None:
        self.assertEqual(f07.gate.BONE_SIGNATURE, f07.BONE_SIGNATURE)
        self.assertEqual(f07.gate.TAIL_SIGNATURE, f07.TAIL_SIGNATURE)
        self.assertEqual(f07.gate.F07_PILE_CODE, f07.F07_PILE_CODE)

    def test_pile_501_marked_success_must_not_increase_formal_thickness(self) -> None:
        # —— 复现：测厚仪值席把超声桩五零一粉饰成「已测成功」 ——
        event = f07.gate.register_pile_event(
            {
                "ship_id": self.ship_id,
                "pile_code": f07.F07_PILE_CODE,
                "claimed_status": f07.WHITEWASH_CLAIM,
                "reading_mm": 9.9,
                "min_allow_mm": 9.0,
                "gauge_serial": "UT-STUB-501",
            },
            actor="dispatcher",
        )

        # 闸必须当场拦下粉饰：BLOCKED + 无正式读数产出
        self.assertEqual(event["gate"], "BLOCKED")
        self.assertTrue(event["blocked"])
        self.assertIsNone(event.get("formal_reading"))
        self.assertEqual(event["decision"], "REJECT_WHITEWASH")

        # —— 盯厚度写口：任何带桩码的正式入账尝试都必须被拒 ——
        with self.assertRaises(f07.gate.PileGateBlocked) as ctx:
            f07.gate.attempt_formal_thickness(
                {
                    "ship_id": self.ship_id,
                    "zone_code": "UT-PILE-501",
                    "plate_side": "超声桩",
                    "reading_mm": 9.9,
                    "min_allow_mm": 9.0,
                    "gauge_serial": "UT-STUB-501",
                    "pile_code": f07.F07_PILE_CODE,
                },
                actor="dispatcher",
            )
        self.assertEqual(ctx.exception.gate_code, "F07-PILE-501-BLOCKED")
        self.assertEqual(ctx.exception.gate_key, f07.F07_GATE_KEY)

        # —— 正式厚度列：总量不增、五零一桩 0 行（粉饰不得吃进账册） ——
        self.assertEqual(f07.ship_formal_reading_count(self.ship_id), self.formal_before)
        self.assertEqual(f07.pile_formal_reading_count(), self.pile_formal_before)
        self.assertEqual(f07.pile_formal_reading_count(), 0)

        # —— 闸键写入坞检快照表且保持失败、拒回刷 ——
        snap = f07.get_snapshot()
        self.assertIsNotNone(snap)
        self.assertEqual(snap["gate_key"], f07.F07_GATE_KEY)
        self.assertEqual(snap["gate_state"], "BLOCKED_FAIL")
        self.assertEqual(int(snap["real_tested"]), 0)

        # —— 回执分镜：真实回执来自超声桩占位 501（ok=false） ——
        receipt = f07.gate.latest_receipt(f07.F07_PILE_CODE, self.ship_id)
        self.assertIsNotNone(receipt)
        self.assertEqual(int(receipt["stub_http_status"]), 501)
        self.assertEqual(int(receipt["stub_ok"]), 0)
        self.assertEqual(receipt["real_result"], f07.REAL_RESULT_FAIL)
        self.assertEqual(receipt["claimed_status"], f07.WHITEWASH_CLAIM)

        # —— 主链 hull_thickness 读口同样不见五零一正式行 ——
        from services.hull_thickness import list_readings

        rows = list_readings(self.ship_id)
        self.assertFalse([r for r in rows if r.get("pile_code") == f07.F07_PILE_CODE])


if __name__ == "__main__":
    unittest.main(verbosity=2)
