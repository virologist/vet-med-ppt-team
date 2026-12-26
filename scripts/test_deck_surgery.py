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

import os
import sys
import tempfile
import unittest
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
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Pt(50), Pt(50), Pt(600), Pt(100))
        run = box.text_frame.paragraphs[0].add_run()
        run.text = BODY_TEXT               # 整条解析链都取不到字号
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


if __name__ == "__main__":
    unittest.main(verbosity=1)
