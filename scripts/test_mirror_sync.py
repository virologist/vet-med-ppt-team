#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_mirror_sync.py — 「镜像同步纪律」的守卫（v3.27.0 · L-7）

══════════════════════════════════════════════════════════════════════
被守卫的纪律（每条都必须有**能红的反例**，否则本文件形同虚设）：
  D1 排除清单**必须含 `packages`** ⇒ 自复制事故（嵌套 `packages/packages/`）不可能复发
  D2 默认**不做删除传播** ⇒ 镜像多出的文件只报告、不删
  D3 dry-run **不改任何文件** ⇒ 目标文件逐字节不变
  D4 真同步前**有备份** ⇒ 被覆盖的文件留有副本且内容与原文件一致
  D5 真同步后**零差异** ⇒ 根与镜像逐字节一致
  D6 **嵌套防护** ⇒ 脚本执行后不得产出 `packages/packages/`
  r17：MIR-F3（排除目录内残留可见）/ MIR-F4（同步 OSError 非零）/ MIR-F5（备份只留最新 5 份）
       + ENS-F3/F5/F6/F7（见 TestEnsure* 与 TestMirrorFixesR17）

⚠ **本文件绝不污染生产 `packages/vet-med-ppt-team/`**：
  所有用例都在 `tempfile` 造的**沙盒包根**里跑（沙盒自带一个假的 `packages/` 子目录），
  通过 `main(argv, pkg_root=...)` 注入包根 ⇒ 生产目录零写入。
  `TestProductionNotPolluted` 里的 T8 专门断言「生产镜像未被本套件改动」。

运行：
    python3 -m pytest scripts/test_mirror_sync.py -q
    python3 scripts/test_mirror_sync.py          # 直跑（体检第 7 项按此方式）
"""

import ast
import contextlib
import hashlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent

#: 沙盒镜像目录名（与生产一致，便于脚本按同一套逻辑跑）。
MIRROR_NAME = "vet-med-ppt-team"


def _load_ms():
    """按路径加载 mirror_sync 模块（不依赖包内 import 副作用）。"""
    spec = importlib.util.spec_from_file_location(
        "mirror_sync_ut", HERE / "mirror_sync.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["mirror_sync_ut"] = m
    spec.loader.exec_module(m)
    return m


MS = _load_ms()


def _digest(path: Path):
    """文件内容摘要（用于「逐字节不变」断言）。"""
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


class MirrorSandbox:
    """沙盒包根：自带一个假的 `packages/<镜像名>/` 子目录。

    布局：
        <sandbox>/                 ← 包根（源）
            a.txt                 ← 根有、镜像无
            b.txt                 ← 两边都有但内容不同
            same.txt              ← 两边一致
            packages/
                vet-med-ppt-team/  ← 镜像（目标）
                    b.txt         ← 旧内容
                    same.txt      ← 同内容
                    extra.txt     ← 镜像多出（根上没有）
                    stale/old.txt ← 镜像多出的子目录内容
    """

    def __init__(self, tmp: Path):
        self.root = tmp / "pkg"
        self.mirror = self.root / "packages" / MIRROR_NAME
        self.root.mkdir(parents=True)
        self.mirror.mkdir(parents=True)

        (self.root / "a.txt").write_text("A-根\n", encoding="utf-8")
        (self.root / "b.txt").write_text("B-新\n", encoding="utf-8")
        (self.root / "same.txt").write_text("SAME\n", encoding="utf-8")

        (self.mirror / "b.txt").write_text("B-旧\n", encoding="utf-8")
        (self.mirror / "same.txt").write_text("SAME\n", encoding="utf-8")
        (self.mirror / "extra.txt").write_text("EXTRA\n", encoding="utf-8")
        (self.mirror / "stale").mkdir()
        (self.mirror / "stale" / "old.txt").write_text("OLD\n", encoding="utf-8")

        # ★ v3.28.0：版本迭代机制的运行时状态（.versionctl/）
        #   ★★ 收尾修正：`.versionctl/` 已退化为**纯运行时状态**（整体不入库）
        #      · config.json   ← 运行时本地副本
        #      · archive/      ← 归档区（运行时痕迹）
        #      · journal/      ← 操作日志（运行时痕迹）
        #      · bin/          ← **自举锚点**（控制面的固化副本）
        #   ⇒ 整棵都不得进镜像。
        #   策略真源已上移到 `config/version-policy.yaml` ⇒ 那里必须进镜像。
        vc = self.root / ".versionctl"
        vc.mkdir()
        (vc / "config.json").write_text('{"schema_version": 2}\n', encoding="utf-8")
        (vc / "archive" / "20260101-000000").mkdir(parents=True)
        (vc / "archive" / "20260101-000000" / "x.md").write_text("X\n", encoding="utf-8")
        (vc / "journal").mkdir()
        (vc / "journal" / "20260101-000000.jsonl").write_text("{}\n", encoding="utf-8")
        (vc / "bin").mkdir()
        (vc / "bin" / "versionctl.py").write_text("# anchor\n", encoding="utf-8")
        # 策略真源（入库 ⇒ 必须同步进镜像）
        (self.root / "config").mkdir(exist_ok=True)
        (self.root / "config" / "version-policy.yaml").write_text(
            "schema_version: 2\nkeep_recent: 10\n", encoding="utf-8")

    def run(self, argv):
        """跑脚本，返回 (rc, 输出文本)。"""
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = MS.main(argv, pkg_root=str(self.root))
        return rc, buf.getvalue()


class TestMirrorSyncDiscipline(unittest.TestCase):
    """镜像同步纪律守卫（每条判据都有能红的反例）。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="vetmed-mirror-sync-"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        # 每个用例一个独立沙盒 ⇒ 用例之间零互相污染
        self.sandbox_dir = Path(tempfile.mkdtemp(prefix="vetmed-mirror-case-",
                                                 dir=str(self.tmp)))
        self.s = MirrorSandbox(self.sandbox_dir)

    def tearDown(self):
        shutil.rmtree(self.sandbox_dir, ignore_errors=True)

    # ── D1：排除清单必须含 `packages`（防自复制）────────────────
    def test_D1_exclude_list_contains_packages(self):
        """D1：排除清单必须含 `packages`。

        ★ **能红反例**：把 `packages` 从清单里删掉 ⇒ 本用例判红。
          （若清单不含 `packages`，脚本会把镜像目录同步进它自己。）
        """
        self.assertIn(
            "packages", MS.EXCLUDE_PATTERNS,
            "排除清单必须含 `packages`——否则镜像会被同步进它自己"
            "（嵌套 packages/packages/，5.6MB 污染事故）")

    def test_D1b_excluding_packages_prevents_self_copy(self):
        """D1b（能红反例的行为面）：清单含 `packages` ⇒ 遍历时**看不见** packages/。

        反例：若把 `packages` 从清单移除，下面这个断言立刻失败。
        """
        found = MS.iter_files(self.s.root)
        leaked = [r for r in found if r.split(os.sep)[0] == "packages"]
        self.assertEqual(
            leaked, [],
            f"遍历结果里泄漏了 packages/ 下的文件：{leaked}")

    def test_D1c_mirror_dir_never_synced_into_itself(self):
        """D1c：真同步后，镜像里**不得**出现 packages/packages/ 嵌套目录。

        这是事故 ② 的直接行为断言（不是只看清单文本）。
        """
        rc, out = self.s.run(["--confirm"])
        nested = self.s.mirror / "packages"
        self.assertFalse(
            nested.exists(),
            f"同步后产出了嵌套目录 {nested}（自复制事故复发）")
        # 嵌套下也不该有任何内容
        if nested.exists():
            self.assertEqual(list(nested.rglob("*")), [])

    # ── D2：默认不做删除传播 ───────────────────────────────
    def test_D2_default_does_not_delete_extra_files(self):
        """D2：默认模式**不得**删除「镜像多出的文件」，且**必须报告**它。

        ★ **能红反例**：若默认开启删除传播 ⇒ extra.txt 会消失 ⇒ 判红。
        """
        extra = self.s.mirror / "extra.txt"
        stale = self.s.mirror / "stale" / "old.txt"
        self.assertTrue(extra.is_file(), "沙盒前置条件失效：extra.txt 不存在")

        # dry-run（默认）：不得删，且必须报告
        rc, out = self.s.run([])
        self.assertTrue(extra.is_file(), "dry-run 删除了 extra.txt（纪律 D2 被破）")
        self.assertTrue(stale.is_file(), "dry-run 删除了 stale/old.txt（纪律 D2 被破）")
        self.assertIn("extra.txt", out, "dry-run 未报告 extra.txt（纪律 D2 被破）")
        self.assertIn("stale/old.txt", out.replace(os.sep, "/"),
                      "dry-run 未报告 stale/old.txt（纪律 D2 被破）")

        # 真同步（默认，无 --prune）：仍不得删
        rc, out = self.s.run(["--confirm"])
        self.assertTrue(extra.is_file(),
                        "真同步（未加 --prune）删除了 extra.txt（纪律 D2 被破）")
        self.assertTrue(stale.is_file(),
                        "真同步（未加 --prune）删除了 stale/old.txt（纪律 D2 被破）")
        self.assertIn("extra.txt", out,
                      "真同步未报告 extra.txt（纪律 D2 被破）")

    def test_D2b_prune_is_opt_in_and_lists_files_before_deleting(self):
        """D2b：`--prune` 是**显式开关**，默认关闭；开启时须逐条列出待删文件。

        ★ **能红反例**：若 `--prune` 默认开启 ⇒ 上一个用例 D2 就会红。
        """
        # 默认（无 --prune）时，--prune 的效果必须不发生
        rc, out = self.s.run(["--confirm"])
        self.assertTrue((self.s.mirror / "extra.txt").is_file(),
                        "--prune 未显式开启却删了文件（纪律 D2 被破）")
        self.assertIn("默认", out)

        # 显式 --prune + --confirm ⇒ 允许删（证明开关本身有效，不是死代码）
        rc, out = self.s.run(["--confirm", "--prune"])
        self.assertFalse((self.s.mirror / "extra.txt").is_file(),
                         "--prune --confirm 未删除 extra.txt（开关失效）")

    # ── D3：dry-run 不改任何文件 ─────────────────────────────
    def test_D3_dry_run_changes_nothing(self):
        """D3：dry-run 后目标文件**逐字节不变**。

        ★ **能红反例**：若 dry-run 真的写了 ⇒ b.txt 的摘要会变 ⇒ 判红。
        """
        b = self.s.mirror / "b.txt"
        extra = self.s.mirror / "extra.txt"
        before_b = _digest(b)
        before_extra = _digest(extra)
        before_mtime = b.stat().st_mtime_ns

        rc, out = self.s.run([])

        self.assertEqual(_digest(b), before_b,
                         "dry-run 改动了 b.txt 的内容（纪律 D3 被破）")
        self.assertEqual(_digest(extra), before_extra,
                         "dry-run 改动了 extra.txt（纪律 D3 被破）")
        self.assertEqual(b.stat().st_mtime_ns, before_mtime,
                         "dry-run 触碰了 b.txt 的 mtime（纪律 D3 被破）")
        # 新增文件也不该被创建
        self.assertFalse((self.s.mirror / "a.txt").exists(),
                         "dry-run 创建了 a.txt（纪律 D3 被破）")
        # dry-run 发现差异 ⇒ rc=1（CI 可发现漂移）
        self.assertEqual(rc, 1,
                         f"dry-run 发现差异时应 rc=1，实际 {rc}")

    def test_D3b_dry_run_creates_no_backup_dir(self):
        """D3b：dry-run **不得**创建备份目录（备份只在真同步时产生）。

        ★ **能红反例**：若 dry-run 也建备份目录 ⇒ 下面断言判红。
        """
        self.s.run([])
        backups = self.s.root / "packages" / ".mirror_backups"
        self.assertFalse(
            backups.exists(),
            f"dry-run 创建了备份目录 {backups}（纪律 D3 被破）")

    # ── D4：真同步前有备份 ───────────────────────────────────
    def test_D4_backup_exists_and_matches_original(self):
        """D4：真同步前，被覆盖的文件有备份副本，且内容与**原文件**一致。

        ★ **能红反例**：若无备份 ⇒ 断言失败；备份内容若取的是**新**内容
          （而非覆盖前的旧内容）⇒ 摘要不等 ⇒ 判红。
        """
        b = self.s.mirror / "b.txt"
        original = _digest(b)

        rc, out = self.s.run(["--confirm"])

        backups = self.s.root / "packages" / ".mirror_backups"
        self.assertTrue(backups.is_dir(), "真同步未创建备份目录（纪律 D4 被破）")
        # 备份保留相对路径结构
        candidates = list(backups.rglob("b.txt"))
        self.assertTrue(candidates,
                        "备份目录里没有 b.txt 的副本（纪律 D4 被破）")
        backed = _digest(candidates[0])
        self.assertEqual(
            backed, original,
            "备份内容与覆盖前的原文件不一致（纪律 D4 被破：备份没保住旧内容）")
        # 覆盖本身应当生效
        self.assertEqual(_digest(b), _digest(self.s.root / "b.txt"),
                         "b.txt 未被正确覆盖")

    # ── D5：真同步后零差异 ───────────────────────────────────
    def test_D5_real_sync_yields_zero_diff(self):
        """D5：真同步后，根侧受管文件在镜像中**零差异**（沙盒内跑）。

        ⚠ 「零差异」的准确含义：根侧每个受管文件在镜像中都有**逐字节相同**的副本。
          镜像**多出**的文件（extra）默认**保留不删**（纪律 D2），
          故它不属于「必须修」的那一类，单独断言。

        ★ **能红反例**：若同步有漏（漏新增/漏覆盖）⇒ missing/differing 非空 ⇒ 判红。
        """
        rc, out = self.s.run(["--confirm"])
        self.assertEqual(rc, 0, f"真同步后 rc 应为 0，实际 {rc}\n{out}")

        cats, n = MS.verify_with_diff(self.s.root, self.s.mirror)
        self.assertEqual(cats["missing"], [],
                         f"真同步后镜像仍缺文件：{cats['missing']}")
        self.assertEqual(cats["differing"], [],
                         f"真同步后镜像内容仍过期：{cats['differing']}")
        self.assertGreater(n, 0, "受管文件数为 0（沙盒前置条件失效）")
        self.assertIn("零差异", out, "输出未报告「零差异」")

    def test_D5b_prune_sync_reaches_full_zero_difference(self):
        """D5b：加上 `--prune` 后，根与镜像**完全**零差异（含无多余文件）。

        这是「严格零差异」的那一档：extra 也被清掉 ⇒ 两棵树完全一致。

        ★ **能红反例**：若 --prune 未生效 ⇒ extra 非空 ⇒ 判红。
        """
        rc, out = self.s.run(["--confirm", "--prune"])
        self.assertEqual(rc, 0, f"真同步(--prune) 应 rc=0，实际 {rc}\n{out}")

        cats, n = MS.verify_with_diff(self.s.root, self.s.mirror)
        self.assertEqual(cats["missing"], [], "镜像仍缺文件")
        self.assertEqual(cats["differing"], [], "镜像内容仍过期")
        self.assertEqual(cats["extra"], [],
                         f"--prune 后镜像仍有多余文件：{cats['extra']}")
        # 两棵树逐文件集合也必须一致
        self.assertEqual(set(MS.iter_files(self.s.root)),
                         set(MS.iter_files(self.s.mirror)),
                         "--prune 后两棵树的受管文件集合仍不一致")
        self.assertIn("零差异", out, "输出未报告「零差异」")

    def test_D5c_no_diff_means_rc0_and_no_sync_needed(self):
        """D5c：完全同步后（--prune）再跑 dry-run ⇒ rc=0。

        ★ **能红反例**：若 dry-run 总报 rc=1 ⇒ 判红（CI 会被误报）。
        """
        self.s.run(["--confirm", "--prune"])
        rc, out = self.s.run([])
        self.assertEqual(rc, 0,
                         f"已同步状态下 dry-run 应 rc=0，实际 {rc}\n{out}")
        self.assertIn("零差异", out)

    def test_D2c_prune_keeps_dirs_that_exist_in_root(self):
        """D2c：`--prune` 清理空目录时，**不得**删掉「根上也存在」的空目录。

        空目录是包内容的一部分（不是镜像残留）⇒ 删了就是误伤。

        ★ **能红反例**：若清理逻辑不看根侧目录集合 ⇒ 本用例判红。
        """
        # 根与镜像**都**有 emptydir/（根侧是空的 ⇒ 镜像侧也该保留）
        (self.s.root / "emptydir").mkdir()
        (self.s.mirror / "emptydir").mkdir()

        rc, out = self.s.run(["--confirm", "--prune"])
        self.assertTrue(
            (self.s.mirror / "emptydir").is_dir(),
            "--prune 删掉了根上也存在的空目录（误伤包内容）")

    def test_D2d_extra_files_keep_dry_run_rc1_but_sync_rc0(self):
        """D2d：退出码语义必须与「差异分两类」一致（--help 里已写明）。

        · dry-run 且存在「镜像多出」⇒ rc=1（如实报告漂移，CI 可见）
        · 真同步（默认，不删）⇒ rc=0（同步做完了它该做的事）

        ★ **能红反例**：若把 extra 也算成「同步失败」⇒ 真同步会误报 rc=1 ⇒ 判红。
        """
        rc, out = self.s.run([])
        self.assertEqual(rc, 1,
                         f"存在镜像多出文件时 dry-run 应 rc=1，实际 {rc}\n{out}")
        rc, out = self.s.run(["--confirm"])
        self.assertEqual(rc, 0,
                         f"真同步（默认不删）应 rc=0，实际 {rc}\n{out}")
        self.assertIn("保留", out, "输出未说明镜像多出项被保留")

    # ── D6：嵌套防护 ─────────────────────────────────────────
    def test_D6_no_nested_packages_after_sync(self):
        """D6：脚本执行后**不得**产出 packages/packages/ 目录。

        ★ **能红反例**：若排除清单漏了 `packages` ⇒ 嵌套目录出现 ⇒ 判红。
        """
        self.s.run(["--confirm"])
        nested = self.s.mirror / "packages"
        self.assertFalse(nested.exists(),
                         f"同步后出现嵌套目录 {nested}（事故 ② 复发）")
        # 整棵镜像树下都不该有第二层 packages
        for p in self.s.mirror.rglob("packages"):
            self.assertFalse(
                p.is_dir() and p != self.s.mirror,
                f"镜像下出现嵌套 packages 目录：{p}")

    # ── D7：版本迭代机制的运行时状态不进镜像（v3.28.0 新增）─────
    def test_D7_versionctl_runtime_state_not_mirrored(self):
        """D7：`.versionctl/` **整棵**不得进镜像；策略真源在 `config/` 下必须进。

        ★★ v3.28.0 收尾修正（实测踩坑，第 6 个真缺陷的连带项）：
          策略真源已从 `.versionctl/config.json` **上移**到
          `config/version-policy.yaml`（入库 ⇒ 跨版本存活），
          `.versionctl/` 退化为**纯运行时状态**（本地副本 + 日志 + 归档区
          + **自举锚点**）且整体 gitignored。
          ⇒ 镜像排除规则必须同步改成**整体排除 `.versionctl`**，
            否则镜像里会带上「自举锚点里的控制面副本」与本机 journal
            ⇒ ① 分发包泄漏本机操作痕迹 ② 镜像与版本层口径漂移。

        ★ **能红反例**：
          · 若不排除 `.versionctl` ⇒ archive/journal/锚点进镜像 ⇒ 判红；
          · 若把 `config/` 也排掉 ⇒ 策略真源缺失 ⇒ 判红。
        """
        self.s.run(["--confirm"])
        vc_mirror = self.s.mirror / ".versionctl"
        # ① 运行时状态（整棵）不得进镜像
        self.assertFalse(vc_mirror.exists(),
                         "★ `.versionctl/` 是纯运行时状态，不得进镜像")
        # ② 策略真源（已上移到 config/）必须进镜像
        self.assertTrue((self.s.mirror / "config" / "version-policy.yaml").is_file(),
                        "策略真源 config/version-policy.yaml 必须同步进镜像")

    def test_D8_external_agent_runtime_dirs_not_mirrored(self):
        """D8：外部并行写入者的 4 类运行时目录不得进镜像（2026-11-23）。

        ★ 实测背景：跑一次 Agent Harness SOP 后，dry-run 报「需新增 363 个」，
          逐条核对几乎全是 `.harness-kb/`（断点状态）、`.omc/`（会话缓存）、
          `.remember/`（记忆快照）、`receipts/`（工具签名回执）。其中 `.omc/` 与
          `.remember/` 只被**用户级** ~/.config/git/ignore 忽略 ⇒ 本同步器看不到，
          若不硬编码排除，一次 `--confirm` 就会把 363 个本机状态文件塞进分发镜像。

        ★ **能红反例**：从 EXCLUDE_PATTERNS 删掉任一类 ⇒ 该目录进镜像 ⇒ 判红。
        """
        runtime_dirs = {
            ".harness-kb": "_state.json",
            ".omc": "project-memory.json",
            ".remember": "memory-2026-11-23.log",
            "receipts": "receipts.jsonl",
        }
        for d, filename in runtime_dirs.items():
            p = self.s.root / d
            p.mkdir()
            (p / filename).write_text("本机运行状态\n", encoding="utf-8")

        rc, out = self.s.run(["--confirm"])
        self.assertEqual(rc, 0, f"同步应成功：{out}")
        for d, filename in runtime_dirs.items():
            mirrored = self.s.mirror / d
            self.assertFalse(mirrored.exists(),
                             f"★ `{d}/` 是外部写入者运行时状态，不得进镜像（会泄漏本机痕迹）")
        # 正常内容仍须同步（防「为排除而把整棵树都剪掉」的错误修法）
        self.assertTrue((self.s.mirror / "a.txt").is_file(),
                        "正常包内容 a.txt 必须仍被同步")

    # ── D9：.gitignore 与 EXCLUDE_PATTERNS 口径一致（v3.31.5 新增）──────
    def test_D9_gitignore_agrees_with_exclude_patterns(self):
        """D9：同步层排除的「运行时目录」必须在 `.gitignore` 里同样被排掉。

        ★★ v3.31.5 实测病灶：v3.31.4 续批把 `.harness-kb` / `.omc` /
          `.remember` / `receipts` 四类加进了 `mirror_sync.EXCLUDE_PATTERNS`，
          但 `.gitignore` **一条都没补**（该规则原在 `2e55076`，被一次
          `reset --hard` 连带丢弃）⇒ `git status` 直接把 `.harness-kb/` 的
          3 个文件列为 untracked，`git add -A` 会收进版本库，而镜像侧不收
          ⇒ **两侧永久漂移**。`.gitignore` 自身在 02-design/03-code 两节
          反复写「口径必须一致」，却在新增的四类上破了。

        ★ 为什么断言的是**实际忽略行为**而不是「清单里有这个字符串」：
          只查字符串等于把守卫写成恒真的形状检查——`.gitignore` 里存在
          `.harness-kb/` 但被后面的 `!.harness-kb/` 或写错锚点抵消时，
          字符串断言依旧绿。这里用 `git check-ignore`（真实规则求解）判定。

        ★ **能红反例**：
          · 从 `.gitignore` 删掉 `.harness-kb/` ⇒ 该目录不再被忽略 ⇒ 判红；
          · 从 `EXCLUDE_PATTERNS` 删掉某一类 ⇒ 它不必再被 gitignore ⇒
            该目录不在「应同步排除集」内 ⇒ 本用例对它的断言随之消失，
            由 D8 负责抓（两条守卫各守一面，互不替代）。
        """
        gitignore = PKG / ".gitignore"
        self.assertTrue(gitignore.is_file(), "包根 .gitignore 缺失")
        text = gitignore.read_text(encoding="utf-8")

        # 只挑「运行时状态目录」这一类（纯文件模式如 *.pyc / .DS_Store
        # 由既有规则覆盖，不属本次口径对齐的对象）
        runtime_dirs = [p for p in MS.EXCLUDE_PATTERNS
                        if p in (".harness-kb", ".omc", ".remember", "receipts",
                                 ".snapshots")]
        self.assertTrue(runtime_dirs,
                        "EXCLUDE_PATTERNS 里已无运行时目录（D8 与 D9 失去守卫对象）")

        missing = []
        for d in runtime_dirs:
            # ① 静态面：.gitignore 里必须有该目录的忽略行，且**不能被后续
            #    `!` 取反规则抵消**（取反会让前一条忽略失效）
            lines = [ln.strip() for ln in text.splitlines()]
            negated = any(ln in (f"!{d}", f"!{d}/", f"!/{d}", f"!/{d}/")
                          for ln in lines)
            declared = any(ln in (f"{d}/", d, f"/{d}/", f"/{d}")
                           for ln in lines)
            if not declared or negated:
                missing.append(f"{d}（declared={declared} negated={negated}）")
                continue
            # ② 行为面：用真实 git 规则求解，确认目录内文件确实被忽略
            probe = PKG / d / "__d9_probe__"
            # 不落盘：直接问 git 对该路径的判定（不存在也能判）
            r = subprocess.run(["git", "check-ignore", "-q", str(probe)],
                               cwd=str(PKG), capture_output=True, text=True)
            if r.returncode != 0:
                missing.append(f"{d}（git check-ignore 判定为**未忽略**，rc={r.returncode}）")

        self.assertFalse(
            missing,
            "★ 同步层排除了这些运行时目录，`.gitignore` 却没收住 ⇒ "
            "`git add -A` 会收进版本库而镜像不收（两侧永久漂移）：\n  "
            + "\n  ".join(missing))

    def test_D10_tpa_snapshots_not_mirrored(self):
        """D10：tpa workspace_mgr 的 `.snapshots/` 运行产物不得进镜像（r10 实战）。

        ★ 实测背景（2026-12-27 r10）：E2E 跑 tpa inspect/verify 时 workspace_mgr
          在仓库根写 `.snapshots/<课件>/`（基准快照 + manifest.json），不在
          EXCLUDE_PATTERNS ⇒ `--confirm` 把它同步进镜像包（根与镜像各一份，
          batch-close notes 里 10 个 scope 外改动占 4）。收批后被人工双清，
          本用例防复发。

        ★ r11 评审（MIR-F2，P1）扩展：`.harness-runs/` 与 `*.tmp` 同型双漏
          （gitignore 已定性为运行产物，同步层不排 ⇒ 永久漂移）——同用例覆盖。

        ★ **能红反例**：从 EXCLUDE_PATTERNS 删掉任一类 ⇒ 该类进镜像 ⇒ 判红。
        """
        probes = {
            ".snapshots/某课件_工作副本.pptx/manifest.json":
                b"{\"baseline\": true}\n",
            ".snapshots/某课件_工作副本.pptx/f91d80df_20261227_105900.pptx":
                b"PK\x03\x04fake",
            ".harness-runs/taskA/_collapse/collapse_T1.json":
                b"{\"status\": \"confirmed\"}\n",
            "scratch.tmp":
                b"temp",
        }
        for rel, content in probes.items():
            p = self.s.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)

        rc, out = self.s.run(["--confirm"])
        self.assertEqual(rc, 0, f"同步应成功：{out}")
        self.assertFalse((self.s.mirror / ".snapshots").exists(),
                         "★ `.snapshots/` 是 tpa 运行时快照产物，不得进镜像"
                         "（r10 实战泄漏防复发）")
        self.assertFalse((self.s.mirror / ".harness-runs").exists(),
                         "★ `.harness-runs/` 是 loop 运行状态（MIR-F2）")
        self.assertFalse((self.s.mirror / "scratch.tmp").exists(),
                         "★ `*.tmp` 是临时文件（MIR-F2）")
        self.assertTrue((self.s.mirror / "a.txt").is_file(),
                        "正常包内容 a.txt 必须仍被同步")

    def test_D7c_bootstrap_anchor_not_mirrored(self):
        """D7c：**自举锚点**（控制面的固化副本）不得进镜像。

        —— 锚点是本机运行时产物（含绝对路径上下文）⇒ 进分发包等于泄漏。
        """
        self.s.run(["--confirm"])
        self.assertFalse((self.s.mirror / ".versionctl" / "bin").exists(),
                         "自举锚点不得同步进镜像")

    def test_D7d_purge_runtime_cleans_stale_residue(self):
        """D7d：`--purge-runtime` 必须能清理「被排除规则挡掉却仍残留」的文件。

        ★★ v3.28.0 收尾修正（实测踩坑）：
          `--prune` 的删除传播只处理 `extra`（**受管文件集之外**）的项。
          但 `.versionctl/` 这类**被排除规则挡掉**的目录，其残留文件
          （上一轮同步留下的 `.versionctl/config.json`）**根本不在受管集里**
          ⇒ `--prune` **永远清不掉它们** ⇒ 旧版本内容长期滞留在分发包里。

          —— 实测：`mirror_sync --prune` 输出「镜像多出 0 个」，
             但磁盘上镜像里的 `.versionctl/config.json` 仍在。

        ★ **能红反例**：去掉 `find_runtime_residue` 的扫描 ⇒ 残留检不出 ⇒ 判红。
        """
        # 先造出残留：手动在镜像里塞一个「本应被排除」的文件
        residue = self.s.mirror / ".versionctl" / "config.json"
        residue.parent.mkdir(parents=True, exist_ok=True)
        residue.write_text('{"stale": true}\n', encoding="utf-8")

        # ① 必须被检出
        found = MS.find_runtime_residue(self.s.mirror)
        self.assertIn(".versionctl/config.json", found,
                      "★ 运行时残留必须被检出（--prune 清不到它们）")

        # ② --prune 单独用**清不掉**（证明必须有独立机制）
        self.s.run(["--confirm", "--prune"])
        self.assertTrue(residue.exists(),
                        "★ --prune 本就清不掉它（不在受管集里）")

        # ③ --purge-runtime 必须清掉
        rc, out = self.s.run(["--confirm", "--purge-runtime"])
        self.assertFalse(residue.exists(),
                         "★ --purge-runtime 必须清理运行时残留")
        self.assertIn("残留", out, "输出应报告运行时残留")

    def test_D7e_purge_runtime_is_opt_in(self):
        """D7e：运行时残留清理**必须**显式开启（默认只报告、不删）。

        —— 删文件的动作不得成为默认行为（对齐本包「默认 dry-run」纪律）。
        """
        residue = self.s.mirror / ".versionctl" / "config.json"
        residue.parent.mkdir(parents=True, exist_ok=True)
        residue.write_text('{"stale": true}\n', encoding="utf-8")
        self.s.run(["--confirm"])          # 不带 --purge-runtime
        self.assertTrue(residue.exists(),
                        "★ 默认不得删除运行时残留（必须显式 --purge-runtime）")

    def test_D7b_root_side_runtime_state_untouched_by_sync(self):
        """D7b：同步**不得动**根上的运行时状态（只读不写）。

        —— 归档区里有真实产物；若同步把它清掉或搬走，就破坏了归档记录。
        """
        arch = self.s.root / ".versionctl" / "archive" / "20260101-000000" / "x.md"
        before = arch.read_bytes()
        self.s.run(["--confirm", "--prune"])
        self.assertTrue(arch.exists(), "同步不得删除根上的归档产物")
        self.assertEqual(arch.read_bytes(), before,
                         "同步不得改写根上的归档产物")

    # ── 通用：脚本可注入包根 / --help / 退出码 ────────────────
    def test_T7_pkg_root_is_injectable(self):
        """T7：包根**可注入**（测试指向沙盒，生产目录零写入）。

        这是整个测试文件成立的前提 ⇒ 单独钉一条用例。
        """
        rc, out = self.s.run([])
        self.assertIn(str(self.s.root), out,
                      "输出未显示注入的包根（可注入性失效）")
        self.assertIn(str(self.s.mirror), out,
                      "输出未显示注入的镜像路径（可注入性失效）")

    def test_T7b_help_works_and_documents_exit_codes(self):
        """T7b：`--help` 可用，且写明了退出码语义。"""
        buf = io.StringIO()
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stdout(buf):
                MS.main(["--help"])
        self.assertEqual(cm.exception.code, 0, "--help 应以 0 退出")
        text = buf.getvalue()
        for kw in ("--confirm", "--prune", "退出码"):
            self.assertIn(kw, text, f"--help 未说明 {kw}")

    def test_T7c_missing_pkg_root_exits_2(self):
        """T7c：包根不存在 ⇒ rc=2（用法/环境错误），不抛异常。"""
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            rc = MS.main(["--pkg-root", str(self.sandbox_dir / "不存在")])
        self.assertEqual(rc, 2, f"包根不存在应 rc=2，实际 {rc}")

    def test_T7d_dry_run_exit_code_zero_when_already_synced(self):
        """T7d：无差异时 dry-run ⇒ rc=0（差异时 rc=1，见 D3）。

        两条合起来把「0=无差异 / 1=有差异」的退出码语义钉死。
        """
        rc, out = self.s.run(["--confirm", "--prune"])
        self.assertEqual(rc, 0, f"首次真同步应 rc=0，实际 {rc}\n{out}")
        rc, out = self.s.run([])
        self.assertEqual(rc, 0, f"同步后 dry-run 应 rc=0，实际 {rc}\n{out}")


class TestDoctorCommittedParityGuard(unittest.TestCase):
    """T9：体检第 26 项「根 ⇄ 镜像提交态一致性」的**双向**护栏。

    ① 正向：两侧提交态一致 ⇒ rc=0（不得常态性假红）。
    ② 反例：根侧提交了而镜像没跟 ⇒ **必须判红**（能红的反例）。
    ③ 防误伤：仅**工作区**改动（未提交）⇒ 仍判绿
       （「改包但还没同步镜像」是正常开发中间态，不该报警）。

    ⚠ 全程在 `tempfile` 造的**临时 git 仓库**里跑 ⇒ 不碰生产仓库。
    """

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="vetmed-parity-"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _make_repo(self, sync: bool) -> Path:
        """造一个临时 git 仓库：根侧 + 镜像侧。

        sync=True  ⇒ 两侧内容相同（提交态一致）
        sync=False ⇒ 根侧有文件镜像没有（提交态漂移）
        """
        repo = Path(tempfile.mkdtemp(prefix="vetmed-parity-case-", dir=str(self.tmp)))
        self._git(repo, "init", "-q", ".")
        (repo / "scripts").mkdir(parents=True)
        (repo / "packages" / "vet-med-ppt-team" / "scripts").mkdir(parents=True)
        # 体检第 26 项要加载仓库里的 mirror_sync.py
        shutil.copy2(str(HERE / "mirror_sync.py"),
                     str(repo / "scripts" / "mirror_sync.py"))
        shutil.copy2(str(HERE / "mirror_sync.py"),
                     str(repo / "packages" / "vet-med-ppt-team" / "scripts" / "mirror_sync.py"))
        (repo / "doc.txt").write_text("DOC\n", encoding="utf-8")
        if sync:
            (repo / "packages" / "vet-med-ppt-team" / "doc.txt").write_text(
                "DOC\n", encoding="utf-8")
        self._git(repo, "add", "-A")
        self._git(repo, "-c", "user.email=t@t", "-c", "user.name=t",
                  "commit", "-qm", "init")
        return repo

    @staticmethod
    def _git(repo: Path, *args):
        subprocess.run(["git", "-C", str(repo)] + list(args),
                       capture_output=True, check=False)

    def _run_check(self, repo: Path):
        """跑体检第 26 项，返回 (rc, 输出)。"""
        spec = importlib.util.spec_from_file_location(
            "es_parity_ut", HERE / "ensure_settings.py")
        es = importlib.util.module_from_spec(spec)
        sys.modules["es_parity_ut"] = es
        spec.loader.exec_module(es)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = es.check_mirror_committed_parity(str(repo))
        return rc, buf.getvalue()

    def test_T9a_consistent_commit_state_passes(self):
        """T9a：两侧提交态一致 ⇒ rc=0。"""
        repo = self._make_repo(sync=True)
        rc, out = self._run_check(repo)
        self.assertEqual(rc, 0, f"一致时不该判红（rc={rc}）\n{out}")
        self.assertIn("一致", out)

    def test_T9b_drifted_commit_state_fails(self):
        """T9b（能红反例）：根侧提交了、镜像没跟 ⇒ **必须判红**。

        若这项恒绿 ⇒ 「忘记同步 ⇒ 漂移进入发布」的事故就没人拦。
        """
        repo = self._make_repo(sync=False)
        rc, out = self._run_check(repo)
        self.assertNotEqual(rc, 0,
                            f"提交态漂移未判红（第 26 项恒绿 = 假绿）\n{out}")
        self.assertIn("doc.txt", out, "未指出具体漂移文件")

    def test_T9c_worktree_only_edit_does_not_false_red(self):
        """T9c（防误伤）：仅**工作区**改动（未提交）⇒ 仍判绿。

        「改包但还没同步镜像」是**正常开发中间态** ⇒ 不该常态性假红。
        这是本项采用「提交态」而非「工作区」比对的**根本理由**。
        """
        repo = self._make_repo(sync=True)
        # 工作区改根侧 + 新增未跟踪文件，但**不提交**
        (repo / "doc.txt").write_text("EDITED-IN-WORKTREE\n", encoding="utf-8")
        (repo / "untracked.txt").write_text("NEW\n", encoding="utf-8")
        rc, out = self._run_check(repo)
        self.assertEqual(rc, 0,
                         f"仅工作区改动被判红（假红）\n{out}")

    def test_T9d_missing_or_corrupt_mirror_sync_blocks(self):
        """T9d（r12 · ENS-F1）：mirror_sync.py 缺失/损坏 ⇒ 探测受阻**不得**洗成通过。

        病灶：[26] 的 except 分支打印「跳过」return 0 ⇒ 阻断项被静默旁路，
        结论区仍打「✅ 全部通过，可发布」。同文件 [27]/[28] 口径＝
        「探测受阻不得洗成通过（假绿禁令）」。
        """
        for variant, mutate in (
            ("缺失", lambda p: p.unlink()),
            ("语法损坏", lambda p: p.write_text("def broken(:\n", encoding="utf-8")),
        ):
            with self.subTest(variant=variant):
                repo = self._make_repo(sync=True)
                mutate(repo / "scripts" / "mirror_sync.py")
                rc, out = self._run_check(repo)
                self.assertNotEqual(
                    rc, 0,
                    f"mirror_sync.py {variant}仍判绿（探测受阻 fail-open = ENS-F1）\n{out}")
                self.assertIn("无法加载", out)

    def test_T9e_nested_package_in_foreign_git_repo_not_false_red(self):
        """T9e（r12 · 对抗式自审）：包完好但被放进别的 git 仓库子目录时不得误红。

        病灶：旧实现从 `git rev-parse --show-toplevel` 的仓库顶层加载
        `<top>/scripts/mirror_sync.py`——顶层没有该脚本（包在子目录里）⇒
        ENS-F1 的判红把「加载失败」误报成包缺陷（假红）。
        """
        outer = Path(tempfile.mkdtemp(prefix="vetmed-outer-", dir=str(self.tmp)))
        self._git(outer, "init", "-q", ".")
        nested = outer / "nestedpkg"
        (nested / "scripts").mkdir(parents=True)
        shutil.copy2(str(HERE / "mirror_sync.py"),
                     str(nested / "scripts" / "mirror_sync.py"))
        (nested / "doc.txt").write_text("DOC\n", encoding="utf-8")
        self._git(outer, "add", "-A")
        self._git(outer, "-c", "user.email=t@t", "-c", "user.name=t",
                  "commit", "-qm", "init")
        rc, out = self._run_check(nested)
        self.assertEqual(rc, 0,
                         f"嵌套于外部 git 仓库的完好包被误红（假红）\n{out}")


class TestEnsF4ParityBlindspots(unittest.TestCase):
    """r22 ENS-F4：[26] 提交态比对的三漏检形态封堵。

    r11 评审（P2）实证 `git_committed_parity` 三个盲区：
      ① mode 位——ls-tree 记录 `<mode> <type> <sha>`，旧实现只取 sha ⇒
         根侧 100755 / 镜像侧 100644 的同名文件（blob 相同）检不出；
      ② packages/ 直下裸文件——`rel` 为空被静默丢弃 ⇒ 容器污染不可见
         （r2 的 rsync 自复制事故即此家族的目录形态）；
      ③ staged 未提交——只看 HEAD ⇒ 「add 完待 commit」的漂移在
         commit 前的体检里不可见，「可发布」结论超前于真实提交内容。
    全程临时 git 沙盒（同 T9 手法），不碰生产仓库。
    """

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="vetmed-ensf4-"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @staticmethod
    def _git(repo, *args):
        subprocess.run(["git", "-C", str(repo)] + list(args),
                       capture_output=True, check=False)

    @classmethod
    def _commit_all(cls, repo, msg="init"):
        cls._git(repo, "add", "-A")
        cls._git(repo, "-c", "user.email=t@t", "-c", "user.name=t",
                 "commit", "-qm", msg)

    @classmethod
    def _make_repo(cls) -> Path:
        """基线沙盒：根侧 + 镜像侧各一份 mirror_sync.py + 同内容 doc.txt，已提交。"""
        repo = Path(tempfile.mkdtemp(prefix="vetmed-ensf4-case-", dir=str(cls.tmp)))
        cls._git(repo, "init", "-q", ".")
        (repo / "scripts").mkdir(parents=True)
        (repo / "packages" / "vet-med-ppt-team" / "scripts").mkdir(parents=True)
        shutil.copy2(str(HERE / "mirror_sync.py"),
                     str(repo / "scripts" / "mirror_sync.py"))
        shutil.copy2(str(HERE / "mirror_sync.py"),
                     str(repo / "packages" / "vet-med-ppt-team" / "scripts" / "mirror_sync.py"))
        (repo / "doc.txt").write_text("DOC\n", encoding="utf-8")
        (repo / "packages" / "vet-med-ppt-team" / "doc.txt").write_text(
            "DOC\n", encoding="utf-8")
        cls._commit_all(repo)
        return repo

    def _ms(self):
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "ms_ensf4_ut", HERE / "mirror_sync.py")
        _ms = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_ms)
        return _ms

    def _run_check(self, repo):
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "es_ensf4_ut", HERE / "ensure_settings.py")
        es = _ilu.module_from_spec(_spec)
        sys.modules["es_ensf4_ut"] = es
        _spec.loader.exec_module(es)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = es.check_mirror_committed_parity(str(repo))
        return rc, buf.getvalue()

    def test_E4a_mode_bit_drift_detected(self):
        """E4a（漏检①）：同 blob 不同 mode ⇒ 必须检为 differing（旧实现漏检）。"""
        repo = self._make_repo()
        # 根侧 +x、镜像侧保持 644：内容不变 ⇒ sha 相同、mode 不同
        os.chmod(repo / "doc.txt", 0o755)
        self._commit_all(repo, "root-exec-bit")
        ms = self._ms()
        res = ms.git_committed_parity(repo)
        self.assertIn("vet-med-ppt-team", res)
        _, differing, _ = res["vet-med-ppt-team"]
        self.assertIn("doc.txt", differing,
                      f"mode 位漂移（100755 vs 100644）必须检出；实得 differing={differing}")

    def test_E4b_packages_root_stray_reported(self):
        """E4b（漏检②）：packages/ 直下裸文件 ⇒ 必须以 _packages_root 条目报告。"""
        repo = self._make_repo()
        (repo / "packages" / "stray.md").write_text("STRAY\n", encoding="utf-8")
        self._commit_all(repo, "container-stray")
        ms = self._ms()
        res = ms.git_committed_parity(repo)
        self.assertIn("_packages_root", res,
                      f"packages/ 直下裸文件不得静默丢弃；实得 keys={sorted(res)}")
        _, _, extra = res["_packages_root"]
        self.assertIn("stray.md", extra)

    def test_E4c_staged_drift_detected_by_staged_parity(self):
        """E4c（漏检③）：两侧 staged 内容不同（未 commit）⇒ git_staged_parity 必须检出。"""
        repo = self._make_repo()
        (repo / "doc.txt").write_text("ROOT-EDITED\n", encoding="utf-8")
        (repo / "packages" / "vet-med-ppt-team" / "doc.txt").write_text(
            "MIRROR-EDITED\n", encoding="utf-8")
        self._git(repo, "add", "-A")          # staged 但未 commit
        ms = self._ms()
        res = ms.git_staged_parity(repo)
        self.assertIn("vet-med-ppt-team", res,
                      f"staged 漂移必须检出（HEAD 干净但 index 已分叉）；实得 {res}")
        _, differing, _ = res["vet-med-ppt-team"]
        self.assertIn("doc.txt", differing)

    def test_E4d_staged_parity_quiet_on_clean_and_unstaged(self):
        """E4d（防误伤）：无 staged / 仅工作区改动 ⇒ git_staged_parity 不报漂移。"""
        repo = self._make_repo()
        ms = self._ms()
        self.assertEqual(ms.git_staged_parity(repo), {},
                         "干净 index 不得报漂移")
        (repo / "doc.txt").write_text("WORKTREE-ONLY\n", encoding="utf-8")
        self.assertEqual(ms.git_staged_parity(repo), {},
                         "仅工作区改动（未 add）不得报漂移（T9c 同理由）")

    def test_E4e_ensure_blocks_on_staged_drift(self):
        """E4e：ensure [26] 消费 staged 比对——staged 漂移 ⇒ rc=1 且文案点名 staged。"""
        repo = self._make_repo()
        (repo / "doc.txt").write_text("ROOT-EDITED\n", encoding="utf-8")
        (repo / "packages" / "vet-med-ppt-team" / "doc.txt").write_text(
            "MIRROR-EDITED\n", encoding="utf-8")
        self._git(repo, "add", "-A")
        rc, out = self._run_check(repo)
        self.assertNotEqual(rc, 0, "staged 漂移必须阻断（提交将带上漂移）")
        self.assertIn("staged", out.lower(), f"文案必须点名 staged\n{out}")


class TestEnsureSelfDescription(unittest.TestCase):
    """ENS-F5（r17 · v3.32.0）：模块 docstring / 耗时文案必须与真实检查项与行为一致。"""

    @classmethod
    def setUpClass(cls):
        cls.src = (HERE / "ensure_settings.py").read_text(encoding="utf-8")
        cls.doc = ast.get_docstring(ast.parse(cls.src)) or ""

    def test_ENS_F5_docstring_lists_all_item_numbers(self):
        """docstring 的检查项清单必须覆盖 1..28（此前 23 直接跳到 26，缺 24/25/27/28）。"""
        nums = {int(m.group(1)) for m in
                re.finditer(r"^\s{1,3}(\d{1,2})\s+\S", self.doc, re.M)}
        missing = sorted(set(range(1, 29)) - nums)
        self.assertEqual(missing, [],
                         f"模块 docstring 条目清单缺编号：{missing}")

    def test_ENS_F5_item18_docstring_matches_blocking_behavior(self):
        """第 18 项代码实际 return 1（v3.20.0 起阻断），docstring 不得再写「提示·不阻断」。"""
        line18 = next((ln for ln in self.doc.splitlines()
                       if re.match(r"^\s{1,3}18\s", ln)), "")
        self.assertTrue(line18, "docstring 里找不到第 18 项条目")
        self.assertNotIn("提示·不阻断", line18,
                         "第 18 项实际为阻断（return 1），docstring 仍写「提示·不阻断」")
        self.assertIn("阻断", line18)

    def test_ENS_F5_no_governance_doc_mentions_item_11(self):
        """--no-governance 实际跳过 8/9/10/11 四项，docstring 不得只写 8/9/10。"""
        line = next((ln for ln in self.doc.splitlines()
                     if "--no-governance" in ln), "")
        self.assertTrue(line, "docstring 缺 --no-governance 用法说明")
        self.assertIn("11", line,
                      "--no-governance 实际跳过 8/9/10/11 四项，docstring 只写 8/9/10")

    def test_ENS_F5_no_hardcoded_seconds_in_timing_text(self):
        """耗时描述不得写死秒数（实测 --quick 62s / 全量 470s，与旧文案 16s/120s 不符）。"""
        self.assertNotIn("约 120 秒", self.src, "耗时描述写死了「约 120 秒」")
        self.assertNotIn("约 16 秒", self.src, "耗时描述写死了「约 16 秒」")


class TestEnsureCheckIsolation(unittest.TestCase):
    """ENS-F6（r17 · v3.32.0）：main() 28 项检查逐项异常隔离，一项崩溃不得拖垮后续项。"""

    def _load_es(self, name):
        spec = importlib.util.spec_from_file_location(name, HERE / "ensure_settings.py")
        es = importlib.util.module_from_spec(spec)
        sys.modules[name] = es
        spec.loader.exec_module(es)
        return es

    def test_ENS_F6_run_check_isolates_exception(self):
        """_run_check 必须捕获 Exception ⇒ 打印隔离提示并 return 1（不中断后续检查）。"""
        es = self._load_es("es_f6_ut1")
        self.assertTrue(hasattr(es, "_run_check"),
                        "ensure_settings 缺异常隔离助手 _run_check")
        def boom(_path):
            raise RuntimeError("模拟某项崩溃")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = es._run_check(3, boom, "/tmp")
        out = buf.getvalue()
        self.assertEqual(rc, 1, "被隔离的异常必须计为失败（rc=1）")
        self.assertIn("本项异常", out)
        self.assertIn("RuntimeError", out)
        self.assertIn("模拟某项崩溃", out)
        self.assertIn("已隔离", out)
        self.assertIn("后续检查继续", out)
        self.assertEqual(es._run_check(4, lambda: 0), 0,
                         "正常返回必须原样透传")

    def test_ENS_F6_run_check_does_not_swallow_interrupts(self):
        """KeyboardInterrupt / SystemExit 是进程控制流，不得被吞。"""
        es = self._load_es("es_f6_ut2")
        def kb(_path):
            raise KeyboardInterrupt()
        def ex(_path):
            raise SystemExit(2)
        with self.assertRaises(KeyboardInterrupt):
            es._run_check(1, kb, "/tmp")
        with self.assertRaises(SystemExit):
            es._run_check(1, ex, "/tmp")

    def test_ENS_F6_main_wraps_all_28_checks_with_matching_numbers(self):
        """main() 28 处检查必须逐一经 _run_check 编号包裹，且项号↔函数名逐项对齐。"""
        src = (HERE / "ensure_settings.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        main_fn = next(n for n in ast.walk(tree)
                       if isinstance(n, ast.FunctionDef) and n.name == "main")
        found = {}
        for node in ast.walk(main_fn):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "_run_check"
                    and len(node.args) >= 2
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[1], ast.Name)):
                found[node.args[0].value] = node.args[1].id
        expected = {
            1: "guard_settings", 2: "check_version_parity", 3: "check_agents",
            4: "check_judge", 5: "check_all_scripts", 6: "check_single_judge",
            7: "check_regression", 8: "check_active_dir_files",
            9: "check_scratch_expiry", 10: "check_snapshot_size",
            11: "check_bypass_versions", 12: "check_doc_implementation_drift",
            13: "check_federation_sync", 14: "check_version_consistency",
            15: "check_agent_frontmatter", 16: "check_audience_profile",
            17: "check_dangling_script_ref", 18: "check_dead_config_keys",
            19: "check_fallback_drift", 20: "check_handoff_paths",
            21: "check_three_source_single_source",
            22: "check_cross_review_mapping",
            23: "check_domain_binding_residue", 24: "check_stage_order_drift",
            25: "check_harness_fallback_structure",
            26: "check_mirror_committed_parity", 27: "check_yaml_bool_keys",
            28: "check_contracts",
        }
        self.assertEqual(
            found, expected,
            "main() 的 _run_check 项号/函数映射与各检查项 [k/N] 标注不一致")


class TestEnsureUnverifiedPropagation(unittest.TestCase):
    """ENS-F3（r17 · v3.32.0）：「探测受阻/未判」不只第 7 项，逐项进 UNVERIFIED 并透传结论。"""

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "es_f3_ut", HERE / "ensure_settings.py")
        self.es = importlib.util.module_from_spec(spec)
        sys.modules["es_f3_ut"] = self.es
        spec.loader.exec_module(self.es)
        self.tmp = Path(tempfile.mkdtemp(prefix="vetmed-f3-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_ENS_F3_unverified_accumulator_exists_module_level(self):
        self.assertTrue(hasattr(self.es, "UNVERIFIED"),
                        "ensure_settings 缺模块级 UNVERIFIED 清单")
        self.assertIsInstance(self.es.UNVERIFIED, list)

    def test_ENS_F3_probe_blocked_item12_records_unverified(self):
        """第 12 项 doctor 探测受阻 → return 0（原口径）但必须记入 UNVERIFIED。"""
        (self.tmp / "scripts").mkdir(parents=True)
        (self.tmp / "CHANGELOG.md").write_text(
            "声称 `harness.py doctor` 已实现\n", encoding="utf-8")
        (self.tmp / "scripts" / "harness.py").write_text(
            "print('not-json')  # 模拟 doctor 输出不可解析\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            rc = self.es.check_doc_implementation_drift(str(self.tmp))
        self.assertEqual(rc, 0, "探测受阻仍按原口径不阻断（rc=0）")
        self.assertTrue(
            any(isinstance(it, (tuple, list)) and it[0] == 12
                for it in self.es.UNVERIFIED),
            f"文档-实现探测受阻必须写入 UNVERIFIED，实得：{self.es.UNVERIFIED}")

    def test_ENS_F3_missing_probe_input_records_unverified(self):
        """第 19 项缺探测输入（verify_deck.py / visual-rules.yaml）→ return 0 但记未验证。"""
        with contextlib.redirect_stdout(io.StringIO()):
            rc = self.es.check_fallback_drift(str(self.tmp))
        self.assertEqual(rc, 0)
        self.assertTrue(
            any(isinstance(it, (tuple, list)) and it[0] == 19
                for it in self.es.UNVERIFIED),
            f"第 19 项缺探测输入 return 0 ⇒ 必须记入 UNVERIFIED，实得：{self.es.UNVERIFIED}")

    def test_ENS_F3_normal_skip_is_not_unverified(self):
        """正常跳过（非安装态 / 无工作区）不得记入 UNVERIFIED（否则满屏噪音）。"""
        pkg = self.tmp / "pkg"
        for sub in ("scripts", "config", "agents", "references"):
            (pkg / sub).mkdir(parents=True)
        with contextlib.redirect_stdout(io.StringIO()):
            rc = self.es.check_federation_sync(str(pkg))
        self.assertEqual(rc, 0)
        self.assertEqual(self.es.UNVERIFIED, [],
                         "正常跳过（非安装态）不得记入 UNVERIFIED")
        old = os.environ.get("VET_WS")
        os.environ["VET_WS"] = str(self.tmp / "no-such-ws")
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                rc2 = self.es.check_active_dir_files(str(pkg))
        finally:
            if old is None:
                os.environ.pop("VET_WS", None)
            else:
                os.environ["VET_WS"] = old
        self.assertEqual(rc2, 0)
        self.assertEqual(self.es.UNVERIFIED, [],
                         "无工作区（正常跳过）不得记入 UNVERIFIED")

    def test_ENS_F3_final_conclusion_merges_items_with_item7(self):
        """format_final_conclusion 必须合并第 7 项与 UNVERIFIED 清单并逐项列出。"""
        lines = self.es.format_final_conclusion(
            0, {"suites": [], "cases": 0},
            [(12, "文档-实现一致性未判（探测受阻）")])
        blob = "\n".join(lines)
        self.assertNotIn("✅ 全部通过", blob,
                         "有未验证检查项时结论不得写「✅ 全部通过」（假绿）")
        self.assertIn("未验证项", blob)
        self.assertIn("文档-实现一致性未判", blob)
        self.assertIn("未验 ≠ 已验", blob)
        # 旧口径（第 7 项有套件）仍须逐条列出套件并保留原警示语
        lines2 = self.es.format_final_conclusion(
            0, {"suites": ["test_x.py"], "cases": 2}, [])
        blob2 = "\n".join(lines2)
        self.assertIn("test_x.py", blob2)
        self.assertIn("未验 ≠ 已验", blob2)
        # 反向对照：真全绿仍写「✅ 全部通过」
        self.assertIn("✅ 全部通过", "\n".join(
            self.es.format_final_conclusion(0, {"suites": [], "cases": 0}, [])))

    def test_ENS_F3_main_passes_unverified_to_conclusion(self):
        """接线检查：main() 必须把 UNVERIFIED 一并传给 format_final_conclusion()。"""
        src = (HERE / "ensure_settings.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        main_fn = next(n for n in ast.walk(tree)
                       if isinstance(n, ast.FunctionDef) and n.name == "main")
        calls = [n for n in ast.walk(main_fn)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                 and n.func.id == "format_final_conclusion"]
        self.assertTrue(
            any(any(isinstance(a, ast.Name) and a.id == "UNVERIFIED"
                    for a in c.args) for c in calls),
            "main() 必须把 UNVERIFIED 一并传给 format_final_conclusion()")


class TestMirrorFixesR17(unittest.TestCase):
    """r17（v3.32.0）mirror_sync 四项：MIR-F3 / MIR-F4 / MIR-F5 + ENS-F7。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vetmed-mirror-r17-"))
        self.s = MirrorSandbox(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ── ENS-F7：子进程超时（ls-tree / diff -q）─────────────────
    def test_ENS_F7_git_ls_tree_has_timeout_30(self):
        """git ls-tree 必须带 timeout=30（与 ensure 侧 git rev-parse 同口径）。"""
        seen = {}
        def fake_run(cmd, **kw):
            seen["cmd"] = list(cmd)
            seen["kw"] = dict(kw)
            return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")
        orig = MS.subprocess
        MS.subprocess = types.SimpleNamespace(
            run=fake_run, TimeoutExpired=subprocess.TimeoutExpired)
        try:
            MS.git_committed_parity(self.s.root)
        finally:
            MS.subprocess = orig
        self.assertIn("ls-tree", seen.get("cmd", []))
        self.assertEqual(seen.get("kw", {}).get("timeout"), 30,
                         "git ls-tree 必须带 timeout=30（ENS-F7）")

    def test_ENS_F7_git_ls_tree_timeout_is_explicit_not_none(self):
        """ls-tree 超时 = 探测受阻 ⇒ 必须显式抛出（上层判红），不得静默回落 None。"""
        def fake_run(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout") or 30)
        orig = MS.subprocess
        MS.subprocess = types.SimpleNamespace(
            run=fake_run, TimeoutExpired=subprocess.TimeoutExpired)
        try:
            with self.assertRaises(Exception) as cm:
                MS.git_committed_parity(self.s.root)
        finally:
            MS.subprocess = orig
        self.assertIn("超时", str(cm.exception),
                      "ls-tree 超时必须显式抛出（不得静默回落 None）")

    def test_ENS_F7_verify_with_diff_timeout_is_not_green(self):
        """diff -q 超时 ⇒ 不得洗成「一致」：必须计入必须修的差异（按差异判红）。"""
        seen_timeouts = []
        def fake_run(cmd, **kw):
            seen_timeouts.append(kw.get("timeout"))
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout") or 30)
        orig = MS.subprocess
        MS.subprocess = types.SimpleNamespace(
            run=fake_run, TimeoutExpired=subprocess.TimeoutExpired)
        try:
            cats, _n = MS.verify_with_diff(self.s.root, self.s.mirror)
        finally:
            MS.subprocess = orig
        self.assertTrue(seen_timeouts, "verify_with_diff 必须调用 diff -q")
        self.assertTrue(all(t == 30 for t in seen_timeouts),
                        f"diff -q 必须带 timeout=30，实得 {seen_timeouts}")
        self.assertIn("b.txt", cats["differing"],
                      "diff 超时不得洗成一致（必须按差异判红）")
        self.assertIn("same.txt", cats["differing"])

    # ── MIR-F3：被排除目录内部的残留必须可见 ─────────────────────
    def test_MIR_F3_residue_inside_excluded_dir_is_visible(self):
        """被排除目录（.snapshots / __pycache__）内部的残留必须被残留扫描检出。"""
        snap = self.s.mirror / ".snapshots" / "deck" / "manifest.json"
        snap.parent.mkdir(parents=True)
        snap.write_text("{}", encoding="utf-8")
        pyc = self.s.mirror / "scripts" / "__pycache__" / "x.cpython-314.pyc"
        pyc.parent.mkdir(parents=True)
        pyc.write_bytes(b"\x00")
        # REINCLUDE 例外（按设计要进镜像）不是残留
        rein = self.s.mirror / ".workbuddy" / "run_regression.py"
        rein.parent.mkdir(parents=True)
        rein.write_text("# re-included\n", encoding="utf-8")

        found = MS.find_runtime_residue(self.s.mirror)
        self.assertIn(".snapshots/deck/manifest.json", found,
                      "被排除目录内部的残留必须被检出（旧实现不可见）")
        self.assertIn("scripts/__pycache__/x.cpython-314.pyc", found)
        self.assertNotIn(".workbuddy/run_regression.py", found,
                         "REINCLUDE 例外文件按设计进镜像，不得当残留")
        self.assertNotIn("b.txt", found, "正常受管文件不是残留")

    def test_MIR_F3_dry_run_reports_excluded_dir_residue_and_purge_cleans_it(self):
        """干跑必须报出该残留（rc=1）；--purge-runtime 必须能真清掉它。"""
        snap = self.s.mirror / ".snapshots" / "deck" / "manifest.json"
        snap.parent.mkdir(parents=True)
        snap.write_text("{}", encoding="utf-8")
        rc0, out0 = self.s.run([])
        self.assertIn(".snapshots/deck/manifest.json", out0,
                      "干跑未报出被排除目录内的残留")
        self.assertEqual(rc0, 1, "干跑发现残留应 rc=1（如实报告漂移）")
        self.assertTrue(snap.is_file(), "干跑不得删除任何文件")
        rc, out = self.s.run(["--confirm", "--purge-runtime"])
        self.assertFalse(snap.exists(),
                         "被排除目录内的残留必须能被 --purge-runtime 清理")

    # ── MIR-F4：主同步路径 OSError 零防护 ───────────────────────
    def test_MIR_F4_sync_oserror_reports_and_exits_nonzero(self):
        """复制/备份中途 OSError ⇒ 明确报错 + 非零退出（不得把半成品当成功）。"""
        orig = MS.shutil.copy2
        def boom(*_a, **_kw):
            raise OSError(28, "No space left on device")
        MS.shutil.copy2 = boom
        try:
            out_buf, err_buf = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out_buf), \
                    contextlib.redirect_stderr(err_buf):
                rc = MS.main(["--confirm"], pkg_root=str(self.s.root))
        finally:
            MS.shutil.copy2 = orig
        out = out_buf.getvalue() + err_buf.getvalue()
        self.assertNotEqual(rc, 0,
                            "同步中途 OSError 必须非零退出（不得当成功）")
        self.assertIn("同步中断", out,
                      "OSError 必须显式报告中断原因")
        self.assertIn("No space left on device", out)

    # ── MIR-F5：.mirror_backups 有界（方案 A · N=5）──────────────
    def _seed_old_backups(self, n=8):
        bdir = self.s.root / "packages" / ".mirror_backups"
        bdir.mkdir(parents=True, exist_ok=True)
        names = [f"2025010{i}-00000{i}" for i in range(1, n + 1)]
        for name in names:
            d = bdir / name
            d.mkdir()
            (d / "old.txt").write_text(name, encoding="utf-8")
        return bdir, names

    def test_MIR_F5_backup_retention_keeps_latest_five(self):
        """同步后时间戳备份目录只保留最新 5 份；非备份项绝不删；审计输出可读。"""
        bdir, names = self._seed_old_backups(8)
        # 非备份项（名字不合时间戳格式 / 普通文件）⇒ 一律跳过，绝不删
        manual = bdir / "manual-notes"
        manual.mkdir()
        (manual / "keep.txt").write_text("keep", encoding="utf-8")
        (bdir / "README.txt").write_text("handmade", encoding="utf-8")

        rc, out = self.s.run(["--confirm"])

        remaining_ts = sorted(p.name for p in bdir.iterdir()
                              if p.is_dir() and MS.BACKUP_TS_RE.match(p.name))
        self.assertEqual(len(remaining_ts), 5,
                         f"备份目录必须只保留最新 5 份，实得 {remaining_ts}")
        # 本轮同步新建了 1 份（b.txt 被覆盖前备份）⇒ 保留的是最新 4 个旧备份 + 新备份
        for old in names[:4]:
            self.assertNotIn(old, remaining_ts, f"旧备份 {old} 应已清理")
        for old in names[4:]:
            self.assertIn(old, remaining_ts, f"较新备份 {old} 应保留")
        self.assertTrue((manual / "keep.txt").is_file(),
                        "非备份目录绝不能被删")
        self.assertTrue((bdir / "README.txt").is_file(),
                        "非备份文件绝不能被删")
        self.assertIn("删除", out, "审计输出须报告删除了几个")
        self.assertIn("保留", out, "审计输出须报告保留了哪些")
        for kept in remaining_ts:
            self.assertIn(kept, out, f"审计输出须列出保留的备份 {kept}")

    def test_MIR_F5_no_backup_prune_switch_disables_cleanup(self):
        """--no-backup-prune 显式开关：关闭后一个旧备份都不删。"""
        bdir, names = self._seed_old_backups(8)
        rc, out = self.s.run(["--confirm", "--no-backup-prune"])
        for name in names:
            self.assertTrue((bdir / name).is_dir(),
                            f"--no-backup-prune 关闭清理后 {name} 不得被删")
        self.assertIn("关闭", out, "关闭清理须在输出中明示")

    def test_MIR_F5_help_documents_backup_prune_switch(self):
        buf = io.StringIO()
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stdout(buf):
                MS.main(["--help"])
        self.assertIn("--no-backup-prune", buf.getvalue(),
                      "--help 未说明禁用备份清理的显式开关")


class TestProductionNotPolluted(unittest.TestCase):
    """T8：本套件**绝不**污染生产 `packages/vet-med-ppt-team/`。

    用例全程只写 tempfile 沙盒；这里额外把生产的镜像目录快照下来对比，
    把「测试不得污染生产」这条纪律变成**可执行**的断言。
    """

    def test_T8_production_mirror_untouched(self):
        prod = PKG / "packages" / MIRROR_NAME
        if not prod.is_dir():
            self.skipTest("生产镜像目录不存在（未安装镜像），跳过")

        def snapshot():
            out = {}
            for p in sorted(prod.rglob("*")):
                if p.is_file():
                    out[str(p.relative_to(prod))] = _digest(p)
            return out

        before = snapshot()

        # 在沙盒里跑一整套（新增 + 覆盖 + 删除传播全开）
        tmp = Path(tempfile.mkdtemp(prefix="vetmed-mirror-prod-guard-"))
        try:
            s = MirrorSandbox(tmp)
            s.run(["--confirm"])
            s.run(["--confirm", "--prune"])
            s.run([])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        after = snapshot()
        self.assertEqual(
            before, after,
            "生产镜像目录被本测试套件改动了（纪律被破）")


if __name__ == "__main__":
    unittest.main(verbosity=2)
