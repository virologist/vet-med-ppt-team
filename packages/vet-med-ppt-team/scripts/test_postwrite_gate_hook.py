#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_postwrite_gate_hook.py — 写后门禁 hook 回归测试（r13 用户裁定④B）

H1  非 Bash 工具 / 无关命令 / dry-run / 未 --confirm / 畸形输入 → 零输出 exit 0
H2  命中写盘命令 + 干净课件 → 零输出 exit 0，且课件与目录逐字节不变（只读）
H3  命中写盘命令 + ooxml_lint exit 1（真 ERROR：重复 p:sldId）/ exit 2（zip 损坏）→ stderr 告警 + exit 2
H4  目标解析：--deck / --out / --base+deck_registry.json / --base+--decks 清单 / 相对路径按 cwd
H5  绝不执行被匹配的命令（假 deck_surgery.py 落标记文件）；相似脚本名 / echo 不误命中
H6  hooks/hooks.json 结构：PostToolUse + matcher=Bash + if 白名单 + $CLAUDE_PLUGIN_ROOT + timeout 30–60
H7  沙盒化：替身 linter 与「坏 lxml」目录都建在**用例自己的临时目录**里 ⇒ tearDown 一并回收，
    不往 /tmp 漏垃圾（对抗审查 A 栏复核：mkdtemp 无回收 = 每跑一次泄漏一个目录）
H8  复验无结论必须出声（r14 用户裁定：B2 改判）：ooxml_lint exit 4（运行错误：缺依赖/崩溃/
    检查器异常）· exit 3（目标在复验前已不存在）· 未知退出码（含信号终止负值）⇒
    「复验未完成」告警 exit 2，且必须带出 linter 的真实诊断；同批次的真 ERROR 不得被吞

风格：unittest + tempfile 自造 fixture；全走真实子进程（python3 -I hook < stdin JSON）。
ERROR 夹具是真实 OOXML 缺陷，由**真** ooxml_lint 真判；只有「精确驱动某个退出码」的场景
才用替身 linter（沙盒内复制真 hook + 替换 linter，被测代码始终是真 hook），
且 exit 4 另有**真**来源的集成验证（PYTHONPATH 注入坏 lxml ⇒ 真 linter sys.exit(4)）。
用法：
    python3 scripts/test_postwrite_gate_hook.py
    python3 -m pytest scripts/test_postwrite_gate_hook.py -q
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = HERE / "postwrite_gate_hook.py"
MANIFEST = HERE.parent / "hooks" / "hooks.json"

try:
    from pptx import Presentation
    from pptx.oxml.ns import qn
    PPTX_AVAILABLE = True
except ImportError:
    PPTX_AVAILABLE = False


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _clean_deck(path):
    prs = Presentation()
    prs.slides.add_slide(prs.slide_layouts[1])
    prs.save(str(path))
    return str(path)


def _dup_sldid_deck(path):
    """真 ERROR 夹具：两张页的 p:sldId 共用同一 id → ooxml_lint ID-001（ERROR）→ exit 1。"""
    prs = Presentation()
    prs.slides.add_slide(prs.slide_layouts[1])
    prs.slides.add_slide(prs.slide_layouts[1])
    ids = prs.slides._sldIdLst.findall(qn("p:sldId"))
    ids[1].set("id", ids[0].get("id"))
    prs.save(str(path))
    return str(path)


def _broken_zip(path):
    Path(path).write_bytes(b"PK\x03\x04\x00\x00 not-a-real-zip")
    return str(path)


def _sandbox(base_dir, with_real_lint=False):
    """建 hook 沙盒目录（放在用例自己的临时目录里 ⇒ tearDown 一并清理，不往 /tmp 漏垃圾）。

    with_real_lint=True ⇒ 同时放入**真** ooxml_lint.py 的副本——真退出码的来源必须是
    真 linter（对抗审查 C3：只用替身退出码 ⇒ 缺集成交叉验证）。
    被测对象始终是**整份真 hook 代码**（复制执行），只替换/配置它调用的 linter。
    LINT 路径由 `dirname(abspath(__file__))` 推导 ⇒ 沙盒里放同名文件即生效。
    """
    sandbox = Path(base_dir) / "sandbox"
    (sandbox / "scripts").mkdir(parents=True, exist_ok=True)
    shutil.copy2(HOOK, sandbox / "scripts" / "postwrite_gate_hook.py")
    if with_real_lint:
        shutil.copy2(HERE / "ooxml_lint.py", sandbox / "scripts" / "ooxml_lint.py")
    return sandbox


def _stub_lint(sandbox, rc, stderr_text="检查过程崩溃", out_text=""):
    """在沙盒里放一个**按指定退出码退出**的替身 ooxml_lint（驱动退出码映射）。

    `rc` 可以是单个退出码，也可以是 {文件名片段: 退出码} 映射——后者用于
    「同一次调用里不同课件得到不同裁决」的场合。
    """
    if isinstance(rc, dict):
        rules = "".join(
            f"if {key!r} in sys.argv[-1]:\n    sys.exit({val})\n" for key, val in rc.items())
        body = "import sys\n" + rules + "sys.exit(0)\n"
    else:
        body = ("import sys\n"
                f"sys.stdout.write({out_text!r})\n"
                f"sys.stderr.write({stderr_text!r})\n"
                f"sys.exit({rc})\n")
    (sandbox / "scripts" / "ooxml_lint.py").write_text(
        "# -*- coding: utf-8 -*-\n" + body, encoding="utf-8")
    return sandbox / "scripts" / "postwrite_gate_hook.py"


def _broken_lxml(base_dir):
    """造一个「坏 lxml」目录：放进 PYTHONPATH 后，真 ooxml_lint 的
    `from lxml import etree` 抛 ImportError ⇒ ooxml_lint.py:62-66 走 sys.exit(4)。
    这是**真** exit 4 的一种来源（依赖缺失），不需要替身退出码。"""
    d = Path(base_dir) / "broken_lxml"
    d.mkdir(parents=True, exist_ok=True)
    (d / "lxml.py").write_text("# 故意不提供 etree ⇒ from lxml import etree 抛 ImportError\n",
                               encoding="utf-8")
    return d


def _run_hook(payload=None, raw=None, env=None):
    if not HOOK.exists():
        return subprocess.CompletedProcess([], 127, "", f"缺少 {HOOK.name}")
    data = raw if raw is not None else json.dumps(payload or {}, ensure_ascii=False)
    return subprocess.run([sys.executable, "-I", str(HOOK)], input=data,
                          capture_output=True, text=True, timeout=180, env=env)


@unittest.skipUnless(PPTX_AVAILABLE, "需要 python-pptx")
class TestPostwriteGateHook(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.clean = _clean_deck(Path(self.dir) / "clean.pptx")
        self.broken = _broken_zip(Path(self.dir) / "broken.pptx")
        self.dup = _dup_sldid_deck(Path(self.dir) / "dup.pptx")
        # 批量脚本的课程根：注册表里只有一份坏课件——dry-run 若被误判成写盘就会告警（测试才有效）
        self.base = Path(self.dir) / "base"
        (self.base / ".workbuddy").mkdir(parents=True)
        _broken_zip(self.base / "broken.pptx")
        (self.base / ".workbuddy" / "deck_registry.json").write_text(
            json.dumps({"decks": {"broken.pptx": {}}}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _bash(self, command, cwd=None):
        return _run_hook({"hook_event_name": "PostToolUse", "tool_name": "Bash",
                          "tool_input": {"command": command, "description": "t"},
                          "tool_result": "ok", "cwd": cwd or self.dir})

    def _silent(self, p, msg=""):
        self.assertEqual(p.returncode, 0, f"{msg} rc={p.returncode} err={p.stderr[-400:]}")
        self.assertEqual(p.stdout, "", f"{msg} stdout={p.stdout[-400:]}")
        self.assertEqual(p.stderr, "", f"{msg} stderr={p.stderr[-400:]}")

    # ---------- H1：不该触发的输入一律静默 ----------
    def test_h01_non_bash_tool_silent(self):
        p = _run_hook({"hook_event_name": "PostToolUse", "tool_name": "Read",
                       "tool_input": {"file_path": self.broken}, "cwd": self.dir})
        self._silent(p, "非 Bash 工具")

    def test_h02_unrelated_bash_silent(self):
        for cmd in ("ls -la", "git status", "python3 scripts/verify_deck.py x.pptx --hours 1",
                    "python3 scripts/ooxml_lint.py " + self.broken):
            self._silent(self._bash(cmd), cmd)

    def test_h03_dry_run_and_unconfirmed_silent(self):
        cmds = [
            f"python3 scripts/deck_surgery.py --deck {self.broken} --fix all",       # 无 --apply
            f"python3 scripts/surgery_deck.py --base {self.base} --dry-run",
            f"python3 scripts/inject_notes.py --base {self.base} --dry-run",
            f"python3 scripts/inject_notes.py --base {self.base} --dry-run=true",
            f"python3 scripts/template_migrate.py migrate --deck {self.clean} "
            f"--template {self.clean} --tier T1 --out {self.broken}",                 # 无 --confirm
            f"python3 scripts/template_migrate.py dryrun --deck {self.clean} "
            f"--template {self.clean} --out {self.broken}",
        ]
        for cmd in cmds:
            self._silent(self._bash(cmd), cmd)

    def test_h04_malformed_input_silent(self):
        self._silent(_run_hook(raw="not json at all"), "非 JSON")
        self._silent(_run_hook(raw=""), "空 stdin")
        self._silent(_run_hook(raw="[1,2,3]"), "JSON 非对象")
        self._silent(_run_hook({"tool_name": "Bash", "tool_input": {}}), "无 command")
        self._silent(self._bash(f'python3 scripts/deck_surgery.py --deck "{self.broken} --apply'),
                     "引号不闭合")

    def test_h05_similar_names_not_matched(self):
        sub = Path(self.dir) / "deck_surgery.py"
        sub.mkdir()
        cmds = [
            f"python3 scripts/deck_surgery.py.bak --deck {self.broken} --apply",
            f"python3 scripts/my_deck_surgery.py --deck {self.broken} --apply",
            f"python3 {sub}/other.py --deck {self.broken} --apply",
            f"echo deck_surgery.py --deck {self.broken} --apply",
            f"grep -n deck_surgery.py {self.broken} --apply",
        ]
        for cmd in cmds:
            self._silent(self._bash(cmd), cmd)

    def test_h06_missing_deck_silent(self):
        p = self._bash(f"python3 scripts/deck_surgery.py --deck {self.dir}/nope.pptx --apply")
        self._silent(p, "目标不存在（ooxml_lint exit 3）")

    # ---------- H2：命中 + 干净课件 = 静默且只读 ----------
    def test_h07_apply_on_clean_deck_silent_and_readonly(self):
        before = (sorted(os.listdir(self.dir)), _sha(self.clean))
        p = self._bash(f"python3 scripts/deck_surgery.py --deck {self.clean} --apply")
        self._silent(p, "干净课件")
        self.assertEqual((sorted(os.listdir(self.dir)), _sha(self.clean)), before,
                         "hook 写了文件——必须只读")

    # ---------- H3：真缺陷必须告警 ----------
    def test_h08_broken_zip_warns_exit2(self):
        before = _sha(self.broken)
        p = self._bash(f"python3 scripts/deck_surgery.py --deck {self.broken} --apply")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertEqual(p.stdout, "")
        self.assertIn("写后门禁", p.stderr)
        self.assertIn("broken.pptx", p.stderr)
        self.assertIn("zip", p.stderr)
        self.assertEqual(_sha(self.broken), before, "告警路径也不得写文件")

    def test_h09_ooxml_error_warns_exit2(self):
        before = _sha(self.dup)
        p = self._bash(f"python3 -I scripts/deck_surgery.py --deck={self.dup} --apply")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertIn("写后门禁", p.stderr)
        self.assertIn("dup.pptx", p.stderr)
        self.assertIn("ERROR", p.stderr)
        self.assertEqual(_sha(self.dup), before)

    # ---------- H4：目标解析 ----------
    def test_h10_template_migrate_checks_out_not_deck(self):
        out = _broken_zip(Path(self.dir) / "migrated.pptx")
        p = self._bash(f"python3 scripts/template_migrate.py migrate --deck {self.clean} "
                       f"--template {self.clean} --tier T2 --confirm --out {out}")
        self.assertEqual(p.returncode, 2, p.stderr[-300:])
        self.assertIn("migrated.pptx", p.stderr)
        self.assertNotIn("clean.pptx", p.stderr, "只读输入 deck 不该被复验")

    def test_h11_base_registry_resolves_decks(self):
        base = Path(self.dir) / "course"
        (base / ".workbuddy").mkdir(parents=True)
        _clean_deck(base / "a.pptx")
        _broken_zip(base / "b.pptx")
        (base / ".workbuddy" / "deck_registry.json").write_text(
            json.dumps({"decks": {"a.pptx": {}, "b.pptx": {}}}), encoding="utf-8")
        for script in ("surgery_deck.py", "inject_notes.py"):
            p = self._bash(f"python3 scripts/{script} --base {base}")
            self.assertEqual(p.returncode, 2, f"{script}: {p.stderr[-300:]}")
            self.assertIn("b.pptx", p.stderr)
            self.assertNotIn("a.pptx", p.stderr)

    def test_h12_base_decks_list_file(self):
        base = Path(self.dir) / "course2"
        base.mkdir()
        _clean_deck(base / "a.pptx")
        _broken_zip(base / "b.pptx")
        (base / "list.txt").write_text("a.pptx\n", encoding="utf-8")
        self._silent(self._bash(f"python3 scripts/inject_notes.py --base {base} "
                                f"--decks {base}/list.txt"), "清单只含干净课件")
        (base / "list.txt").write_text("b.pptx\n", encoding="utf-8")
        p = self._bash(f"python3 scripts/inject_notes.py --base {base} --decks {base}/list.txt")
        self.assertEqual(p.returncode, 2, p.stderr[-300:])
        self.assertIn("b.pptx", p.stderr)

    def test_h13_relative_deck_resolved_against_cwd(self):
        p = self._bash("python3 scripts/deck_surgery.py --deck broken.pptx --apply", cwd=self.dir)
        self.assertEqual(p.returncode, 2, p.stderr[-300:])
        self.assertIn("broken.pptx", p.stderr)

    def test_h14_compound_and_wrapped_commands(self):
        cmds = [
            f"python3 scripts/deck_surgery.py --deck {self.clean} && "
            f"python3 scripts/deck_surgery.py --deck {self.broken} --apply",
            f"python3 scripts/deck_surgery.py --deck {self.broken} --apply; echo done",
            f"python3 scripts/deck_surgery.py --deck {self.broken} --apply|tee log.txt",
            f"bash -c 'python3 scripts/deck_surgery.py --deck {self.broken} --apply'",
            f'zsh -lc "python3 scripts/deck_surgery.py --deck {self.broken} --apply"',
        ]
        for cmd in cmds:
            p = self._bash(cmd)
            self.assertEqual(p.returncode, 2, f"{cmd} → {p.stderr[-300:]}")
            self.assertIn("broken.pptx", p.stderr)

    def test_h15_cap_discloses_partial_check(self):
        base = Path(self.dir) / "many"
        base.mkdir()
        rels = []
        for i in range(27):
            rel = f"d{i:02d}.pptx"
            _broken_zip(base / rel)
            rels.append(rel)
        (base / "list.txt").write_text("\n".join(rels) + "\n", encoding="utf-8")
        p = self._bash(f"python3 scripts/inject_notes.py --base {base} --decks {base}/list.txt")
        self.assertEqual(p.returncode, 2, p.stderr[-300:])
        # 覆盖缺口必须走 **stderr**（exit 2 时才回喂给 Claude）；走 stdout 模型看不见
        self.assertIn("超过单次上限", p.stderr, "超上限必须明示，不得静默少查")
        self.assertIn("未覆盖 ≠ 通过", p.stderr)
        # 被上限截断的那几份必须**点名**（它们根本没验过——沉默＝假绿）
        self.assertIn("d25.pptx", p.stderr)
        self.assertIn("d26.pptx", p.stderr)
        # 前 25 份确实验了（全是坏课件 ⇒ 报未通过）
        self.assertIn("d00.pptx", p.stderr)

    def test_h17_bash_c_wrapper_with_cd_is_caught(self):
        """对抗审查 A1：`bash -c "cd X && python3 … --apply"` 早期版本整串留一 token ⇒ 漏检。"""
        sub = Path(self.dir) / "sub"
        sub.mkdir()
        _broken_zip(sub / "corrupt.pptx")
        for cmd in (f'bash -c "cd {sub} && python3 scripts/deck_surgery.py --deck corrupt.pptx --apply"',
                    f"bash -c 'cd {sub} && python3 scripts/deck_surgery.py --deck corrupt.pptx --apply'"):
            p = self._bash(cmd)
            self.assertEqual(p.returncode, 2, f"{cmd} → {p.stderr[-300:]}")
            self.assertIn("corrupt.pptx", p.stderr)

    def test_h18_cd_changes_relative_target_resolution(self):
        """对抗审查 A2：`cd sub && … --deck x.pptx` 的相对路径须按 sub 解析。"""
        sub = Path(self.dir) / "sub2"
        sub.mkdir()
        _broken_zip(sub / "only_here.pptx")
        p = self._bash(f"cd {sub} && python3 scripts/deck_surgery.py --deck only_here.pptx --apply")
        self.assertEqual(p.returncode, 2, p.stderr[-300:])
        self.assertIn("only_here.pptx", p.stderr)

    def test_h19_shell_expansion_is_disclosed_not_silent(self):
        """对抗审查 A3：`--deck $DECK` 静态不可确定 ⇒ 必须出声，不得静默。"""
        p = self._bash("python3 scripts/deck_surgery.py --deck $DECK --apply")
        self.assertEqual(p.returncode, 2, p.stderr[-300:])
        self.assertIn("shell 展开", p.stderr)
        self.assertIn("未覆盖 ≠ 通过", p.stderr)

    def test_h20_last_option_wins_like_argparse(self):
        """对抗审查 A4：同名选项 argparse 取末个 ⇒ 探针也必须取末个。"""
        p = self._bash(f"python3 scripts/deck_surgery.py --deck {self.clean} "
                       f"--deck {self.broken} --apply")
        self.assertEqual(p.returncode, 2, p.stderr[-300:])
        self.assertIn("broken.pptx", p.stderr)

    def test_h21_confirm_equals_form_not_treated_as_confirm(self):
        """对抗审查 A5：`--confirm=1` 被 argparse 判错 ⇒ 命令不会写盘 ⇒ 不必复验。"""
        p = self._bash(f"python3 scripts/template_migrate.py migrate --deck {self.clean} "
                       f"--template {self.clean} --tier T2 --confirm=1 --out {self.broken}")
        self._silent(p, "--confirm=1 不是 argparse 认可的形态")

    def test_h22_quoted_echo_and_ref_argument_not_matched(self):
        """对抗审查 A9：`echo "…"` 与 `--ref scripts/deck_surgery.py` 不得当命令。"""
        cmds = [
            f'echo "python3 scripts/deck_surgery.py --deck {self.broken} --apply"',
            f"python3 scripts/other.py --ref scripts/deck_surgery.py --deck {self.broken} --apply",
            f"grep -rn deck_surgery.py {self.broken}",
        ]
        for cmd in cmds:
            self._silent(self._bash(cmd), cmd)

    # ---------- H8：复验无结论必须出声（r14 用户裁定：B2 改判） ----------
    def _run_in_sandbox(self, hook_path, command, env=None):
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Bash",
                   "tool_input": {"command": command, "description": "t"},
                   "tool_result": "ok", "cwd": self.dir}
        return subprocess.run([sys.executable, "-I", str(hook_path)],
                              input=json.dumps(payload, ensure_ascii=False),
                              capture_output=True, text=True, timeout=180, env=env)

    def test_h23_lint_runtime_error_warns_exit2(self):
        """**真** exit 4（对抗审查 C3：不能只用替身退出码）：把「坏 lxml」目录放进
        PYTHONPATH ⇒ **真** ooxml_lint.py 的 `from lxml import etree` 抛 ImportError ⇒
        ooxml_lint.py:62-66 sys.exit(4)。hook 必须判为「复验未完成」告警 exit 2，
        且**必须把 linter 的真实诊断带出来**（否则只知道「失败」不知道「为何」——
        对抗审查 B2/C2：rc=1/2 分支都打印输出尾部，rc=4 不能比它们差）。"""
        sandbox = _sandbox(self.dir, with_real_lint=True)
        bad_lxml = _broken_lxml(self.dir)
        env = dict(os.environ, PYTHONPATH=str(bad_lxml))
        before = _sha(self.clean)
        p = self._run_in_sandbox(sandbox / "scripts" / "postwrite_gate_hook.py",
                                 f"python3 scripts/deck_surgery.py --deck {self.clean} --apply",
                                 env=env)
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertEqual(p.stdout, "", "告警走 stderr；stdout 模型看不见")
        self.assertIn("写后门禁", p.stderr)
        self.assertIn("clean.pptx", p.stderr)
        self.assertIn("复验未完成", p.stderr)
        # ⚠ 必须**行级**绑定：hook 的页脚静态写着「缺 lxml 时：pip install lxml」，
        #   全局 assertIn("lxml") 会被页脚满足 ⇒ 删掉诊断输出仍假绿（对抗审查 medium）。
        #   真 ooxml_lint 的诊断原文是「⛔ 缺少 lxml 依赖（…）」——只此一处出现。
        diag = [l for l in p.stderr.split("\n") if "缺少 lxml" in l]
        self.assertTrue(diag, f"必须带出 linter 的真实诊断行（⛔ 缺少 lxml 依赖…）：{p.stderr[-400:]}")
        self.assertEqual(_sha(self.clean), before, "告警路径也不得写文件")

    def test_h24_lint_runtime_error_does_not_mask_real_errors(self):
        """同一次调用里两份课件两种裁决，必须**各报各的**。
        断言按**行**绑定文件名↔裁决（对抗审查 C4：全局子串断言会被 uncovered 页脚里的
        「--level ERROR」满足 ⇒ rc=1 被误归入 uncovered 也照样假绿）。"""
        base = Path(self.dir) / "mixed"
        (base / ".workbuddy").mkdir(parents=True)
        shutil.copy2(self.clean, base / "clean.pptx")
        shutil.copy2(self.dup, base / "dup.pptx")
        (base / ".workbuddy" / "deck_registry.json").write_text(
            json.dumps({"decks": {"clean.pptx": {}, "dup.pptx": {}}}), encoding="utf-8")
        sandbox = _sandbox(self.dir)
        hook = _stub_lint(sandbox, {"clean": 4, "dup": 1})
        p = self._run_in_sandbox(hook, f"python3 scripts/surgery_deck.py --base {base}")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        clean_lines = [l for l in p.stderr.split("\n") if "clean.pptx" in l]
        dup_lines = [l for l in p.stderr.split("\n") if "dup.pptx" in l]
        self.assertTrue(clean_lines, f"clean.pptx 必须被点名：{p.stderr[-400:]}")
        self.assertTrue(dup_lines, f"dup.pptx 必须被点名：{p.stderr[-400:]}")
        self.assertTrue(any("复验未完成" in l for l in clean_lines),
                        f"clean.pptx(rc=4) 必须报「复验未完成」：{p.stderr[-400:]}")
        self.assertTrue(any(("ERROR" in l or "ERROR≥1" in l) and "复验未完成" not in l
                            for l in dup_lines),
                        f"dup.pptx(rc=1) 必须报 ERROR 缺陷、不得被当成复验未完成：{p.stderr[-400:]}")

    def test_h25_unknown_exit_code_is_not_silenced(self):
        """未枚举的退出码（42、信号终止的负值……）**不得**静默 exit 0
        （对抗审查 B5：与刚修的 rc=4 同型 fail-open 残余缺口——
        「探测受阻不得洗成通过」，rc 落空分支即洗成「通过」）。"""
        sandbox = _sandbox(self.dir)
        hook = _stub_lint(sandbox, 42, stderr_text="linter 吐了个没定义的码")
        p = self._run_in_sandbox(hook,
                                 f"python3 scripts/deck_surgery.py --deck {self.clean} --apply")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertIn("复验未完成", p.stderr)
        self.assertIn("42", p.stderr, "未知退出码必须点名（否则用户无法定位）")

    def test_h26_missing_target_at_lint_time_is_not_silenced(self):
        """rc=3（课件在复验前已不存在：isfile 过滤与 lint 启动之间的竞态）同样属
        「没验成」⇒ 必须告警，不得静默 exit 0（对抗审查 C1：docstring 曾断言
        「rc=3 在本路径不可达」，实测不成立——文件可在这窗口被删）。
        且必须是**专属文案**（对抗审查 medium：删掉 rc==3 专用分支、被通用 rc!=0
        兜住时，断言仍会通过 ⇒ 专属措辞必须被锁定）。"""
        sandbox = _sandbox(self.dir)
        hook = _stub_lint(sandbox, 3, stderr_text="课件不存在")
        p = self._run_in_sandbox(hook,
                                 f"python3 scripts/deck_surgery.py --deck {self.clean} --apply")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertIn("复验未完成", p.stderr)
        self.assertIn("clean.pptx", p.stderr)
        self.assertIn("目标在复验前已不存在", p.stderr, "rc=3 必须用专属措辞")
        self.assertNotIn("未知退出码", p.stderr, "rc=3 不得退化成通用未知码措辞")
        # rc=3 是「目标不在原处」，不是「复验器坏了」⇒ 指引不得指向排查复验器
        self.assertNotIn("排查复验器", p.stderr)

    def test_h27_exit4_wording_lists_three_sources(self):
        """rc=4 的**专属措辞**必须列出三处来源（缺依赖 / 检查过程崩溃 / 检查器异常），
        且不得退化成通用未知码措辞（对抗审查 medium：删掉 rc==4 分支后行为仍"对"，
        但诊断信息丢了——那正是本轮修复的核心）。"""
        sandbox = _sandbox(self.dir)
        hook = _stub_lint(sandbox, 4, stderr_text="检查器异常，结果不可信（fail-closed）")
        p = self._run_in_sandbox(hook,
                                 f"python3 scripts/deck_surgery.py --deck {self.clean} --apply")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertIn("复验未完成", p.stderr)
        for token in ("依赖缺失", "检查过程崩溃", "检查器异常"):
            self.assertIn(token, p.stderr, f"exit 4 文案必须列出「{token}」来源")
        self.assertNotIn("未知退出码", p.stderr, "rc=4 不得退化成通用未知码措辞")
        self.assertIn("结果不可信", p.stderr)

    def test_h28_missing_linter_script_is_not_reported_as_broken_zip(self):
        """复验器脚本缺失时，Python 解释器返回 exit 2（"can't open file"）——
        与「zip 结构损坏」同码但语义相反：那是「没验成」，不是「检出缺陷」。
        不得把「没验成」说成「检出缺陷」（对抗审查 low）。"""
        sandbox = _sandbox(self.dir)          # 故意**不放** ooxml_lint.py
        hook = sandbox / "scripts" / "postwrite_gate_hook.py"
        p = self._run_in_sandbox(hook,
                                 f"python3 scripts/deck_surgery.py --deck {self.clean} --apply")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertIn("复验未完成", p.stderr)
        self.assertNotIn("zip 结构损坏", p.stderr,
                         "复验器缺失不是 zip 损坏——不得把「没验成」报成「检出缺陷」")
        self.assertIn("ooxml_lint.py", p.stderr, "必须点名复验器脚本")

    def test_h29_mixed_defect_and_incomplete_both_reported(self):
        """bad（dup.pptx rc=1）与 inconclusive（clean.pptx rc=4）并存时，收尾**两句都要在**
        （对抗审查 low：原收尾句只看 bad，把「尚未完成的复验」盖住了）。"""
        base = Path(self.dir) / "mix2"
        (base / ".workbuddy").mkdir(parents=True)
        shutil.copy2(self.clean, base / "clean.pptx")
        shutil.copy2(self.dup, base / "dup.pptx")
        (base / ".workbuddy" / "deck_registry.json").write_text(
            json.dumps({"decks": {"clean.pptx": {}, "dup.pptx": {}}}), encoding="utf-8")
        sandbox = _sandbox(self.dir)
        hook = _stub_lint(sandbox, {"clean": 4, "dup": 1})
        p = self._run_in_sandbox(hook, f"python3 scripts/surgery_deck.py --base {base}")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertIn("请先修复上述 ERROR 再继续", p.stderr)
        self.assertIn("请先完成上述复验再继续", p.stderr)

    def test_h30_signal_killed_linter_is_not_silenced(self):
        """复验器被信号杀死（SIGKILL ⇒ subprocess 返回 -9）同样属「没验成」
        ⇒ 必须告警并点名退出码（对抗审查 B5/agent2：负值从未被实测过）。"""
        sandbox = _sandbox(self.dir)
        (sandbox / "scripts" / "ooxml_lint.py").write_text(
            "# -*- coding: utf-8 -*-\n"
            "import os, signal\n"
            "os.kill(os.getpid(), signal.SIGKILL)\n", encoding="utf-8")
        hook = sandbox / "scripts" / "postwrite_gate_hook.py"
        p = self._run_in_sandbox(hook,
                                 f"python3 scripts/deck_surgery.py --deck {self.clean} --apply")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertIn("复验未完成", p.stderr)
        self.assertIn("-9", p.stderr, "必须点名被信号终止的退出码")

    def test_h31_shell_expansion_in_base_is_not_silenced(self):
        """`--base $PWD/c`（shell 变量未展开）⇒ 目标静态不可确定 ⇒ 必须出声
        （对抗审查 high：r13 存量假绿——真 shell 会展开并真的写盘，hook 却静默 exit 0）。"""
        base = Path(self.dir) / "c"
        (base / ".workbuddy").mkdir(parents=True)
        _broken_zip(base / "x.pptx")
        (base / ".workbuddy" / "deck_registry.json").write_text(
            json.dumps({"decks": {"x.pptx": {}}}), encoding="utf-8")
        p = self._bash(f"python3 scripts/surgery_deck.py --base $PWD/c")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertIn("未覆盖", p.stderr)
        self.assertIn("shell 展开", p.stderr)

    def test_h32_glob_charset_in_deck_path_is_not_silenced(self):
        """字符类/花括号展开（`d[1].pptx`、`course-{1..1}`）同样是 shell 展开
        （对抗审查 medium：`_SHELL_MAGIC` 漏了 `[ ] { }` ⇒ 真 shell 展开成真实课件，
        hook 却静默跳过）。"""
        d = Path(self.dir) / "d"
        d.mkdir()
        _broken_zip(d / "d1.pptx")
        p = self._bash(f"python3 scripts/deck_surgery.py --deck {d}/d[1].pptx --apply")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertIn("未覆盖", p.stderr)
        self.assertIn("shell 展开", p.stderr)

    def test_h33_remediation_command_matches_hook_flags(self):
        """补救指引里的手工复验命令必须带 `--no-geo`——与 hook 实际调用一致
        （对抗审查 low：命令口径漂移会让人手工跑出不同结论）。"""
        sandbox = _sandbox(self.dir)
        hook = _stub_lint(sandbox, 4, stderr_text="检查器异常")
        p = self._run_in_sandbox(hook,
                                 f"python3 scripts/deck_surgery.py --deck {self.clean} --apply")
        self.assertIn("--level ERROR --no-geo", p.stderr,
                      "手工复验命令必须与 hook 的调用口径一致")

    def test_h34_exit2_with_cannot_open_file_is_not_reported_as_broken_zip(self):
        """退出码 2 但 stderr 是「can't open file」⇒ 是**解释器打不开脚本**，
        不是 zip 结构损坏——必须归「复验未完成」（对抗审查 low 的另一半：
        预检只挡「脚本一开始就不存在」，脚本在预检后被删/被换掉仍会走到这条）。"""
        sandbox = _sandbox(self.dir)
        (sandbox / "scripts" / "ooxml_lint.py").write_text(
            "# -*- coding: utf-8 -*-\n"
            "import sys\n"
            "sys.stderr.write(\"python3: can't open file '/x/ooxml_lint.py': "
            "[Errno 2] No such file or directory\\n\")\n"
            "sys.exit(2)\n", encoding="utf-8")
        hook = sandbox / "scripts" / "postwrite_gate_hook.py"
        p = self._run_in_sandbox(hook,
                                 f"python3 scripts/deck_surgery.py --deck {self.clean} --apply")
        self.assertEqual(p.returncode, 2, p.stdout[-300:] + p.stderr[-300:])
        self.assertIn("复验未完成", p.stderr)
        self.assertNotIn("zip 结构损坏", p.stderr,
                         "解释器打不开脚本 ≠ zip 损坏——不得把「没验成」报成「检出缺陷」")

    # ---------- r32 ATOM-01：换行分隔的多行命令不得被 cd 分支吞段 ----------
    def test_h35_newline_separated_write_command_is_caught(self):
        """r32 ATOM-01：shell 视换行为命令分隔符——`cd X\\n写盘命令` 曾被并成一段、
        cd 分支整个 continue 吞掉（静默 fail-open）。"""
        sub = Path(self.dir) / "sub_nl"
        sub.mkdir()
        _broken_zip(sub / "corrupt.pptx")
        p = self._bash(f"cd {sub}\npython3 scripts/deck_surgery.py --deck corrupt.pptx --apply")
        self.assertEqual(p.returncode, 2, p.stderr[-300:])
        self.assertIn("corrupt.pptx", p.stderr)

    def test_h36_newline_split_respects_quotes_and_line_continuation(self):
        """换行切段只对**引号外**换行生效：引号内换行不误伤；反斜杠续行仍是一条命令。"""
        p = self._bash('echo "line1\npython3 scripts/deck_surgery.py --apply"')
        self._silent(p, "引号内换行不得当命令分隔符")
        sub = Path(self.dir) / "sub_cont"
        sub.mkdir()
        _broken_zip(sub / "cont.pptx")
        p2 = self._bash(
            f"cd {sub} && python3 scripts/deck_surgery.py \\\n --deck cont.pptx --apply")
        self.assertEqual(p2.returncode, 2, p2.stderr[-300:])
        self.assertIn("cont.pptx", p2.stderr)

    def test_h37_write_scripts_reject_argparse_abbreviation(self):
        """r32 ATOM-02：写盘脚本必须 `allow_abbrev=False`——`--appl` 曾被 argparse
        当作 `--apply` 接受，而 hook 的精确 token 判据会静默跳过（假绿）。"""
        for name in ("deck_surgery.py", "surgery_deck.py", "inject_notes.py",
                     "template_migrate.py"):
            p = subprocess.run([sys.executable, str(HERE / name), "--hel"],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 2,
                             f"{name} --hel 未被拒（argparse 前缀缩写仍开着）")
            self.assertIn("usage:", p.stderr, f"{name}: {p.stderr[-200:]}")
        p = subprocess.run([sys.executable, str(HERE / "deck_surgery.py"), "--deck",
                            os.path.join(self.dir, "nope.pptx"), "--appl"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 2)
        self.assertIn("unrecognized", p.stderr, "--appl 仍被当成 --apply")

    # ---------- r36 ATOM-04：解释器只在命令位置（echo 假阳性回潮封堵）----------
    def test_h38_unquoted_echo_is_not_a_write_command(self):
        """r36 ATOM-04：未加引号的 `echo python3 scripts/deck_surgery.py … --apply`
        不是命令位置 ⇒ 不得命中（旧 _match 扫到段内任意解释器 token 就判）。"""
        p = self._bash(f"echo python3 scripts/deck_surgery.py --deck {self.broken} --apply")
        self._silent(p, "echo 后的 python3 不是命令位置")
        # 正向：赋值前缀 / env 前缀后的解释器仍须命中（命令位置不丢）
        p2 = self._bash(f"FOO=1 python3 scripts/deck_surgery.py --deck {self.broken} --apply")
        self.assertEqual(p2.returncode, 2, p2.stderr[-200:])
        self.assertIn("broken.pptx", p2.stderr)
        p3 = self._bash(f"env FOO=1 python3 scripts/deck_surgery.py --deck {self.broken} --apply")
        self.assertEqual(p3.returncode, 2, p3.stderr[-200:])

    # ---------- r39 ATOM-05：snapshot.py rollback 写盘路径挂门禁 ----------
    def test_h39_snapshot_rollback_is_guarded(self):
        """r39 ATOM-05：`snapshot.py rollback <deck> <target>` 是 .pptx 写盘路径 ⇒
        写后门禁须复验；非 rollback 子命令（list/snap/status）不写盘 ⇒ 静默。"""
        p = self._bash(f"python3 scripts/snapshot.py rollback {self.broken} abc12345")
        self.assertEqual(p.returncode, 2, p.stderr[-300:])
        self.assertIn("broken.pptx", p.stderr)
        p2 = self._bash(f"python3 scripts/snapshot.py list {self.broken}")
        self._silent(p2, "snapshot list 不是写盘命令")

    # ---------- H5：绝不执行被匹配的命令 ----------
    def test_h16_never_executes_matched_command(self):
        fake = Path(self.dir) / "fake"
        fake.mkdir()
        marker = fake / "marker.txt"
        (fake / "deck_surgery.py").write_text(
            f"open({str(marker)!r}, 'w').write('x')\n", encoding="utf-8")
        p = self._bash(f"python3 {fake}/deck_surgery.py --deck {self.clean} --apply")
        self._silent(p, "假 deck_surgery.py + 干净课件")
        self.assertFalse(marker.exists(), "hook 执行了被匹配的命令——只允许只读复验")


class TestHooksManifest(unittest.TestCase):
    """hooks/hooks.json：包装格式 + 白名单 + 可移植路径 + 超时。"""

    def _load(self):
        self.assertTrue(MANIFEST.exists(), f"缺少 {MANIFEST}")
        return json.loads(MANIFEST.read_text(encoding="utf-8"))

    def test_m01_wrapper_and_event(self):
        d = self._load()
        self.assertIn("hooks", d, "插件 hooks.json 必须是 {description?, hooks:{...}} 包装格式")
        self.assertEqual(sorted(d["hooks"].keys()), ["PostToolUse", "PostToolUseFailure"],
                         "只装 PostToolUse + PostToolUseFailure（只告警，不做 PreToolUse 强拦截）；"
                         "B5 真机实证：失败命令只发 PostToolUseFailure")

    def test_m02_entries_are_bash_command_hooks(self):
        d = self._load()
        groups = d["hooks"]["PostToolUse"]
        self.assertGreaterEqual(len(groups), 1)
        for g in groups:
            self.assertEqual(g.get("matcher"), "Bash")
            for h in g.get("hooks", []):
                self.assertEqual(h.get("type"), "command")
                self.assertIn("$CLAUDE_PLUGIN_ROOT/scripts/postwrite_gate_hook.py",
                              h.get("command", ""), "必须用插件根变量，不得硬编码路径")
                self.assertIn("python3 -I", h.get("command", ""))
                self.assertNotIn(";", h.get("command", ""), "命令里不得串接 shell 片段")
                t = h.get("timeout")
                self.assertIsInstance(t, int)
                self.assertTrue(30 <= t <= 60, f"timeout={t} 超出裁定区间 30–60s")

    def test_m03_if_whitelist_covers_four_writers(self):
        d = self._load()
        groups = d["hooks"]["PostToolUse"]
        ifs = [h.get("if", "") for g in groups for h in g.get("hooks", [])]
        # 官方口径：if = **一条**权限规则（整串 glob），无 && / ||；多个条件 ⇒ 多条 handler。
        for i in ifs:
            self.assertTrue(i.startswith("Bash(") and i.endswith(")"), i)
            self.assertNotIn("&&", i)
            self.assertNotIn("||", i)
            self.assertNotIn(",", i)
        # 四个写课件脚本各一条 handler（粗筛：命中脚本名即唤起；--apply/--confirm/dry-run
        # 的精确判定在 hook 脚本内，见 H3/H10 —— if 只是省进程的开销，不是判据）。
        for name in ("deck_surgery.py", "surgery_deck.py", "inject_notes.py",
                     "template_migrate.py"):
            hits = [i for i in ifs if name in i]
            self.assertEqual(len(hits), 1, f"if 白名单缺 {name}：{ifs}")

    def test_m05_failure_event_mirrors_success_event(self):
        """B5 真机复验：写盘命令**失败**时走 PostToolUseFailure 事件，PostToolUse 不触发。
        只注册 PostToolUse ⇒ 失败场景门禁完全不响＝假绿。两事件必须同规则、同覆盖。"""
        d = self._load()
        self.assertIn("PostToolUseFailure", d["hooks"],
                      "必须注册 PostToolUseFailure：写盘命令非零退出时 Claude Code 只发 "
                      "PostToolUseFailure（B5 真机实证），缺它 ⇒ 失败场景门禁静默＝假绿")
        fail_ifs = [h.get("if", "") for g in d["hooks"]["PostToolUseFailure"]
                    for h in g.get("hooks", [])]
        ok_ifs = [h.get("if", "") for g in d["hooks"]["PostToolUse"]
                   for h in g.get("hooks", [])]
        self.assertEqual(sorted(fail_ifs), sorted(ok_ifs),
                         "两个事件的 if 白名单必须完全一致（同一批写盘脚本，两个事件都守）")
        for name in ("deck_surgery.py", "surgery_deck.py", "inject_notes.py",
                     "template_migrate.py"):
            hits = [i for i in fail_ifs if name in i]
            self.assertEqual(len(hits), 1, f"PostToolUseFailure 缺 {name}：{fail_ifs}")

    def test_m06_failure_event_entries_are_bash_command_hooks(self):
        d = self._load()
        for g in d["hooks"]["PostToolUseFailure"]:
            self.assertEqual(g.get("matcher"), "Bash")
            for h in g.get("hooks", []):
                self.assertEqual(h.get("type"), "command")
                self.assertIn("$CLAUDE_PLUGIN_ROOT/scripts/postwrite_gate_hook.py",
                              h.get("command", ""), "必须用插件根变量，不得硬编码路径")
                self.assertIn("python3 -I", h.get("command", ""))
                t_ = h.get("timeout")
                self.assertIsInstance(t_, int)
                self.assertTrue(30 <= t_ <= 60, f"timeout={t_} 超出裁定区间 30–60s")

    def test_m04_hook_script_and_lint_resolve(self):
        self.assertTrue(HOOK.exists(), "清单指向的 scripts/postwrite_gate_hook.py 不存在")
        self.assertTrue((HERE / "ooxml_lint.py").exists(), "hook 依赖的 ooxml_lint.py 不在同目录")

    def test_m07_snapshot_rollback_whitelisted_both_events(self):
        """r39 ATOM-05：snapshot.py 写后门禁须注册（PostToolUse + PostToolUseFailure 各一条）。"""
        d = self._load()
        for ev in ("PostToolUse", "PostToolUseFailure"):
            ifs = [h.get("if", "") for g in d["hooks"][ev] for h in g.get("hooks", [])]
            hits = [i for i in ifs if "snapshot.py" in i]
            self.assertEqual(len(hits), 1, f"{ev} 缺 snapshot.py 白名单条目：{ifs}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
