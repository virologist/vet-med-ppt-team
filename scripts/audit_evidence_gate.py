#!/usr/bin/env python3
# INPUT: tpa audit_pptx.py 产出的 JSON 报告（1 个或多个路径）
# OUTPUT: 证据有效性判定（rc=0 全部可用 / rc=1 有作废或不可读）；--json 落盘判定报告
# POS: scripts/ 消费门——tpa 是外部 skill，其 audit 在 integrity 失败时会把
#      未执行的检查写成 ok=true（audit_pptx.py:249-256 预注册 + :272-279 提前返回），
#      直接消费该 JSON 会把 13 项「未评估」误读成「通过」（假绿）。
#      本门是仓库侧唯一合法的 audit 证据消费者：先判作废，再给摘要。
#
# 作废判据（与 references/tpa-integration.md 保持一致，三选一即作废）：
#   1. 任一 id=="integrity" 的检查 ok != true（包损坏 ⇒ measure 不安全 ⇒ 整份作废）
#   2. sha256 为 null / 缺失（同上，提前返回的指纹）
#   3. slide_count == 0（同上）
#
# 用法：
#   python3 scripts/audit_evidence_gate.py <audit.json> [more.json ...] [--json out.json]
# 退出码：0=全部可用；1=有作废或不可读；2=用法错误
from __future__ import annotations

import argparse
import json
import os
import sys

VOID_KEYS = ("sha256 缺失或为 null", "slide_count == 0", "integrity 检查 ok != true")
# r2 评审 MESO-01：tpa 预注册 14 项检查（audit_pptx.py REQUIRED，见 references/tpa-integration.md §3）。
#   少于 14 ⇒ 输出被截断/结构变更 ⇒ fail-closed（tpa 大版本升级时随契约 §5 复核同步改此常量）。
REQUIRED_MIN_CHECKS = 14
# r38 ATOM-03：预注册 id 集合（tpa audit_pptx.py REQUIRED 的 14 项）——只看 len 会被
#   可选行（geometry_mcp 等）凑数：缺一项真实预注册 id 也能到 14 ⇒ 假 valid。
#   集合由 test_tpa_contract.T1 与 TPA REQUIRED AST 双向锁定（tpa 升级须同步）。
REQUIRED_IDS = ("integrity", "chars_over_limit", "body_font_too_small",
                "unsafe_animation", "low_contrast", "text_overflow",
                "text_overlap", "mixed_fonts", "no_notes", "text_only",
                "risky_font", "hidden_slide", "notes_length", "no_page_deletion")


def judge(doc):
    """对一份 audit JSON 给 {status, reasons, checks_total, checks_ok, hard_fail}。

    status ∈ valid / voided / unreadable
    r2 评审闭环：**fail-closed**——结构残缺（checks 非 list/含非 dict 项、缺 integrity 行、
    checks 总数 < 预注册数、slide_count 键缺失）一律不作「可用」判定，
    防止 tpa 升级/截断/篡改后假绿换门复发（原病灶 r1 A5/M-03）。
    """
    if not isinstance(doc, dict):
        return {"status": "unreadable", "reasons": ["顶层不是 JSON 对象"],
                "checks_total": 0, "checks_ok": 0, "hard_fail": 0}
    reasons = []
    checks = doc.get("checks")
    if checks is None or not isinstance(checks, list):
        return {"status": "unreadable", "reasons": ["checks 字段缺失或不是列表"],
                "checks_total": 0, "checks_ok": 0, "hard_fail": 0}
    if any(not isinstance(c, dict) for c in checks):
        return {"status": "unreadable", "reasons": ["checks 含非对象项"],
                "checks_total": len(checks), "checks_ok": 0, "hard_fail": 0}
    if not doc.get("sha256"):
        reasons.append(VOID_KEYS[0])
    if doc.get("slide_count") is None or doc.get("slide_count") == 0:
        reasons.append(VOID_KEYS[1] if doc.get("slide_count") == 0
                       else "slide_count 键缺失")
    intg = [c for c in checks if c.get("id") == "integrity"]
    if not intg:
        reasons.append("缺 integrity 检查行（预注册完整性违约）")
    elif not all(c.get("ok") is True for c in intg):
        reasons.append(VOID_KEYS[2])
    if len(checks) < REQUIRED_MIN_CHECKS:
        reasons.append(f"预注册检查不完整：仅 {len(checks)} 项 < {REQUIRED_MIN_CHECKS} 项"
                       f"（输出可能被截断或结构变更）")
    # r38 ATOM-03：14 项预注册 id 须齐全（可选行不得凑数）
    _ids = {c.get("id") for c in checks if isinstance(c, dict)}
    _missing_ids = [i for i in REQUIRED_IDS if i not in _ids]
    if _missing_ids:
        reasons.append(f"预注册检查缺失 {len(_missing_ids)} 项：{_missing_ids[:4]}"
                       f"（14 项预注册 id 须齐全；可选行不得凑数）")
    # r32 MACRO-02：--allow-hidden 隐藏页豁免必须透出（豁免不得隐形）且必须有理由（暗门拒收）
    ah = doc.get("allow_hidden")
    if ah is not None:
        if not isinstance(ah, dict):
            reasons.append("allow_hidden 结构不符（应为 {reason, slides}）")
        elif not str(ah.get("reason") or "").strip():
            reasons.append("allow_hidden 理由为空（隐藏页豁免必须写理由）")
    hard_fail = sum(1 for c in checks
                    if c.get("ok") is False and c.get("severity") == "hard")
    return {"status": "voided" if reasons else "valid",
            "reasons": reasons,
            "checks_total": len(checks),
            "checks_ok": sum(1 for c in checks if c.get("ok") is True),
            "hard_fail": hard_fail,
            "verdict": doc.get("verdict"),
            "score": doc.get("score"),
            "file": doc.get("file"),
            "allow_hidden": ah}


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="tpa audit 证据消费门：作废判定（防 13 项未执行被读成通过）")
    ap.add_argument("audits", nargs="+", help="audit JSON 路径（1 个或多个）")
    ap.add_argument("--json", default="", help="判定报告输出路径")
    a = ap.parse_args(argv)

    results = []
    for p in a.audits:
        if not os.path.isfile(p):
            results.append({"path": p, "status": "unreadable", "reasons": ["文件不存在"]})
            continue
        try:
            with open(p, encoding="utf-8") as f:
                doc = json.load(f)
        except Exception as e:
            results.append({"path": p, "status": "unreadable",
                            "reasons": [f"JSON 解析失败：{e}"]})
            continue
        results.append({"path": p, **judge(doc)})

    bad = [r for r in results if r["status"] != "valid"]
    report = {"tool": "audit_evidence_gate", "audits": results,
              "valid": len(results) - len(bad), "bad": len(bad)}
    for r in results:
        if r["status"] == "voided":
            n_total = r.get("checks_total", 0)
            n_ok = r.get("checks_ok", 0)
            print(f"⚠ tpa audit 证据作废：{r['path']}")
            print(f"  原因：{'；'.join(r['reasons'])}")
            print(f"  其 {n_ok} 项预注册 ok=true 均未执行（不得读作通过）"
                  f" ⇒ 降级为两源诊断并在交付报告首行披露")
        elif r["status"] == "unreadable":
            print(f"⚠ audit 证据不可读：{r['path']} —— {'；'.join(r['reasons'])}")
        else:
            print(f"✓ audit 证据可用：{r['path']}（{r.get('checks_total', 0)} 项，"
                  f"hard 失败 {r.get('hard_fail', 0)}，verdict={r.get('verdict')}）")
            ah = r.get("allow_hidden")
            if isinstance(ah, dict):
                print(f"  allow_hidden 隐藏页豁免：slides={ah.get('slides')} "
                      f"理由={ah.get('reason')}")

    if a.json:
        op = os.path.abspath(a.json)
        os.makedirs(os.path.dirname(op), exist_ok=True)
        with open(op, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    if bad:
        print(f"结论：{len(bad)}/{len(results)} 份作废或不可读（rc=1）")
        return 1
    print(f"结论：{len(results)}/{len(results)} 份可用（rc=0）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
