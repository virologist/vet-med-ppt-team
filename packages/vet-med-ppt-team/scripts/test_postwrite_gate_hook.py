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

风格：unittest + tempfile 自造 fixture；全走真实子进程（python3 -I hook < stdin JSON），
不 mock ooxml_lint——ERROR 夹具是真实 OOXML 缺陷，由 ooxml_lint 真判。
用法：
    python3 scripts/test_postwrite_gate_hook.py
    python3 -m pytest scripts/test_postwrite_gate_hook.py -q
"""
from __future__ import annotations

import hashlib
import json
import os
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


def _run_hook(payload=None, raw=None):
    if not HOOK.exists():
        return subprocess.CompletedProcess([], 127, "", f"缺少 {HOOK.name}")
    data = raw if raw is not None else json.dumps(payload or {}, ensure_ascii=False)
    return subprocess.run([sys.executable, "-I", str(HOOK)], input=data,
                          capture_output=True, text=True, timeout=180)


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
        self.assertEqual(sorted(d["hooks"].keys()), ["PostToolUse"],
                         "本轮只装 PostToolUse（只告警，不做 PreToolUse 强拦截）")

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

    def test_m04_hook_script_and_lint_resolve(self):
        self.assertTrue(HOOK.exists(), "清单指向的 scripts/postwrite_gate_hook.py 不存在")
        self.assertTrue((HERE / "ooxml_lint.py").exists(), "hook 依赖的 ooxml_lint.py 不在同目录")


if __name__ == "__main__":
    unittest.main(verbosity=2)
