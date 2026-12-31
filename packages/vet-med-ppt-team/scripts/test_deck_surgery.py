#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_deck_surgery.py — deck_surgery.py 修复项回归（首版：fix_font 与 verify_deck 图注判定同源）

背景（2026-12-25 真实课件 `禽流感防控.pptx` 实测，可复现）：
  `deck_surgery.py --fix font` 仍用 v3.5.1 之前的旧判据「run 文本 ≤40 字且含来源标记 ⇒ 图注」，
  而唯一裁判 `verify_deck.py` 早在 v3.5.1 已改为 `_is_note_candidate()`（来源关键词 + ≤80 字）。
  两端口径漂移的后果：裁判判为图注（9pt 合规）的 59 个 run 被修复器当正文抬到 12pt，
  审计 `text_overflow` 由 29 条增至 31 条（新增 2 条「【图注】（截至 2026…」需 29pt/可用 26pt）。
  ⇒ 修复器**引入**新缺陷。修法：修复器复用裁判的判定函数（单一数据源）。

T1 长图注（41–80 字，含「图注」）9pt → 不得抬升，记 font_skipped_note
T2 48 字来源注（v3.5.1 病灶复刻）9pt → 不得抬升
T3 短图注（≤40 字）9pt → 不得抬升（历史行为不回退）
T4 正文 10pt（无来源关键词）→ 抬到 body_min_pt
T5 含「来源」但 >80 字 10pt → 仍按正文抬升（与裁判口径一致）
T6 判定同源：fix_font 的跳过决策与 verify_deck._is_note_candidate 逐样本一致
T7 标题占位符 24pt → 抬到 title_min_pt（裁判有 title_min_pt 判据，修复器须有对应施工）
T8 标题文本含「来源」→ 仍按标题抬升（标题优先于图注，与裁判 elif 顺序一致）
T9 非占位符文本框 24pt → 不动（正文下限 12pt，24 ≥ 12）
T10 标题 30pt → 不动（只抬不降）
T11 标题字号继承（run.font.size=None）→ 不动且不抛异常

风格：unittest + 自造 fixture（与 scripts/test_*.py 一致），禁依赖网络与真实课件。
用法：
    python3 scripts/test_deck_surgery.py
    python3 -m pytest scripts/test_deck_surgery.py -q
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

try:
    import deck_surgery as ds          # 与 deck_surgery.py 同目录
    import verify_deck as vd           # 唯一裁判
    from pptx import Presentation
    from pptx.util import Pt
    PPTX_AVAILABLE = True
except Exception:                      # python-pptx 缺失时 import 会 SystemExit
    PPTX_AVAILABLE = False

RULES = {"body_min_pt": 12.0, "note_min_pt": 9.0,
         "title_min_pt": 28.0, "footer_min_pt": 8.0}

# 41–80 字、含「图注」——真实课件里被误抬的形态
LONG_CAPTION = "【图注】（截至 2026 年 12 月；来源：WHO/WOAH 季度报告；数据口径见备注）"
# v3.5.1 病灶原文形态：48 字来源注
SOURCE_NOTE_48 = "（资料截至 2026 年 12 月；来源：WHO/WOAH 季度报告与国家疾控通报）"
SHORT_CAPTION = "图注：H9N2 亚型占主导"
BODY_TEXT = "本病以发热咳嗽为主要表现，剖检见腺胃乳头出血"
LONG_BODY_WITH_KEYWORD = ("来源核查说明：" + "本段为正文长句，" * 12)  # >80 字且含「来源」


def _deck_with_runs(items):
    """items = [(text, pt), ...] → 每个 run 放进同一张幻灯片的一个文本框。"""
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Pt(50), Pt(50), Pt(600), Pt(100))
    tf = box.text_frame
    for i, (text, pt) in enumerate(items):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = para.add_run()
        run.text = text
        run.font.size = Pt(pt)
    return prs


def _deck_with_two_overlapping_boxes():
    """两个完全重叠的正文文本框（inter_ratio=1.0 > 0.15）⇒ 触发 P1 卡位迁移。"""
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    for _ in range(2):
        box = slide.shapes.add_textbox(Pt(50), Pt(50), Pt(600), Pt(100))
        run = box.text_frame.paragraphs[0].add_run()
        run.text = BODY_TEXT
        run.font.size = Pt(10)
    return prs


def _sizes(prs):
    out = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False):
                continue
            for para in shape.text_frame.paragraphs:
                for run in para.runs:
                    out.append(round(run.font.size.pt, 1))
    return out


def _deck_with_title(text, pt):
    """标题占位符（TITLE/CENTER_TITLE）里放一个 run；pt=None 表示字号继承。"""
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])   # Title Slide
    title = slide.shapes.title
    run = title.text_frame.paragraphs[0].add_run()
    run.text = text
    if pt is not None:
        run.font.size = Pt(pt)
    return prs


def _title_run(prs):
    for slide in prs.slides:
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False):
                continue
            for para in shape.text_frame.paragraphs:
                for run in para.runs:
                    if (run.text or "").strip():
                        return run
    return None


@unittest.skipUnless(PPTX_AVAILABLE, "python-pptx 不可用")
class TestFixFontNoteParity(unittest.TestCase):
    def _run(self, text, pt):
        prs = _deck_with_runs([(text, pt)])
        stats, details = ds.fix_font(prs, RULES)
        return stats, details, _sizes(prs)[0]

    def test_T1_long_caption_not_raised(self):
        self.assertTrue(41 <= len(LONG_CAPTION) <= 80, "夹具须落在 41–80 字区间")
        stats, details, pt = self._run(LONG_CAPTION, 9.0)
        self.assertEqual(pt, 9.0, "长图注被抬升——修复器与裁判口径漂移")
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(stats["unresolved"], 1)
        self.assertEqual(details[0]["action"], "font_skipped_note")

    def test_T2_source_note_48_not_raised(self):
        self.assertTrue(41 <= len(SOURCE_NOTE_48) <= 80)
        stats, details, pt = self._run(SOURCE_NOTE_48, 9.0)
        self.assertEqual(pt, 9.0)
        self.assertEqual(stats["changed"], 0)

    def test_T3_short_caption_not_raised(self):
        stats, details, pt = self._run(SHORT_CAPTION, 9.0)
        self.assertEqual(pt, 9.0, "短图注历史行为回退")
        self.assertEqual(stats["changed"], 0)

    def test_T4_body_below_floor_raised(self):
        stats, details, pt = self._run(BODY_TEXT, 10.0)
        self.assertEqual(pt, 12.0)
        self.assertEqual(stats["changed"], 1)
        self.assertEqual(details[0]["action"], "font_raised")

    def test_T5_overlong_text_with_keyword_raised(self):
        self.assertGreater(len(LONG_BODY_WITH_KEYWORD), 80)
        stats, details, pt = self._run(LONG_BODY_WITH_KEYWORD, 10.0)
        self.assertEqual(pt, 12.0, "含「来源」的超长正文仍按正文判定")
        self.assertEqual(stats["changed"], 1)

    def test_T6_decision_parity_with_verify_deck(self):
        samples = [
            LONG_CAPTION, SOURCE_NOTE_48, SHORT_CAPTION, BODY_TEXT,
            LONG_BODY_WITH_KEYWORD,
            "来源：WHO 周报 2026-01-16",
            "http://example.org/data",
            "引自《禽病学》第 3 章",
            "数据来自国家疾控中心",
            "图 3 示意",
            "注：数据为示例",
            "参考文献 [1] 禽病学",
            "CC-BY 4.0",
            "PMC1234567",
        ]
        for text in samples:
            with self.subTest(text=text[:24]):
                stats, details, pt = self._run(text, 9.0)
                expect_skip = vd._is_note_candidate(text)
                self.assertEqual(pt == 9.0, expect_skip,
                                 f"判定与 verify_deck 不一致：{text[:24]!r}")
                self.assertEqual(stats["changed"] == 0, expect_skip)


@unittest.skipUnless(PPTX_AVAILABLE, "python-pptx 不可用")
class TestFixFontTitleFloor(unittest.TestCase):
    def test_T7_title_below_floor_raised(self):
        prs = _deck_with_title("第 2 课时｜病毒是怎么“走”遍全球的？", 24.0)
        stats, details = ds.fix_font(prs, RULES)
        self.assertEqual(round(_title_run(prs).font.size.pt, 1), 28.0)
        self.assertEqual(stats["changed"], 1)
        self.assertEqual(details[0]["action"], "font_raised_title")
        self.assertEqual(details[0]["from_pt"], 24.0)
        self.assertEqual(details[0]["to_pt"], 28.0)

    def test_T8_title_takes_precedence_over_note(self):
        prs = _deck_with_title("来源：WHO 周报", 24.0)
        stats, details = ds.fix_font(prs, RULES)
        self.assertEqual(round(_title_run(prs).font.size.pt, 1), 28.0,
                         "标题优先于图注判定（与 verify_deck 的 elif 顺序一致）")
        self.assertEqual(details[0]["action"], "font_raised_title")

    def test_T9_non_placeholder_textbox_not_raised(self):
        prs = _deck_with_runs([(BODY_TEXT, 24.0)])
        stats, details = ds.fix_font(prs, RULES)
        self.assertEqual(_sizes(prs)[0], 24.0, "非占位符 24pt 不该被抬到 28pt")
        self.assertEqual(stats["changed"], 0)

    def test_T10_title_above_floor_untouched(self):
        prs = _deck_with_title("第 1 课时｜总论", 30.0)
        stats, details = ds.fix_font(prs, RULES)
        self.assertEqual(round(_title_run(prs).font.size.pt, 1), 30.0, "只抬不降")
        self.assertEqual(stats["changed"], 0)

    def test_T11_title_inherited_size_no_crash(self):
        prs = _deck_with_title("第 1 课时｜总论", None)
        stats, details = ds.fix_font(prs, RULES)
        self.assertIsNone(_title_run(prs).font.size)
        self.assertEqual(stats["changed"], 0)

    def test_T12_pages_filter_respected(self):
        prs = _deck_with_title("第 2 课时｜标题", 24.0)
        stats, details = ds.fix_font(prs, RULES, pages=[2])
        self.assertEqual(round(_title_run(prs).font.size.pt, 1), 24.0)
        self.assertEqual(stats["changed"], 0)


@unittest.skipUnless(PPTX_AVAILABLE, "python-pptx 不可用")
class TestFixFontJudgeParity(unittest.TestCase):
    """r1 Phase 5 评审发现的 3 处不等价：页脚档、空 run、字号继承解析链。"""

    FOOTER_TEXT = "动物疫病检验检疫技术 · 第 3 章  12"

    def _deck_with_footer(self, text, pt):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Pt(50), int(prs.slide_height * 0.95), Pt(600), Pt(20))
        run = box.text_frame.paragraphs[0].add_run()
        run.text = text
        run.font.size = Pt(pt)
        return prs

    def _all_runs(self, prs):
        return [r for s in prs.slides for sh in s.shapes
                if getattr(sh, "has_text_frame", False)
                for p in sh.text_frame.paragraphs for r in p.runs]

    def test_T13_footer_at_floor_not_raised(self):
        prs = self._deck_with_footer(self.FOOTER_TEXT, 8.0)
        stats, details = ds.fix_font(prs, RULES)
        self.assertEqual(round(self._all_runs(prs)[0].font.size.pt, 1), 8.0,
                         "合规页脚（8pt = footer_min_pt）不该被抬到正文下限 12pt")
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(details[0]["action"], "font_skipped_footer")
        self.assertFalse(details[0]["below_floor"])

    def test_T14_footer_below_floor_left_for_fix_note(self):
        prs = self._deck_with_footer(self.FOOTER_TEXT, 7.0)
        stats, details = ds.fix_font(prs, RULES)
        self.assertEqual(round(self._all_runs(prs)[0].font.size.pt, 1), 7.0,
                         "页脚归 ③' fix_note；fix_font 不得越权抬到正文下限")
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(stats["unresolved"], 1)
        self.assertEqual(details[0]["action"], "font_skipped_footer")
        self.assertTrue(details[0]["below_floor"])

    def test_T15_long_bottom_text_is_body(self):
        prs = self._deck_with_footer("课程名与章节说明，" * 6, 10.0)   # > footer_max_chars
        stats, details = ds.fix_font(prs, RULES)
        self.assertEqual(round(self._all_runs(prs)[0].font.size.pt, 1), 12.0)
        self.assertEqual(details[0]["action"], "font_raised")

    def test_T16_empty_run_not_raised(self):
        prs = _deck_with_runs([(BODY_TEXT, 10.0), ("", 10.0)])
        stats, details = ds.fix_font(prs, RULES)
        sizes = [round(r.font.size.pt, 1) for r in self._all_runs(prs)]
        self.assertEqual(sizes, [12.0, 10.0],
                         "空 run 裁判剔除（empty_runs_skipped），修复器同样不动")
        self.assertEqual(stats["changed"], 1)

    def test_T17_inherited_paragraph_size_raised(self):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Pt(50), Pt(50), Pt(600), Pt(100))
        para = box.text_frame.paragraphs[0]
        para.font.size = Pt(10.0)          # 段落 defRPr
        run = para.add_run()
        run.text = BODY_TEXT               # run 自身无 sz → 裁判按 defRPr 解析为 10pt
        stats, details = ds.fix_font(prs, RULES)
        self.assertEqual(round(run.font.size.pt, 1), 12.0)
        self.assertEqual(stats["changed"], 1)
        self.assertEqual(details[0]["action"], "font_raised")
        self.assertEqual(details[0]["from_pt"], 10.0)

    def test_T18_unresolvable_size_counted_unresolved(self):
        """整条解析链（含 r16 ⑥C 的形状 lstStyle / defaultTextStyle）都取不到字号。

        r16 ⑥C：解析链并入 defaultTextStyle 后，本用例的前提「整条链都取不到」**已过时**
        ——默认模板 dts lvl1=18pt ⇒ 裸 run 解析出 18pt（≥12pt 下限）⇒ 修复器静默放行。
        修正手法与 verify_deck t30 同款：**删掉 presentation.xml 的 defaultTextStyle**，
        制造真残余 ⇒ 修复器记 font_unresolved 且不写盘（哨兵语义保持不变）。
        """
        from pptx.oxml.ns import qn
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Pt(50), Pt(50), Pt(600), Pt(100))
        run = box.text_frame.paragraphs[0].add_run()
        run.text = BODY_TEXT               # 连扩展链都取不到字号（删 dts 后）
        dts = prs._element.find(qn("p:defaultTextStyle"))
        self.assertIsNotNone(dts, "默认模板应有 p:defaultTextStyle")
        prs._element.remove(dts)
        stats, details = ds.fix_font(prs, RULES)
        self.assertIsNone(run.font.size)
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(stats["unresolved"], 1)
        self.assertEqual(details[0]["action"], "font_unresolved")

    def test_T19_flagged_by_judge_equals_raised_by_fixer(self):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Pt(50), Pt(50), Pt(600), Pt(100))
        tf = box.text_frame
        rows = [(BODY_TEXT, 10.0), (LONG_CAPTION, 9.0), (SOURCE_NOTE_48, 9.0), ("", 10.0)]
        for i, (text, pt) in enumerate(rows):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            run = para.add_run()
            run.text = text
            run.font.size = Pt(pt)
        para = tf.add_paragraph()          # 继承字号：段落 defRPr=10pt、run 无 sz
        para.font.size = Pt(10.0)
        run = para.add_run()
        run.text = "继承字号正文"
        fbox = slide.shapes.add_textbox(Pt(50), int(prs.slide_height * 0.95), Pt(600), Pt(20))
        frun = fbox.text_frame.paragraphs[0].add_run()
        frun.text = self.FOOTER_TEXT
        frun.font.size = Pt(8.0)
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "parity.pptx")
            prs.save(path)
            rep = vd.verify(path, hours=3, caliber="single-ppt")
        flagged = {i["snippet"] for i in rep["issues"] if i["type"] == "字号过小"}
        stats, details = ds.fix_font(prs, RULES)
        raised = {d["text"][:30] for d in details
                  if d["action"] in ("font_raised", "font_raised_title")}
        self.assertEqual(flagged, raised, "裁判判红的 run 集合必须等于修复器抬升的 run 集合")
        self.assertEqual(flagged, {BODY_TEXT[:30], "继承字号正文"},
                         "图注/来源、空 run、页脚都不该出现在两边")



    def test_T20_autofit_shrunken_run_reported_unresolved_not_blind_raised(self):
        """r21：声明达标（≥下限）但 normAutofit 缩排 ⇒ 渲染过小。

        修复器**不得**盲目抬声明字号（抬了渲染依旧 ⇒ 假修复），
        也不得静默跳过（裁判判了它修不了 ⇒ 口径分叉）⇒ 记 font_autofit_shrunken
        进 unresolved（如实「修不了」）。
        """
        from pptx.oxml.ns import qn
        from lxml import etree
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Pt(50), Pt(50), Pt(600), Pt(100))
        box.text_frame.text = BODY_TEXT
        tx = box.text_frame._txBody
        lst = etree.SubElement(tx, qn("a:lstStyle"))
        tx.remove(lst)
        tx.insert(1, lst)
        d = etree.SubElement(etree.SubElement(lst, qn("a:lvl1pPr")), qn("a:defRPr"))
        d.set("sz", "1200")                       # 声明 12pt（≥12pt 下限）
        bodyPr = tx.find(qn("a:bodyPr"))
        na = etree.SubElement(bodyPr, qn("a:normAutofit"))
        na.set("fontScale", "50000")              # 渲染 6pt
        stats, details = ds.fix_font(prs, RULES)
        self.assertEqual(stats["changed"], 0, "不得盲目抬声明字号（假修复）")
        self.assertEqual(stats["unresolved"], 1, "必须如实计入 unresolved")
        self.assertEqual(details[0]["action"], "font_autofit_shrunken")




@unittest.skipUnless(PPTX_AVAILABLE, "python-pptx 不可用")
class TestAutofitSurgery(unittest.TestCase):
    """r30（屠明熙方向 C，用户 2026-12-31 批准）：normAutofit 缩排受害 run 的版式手术。

    判据单一数据源 = visual-rules.yaml#autofit（load_rules 读入 rules 键）：
      AU1 谓词命中（T20 同源）∧ growth≤上限 → 手术：normAutofit→noAutofit + 声明=档下限
          （声明下调是本通道唯一豁免，fix_font 只抬不降纪律不因此松动）
      AU2 growth 超限 → 拒手术（转 shrink_order 降密人工路径），normAutofit 与声明均不动
      AU3 surgery_enabled=false → fail-closed 全拒
      AU4 标题 run 不入（v1 scope 仅正文）
      AU5 页脚/图注 run 不入（与 fix_font 同源判定）
      AU6 谓词不命中（缩排后渲染仍达下限）→ 不动（mild 桶不美容）
      AU7 lnSpcReduction 逐形状记录（record 模式——禁静默丢）
    """

    RULES_AF = {"body_min_pt": 12.0, "note_min_pt": 9.0,
                "title_min_pt": 28.0, "footer_min_pt": 8.0,
                "footer_max_chars": 40,
                "autofit_surgery_enabled": True,
                "autofit_max_glyph_growth": 1.25}

    FOOTER_TEXT = "动物疫病检验检疫技术 · 第 3 章  12"

    def _autofit_body(self, sz_centipt, font_scale, ln_spc=None, text=None,
                      bottom=False):
        """普通正文文本框：声明 sz_centipt（百分之一磅）+ normAutofit@fontScale。"""
        from pptx.oxml.ns import qn
        from lxml import etree
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        y = int(prs.slide_height * 0.95) if bottom else Pt(50)
        box = slide.shapes.add_textbox(Pt(50), y, Pt(600), Pt(100))
        run = box.text_frame.paragraphs[0].add_run()
        run.text = text if text is not None else BODY_TEXT
        run.font.size = Pt(sz_centipt / 100.0)
        bodyPr = box.text_frame._txBody.find(qn("a:bodyPr"))
        na = etree.SubElement(bodyPr, qn("a:normAutofit"))
        na.set("fontScale", str(font_scale))
        if ln_spc is not None:
            na.set("lnSpcReduction", str(ln_spc))
        return prs, box, run

    def _norm_autofit(self, box):
        from pptx.oxml.ns import qn
        bodyPr = box.text_frame._txBody.find(qn("a:bodyPr"))
        return bodyPr.find(qn("a:normAutofit"))

    def test_AU1_predicate_hit_growth_ok_surgery(self):
        # 声明 18pt × scale 0.62 = 渲染 11.16 < 12 触发；growth = 12/11.16 ≈ 1.075 ≤ 1.25
        prs, box, run = self._autofit_body(1800, 62000)
        stats, details = ds.fix_autofit_shrunken(prs, self.RULES_AF)
        self.assertEqual(stats["changed"], 1)
        self.assertIsNone(self._norm_autofit(box), "normAutofit 必须被移除")
        from pptx.oxml.ns import qn
        self.assertIsNotNone(
            box.text_frame._txBody.find(qn("a:bodyPr")).find(qn("a:noAutofit")),
            "终态必须是 <a:noAutofit/>")
        self.assertEqual(round(run.font.size.pt, 1), 12.0,
                         "术后声明=档下限（18→12 是本通道唯一允许的声明下调）")
        d = details[0]
        self.assertEqual(d["action"], "autofit_unshrunken")
        self.assertEqual(d["from_declared_pt"], 18.0)
        self.assertEqual(d["render_pt"], 11.2)          # round(18*0.62, 1)
        self.assertAlmostEqual(d["growth"], 1.075, places=3)

    def test_AU2_growth_over_limit_denied(self):
        # 声明 12pt × scale 0.50 = 渲染 6pt；growth = 12/6 = 2.0 > 1.25 ⇒ 拒手术
        prs, box, run = self._autofit_body(1200, 50000)
        stats, details = ds.fix_autofit_shrunken(prs, self.RULES_AF)
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(stats["denied"], 1)
        self.assertIsNotNone(self._norm_autofit(box), "拒手术时 normAutofit 必须原样保留")
        self.assertEqual(round(run.font.size.pt, 1), 12.0, "拒手术时声明字号不动")
        self.assertEqual(details[0]["action"], "autofit_shrink_denied")
        self.assertEqual(details[0]["growth"], 2.0)

    def test_AU3_surgery_disabled_fail_closed(self):
        prs, box, run = self._autofit_body(1800, 62000)
        rules = dict(self.RULES_AF, autofit_surgery_enabled=False)
        stats, details = ds.fix_autofit_shrunken(prs, rules)
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(stats["denied"], 1)
        self.assertIsNotNone(self._norm_autofit(box))
        self.assertEqual(details[0]["action"], "autofit_surgery_disabled")

    def test_AU4_title_run_out_of_scope(self):
        from pptx.oxml.ns import qn
        from lxml import etree
        prs = _deck_with_title("禽流感防控要点", 30.0)
        title = prs.slides[0].shapes.title
        bodyPr = title.text_frame._txBody.find(qn("a:bodyPr"))
        na = etree.SubElement(bodyPr, qn("a:normAutofit"))
        na.set("fontScale", "50000")               # 30×0.5=15 <28 若入 scope 会触发
        stats, details = ds.fix_autofit_shrunken(prs, self.RULES_AF)
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(stats["skipped_scope"], 1, "标题不入 v1 手术范围")
        self.assertIsNotNone(self._norm_autofit(title))

    def test_AU5_footer_and_note_out_of_scope(self):
        # 页脚：声明 14pt × 0.6 = 8.4 <12 谓词命中，但页脚归 fix_note 管辖（底部位才判页脚）
        prs_f, box_f, _ = self._autofit_body(1400, 60000, text=self.FOOTER_TEXT,
                                             bottom=True)
        stats, details = ds.fix_autofit_shrunken(prs_f, self.RULES_AF)
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(stats["skipped_scope"], 1)
        self.assertEqual(details[0]["action"], "autofit_skipped_scope")
        # 图注：同参数、图注文本
        prs_n, box_n, _ = self._autofit_body(1400, 60000, text=LONG_CAPTION)
        stats, details = ds.fix_autofit_shrunken(prs_n, self.RULES_AF)
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(stats["skipped_scope"], 1)

    def test_AU6_predicate_miss_no_cosmetic_surgery(self):
        # 声明 14pt × 0.90 = 12.6 ≥ 12 ⇒ 谓词不命中（mild 桶不美容）
        prs, box, run = self._autofit_body(1400, 90000)
        stats, details = ds.fix_autofit_shrunken(prs, self.RULES_AF)
        self.assertEqual(stats["changed"], 0)
        self.assertEqual(details, [], "谓词不命中不得有任何动作")
        self.assertIsNotNone(self._norm_autofit(box), "normAutofit 原样保留")

    def test_AU7_ln_spc_reduction_recorded(self):
        prs, box, run = self._autofit_body(1800, 62000, ln_spc=10000)
        stats, details = ds.fix_autofit_shrunken(prs, self.RULES_AF)
        self.assertEqual(stats["changed"], 1)
        self.assertEqual(details[0].get("ln_spc_reduction"), 10000,
                         "lnSpcReduction 必须逐形状记录（record 模式，禁静默丢）")

    def test_AU8_dispatch_wired(self):
        self.assertIn("autofit", ds.FIX_KINDS)
        self.assertIs(ds.FIXERS["autofit"], ds.fix_autofit_shrunken)




@unittest.skipUnless(PPTX_AVAILABLE, "python-pptx 不可用")
class TestBackupSafety(unittest.TestCase):
    """r2 P0（A1/M-01）：备份名秒级 + 拒绝覆盖——同分钟两次 apply 不再冲掉改前态。"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.deck = os.path.join(self._td.name, "sample.pptx")
        _deck_with_runs([(BODY_TEXT, 10.0)]).save(self.deck)

    def tearDown(self):
        self._td.cleanup()

    def test_T20_backup_created_seconds_and_identical(self):
        p = ds.make_backup(self.deck)
        self.assertIsNotNone(p)
        self.assertRegex(os.path.basename(p), r"_\d{8}_\d{6}\.pptx$",
                         "备份名须含秒级时间戳（YYYYMMDD_HHMMSS）")
        with open(p, "rb") as f1, open(self.deck, "rb") as f2:
            self.assertEqual(f1.read(), f2.read(), "备份内容须与改前逐字节一致")

    def test_T21_refuse_overwrite_existing_backup(self):
        with unittest.mock.patch.object(ds.time, "strftime", return_value="20261226_101010"):
            p1 = ds.make_backup(self.deck)
            self.assertIsNotNone(p1)
            with open(p1, "wb") as f:
                f.write(b"SENTINEL-BEFORE-STATE")
            p2 = ds.make_backup(self.deck)
            self.assertIsNone(p2, "同名备份已存在 ⇒ 拒绝覆盖（返回 None），不得静默冲掉改前态")
            with open(p1, "rb") as f:
                self.assertEqual(f.read(), b"SENTINEL-BEFORE-STATE")

    def test_T28_backup_creation_is_exclusive(self):
        """r7 评审 S3-04：备份创建走 O_EXCL 独占——存在性检查与写入不再有竞态窗口。

        旧实现 check-then-act（exists → copy2）非原子：同秒并发两进程双双通过
        检查后后者静默覆盖前者。新实现 os.open(O_CREAT|O_EXCL) 占位，撞名即拒。
        """
        with unittest.mock.patch.object(ds.time, "strftime",
                                        return_value="20261226_101011"):
            with unittest.mock.patch.object(
                    ds.os, "open",
                    side_effect=FileExistsError(13, "File exists")):
                p = ds.make_backup(self.deck)
        self.assertIsNone(p, "O_EXCL 撞名（并发窗口）⇒ 必须返回 None，不得覆盖")

    def test_T28b_open_flags_locked_exclusive(self):
        """r9 评审（TEST-F2）：锁定 O_CREAT|O_EXCL 调用参数——把 make_backup 退化
        成 exists 预检 + O_CREAT（独占创建被移除、S3-04 竞态复活）的改动必须让
        本例红。T28 只锁失败契约，锁不住参数退化（变异实测）。"""
        seen = {}
        real_open = ds.os.open

        def _spy(path, flags, *a, **kw):
            seen["flags"] = flags
            return real_open(path, flags, *a, **kw)

        with unittest.mock.patch.object(ds.os, "open", side_effect=_spy):
            p = ds.make_backup(self.deck)
        self.assertIsNotNone(p)
        self.assertTrue(seen["flags"] & os.O_EXCL,
                        "必须以 O_EXCL 独占创建（TEST-F2 参数锁定）")
        self.assertTrue(seen["flags"] & os.O_CREAT, "必须以 O_CREAT 创建占位")

    def test_T31_copy2_failure_cleans_placeholder(self):
        """r9 评审（BKP-F2）：copy2 失败 ⇒ 返回 None（不抛）+ 清理 O_EXCL 占位——
        0 字节假备份残留会让同秒重试被误判撞名（且撞名文案谎称「已备份过」）。"""
        with unittest.mock.patch.object(
                ds.shutil, "copy2",
                side_effect=OSError(28, "simulated disk full")):
            p = ds.make_backup(self.deck)
        self.assertIsNone(p, "copy2 失败 ⇒ 返回 None（备份未成功），不得上抛")
        leftovers = [f for f in os.listdir(self._td.name) if "_备份_" in f]
        self.assertEqual(leftovers, [], "占位文件必须清理（0 字节假备份不得残留）")

    def test_T32_single_collision_writes_report_with_md5(self):
        """r9 评审（BKP-F3）：单件路径撞名三件套（error/md5/hint）+ report 落盘——
        与批量路径（MESO-05）同防线，重跑后可机判「文件未被冲掉」。"""
        with unittest.mock.patch.object(ds.time, "strftime",
                                        return_value="20261226_101012"):
            ds.make_backup(self.deck)   # 预置同名秒级备份 → 制造撞名
        report_path = os.path.join(self._td.name, "rep32.json")
        argv = ["deck_surgery", "--deck", self.deck, "--fix", "superscript",
                "--apply", "--report", report_path]
        with unittest.mock.patch.object(sys, "argv", argv):
            with unittest.mock.patch.object(ds.time, "strftime",
                                            return_value="20261226_101012"):
                rc = ds.main()
        self.assertEqual(rc, 2, "撞名 ⇒ rc=2 拒绝施工")
        self.assertTrue(os.path.exists(report_path), "单件撞名也必须落盘 report")
        rep = json.load(open(report_path))
        self.assertEqual(rep.get("error"), "backup_name_collision_refused")
        self.assertIn("md5", rep, "撞名时必须留当前态 md5（机判文件未被冲掉）")
        self.assertTrue(rep.get("hint"), "撞名报告必须带处置 hint")

    def test_T33_apply_saves_atomically_via_replace(self):
        """r10 评审闭环（BKP-F4）：单件 apply 写盘走「临时文件 + os.replace 原子
        替换」——原地 prs.save 直写有中断损坏窗口（写一半挂掉原件即损）与 deck
        级并发窗口（跨秒并发 --apply 后写者覆盖前写者）。锁定 os.replace 调用。"""
        seen = []
        real_replace = ds.os.replace

        def _spy(src, dst):
            seen.append((src, dst))
            return real_replace(src, dst)

        report_path = os.path.join(self._td.name, "rep33.json")
        argv = ["deck_surgery", "--deck", self.deck, "--fix", "superscript",
                "--apply", "--report", report_path]
        with unittest.mock.patch.object(sys, "argv", argv):
            with unittest.mock.patch.object(ds.os, "replace", side_effect=_spy):
                rc = ds.main()
        self.assertEqual(rc, 0)
        self.assertTrue(
            any(dst == self.deck for _, dst in seen),
            "apply 写盘必须经 os.replace 原子替换到 deck（BKP-F4；原地直写=RED）")
        self.assertEqual(
            [f for f in os.listdir(self._td.name) if ".tmp" in f], [],
            "原子写盘的临时文件不得残留")

    def test_T23_apply_report_records_backup_sha256(self):
        report_path = os.path.join(self._td.name, "rep.json")
        argv = ["deck_surgery", "--deck", self.deck, "--fix", "superscript",
                "--apply", "--report", report_path]
        with unittest.mock.patch.object(sys, "argv", argv):
            rc = ds.main()
        self.assertEqual(rc, 0)
        rep = json.load(open(report_path))
        self.assertTrue(rep["apply"])
        self.assertIsNotNone(rep.get("backup_sha256"), "报告必须记录改前备份的 sha256（假溯源防线）")
        self.assertTrue(os.path.exists(os.path.join(self._td.name, os.path.basename(rep["backup"]))))

    def test_T27_apply_report_records_sha256_after(self):
        """r4 评审 MICRO-R2-03：报告须含改后 sha256，与 backup_sha256 同算法可互证。"""
        report_path = os.path.join(self._td.name, "rep27.json")
        argv = ["deck_surgery", "--deck", self.deck, "--fix", "superscript",
                "--apply", "--report", report_path]
        with unittest.mock.patch.object(sys, "argv", argv):
            rc = ds.main()
        self.assertEqual(rc, 0)
        rep = json.load(open(report_path))
        self.assertIsNotNone(rep.get("sha256_after"), "报告须记录改后 sha256")
        self.assertEqual(rep["sha256_after"], ds._sha256(self.deck),
                         "sha256_after 必须等于实际改后文件指纹（可机器复核）")
        self.assertNotEqual(rep["sha256_after"], rep.get("backup_sha256"),
                            "apply 确实改了文件 ⇒ 改后指纹 ≠ 改前备份指纹")


@unittest.skipUnless(PPTX_AVAILABLE, "python-pptx 不可用")
class TestNoteKeywordsConfigured(unittest.TestCase):
    """r2 P0（A2）：关键词表外置 visual-rules.yaml#font.note_keywords，裁判与修复器同源。"""

    def test_N1_keywords_loaded_from_yaml(self):
        import yaml
        cfg = yaml.safe_load(open(HERE.parent / "config" / "visual-rules.yaml", encoding="utf-8"))
        expected = tuple(str(k) for k in cfg["font"]["note_keywords"])
        self.assertEqual(tuple(vd.NOTE_KEYWORDS), expected,
                         "裁判关键词表必须来自 yaml（外置单一数据源），不得硬编码")

    def _cand(self, text):
        return vd._is_note_candidate(text)

    def test_N2_new_license_keys(self):
        for t in ("CC BY 4.0", "DOI: 10.1038/x", "PMID: 1234567",
                  "许可：CC BY 4.0", "出处：《禽病学》p.88", "source: WHO weekly"):
            with self.subTest(text=t):
                self.assertTrue(self._cand(t), f"合规许可/来源行被漏判为正文：{t}")

    def test_N3_case_insensitive_and_old_keys(self):
        for t in ("SOURCE: WHO", "来源：WHO 周报", "图注：H9N2", "PMId 12345"):
            with self.subTest(text=t):
                self.assertTrue(self._cand(t), f"大小写不敏感匹配失败：{t}")

    def test_N4_body_without_keyword_stays_body(self):
        self.assertFalse(self._cand(BODY_TEXT),
                         "纯正文（无任何来源关键词）不得被降级为图注")

    def test_N5_length_gate_unchanged(self):
        long_doi = "DOI 说明：" + "正文长句。" * 20      # >80 且含 DOI
        self.assertFalse(self._cand(long_doi), ">80 字含关键词仍按正文判定（长度门不变）")


@unittest.skipUnless(PPTX_AVAILABLE, "python-pptx 不可用")
class TestFixNoteJudgeParity(unittest.TestCase):
    """r2（MICRO-03）：fix_note 弃旧正则，note/footer 两档均与裁判同源。"""

    def _run_fix(self, items, footer_items=()):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        for i, (text, pt) in enumerate(items):
            box = slide.shapes.add_textbox(Pt(50), Pt(60 + i * 40), Pt(600), Pt(30))
            run = box.text_frame.paragraphs[0].add_run()
            run.text = text
            run.font.size = Pt(pt)
        for text, pt in footer_items:
            box = slide.shapes.add_textbox(Pt(50), int(prs.slide_height * 0.95), Pt(600), Pt(20))
            run = box.text_frame.paragraphs[0].add_run()
            run.text = text
            run.font.size = Pt(pt)
        stats, details = ds.fix_note(prs, RULES)
        sizes = [round(r.font.size.pt, 1) for s in prs.slides for sh in s.shapes
                 if getattr(sh, "has_text_frame", False)
                 for p in sh.text_frame.paragraphs for r in p.runs]
        return stats, details, sizes

    def test_F1_new_license_key_raised_to_note_floor(self):
        stats, details, sizes = self._run_fix([("CC BY 4.0", 8.0)])
        self.assertEqual(sizes, [9.0], "裁判判为图注的 CC BY 行须由 fix_note 接手抬到 note_min_pt")
        self.assertEqual(details[0]["action"], "note_raised")
        self.assertEqual(details[0]["kind"], "note")

    def test_F2_position_footer_raised_to_footer_floor(self):
        stats, details, sizes = self._run_fix([], footer_items=[("第 3 页", 7.0)])
        self.assertEqual(sizes, [8.0], "底部页码框须按位置+长度判定抬到 footer_min_pt")
        self.assertEqual(details[0]["kind"], "footer")

    def test_F3_body_untouched(self):
        stats, details, sizes = self._run_fix([(BODY_TEXT, 10.0)])
        self.assertEqual(sizes, [10.0], "正文 run 不归 fix_note 管")
        self.assertEqual(stats["changed"], 0)

    def test_F4_font_note_handoff_closed(self):
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Pt(50), Pt(60), Pt(600), Pt(30))
        run = box.text_frame.paragraphs[0].add_run()
        run.text = "DOI: 10.1038/example"
        run.font.size = Pt(8.0)
        fstats, fdetails = ds.fix_font(prs, RULES)
        self.assertEqual(fdetails[0]["action"], "font_skipped_note",
                         "fix_font 跳过并声明归 note_min_pt 管")
        nstats, ndetails = ds.fix_note(prs, RULES)
        self.assertEqual(ndetails[0]["action"], "note_raised",
                         "被跳过的图注 run 必须被 fix_note 接手（交接不得断裂）")

    def test_F5_inherited_size_via_resolution_chain(self):
        """r2 评审 MICRO-R2-01：sz=None 的图注 run 须走裁判继承解析链，不得静默跳过。"""
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Pt(50), Pt(60), Pt(600), Pt(30))
        para = box.text_frame.paragraphs[0]
        para.font.size = Pt(8.0)                 # 段落 defRPr（裁判解析链第 2 级）
        run = para.add_run()
        run.text = "DOI: 10.1038/example"        # run 自身无 sz
        self.assertIsNone(run.font.size)
        stats, details = ds.fix_note(prs, RULES)
        self.assertEqual(round(run.font.size.pt, 1), 9.0,
                         "继承 8pt 的图注 run 须解析后抬到 note_min_pt（旧实现 sz=None 直接跳过）")
        self.assertEqual(stats["changed"], 1)
        self.assertEqual(details[0]["action"], "note_raised")


@unittest.skipUnless(PPTX_AVAILABLE, "python-pptx 不可用")
class TestBatchSurgeryDeck(unittest.TestCase):
    """r4 评审 MESO-05 + MICRO-R2-03：批量版面外科（surgery_deck.py）此前零测试覆盖。"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.base = self._td.name
        deck = os.path.join(self.base, "sample.pptx")
        _deck_with_runs([(BODY_TEXT, 10.0)]).save(deck)
        self.listfile = os.path.join(self.base, "decks.txt")
        with open(self.listfile, "w", encoding="utf-8") as f:
            f.write("sample.pptx\n")

    def tearDown(self):
        self._td.cleanup()

    def _run_main(self, extra_argv=()):
        import surgery_deck as sd
        report_path = os.path.join(self.base, "rep.json")
        argv = ["surgery_deck", "--base", self.base, "--decks", self.listfile,
                "--report", report_path, *extra_argv]
        with unittest.mock.patch.object(sys, "argv", argv):
            rc = sd.main()
        rep = json.load(open(report_path))
        return rc, rep

    def test_T24_batch_report_records_backup_sha256(self):
        """T24：批量成功路径报告须含 backup_sha256（=改前备份实际指纹）。"""
        rc, rep = self._run_main()
        self.assertEqual(rc, 0)
        d = rep["decks"]["sample.pptx"]
        self.assertIsNotNone(d.get("backup"))
        self.assertEqual(d.get("backup_sha256"),
                         ds._sha256(os.path.join(self.base, d["backup"])),
                         "backup_sha256 必须等于备份文件实际 sha256（假溯源防线贯穿批量路径）")
        # r6 评审 S3-01：改后 sha256 须与 backup_sha256 同算法可互证
        self.assertEqual(d.get("sha256"), ds._sha256(os.path.join(self.base, "sample.pptx")),
                         "批量报告须记录改后 sha256（与 backup_sha256 互证「备份≠改后件」）")
        self.assertNotEqual(d.get("sha256"), d.get("backup_sha256"),
                            "批量修改生效 ⇒ 改后指纹 ≠ 改前备份指纹")

    def test_T25_collision_report_has_evidence_and_hint(self):
        """T25（MESO-05）：撞名跳过须留三件套——error + 当前态 md5（未被冲的机判证据）+ 处置 hint。"""
        import surgery_deck as sd
        with unittest.mock.patch.object(sd, "make_backup", return_value=None):
            rc, rep = self._run_main()
        self.assertEqual(rc, 1, "撞名失败须计失败 ⇒ rc=1")
        d = rep["decks"]["sample.pptx"]
        self.assertEqual(d.get("error"), "backup_name_collision_refused")
        self.assertIn("md5", d, "撞名时必须留当前态 md5——重跑后可机判「文件未被冲掉」")
        self.assertTrue(d.get("hint"), "撞名报告必须带处置 hint（如何解除撞名）")

    def test_T26_missing_file_counted_as_failure(self):
        """T26：清单含不存在文件 ⇒ 报 error 且 rc=1（失败不静默）。"""
        with open(self.listfile, "w", encoding="utf-8") as f:
            f.write("sample.pptx\nno_such.pptx\n")
        rc, rep = self._run_main()
        self.assertEqual(rc, 1)
        self.assertEqual(rep["decks"]["no_such.pptx"].get("error"), "文件不存在")

    def test_T30_backup_error_counted_as_failure(self):
        """r9 评审（BKP-F1）：备份阶段异常（EACCES/ENOSPC/OneDrive 锁）不得击穿
        整批——make_backup 只捕 FileExistsError，其余 OSError 会从批量循环的
        try（只包 surgery_deck()）外漏出 ⇒ main 抛异常、已处理课件的报告不落盘。
        与 S3-02 同口径：计入 failed、rc=1、report 照常落盘。"""
        import surgery_deck as sd
        with unittest.mock.patch.object(
                sd, "make_backup",
                side_effect=OSError(28, "simulated disk full")):
            rc, rep = self._run_main()
        self.assertEqual(rc, 1, "备份失败计 failed ⇒ rc=1")
        d = rep["decks"]["sample.pptx"]
        self.assertIn("备份失败", d.get("error", ""),
                      "备份异常须留 error 记录（不静默、不击穿整批）")

    def test_T34_batch_apply_saves_atomically(self):
        """r10 评审闭环（BKP-F4）：批量路径写盘同样走原子替换（与单件 T33 同源
        帮助函数），临时文件不得残留。"""
        seen = []
        real_replace = ds.os.replace

        def _spy(src, dst):
            seen.append(dst)
            return real_replace(src, dst)

        with unittest.mock.patch.object(ds.os, "replace", side_effect=_spy):
            rc, rep = self._run_main()
        self.assertEqual(rc, 0)
        self.assertIn(os.path.join(self.base, "sample.pptx"), seen,
                      "批量写盘必须经 os.replace 原子替换（BKP-F4）")
        self.assertEqual(
            [f for f in os.listdir(self.base) if ".tmp" in f], [],
            "批量原子写盘的临时文件不得残留")

    def test_T29_overlapping_boxes_trigger_relocation(self):
        """T29（S3-06）：两重叠文本框 ⇒ overlap_moved（P1 卡位迁移分支首覆盖，
        此前批量夹具只有单文本框页，len(texts)>=2 守卫内的迁移逻辑零覆盖）。"""
        deck = os.path.join(self.base, "sample.pptx")
        _deck_with_two_overlapping_boxes().save(deck)
        rc, rep = self._run_main()
        self.assertEqual(rc, 0)
        d = rep["decks"]["sample.pptx"]
        self.assertGreaterEqual(d.get("moved", 0), 1,
                                "完全重叠的两框必须触发卡位迁移")
        moved_items = [x for x in d.get("details", [])
                       if x.get("type") == "overlap_moved"]
        self.assertTrue(moved_items,
                        "details 须留 overlap_moved 记录（含 quality 与 mover 片段）")
        self.assertGreaterEqual(moved_items[0].get("ratio", 0), 0.15,
                                "记录的重叠比须超阈值（证明走的是 P1 迁移而非他途）")


if __name__ == "__main__":
    unittest.main(verbosity=1)
