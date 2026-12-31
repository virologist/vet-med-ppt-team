# -*- coding: utf-8 -*-
"""MACRO-R2-02：tpa（teaching-pptx-architect）集成契约机器校验。

背景：references/tpa-integration.md 是「本包 ↔ tpa」的调用契约，但文档会漂移
（tpa 升级后 §3 判据/§4 阈值表可能与源码脱节；r2 独立验证官实测 9 个悬空
脚本引用）。本套件把契约的**可机器判定部分**锁进回归：

  T1  audit 消费契约：tpa audit_pptx.py 预注册 REQUIRED 项数 ==
      scripts/audit_evidence_gate.py#REQUIRED_MIN_CHECKS（§3）；
  T2  受众阈值表：tpa standards_fallback.json 五级 params ==
      tpa-integration.md §4 表值（§4，表值在此硬编码为期望）；
  T3  探针清单：cc_capability_probe#SKILL_CORE_SCRIPTS ⊇ §1 表中的核心脚本
      （含 find_sources.py——契约列了它，r2 清单却漏了，本测试防复发）。

tpa 是外部可插拔 skill：根目录不存在时 skip（fail-skip，不作 fail-red——
外部依赖缺失属环境问题，由探针 rc=3 的 blocker 路径报告）。
"""
import ast
import json
import os
import sys
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
PKG = _HERE.parent

_AUDIENCES_DOCS = {
    # tpa-integration.md §4 表（2026-12-26 时点）：min_pt / max_chars / notes / interaction
    "secondary-vocational":  (22, 100, 260, 8),
    "vocational-college":    (20, 110, 240, 8),
    "vocational-bachelor":   (20, 115, 220, 10),
    "research-bachelor":     (18, 120, 200, 12),
    "graduate":              (18, 120, 180, 12),
}
_CORE_CONTRACT_SCRIPTS = (
    # §1 表中「本包消费方式」直接列出的脚本（pptx_common/mcp_probe/render/fetch
    # 属内部引用或按需，不进核心清单）
    "inspect_pptx.py", "audit_pptx.py", "workspace_mgr.py", "build_pptx.py",
    "find_sources.py", "pptx_measure.py",
)


def _tpa_root():
    env = os.environ.get("TPA_ROOT", "").strip()
    cands = [env, os.path.expanduser("~/.claude/skills/teaching-pptx-architect"),
             "/Users/biodog/Library/CloudStorage/OneDrive-Personal/GPT/Claude/"
             "teaching-pptx-architect"] if not env else [env]
    for c in cands:
        if c and os.path.isdir(c):
            return c
    return None


class TestTpaContract(unittest.TestCase):

    def setUp(self):
        root = _tpa_root()
        if not root:
            self.skipTest("tpa（teaching-pptx-architect）未安装——契约测试跳过")
        self.tpa = root
        self.gate = ast.parse(
            (_HERE / "audit_evidence_gate.py").read_text(encoding="utf-8"))

    # ── T1：audit 预注册项数 ↔ 消费门 REQUIRED_MIN_CHECKS ────────────────
    def test_T1_audit_required_count_matches_gate(self):
        audit_py = os.path.join(self.tpa, "scripts", "audit_pptx.py")
        self.assertTrue(os.path.isfile(audit_py), f"tpa audit_pptx.py 缺失：{audit_py}")
        req_ids = _required_ids_from_ast(audit_py)
        self.assertTrue(req_ids, "未从 tpa audit_pptx.py 解析出 REQUIRED 预注册列表")
        sys.path.insert(0, str(_HERE))
        import audit_evidence_gate as gate
        self.assertEqual(gate.REQUIRED_MIN_CHECKS, len(req_ids),
                         "tpa 预注册项数与消费门 REQUIRED_MIN_CHECKS 脱节——"
                         "tpa 大版本升级后须同步改 audit_evidence_gate.py（契约 §3/§5）")
        # §3 作废判据锚点：integrity 行必须存在于预注册（缺了「作废判据1」失效）
        self.assertIn("integrity", req_ids)
        # r38 ATOM-03：id 集合双向锁定（不只比项数——可选行 geometry_mcp 可凑数）
        self.assertEqual(sorted(gate.REQUIRED_IDS), sorted(req_ids),
                         "消费门 REQUIRED_IDS 与 tpa REQUIRED 集合不一致（双向锁定）")

    # ── T2：standards_fallback 五级 params ↔ 文档 §4 表 ──────────────────
    def test_T2_standards_fallback_matches_doc_table(self):
        fb = os.path.join(self.tpa, "scripts", "standards_fallback.json")
        self.assertTrue(os.path.isfile(fb), f"tpa standards_fallback.json 缺失：{fb}")
        data = json.loads(Path(fb).read_text(encoding="utf-8"))
        auds = data.get("audiences") or {}
        for aid, (min_pt, max_chars, notes, inter) in _AUDIENCES_DOCS.items():
            self.assertIn(aid, auds, f"fallback 缺受众 {aid}（文档 §4 有此行）")
            p = auds[aid].get("params") or {}
            self.assertEqual(p.get("min_body_pt"), min_pt, f"{aid}.min_body_pt")
            self.assertEqual(p.get("max_body_chars"), max_chars, f"{aid}.max_body_chars")
            self.assertEqual(p.get("notes_chars_per_slide"), notes,
                             f"{aid}.notes_chars_per_slide")
            self.assertEqual(p.get("interaction_every_min"), inter,
                             f"{aid}.interaction_every_min")

    # ── T3：探针核心脚本清单 ⊇ 契约 §1 消费脚本 ──────────────────────────
    def test_T3_probe_skill_scripts_cover_contract(self):
        probe = (_HERE / "cc_capability_probe.py").read_text(encoding="utf-8")
        tree = ast.parse(probe)
        got = None
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "SKILL_CORE_SCRIPTS"
                    for t in node.targets):
                got = ast.literal_eval(node.value)
        self.assertIsInstance(got, tuple, "探针缺 SKILL_CORE_SCRIPTS 定义")
        missing = [s for s in _CORE_CONTRACT_SCRIPTS if s not in got]
        self.assertEqual(missing, [],
                         f"探针核心脚本清单缺契约 §1 消费脚本：{missing}"
                         f"（tpa 存在性校验会漏判 ⇒ degraded 假 ready）")

    # ── T4：tpa 2026-12-24 第二意见（--mcp-check/--mcp-report/geometry_mcp）↔ 契约 ──
    def test_T4_mcp_second_opinion_and_geometry_checks_documented(self):
        audit_src = Path(self.tpa, "scripts", "audit_pptx.py").read_text(encoding="utf-8")
        if "--mcp-check" not in audit_src and "--mcp-report" not in audit_src:
            self.skipTest("tpa audit 无 --mcp-check/--mcp-report（旧版 tpa）")
        doc = (PKG / "references" / "tpa-integration.md").read_text(encoding="utf-8")
        for needle in ("--mcp-check", "--mcp-report", "geometry_mcp"):
            self.assertIn(needle, doc,
                          f"tpa 有 {needle} 而 tpa-integration.md 未登记（§1/§3）")
        self.assertIn("geometry_mcp_warn", doc, "可选 info 行未登记")
        self.assertIn("mcp_layout", doc, "mcp_probe 产出报告 schema 未登记")
        self.assertNotIn("powerpoint MCP 可用性探测", doc,
                         "mcp_probe 语义误写：它是 check_layout 第二意见探针，不是可用性探测")

    # ── T5：--allow-hidden（隐藏页显式豁免）↔ 契约 ──
    def test_T5_allow_hidden_documented(self):
        audit_src = Path(self.tpa, "scripts", "audit_pptx.py").read_text(encoding="utf-8")
        if "--allow-hidden" not in audit_src:
            self.skipTest("tpa audit 无 --allow-hidden（旧版 tpa）")
        doc = (PKG / "references" / "tpa-integration.md").read_text(encoding="utf-8")
        self.assertIn("--allow-hidden", doc, "tpa 有 --allow-hidden 而契约未登记")
        self.assertIn("hidden_slide", doc, "hidden_slide 检查项未进契约")

    # ── T6：pptx_measure.py（度量引擎）须三处登记（r36 MACRO-03）──
    def test_T6_pptx_measure_listed_everywhere(self):
        if not os.path.isfile(os.path.join(self.tpa, "scripts", "pptx_measure.py")):
            self.skipTest("tpa 无 pptx_measure.py（旧版 tpa）")
        doc = (PKG / "references" / "tpa-integration.md").read_text(encoding="utf-8")
        self.assertIn("pptx_measure.py", doc, "契约 §1 脚本表缺 pptx_measure.py")
        probe = (_HERE / "cc_capability_probe.py").read_text(encoding="utf-8")
        self.assertIn('"pptx_measure.py"', probe,
                      "探针 SKILL_CORE_SCRIPTS 缺 pptx_measure.py")
        dre = (_HERE / "dangling_ref_exemptions.py").read_text(encoding="utf-8")
        self.assertIn("pptx_measure.py", dre,
                      "EXTERNAL_SCRIPTS 缺 pptx_measure.py（悬空引用检查会红）")


def _required_ids_from_ast(path):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "REQUIRED" for t in node.targets):
            try:
                pairs = ast.literal_eval(node.value)
            except Exception:
                return []
            return [rid for rid, _sev in pairs]
    return []


if __name__ == "__main__":
    unittest.main()
