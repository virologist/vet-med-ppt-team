#!/usr/bin/env python3
# INPUT: scripts/audit_evidence_gate.py（被测）与临时 audit JSON 夹具
# OUTPUT: unittest——作废判据（integrity 失败 / sha256 null / slide_count 0 / 坏 JSON / 缺文件）与 rc 口径
# POS: scripts/test_*.py 回归套件；r2 新增（tpa 整合 P1：A5/M-03 假绿消费门）
"""
用法：
    python3 scripts/test_audit_evidence_gate.py
    python3 -m pytest scripts/test_audit_evidence_gate.py -q
"""
from __future__ import annotations

import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# RED 阶段：模块不存在 → skip 会掩盖失败，故 import 失败直接让全部用例 ERROR（可见的红）
gate = importlib.import_module("audit_evidence_gate")


#: r38 ATOM-03：tpa audit 预注册 14 项 id（= audit_evidence_gate.REQUIRED_IDS；
#:   由 test_tpa_contract.T1 与 TPA REQUIRED AST 双向锁定，改 TPA 须同步）。
_REQUIRED_IDS = ("integrity", "chars_over_limit", "body_font_too_small",
                 "unsafe_animation", "low_contrast", "text_overflow",
                 "text_overlap", "mixed_fonts", "no_notes", "text_only",
                 "risky_font", "hidden_slide", "notes_length", "no_page_deletion")


def _voided_doc():
    """复刻 r1 真实作废形态（ids 以现版 TPA 预注册 14 项为准）：
    integrity ok=false + 其余 13 项预注册 ok=true。"""
    checks = [{"id": "integrity", "ok": False, "severity": "hard", "detail": "slide37 cNvPr id=0"}]
    for rid in _REQUIRED_IDS:
        if rid != "integrity":
            checks.append({"id": rid, "ok": True, "severity": "hard",
                           "slides": [], "detail": ""})
    return {"file": "deck.pptx", "sha256": None, "slide_count": 0,
            "verdict": "FAIL", "score": 0, "checks": checks,
            "exempt": [], "baseline": None, "scope": {"mode": "all"},
            "thresholds": {}}


def _valid_doc():
    """完整契约形态：14 项预注册（integrity 居首）+ 1 项 hard 失败（内容缺陷 ≠ 证据作废）。"""
    return {"file": "deck.pptx", "sha256": "ab" * 32, "slide_count": 42,
            "verdict": "PASS", "score": 93,
            "checks": [({"id": rid, "ok": rid != "chars_over_limit", "severity": "hard",
                         **({"slides": [7], "detail": "超限"} if rid == "chars_over_limit" else {})})
                       for rid in _REQUIRED_IDS],
            "exempt": [], "baseline": None, "scope": {"mode": "all"}, "thresholds": {}}


class TestGate(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.td = self._td.name

    def tearDown(self):
        self._td.cleanup()

    def _write(self, name, doc, raw=None):
        p = os.path.join(self.td, name)
        with open(p, "w", encoding="utf-8") as f:
            if raw is not None:
                f.write(raw)
            else:
                json.dump(doc, f, ensure_ascii=False)
        return p

    def test_G1_voided_real_shape(self):
        r = gate.judge(_voided_doc())
        self.assertEqual(r["status"], "voided")
        self.assertEqual(r["checks_total"], 14)
        self.assertEqual(r["checks_ok"], 13, "13 项预注册 ok=true 正是假绿所在，判定须点名")

    def test_G2_void_reasons_all_three(self):
        r = gate.judge(_voided_doc())
        self.assertEqual(len(r["reasons"]), 3, "sha256/slide_count/integrity 三条全中")

    def test_G3_valid_with_hard_fail_stays_valid(self):
        r = gate.judge(_valid_doc())
        self.assertEqual(r["status"], "valid",
                         "内容有 hard 失败 ≠ 证据作废；作废只看完整性三判据")
        self.assertEqual(r["hard_fail"], 1)

    def test_G4_corrupt_json_and_missing_file(self):
        p = self._write("bad.json", None, raw="{not json")
        rc = gate.main([p, os.path.join(self.td, "nope.json")])
        self.assertEqual(rc, 1)

    def test_G5_cli_rc_contract(self):
        pv = self._write("v.json", _valid_doc())
        pd = self._write("d.json", _voided_doc())
        self.assertEqual(gate.main([pv]), 0)
        self.assertEqual(gate.main([pv, pd]), 1)

    def test_G6_json_report_records_not_executed_count(self):
        pv = self._write("v.json", _valid_doc())
        pd = self._write("d.json", _voided_doc())
        out = os.path.join(self.td, "gate.json")
        gate.main([pv, pd, "--json", out])
        rep = json.load(open(out))
        d = [x for x in rep["audits"] if x["status"] == "voided"][0]
        self.assertEqual(d["checks_ok"], 13)
        self.assertEqual(rep["bad"], 1)

    # ── r2 评审闭环（MACRO-R2-03 / MESO-01 / MICRO-R2-02）：fail-closed ──

    def test_G7_missing_integrity_row_voided(self):
        """缺 integrity 行 = 契约违约 ⇒ 作废（不得因「判据空集空真」而判可用）。"""
        doc = _valid_doc()
        doc["checks"] = [{"id": "chars_over_limit", "ok": True, "severity": "hard"}]
        r = gate.judge(doc)
        self.assertEqual(r["status"], "voided")
        self.assertTrue(any("integrity" in x for x in r["reasons"]))

    def test_G8_checks_missing_or_empty_or_slide_none_voided(self):
        for name, doc, expect in (
            ("checks空", dict(file="d", sha256="ab" * 32, slide_count=5, checks=[]), "voided"),
            ("checks键缺失", {"file": "d", "sha256": "ab" * 32, "slide_count": 5}, "unreadable"),
            ("slide_count键缺失", {"file": "d", "sha256": "ab" * 32, "checks": []}, "voided"),
        ):
            with self.subTest(case=name):
                r = gate.judge(doc)
                self.assertEqual(r["status"], expect, f"{name} 判定不符 fail-closed 语义")

    def test_G9_non_dict_check_item_unreadable(self):
        """checks 含非 dict 项 ⇒ unreadable（不得崩溃）。"""
        doc = _valid_doc()
        doc["checks"] = ["integrity", {"id": "x", "ok": True}]
        r = gate.judge(doc)
        self.assertEqual(r["status"], "unreadable")

    def test_G10_preregistered_count_below_14_voided(self):
        """checks 总数 < 14（tpa 预注册数）⇒ 作废（输出可能被截断/篡改）。"""
        doc = _valid_doc()          # 2 项 + 补到 13 项（缺 1）
        doc["checks"] = [{"id": "integrity", "ok": True, "severity": "hard"}] + [
            {"id": f"c{i}", "ok": True, "severity": "hard"} for i in range(12)]
        self.assertEqual(len(doc["checks"]), 13)
        r = gate.judge(doc)
        self.assertEqual(r["status"], "voided")
        self.assertTrue(any("14" in x for x in r["reasons"]))

    # ── r32 MACRO-02：allow_hidden（--allow-hidden 隐藏页豁免）透出 + 空理由拒收 ──

    def test_G11_allow_hidden_is_surfaced(self):
        """有效豁免必须透出到消费门输出（隐藏页豁免不得隐形）。"""
        doc = _valid_doc()
        doc["allow_hidden"] = {"reason": "台账 b1798725619 · 缺页修法，毕业条件：补页",
                               "slides": [3, 7]}
        r = gate.judge(doc)
        self.assertEqual(r["status"], "valid")
        self.assertEqual(r.get("allow_hidden"), doc["allow_hidden"],
                         "judge() 必须透出 allow_hidden（reason + slides）")

    def test_G12_allow_hidden_empty_reason_voided(self):
        """空理由的 --allow-hidden = 暗门豁免 ⇒ 作废（豁免必须有据）。"""
        doc = _valid_doc()
        doc["allow_hidden"] = {"reason": "  ", "slides": [3]}
        r = gate.judge(doc)
        self.assertEqual(r["status"], "voided")
        self.assertTrue(any("allow_hidden" in x for x in r["reasons"]),
                        f"空理由未进 reasons：{r['reasons']}")

    def test_G13_cli_prints_allow_hidden(self):
        """CLI 摘要必须把隐藏页豁免打出来（slides + 理由）。"""
        import contextlib
        import io
        doc = _valid_doc()
        doc["allow_hidden"] = {"reason": "r32 测试豁免理由", "slides": [2, 5]}
        p = self._write("ah.json", doc)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = gate.main([p])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("allow_hidden", out)
        self.assertIn("r32 测试豁免理由", out)

    # ── r38 ATOM-03：完整性锁预注册 id 集合（不再只看 len ≥ 14）────────────

    def test_G14_missing_preregistered_id_voided_even_if_count_ok(self):
        """14 项但缺一个预注册 id、用 geometry_mcp 补位 ⇒ 仍作废（凑数不得过门）。"""
        doc = _valid_doc()
        checks = [c for c in doc["checks"] if c.get("id") != "notes_length"]
        checks.append({"id": "geometry_mcp", "ok": True, "severity": "soft"})
        doc["checks"] = checks
        self.assertEqual(len(doc["checks"]), 14, "夹具须仍是 14 项（凑数形态）")
        r = gate.judge(doc)
        self.assertEqual(r["status"], "voided")
        self.assertTrue(any("notes_length" in x for x in r["reasons"]),
                        f"缺 id 未点名：{r['reasons']}")

    def test_G15_optional_extra_rows_stay_valid(self):
        """真实形态：14 预注册 + geometry_mcp(soft,ok=false) + geometry_mcp_warn(info)
        ⇒ valid 且 hard_fail 不计 soft。"""
        doc = _valid_doc()
        doc["checks"].append({"id": "geometry_mcp", "ok": False, "severity": "soft"})
        doc["checks"].append({"id": "geometry_mcp_warn", "ok": True, "severity": "info"})
        r = gate.judge(doc)
        self.assertEqual(r["status"], "valid", f"{r}")
        self.assertEqual(r["hard_fail"], 1, "hard_fail 只计 severity==hard（soft 不计）")


if __name__ == "__main__":
    unittest.main(verbosity=1)
