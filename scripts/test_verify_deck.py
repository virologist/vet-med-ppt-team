#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_verify_deck.py — verify_deck.py 回归测试（v3.16.0 批次「口径与机器校验」）

T1  默认口径 = yaml page_caliber_default（"course"）；非法值不静默生效
T2  24 页 fixture：course 报「课时不达标」/ single-ppt 不报（证明开关真的接线，不是摆设）
T3  不加 caliber 与显式 course 结果逐字一致（历史复验不受影响）
T4  主框 180 字 → 「主框密度超标」计入 P1 且不在 P0；全页 <400 → 「文字墙」不触发
T5  主框 140 字 → 不报（同时反证标题/图注/页脚被正确排除）
T6  body_frame_chars 排除规则逐条验证（含"页脚区位但 >20 字不得排除"的反边界）
T7  red 的每个键都能在 severity 里找到（防新增问题类型静默掉出分级）
T8  未知问题类型不落 P0（改为不落任何级、进 P3 明示队列）
T9  rubric 建议级：默认关闭产 0 条；打开后出条目且**不影响 p0/p1/p2 与 issues**
T10 _FALLBACK 已同步双口径新键（与 ensure_settings 第 19 项互为双保险）

风格：unittest + tempfile 自造 fixture（与既有 scripts/test_*.py 一致），禁依赖网络与真实课件。
用法：
    python3 scripts/test_verify_deck.py
    python3 -m pytest scripts/test_verify_deck.py -q
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

RULES_YAML = HERE.parent / "config" / "visual-rules.yaml"

try:
    import verify_deck as vd          # 与 verify_deck.py 同目录
    PPTX_AVAILABLE = True
except ImportError:                   # python-pptx 缺失时 import 会 SystemExit
    PPTX_AVAILABLE = False

from pptx import Presentation          # noqa: E402
from pptx.util import Inches, Pt       # noqa: E402

BODY_TEXT = ("病原经呼吸道侵入后在法氏囊内复制，导致淋巴滤泡坏死与出血，"
             "临床可见精神沉郁与白色水样下痢，剖检见胸腺与法氏囊点状出血，"
             "确诊需结合琼脂扩散试验与RT-PCR结果，防控以疫苗免疫与生物安全并重。")


def _page(prs, title, body, note=True):
    """建一页：标题占位符 + 正文占位符（单段落，避免 \\n 计入字数）。"""
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.placeholders[0].text_frame.text = title
    tf = s.placeholders[1].text_frame
    tf.text = body
    for p in tf.paragraphs:
        for r in p.runs:
            r.font.size = Pt(18)      # 高于 12pt 字号红线
    if note:
        s.notes_slide.notes_text_frame.text = "讲稿要点：先结论，再机制，最后判读要点。"
    return s


def _make_deck(tmp, n_pages, toc=True, quiz=True):
    """n_pages 页合规小课件（含目录页/题页）。"""
    prs = Presentation()
    extra = 0
    if toc:
        _page(prs, "目录", "一 病原与流行病学\n二 临床症状\n三 剖检病变\n四 防控要点")
    for i in range(max(0, n_pages - int(toc) - int(quiz))):
        extra += 1
        _page(prs, f"知识点{extra}", BODY_TEXT[:40] + f"（要点{extra}）")
    if quiz:
        _page(prs, "思考题", "Q1：如何区分新城疫与禽流感的剖检差异？")
    assert len(prs.slides) == n_pages, (len(prs.slides), n_pages)
    p = os.path.join(tmp, f"deck{n_pages}.pptx")
    prs.save(p)
    return p


def _make_body_deck(tmp, n_chars, name):
    """含一页主框 n_chars 字 + 来源框 + 页脚框的课件（共 3 页）。"""
    prs = Presentation()
    _page(prs, "目录", "一 病原\n二 症状\n三 诊断\n四 防控")
    _page(prs, "思考题", "Q1：本病的示病性病变是什么？")
    body = (BODY_TEXT * 10)[:n_chars]
    assert len(body) == n_chars, (len(body), n_chars)
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.placeholders[0].text_frame.text = "主框密度测试页"
    tf = s.placeholders[1].text_frame
    tf.text = body
    for p in tf.paragraphs:
        for r in p.runs:
            r.font.size = Pt(18)
    s.placeholders[1].height = Inches(4.0)     # 腾出不重叠空位给来源框
    tb = s.shapes.add_textbox(Inches(0.7), Inches(6.1), Inches(8.0), Inches(0.4))
    tb.text_frame.text = "来源：WOAH《陆生动物卫生法典》2023，PMCID PMC1234567"
    # 页脚区：top=7.05in ≥ 0.92×页高(7.5in)=6.9in，且文本 7 字 ≤20 → 应被排除
    ft = s.shapes.add_textbox(Inches(0.7), Inches(7.05), Inches(2.0), Inches(0.4))
    ft.text_frame.text = "12 / 23"
    s.notes_slide.notes_text_frame.text = "讲稿：先结论后机制。"
    p = os.path.join(tmp, name)
    prs.save(p)
    return p


def _make_rubric_deck(tmp):
    """前 3 页同版式 + 第 4 页标题外移 1.5in；全篇无图 → 触发连续纯文字。"""
    prs = Presentation()
    _page(prs, "目录", "一 病原\n二 症状\n三 诊断")
    _page(prs, "知识点一", BODY_TEXT[:40])
    s = _page(prs, "知识点二", BODY_TEXT[:40])
    s.placeholders[0].left = s.placeholders[0].left + Inches(1.5)
    _page(prs, "思考题", "Q1：简述本病防控要点。")
    p = os.path.join(tmp, "deck_rubric.pptx")
    prs.save(p)
    return p


def _set_shape_lststyle(shape, sz_cp, level=1):
    """给形状 txBody 挂/改 a:lstStyle 的 lvlNpPr/defRPr@sz（百磅分之 pt）。
    位置约束：a:lstStyle 必须在 a:bodyPr 之后、a:p 之前（t29 setUp 同款手法）。"""
    from lxml import etree
    from pptx.oxml.ns import qn
    tx = shape.text_frame._txBody
    lst = tx.find(qn("a:lstStyle"))
    if lst is None:
        lst = etree.SubElement(tx, qn("a:lstStyle"))
        tx.remove(lst)
        tx.insert(1, lst)
    for e in lst.findall(qn("a:lvl%dpPr" % level)):
        lst.remove(e)
    ppr = etree.Element(qn("a:lvl%dpPr" % level))
    d = etree.SubElement(ppr, qn("a:defRPr"))
    d.set("sz", str(sz_cp))
    # OOXML 要求 a:lvlNpPr 按级**升序**排列 ⇒ 按 level 插入到正确位置（对抗审查：
    # 先插 lvl2 再插 lvl1 会产出乱序 XML，XML 良构但违反 schema 序）。
    pos = len(lst)
    for i, child in enumerate(lst):
        tag = child.tag.split("}")[-1]
        if tag.startswith("lvl") and tag[3:].isdigit() and int(tag[3:]) > level:
            pos = i
            break
    lst.insert(pos, ppr)


def _set_dts(prs, sz_cp, level=1):
    """改 presentation.xml p:defaultTextStyle（python-pptx 默认模板自带，lvl1=18pt）
    的 lvlNpPr/defRPr@sz——只改属性不插节点。"""
    from lxml import etree
    from pptx.oxml.ns import qn
    dts = prs._element.find(qn("p:defaultTextStyle"))
    assert dts is not None, "默认模板应有 p:defaultTextStyle"
    ppr = dts.find(qn("a:lvl%dpPr" % level))
    if ppr is None:
        ppr = etree.SubElement(dts, qn("a:lvl%dpPr" % level))
    d = ppr.find(qn("a:defRPr"))
    if d is None:
        d = etree.SubElement(ppr, qn("a:defRPr"))
    d.set("sz", str(sz_cp))


@unittest.skipUnless(PPTX_AVAILABLE, "需要 python-pptx")
class TestCaliber(unittest.TestCase):
    """F1：页数双口径。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.deck = _make_deck(self.tmp.name, 24)

    def tearDown(self):
        self.tmp.cleanup()

    def test_t1_default_caliber_is_course(self):
        # 默认口径恒为 course：与 v3.16.0 之前同一张表，历史复验结论不得变
        self.assertEqual(vd._resolve_caliber(None), "course")
        self.assertEqual(vd._resolve_caliber("course"), "course")
        self.assertEqual(vd._resolve_caliber("single-ppt"), "single-ppt")
        self.assertEqual(vd._resolve_caliber("乱写的值"), "course")   # 非法值不静默生效
        self.assertEqual(vd.THRESHOLD["page_caliber_default"], "course")

    def test_t2_24_pages_opposite_results(self):
        a = vd.verify(self.deck, hours=2, caliber="course")
        b = vd.verify(self.deck, hours=2, caliber="single-ppt")
        types_a = [i["type"] for i in a["issues"]]
        types_b = [i["type"] for i in b["issues"]]
        self.assertIn("课时不达标", types_a, "24 页 ∉ 36-52 —— course 口径必须报")
        self.assertNotIn("课时不达标", types_b, "24 页 ∈ 22-32 —— single-ppt 口径不得报")
        self.assertEqual(a["stats"]["page_range"], [36, 52])
        self.assertEqual(b["stats"]["page_range"], [22, 32])
        self.assertEqual(a["stats"]["caliber"], "course")
        self.assertEqual(b["stats"]["caliber"], "single-ppt")

    def test_t3_default_equals_course(self):
        d = vd.verify(self.deck, hours=2)                      # 不显式给 caliber
        c = vd.verify(self.deck, hours=2, caliber="course")
        self.assertEqual(json.dumps(d["issues"], ensure_ascii=False, sort_keys=True),
                         json.dumps(c["issues"], ensure_ascii=False, sort_keys=True))
        self.assertEqual(d["stats"]["caliber"], "course")
        self.assertEqual(d["red"], c["red"])
        self.assertEqual(d["gate"], c["gate"])
        # 默认口径下 课时不达标 的 detail 字符串不得携带口径标签（与 v3.16.0 之前逐字一致）
        detail = [i["detail"] for i in d["issues"] if i["type"] == "课时不达标"][0]
        self.assertNotIn("［", detail, "默认口径不得在 detail 里追加口径标签")
        self.assertEqual(detail, f"可见24页，{d['stats']['hours']}课时标准(36-52页)")


    def test_t11_missing_tier_warns_and_is_not_pass(self):
        """口径 B 无 1.5 档：不得静默判通过，但也不许伪造 P0。"""
        r = vd.verify(self.deck, hours=1.5, caliber="single-ppt")
        self.assertTrue(r["stats"]["hours_standard_missing"])
        self.assertFalse(r["stats"]["hours_ok"], "缺档时 hours_ok 必须为 False（未判定≠达标）")
        self.assertIn("single-ppt", r["stats"]["hours_missing_detail"])
        self.assertIn("1.5", r["stats"]["hours_missing_detail"])
        self.assertEqual(r["gate"]["p3"], 1, "缺档必须进 P3 明示队列")
        self.assertNotIn("课时不达标", [i["type"] for i in r["issues"]],
                         "缺档不得伪造「课时不达标」这条 P0")
        self.assertEqual(r["gate"]["p0"], 0)
        # JSON 必须能看出未判定
        dumped = json.dumps(r, ensure_ascii=False)
        self.assertIn("hours_standard_missing", dumped)
        self.assertIn("未执行", dumped)

    def test_t12_course_1_5_unchanged(self):
        """course 口径有 1.5 档 → 与 v3.16.0 之前一致：24 页 ∉ 35-50 → 真 P0。"""
        r = vd.verify(self.deck, hours=1.5, caliber="course")
        self.assertFalse(r["stats"]["hours_standard_missing"])
        self.assertEqual(r["stats"]["page_range"], [35, 50])
        self.assertFalse(r["stats"]["hours_ok"])
        self.assertEqual(r["gate"]["p0"], 1)
        detail = [i["detail"] for i in r["issues"] if i["type"] == "课时不达标"][0]
        self.assertEqual(detail, f"可见24页，{r['stats']['hours']}课时标准(35-50页)")

    def test_t13_empty_table_warns(self):
        """yaml 结构异常导致整表为空 → 比缺档更严重，同样不许静默。"""
        saved = vd.THRESHOLD["hours_page_range_single_ppt"]
        try:
            vd.THRESHOLD["hours_page_range_single_ppt"] = {}
            r = vd.verify(self.deck, hours=2, caliber="single-ppt")
            self.assertTrue(r["stats"]["hours_standard_missing"])
            self.assertIn("为空", r["stats"]["hours_missing_detail"])
            self.assertFalse(r["stats"]["hours_ok"])
            self.assertEqual(r["gate"]["p3"], 1)
        finally:
            vd.THRESHOLD["hours_page_range_single_ppt"] = saved

    def test_t14_cli_missing_tier_prints_warning(self):
        """CLI 层：stderr 必须有告警，stdout 结论必须带限定语（否则会被读成通过）。"""
        import subprocess
        p = subprocess.run(
            [sys.executable, str(HERE / "verify_deck.py"), self.deck,
             "--hours", "1.5", "--caliber", "single-ppt"],
            capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, "缺档不阻断写回")
        self.assertIn("未定义 1.5 课时的页数标准", p.stderr)
        self.assertIn("课时匹配【未执行】", p.stdout)
        self.assertIn("本次结论不含课时判定", p.stdout)
        self.assertIn("⚠未判定", p.stdout)


@unittest.skipUnless(PPTX_AVAILABLE, "需要 python-pptx")
class TestBodyDensity(unittest.TestCase):
    """F4：单页主框字数落地为机器判据。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d180 = _make_body_deck(self.tmp.name, 180, "d180.pptx")
        self.d140 = _make_body_deck(self.tmp.name, 140, "d140.pptx")

    def tearDown(self):
        self.tmp.cleanup()

    def test_t4_180_chars_reported_as_p1(self):
        r = vd.verify(self.d180, hours=1, caliber="single-ppt")
        self.assertEqual(r["red"]["主框密度超标"], 1)
        self.assertEqual(r["stats"]["max_body_chars_seen"], 180)
        self.assertEqual(r["red"]["文字墙"], 0, "全页应 <400 字，不得误触发文字墙")
        self.assertIn("主框密度超标", [i["type"] for i in r["issues"]])
        self.assertEqual(vd._TYPE_LEVEL.get("主框密度超标"), "P1")
        self.assertEqual(vd._count_by_level({"主框密度超标": 1}), (0, 1),
                         "主框密度必须进 P1，不得被算成 P0")

    def test_t5_140_chars_not_reported(self):
        r = vd.verify(self.d140, hours=1, caliber="single-ppt")
        self.assertEqual(r["red"]["主框密度超标"], 0)
        self.assertEqual(r["stats"]["max_body_chars_seen"], 140,
                         "若来源46字/页脚7字未被排除则为 193，排除规则即失效")
        self.assertNotIn("主框密度超标", [i["type"] for i in r["issues"]])

    def test_t6_exclusion_rules(self):
        h = int(7.5 * vd.EMU_PER_INCH)          # 页高 7.5in → 页脚阈值 6.9in
        footer_top = int(7.05 * vd.EMU_PER_INCH)
        adapters = [
            {"has_tf": True, "text": "标题占位符", "is_title_ph": True, "rect": None},
            {"has_tf": True, "text": "来源：WOAH 2023", "is_title_ph": False, "rect": None},
            {"has_tf": True, "text": "12 / 23", "is_title_ph": False,
             "rect": (0, footer_top, 100, 100)},
            {"has_tf": True, "text": "这是真正要学生读的主框正文", "is_title_ph": False,
             "rect": (0, int(2 * vd.EMU_PER_INCH), 100, 100)},
            {"has_tf": True, "text": "", "is_title_ph": False, "rect": None},
        ]
        chars, frames = vd.body_frame_chars(adapters, h)
        self.assertEqual(chars, len("这是真正要学生读的主框正文"))
        self.assertEqual(frames, 1, "只应有 1 个框计入主框")

        # 反边界①：同样在页脚区位置，但 >20 字 → 不得按页脚排除（防"位置命中即排除"）
        long_footer = {"has_tf": True, "text": "本页补充说明：" + "延长" * 12,
                       "is_title_ph": False, "rect": (0, footer_top, 100, 100)}
        _, frames2 = vd.body_frame_chars([long_footer], h)
        self.assertEqual(frames2, 1, "页脚区但超 20 字 → 必须计入主框")

        # 反边界②：同样短文本，但不在页脚区 → 不得按页脚排除
        short_mid = {"has_tf": True, "text": "小结要点", "is_title_ph": False,
                     "rect": (0, int(3 * vd.EMU_PER_INCH), 100, 100)}
        _, frames3 = vd.body_frame_chars([short_mid], h)
        self.assertEqual(frames3, 1, "页中部短文本 → 必须计入主框")


@unittest.skipUnless(PPTX_AVAILABLE, "需要 python-pptx")
class TestSeverityWiring(unittest.TestCase):
    """分级接线：red 键必须有归宿；未知类型不得默认 P0。"""

    def test_t7_every_red_key_in_severity(self):
        tr = tempfile.TemporaryDirectory()
        try:
            deck = _make_deck(tr.name, 24)
            r = vd.verify(deck, hours=2)
            for k in r["red"]:
                self.assertIn(k.split("(")[0], vd._TYPE_LEVEL,
                              f"red 键 {k} 未在 severity 登记 → 会静默掉出分级统计")
            self.assertEqual(r["stats"]["unknown_red_keys"], [])
        finally:
            tr.cleanup()

    def test_t8_unknown_type_not_p0(self):
        unknown = []
        self.assertEqual(vd._count_by_level({"根本没登记的类型": 5}, unknown), (0, 0))
        self.assertEqual(unknown, ["根本没登记的类型"])
        # 已登记类型仍按既有级别计（不得因这次改动被弱化）
        self.assertEqual(vd._count_by_level({"课时不达标": 1, "文字墙": 2, "缺备注": 3}),
                         (1, 2))


@unittest.skipUnless(PPTX_AVAILABLE, "需要 python-pptx")
class TestRubricChecks(unittest.TestCase):
    """M5：V1/V5 落地为建议级，默认关闭、不计门禁。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.deck = _make_rubric_deck(self.tmp.name)
        self._saved = {k: dict(v) for k, v in vd.THRESHOLD["checks"].items()}

    def tearDown(self):
        vd.THRESHOLD["checks"] = {k: dict(v) for k, v in self._saved.items()}
        self.tmp.cleanup()

    def test_t9_default_off(self):
        r = vd.verify(self.deck, hours=1, caliber="single-ppt")
        self.assertIn("rubric", r)
        self.assertEqual(r["rubric"], [], "默认关闭时不得产出任何条目")
        self.assertEqual(r["gate"]["rubric_count"], 0)
        self.assertNotIn("title_position_consistency", [i["type"] for i in r["issues"]])
        self.assertNotIn("image_area_ratio", [i["type"] for i in r["issues"]])

    def test_t9b_enabled_shows_entries_and_changes_no_gate(self):
        before = vd.verify(self.deck, hours=1, caliber="single-ppt")
        vd.THRESHOLD["checks"]["title_position_consistency"]["enabled"] = True
        vd.THRESHOLD["checks"]["image_area_ratio"]["enabled"] = True
        after = vd.verify(self.deck, hours=1, caliber="single-ppt")

        ids = {e["check_id"] for e in after["rubric"]}
        self.assertIn("title_position_consistency", ids)
        self.assertIn("image_area_ratio", ids)
        for e in after["rubric"]:
            self.assertIn("slide", e)
            self.assertIn("detail", e)
        # 每条 rubric 必须能进 JSON 报告（验收项 3 的硬要求：可被序列化、可被读出）
        self.assertEqual(json.loads(json.dumps(after["rubric"], ensure_ascii=False)),
                         after["rubric"])
        # 建议级不得影响任何门禁计数
        self.assertEqual(before["gate"]["p0"], after["gate"]["p0"])
        self.assertEqual(before["gate"]["p1"], after["gate"]["p1"])
        self.assertEqual(before["gate"]["p2_block"], after["gate"]["p2_block"])
        self.assertEqual(before["issues"], after["issues"])

    def test_t9c_title_position_units(self):
        rows = [(1, (0, 0, 100000)), (2, (0, 0, 100000)), (3, (0, 0, 100000)),
                (4, (int(1.5 * vd.EMU_PER_INCH), 0, 100000))]
        out = vd._rubric_title_position(rows, {"enabled": True, "tolerance_in": 0.25})
        self.assertEqual([e["slide"] for e in out], [4], "只有偏离众数的那页出条目")
        self.assertEqual(vd._rubric_title_position(rows, {"enabled": False,
                                                          "tolerance_in": 0.25}), [])
        self.assertEqual(vd._rubric_title_position([(1, (0, 0, 1))],
                                                   {"enabled": True}), [],
                         "样本不足 2 页时众数无意义 → 不产条目（防逻辑性假阳性）")

    def test_t9d_image_area_units(self):
        # 连续纯文字：上限 3 → 第 4、5 页才报警
        rows = [(i, 0.0, False) for i in range(1, 6)]
        out = vd._rubric_image_area(rows, {"enabled": True, "min": 0.20, "max": 0.50,
                                           "max_consecutive_textonly": 3})
        self.assertEqual([e["slide"] for e in out], [4, 5])
        # 占比越界：10% < 20% 下限 → 报；30% 在区间内 → 不报；60% > 50% 上限 → 报
        rows2 = [(1, 0.10, True), (2, 0.30, True), (3, 0.60, True)]
        out2 = vd._rubric_image_area(rows2, {"enabled": True, "min": 0.20, "max": 0.50,
                                             "max_consecutive_textonly": 3})
        self.assertEqual([e["slide"] for e in out2], [1, 3])
        self.assertEqual(vd._rubric_image_area(rows2, {"enabled": False}), [])


class TestFallbackSync(unittest.TestCase):
    """T10：_FALLBACK 必须同步 v3.16.0 新键（与 ensure_settings 第 19 项互证）。"""

    def test_t10_fallback_has_new_keys(self):
        fb = vd._FALLBACK
        self.assertEqual(fb["page_caliber_default"], "course")
        self.assertEqual(fb["max_body_chars_per_slide"], 150)
        self.assertEqual(fb["hours_page_range_single_ppt"],
                         {1: (12, 18), 2: (22, 32), 3: (32, 45), 4: (42, 58)})
        self.assertIn("主框密度超标", fb["severity"]["P1"])
        self.assertFalse(fb["checks"]["title_position_consistency"]["enabled"])
        self.assertFalse(fb["checks"]["image_area_ratio"]["enabled"])
        self.assertEqual(fb["checks"]["title_position_consistency"]["tolerance_in"], 0.25)

    def test_t10b_yaml_sections_exist(self):
        import yaml
        rules = yaml.safe_load(open(RULES_YAML, encoding="utf-8"))
        self.assertEqual(list(rules["hours_page_range_single_ppt"].keys()),
                         [1, 2, 3, 4])
        self.assertEqual(rules["page_caliber_default"], "course")
        self.assertIn("主框密度超标", rules["severity"]["P1"])
        self.assertFalse(rules["checks"]["title_position_consistency"]["enabled"])


class TestChartLayoutW1(unittest.TestCase):
    """v3.23.1 W1：chart.unimplemented 三项中两项落地（轴标注字号 / 图例存在性）。

    背景：v3.22.0 G2 只实现"图区面积比"；轴字号 / 图例 / 表格布局登记为残留。
    本轮实证判据可确定性解析（chartSpace XML 内 catAx/valAx 段的 a:defRPr sz
    与 c:legend/legendPos、c:ser 计数），落地两项；table_layout 仍不实现。
    全部建议级（不登记 severity ⇒ 不阻断），缺省键 = 不判（向后兼容）。
    """

    BAD = ("<c:chartSpace><c:chart><c:plotArea>"
           "<c:barChart><c:ser/><c:ser/></c:barChart>"
           "<c:catAx><c:txPr><a:p><a:pPr><a:defRPr sz=\"900\"/></a:pPr></a:p></c:txPr></c:catAx>"
           "<c:valAx></c:valAx></c:plotArea></c:chart></c:chartSpace>")
    GOOD = ("<c:chartSpace><c:chart><c:plotArea>"
            "<c:barChart><c:ser/><c:ser/></c:barChart>"
            "<c:catAx><c:txPr><a:p><a:pPr><a:defRPr sz=\"1300\"/></a:pPr></a:p></c:txPr></c:catAx>"
            "<c:valAx><c:txPr><a:p><a:pPr><a:defRPr sz=\"1400\"/></a:pPr></a:p></c:txPr></c:valAx>"
            "</c:plotArea><c:legend><c:legendPos val=\"b\"/></c:legend></c:chart></c:chartSpace>")

    @staticmethod
    def _mk(cxml):
        class C:
            _chartSpace = type("CS", (), {"xml": cxml})
        class SH:
            has_chart = True
            shape_type = "CHART"
            width = 4000000
            height = 3000000
            name = "图表"
            chart = C()
        class S:
            shapes = [SH()]
        return S()

    RULES = {"enabled": True, "area_ratio": {"min": 0.15, "max": 0.60},
             "axis_label_min_pt": 12.0, "legend_required": True}

    def test_axis_label_below_min_is_flagged(self):
        out = vd.check_chart_layout(self._mk(self.BAD), 3, self.RULES, 10 ** 8)
        types = [o["type"] for o in out]
        self.assertIn("图表轴标注字号过小", types)

    def test_multi_series_without_legend_is_flagged(self):
        out = vd.check_chart_layout(self._mk(self.BAD), 3, self.RULES, 10 ** 8)
        types = [o["type"] for o in out]
        self.assertIn("图表缺图例", types)

    def test_compliant_chart_not_flagged(self):
        out = vd.check_chart_layout(self._mk(self.GOOD), 4, self.RULES, 10 ** 8)
        types = [o["type"] for o in out]
        self.assertNotIn("图表轴标注字号过小", types)
        self.assertNotIn("图表缺图例", types)

    def test_absent_keys_means_no_judgement(self):
        """缺省键 = 不判（向后兼容：旧配置文件不含这两个键时行为不变）。"""
        rules = {"enabled": True, "area_ratio": {"min": 0.15, "max": 0.60}}
        out = vd.check_chart_layout(self._mk(self.BAD), 5, rules, 10 ** 8)
        types = [o["type"] for o in out]
        self.assertNotIn("图表轴标注字号过小", types)
        self.assertNotIn("图表缺图例", types)

    def test_self_closing_ser_counted(self):
        """ser 计数须兼容自闭合 <c:ser/>（第三轮盘点实测踩过：<c:ser> 计数为 0 的漏检）。"""
        import re
        self.assertEqual(len(re.findall(r"<c:ser(?=[\s/>])[^>]*>", "<c:ser/><c:ser/>")), 2)
        self.assertEqual(len(re.findall(r"<c:ser(?=[\s/>])[^>]*>", "<c:serX>")), 0)


class TestKeyDataSourceC5(unittest.TestCase):
    """v3.24.0：C5「关键数据注明来源」判据护栏。

    背景：`.learnings/FEATURE_REQUESTS.md` 的 [缺口] C5 条目——长期「暂无机器实现」。
    本版落地，判据三层收敛（指标语境 → 量值 → 来源邻近）。
    ⚠ **护栏重点在假阳性**：本包铁律「假阳性必须为零，否则门禁会被绕过」。
    实测基线（4 份真实动医课件）：
      · 全页 1071 个数字 → 仅 7 个段落命中指标语境（收敛比约 1/150）
      · 裸 4 位数字会把指标数字本身误当年份（宽判 2/14 vs 紧判 0/14）⇒ 已收紧
    """

    CFG = {"enabled": True, "scope": "paragraph_then_page"}

    def _run(self, rows):
        return vd._rubric_key_data_source(rows, self.CFG)

    def test_disabled_produces_nothing(self):
        """关闭时不产出任何条目（默认关闭 ⇒ 旧行为不变）。"""
        rows = [(1, "死亡率可达90%～100%")]
        out = vd._rubric_key_data_source(rows, {"enabled": False})
        self.assertEqual(out, [])

    def test_metric_without_source_is_flagged(self):
        """关键指标 + 量值 + 无来源 ⇒ 判红。"""
        rows = [(31, "发病后急剧死亡，死亡率可达90%～100%。")]
        out = self._run(rows)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["check_id"], "key_data_source")
        self.assertEqual(out[0]["slide"], 31)

    def test_non_metric_numbers_not_flagged(self):
        """非指标语境的数字（25日龄 / 3天 / 2023年）⇒ **不判**（防假阳性）。"""
        rows = [
            (1, "25日龄白羽肉鸡"),
            (2, "病程3天"),
            (3, "2023年新版指南"),
            (4, "共12页"),
        ]
        self.assertEqual(self._run(rows), [])

    def test_strain_id_not_treated_as_measure(self):
        """株型编号（H5N1 / H7N9）**不算量值** ⇒ 不判（它们不需要来源）。"""
        rows = [(5, "由H5N1亚型引起，H7N9亦可感染")]
        self.assertEqual(self._run(rows), [])

    def test_source_marker_in_paragraph_suppresses(self):
        """同段落有来源标记 ⇒ 不判。"""
        rows = [(7, "死亡率可达90%（来源：农业农村部，2023年）")]
        self.assertEqual(self._run(rows), [])

    def test_source_marker_on_page_suppresses(self):
        """同页另一形状有来源标记 ⇒ 不判（页级回退作用域）。"""
        rows = [
            (9, "死亡率可达90%"),
            (9, "来源：WHO, 2022年"),
        ]
        self.assertEqual(self._run(rows), [])

    def test_bare_four_digit_number_is_not_a_year(self):
        """裸 4 位数字**不**算年份（实测假阳性源：宽判 2/14 → 紧判 0/14）。

        取证口径：宽判（裸 `\\d{4}`）会把段落里的指标数字本身误当年份 ⇒ 假阳性。
        本例段落含真实量值（90%），但「2024」裸数字**不构成来源标记**
        ⇒ 仍应判红（证明年份未被误认）。
        """
        rows = [(11, "日龄越小发病率、死亡率越高，死亡率可达90%，2024")]
        out = self._run(rows)
        self.assertEqual(len(out), 1)
        # 反向对照：把「2024」换成「2024年」⇒ 应被认作来源标记 ⇒ 不判红
        rows_ok = [(11, "日龄越小发病率、死亡率越高，死亡率可达90%，2024年")]
        self.assertEqual(self._run(rows_ok), [])

    def test_one_entry_per_page(self):
        """同页多个未标源段落 ⇒ 只出一条（防刷屏）。"""
        rows = [
            (20, "死亡率可达90%"),
            (20, "保护率仅50%"),
            (20, "感染率30%"),
        ]
        out = self._run(rows)
        self.assertEqual(len(out), 1)

    def test_measure_display_excludes_strain_numbers(self):
        """展示的量值不应混入株型编号（H5N1 里的 5）。"""
        rows = [(31, "H5N1引起，发病后死亡率可达90%～100%。")]
        out = self._run(rows)
        self.assertEqual(len(out), 1)
        self.assertIn("90%", out[0]["detail"])
        self.assertNotIn("（5、", out[0]["detail"])


@unittest.skipUnless(PPTX_AVAILABLE, "需要 python-pptx")
class TestTitleVisibility(unittest.TestCase):
    """r13（用户裁定①A）：标题字号违规只报告不阻断——终端必须可见，gate 计数不变。"""

    def setUp(self):
        import shutil
        self.tmp = tempfile.TemporaryDirectory()
        self.clean = _make_deck(self.tmp.name, 20)      # 20 页合规课件（course 口径 1 课时 18-28 页）
        self.small = os.path.join(self.tmp.name, "deck20_smalltitle.pptx")
        shutil.copy(self.clean, self.small)
        prs = Presentation(self.small)
        for p in prs.slides[1].placeholders[0].text_frame.paragraphs:
            for r in p.runs:
                r.font.size = Pt(24)                    # < title_min_pt=28
        prs.save(self.small)

    def tearDown(self):
        self.tmp.cleanup()

    def _cli(self, deck):
        import subprocess
        return subprocess.run(
            [sys.executable, str(HERE / "verify_deck.py"), deck, "--hours", "1"],
            capture_output=True, text=True)

    def test_t20_small_title_visible_in_cli_report(self):
        p = self._cli(self.small)
        self.assertEqual(p.returncode, 0, "标题违规不阻断：20 页合规课件仍应通过")
        self.assertIn("标题字号过小", p.stdout, "终端报告必须让标题违规可见")
        line = [ln for ln in p.stdout.splitlines() if "标题字号过小" in ln]
        self.assertEqual(len(line), 1)
        self.assertTrue(line[0].rstrip().endswith("1"), line[0])

    def test_t21_small_title_does_not_enter_gate(self):
        r = vd.verify(self.small, hours=1)
        self.assertEqual(r["stats"].get("small_title"), 1)
        self.assertNotIn("字号过小(标题)", r["red"])
        self.assertEqual(r["gate"]["p0"], 0)
        self.assertEqual(r["gate"]["p1"], 0)
        self.assertIn("（标题）", " ".join(i["detail"] for i in r["issues"]))

    def test_t22_clean_deck_prints_no_title_line(self):
        p = self._cli(self.clean)
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("标题字号过小", p.stdout, "无违规时不刷噪声行")


@unittest.skipUnless(PPTX_AVAILABLE, "需要 python-pptx")
class TestAudienceReadability(unittest.TestCase):
    """r13（用户裁定③D）：受众可读性只报告不改判定——schema 机器可读字号 + stats + 终端一行。"""

    def setUp(self):
        import shutil
        self.tmp = tempfile.TemporaryDirectory()
        self.clean = _make_deck(self.tmp.name, 20)
        self.small = os.path.join(self.tmp.name, "deck20_body16.pptx")
        shutil.copy(self.clean, self.small)
        prs = Presentation(self.small)
        for p in prs.slides[1].placeholders[1].text_frame.paragraphs:
            for r in p.runs:
                r.font.size = Pt(16)                    # 12pt 安全下限之上、默认层 18pt 之下
        prs.save(self.small)

    def tearDown(self):
        self.tmp.cleanup()

    def _cli(self, deck, *extra):
        import subprocess
        return subprocess.run(
            [sys.executable, str(HERE / "verify_deck.py"), deck, "--hours", "1", *extra],
            capture_output=True, text=True)

    def test_t23_default_audience_stat_reports_without_touching_gate(self):
        r = vd.verify(self.small, hours=1)
        st = r["stats"]["audience_readability"]
        self.assertTrue(st["available"])
        self.assertEqual(st["audience"], "zhiye_benke_benke")
        self.assertEqual(st["body_floor_pt"], 18.0)
        self.assertEqual(st["below_floor_runs"], 1)
        self.assertEqual(st["below_floor_slides"], 1)
        self.assertEqual(st["unresolved_run_level"], 0)
        self.assertFalse(st["counts_as_gate"])
        self.assertFalse(st["fallback"])
        self.assertEqual(r["red"]["字号过小(正文)"], 0, "16pt 高于 12pt 安全下限，不得进 red")
        self.assertEqual(r["gate"]["p0"], 0)
        self.assertEqual(r["gate"]["p1"], 0)

    def test_t24_explicit_audience_changes_floor_only(self):
        r = vd.verify(self.small, hours=1, audience="dazhuan")
        st = r["stats"]["audience_readability"]
        self.assertEqual(st["audience"], "dazhuan")
        self.assertEqual(st["body_floor_pt"], 20.0)
        self.assertEqual(st["below_floor_slides"], 20, "18pt 正文全部低于大专 20pt 下限")
        self.assertGreaterEqual(st["below_floor_runs"], 20)
        self.assertEqual(r["gate"]["p0"], 0, "只报告：受众下限不进门禁计数")
        r14 = vd.verify(self.small, hours=1, audience="yanjiusheng")
        self.assertEqual(r14["stats"]["audience_readability"]["body_floor_pt"], 14.0)
        self.assertEqual(r14["stats"]["audience_readability"]["below_floor_runs"], 0)

    def test_t25_unknown_audience_falls_back_to_default_with_disclosure(self):
        r = vd.verify(self.small, hours=1, audience="不存在的层")
        st = r["stats"]["audience_readability"]
        self.assertTrue(st["fallback"])
        self.assertEqual(st["requested"], "不存在的层")
        self.assertEqual(st["audience"], "zhiye_benke_benke")

    def test_t26_cli_prints_readability_line_and_still_passes(self):
        p = self._cli(self.small, "--audience", "dazhuan")
        self.assertEqual(p.returncode, 0, "只报告：受众可读性不阻断")
        line = [ln for ln in p.stdout.splitlines() if "受众可读性" in ln]
        self.assertEqual(len(line), 1, p.stdout[-600:])
        self.assertIn("大专", line[0])
        self.assertIn("20pt", line[0])
        self.assertIn("20 页", line[0])

    def test_t27_clean_deck_prints_no_readability_line(self):
        p = self._cli(self.clean)
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("受众可读性", p.stdout, "默认层 18pt 下无违规时不刷噪声行")
        r = vd.verify(self.clean, hours=1)
        self.assertEqual(r["stats"]["audience_readability"]["below_floor_runs"], 0)

    def test_t28_schema_carries_machine_readable_body_floor(self):
        import yaml
        with open(HERE.parent / "references" / "audience-profile-schema.yaml", encoding="utf-8") as f:
            sc = yaml.safe_load(f)
        got = {a["id"]: (a.get("font") or {}).get("body_min_pt") for a in sc["audiences"]}
        self.assertEqual(got, {"dazhuan": 20, "jiceng_yixian": 20,
                               "zhiye_benke_benke": 18, "yanjiusheng": 14},
                         "四层正文字号下限须与 course-profile-defaults.md §4.3 一致")


@unittest.skipUnless(PPTX_AVAILABLE, "需要 python-pptx")
class TestUnknownResolvableStat(unittest.TestCase):
    """r16（用户裁定⑥C 并入后重述）：unknown_font_resolvable 从「r13 只读统计」
    退化为**残余指标**——衡量连完整扩展链（形状 lstStyle→版式→母版→defaultTextStyle）
    都解析不了的 run。r13 时代本类断言的「探针可解析但判定不动」口径已随 ⑥C 并入翻转。"""

    def setUp(self):
        from lxml import etree
        from pptx.oxml.ns import qn
        import shutil
        self.tmp = tempfile.TemporaryDirectory()
        self.deck = _make_deck(self.tmp.name, 20)
        # 干净对照副本须先拷出：_make_deck 同参同路径，再调一次会覆盖已改的 self.deck
        self.clean = os.path.join(self.tmp.name, "clean20.pptx")
        shutil.copyfile(self.deck, self.clean)
        prs = Presentation(self.deck)
        s = prs.slides[1]
        s.placeholders[1].height = Inches(2.0)          # 腾出下方空位，避免与文本框重叠
        tb = s.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
        tb.text_frame.text = "继承默认文本样式的说明文字"      # 无显式字号、非占位符
        tb2 = s.shapes.add_textbox(Inches(1), Inches(5.5), Inches(6), Inches(0.8))
        tb2.text_frame.text = "形状自带 lstStyle 的说明文字"
        tx = tb2.text_frame._txBody
        lst = etree.SubElement(tx, qn("a:lstStyle"))
        tx.remove(lst)
        tx.insert(1, lst)                                 # bodyPr 之后、a:p 之前
        d = etree.SubElement(etree.SubElement(lst, qn("a:lvl1pPr")), qn("a:defRPr"))
        d.set("sz", "2200")
        prs.save(self.deck)

    def tearDown(self):
        self.tmp.cleanup()

    def _cli(self, deck):
        import subprocess
        return subprocess.run(
            [sys.executable, str(HERE / "verify_deck.py"), deck, "--hours", "1"],
            capture_output=True, text=True)

    def test_t29_extension_chain_resolved_and_judged_after_merge(self):
        """r16（⑥C）本夹具两 run 并入后走判定链：tb→defaultTextStyle(18pt)、
        tb2→形状 lstStyle(22pt)，均 ≥12pt ⇒ 合规、unknown_font 清零；探针统计（残余口径）同为 0。"""
        r = vd.verify(self.deck, hours=1)
        st = r["stats"]["unknown_font_resolvable"]
        self.assertEqual(st["unresolved_runs"], 0, "扩展链并入后，本夹具两个 run 都应解析")
        self.assertEqual(st["run_level_unresolved"], 0)
        self.assertEqual(st["fallback_unprobed"], 0)
        self.assertEqual((st["by_default_text_style"], st["by_shape_lst_style"],
                          st["still_unknown"]), (0, 0, 0))
        self.assertFalse(st["counts_as_gate"])
        self.assertEqual(st["sizes"], {}, "残余口径：可解析的 run 不进 sizes")
        self.assertEqual(r["stats"]["unknown_font"], 0, "可解析 run 零残留")
        # 精确值哨兵（对抗审查：重写 t29 时丢了「解析值是多少」的钉子）——
        # 18.0/22.0 来自 defaultTextStyle lvl1 与形状 lstStyle lvl1 的**原值**，
        # 百磅分之 pt → pt 换算错一位（如按 1000 除）会立刻被此断言抓住。
        _prs = Presentation(self.deck)
        _s = _prs.slides[1]
        _sizes = []
        for _sh in _s.shapes:
            if not _sh.has_text_frame:
                continue
            for _para in _sh.text_frame.paragraphs:
                for _run in _para.runs:
                    if not (_run.text or "").strip():
                        continue
                    _pt = vd._resolve_run_sz(_para, _run, _sh, _s)
                    if _pt is not None:
                        _sizes.append(round(_pt, 1))
        self.assertIn(18.0, _sizes, "defaultTextStyle lvl1=18pt 的换算哨兵")
        self.assertIn(22.0, _sizes, "形状 lstStyle lvl1=22pt 的换算哨兵")
        self.assertEqual(r["red"]["字号过小(正文)"], 0, "18pt/22pt 均高于 12pt 红线")
        self.assertEqual(r["gate"]["p0"], 0)
        self.assertEqual(r["gate"]["p1"], 0)

    def test_t29b_audience_and_probe_stats_use_distinct_keys(self):
        """对抗审查 A6：两个 stats 不得出现同名不同义的键。

        audience_readability 的未解析数**只含 run 级**（已剔除空 run），
        unknown_font_resolvable 的未解析数**含兜底路径**（口径含空 run）⇒
        同名会让读者把两个数当同一个口径。
        """
        r = vd.verify(self.deck, hours=1)
        aud = r["stats"]["audience_readability"]
        unk = r["stats"]["unknown_font_resolvable"]
        self.assertIn("unresolved_run_level", aud)
        self.assertNotIn("unresolved_runs", aud)
        self.assertIn("unresolved_runs", unk)
        self.assertEqual(aud["unresolved_run_level"], unk["run_level_unresolved"])

    def test_t30_residual_unresolvable_reports_in_cli(self):
        """残余口径：删掉 presentation.xml 的 defaultTextStyle，裸文本框 run 连扩展链
        也解析不了 ⇒ 仍计 unknown_font（P3），CLI 打印**残余行**（r13 的「可解析」行
        随 ⑥C 并入退场——探针与判定链共用同一实现，不再可能给出不同答案）。"""
        p = os.path.join(self.tmp.name, "residual.pptx")
        import shutil as _sh
        _sh.copyfile(self.clean, p)
        prs = Presentation(p)
        s = prs.slides[1]
        s.placeholders[1].height = Inches(2.0)
        tb = s.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
        tb.text_frame.text = "删掉全局默认后无法解析的说明文字"
        from pptx.oxml.ns import qn as _qn
        dts = prs._element.find(_qn("p:defaultTextStyle"))
        self.assertIsNotNone(dts)
        prs._element.remove(dts)
        prs.save(p)
        r = vd.verify(p, hours=1)
        self.assertEqual(r["stats"]["unknown_font"], 1)
        st = r["stats"]["unknown_font_resolvable"]
        self.assertEqual(st["unresolved_runs"], 1)
        self.assertEqual(st["still_unknown"], 1, "扩展链也解析不了 ⇒ 残留")
        proc = self._cli(p)
        self.assertEqual(proc.returncode, 0, proc.stdout[-500:] + proc.stderr[-300:])
        line = [ln for ln in proc.stdout.splitlines() if "仍无法解析" in ln]
        self.assertEqual(len(line), 1, proc.stdout[-800:])
        self.assertNotIn("可由", proc.stdout, "r13 的「可解析」行已随 ⑥C 退场")

    def test_t31_clean_deck_has_zero_probe_and_no_line(self):
        r = vd.verify(self.clean, hours=1)
        st = r["stats"]["unknown_font_resolvable"]
        self.assertEqual((st["unresolved_runs"], st["by_shape_lst_style"],
                          st["by_default_text_style"], st["still_unknown"]), (0, 0, 0, 0))
        self.assertEqual(st["sizes"], {})
        p = self._cli(self.clean)
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("可由", p.stdout)
        self.assertNotIn("仍无法解析", p.stdout)


class TestExtensionChainMerged(unittest.TestCase):
    """r16（用户裁定⑥C）：扩展链并入判定链。

    此前（⑥B 只读统计时代）形状 lstStyle / presentation defaultTextStyle 解析出的字号
    **不参与判定**——「未知不判」把真实渲染过小的文本放行＝假绿（r13 前置门：477 份实测
    2 份共 153 条真实 P0 被放行）。并入后按解析字号判定。
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_t32_shape_lststyle_size_is_judged(t32self):
        """形状 lstStyle 10pt < 12pt 正文红线 ⇒ 判 P0（此前判「未知」不判错＝假绿）。"""
        p = _make_deck(t32self.tmp.name, 20)
        prs = Presentation(p)
        s = prs.slides[1]
        s.placeholders[1].height = Inches(2.0)
        tb = s.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
        tb.text_frame.text = "形状级样式的极小正文"
        _set_shape_lststyle(tb, 1000)
        prs.save(p)
        r = vd.verify(p, hours=1)
        t32self.assertEqual(r["red"]["字号过小(正文)"], 1)
        t32self.assertEqual(r["gate"]["p0"], 1)
        t32self.assertEqual(r["stats"]["unknown_font"], 0, "可解析 run 不得再计 unknown")

    def test_t33_default_text_style_size_is_judged(t33self):
        """presentation defaultTextStyle 9pt 下的裸文本框 run ⇒ 解析 9pt 判 P0。"""
        p = _make_deck(t33self.tmp.name, 20)
        prs = Presentation(p)
        from pptx.oxml.ns import qn as _qn
        from lxml import etree as _et
        dts = prs._element.find(_qn("p:defaultTextStyle"))
        t33self.assertIsNotNone(dts)
        ppr = dts.find(_qn("a:lvl1pPr"))
        if ppr is None:
            ppr = _et.SubElement(dts, _qn("a:lvl1pPr"))
        d = ppr.find(_qn("a:defRPr"))
        if d is None:
            d = _et.SubElement(ppr, _qn("a:defRPr"))
        d.set("sz", "900")
        s = prs.slides[1]
        s.placeholders[1].height = Inches(2.0)
        tb = s.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
        tb.text_frame.text = "全局默认样式的极小正文"
        prs.save(p)
        r = vd.verify(p, hours=1)
        t33self.assertEqual(r["red"]["字号过小(正文)"], 1)
        t33self.assertEqual(r["gate"]["p0"], 1)
        t33self.assertEqual(r["stats"]["unknown_font"], 0)

    def test_t34_shape_lststyle_beats_default_text_style(t34self):
        """链序守卫：形状 lstStyle(20pt) 必须压过 defaultTextStyle(9pt 陷阱)。"""
        p = _make_deck(t34self.tmp.name, 20)
        prs = Presentation(p)
        from pptx.oxml.ns import qn as _qn
        from lxml import etree as _et
        dts = prs._element.find(_qn("p:defaultTextStyle"))
        ppr = dts.find(_qn("a:lvl1pPr"))
        d = ppr.find(_qn("a:defRPr"))
        d.set("sz", "900")
        s = prs.slides[1]
        s.placeholders[1].height = Inches(2.0)
        tb = s.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
        tb.text_frame.text = "形状样式优先于全局默认"
        _set_shape_lststyle(tb, 2000)
        prs.save(p)
        r = vd.verify(p, hours=1)
        t34self.assertEqual(r["red"]["字号过小(正文)"], 0, "形状级 20pt 被 dts 9pt 污染 ⇒ 链序错误")
        t34self.assertEqual(r["stats"]["unknown_font"], 0)

    def test_t35_placeholder_uses_master_before_dts(t35self):
        """链序守卫：占位符裸 run 必须先走版式/母版（≥12pt），绝不直接掉进 dts 9pt 陷阱
        （r13 前置门 +149 的场景族：无 type 占位符 + otherStyle 无 sz。修复不是跳过 dts，
        而是保证占位符先吃满版式/母版层级——该 deck 的 +149 是**真实渲染 10pt**，
        OOXML 继承链的答案就是 defaultTextStyle；本守卫只钉「先版式/母版后 dts」的顺序）。"""
        p = _make_deck(t35self.tmp.name, 20)
        prs = Presentation(p)
        from pptx.oxml.ns import qn as _qn
        from lxml import etree as _et
        dts = prs._element.find(_qn("p:defaultTextStyle"))
        ppr = dts.find(_qn("a:lvl1pPr"))
        d = ppr.find(_qn("a:defRPr"))
        d.set("sz", "900")
        s = prs.slides[1]
        tf = s.placeholders[1].text_frame
        for para in tf.paragraphs:
            for r_ in para.runs:
                r_.font.size = None
        prs.save(p)
        r = vd.verify(p, hours=1)
        t35self.assertEqual(r["red"]["字号过小(正文)"], 0, "占位符 run 掉进 dts 陷阱 ⇒ 链序错误")
        t35self.assertEqual(r["stats"]["unknown_font"], 0)
        prs2 = Presentation(p)
        s2 = prs2.slides[1]
        for para in s2.placeholders[1].text_frame.paragraphs:
            for run in para.runs:
                pt = vd._resolve_run_sz(para, run, s2.placeholders[1], s2)
                t35self.assertIsNotNone(pt, "裸 run 应能解析")
                t35self.assertNotEqual(pt, 9.0, "占位符 run 不得解析成 dts 陷阱值")
                t35self.assertGreaterEqual(pt, 12.0)

    def test_t37_lststyle_missing_level_falls_back_to_lower_level(t37self):
        """对抗审查探针 B（真缺陷，已修）：形状 lstStyle 只声明 lvl1=10pt、段落 level=2
        ⇒ 必须回退该形状的 lvl1=10pt，**不得**跳过形状去拿 dts 的 18pt
        （否则真实渲染 10pt 的 run 被判 18pt = 假绿）。"""
        p = _make_deck(t37self.tmp.name, 20)
        prs = Presentation(p)
        s = prs.slides[1]
        s.placeholders[1].height = Inches(2.0)
        tb = s.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
        tb.text_frame.text = "只有 lvl1 声明的段落"
        _set_shape_lststyle(tb, 1000)                      # 只有 lvl1=10pt
        para = tb.text_frame.paragraphs[0]
        para.level = 2                                      # 段落在 level 2 ⇒ 需回退
        prs.save(p)
        pt = vd._resolve_run_sz(para, para.runs[0], tb, s)
        t37self.assertEqual(pt, 10.0, "缺层时必须回退形状自己的 lvl1，不得落到 dts")
        r = vd.verify(p, hours=1)
        t37self.assertEqual(r["red"]["字号过小(正文)"], 1, "10pt < 12pt ⇒ 判 P0（不得静默放行）")
        t37self.assertEqual(r["gate"]["p0"], 1)

    def test_t38_lststyle_present_blocks_default_text_style_fallback(t38self):
        """空 lstStyle（任何级都无 defRPr@sz）≠「本形状声明了字号」⇒ 允许落 dts 兜底。
        与 t37 对照：t37 的形状 lstStyle **含** sz 声明（lvl1=10pt）但缺该级 ⇒ 必须回退，
        不得落到 dts。本例是反向边界：lstStyle 无任何 sz ⇒ 不阻断全局兜底。"""
        p = _make_deck(t38self.tmp.name, 20)
        prs = Presentation(p)
        from pptx.oxml.ns import qn as _qn
        from lxml import etree as _et
        dts = prs._element.find(_qn("p:defaultTextStyle"))
        ppr = dts.find(_qn("a:lvl1pPr"))
        d = ppr.find(_qn("a:defRPr"))
        d.set("sz", "2400")                                 # dts 24pt（合规陷阱）
        s = prs.slides[1]
        s.placeholders[1].height = Inches(2.0)
        tb = s.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
        tb.text_frame.text = "有 lstStyle 但无字号声明的段落"
        tx = tb.text_frame._txBody
        lst = _et.SubElement(tx, _qn("a:lstStyle"))
        tx.remove(lst)
        tx.insert(1, lst)
        _et.SubElement(lst, _qn("a:lvl1pPr"))              # 空 lvl1（无 defRPr）
        prs.save(p)
        para = tb.text_frame.paragraphs[0]
        pt = vd._resolve_run_sz(para, para.runs[0], tb, s)
        t38self.assertEqual(pt, 24.0,
                             "空 lstStyle（任何级都无 sz）并未声明本形状字号 ⇒ 允许落 dts 24pt；"
                             "与 t37 的「有 sz 声明但缺该级 ⇒ 必须回退」是两种不同情形")
        r = vd.verify(p, hours=1)
        t38self.assertEqual(r["stats"]["unknown_font"], 0)
        t38self.assertEqual(r["red"]["字号过小(正文)"], 0, "24pt ≥ 12pt ⇒ 合规")

    def test_t36_small_title_via_chain_reported_not_gated(t36self):
        """标题形状 lstStyle 24pt（<28pt 红线）⇒ small_title 只报告不进 P0（r1 口径不变）。
        形状 lstStyle 必须压过母版 titleStyle（默认模板 44pt）——否则解析出 44pt 漏报。"""
        p = _make_deck(t36self.tmp.name, 20)
        prs = Presentation(p)
        s = prs.slides[1]
        ph = s.placeholders[0]
        _set_shape_lststyle(ph, 2400)
        prs.save(p)
        r = vd.verify(p, hours=1)
        t36self.assertEqual(r["stats"]["small_title"], 1, "标题 24pt 应经形状 lstStyle 解析并只报告")
        t36self.assertEqual(r["gate"]["p0"], 0, "标题字号只报告不阻断（r1 口径不变）")


@unittest.skipUnless(PPTX_AVAILABLE, "需要 python-pptx")
class TestStrictTruthfulWording(unittest.TestCase):
    """r17 / JD-F2：--strict 只追加 issues 供人工复核，**不判 P0 不阻断**。
    文案（help + 分支注释）不得再宣称「也判 P0」。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_strict_help_and_branch_comment_truthful(self):
        import subprocess
        p = subprocess.run([sys.executable, str(HERE / "verify_deck.py"), "--help"],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)
        self.assertIn("--strict", p.stdout)
        self.assertIn("不判 P0", p.stdout, "help 必须如实说明不判 P0")
        self.assertNotIn("也判 P0", p.stdout)
        src = (HERE / "verify_deck.py").read_text(encoding="utf-8")
        self.assertNotIn("视为 P0 违规", src,
                         "分支注释仍宣称 strict 判 P0 = 虚假宣称（JD-F2）")

    def test_strict_adds_issues_only_never_p0(self):
        """行为侧锁定：strict 千真万确只追加 issues，red/gate P0 不变、只进 P3。"""
        import shutil as _sh
        from pptx.oxml.ns import qn as _qn
        deck = _make_deck(self.tmp.name, 20)
        clean = os.path.join(self.tmp.name, "clean_copy.pptx")
        _sh.copyfile(deck, clean)
        prs = Presentation(clean)
        s = prs.slides[1]
        s.placeholders[1].height = Inches(2.0)
        tb = s.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
        tb.text_frame.text = "删掉全局默认后无法解析的说明文字"
        dts = prs._element.find(_qn("p:defaultTextStyle"))
        self.assertIsNotNone(dts)
        prs._element.remove(dts)
        prs.save(clean)
        r0 = vd.verify(clean, hours=1, strict=False)
        r1 = vd.verify(clean, hours=1, strict=True)
        self.assertEqual(r1["stats"]["unknown_font"], 1)
        self.assertEqual(r1["gate"]["p0"], r0["gate"]["p0"], "strict 不得抬高 P0")
        self.assertEqual(r1["gate"]["p0"], 0)
        self.assertEqual(r1["gate"]["p3"], 1, "未解析字号必须落 gate.p3")
        self.assertEqual(r1["red"], r0["red"], "strict 不得改变 red")
        strict_issues = [i for i in r1["issues"] if "strict" in i.get("detail", "")]
        self.assertEqual(len(strict_issues), 1)
        self.assertEqual(r0["issues"], [i for i in r1["issues"] if i not in strict_issues])


class TestThresholdSingleSource(unittest.TestCase):
    """r17 / JD-F5 + JD-F6：越界容差与图注/页脚三参数必须单一数据源（yaml ↔ _FALLBACK
    ↔ THRESHOLD ↔ 裁判读取点），不得再硬编码。数值保持 0.25 / 80 / 0.92 / 20 不变。"""

    NEW_KEYS = {
        "offcanvas_tolerance_in": (("geometry", "offcanvas_tolerance_in"), 0.25),
        "note_max_chars": (("font", "note_max_chars"), 80),
        "footer_pos_ratio": (("geometry", "footer_pos_ratio"), 0.92),
        "footer_density_max_chars": (("geometry", "footer_density_max_chars"), 20),
    }

    def test_new_keys_yaml_fallback_threshold_in_sync(self):
        import yaml
        rules = yaml.safe_load(open(RULES_YAML, encoding="utf-8"))
        for key, (path, want) in self.NEW_KEYS.items():
            node = rules
            for seg in path:
                self.assertIn(seg, node, f"visual-rules.yaml 缺 {'.'.join(path)}")
                node = node[seg]
            self.assertEqual(node, want, f"yaml {'.'.join(path)} 数值须保持 {want}")
            self.assertIn(key, vd._FALLBACK, f"_FALLBACK 缺 {key}")
            self.assertEqual(vd._FALLBACK[key], want)
            self.assertIn(key, vd.THRESHOLD, f"THRESHOLD 缺 {key}（裁判未读 yaml）")
            self.assertEqual(vd.THRESHOLD[key], want)

    def _restore_threshold(self, key, old, had):
        if had:
            vd.THRESHOLD[key] = old
        else:
            vd.THRESHOLD.pop(key, None)

    def test_offcanvas_tolerance_comes_from_threshold(self):
        # 越界 0.1in：默认容差 0.25in 内不判；把 THRESHOLD 调到 0.05in 必须改判
        tmp = tempfile.TemporaryDirectory()
        try:
            deck = _make_deck(tmp.name, 20)
            prs = Presentation(deck)
            s = prs.slides[1]
            tb = s.shapes.add_textbox(Inches(9.5), Inches(3.0), Inches(0.6), Inches(0.4))
            tb.text_frame.text = "越界容差测试"
            prs.save(deck)
            r0 = vd.verify(deck, hours=1)
            self.assertEqual(r0["stats"]["offcanvas"], 0, "0.1in 越界在 0.25in 容差内")
            had = "offcanvas_tolerance_in" in vd.THRESHOLD
            old = vd.THRESHOLD.get("offcanvas_tolerance_in")
            try:
                vd.THRESHOLD["offcanvas_tolerance_in"] = 0.05
                r1 = vd.verify(deck, hours=1)
            finally:
                self._restore_threshold("offcanvas_tolerance_in", old, had)
            self.assertEqual(r1["stats"]["offcanvas"], 1,
                             "裁判侧必须读 THRESHOLD['offcanvas_tolerance_in']，不得硬编码 0.25")
        finally:
            tmp.cleanup()

    def test_note_max_chars_comes_from_threshold(self):
        t80 = "来源：" + "甲" * 77
        t81 = "来源：" + "甲" * 78
        self.assertEqual(len(t80), 80)
        self.assertEqual(len(t81), 81)
        self.assertTrue(vd._is_note_candidate(t80), "默认 80 字边界必须保持")
        self.assertFalse(vd._is_note_candidate(t81))
        had = "note_max_chars" in vd.THRESHOLD
        old = vd.THRESHOLD.get("note_max_chars")
        try:
            vd.THRESHOLD["note_max_chars"] = 100
            self.assertTrue(vd._is_note_candidate(t81),
                            "图注上限必须读 THRESHOLD['note_max_chars']，不得硬编码 80")
        finally:
            self._restore_threshold("note_max_chars", old, had)

    def test_footer_ratio_comes_from_threshold(self):
        h = int(7.5 * vd.EMU_PER_INCH)
        top = int(0.93 * h)                 # 0.92 ≤ 0.93 < 0.95
        rect = (0, top, 100, 100)
        self.assertTrue(vd._is_footer_frame("12 / 23", rect, h))
        self.assertTrue(vd._is_footer_frame_for_font("12 / 23", rect, h, 40))
        had = "footer_pos_ratio" in vd.THRESHOLD
        old = vd.THRESHOLD.get("footer_pos_ratio")
        try:
            vd.THRESHOLD["footer_pos_ratio"] = 0.95
            self.assertFalse(vd._is_footer_frame("12 / 23", rect, h),
                             "密度页脚判定必须读 THRESHOLD['footer_pos_ratio']")
            self.assertFalse(vd._is_footer_frame_for_font("12 / 23", rect, h, 40),
                             "字号页脚判定必须读 THRESHOLD['footer_pos_ratio']")
        finally:
            self._restore_threshold("footer_pos_ratio", old, had)

    def test_footer_density_max_chars_comes_from_threshold(self):
        h = int(7.5 * vd.EMU_PER_INCH)
        top = int(0.93 * h)
        self.assertTrue(vd._is_footer_frame("甲" * 20, (0, top, 100, 100), h),
                        "默认 20 字边界必须保持")
        self.assertFalse(vd._is_footer_frame("甲" * 21, (0, top, 100, 100), h))
        had = "footer_density_max_chars" in vd.THRESHOLD
        old = vd.THRESHOLD.get("footer_density_max_chars")
        try:
            vd.THRESHOLD["footer_density_max_chars"] = 30
            self.assertTrue(vd._is_footer_frame("甲" * 25, (0, top, 100, 100), h),
                            "页脚密度上限必须读 THRESHOLD['footer_density_max_chars']")
        finally:
            self._restore_threshold("footer_density_max_chars", old, had)


@unittest.skipUnless(PPTX_AVAILABLE, "需要 python-pptx")
class TestRunSzMemo(unittest.TestCase):
    """r17 / JD-F7：_resolve_run_sz 加 memo（key 必须含 slide 身份，防跨页串号）。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.prs = Presentation()
        self.prs.slides.add_slide(self.prs.slide_layouts[6])

    def tearDown(self):
        self.tmp.cleanup()

    def _add_tb(self, prs_or_slide, text, sz_cp=None):
        s = prs_or_slide
        tb = s.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(0.8))
        tb.text_frame.text = text
        if sz_cp is not None:
            _set_shape_lststyle(tb, sz_cp)
        para = tb.text_frame.paragraphs[0]
        return tb, para, para.runs[0]

    def test_repeated_resolution_hits_memo(self):
        s = self.prs.slides[0]
        tb, para, run = self._add_tb(s, "记忆化测试文本", sz_cp=2000)
        calls = []
        orig = vd._shape_lst_style_sz

        def spy(para_, shape_):
            calls.append(1)
            return orig(para_, shape_)

        vd._shape_lst_style_sz = spy
        try:
            a = vd._resolve_run_sz(para, run, tb, s)
            b = vd._resolve_run_sz(para, run, tb, s)
        finally:
            vd._shape_lst_style_sz = orig
        self.assertEqual((a, b), (20.0, 20.0))
        self.assertEqual(len(calls), 1,
                         "同一 slide 同一 run 第二次解析必须命中 memo（不得重跑解析链）")

    def test_memo_caches_none_for_unresolved_run(self):
        s = self.prs.slides[0]
        tb, para, run = self._add_tb(s, "无字号声明的裸文本")
        # 去掉 presentation defaultTextStyle ⇒ 全链无字号，解析为 None
        from pptx.oxml.ns import qn as _qn
        dts = self.prs._element.find(_qn("p:defaultTextStyle"))
        self.prs._element.remove(dts)
        calls = []
        orig = vd._presentation_dts_sz

        def spy(para_, slide_):
            calls.append(1)
            return orig(para_, slide_)

        vd._presentation_dts_sz = spy
        try:
            a = vd._resolve_run_sz(para, run, tb, s)
            b = vd._resolve_run_sz(para, run, tb, s)
        finally:
            vd._presentation_dts_sz = orig
        self.assertIsNone(a)
        self.assertIsNone(b)
        self.assertEqual(len(calls), 1, "None 也必须进 memo（否则残余探测路径仍重复解析）")

    def test_memo_key_includes_slide_identity(self):
        """两页各放同形状 id 的文本框、字号不同 ⇒ 必须各解析各的。"""
        s2 = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        s1 = self.prs.slides[0]
        tb1, p1, r1 = self._add_tb(s1, "第一页文本框", sz_cp=1000)
        tb2, p2, r2 = self._add_tb(s2, "第二页文本框", sz_cp=2000)
        self.assertEqual(tb1.shape_id, tb2.shape_id,
                         "夹具前提：两页形状 id 相同（否则测不出跨页键冲突）")
        self.assertEqual(vd._resolve_run_sz(p1, r1, tb1, s1), 10.0)
        self.assertEqual(vd._resolve_run_sz(p2, r2, tb2, s2), 20.0)
        self.assertEqual(vd._resolve_run_sz(p1, r1, tb1, s1), 10.0)

    def test_memo_invalidated_when_run_size_mutated(self):
        """memo 不得在 run 字号被**改写**后返回改写前的旧值。

        场景：deck_surgery.fix_font 把标题 run 抬到 28pt 并写盘，随后 fix_note
        对**同一 run** 再解析一次（同一进程、同一 Presentation ⇒ 命中 memo）。
        若 memo key 不含 run 当前显式字号 ⇒ fix_note 拿到抬升前的旧值（8pt）
        ⇒ 判「低于 note_min_pt」⇒ **把刚抬上去的标题降回 9pt**（违反只抬不降）。

        红：memo key = (slide_id, run 元素) ⇒ 第二次解析命中旧值 8.0。
        """
        s = self.prs.slides[0]
        tb, para, run = self._add_tb(s, "记忆化失效测试", sz_cp=800)
        self.assertEqual(vd._resolve_run_sz(para, run, tb, s), 8.0)
        run.font.size = Pt(28)          # 模拟 deck_surgery.fix_font 抬升并写盘
        self.assertEqual(vd._resolve_run_sz(para, run, tb, s), 28.0,
                         "run 字号被改写后 memo 必须失效（不得返回改写前的旧值）")

    def test_memo_does_not_mix_inherited_sizes_across_shapes(self):
        """同页多文本框不同继承字号 ⇒ memo 不得串号（H10 实测回归：10.5pt 被 9pt 污染）。
        同形状连跑三遍真实提取路径（sizes→run_pairs→resolve），覆盖两 pass 都走 memo。"""
        s = self.prs.slides[0]
        sizes = [900, 1050, 2000] * 5
        tbs = []
        for i, sz in enumerate(sizes):
            tb, _, _ = self._add_tb(s, f"形状{i}", sz_cp=sz)
            tbs.append(tb)
        for tb, sz in zip(tbs, sizes):
            got_sizes, unresolved = vd._shape_font_sizes(tb, s)
            self.assertEqual((got_sizes, unresolved), ([sz / 100.0], 0))
            pairs, _ = vd._shape_run_pairs(tb, s)
            self.assertEqual(pairs[0][1], sz / 100.0)
        got2 = []
        for tb in tbs:
            para = tb.text_frame.paragraphs[0]
            got2.append(vd._resolve_run_sz(para, para.runs[0], tb, s))
        self.assertEqual(got2, [sz / 100.0 for sz in sizes])


class TestLazyThreeSource(unittest.TestCase):
    """r17 / JD-F8：导入 verify_deck 不得拉起 harness；THREE_SOURCE 首次访问才求值且缓存。"""

    def _run(self, code):
        import subprocess
        return subprocess.run([sys.executable, "-c", code],
                              capture_output=True, text=True)

    def test_import_does_not_load_harness(self):
        code = (f"import sys; sys.path.insert(0, {str(HERE)!r}); "
                "import verify_deck; print('HARNESS=' + str('harness' in sys.modules))")
        p = self._run(code)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("HARNESS=False", p.stdout,
                      "模块导入期不得经 THREE_SOURCE 拉起 harness（JD-F8）")

    def test_three_source_lazy_cached_and_equivalent(self):
        code = (
            f"import sys, json; sys.path.insert(0, {str(HERE)!r}); import verify_deck as vd\n"
            "calls = []\n"
            "orig = vd._load_three_source_thresholds\n"
            "def spy():\n"
            "    calls.append(1)\n"
            "    return orig()\n"
            "vd._load_three_source_thresholds = spy\n"
            "a = vd.THREE_SOURCE\n"
            "b = vd.THREE_SOURCE\n"
            "fresh = orig()\n"
            "print(json.dumps({'calls': len(calls), 'same': a is b, 'equal': a == b,"
            " 'equal_fresh': a == fresh, 'harness': 'harness' in sys.modules,"
            " 'keys': sorted(a.keys())}, ensure_ascii=False))\n"
        )
        p = self._run(code)
        self.assertEqual(p.returncode, 0, p.stderr)
        got = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(got["calls"], 1, "首次访问求值一次并缓存")
        self.assertTrue(got["same"], "重复访问必须返回同一对象（等价于模块级常量）")
        self.assertTrue(got["equal"] and got["equal_fresh"], "取值必须与直接加载完全等价")
        self.assertTrue(got["harness"], "首次访问后应已加载 harness（惰性而非移除）")
        self.assertIn("sample_rate", got["keys"])
        self.assertIn("pass_threshold", got["keys"])

    def test_from_import_three_source_still_works(self):
        code = (f"import sys; sys.path.insert(0, {str(HERE)!r}); "
                "from verify_deck import THREE_SOURCE; "
                "print(sorted(THREE_SOURCE.keys()))")
        p = self._run(code)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("sample_rate", p.stdout)


class TestAutofitRenderScale(unittest.TestCase):
    """r21：normAutofit/fontScale 渲染层建模。

    r16 探针 A 实证的假绿向量：形状声明 12pt（≥12pt 红线）+ bodyPr normAutofit
    fontScale=50% ⇒ PowerPoint **真渲染 6pt**，裁判只看声明字号 ⇒ 静默放行。
    本轮把渲染缩排接到判定链**最后一层**（系数，不是解析链一环——解析链保持
    「声明字号」语义，deck_surgery 修复器共用它 ⇒ 折进解析链会造成假修复）。
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def _suite_deck(self):
        p = _make_deck(self.tmp.name, 20)
        return p

    def _add_box(self, prs, text, sz_cp, scale=None):
        """加文本框：形状 lstStyle=sz_cp；scale 非 None ⇒ bodyPr 注入 normAutofit。"""
        from pptx.oxml.ns import qn as _qn
        from lxml import etree as _et
        s = prs.slides[1]
        s.placeholders[1].height = Inches(2.0)
        tb = s.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
        tb.text_frame.text = text
        _set_shape_lststyle(tb, sz_cp)
        if scale is not None:
            bodyPr = tb.text_frame._txBody.find(_qn("a:bodyPr"))
            assert bodyPr is not None
            na = _et.SubElement(bodyPr, _qn("a:normAutofit"))
            if scale != 100000:
                na.set("fontScale", str(scale))
        return tb

    def _save_verify(self, prs, name="af.pptx", **kw):
        p = os.path.join(self.tmp.name, name)
        prs.save(p)
        return vd.verify(p, hours=1, **kw)

    def test_t40_fontscale_halves_rendered_size_is_judged(self):
        """声明 12pt + fontScale=50% ⇒ 渲染 6pt < 12pt 红线 ⇒ 判 P0（不再静默）。"""
        p = self._suite_deck()
        prs = Presentation(p)
        self._add_box(prs, "缩排渲染的极小正文", 1200, scale=50000)
        r = self._save_verify(prs)
        self.assertEqual(r["red"]["字号过小(正文)"], 1, "渲染 6pt 必须判出（r16 探针 A 的假绿封堵）")
        self.assertEqual(r["gate"]["p0"], 1)
        # detail 必须把「声明×缩排＝渲染」写清楚（排查者据此知道改缩排而非只抬字号）
        det = [i["detail"] for i in r["issues"] if i["type"] == "字号过小"]
        self.assertTrue(any("渲染" in d and "12" in d for d in det), det)

    def test_t41_normautofit_without_fontscale_is_noop(self):
        """normAutofit 无 fontScale 属性 ⇒ OOXML 默认 100% ⇒ 判定不变。"""
        p = self._suite_deck()
        prs = Presentation(p)
        self._add_box(prs, "缩排无系数的正文", 1200, scale=100000)
        r = self._save_verify(prs)
        self.assertEqual(r["red"]["字号过小(正文)"], 0)
        self.assertEqual(r["stats"]["autofit_shrunken"], 0, "100% 缩排不算「被缩排」")

    def test_t42_full_scale_is_noop(self):
        """fontScale=100000（100%）⇒ 与无缩排同判。"""
        p = self._suite_deck()
        prs = Presentation(p)
        self._add_box(prs, "满缩排系数的正文", 1200, scale=100000)
        r = self._save_verify(prs)
        self.assertEqual(r["red"]["字号过小(正文)"], 0)
        self.assertEqual(r["stats"]["autofit_shrunken"], 0)

    def test_t43_title_rendered_below_28_reported_not_gated(self):
        """标题声明 28pt + 50% ⇒ 渲染 14pt < 28pt ⇒ small_title 只报告（r1 口径不变）。"""
        p = self._suite_deck()
        prs = Presentation(p)
        s = prs.slides[1]
        ph = s.placeholders[0]
        _set_shape_lststyle(ph, 2800)
        from pptx.oxml.ns import qn as _qn
        from lxml import etree as _et
        bodyPr = ph.text_frame._txBody.find(_qn("a:bodyPr"))
        na = _et.SubElement(bodyPr, _qn("a:normAutofit"))
        na.set("fontScale", "50000")
        prs.save(p := os.path.join(self.tmp.name, "af_title.pptx"))
        r = vd.verify(p, hours=1)
        self.assertEqual(r["stats"]["small_title"], 1, "标题渲染 14pt 应只报告")
        self.assertEqual(r["gate"]["p0"], 0, "标题字号不进 gate（r1 口径不变）")

    def test_t44_lnspc_reduction_only_no_size_effect(self):
        """normAutofit 只带 lnSpcReduction（行距缩减）⇒ 字号判定不受影响。"""
        p = self._suite_deck()
        prs = Presentation(p)
        s = prs.slides[1]
        s.placeholders[1].height = Inches(2.0)
        tb = s.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
        tb.text_frame.text = "只缩行距的正文"
        _set_shape_lststyle(tb, 1200)
        from pptx.oxml.ns import qn as _qn
        from lxml import etree as _et
        bodyPr = tb.text_frame._txBody.find(_qn("a:bodyPr"))
        na = _et.SubElement(bodyPr, _qn("a:normAutofit"))
        na.set("lnSpcReduction", "20000")
        prs.save(p := os.path.join(self.tmp.name, "af_lnspc.pptx"))
        r = vd.verify(p, hours=1)
        self.assertEqual(r["red"]["字号过小(正文)"], 0, "行距缩减不影响字号判定")
        self.assertEqual(r["stats"]["autofit_shrunken"], 0)

    def test_t45_stats_counter_counts_scaled_runs(self):
        """stats.autofit_shrunken 统计「按渲染字号判定的 run」数（可观测性）。"""
        p = self._suite_deck()
        prs = Presentation(p)
        self._add_box(prs, "缩排正文一", 1200, scale=50000)
        self._add_box(prs, "缩排正文二", 1400, scale=75000)
        r = self._save_verify(prs)
        self.assertEqual(r["stats"]["autofit_shrunken"], 2, "两个缩排 run 都应计数")

    def test_t46_audience_readability_uses_rendered_size(self):
        """受众可读性按**渲染**字号比对（渲染才是学生真正看到的）。

        断言用**增量**：底板页的 18pt run 本就低于层下限 20pt（基线 N）；
        同位置再加一个「声明 24pt × 50% ⇒ 渲染 12pt」的 run ⇒ 计数必须 +1
        （若按声明算，24pt ≥ 20 ⇒ 不增 ⇒ 假绿）。"""
        base_p = self._suite_deck()
        prs0 = Presentation(base_p)
        self._add_box(prs0, "声明达标的对照正文", 2400, scale=100000)  # 渲染 24pt ≥ 20
        base_p = os.path.join(self.tmp.name, "af_base.pptx")
        prs0.save(base_p)
        r0 = vd.verify(base_p, hours=1, audience="dazhuan")
        n0 = r0["stats"]["audience_readability"].get("below_floor_runs", 0)

        p = self._suite_deck()
        prs = Presentation(p)
        self._add_box(prs, "声明达标但渲染不达标的正文", 2400, scale=50000)  # 渲染 12pt
        r = self._save_verify(prs, audience="dazhuan")
        n1 = r["stats"]["audience_readability"].get("below_floor_runs", 0)
        self.assertEqual(n1, n0 + 1,
                         f"渲染 12pt < 层下限 20pt ⇒ below_floor_runs 应 +1"
                         f"（基线 {n0}，实得 {n1}；按声明算则不会增 ⇒ 假绿）")



class TestMicroRubricChecksR34(unittest.TestCase):
    """r34 MICRO-01/02/03：verify_deck 新增三条**建议级**（rubric）判据。

    定位：报告级（rubric）——不计 p0/p1/p2、不影响 gate/退出码；
    标定后再议转正（与既有 rubric 检查同口径）。
      MICRO-01 text_overflow_estimate：框内文字高度估算超框 ⇒ 条目
      MICRO-02 unsafe_animation：p:timing 非白名单动画（presetID∉白名单 / 危险节点）⇒ 条目
      MICRO-03 low_contrast：显式 RGB 文字色 vs 形状底色对比度 < contrast_min ⇒ 条目
    """

    def _box_slide(self, text, w=1.0, h=0.3, pt=18.0, color=None, fill=None):
        prs = Presentation()
        s = prs.slides.add_slide(prs.slide_layouts[6])
        box = s.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(w), Inches(h))
        r = box.text_frame.paragraphs[0].add_run()
        r.text = text
        r.font.size = Pt(pt)
        if color:
            from pptx.dml.color import RGBColor
            r.font.color.rgb = RGBColor.from_string(color)
        if fill:
            from pptx.dml.color import RGBColor
            box.fill.solid()
            box.fill.fore_color.rgb = RGBColor.from_string(fill)
        return prs, s

    # ---------- MICRO-01 text_overflow_estimate ----------
    def test_M1_overflow_hit(self):
        _prs, s = self._box_slide("本" * 40, w=1.0, h=0.3, pt=18.0)
        out = vd._rubric_text_overflow_estimate([(1, s)],
                                                {"enabled": True, "overflow_tol": 1.03})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["check_id"], "text_overflow_estimate")
        self.assertEqual(out[0]["slide"], 1)

    def test_M1_overflow_no_hit_when_fits(self):
        _prs, s = self._box_slide("短文本", w=6.0, h=3.0, pt=18.0)
        out = vd._rubric_text_overflow_estimate([(1, s)],
                                                {"enabled": True, "overflow_tol": 1.03})
        self.assertEqual(out, [])

    def test_M1_overflow_disabled(self):
        _prs, s = self._box_slide("本" * 40, w=1.0, h=0.3, pt=18.0)
        self.assertEqual(vd._rubric_text_overflow_estimate([(1, s)], {"enabled": False}), [])

    # ---------- MICRO-02 unsafe_animation ----------
    def _anim_slide(self, presets, extra_tag=None, preset_class=None):
        from lxml import etree
        from pptx.oxml.ns import qn
        prs = Presentation()
        s = prs.slides.add_slide(prs.slide_layouts[6])
        timing = etree.SubElement(s._element, qn("p:timing"))
        for i, pid in enumerate(presets, start=1):
            c = etree.SubElement(timing, qn("p:cTn"))
            c.set("id", str(i))
            if pid is not None:
                c.set("presetID", str(pid))
            if preset_class:
                c.set("presetClass", preset_class)
        if extra_tag:
            etree.SubElement(timing, qn("p:" + extra_tag))
        return prs, s

    def test_M2_allowed_fade_in_no_entry(self):
        _prs, s = self._anim_slide([10])
        out = vd._rubric_unsafe_animation([(1, s)], {"enabled": True, "allowed_presets": [10]})
        self.assertEqual(out, [], "presetID=10（段落淡入）在白名单内 ⇒ 不得出条目")

    def test_M2_bad_preset_entry(self):
        _prs, s = self._anim_slide([2])
        out = vd._rubric_unsafe_animation([(1, s)], {"enabled": True, "allowed_presets": [10]})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["check_id"], "unsafe_animation")
        self.assertIn("2", out[0]["detail"])

    def test_M2_unsafe_kind_entry(self):
        _prs, s = self._anim_slide([10], extra_tag="animRot")
        out = vd._rubric_unsafe_animation([(1, s)], {"enabled": True, "allowed_presets": [10]})
        self.assertEqual(len(out), 1, "animRot 属危险动画节点 ⇒ 即便 presetID 合规也要出条目")

    def test_M2_disabled(self):
        _prs, s = self._anim_slide([2])
        self.assertEqual(vd._rubric_unsafe_animation([(1, s)], {"enabled": False}), [])

    # ---------- MICRO-03 low_contrast ----------
    def test_M3_low_contrast_entry(self):
        _prs, s = self._box_slide("对比度不足的文字", w=4.0, h=1.0, pt=18.0,
                                  color="333333", fill="1F2937")
        out = vd._rubric_low_contrast([(1, s)], {"enabled": True, "contrast_min": 3.0})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["check_id"], "low_contrast")

    def test_M3_high_contrast_no_entry(self):
        _prs, s = self._box_slide("黑字白底", w=4.0, h=1.0, pt=18.0, color="000000")
        out = vd._rubric_low_contrast([(1, s)], {"enabled": True, "contrast_min": 3.0})
        self.assertEqual(out, [])

    def test_M3_disabled(self):
        _prs, s = self._box_slide("对比度不足的文字", w=4.0, h=1.0, pt=18.0,
                                  color="333333", fill="1F2937")
        self.assertEqual(vd._rubric_low_contrast([(1, s)], {"enabled": False}), [])

    # ---------- 集成：vd.verify() 真接线 + 建议级不改门禁 ----------
    def test_M4_verify_wires_rubric_and_gate_unchanged(self):
        import tempfile
        prs, _s = self._box_slide("本" * 40, w=1.0, h=0.3, pt=18.0,
                                  color="333333", fill="1F2937")
        p = os.path.join(tempfile.mkdtemp(), "m4_rubric.pptx")
        prs.save(p)
        r_on = vd.verify(p, hours=1, caliber="single-ppt")
        ids = {e["check_id"] for e in (r_on.get("rubric") or [])}
        self.assertIn("text_overflow_estimate", ids)
        self.assertIn("low_contrast", ids)
        saved = {k: dict(v) for k, v in vd.THRESHOLD["checks"].items()}
        try:
            for k in ("text_overflow_estimate", "unsafe_animation", "low_contrast"):
                vd.THRESHOLD["checks"][k]["enabled"] = False
            r_off = vd.verify(p, hours=1, caliber="single-ppt")
        finally:
            vd.THRESHOLD["checks"] = saved
        self.assertEqual(r_off.get("rubric") or [], [], "关闭后不得产条目")
        self.assertEqual(r_off["gate"].get("p0"), r_on["gate"].get("p0"),
                         "建议级不得改变 gate p0")
        self.assertEqual(r_off["gate"].get("p1"), r_on["gate"].get("p1"),
                         "建议级不得改变 gate p1")


class TestMicroRubricChecksR37(unittest.TestCase):
    """r37 MICRO-04/05：verify_deck 新增两条建议级（rubric）判据。

      MICRO-04a mixed_fonts：单页字体族数 > max_fonts_per_slide ⇒ 条目
      MICRO-04b risky_font：字体名命中 hints（行楷/隶书/卡通…）⇒ 条目
      MICRO-05 notes_length：备注 < min_chars 或 > max_chars ⇒ 条目
    """

    def _font_slide(self, names):
        prs = Presentation()
        s = prs.slides.add_slide(prs.slide_layouts[6])
        for i, n in enumerate(names):
            box = s.shapes.add_textbox(Inches(0.5), Inches(0.5 + i * 0.5),
                                       Inches(4), Inches(0.5))
            r = box.text_frame.paragraphs[0].add_run()
            r.text = "文本" + str(i)
            r.font.size = Pt(18)
            r.font.name = n
        return prs, s

    def _notes_slide(self, note):
        prs = Presentation()
        s = prs.slides.add_slide(prs.slide_layouts[6])
        if note is not None:
            s.notes_slide.notes_text_frame.text = note
        return prs, s

    def test_M5_mixed_fonts_hit(self):
        _prs, s = self._font_slide(["Arial", "SimSun", "Microsoft YaHei", "Times New Roman"])
        out = vd._rubric_mixed_fonts([(1, s)], {"enabled": True, "max_fonts_per_slide": 3})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["check_id"], "mixed_fonts")

    def test_M5_mixed_fonts_no_hit_under_limit(self):
        _prs, s = self._font_slide(["Arial", "SimSun"])
        self.assertEqual(vd._rubric_mixed_fonts([(1, s)],
                                                {"enabled": True, "max_fonts_per_slide": 3}), [])

    def test_M5_mixed_fonts_disabled(self):
        _prs, s = self._font_slide(["Arial", "SimSun", "Microsoft YaHei", "Times New Roman"])
        self.assertEqual(vd._rubric_mixed_fonts([(1, s)], {"enabled": False}), [])

    def test_M5_risky_font_hit(self):
        _prs, s = self._font_slide(["华文行楷"])
        out = vd._rubric_risky_font([(1, s)], {"enabled": True, "hints": ["行楷", "隶书"]})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["check_id"], "risky_font")

    def test_M5_risky_font_no_hit(self):
        _prs, s = self._font_slide(["Arial"])
        self.assertEqual(vd._rubric_risky_font([(1, s)], {"enabled": True, "hints": ["行楷"]}), [])

    def test_M6_notes_too_short_entry(self):
        _prs, s = self._notes_slide("太短")
        out = vd._rubric_notes_length([(1, s)],
                                      {"enabled": True, "min_chars": 15, "max_chars": 240})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["check_id"], "notes_length")

    def test_M6_notes_too_long_entry(self):
        _prs, s = self._notes_slide("字" * 260)
        out = vd._rubric_notes_length([(1, s)],
                                      {"enabled": True, "min_chars": 15, "max_chars": 240})
        self.assertEqual(len(out), 1)

    def test_M6_notes_normal_no_entry(self):
        _prs, s = self._notes_slide("讲稿要点：" + "内容" * 20)
        self.assertEqual(vd._rubric_notes_length([(1, s)],
                                                 {"enabled": True, "min_chars": 15,
                                                  "max_chars": 240}), [])

    def test_M6_notes_empty_skipped(self):
        """无备注 ⇒ 归「缺备注」既有判据，notes_length 不出条目（不重复计）。"""
        _prs, s = self._notes_slide(None)
        self.assertEqual(vd._rubric_notes_length([(1, s)],
                                                 {"enabled": True, "min_chars": 15,
                                                  "max_chars": 240}), [])

    def test_M6_notes_length_disabled(self):
        _prs, s = self._notes_slide("太短")
        self.assertEqual(vd._rubric_notes_length([(1, s)], {"enabled": False}), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
