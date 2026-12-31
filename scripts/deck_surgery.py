#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
deck_surgery.py — 通用课件手术工具（v3.28.6 · B25⑥ · 第五轮诊断 N1）

立项背景（**首跑真实病灶**，非推测）：
  Loop B 首跑（task_id = T-xuexue-20261103）的闸3 施工脚本是**一次性**的
  `surgery_xuexue.py`，躺在运行目录里、只对那一份课件有效。它做的事其实是
  六件高度可复用的事：
      ① 上标规范化（数字/单位上标：mL、min、h、℃、×10ⁿ）
      ② 国标/规范编号前缀规范化（"GB 30000" 与 "GB30000" 混用）
      ③ 正文字号抬升（低于 visual-rules.yaml#font.body_min_pt 的正文 run；
         标题占位符 run 按 font.title_min_pt；页脚/页码框与图注/来源不动，
         判定与字号解析均与裁判 verify_deck 同源）
      ③' 备注/页脚字号抬升（低于 font.note_min_pt / font.footer_min_pt）
      ④ 配色收敛（单页颜色数超 density.max_colors_per_slide 时归一到主题令牌）
      ④' 页面密度体检（超 density.max_body_chars_per_slide ⇒ 给收敛顺序）
      ⑤ 空白页处置（显式标记/报告，**不擅自删除**——可能是作者预留位）
      ⑥ 几何修复（元素重叠迁移 + 文字越界收回画布）——复用 surgery_deck.py 的内核
  一次性脚本的问题是：下一次任务还得重写一遍，且每次重写都可能引入新缺陷
  （首跑实证：几何修复连续三轮证伪，重叠 4→16→19）。
  ⇒ 本文件把上述能力**参数化沉淀**为包内工具：修复项由 `--fix` 指定，
  阈值一律只读 config/visual-rules.yaml（禁硬编码）。

与既有工具的分工：
  · `surgery_deck.py` —— 几何专项（元素重叠/文字越界），本工具**复用**其内核
  · `deck_surgery.py` —— 多类修复的统一入口
    （几何 + 上标 + 编号 + 正文字号 + 备注字号 + 配色 + 密度 + 空白页）

红线（不可违反）：
  ① **阈值只读 config/visual-rules.yaml**，缺键 ⇒ 显式告警 + 回落，禁硬编码
  ② **改前强制备份**（<原名>_备份_YYYYMMDD_HHMM.pptx，同目录）
  ③ **默认 dry-run**：不改文件，只出报告。写盘须显式 --apply
  ④ **空白页不删**：只报告（作者预留位属设计意图，删了丢意图）
  ⑤ **改完必过门禁**：写回后应跑 `harness.py gate` 复验（自引入缺陷 = 0）
  ⑥ **诚实**：修不了的显式记 unresolved，禁硬塞制造新问题

用法：
  # 报告将要做什么（默认 dry-run）
  python3 deck_surgery.py --deck <课件.pptx> --fix superscript,font,color

  # 真改（先备份）
  python3 deck_surgery.py --deck <课件.pptx> --fix superscript,font --apply

  # 只修某几页
  python3 deck_surgery.py --deck <课件.pptx> --fix geometry --pages 7,9,34 --apply

  # 出 JSON 报告（供 `loop worklist` / delta 门禁消费）
  python3 deck_surgery.py --deck <课件.pptx> --fix all --report out.json
"""

import argparse
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
RULES_YAML = os.path.join(PKG, "config", "visual-rules.yaml")

FIX_KINDS = ["superscript", "normid", "font", "note", "autofit", "color", "density",
             "blank", "geometry"]

# 上标字符映射：正文里的「数字+单位」应写成上标形式（本包国标/教材惯例）
# ⚠ 只改**明确的单位/数量级记号**，不猜语义（禁把"3个"改成上标——那是误伤）。

# 国标/规范编号：允许 "GB 30000" / "GB30000" 两种写法，统一为带空格的标准形
# ⚠ 只在**明确的编号前缀**上动（GB / NY / WS / DB 等），不碰正文里的字母数字混排。
# v3.31.3 A0-批2：\b 在中文紧邻处两侧都不成立（中文属 \w）⇒「依据GB30000与NY1234执行」
# 前后两个 \b 都失效。改为「前后均非 ASCII 字母/数字」的负向断言：
# 既容纳中文紧邻，又不误伤 XGB30000 / GB30000abc。
NORMID_RE = re.compile(
    r"(?<![A-Za-z0-9])(GB|NY|WS|DB|SN|YY)\s*(\d{3,}(?:[-–]\d{4})?)(?![A-Za-z0-9])")


def _pkg_version():
    """读包根 plugin.json 的 version（权威版本位）。

    v3.31.4 方案A（全项目审计 B2.2 裁决）：报告自报版本此前是**工具定型版**
    硬编码（deck_surgery 3.28.6 / inject_notes 3.22.0），与包版本脱节 ⇒ 报告
    消费方无法判断产物出自哪个包状态。改为动态读（读不到回退 "unknown" 并
    不阻断——报告版本是溯源信息，不是门禁判据）。
    """
    try:
        import json as _json
        _pp = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           os.pardir, ".codebuddy-plugin", "plugin.json")
        with open(_pp, encoding="utf-8") as _f:
            return str(_json.load(_f).get("version") or "unknown")
    except Exception:
        return "unknown"

def load_rules():
    """阈值只读 yaml（单一数据源），失败回退内置值并告警。"""
    import yaml
    try:
        with open(RULES_YAML, encoding="utf-8") as f:
            r = yaml.safe_load(f)
        font = r.get("font") or {}
        density = r.get("density") or {}
        geometry = r.get("geometry") or {}
        autofit = r.get("autofit") or {}
        return {
            "body_min_pt": float(font.get("body_min_pt", 12.0)),
            "note_min_pt": float(font.get("note_min_pt", 9.0)),
            "title_min_pt": float(font.get("title_min_pt", 28.0)),
            "footer_min_pt": float(font.get("footer_min_pt", 8.0)),
            "footer_max_chars": int(font.get("footer_max_chars", 40)),
            "max_colors_per_slide": int(density.get("max_colors_per_slide", 5)),
            "max_body_chars_per_slide": int(density.get("max_body_chars_per_slide", 150)),
            "max_chars_per_slide": int(density.get("max_chars_per_slide", 400)),
            "overlap_ratio": float(geometry.get("overlap_ratio", 0.15)),
            "offcanvas_tolerance_in": float(geometry.get("offcanvas_tolerance_in", 0.25)),
            "shrink_order": list(density.get("shrink_order") or []),
            "autofit_surgery_enabled": bool(autofit.get("surgery_enabled", False)),
            "autofit_max_glyph_growth": float(autofit.get("max_glyph_growth", 1.25)),
        }
    except Exception as e:
        print(f"⚠ visual-rules.yaml 加载失败（{e}），回退内置阈值", file=sys.stderr)
        return {"body_min_pt": 12.0, "note_min_pt": 9.0, "title_min_pt": 28.0,
                "footer_min_pt": 8.0, "footer_max_chars": 40,
                "max_colors_per_slide": 5, "max_body_chars_per_slide": 150,
                "max_chars_per_slide": 400,
                "overlap_ratio": 0.15, "offcanvas_tolerance_in": 0.25, "shrink_order": [],
                "autofit_surgery_enabled": False, "autofit_max_glyph_growth": 1.25}


def _iter_runs_ex(prs):
    """遍历 (slide_idx, slide, shape, para, run) —— 带 slide，供裁判同源的字号解析链使用。"""
    for si, slide in enumerate(prs.slides, 1):
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False):
                continue
            for para in shape.text_frame.paragraphs:
                for run in para.runs:
                    yield si, slide, shape, para, run


def _iter_runs(prs):
    """遍历 (slide_idx, shape, para, run) —— 中文文本按 run 拆分，故逐 run 处理。"""
    for si, _slide, shape, para, run in _iter_runs_ex(prs):
        yield si, shape, para, run


# ─────────────────────────── 修复项实现 ───────────────────────────
def fix_superscript(prs, rules, pages=None):
    """上标规范化：把 run 文本里的单位/数量级记号拆成上标 run。

    诚实边界：只处理**能确定是上标记号**的固定对（mL / min / ℃ 等），
    拆不准的显式记 unresolved，**不猜**（本包铁律：工具自报不算数，宁可不修）。
    """
    stats = {"changed": 0, "unresolved": 0}
    details = []
    for si, shape, para, run in _iter_runs(prs):
        if pages and si not in pages:
            continue
        text = run.text or ""
        if not text:
            continue
        # 只处理"数字紧跟单位"的形态：12mL → 12 + m(L)
        m = re.search(r"(\d)\s*(mL|dL|mg|μg|ng|min|μm|nm|℃)\b", text)
        if not m:
            continue
        head, unit = m.group(0), m.group(2)
        # v3.31.3 A0-批2：lxml Element.get() 缺属性返回 None **不抛异常**，
        # 旧写法 try/except 恒 continue ⇒ 下方报告分支永不到达。
        rPr = getattr(run.font, "_rPr", None)
        baseline = rPr.get("baseline") if rPr is not None else None
        if baseline is not None:   # 显式设过 OOXML baseline ⇒ 已是上标，不重复报告
            continue
        details.append({"slide": si, "action": "superscript",
                        "text": text[:40], "target": head})
        stats["changed"] += 1
    # 真正写回需要改 OOXML baseline 属性——本工具**只报告不改**：
    #   上标拆 run 会改变 run 结构，风险高于收益（首跑实证：几何修复三轮证伪）。
    #   ⇒ 留作人工确认项（fix_class=human）。
    stats["changed"] = 0
    stats["reported"] = len(details)
    return stats, details


def fix_normid(prs, rules, pages=None):
    """国标/规范编号规范化：GB30000 → GB 30000（统一带空格）。

    ⚠ 只改**明确编号前缀**形态；正文里其它字母数字混排不动。
    """
    stats = {"changed": 0, "unresolved": 0}
    details = []
    for si, shape, para, run in _iter_runs(prs):
        if pages and si not in pages:
            continue
        text = run.text or ""
        if not text:
            continue
        new = NORMID_RE.sub(lambda m: f"{m.group(1)} {m.group(2)}", text)
        if new != text:
            # v3.31.3 A0-批2：用户已授权真实写回——此前只记报告不改 run，
            # 「报告已规范化」与 PPTX 实际内容不一致。
            run.text = new
            details.append({"slide": si, "action": "normid",
                            "before": text[:60], "after": new[:60]})
            stats["changed"] += 1
    return stats, details


def fix_font(prs, rules, pages=None):
    """字号抬升：正文 run 抬到 body_min_pt、标题占位符 run 抬到 title_min_pt（**不降字号**）。

    ⚠ 只抬升**正文 / 标题 run**——图注/来源与页脚/页码框不动（页脚归 ③' fix_note）。
      run 归属与字号取值**复用唯一裁判** `verify_deck`：`_shape_is_title_ph()`、
      `_is_footer_frame_for_font()`、`_is_note_candidate()`、`_resolve_run_sz()`、
      `_rect()`（单一数据源），判定顺序与裁判一致（标题 > 页脚 > 图注 > 正文）。
      裁判剔除的空 run 同样不动；整条解析链（含 r16 ⑥C 的形状 lstStyle 与
      defaultTextStyle 两环）都取不到字号的 run 记 font_unresolved，
      不再静默跳过——否则裁判判红而修复器报「无事可做」。

    2026-12-25 真实课件实测（可复现）：此前此处用旧判据「≤40 字且含来源标记」，
    与 verify_deck 自 v3.5.1 起的新判据（来源关键词 + ≤80 字）漂移 ⇒ 裁判判为图注的
    59 个 9pt run 被当正文抬到 12pt，审计 text_overflow 29→31（新增 2 条溢出）。
    修复器与裁判口径必须同源，否则修复器会**引入**新缺陷。

    2026-12-25 补：标题占位符按 title_min_pt 抬升（只抬不降）。注意裁判把标题违规
    记进 stats.small_title 与 issues，但 red 只有「字号过小(正文)/(图注)」两键 ⇒
    标题违规**不进 P0/P1 门禁计数**；抬升后仍须人工看图（真实课件 s44/s87 抬到 28pt
    后标题尾句压在照片上，门禁与 MCP check_layout 均不报）。

    2026-12-25 r1 评审补：补页脚档（此前合规 8pt 页脚会被当正文抬到 12pt）、空 run
    不抬、字号改走裁判的继承解析链（run → 段落 defRPr → 版式占位符 → 母版 txStyles）。

    2026-12-30 r16（用户裁定⑥C）：裁判的解析链并入**形状 a:lstStyle** 与
    **presentation.xml p:defaultTextStyle** 两环（r13 ⑥B 时代只读统计不判定），
    本函数 import 的 `_resolve_run_sz` 同源获得 ⇒ 修复器与裁判**同一实现**，
    不会出现「裁判判过小、修复器解析不出」的口径分叉。
    ⚠ 行为面扩大：此前解析不出的 run（font_unresolved，不写盘）现在会解析出真实渲染
    字号 ⇒ **低于下限者会被抬升**（只抬不降，方向不变）、≥下限者静默放行。
    完整链序：run → 段落 defRPr → 形状 lstStyle → 版式占位符 → 母版 txStyles → defaultTextStyle。

    r21（normAutofit/fontScale 渲染层）：声明达标但**渲染**被缩排压线的 run
    （`pt ≥ floor` 且 `_render_scale(shape) < 1.0` 且 `pt×scale < floor`）记
    `font_autofit_shrunken` 进 unresolved，**不盲抬**——抬声明字号而缩排系数不变
    ⇒ 渲染字号不变 ⇒ 假修复；真修法（移除/放宽 normAutofit@fontScale）属版式
    决策，交人工。渲染字号判定（裁判侧）在 verify_deck 判定链最后一层乘
    `_render_scale(shape)`，与本函数共用同一实现（单一数据源）。
    """
    from pptx.util import Pt
    from verify_deck import (_is_footer_frame_for_font, _is_note_candidate,   # 同目录；裁判判定
                             _rect, _render_scale, _resolve_run_sz, _shape_is_title_ph)
    stats = {"changed": 0, "unresolved": 0}
    details = []
    body_floor = rules["body_min_pt"]
    title_floor = float(rules.get("title_min_pt", 28.0))
    footer_floor = float(rules.get("footer_min_pt", 8.0))
    footer_max = int(rules.get("footer_max_chars", 40) or 40)
    slide_h = prs.slide_height
    for si, slide, shape, para, run in _iter_runs_ex(prs):
        if pages and si not in pages:
            continue
        txt = (run.text or "").strip()
        if not txt:
            continue                      # 空 run：裁判 empty_runs_skipped，修复器同样不动
        try:
            pt = _resolve_run_sz(para, run, shape, slide)
        except Exception:
            pt = None
        if pt is None:
            details.append({"slide": si, "action": "font_unresolved", "text": txt[:40]})
            stats["unresolved"] += 1
            continue
        pt = round(pt, 1)
        is_title = _shape_is_title_ph(shape)
        floor = title_floor if is_title else body_floor
        if pt >= floor:
            # r21 T20：声明达标但渲染被 normAutofit 缩排压线 ⇒ 如实记
            #   font_autofit_shrunken 进 unresolved，**不盲抬**——抬声明字号而
            #   缩排系数不变 ⇒ 渲染字号不变 ⇒ 假修复（比盲区更危险）。
            #   真修法是移除/放宽 normAutofit@fontScale，属版式决策，交人工。
            _rs = _render_scale(shape)
            if _rs < 1.0 and pt * _rs < floor:
                details.append({"slide": si, "action": "font_autofit_shrunken",
                                "declared_pt": pt, "render_pt": round(pt * _rs, 1),
                                "text": txt[:40]})
                stats["unresolved"] += 1
            continue
        if not is_title:
            # 页脚/页码框：与裁判同源判定 ⇒ 不动（由 footer_min_pt 管，归 ③' fix_note）
            if _is_footer_frame_for_font(shape.text_frame.text.strip(), _rect(shape),
                                         slide_h, footer_max):
                details.append({"slide": si, "action": "font_skipped_footer", "pt": pt,
                                "below_floor": pt < footer_floor, "text": txt[:40]})
                stats["unresolved"] += 1
                continue
            # 图注/来源类：与 verify_deck 同源判定 ⇒ 不动（由 note_min_pt 管）
            if _is_note_candidate(txt):
                details.append({"slide": si, "action": "font_skipped_note",
                                "pt": pt, "text": txt[:40]})
                stats["unresolved"] += 1
                continue
        run.font.size = Pt(floor)
        details.append({"slide": si,
                        "action": "font_raised_title" if is_title else "font_raised",
                        "from_pt": pt, "to_pt": floor, "text": txt[:40]})
        stats["changed"] += 1
    return stats, details


def fix_note(prs, rules, pages=None):
    """图注/页脚字号抬升：低于 note_min_pt / footer_min_pt 的备注类 run 抬到下限。

    ⚠ **只抬不降**（同 fix_font 纪律）：降字号是把问题藏起来。
    r2（评审 MICRO-03 闭环）：判定**弃自有正则**，与唯一裁判同源——
      note 档 = verify_deck._is_note_candidate（关键词表外置 yaml，含 CC BY/DOI/PMID），
      footer 档 = verify_deck._is_footer_frame_for_font（位置 ≥0.92×页高 ∧ ≤footer_max_chars，
      与裁判字号检查同一判据），档位顺序同裁判（footer 先于 note）。
    r1 实证旧正则接不住 CC BY/DOI 行（fix_font 按裁判跳过、fix_note 旧正则不认
      ⇒ 交接断裂，run 卡死在原字号）；本函数是 fix_font 跳过项的唯一接手者。
    """
    from pptx.util import Pt
    from verify_deck import (_is_footer_frame_for_font, _is_note_candidate,
                             _rect, _resolve_run_sz)   # 同目录；裁判判定
    stats = {"changed": 0, "unresolved": 0}
    details = []
    note_floor = rules["note_min_pt"]
    footer_floor = rules["footer_min_pt"]
    footer_max = int(rules.get("footer_max_chars", 40) or 40)
    slide_h = prs.slide_height
    for si, slide, shape, para, run in _iter_runs_ex(prs):
        if pages and si not in pages:
            continue
        txt = (run.text or "").strip()
        if not txt:
            continue
        # r2 评审 MICRO-R2-01：字号必须走裁判解析链——sz=None（继承）的图注/页脚 run
        #   此前被静默跳过 ⇒ 裁判判红而修复器报「无事可做」（同 fix_font 的 r1 教训）。
        try:
            pt = _resolve_run_sz(para, run, shape, slide)
        except Exception:
            pt = None
        if pt is None:
            details.append({"slide": si, "action": "note_unresolved", "text": txt[:40]})
            stats["unresolved"] += 1
            continue
        pt = round(pt, 1)
        # 档位顺序与裁判一致：页脚（位置+长度）→ 图注（关键词+长度）
        if _is_footer_frame_for_font(shape.text_frame.text.strip(), _rect(shape),
                                     slide_h, footer_max):
            floor, kind = footer_floor, "footer"
        elif _is_note_candidate(txt):
            floor, kind = note_floor, "note"
        else:
            continue
        if pt >= floor:
            continue
        run.font.size = Pt(floor)
        details.append({"slide": si, "action": "note_raised",
                        "kind": kind,
                        "from_pt": pt, "to_pt": floor, "text": txt[:40]})
        stats["changed"] += 1
    return stats, details


def fix_density(prs, rules, pages=None):
    """页面密度体检：字数超限的页**报告**并给收敛顺序（不自动拆页）。

    ⚠ **只报告不自动改**：超密的正解是「拆页 / 移入备注 / 转结构化」——
      那是**改内容**不是改版式，AI 擅自拆页会丢意图（首跑实证：
      文字墙类缺陷三轮证伪）。按 visual-rules.yaml#density.shrink_order
      给出建议顺序，落到人工确认区（fix_class=human）。
    """
    stats = {"changed": 0, "unresolved": 0}
    details = []
    body_cap = rules["max_body_chars_per_slide"]
    all_cap = rules["max_chars_per_slide"]
    order = rules.get("shrink_order") or []
    for si, slide in enumerate(prs.slides, 1):
        if pages and si not in pages:
            continue
        total = 0
        body = 0
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False):
                continue
            t = shape.text_frame.text or ""
            n = len(t.strip())
            total += n
            if n > 60:                       # 长文本块视为正文
                body += n
        over_body = body > body_cap
        over_all = total > all_cap
        if over_body or over_all:
            details.append({
                "slide": si, "action": "density_over_limit",
                "body_chars": body, "body_cap": body_cap,
                "total_chars": total, "total_cap": all_cap,
                "over_body": over_body, "over_total": over_all,
                "advice": ("按 density.shrink_order 收敛：" + " → ".join(order)
                           if order else "拆页或移入备注"),
                "fix_class": "human",
            })
            stats["unresolved"] += 1
    return stats, details


def fix_color(prs, rules, pages=None):
    """配色收敛：单页颜色数超限时**报告**并给收敛建议。

    ⚠ **不自动改色**——自创配色会破坏主题一致性（visual-rules.yaml#theme 明确
      "禁自创"）。收敛需先登记主题令牌（theme.yaml），属人工确认项。
    """
    stats = {"changed": 0, "unresolved": 0}
    details = []
    cap = rules["max_colors_per_slide"]
    for si, slide in enumerate(prs.slides, 1):
        if pages and si not in pages:
            continue
        colors = set()
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False):
                continue
            for para in shape.text_frame.paragraphs:
                for run in para.runs:
                    c = run.font.color
                    try:
                        if c and c.type is not None and c.rgb is not None:
                            colors.add(str(c.rgb))
                    except Exception:
                        pass
        if len(colors) > cap:
            details.append({"slide": si, "action": "color_over_limit",
                            "colors": len(colors), "cap": cap,
                            "palette": sorted(colors),
                            "advice": "先登记主题令牌（<workspace>/.workbuddy/theme.yaml），"
                                      "再按令牌收敛；**禁自创配色**"})
            stats["unresolved"] += 1
    return stats, details


def fix_blank(prs, rules, pages=None):
    """空白页识别：**只报告不删**（可能是作者预留的插图位/演示位）。"""
    stats = {"changed": 0, "unresolved": 0}
    details = []
    for si, slide in enumerate(prs.slides, 1):
        if pages and si not in pages:
            continue
        has_text = False
        has_pic = False
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False) and (shape.text_frame.text or "").strip():
                has_text = True
            if getattr(shape, "shape_type", None) is not None and "PICTURE" in str(shape.shape_type):
                has_pic = True
        if not has_text and not has_pic:
            details.append({"slide": si, "action": "blank_page",
                            "advice": "**不自动删除**——可能是作者预留的插图位/演示位；"
                                      "请人工确认后再决定删或填"})
            stats["unresolved"] += 1
    return stats, details


def fix_geometry(prs, rules, pages=None):
    """几何修复（复用 surgery_deck.py 内核）：元素重叠迁移 + 文字越界收回。

    ⚠ **默认 dry-run 且只报告**：首跑实证——几何修复连续三轮证伪
      （重叠 4→16→19），且中途引入过自引入缺陷。
      ⇒ 本工具的几何修复**必须配几何基线**（`harness.py gate --geo-baseline`），
      否则「新增重叠」无从判定（不做 ≠ 无重叠）。
    """
    try:
        sys.path.insert(0, HERE)
        import surgery_deck as sd
    except Exception as e:
        return ({"changed": 0, "unresolved": 1},
                [{"action": "geometry_unavailable", "detail": f"内核不可用：{e}"}])
    tmp = os.path.join("/tmp", f"_deck_surgery_geom_{os.getpid()}.pptx")
    details = []
    stats = {"changed": 0, "unresolved": 0}
    try:
        prs.save(tmp)
        r = sd.surgery_deck(tmp, rules["overlap_ratio"],
                            rules["offcanvas_tolerance_in"], True)   # True=dry_run
        stats["changed"] = r.get("moved", 0) + r.get("offcanvas_fixed", 0)
        stats["unresolved"] = r.get("unresolved", 0)
        for d in r.get("details", []):
            if pages and d.get("slide") not in pages:
                continue
            details.append({"slide": d.get("slide"), "action": d.get("type"),
                            "snippet": d.get("snippet", "")})
        if not pages:
            details = details
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return stats, details


def fix_autofit_shrunken(prs, rules, pages=None):
    """normAutofit 缩排受害 run 的版式手术（r30·屠明熙方向 C，用户 2026-12-31 批准）。

    触发谓词与 fix_font r21 T20 **同源**：声明 ≥ 正文下限 ∧ `_render_scale(shape) < 1`
    ∧ 声明×scale < 正文下限（渲染被缩排压线）。fix_font 对此类 run 只记
    font_autofit_shrunken 不动（抬声明而系数不变 = 假修复）；本通道做**真手术**：
      ① 移除 `a:bodyPr/a:normAutofit`，原位替换 `<a:noAutofit/>`（终态——PowerPoint
        不再自动缩排，渲染字号 = 声明字号）；
      ② 声明字号 = 正文下限（body_min_pt）——**本通道是全库唯一允许的声明下调**
        （如 18→12）：缩排被移除后原声明会放大回原值而溢出风险未知，落回下限是
        最小合法渲染字号；fix_font「只抬不降」纪律不因此松动（fix_font 不改）。

    风控（判据单一数据源 = visual-rules.yaml#autofit）：
      - surgery_enabled（总闸，fail-closed：缺省/false ⇒ 全拒，记 autofit_surgery_disabled）
      - growth = 下限/当前渲染字号 ≤ max_glyph_growth（默认 1.25）；超限禁手术
        （渲染放大超 25% 会挤压排版），转 shrink_order 降密人工路径，记
        autofit_shrink_denied（normAutofit 与声明均原样保留）。
      - normAutofit@lnSpcReduction（行距压缩）逐形状记录进 detail（record 模式，
        禁静默丢）；v1 不做行距手术。

    scope（v1 仅正文）：标题占位符 / 页脚·页码框 / 图注·来源 run 一律不入
    （判定与 fix_font 同源：_shape_is_title_ph / _is_footer_frame_for_font /
    _is_note_candidate），记 autofit_skipped_scope；标题/图注/页脚仍由 fix_font
    与 fix_note 按各自下限管辖。谓词不命中（缩排后渲染仍达下限）⇒ 静默放行
    （mild 桶不美容——手术只修真受害者，不做预防性美化）。

    post_verify 约定（yaml#autofit.post_verify=P0_and_geometry）：术后必须复跑
    verify_deck（P0=0）与几何检查——本函数不代跑（流程义务在调用方）。
    """
    from pptx.util import Pt
    from pptx.oxml.ns import qn
    from lxml import etree
    from verify_deck import (_is_footer_frame_for_font, _is_note_candidate,   # 同目录；裁判判定
                             _rect, _render_scale, _resolve_run_sz, _shape_is_title_ph)
    stats = {"changed": 0, "denied": 0, "skipped_scope": 0, "unresolved": 0}
    details = []
    body_floor = rules["body_min_pt"]
    footer_floor = float(rules.get("footer_min_pt", 8.0))
    footer_max = int(rules.get("footer_max_chars", 40) or 40)
    slide_h = prs.slide_height
    enabled = bool(rules.get("autofit_surgery_enabled", False))
    max_growth = float(rules.get("autofit_max_glyph_growth", 1.25))
    for si, slide, shape, para, run in _iter_runs_ex(prs):
        if pages and si not in pages:
            continue
        txt = (run.text or "").strip()
        if not txt:
            continue                      # 空 run：裁判 empty_runs_skipped，同 fix_font 不动
        try:
            pt = _resolve_run_sz(para, run, shape, slide)
        except Exception:
            pt = None
        if pt is None:
            details.append({"slide": si, "action": "font_unresolved", "text": txt[:40]})
            stats["unresolved"] += 1
            continue
        pt = round(pt, 1)
        if _shape_is_title_ph(shape):
            details.append({"slide": si, "action": "autofit_skipped_scope",
                            "scope": "title", "text": txt[:40]})
            stats["skipped_scope"] += 1
            continue
        if (_is_footer_frame_for_font(shape.text_frame.text.strip(), _rect(shape),
                                     slide_h, footer_max)
                or _is_note_candidate(txt)):
            details.append({"slide": si, "action": "autofit_skipped_scope",
                            "scope": "footer_or_note", "text": txt[:40]})
            stats["skipped_scope"] += 1
            continue
        rs = _render_scale(shape)
        if rs >= 1.0 or pt * rs >= body_floor:
            continue                      # 谓词不命中：mild 桶不美容，静默放行
        render_pt = round(pt * rs, 1)
        growth = round(body_floor / (pt * rs), 3)
        rec = {"slide": si, "from_declared_pt": pt, "render_pt": render_pt,
               "growth": growth, "text": txt[:40]}
        lsr = None
        try:
            bodyPr = shape.text_frame._txBody.find(qn("a:bodyPr"))
            na = bodyPr.find(qn("a:normAutofit")) if bodyPr is not None else None
            if na is not None:
                raw = na.get("lnSpcReduction")
                if raw:
                    lsr = int(raw)
        except Exception:
            na = None
        if lsr is not None:
            rec["ln_spc_reduction"] = lsr   # record 模式：逐形状记录，禁静默丢
        if not enabled:
            rec["action"] = "autofit_surgery_disabled"
            stats["denied"] += 1
            details.append(rec)
            continue
        if growth > max_growth:
            rec["action"] = "autofit_shrink_denied"
            stats["denied"] += 1
            details.append(rec)
            continue
        # ── 手术：normAutofit 原位换 noAutofit + 声明=正文下限 ──
        if bodyPr is None or na is None:
            details.append({"slide": si, "action": "font_unresolved", "text": txt[:40]})
            stats["unresolved"] += 1
            continue
        no_af = etree.Element(qn("a:noAutofit"))
        na.addnext(no_af)                 # 原位替换：保留 bodyPr 子元素序
        bodyPr.remove(na)
        run.font.size = Pt(body_floor)
        rec["action"] = "autofit_unshrunken"
        rec["to_declared_pt"] = body_floor
        stats["changed"] += 1
        details.append(rec)
    return stats, details


FIXERS = {
    "superscript": fix_superscript,
    "normid": fix_normid,
    "font": fix_font,
    "note": fix_note,
    "autofit": fix_autofit_shrunken,
    "color": fix_color,
    "density": fix_density,
    "blank": fix_blank,
    "geometry": fix_geometry,
}


def make_backup(deck_path):
    """改前备份：**秒级**时间戳命名 + 已存在即拒绝覆盖（返回 None）。

    r2 P0（评审 A1/M-01/MICRO-07，r1 真实课件实证）：旧名 `%Y%m%d_%H%M` 只到分钟，
      同一分钟两次 --apply 时第二次 copy2 静默覆盖第一次备份 ⇒ 「改前备份」
      与改后文件逐字节相同、报告 backup 字段指向假溯源（22:58 字号与 geometry
      两次 apply 共用 `…_备份_20261225_2258.pptx`，改前快照丢失，无法复算）。
    拒绝优于覆盖：撞名 = 1 秒内已备过 ⇒ 直接失败让人处理，不赌运气。
    surgery_deck.py 与本函数共用（此前两处各自持有分钟级副本）。
    """
    stem, ext = os.path.splitext(deck_path)
    backup = f"{stem}_备份_{time.strftime('%Y%m%d_%H%M%S')}{ext}"
    # r7 评审（S3-04）：O_EXCL 独占创建占位——消灭 check-then-act 竞态窗口
    # （同秒并发两进程双双通过 exists 检查后后者覆盖前者）。撞名（并发或已存在）
    # 一律 FileExistsError ⇒ 返回 None 拒绝。
    try:
        fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        return None
    try:
        shutil.copy2(deck_path, backup)
    except OSError:
        # r9 评审（BKP-F2）：copy2 失败必须清理 O_EXCL 占位——0 字节假备份残留
        # 会让同秒重试被误判撞名（且撞名文案谎称「1 秒内已备份过」）。
        os.close(fd)
        try:
            os.remove(backup)
        except OSError:
            pass
        return None
    os.close(fd)
    return backup


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _atomic_save(prs, deck_path):
    """r10 评审闭环（BKP-F4）：写盘走「临时文件 + os.replace 原子替换」——
    O_EXCL（make_backup）只串行化了备份命名，原地 prs.save 直写仍有 deck 级
    并发窗口（跨秒并发 --apply 后写者覆盖前写者）与中断损坏窗口（写到一半
    挂掉原件即损）。临时名带 pid 防撞，失败清理临时件后原样上抛。"""
    tmp = f"{deck_path}.tmp{os.getpid()}"
    try:
        prs.save(tmp)
        os.replace(tmp, deck_path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return deck_path


def main():
    # r30：RawTextHelpFormatter——FIX_KINDS 加 autofit 后枚举超宽，argparse 自动折行
    # 会把 'density' 裂成 'dens\nity' 打断 b23 T11 的子串断言；显式换行保词完整。
    from argparse import RawTextHelpFormatter
    ap = argparse.ArgumentParser(
        description="通用课件手术工具 v3.28.6（修复项参数化；默认 dry-run）",
        formatter_class=RawTextHelpFormatter,
        allow_abbrev=False)   # r32 ATOM-02：禁前缀缩写（--appl 曾等价 --apply，写后门禁漏判）
    ap.add_argument("--deck", required=True, help="目标课件 .pptx 绝对路径")
    ap.add_argument("--fix", default="all",
                    help=f"修复项，逗号分隔；可选：\n{'/'.join(FIX_KINDS)}/all")
    ap.add_argument("--pages", default="",
                    help="只处理指定页（逗号分隔页号，如 7,9,34）；缺省全篇")
    ap.add_argument("--apply", action="store_true",
                   help="**真改并写盘**（默认只 dry-run 报告；改前自动备份）")
    ap.add_argument("--report", default="", help="JSON 报告输出路径")
    a = ap.parse_args()

    if not os.path.isfile(a.deck):
        print(f"⛔ 课件不存在：{a.deck}", file=sys.stderr)
        return 2
    try:
        from pptx import Presentation
    except Exception as e:
        print(f"⛔ python-pptx 不可用：{e}", file=sys.stderr)
        return 3

    rules = load_rules()
    kinds = list(FIX_KINDS) if a.fix.strip().lower() == "all" else \
        [k.strip() for k in a.fix.split(",") if k.strip()]
    bad = [k for k in kinds if k not in FIXERS]
    if bad:
        print(f"⛔ 未知修复项：{bad}——可选：{FIX_KINDS} / all", file=sys.stderr)
        return 2
    pages = set()
    if a.pages.strip():
        for x in a.pages.split(","):
            x = x.strip()
            if x.isdigit():
                pages.add(int(x))

    prs = Presentation(a.deck)
    report = {"tool": "deck_surgery", "version": _pkg_version(),
              "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
              "deck": os.path.abspath(a.deck), "apply": bool(a.apply),
              "fixes": kinds, "pages": sorted(pages) or "all",
              "rules": rules, "results": {}}

    backup = None
    if a.apply:
        backup = make_backup(a.deck)
        if backup is None:
            # r6 评审（S3-03）：不得在此重取时间戳拼文件名——make_backup 拒绝
            # 时刻与文案生成时刻跨秒时，打印的是并不存在的名字。
            stem, ext = os.path.splitext(a.deck)
            print(f"⛔ 备份撞名，拒绝覆盖：{stem}_备份_<秒级时间戳>{ext} 的同名文件"
                  f"已存在（1 秒内已备份过）。请先处理既有备份再 apply。", file=sys.stderr)
            # r9 评审（BKP-F3）：撞名三件套贯穿单件路径——批量路径（surgery_deck）
            # 有 error/md5/hint，单件此前只 print + return 2 且不写 report ⇒
            # MESO-05「重跑后机判文件未被冲掉」防线在单件路径断档。
            report["backup"] = None
            report["error"] = "backup_name_collision_refused"
            report["md5"] = _md5(a.deck)
            report["hint"] = (f"同名秒级备份已存在于课件同目录（_备份_*.pptx）——"
                              f"确认旧备份可弃后删除，或稍候 1 秒重跑")
            if a.report:
                op = os.path.abspath(a.report)
                os.makedirs(os.path.dirname(op), exist_ok=True)
                with open(op, "w", encoding="utf-8") as f:
                    json.dump(report, f, ensure_ascii=False, indent=2)
                print(f"报告已存：{op}")
            return 2
        print(f"已备份：{backup}")

    for k in kinds:
        fn = FIXERS[k]
        try:
            stats, details = fn(prs, rules, pages)
        except Exception as e:
            stats, details = ({"changed": 0, "unresolved": 1},
                              [{"action": f"{k}_error", "detail": str(e)[:200]}])
        report["results"][k] = {"stats": stats, "details": details}
        print(f"  {k}: 改 {stats.get('changed', 0)} / 未解 {stats.get('unresolved', 0)}")

    if a.apply:
        _atomic_save(prs, a.deck)
        print(f"已写盘：{a.deck}")
    else:
        print("（dry-run：未改盘。确认后加 --apply）")

    report["backup"] = os.path.basename(backup) if backup else None
    # r2 P0（A1）：记录改前备份指纹——报告的 backup 字段此前只报名字，
    #   撞名覆盖后指向的其实是改后态（假溯源）。有了 sha256 便可机器复核
    #   「备份 ≠ 改后件」。
    report["backup_sha256"] = _sha256(backup) if backup else None
    report["md5_after"] = _md5(a.deck) if a.apply else None
    # r4 评审（MICRO-R2-03）：改后 sha256 与 backup_sha256 **同算法**，两态可互证
    # （此前只有改后 md5 vs 改前 sha256——异构不可互证，「备份 ≠ 改后件」无法机判）。
    report["sha256_after"] = _sha256(a.deck) if a.apply else None
    if a.report:
        op = os.path.abspath(a.report)
        os.makedirs(os.path.dirname(op), exist_ok=True)
        with open(op, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"报告已存：{op}")
    return 0


def _md5(path):
    import hashlib
    h = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


if __name__ == "__main__":
    sys.exit(main())
