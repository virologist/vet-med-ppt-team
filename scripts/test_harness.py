#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_harness.py — 编排内核与门禁的回归测试（v2.2.0 新增）

背景：本包此前 0 测试、0 CI。2026-09-29 基线实测在一个真实课件上撞出 3 个
未被发现的崩溃（越界/重叠/字号比较遇 None），全部是"没有回归测试"的直接后果。
本文件提供冒烟级回归：不追求覆盖率，只锁死"曾经出过事的那几条路径"。

v3.16.0（假绿修复 —— 实测事故，不是理论风险）：
  此前全部断言写在 `if __name__ == "__main__"` 里，**没有**任何 `def test_*`，
  于是 `python3 -m pytest scripts/ -q` 收集到 0 条用例、照样显示全绿；
  只有 ensure_settings 第 7 项（直跑套件）才把它们拉出来。
  后果（本轮真实发生两次）：F3 内容判据一上线，不合格夹具被判失败，
  pytest 侧**毫无反应**，两名成员都误以为回归全过。
  修法：每个断言改成独立的 `def test_*()` —— pytest 与直跑共用同一批用例；
  `check()` 失败即抛 AssertionError（pytest 可见），直跑时由 main() 逐个捕获汇总。

用法：
    python3 -m pytest scripts/test_harness.py -q        # pytest 收集（推荐）
    python3 scripts/test_harness.py                     # 直跑全量（ensure_settings 第 7 项用）
    python3 scripts/test_harness.py --deck <课件.pptx>  # 额外跑真实课件门禁冒烟（可选）
    HARNESS_TEST_DECK=<课件.pptx> python3 -m pytest scripts/test_harness.py -q
退出码（直跑）：0=全通过 1=有用例失败
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
HARNESS = os.path.join(HERE, "harness.py")
VERIFY = os.path.join(HERE, "verify_deck.py")

PASS, FAIL = [], []
# 真实课件门禁冒烟：直跑用 --deck，pytest 用环境变量（缺省即跳过，不算失败）
DECK = os.environ.get("HARNESS_TEST_DECK", "")


def run(args, cwd=None):
    p = subprocess.run([sys.executable, HARNESS] + args, capture_output=True, text=True, cwd=cwd)
    return p.returncode, p.stdout, p.stderr


def check(name, cond, extra=""):
    """唯一断言口：记 PASS/FAIL，并在失败时抛 AssertionError。

    为什么要抛：只 print 不抛的话 pytest 会把它算成"通过"（本文件假绿的成因）。
    """
    if cond:
        PASS.append(name)
        print(f"  ✅ {name}")
    else:
        FAIL.append(name)
        msg = f"{name}  {extra}"
        print(f"  ❌ {msg}")
        raise AssertionError(msg)


def _ws():
    """每个用例独立工作区（pytest 与直跑共用；避免用例之间互相污染状态文件）。"""
    return tempfile.TemporaryDirectory()


def _env_fixture(w, name, obj):
    """在工作区里落一个含 result_envelope JSON 块的 .md 文件。"""
    p = os.path.join(w, f"env_{name}.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write("```json\n" + json.dumps(obj, ensure_ascii=False) + "\n```\n")
    return p


# 合规基线信封：confidence 带文件路径+计数，deliverable_summary 带落盘路径+原始 P0/P1/P2 计数
OK_ENV = {"agent_id": "verifier", "task_id": "T1", "phase": "3", "status": "success",
          "confidence": "0.85（依据：scripts/verify_deck.py 复算 P0=0/P1=2，共 6 页）",
          "deliverable_summary": "重写 6 页正文，落盘 demo_wip/6 页；P0=0 / P1=2 / P2=5"}


# ══════════════════════════ 用例 ══════════════════════════
def _mk_collapse_artifact(w, task_id, confirmed=True):
    """落一份坍缩产物（gate1-check 的 collapsed_team_config 数据源）。"""
    sub = os.path.join(w, ".harness-runs", task_id, "_collapse")
    os.makedirs(sub, exist_ok=True)
    obj = {"status": "confirmed" if confirmed else "proposed",
           "effective": confirmed, "domain_id": "animal-medicine",
           "selected_experts": ["dvm-content-expert", "pedagogy-architect"]}
    p = os.path.join(sub, "collapse_20261226.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    return p


def test_gate1_坍缩确认按task_id过滤():
    """r6 · M-02：--task-id 指向的任务无确认坍缩 ⇒ 不得被其他任务的产物放行。

    病灶：全目录扫任意任务的 collapse_* ⇒ 多任务工作区里任务 A 的确认替
    任务 B 放行闸1（串批假绿）。
    """
    with _ws() as w:
        _mk_collapse_artifact(w, "taskA", confirmed=True)   # 只有 A 有产物
        rc, out, _ = run(["gate1-check", "--workspace", w, "--json",
                          "--task-id", "taskB"])
        ok = False
        try:
            data = json.loads(out)
            item = next(i for i in data["items"]
                        if i["id"] == "collapsed_team_config")
            ok = item["ready"] is False
        except Exception:
            pass
        check("gate1 --task-id taskB 不被 taskA 的确认放行", ok, out[:300])
        # 反向：指向 taskA 时该项就绪
        rc2, out2, _ = run(["gate1-check", "--workspace", w, "--json",
                            "--task-id", "taskA"])
        try:
            data2 = json.loads(out2)
            item2 = next(i for i in data2["items"]
                         if i["id"] == "collapsed_team_config")
            ok2 = item2["ready"] is True
        except Exception:
            ok2 = False
        check("gate1 --task-id taskA 命中自己的确认产物", ok2, out2[:300])


def test_gate1_无task_id保持全扫兼容():
    """r6 · M-02：不指定 --task-id ⇒ 保持既有全扫行为（向后兼容），且明示风险。"""
    with _ws() as w:
        _mk_collapse_artifact(w, "taskLegacy", confirmed=True)
        rc, out, _ = run(["gate1-check", "--workspace", w, "--json"])
        ok = False
        try:
            data = json.loads(out)
            item = next(i for i in data["items"]
                        if i["id"] == "collapsed_team_config")
            ok = (item["ready"] is True
                  and "task_id" in item["detail"])
        except Exception:
            pass
        check("gate1 无 --task-id 全扫放行且 detail 明示未过滤", ok, out[:300])


def test_gate_hours_必填无默认():
    """r11 评审（JD-F4）：harness gate 包装 verify_deck 时 --hours 不得有默认值。

    病灶：gate 子命令 --hours default=2 ⇒ 不声明课时的 gate 调用按未申报的
    2 课时档判页数并产出真实 P0（课时不达标）——verify_deck v3.0.0 注释点名
    消灭的「默认值凭空判课时不达标」病灶在包装层复活。
    """
    _d = tempfile.mkdtemp(prefix="g_gate_hours_")
    deck = os.path.join(_d, "g_gate_hours.pptx")
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt
        prs = Presentation()
        for i in range(3):
            sl = prs.slides.add_slide(prs.slide_layouts[5])
            tf = sl.shapes.add_textbox(Inches(1), Inches(1),
                                       Inches(4), Inches(1)).text_frame
            tf.text = f"第{i+1}页"
            tf.paragraphs[0].runs[0].font.size = Pt(24)
        prs.save(deck)
        # r33 MESO-01：传 --workspace <临时目录>——不传时 harness 缺省取 cwd(=PKG)
        # ⇒ gate 的 trace 事件写进生产 .workbuddy/harness_trace.jsonl（实测 90+ 条夹具）
        rc, out, err = run(["gate", "--deck", deck, "--level", "all", "--workspace", _d])
        joined = (out or "") + (err or "")
        check("gate 缺 --hours 被拒（default=2 绕过裁判必填契约＝JD-F4）",
              rc != 0 and "--hours" in joined,
              f"rc={rc} {joined[:200]}")
        # 显式传课时 ⇒ 正常走通（rc 不得为 4 运行错误）
        rc2, _, err2 = run(["gate", "--deck", deck, "--hours", "1",
                           "--level", "all", "--workspace", _d])
        check("gate 显式 --hours 正常执行（rc≠4）", rc2 != 4, (err2 or "")[:200])
    finally:
        shutil.rmtree(_d, ignore_errors=True)


def test_route_L2_输出4成员且带预算():
    rc, out, _ = run(["route", "--level", "L2"])
    try:
        plan = json.loads(out)
        ok = rc == 0 and len(plan.get("spawn", [])) == 4 and "budgets" in plan
    except Exception:
        ok = False
    check("route L2 输出 4 成员且带预算", ok, out[:200])


def test_state_init_validate_通过():
    with _ws() as w:
        rc, _, _ = run(["state", "init", "--workspace", w])
        rc2, out2, _ = run(["state", "validate", "--workspace", w])
        check("state init + validate 通过", rc == 0 and rc2 == 0, out2[:200])


def test_state_非法阶段9被拒绝():
    # 曾出现 current_stage="M5A2" 这类便签值
    with _ws() as w:
        rc, _, err = run(["state", "set", "--stage", "9", "--workspace", w])
        check("非法阶段 9 被拒绝", rc == 1, err[:120])


def test_state_白名单外键被拒绝():
    # 曾膨胀到 32 键 / 27KB
    with _ws() as w:
        rc, _, err = run(["state", "set", "--key", "queue_case_17", "--value", "[]",
                          "--workspace", w])
        check("白名单外键被拒绝", rc == 1, err[:120])


def test_budget_第8次放行第9次阻断():
    with _ws() as w:
        run(["budget", "reset", "--kind", "spawn", "--workspace", w])
        last_ok, last_block = None, None
        for i in range(9):
            rc, _, _ = run(["budget", "spend", "--kind", "spawn", "--n", "1", "--workspace", w])
            if i == 7:
                last_ok = rc
            if i == 8:
                last_block = rc
        check("预算：第 8 次放行、第 9 次阻断", last_ok == 0 and last_block == 1,
              f"got ok={last_ok} block={last_block}")


def test_trace_落盘并可按事件汇总():
    with _ws() as w:
        run(["trace", "log", "--event", "spawn", "--actor", "pedagogy-architect",
             "--detail", '{"stage":3}', "--workspace", w])
        run(["trace", "log", "--event", "spawn_failed", "--actor", "pedagogy-architect",
             "--detail", '{"reason":"not available"}', "--workspace", w])
        rc, out, _ = run(["trace", "report", "--workspace", w])
        try:
            rep = json.loads(out)
            ok = rc == 0 and rep.get("by_event", {}).get("spawn") == 1
        except Exception:
            ok = False
        check("trace 落盘并可按事件汇总", ok, out[:200])


def test_stage_enter_exit_配对写入stage_seconds():
    with _ws() as w:
        rc_e, _, _ = run(["stage", "--action", "enter", "--stage", "1",
                          "--task-id", "T-stage", "--workspace", w])
        time.sleep(1.1)
        rc_x, _, _ = run(["stage", "--action", "exit", "--stage", "1",
                          "--task-id", "T-stage", "--workspace", w])
        rc_r, out_r, _ = run(["trace", "report", "--workspace", w])
        try:
            rep2 = json.loads(out_r)
            secs = rep2.get("stage_seconds", {}).get("1", [])
            ok = (rc_e == 0 and rc_x == 0 and rc_r == 0
                  and len(secs) == 1 and secs[0] >= 1
                  and rep2.get("stage_seconds_status") == "ok")
        except Exception:
            ok = False
        check("stage enter/exit 配对写入 stage_seconds", ok, out_r[:200])


def test_stage_边界_非法stage拒绝与孤儿exit警告():
    with _ws() as w:
        rc_bad, _, _ = run(["stage", "--action", "enter", "--stage", "9", "--workspace", w])
        rc_orphan, _, err_orphan = run(["stage", "--action", "exit", "--stage", "3",
                                        "--workspace", w])
        check("stage 边界：stage=9 拒绝（exit 2）、孤儿 exit 有警告",
              rc_bad == 2 and rc_orphan == 0 and "孤儿" in err_orphan,
              f"got bad={rc_bad} orphan={rc_orphan} err={err_orphan[:80]}")


def test_preflight_识别全部4成员MD():
    with _ws() as w:
        rc, out, _ = run(["preflight", "--workspace", w])
        try:
            pf = json.loads(out)
            ok = rc == 0 and all(v.get("md_exists") for v in pf.get("members", {}).values())
        except Exception:
            ok = False
        check("preflight 识别全部 4 成员 MD", ok, out[:200])


def test_verify_artifact_不存在拒_存在过_体积不符告警():
    # 实测 3 名成员自报"已落盘"而文件不存在
    with _ws() as w:
        rc, _, _ = run(["verify-artifact", "--path", os.path.join(w, "不存在的产物.md"),
                        "--workspace", w])
        real = os.path.join(w, "real.md")
        with open(real, "w", encoding="utf-8") as f:
            f.write("x" * 500)
        rc2, _, _ = run(["verify-artifact", "--path", real, "--expect-bytes", "500",
                         "--workspace", w])
        rc3, _, _ = run(["verify-artifact", "--path", real, "--expect-bytes", "99999",
                         "--workspace", w])
        check("产物核验：不存在→拒、存在→过、体积对不上→告警",
              rc == 1 and rc2 == 0 and rc3 == 1, f"got {rc},{rc2},{rc3}")


def test_envelope_合规通过_缺字段退回():
    # v3.16.0：原 good 夹具是 "confidence":80 / "deliverable_summary":"ok"——
    #   在只判"字段存在"的年代能过，但它本身就是 yaml#fields 明令禁止的裸标签/裸表述
    #   （fields.confidence.rule 禁裸标签、fields.deliverable_summary.rule 要求可验证计数）。
    #   内容判据上线后**不能**反过来放宽规则去迁就夹具——那样等于把新判据废掉；
    #   正确修法是把夹具改成 yaml 要求的合规写法（带依据 + 落盘路径 + 原始计数）。
    with _ws() as w:
        good = _env_fixture(w, "good", OK_ENV)
        bad = _env_fixture(w, "bad", {"agent_id": "x", "status": "成功"})
        rc_e1, _, _ = run(["verify-envelope", "--path", good, "--workspace", w])
        rc_e2, _, _ = run(["verify-envelope", "--path", bad, "--workspace", w])
        check("信封校验：合规→过、缺字段→退回", rc_e1 == 0 and rc_e2 == 1,
              f"got {rc_e1},{rc_e2}")


def test_content_rule_confidence_裸标签必失败():
    with _ws() as w:
        p = _env_fixture(w, "bare_conf", dict(OK_ENV, confidence="高"))
        rc, so, _ = run(["verify-envelope", "--path", p, "--workspace", w])
        check("内容判据：confidence='高' 裸标签 → 判失败（exit 1）", rc == 1, f"got {rc} {so[:160]}")
        check("内容判据：报错引用 yaml 规则路径（fields.confidence.rule + content_rules）",
              "fields.confidence.rule" in so
              and "result-envelope.yaml#validation.content_rules" in so, f"got {so[:200]}")


def test_content_rule_confidence_带依据必通过():
    # 三种合规依据形态：文件路径+计数 / 命令输出（反引号）/ 工具名+中文计数
    variants = {
        "路径+计数": "0.85（依据：scripts/verify_deck.py 复算 P0=0/P1=2，共 6 页）",
        "命令输出": "依据 `python3 scripts/verify_deck.py --hours 2` 输出判定，P0=0",
        "工具名+计数": "依据本次 lint 复算，缺陷由 3 处降至 0 处",
    }
    with _ws() as w:
        for name, conf in variants.items():
            p = _env_fixture(w, f"ok_conf_{abs(hash(name))}", dict(OK_ENV, confidence=conf))
            rc, so, _ = run(["verify-envelope", "--path", p, "--workspace", w])
            check(f"内容判据：confidence 带依据（{name}）→ 通过（exit 0）", rc == 0,
                  f"got {rc} {so[:200]}")


def test_content_rule_deliverable_summary_裸表述必失败():
    bare_cases = {"已优化": "已优化", "全部完成": "全部完成", "归零类": "问题已修复归零"}
    with _ws() as w:
        for name, summ in bare_cases.items():
            p = _env_fixture(w, f"bare_sum_{abs(hash(name))}",
                             dict(OK_ENV, deliverable_summary=summ))
            rc, so, _ = run(["verify-envelope", "--path", p, "--workspace", w])
            check(f"内容判据：deliverable_summary='{summ}'（{name}，无路径无计数）→ 判失败",
                  rc == 1, f"got {rc} {so[:200]}")
            check(f"内容判据：{name} 报错引用 fields.deliverable_summary.rule",
                  "fields.deliverable_summary.rule" in so, f"got {so[:200]}")


def test_content_rule_deliverable_summary_含路径与计数必通过():
    ok_cases = {
        "路径+计数": "重写 6 页正文，落盘 demo_wip/v3.pptx；P0=0 / P1=2 / P2=5",
        "中文计数": "已交付三页新版正文，落盘 demo_wip/第3页.md",
    }
    with _ws() as w:
        for name, summ in ok_cases.items():
            p = _env_fixture(w, f"ok_sum_{abs(hash(name))}",
                             dict(OK_ENV, deliverable_summary=summ))
            rc, so, _ = run(["verify-envelope", "--path", p, "--workspace", w])
            check(f"内容判据：deliverable_summary（{name}）→ 通过（exit 0）", rc == 0,
                  f"got {rc} {so[:200]}")


def test_content_rule_status_success_issues非空判失败():
    # 取舍记录：本条选 **失败**（而非告警）。理由——
    #   ① fields.status.criteria.success 明写"完整满足 objective，且 issues 为空"，
    #      issues 非空还自评 success 是**自评失真**，正是回传信封要杜绝的行为；
    #   ② 告警会被下游当"可放行"，失真就拦不住；
    #   ③ 判据完全确定（issues 是否非空是布尔事实），无假阳性空间。
    with _ws() as w:
        p = _env_fixture(w, "lie_status",
                         dict(OK_ENV, issues=[{"kind": "evidence_gap", "detail": "缺 2 条 PMID"}]))
        rc, so, _ = run(["verify-envelope", "--path", p, "--workspace", w])
        check("内容判据：status=success 且 issues 非空 → 判失败（取舍：失败而非告警）",
              rc == 1, f"got {rc} {so[:200]}")
        check("内容判据：status 一致性报错引用 fields.status.criteria",
              "fields.status.criteria" in so, f"got {so[:200]}")


def test_content_rule_metrics_未知键只告警不失败():
    # 取舍记录：本条选 **告警**（severity=warn）。理由——metrics 是选填自增字段，
    #   未登记指标属"可追溯性瑕疵"，不造成自评失真；判失败会逼成员删指标或谎报键名
    #   （比不登记更糟），故只留痕由主理人决定是否补进 fields.metrics.keys。
    with _ws() as w:
        p = _env_fixture(w, "metrics", dict(OK_ENV, metrics={"duration_ms": 1200,
                                                             "retry_count": 1, "new_metric": 7}))
        rc, so, se = run(["verify-envelope", "--path", p, "--workspace", w])
        check("内容判据：metrics 未知键 → 告警且不判失败（exit 0 + stderr 留痕）",
              rc == 0 and "new_metric" in (so + se), f"got {rc} {se[:160]}")


def test_three_source_阈值唯一源为domain_config():
    # v3.16.0 F2：harness.yaml#budgets 已删 three_source_* 两键，改读 domain_config.yaml
    with _ws() as w:
        rc_t, so_t, _ = run(["budget", "check", "--kind", "three_source_pass", "--workspace", w])
        try:
            import yaml as _y
            dc = _y.safe_load(open(os.path.join(PKG, "config", "domain_config.yaml"),
                                   encoding="utf-8")) or {}
            exp = (dc.get("three_source_check") or {}).get("pass_threshold")
            hy = _y.safe_load(open(os.path.join(PKG, "config", "harness.yaml"),
                                   encoding="utf-8")) or {}
            hy_bud = hy.get("budgets") or {}
            t = json.loads(so_t)
            ok = (rc_t == 0 and t.get("value") == exp
                  and "domain_config.yaml#three_source_check.pass_threshold" in t.get("config_source", "")
                  and "three_source_pass_threshold" not in hy_bud
                  and "three_source_sample_rate" not in hy_bud)
        except Exception as e:
            ok = False
            print("   （跳过三源阈值核对：", e, "）")
        check("三源阈值读 domain_config.yaml 且 harness.yaml 已无重复键", ok, f"got {so_t[:200]}")


def test_preflight_抓出静默降级为general_purpose():
    teams = os.path.expanduser("~/.workbuddy/teams")
    fake = os.path.join(teams, "_harness_selftest")
    os.makedirs(fake, exist_ok=True)
    with _ws() as w:
        try:
            with open(os.path.join(fake, "config.json"), "w", encoding="utf-8") as f:
                json.dump({"name": "_harness_selftest",
                           "members": [{"name": "pedagogy-architect",
                                        "agentType": "general-purpose"}]}, f)
            rc, out, _ = run(["preflight", "--team", "_harness_selftest", "--workspace", w])
            pf = json.loads(out)
            ok = rc == 1 and pf["members"]["pedagogy-architect"]["status"] == "degraded"
        except Exception as e:
            ok = False
            print("   （跳过降级探测：", e, "）")
        finally:
            try:
                os.remove(os.path.join(fake, "config.json"))
                os.rmdir(fake)
            except OSError:
                pass
        check("preflight 能抓出「静默降级为 general-purpose」", ok)


def test_verify_deck_机器草稿占比与judge溯源():
    # 裁决④：机器草稿计入覆盖率但单独统计——用合成样本，不依赖真实课件
    print("-- 机器草稿占比（合成样本）")
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt
    except ImportError:
        print("   （跳过：python-pptx 未安装）")
        return
    d = tempfile.mkdtemp()
    synth = os.path.join(d, "synth_note.pptx")
    prs = Presentation()
    for i in range(3):
        sl = prs.slides.add_slide(prs.slide_layouts[5])
        tf = sl.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1)).text_frame
        tf.text = f"第{i+1}页"
        tf.paragraphs[0].runs[0].font.size = Pt(24)
        if i == 0:
            sl.notes_slide.notes_text_frame.text = "教师人工讲稿：本页定位与讲法。"
        if i == 1:
            sl.notes_slide.notes_text_frame.text = "【AI草稿·待教师复核】机器草稿…"
    prs.save(synth)
    out = os.path.join(d, "r.json")
    subprocess.run([sys.executable, VERIFY, synth, "--hours", "1",
                    "--level", "all", "--json", out], capture_output=True, text=True)
    r = json.load(open(out, encoding="utf-8"))
    g = r["gate"]
    check("机器草稿单独计数且计入覆盖率（2 页备注 / 1 页机器 = 50%）",
          g.get("machine_note_pages") == 1 and abs(g.get("machine_note_ratio", 0) - 0.5) < 1e-6,
          f"got pages={g.get('machine_note_pages')} ratio={g.get('machine_note_ratio')}")
    check("judge 溯源字段落盘（SSOT + 版本 + 课时口径）",
          r.get("judge", {}).get("role") == "SSOT" and r.get("judge", {}).get("hours_arg") == 1.0,
          json.dumps(r.get("judge"), ensure_ascii=False)[:120])
    p2 = subprocess.run([sys.executable, VERIFY, synth], capture_output=True, text=True)
    check("--hours 缺省被拒（防默认值凭空判课时不达标）", p2.returncode != 0)


def test_verify_deck_真实课件门禁冒烟_需HARNESS_TEST_DECK():
    # 退出码不得为 4（运行错误）。需真实课件：直跑 --deck <path> 或环境变量；缺省跳过。
    if not DECK:
        print("-- 门禁冒烟：未提供 --deck / HARNESS_TEST_DECK，跳过")
        return
    print(f"-- 门禁冒烟：{os.path.basename(DECK)}")
    p = subprocess.run([sys.executable, VERIFY, DECK, "--hours", "2", "--level", "all"],
                       capture_output=True, text=True)
    check(f"verify_deck 未崩溃（exit={p.returncode}，4=运行错误）", p.returncode != 4,
          (p.stderr or "")[:200])


# ══════════════════ argparse help 串的裸 `%` 守卫（v3.31.5）══════════════════
# 病灶（v3.31.5 实测）：`harness.py --expect-bytes` 的 help 写成
#   `"成员自报的字节数（允许 ±20%）"` —— 裸 `%` 后面跟中文字符。
#   argparse 的 help 走 `help_string % params` 插值（`%(prog)s` 一类占位符），
#   裸 `%` 被当成格式符 ⇒ `ValueError: unsupported format character`。
#
# ⚠ 为什么这条必须是**跨版本可红**的守卫，而不是"本机能跑就算过"：
#   Python 3.11/3.12/3.13 只在 `format_help()` **渲染时**才插值 ⇒ 裸 `%` 只是
#   "打印 --help 才崩"；而 3.14 起 `_check_help()` 在 **add_argument() 阶段**
#   就调 `_expand_help()` ⇒ 整个 CLI **连子命令都进不去**（rc=1）。
#   实测四版本：3.11/3.12/3.13 rc=0，3.14 rc=1（argparse.py:1748）。
#   ⇒ 若守卫写成"跑一次 --help 看 rc"，则只在 3.14 机器上有效；
#     本仓库在 3.11~3.13 上跑 CI/体检时**恒绿**，缺陷会带到 3.14 用户手里。
#   ⇒ 故用 **AST 静态扫描**：与解释器版本无关，任何版本都能判红。
_HELP_KWARGS = ("help", "description", "epilog", "metavar", "usage")


def _bare_percent_positions(s):
    """返回字符串里**裸 `%`** 的下标列表（`%%` 转义与 `%(name)s` 占位符不算）。

    ⚠ 不能简单用 `"%" in s and "%%" not in s`：同一串里可能既有合法 `%%`
      又有裸 `%`；也不能用 `s.count("%") - s.count("%%")` —— `%%%` 会算错。
      必须逐字符推进，`%%` 成对跳过两个字符。
    """
    bad, i = [], 0
    while i < len(s):
        if s[i] == "%":
            nxt = s[i + 1] if i + 1 < len(s) else ""
            if nxt == "%":              # 合法转义 ⇒ 字面量 %，跳过整对
                i += 2
                continue
            if nxt == "(":              # 合法占位符 %(prog)s ⇒ 跳到配对右括号
                j = s.find(")", i)
                if j == -1:             # 括号没闭合 ⇒ 仍是病态格式串
                    bad.append(i)
                    i += 1
                    continue
                i = j + 1
                continue
            bad.append(i)               # 其余一律是裸 %（含 %s 这类位置占位符
                                        # 在 help 里也无 params 可填 ⇒ 同判病态）
        i += 1
    return bad


def _argparse_string_kwargs(path):
    """扫一个 .py 文件，产出 (行号, 关键字名, 字符串值)：所有传给 argparse 的文案。"""
    import ast
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except SyntaxError as e:
        check(f"{os.path.basename(path)} 可被 AST 解析", False, f"{e}")
        return
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if kw.arg not in _HELP_KWARGS:
                continue
            v = kw.value
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                yield node.lineno, kw.arg, v.value


def test_help_strings_free_of_bare_percent():
    """守卫：全库 argparse 文案不得含裸 `%`（`%%` 转义与 `%(name)s` 占位符合法）。

    ★ **能红反例**：把 harness.py 里 `±20%%` 改回 `±20%` ⇒ 本用例判红
      （与解释器版本无关，3.11 机器上也能抓出 3.14 的崩溃）。
    """
    targets = sorted(
        os.path.join(HERE, f) for f in os.listdir(HERE) if f.endswith(".py")
    )
    offenders = []
    for path in targets:
        for lineno, kwarg, text in _argparse_string_kwargs(path):
            for pos in _bare_percent_positions(text):
                offenders.append(
                    f"{os.path.basename(path)}:{lineno} [{kwarg}] "
                    f"…{text[max(0, pos - 14):pos + 6]}…"
                )
    check(
        f"argparse 文案无裸 %（扫 {len(targets)} 个脚本）",
        not offenders,
        "\n     裸 % 会让 Python 3.14 在 add_argument 阶段直接崩溃"
        "（help 串走 % 插值；要字面 % 请写 %%）：\n     "
        + "\n     ".join(offenders),
    )


def test_help_string_scanner_can_red():
    """守卫的守卫：`_bare_percent_positions` 本身必须能判出裸 %。

    只断言"全库干净"是**恒真风险**——若扫描器逻辑写错（把一切都当合法），
    上一条用例永远绿。这里用已知正/反例把扫描器本身钉住。
    """
    cases = [
        ("允许 ±20%", [6]),                 # 裸 % ⇒ 必须报
        ("允许 ±20%%", []),                 # 转义 ⇒ 合法
        ("%(prog)s 自报", []),              # 占位符 ⇒ 合法
        ("%%%", [2]),                       # %% 转义 + 裸 % ⇒ 只报第 3 个
        ("100% 覆盖率（%s）", [3, 9]),       # 两处裸 %（%s 在 help 里无参数可填）
    ]
    bad = []
    for text, want in cases:
        got = _bare_percent_positions(text)
        if got != want:
            bad.append(f"{text!r} 期望 {want} 实得 {got}")
    check("裸 % 扫描器正反例判定正确", not bad, "；".join(bad))


def test_gate_lint_文件级失败返回4且不记lint_passed():
    """r12 评审（HAR-F2，P2）：ooxml_lint 的文件级失败（rc=2 zip 损坏 / rc=3 读取失败）
    不得落到 lint_passed 事件并继续 verify_deck——旧实现把损坏课件记成「lint 通过」。"""
    w = tempfile.mkdtemp(prefix="gate_lint_")
    try:
        deck = os.path.join(w, "corrupt.pptx")
        with open(deck, "wb") as f:
            f.write(b"this is not a zip file")
        rc, out, err = run(["gate", "--deck", deck, "--hours", "1", "--level", "all",
                            "--workspace", w])
        joined = (out or "") + (err or "")
        check("损坏课件 gate rc=4（运行错误；HAR-F2）", rc == 4, f"rc={rc} {joined[:200]}")
        check("gate 输出点明 ooxml_lint 文件级失败", "文件级失败" in joined, joined[:300])
        trace = os.path.join(w, ".workbuddy", "harness_trace.jsonl")
        events = []
        if os.path.exists(trace):
            with open(trace, encoding="utf-8") as f:
                events = [json.loads(line).get("event") for line in f if line.strip()]
        check("trace 不含 lint_passed（HAR-F2 假绿源）", "lint_passed" not in events, str(events))
        check("trace 含 lint_run_error", "lint_run_error" in events, str(events))
    finally:
        import shutil
        shutil.rmtree(w, ignore_errors=True)


def test_gate_verify_deck缺失按运行错误4非P2码3():
    """r12 评审（HAR-F3，P2）：verify_deck.py 缺失是依赖/环境问题 ⇒ gate 应走
    运行错误 exit 4；旧实现 return 3 与 gate_exit_codes[3]「P2 阻断——备注覆盖率
    未达标」撞码，依赖缺失会被读成课件 P2 质量红灯。"""
    import shutil
    tmp = tempfile.mkdtemp(prefix="gate_no_vd_")
    try:
        pkg = os.path.join(tmp, "pkg")
        os.makedirs(os.path.join(pkg, "scripts"))
        shutil.copy2(HARNESS, os.path.join(pkg, "scripts", "harness.py"))
        shutil.copytree(os.path.join(PKG, "config"), os.path.join(pkg, "config"))
        ws = os.path.join(tmp, "ws")
        os.makedirs(ws)
        deck = os.path.join(ws, "deck.pptx")
        with open(deck, "wb") as f:
            f.write(b"x")
        p = subprocess.run([sys.executable, os.path.join(pkg, "scripts", "harness.py"),
                            "gate", "--deck", deck, "--hours", "1", "--level", "all",
                            "--workspace", ws], capture_output=True, text=True)
        joined = (p.stdout or "") + (p.stderr or "")
        check("verify_deck 缺失 gate rc=4（运行错误）而非 3（HAR-F3）",
              p.returncode == 4, f"rc={p.returncode} {joined[-200:]}")
        trace = os.path.join(ws, ".workbuddy", "harness_trace.jsonl")
        recs = []
        if os.path.exists(trace):
            with open(trace, encoding="utf-8") as f:
                recs = [json.loads(line) for line in f if line.strip()]
        gate_recs = [r for r in recs if r.get("event") == "gate"]
        has_tid = bool(gate_recs) and "task_id" in (gate_recs[-1].get("detail") or {})
        check("HAR-F3 早退 gate trace 带 task_id（与其余 gate 事件口径一致）",
              has_tid, str(gate_recs[-1] if gate_recs else recs)[:200])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ═════════════════════ HAR 状态层（r17 · HAR-F4~F9）═════════════════════
def test_loop_start_持状态锁_HAR_F4():
    """HAR-F4：loop start 的读-判-写事务必须持 _StateLock。

    病灶：cmd_loop 的 start 分支直接 _read_loop_state → _write_loop_state，
    未走 _StateLock（同函数其余写状态分支都持锁）⇒ 两个 harness 进程并发
    start / 与 resume 并发时后写者覆盖先写者（丢更新）。
    判法：外部进程先把 loopB 锁文件排他锁住 2 秒，再跑 loop start —— 若真的
    走了同一把锁则必须等待（用时 ≥1.5s）；旧实现不持锁，立刻返回。
    """
    with _ws() as w, tempfile.TemporaryDirectory() as ov:
        deck = os.path.join(w, "f4_deck.pptx")
        with open(deck, "wb") as f:
            f.write(b"not-a-real-pptx")   # start 只校验后缀 + 算 sha256，不解析
        lock_p = os.path.join(ov, "loopB_state.json.lock")
        env = dict(os.environ)
        env["VET_LOOP_STATE_OVERRIDE"] = ov
        helper = (
            "import fcntl, sys, time\n"
            "f = open(sys.argv[1], 'a+')\n"
            "fcntl.flock(f.fileno(), fcntl.LOCK_EX)\n"
            "print('LOCKED', flush=True)\n"
            "time.sleep(2.0)\n"
            "fcntl.flock(f.fileno(), fcntl.LOCK_UN)\n"
            "print('RELEASED', flush=True)\n"
        )
        holder = subprocess.Popen([sys.executable, "-c", helper, lock_p],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, env=env)
        rc, err, elapsed = None, "", 0.0
        try:
            first = holder.stdout.readline().strip()
            if first != "LOCKED":
                check("HAR-F4 持锁助手就绪", False,
                      f"line={first!r} err={holder.stderr.read()[:200]}")
            t0 = time.monotonic()
            try:
                p = subprocess.run([sys.executable, HARNESS, "loop", "start",
                                    "--deck", deck, "--workspace", w,
                                    "--actor", "team-lead"],
                                   capture_output=True, text=True, timeout=20, env=env)
                rc, err = p.returncode, p.stderr
            finally:
                elapsed = time.monotonic() - t0
        finally:
            try:
                holder.kill()
            except Exception:
                pass
        check("HAR-F4: loop start 等待 _StateLock 释放（持锁 2s ⇒ 用时 ≥1.5s）",
              rc == 0 and elapsed >= 1.5,
              f"rc={rc} elapsed={elapsed:.2f}s err={err[:200]}")


def test_state_lock_flock失败不得静默继续_HAR_F5():
    """HAR-F5：flock 失败（超时/OSError）须显式告警 + 写 trace + 拒绝继续。

    病灶：_StateLock.__enter__ 捕获 OSError 后只打一行 stderr 就按「已加锁」继续
    ⇒ 两个进程并发写丢更新，且 trace 里查不到锁失败（违反 require_disclosure）。
    判法：monkeypatch fcntl.flock 抛错，断言 ① stderr 告警 ② trace 写 degrade
    ③ 抛异常 ④ run_command（CLI 统一出口）转成非零退出码 4。
    """
    import errno
    import fcntl
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import harness
    with _ws() as w:
        real_flock = fcntl.flock
        # ① OSError（非「被占用」类）：应立即失败
        def _raise_oserror(fd, op):
            raise OSError(errno.EINVAL, "Invalid argument")
        fcntl.flock = _raise_oserror
        err = io.StringIO()
        raised = None
        try:
            with contextlib.redirect_stderr(err):
                with harness._StateLock(w, "b", timeout=0.3):
                    pass
        except Exception as e:  # noqa: BLE001
            raised = e
        finally:
            fcntl.flock = real_flock
        tp = os.path.join(w, ".workbuddy", "harness_trace.jsonl")
        recs = []
        if os.path.exists(tp):
            with open(tp, encoding="utf-8") as f:
                recs = [json.loads(x) for x in f if x.strip()]
        degrade = [r for r in recs if r.get("event") == "degrade"
                   and "state_lock" in json.dumps(r, ensure_ascii=False)]
        check("HAR-F5: flock OSError 抛异常（不静默按已加锁继续）",
              raised is not None, f"raised={raised!r}")
        check("HAR-F5: flock 失败显式告警（stderr）",
              ("锁" in err.getvalue() or "lock" in err.getvalue().lower()),
              err.getvalue()[:200])
        check("HAR-F5: flock 失败写 degrade trace（require_disclosure）",
              bool(degrade), str(recs)[:300])

        # ② 锁超时经 run_command 统一出口 → 非零退出码（4=运行错误）
        def _raise_blocking(fd, op):
            raise BlockingIOError(errno.EAGAIN, "Resource temporarily unavailable")
        fcntl.flock = _raise_blocking
        rc_cli, err2 = None, io.StringIO()
        try:
            def _fake_cmd(a):
                with harness._StateLock(w, "b", timeout=0.2):
                    return 0
            ns = types.SimpleNamespace(func=_fake_cmd, workspace=w)
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(err2):
                rc_cli = harness.run_command(ns)
        finally:
            fcntl.flock = real_flock
        check("HAR-F5: 锁超时经 run_command 返回非零退出码（4）", rc_cli == 4,
              f"rc={rc_cli} err={err2.getvalue()[:200]}")


def test_gate1_check_状态路径取自唯一源_HAR_F6():
    """HAR-F6：cmd_gate1_check 不得硬编码 state 路径，须与配置/state_path(w) 同源。

    病灶：lpath/tpath 直接拼 <w>/.workbuddy/loopB_state.json / task_state.json，
    绕过 loop_contract.state_path（harness.yaml#loop_b.state_file 唯一源）与
    state_path(w) —— 改配置/重定向后 gate1-check 仍读旧位置（读到的 intake 为空）。
    判法：① 用 VET_LOOP_STATE_OVERRIDE 把 Loop B 状态重定向后，gate1-check 必须读到它；
         ② monkeypatch harness.state_path 指向自定义文件后，gate1-check 必须读到它。
    """
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import harness
    with _ws() as w:
        # ① Loop B 状态走 loop_contract.state_path（配置唯一源 + override）
        with tempfile.TemporaryDirectory() as ov:
            with open(os.path.join(ov, "loopB_state.json"), "w", encoding="utf-8") as f:
                json.dump({"intake": {"audience": "已确认"}}, f, ensure_ascii=False)
            env = dict(os.environ)
            env["VET_LOOP_STATE_OVERRIDE"] = ov
            p = subprocess.run([sys.executable, HARNESS, "gate1-check",
                                "--workspace", w, "--json"],
                               capture_output=True, text=True, env=env)
            try:
                data = json.loads(p.stdout)
                item = next(i for i in data["items"] if i["id"] == "audience")
                ok1 = item["ready"] is True
            except Exception:
                ok1, data = False, None
            check("HAR-F6: gate1-check 的 Loop B 状态路径走 loop_contract 配置唯一源",
                  ok1, p.stdout[:300] + " | " + p.stderr[:200])

        # ② task_state 走 state_path(w)（可被替换的唯一入口）
        custom = os.path.join(w, "alt_task_state.json")
        with open(custom, "w", encoding="utf-8") as f:
            json.dump({"intake": {"audience": "已确认"}}, f, ensure_ascii=False)
        orig = harness.state_path
        harness.state_path = lambda _w: custom
        try:
            args = types.SimpleNamespace(workspace=w, json=True, task_id="",
                                         allow_no_carrier=False)
            so = io.StringIO()
            with contextlib.redirect_stdout(so), contextlib.redirect_stderr(io.StringIO()):
                harness.cmd_gate1_check(args)
            try:
                data2 = json.loads(so.getvalue())
                item2 = next(i for i in data2["items"] if i["id"] == "audience")
                ok2 = item2["ready"] is True
            except Exception:
                ok2 = False
        finally:
            harness.state_path = orig
        check("HAR-F6: gate1-check 的 task_state 路径经 state_path(w) 唯一入口",
              ok2, so.getvalue()[:300])


def test_loop_a_状态分流不碰LoopB_HAR_F7():
    """HAR-F7：--loop a 的非批次动作必须读写 loopA_state.json，不得碰 Loop B 状态。

    病灶：cmd_loop 在 start 之后对所有动作硬编码 _read_loop_state(w, "b") /
    _StateLock(w, "b") / _write_loop_state(w, "b", ...)：`--loop a` 的
    status/resume 等动作读写的都是 Loop B 账本（跨环污染）。
    """
    with _ws() as w, tempfile.TemporaryDirectory() as ov:
        pA = os.path.join(ov, "loopA_state.json")
        pB = os.path.join(ov, "loopB_state.json")
        with open(pA, "w", encoding="utf-8") as f:
            json.dump({"task_id": "LOOP-A-MARKER", "items": {}, "current_round": 3,
                       "history": []}, f, ensure_ascii=False)
        with open(pB, "w", encoding="utf-8") as f:
            json.dump({"task_id": "LOOP-B-MARKER", "items": {}, "current_round": 1,
                       "awaiting_user_confirm": False, "history": []},
                      f, ensure_ascii=False)
        b_before = open(pB, encoding="utf-8").read()
        env = dict(os.environ)
        env["VET_LOOP_STATE_OVERRIDE"] = ov

        def _run_env(args, _env=None):
            return subprocess.run([sys.executable, HARNESS] + args,
                                  capture_output=True, text=True,
                                  env=_env if _env is not None else env)

        # ① 只读动作 status --loop a 读 Loop A（此前读 Loop B）
        p = _run_env(["loop", "status", "--loop", "a", "--workspace", w])
        try:
            data = json.loads(p.stdout)
            ok_status = p.returncode == 0 and data.get("task_id") == "LOOP-A-MARKER"
        except Exception:
            ok_status = False
        check("HAR-F7: loop status --loop a 读 loopA_state.json（非 Loop B）",
              ok_status, f"rc={p.returncode} out={p.stdout[:200]} err={p.stderr[:200]}")

        # ② 写动作 resume --loop a 写 Loop A，Loop B 字节不变
        p2 = _run_env(["loop", "resume", "--loop", "a", "--workspace", w])
        b_after = open(pB, encoding="utf-8").read()
        try:
            a_after = json.load(open(pA, encoding="utf-8"))
            ok_resume = (p2.returncode == 0
                         and a_after.get("awaiting_user_confirm") is True
                         and any(h.get("action") == "resume"
                                 for h in (a_after.get("history") or [])))
        except Exception:
            ok_resume = False
        check("HAR-F7: loop resume --loop a 写 loopA_state.json 且 Loop B 原样不动",
              ok_resume and b_after == b_before,
              f"rc={p2.returncode} b_changed={b_after != b_before} err={p2.stderr[:200]}")

        # ③ start --loop a 不得写 Loop B（start 属 Loop B：用法错误拒收）
        with _ws() as w2, tempfile.TemporaryDirectory() as ov2:
            deck = os.path.join(w2, "f7_deck.pptx")
            with open(deck, "wb") as f:
                f.write(b"not-a-real-pptx")
            env2 = dict(os.environ)
            env2["VET_LOOP_STATE_OVERRIDE"] = ov2
            p3 = _run_env(["loop", "start", "--loop", "a", "--deck", deck,
                           "--workspace", w2, "--actor", "team-lead"], _env=env2)
            wrote_b = os.path.exists(os.path.join(ov2, "loopB_state.json"))
            check("HAR-F7: loop start --loop a 不写 Loop B（用法错误拒收）",
                  p3.returncode != 0 and not wrote_b,
                  f"rc={p3.returncode} wrote_b={wrote_b} "
                  f"out={p3.stdout[:120]} err={p3.stderr[:160]}")


def test_sweep_deck_registry走原子写_HAR_F8():
    """HAR-F8：sweep 写 deck_registry.json 必须走原子写（临时文件 + rename）。

    病灶：裸 open(reg_p, "w") 截断后 json.dump —— 中途崩溃/并发读者会看到半截
    JSON（解析失败 ⇒ 台账被当空/重算）。同包既有范式 = _atomic_write_json。
    判法：monkeypatch _atomic_write_json 做探针，sweep 必须经它写 registry。
    """
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import harness
    with _ws() as w:
        root = os.path.join(w, "decks")
        os.makedirs(root)
        with open(os.path.join(root, "bad.pptx"), "wb") as f:
            f.write(b"not a zip file")   # 门禁会报错，但 sweep 仍须落 deck_registry
        calls = []
        orig = harness._atomic_write_json

        def _spy(path, obj):
            calls.append((os.path.abspath(path), obj))
            return orig(path, obj)

        harness._atomic_write_json = _spy
        try:
            args = types.SimpleNamespace(root=root, hours=1.0, level="P0",
                                         max_decks=1, workspace=w, actor="harness")
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                rc = harness.cmd_sweep(args)
        finally:
            harness._atomic_write_json = orig
        reg_p = os.path.join(w, ".workbuddy", "deck_registry.json")
        hit = any(p == os.path.abspath(reg_p) for p, _ in calls)
        data = {}
        if os.path.isfile(reg_p):
            try:
                data = json.load(open(reg_p, encoding="utf-8"))
            except Exception:
                data = {}
        check("HAR-F8: sweep 写 deck_registry.json 走 _atomic_write_json（原子写）",
              hit and bool(data),
              f"calls={[c[0] for c in calls]} rc={rc} keys={list(data)[:5]}")


def test_trace_report_解析失败行计数报告_HAR_F9():
    """HAR-F9：trace report 对解析失败行不得静默 continue，必须计数并报告。

    病灶：json.loads 失败直接 continue ⇒ 真实失败行被吞，report 看起来"全绿"
    （events_total 少算、也看不出 trace 文件已损坏）。
    判法：往 trace 塞 1 条合法 + 2 条坏行，report 必须报 parse_failures=2 并给出
    「N 行解析失败」提示；合法行仍正常统计（events_total=1）。
    """
    with _ws() as w:
        tp = os.path.join(w, ".workbuddy", "harness_trace.jsonl")
        os.makedirs(os.path.dirname(tp), exist_ok=True)
        with open(tp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"ts": "2026-12-30T10:00:00+08:00", "event": "spawn",
                                "actor": "pedagogy-architect", "detail": {}},
                               ensure_ascii=False) + "\n")
            f.write("{这不是合法 JSON\n")
            f.write('{"ts": "2026-12-30T10:01:00+08:00", "event": \n')
        rc, out, err = run(["trace", "report", "--workspace", w])
        try:
            rep = json.loads(out)
            ok = (rc == 0
                  and rep.get("parse_failures") == 2
                  and "解析失败" in str(rep.get("parse_failures_hint", ""))
                  and rep.get("events_total") == 1)
        except Exception:
            ok = False
        check("HAR-F9: trace report 计数并报告解析失败行（不静默吞行）",
              ok, f"rc={rc} out={out[:300]} err={err[:160]}")


def test_loop_a_批次门与动作共用同一把锁_HAR_F11():
    """HAR-F11：写 Loop A 账本的所有路径必须持**同一把**锁。

    病灶（HAR-F7 引入的连带面）：HAR-F7 把 `--loop a` 的非批次动作改指到
    loop_a.state_file（`<包>/.workbuddy/loopA_state.json`）⇒ 它们与批次门
    (_loop_batch) 写**同一个文件**。但两者的锁不同：
      · cmd_loop 非批次动作 ⇒ _StateLock(w, "a") ⇒ 锁文件 <包>/.workbuddy/loopA_state.json.lock
      · _loop_batch（batch-open/close/gc）⇒ 完全不持锁（裸 _atomic_write_json）
    ⇒ 两个写者互不排斥 ⇒ 并发时后写者用旧快照覆盖先写者（丢更新）；
      且批次门的读-判-写事务也不受保护。

    判法：外部进程排他锁住 Loop A 账本 2 秒，再跑 batch-open --loop a ——
    若批次门与动作共用一把锁，它必须等待（用时 ≥1.5s）；旧实现不持锁，立刻返回。
    """
    with tempfile.TemporaryDirectory() as ov:
        env = dict(os.environ)
        env["VET_LOOP_STATE_OVERRIDE"] = ov   # 把 Loop A 账本重定向到临时目录
        lock_p = os.path.join(ov, "loopA_state.json.lock")
        helper = (
            "import fcntl, sys, time\n"
            "f = open(sys.argv[1], 'a+')\n"
            "fcntl.flock(f.fileno(), fcntl.LOCK_EX)\n"
            "print('LOCKED', flush=True)\n"
            "time.sleep(2.0)\n"
            "fcntl.flock(f.fileno(), fcntl.LOCK_UN)\n"
            "print('RELEASED', flush=True)\n"
        )
        holder = subprocess.Popen([sys.executable, "-c", helper, lock_p],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, env=env)
        rc, err, elapsed = None, "", 0.0
        try:
            first = holder.stdout.readline().strip()
            if first != "LOCKED":
                check("HAR-F11 持锁助手就绪", False,
                      f"line={first!r} err={holder.stderr.read()[:200]}")
            t0 = time.monotonic()
            try:
                p = subprocess.run([sys.executable, HARNESS, "loop", "batch-open",
                                    "--loop", "a", "--actor", "team-lead",
                                    "--note", "HAR-F11 锁检验",
                                    "--files", "scripts/harness.py",
                                    "--workspace", ov],
                                   capture_output=True, text=True, timeout=60, env=env)
                rc, err = p.returncode, p.stderr
            finally:
                elapsed = time.monotonic() - t0
        finally:
            try:
                holder.kill()
            except Exception:
                pass
        check("HAR-F11: 批次门写 Loop A 账本须等待 _StateLock（与 --loop a 动作同一把锁）",
              elapsed >= 1.5,
              f"rc={rc} elapsed={elapsed:.2f}s err={err[:200]}")


def test_defaults_loop标签跟随请求_r25():
    """r25（HAR 自检员遗留②）：`loop defaults --loop a` 输出必须标 `"loop": "A"`。

    病灶：输出里 `"loop": "B"` 硬编码——用户显式 --loop a 却被告知是 B（标签撒谎）。
    诚实边界：defaults_view 数据本身仍来自 loop_b.defaults 段（Loop A 无默认档
    语义）⇒ 修法同时加 `defaults_source` 字段明示来源，不假装「A 有自己的默认档」。
    """
    w = tempfile.mkdtemp(prefix="vtmp_defaults_a_")
    try:
        rc, out, err = run(["loop", "defaults", "--loop", "a", "--workspace", w])
        check("r25: defaults --loop a rc=0", rc == 0, f"rc={rc} err={err[:200]}")
        rep = json.loads(out)
        check("r25: defaults --loop a 输出标 loop=A（不再硬编码 B）",
              rep.get("loop") == "A", f"实得 loop={rep.get('loop')!r}")
        check("r25: defaults_source 明示数据来源段",
              rep.get("defaults_source") == "loop_b.defaults",
              f"实得 defaults_source={rep.get('defaults_source')!r}")
    finally:
        shutil.rmtree(w, ignore_errors=True)


def test_trend_bad_lines_not_silently_dropped_r25():
    """r25（HAR 自检员遗留③a）：trend 对 trace 坏行不得静默丢弃——必须计入 bad_lines。

    病灶：`json.loads` 失败 `continue`（与 _spans_without_envelope 同型）——
    损坏的 trace 行无声消失，趋势报告的「无数据」桶看似干净实则吞了数据。
    """
    w = tempfile.mkdtemp(prefix="vtmp_trend_bad_")
    try:
        os.makedirs(os.path.join(w, ".workbuddy"), exist_ok=True)
        tp = os.path.join(w, ".workbuddy", "harness_trace.jsonl")
        good = {"event": "gate", "ts": "2026-12-31T10:00:00", "actor": "t",
                "detail": {"counts": {"p0": 0, "p1": 0, "note_coverage": 1.0},
                           "deck": "d.pptx"}}
        with open(tp, "w", encoding="utf-8") as f:
            f.write(json.dumps(good, ensure_ascii=False) + "\n")
            f.write("THIS IS NOT JSON {{{\n")            # 坏行：必须被计数
            f.write(json.dumps(good, ensure_ascii=False) + "\n")
        rc, out, err = run(["trend", "--workspace", w])
        check("r25: trend rc=0", rc == 0, f"rc={rc} err={err[:200]}")
        # stdout = JSON + 尾部「趋势报告：…」文本行 ⇒ raw_decode 取首个 JSON 对象
        rep, _ = json.JSONDecoder().raw_decode(out[out.index("{"):])
        check("r25: trend 坏行计入 bad_lines=1（不再静默 continue）",
              rep.get("bad_lines") == 1, f"实得 bad_lines={rep.get('bad_lines')!r}")
        check("r25: 好的 gate 行不受坏行影响（series=2）",
              len(rep.get("series") or []) == 2,
              f"实得 series={len(rep.get('series') or [])}")
    finally:
        shutil.rmtree(w, ignore_errors=True)


def test_spans_without_envelope_bad_lines_visible_r25():
    """r25（HAR 自检员遗留③b）：spawn-信封对账的坏行必须 stderr 可见。

    病灶：`_spans_without_envelope` 坏行 `continue` + 整体 `except: return []`
    双静默——对账「看起来干净」与「对账失败/数据损坏」无法区分。
    修法：坏行计数 + stderr 警告（保留「不阻断收批」语义，可见 ≠ 阻断）。
    """
    import harness as _h
    w = tempfile.mkdtemp(prefix="vtmp_spans_bad_")
    try:
        os.makedirs(os.path.join(w, ".workbuddy"), exist_ok=True)
        tp = os.path.join(w, ".workbuddy", "harness_trace.jsonl")
        rec = {"event": "spawn", "ts": "2026-12-31T10:00:00", "actor": "m",
               "detail": {"task_id": "T1"}}
        with open(tp, "w", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.write("BROKEN LINE ###\n")                 # 坏行
        st = {"batches": {"b1": {"opened_at": "2026-12-31T09:00:00"}}}
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            out = _h._spans_without_envelope(st, w, {}, "b1")
        # spawn 无 envelope_sha256 ⇒ 计入未对账清单（既有语义不回退）
        check("r25: 未对账 spawn 仍被检出（既有语义不回退）",
              len(out) == 1 and out[0]["task_id"] == "T1", f"out={out}")
        check("r25: 坏行 stderr 可见（含计数 1）",
              "1" in err.getvalue() and ("坏行" in err.getvalue() or "损坏" in err.getvalue()),
              err.getvalue()[:200])
    finally:
        shutil.rmtree(w, ignore_errors=True)


# ══════════════════════════ 直跑入口 ══════════════════════════
# ════════════ r27：MACRO-08 gate1 验收 + HAR-F10 闸4.5 接线 ════════════
def _mk_cap_report(w, status, session_checks=None, blockers=None):
    """落一份 capability_report.json（探针报告形态，gate1 第 11 项数据源）。"""
    sub = os.path.join(w, ".workbuddy")
    os.makedirs(sub, exist_ok=True)
    obj = {"schema": "vmp.cc-capability.v1", "platform": "claude-code",
           "probe_level": "declarative", "verdict": "ready", "exit_code": 0,
           "session_checks": session_checks or ["实探 MCP", "实探 skill",
                                                "实探 subagent"],
           "session_checks_status": status,
           "blockers": blockers or []}
    p = os.path.join(sub, "capability_report.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    return p


def test_gate1_能力报告pending_披露不阻断_r27():
    """r27（MACRO-08）：报告 pending（实探未回填）⇒ 第 11 项 ready=true（披露不阻断），
    gate1 rc 与无报告基线一致。"""
    w = tempfile.mkdtemp(prefix="gate1_cap_")
    try:
        rc_base, _, _ = run(["gate1-check", "--workspace", w, "--json"])
        _mk_cap_report(w, "pending")
        rc_p, out_p, err_p = run(["gate1-check", "--workspace", w, "--json"])
        check("pending 报告不改 gate1 rc", rc_p == rc_base,
              f"基线={rc_base} → pending={rc_p}")
        joined = (out_p or "") + (err_p or "")
        check("pending 披露可见（未回填）", "未回填" in joined, joined[-300:])
    finally:
        import shutil
        shutil.rmtree(w, ignore_errors=True)


def test_gate1_能力报告实探fail_阻断_r27():
    """r27（MACRO-08）：submitted 且 session_checks 有 fail ⇒ 第 11 项 ready=false
    （闸1 阻断），输出点名 fail 项。"""
    w = tempfile.mkdtemp(prefix="gate1_fail_")
    try:
        _mk_cap_report(w, "submitted", session_checks=[
            {"key": "mcp", "check": "实探 MCP", "status": "fail",
             "detail": "ppt_describe 超时"}])
        rc, out, err = run(["gate1-check", "--workspace", w, "--json"])
        check("实探 fail ⇒ gate1 rc=1（阻断）", rc == 1, f"rc={rc}")
        joined = (out or "") + (err or "")
        check("输出点名 mcp fail 细节", "ppt_describe 超时" in joined,
              joined[-300:])
    finally:
        import shutil
        shutil.rmtree(w, ignore_errors=True)


def test_闸45_空workspace_fail_closed_r27():
    """r27（HAR-F10）：闸4.5 执行器真跑——enabled=true 且 workspace 无 cases 库
    ⇒ 空库 pass_rate=0 < 阈值 ⇒ rc=1（fail-closed，不静默放行）。"""
    import harness as _h
    w = tempfile.mkdtemp(prefix="gate45_empty_")
    try:
        skipped, rc, note = _h._gate_three_source({"budgets": {}}, w, "all")
        check("闸4.5 空库不 skip（enabled=true 强制）", skipped is False, note)
        check("闸4.5 空库 fail-closed rc=1", rc == 1, f"rc={rc} {note}")
    finally:
        import shutil
        shutil.rmtree(w, ignore_errors=True)


def test_闸45_disabled与低level_跳过_r27():
    """r27（HAR-F10）：enabled=false ⇒ skip+rc=0；level 非 all ⇒ skip（低档不跑）。"""
    import harness as _h
    w = tempfile.mkdtemp(prefix="gate45_skip_")
    try:
        skipped, rc, note = _h._gate_three_source({"budgets": {}}, w, "L2")
        check("level 非 all ⇒ skip", skipped is True and rc == 0, note)
        # enabled=false：monkeypatch _DOMAIN_CFG 指向临时 yaml
        dom = os.path.join(w, "domain_config.yaml")
        with open(dom, "w", encoding="utf-8") as f:
            f.write("three_source_check:\n  enabled: false\n")
        orig = _h._DOMAIN_CFG
        try:
            _h._DOMAIN_CFG = dom
            skipped, rc, note = _h._gate_three_source({"budgets": {}}, w, "all")
            check("enabled=false ⇒ skip+rc=0", skipped is True and rc == 0, note)
        finally:
            _h._DOMAIN_CFG = orig
    finally:
        import shutil
        shutil.rmtree(w, ignore_errors=True)


def test_闸45_主门禁未过不跑_r27():
    """r27（HAR-F10）：主门禁 rc≠0 短路——损坏课件 lint rc=4 短路 ⇒
    trace 无 three_source 事件（闸4.5 不在坏课件上空转）。"""
    w = tempfile.mkdtemp(prefix="gate45_short_")
    try:
        deck = os.path.join(w, "corrupt.pptx")
        with open(deck, "wb") as f:
            f.write(b"this is not a zip file")
        rc, out, err = run(["gate", "--deck", deck, "--hours", "1",
                            "--level", "all", "--workspace", w])
        check("损坏课件 gate rc=4（lint 短路）", rc == 4, f"rc={rc}")
        trace = os.path.join(w, ".workbuddy", "harness_trace.jsonl")
        events = []
        if os.path.exists(trace):
            with open(trace, encoding="utf-8") as f:
                events = [json.loads(line).get("event") for line in f if line.strip()]
        check("主门禁未过 ⇒ trace 无 three_source_*（短路）",
              not any(e and e.startswith("three_source_") for e in events),
              str(events))
    finally:
        import shutil
        shutil.rmtree(w, ignore_errors=True)


def main():
    ap = __import__("argparse").ArgumentParser()
    ap.add_argument("--deck", default="", help="可选：额外跑门禁冒烟的课件路径")
    a = ap.parse_args()
    global DECK
    if a.deck:
        DECK = a.deck

    print("== 回归测试：vet-med-ppt-team harness v3.16.0（pytest 可发现）==")
    # 按定义顺序跑全部 test_*（check() 失败抛 AssertionError，这里逐个捕获继续跑）
    for name, fn in list(globals().items()):
        if not (name.startswith("test_") and callable(fn)):
            continue
        try:
            fn()
        except AssertionError:
            pass          # 已由 check() 记入 FAIL
        except Exception as e:
            FAIL.append(name)
            print(f"  ❌ {name} 用例异常：{type(e).__name__}: {e}")

    print(f"\n通过 {len(PASS)} / 失败 {len(FAIL)}")
    if FAIL:
        print("失败用例：", FAIL)
        return 1
    print("✅ 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
