"""失败测乙（盯桩旁路）：影子对账不得把失败桩影标成「已测绿」。

拓扑形态选定为「闸键快照 + 坞旁旁路账册」双轨分镜：
  - 正式轨 thickness_readings 只跟真实已测边（真实回执成功才入）；
  - 旁路轨 pile_whitewash_shadows 只旁列粉饰影，reconcile 永远不得把
    UT-PILE-501 的失败旁影晋升为已测绿 / 指纹集成员。

红灯阶段在缺少 services.ut_pile_gate 时即收集失败（先红）。
"""
from __future__ import annotations

import unittest

import _f07_support as f07


class F07ShadowReconcileTest(unittest.TestCase):
    def setUp(self) -> None:
        self.ship = f07.fresh_world()
        self.ship_id = int(self.ship["id"])
        # 两次粉饰动作：回执声称成功 + 快照回刷，产生旁影
        f07.gate.register_pile_event(
            {
                "ship_id": self.ship_id,
                "pile_code": f07.F07_PILE_CODE,
                "claimed_status": f07.WHITEWASH_CLAIM,
                "reading_mm": 9.9,
                "min_allow_mm": 9.0,
            },
            actor="dispatcher",
        )
        try:
            f07.gate.rewrite_snapshot(
                f07.F07_PILE_CODE,
                {"claimed_state": "PASS_TESTED", "claimed_status": f07.WHITEWASH_CLAIM},
                actor="dispatcher",
            )
        except f07.gate.PileGateBlocked:
            pass

    def test_shadow_of_failed_pile_is_never_marked_green(self) -> None:
        report = f07.gate.reconcile_shadows()

        # 对账结论必须是「分镜一致」，而不是把失败影染绿
        self.assertTrue(report["ok"], msg=f"对账不应出现假绿/混册：{report.get('mismatches')}")
        self.assertEqual(report["bone_signature"], f07.BONE_SIGNATURE)
        self.assertEqual(report["tail_signature"], f07.TAIL_SIGNATURE)

        pile = next(
            (p for p in report["piles"] if p["pile_code"] == f07.F07_PILE_CODE),
            None,
        )
        self.assertIsNotNone(pile)
        self.assertEqual(pile["gate_state"], "BLOCKED_FAIL")
        self.assertEqual(pile["real_result"], f07.REAL_RESULT_FAIL)
        self.assertEqual(int(pile["real_tested"]), 0)
        self.assertEqual(int(pile["formal_count"]), 0)
        self.assertEqual(pile["reconcile_state"], "OK_SPLIT")
        self.assertEqual(int(pile["shadow_green_count"]), 0)
        self.assertGreaterEqual(int(pile["shadow_count"]), 2)

        # 绿色指纹集只收真实成功边：五零一不得在其中
        green_codes = {item["pile_code"] for item in report["green_fingerprints"]}
        self.assertNotIn(f07.F07_PILE_CODE, green_codes)
        self.assertEqual(report["false_greens"], [])
        self.assertEqual(report["mismatches"], [])

        # 旁路账册逐行：旁影状态不得出现「已测绿/假绿」
        shadows = f07.gate.list_shadows(pile_code=f07.F07_PILE_CODE)
        self.assertGreaterEqual(len(shadows), 2)
        for row in shadows:
            self.assertNotEqual(row["reconcile_state"], "已测绿")
            self.assertNotEqual(row["reconcile_state"], "假绿")
            self.assertEqual(row["real_result"], f07.REAL_RESULT_FAIL)
            self.assertEqual(row["claimed_status"], f07.WHITEWASH_CLAIM)

        # 总览改读真实已测集合：501 不在真实已测集，且 f07 切面可见阻断
        tested = f07.gate.real_tested_piles()
        self.assertNotIn(f07.F07_PILE_CODE, {r["pile_code"] for r in tested})
        overview = f07.gate.gate_overview()
        self.assertEqual(overview["bone_signature"], f07.BONE_SIGNATURE)
        self.assertFalse(bool(overview["f07"]["snapshot"]["real_tested"]))
        self.assertEqual(overview["f07"]["reconcile"]["ok"], True)

    def test_cross_module_reads_share_gate_truth_not_single_point_dock(self) -> None:
        """假绿分属 hull_thickness / seaworth_cert / ship_registry：
        三个读口都必须读到同一闸真相；只改 dock_intake 不能救齐。"""
        from services import seaworth_cert, ship_registry

        registry_summary = ship_registry.ship_gate_summary(self.ship_id)
        self.assertEqual(registry_summary["pile_code"], f07.F07_PILE_CODE)
        self.assertEqual(registry_summary["gate_state"], "BLOCKED_FAIL")
        self.assertFalse(bool(registry_summary["real_tested"]))
        self.assertFalse(registry_summary["f07_gate_open"])

        clearance = seaworth_cert.hull_clearance(self.ship_id)
        self.assertEqual(clearance["pile_code"], f07.F07_PILE_CODE)
        self.assertEqual(clearance["gate_state"], "BLOCKED_FAIL")
        self.assertFalse(clearance["f07_gate_open"])
        self.assertIn("禁粉饰闸", clearance["block_reason"])

        # 浙甬运7 的 07 草案证仍在，但闸核验签发必须被拒（不得凭粉饰放行）
        drafts = [
            c for c in seaworth_cert.list_certificates(self.ship_id) if c["status"] == "草案"
        ]
        self.assertTrue(any(c["cert_no"] == "SWC-2026-033-DR" for c in drafts))
        draft_id = next(c["id"] for c in drafts if c["cert_no"] == "SWC-2026-033-DR")
        with self.assertRaises(f07.gate.PileGateBlocked):
            seaworth_cert.issue_formal_from_draft(
                draft_id, "SWC-2026-070-F07", "dispatcher", enforce_pile_gate=True
            )
        # 被拒后草案仍是草案（未被假绿推进）
        still_draft = seaworth_cert.list_certificates(self.ship_id)
        self.assertTrue(any(c["id"] == draft_id and c["status"] == "草案" for c in still_draft))


if __name__ == "__main__":
    unittest.main(verbosity=2)
