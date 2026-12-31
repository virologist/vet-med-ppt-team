#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_regression_parallel.py — 体检第 7 项（check_regression）并行化回归测试（r19 ENS-F2）。

T1  jobs/串行豁免清单加载器：yaml 缺失/坏值 ⇒ 回退保守默认（jobs=1 旧行为）+ stderr 告警。
T2  yaml 并行度：jobs=3 ⇒ 全过且汇总行内 name=rc 尾巴顺序 == 套件排序（原序聚合）。
T3  split_groups 纯函数 + 豁免清单端到端（racy 夹具：真并发会留 OVERLAP 记录）。
T4  并行 vs 串行判定一致（同一批假套件，两模式阻断结论同）。
T5  并行下超时仍判 REG_TIMEOUT（不假红）且进未验证累加器。
T6  并行下真失败仍阻断（REG_FAIL 不被并行洗白）。

运行：
    python3 scripts/test_regression_parallel.py
    python3 -m pytest scripts/test_regression_parallel.py -q
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.dirname(HERE)

# 按路径加载 ensure_settings（与 test_dead_config_disposition 同款范式）——
# ⚠ r17 教训：被测模块会被测试单独复制到临时目录后按路径加载 ⇒ 导入期零依赖。
sys.path.insert(0, HERE)
import ensure_settings as es  # noqa: E402


def _fresh():
    """重置模块级未验证累加器（check_regression 会写它；用例间互不污染）。"""
    es.REGRESSION_UNVERIFIED["suites"] = []
    es.REGRESSION_UNVERIFIED["cases"] = 0
    return es


# ── 假套件模板（check_regression 用 [sys.executable, t] 直跑 ⇒ 任意脚本皆可）──
_SLOW = """#!/usr/bin/env python3
import time, unittest
time.sleep(0.8)
class T(unittest.TestCase):
    def test_ok(self):
        self.assertTrue(True)
if __name__ == '__main__':
    unittest.main(verbosity=0)
"""
_FAST = """#!/usr/bin/env python3
import unittest
class T(unittest.TestCase):
    def test_ok(self):
        self.assertTrue(True)
if __name__ == '__main__':
    unittest.main(verbosity=0)
"""
_FAIL = """#!/usr/bin/env python3
import unittest
class T(unittest.TestCase):
    def test_bad(self):
        self.fail('probe failure')
if __name__ == '__main__':
    unittest.main()
"""
_SLOW3 = """#!/usr/bin/env python3
import time, unittest
time.sleep(3.0)
class T(unittest.TestCase):
    def test_ok(self): self.assertTrue(True)
if __name__ == '__main__':
    unittest.main(verbosity=0)
"""
# 串行豁免实验台：两个套件争同一把 flock；真并发时留下 OVERLAP 记录。
_RACY = """#!/usr/bin/env python3
import fcntl, os, time
lock_path = os.environ['RACY_LOCK']
f = open(lock_path, 'a+')
fcntl.flock(f, fcntl.LOCK_EX)
body = open(lock_path).read()
if 'IN_CRIT' in body:
    open(lock_path, 'a').write('OVERLAP\n')
open(lock_path, 'a').write('IN_CRIT\n')
time.sleep(0.3)
fcntl.flock(f, fcntl.LOCK_UN)
open(lock_path, 'a').write('EXIT\n')
print('racy ok')
"""


class _Lab(unittest.TestCase):
    """夹具：临时 expert_dir + 假套件 + 可选 config/harness.yaml。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "pkg")
        os.makedirs(os.path.join(self.root, "scripts"), exist_ok=True)
        _fresh()

    def tearDown(self):
        self.tmp.cleanup()

    def _suite(self, name, body):
        path = os.path.join(self.root, "scripts", name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
        return path

    def _cfg(self, loop_a_extra):
        """写最小 harness.yaml（只含 loop_a 相关键）。"""
        os.makedirs(os.path.join(self.root, "config"), exist_ok=True)
        lines = ["loop_a:"]
        for k, v in loop_a_extra.items():
            lines.append("  %s: %s" % (k, v))
        with open(os.path.join(self.root, "config", "harness.yaml"), "w",
                  encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def _run_check7(self):
        """跑体检第 7 项，返回 (rc, stdout, stderr)。"""
        import contextlib
        buf_out, buf_err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
            rc = es.check_regression(self.root)
        return rc, buf_out.getvalue(), buf_err.getvalue()


class TestJobsLoader(unittest.TestCase):
    """T1：jobs/串行豁免清单两个加载器的回退与坏值纪律。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        _fresh()

    def tearDown(self):
        self.tmp.cleanup()

    def _cfg(self, loop_a_extra):
        os.makedirs(os.path.join(self.root, "config"), exist_ok=True)
        lines = ["loop_a:"]
        for k, v in loop_a_extra.items():
            lines.append("  %s: %s" % (k, v))
        with open(os.path.join(self.root, "config", "harness.yaml"), "w",
                  encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def test_jobs_fallback_default_1_when_yaml_missing(self):
        jobs, src = es.load_regression_parallel_jobs(self.root)
        self.assertEqual(1, jobs, "yaml 缺失 ⇒ 回退 1（旧行为全串行）")
        self.assertEqual("default", src)

    def test_jobs_fallback_on_bad_values(self):
        for bad in ("0", "-2", "abc", "null"):
            self._cfg({"regression_parallel_jobs": bad})
            jobs, src = es.load_regression_parallel_jobs(self.root)
            self.assertEqual(1, jobs, "坏值 %r ⇒ 回退 1（保守）" % bad)
            self.assertEqual("default", src)
            os.remove(os.path.join(self.root, "config", "harness.yaml"))

    def test_jobs_yaml_roundtrip(self):
        self._cfg({"regression_parallel_jobs": 4})
        jobs, src = es.load_regression_parallel_jobs(self.root)
        self.assertEqual(4, jobs)
        self.assertEqual("yaml", src)

    def test_serial_suites_fallback_is_default_ledger(self):
        names, src = es.load_regression_serial_suites(self.root)
        self.assertEqual("default", src)
        self.assertTrue(len(names) >= 1, "回退清单非空（保守默认）")
        self.assertTrue(all(n.endswith(".py") for n in names),
                        "清单条目必须是套件 basename")


class TestSplitGroups(unittest.TestCase):
    """T3：split_groups 纯函数——串行豁免清单 ⇒ (serial_group, parallel_group)。"""

    def test_split_basic(self):
        suites = ["/x/scripts/test_a.py", "/x/scripts/test_b.py", "/x/scripts/test_c.py"]
        serial, par = es.split_groups(suites, {"test_b.py"})
        self.assertEqual(["/x/scripts/test_b.py"], serial)
        self.assertEqual(["/x/scripts/test_a.py", "/x/scripts/test_c.py"], par)

    def test_split_empty_ledger(self):
        suites = ["/x/scripts/test_a.py", "/x/scripts/lab_test_b.py"]
        serial, par = es.split_groups(suites, set())
        self.assertEqual(suites, serial)
        self.assertEqual([], par, "清单为空 ⇒ 全部归串行组（jobs=1 语义）")
        self.assertNotIn("/x/scripts/test_b.py", par)

    def test_split_names_not_in_suites_are_ignored(self):
        suites = ["/x/scripts/test_a.py"]
        serial, par = es.split_groups(suites, {"test_ghost.py"})
        self.assertEqual([], serial)
        self.assertEqual(suites, par)


class TestCheckRegressionParallel(_Lab):
    """T2/T4/T5/T6/T7：check_regression 并行行为端到端（真子进程，无 mock）。"""

    def _write_cfg(self, jobs=None, serial=None, timeout=None):
        extra = {}
        if jobs is not None:
            extra["regression_parallel_jobs"] = jobs
        if timeout is not None:
            extra["regression_timeout_s"] = timeout
        self._cfg(extra)
        if serial:
            p = os.path.join(self.root, "config", "harness.yaml")
            with open(p, "a", encoding="utf-8") as f:
                f.write("  regression_serial_suites:\n")
                for n in serial:
                    f.write("    - %s\n" % n)

    def test_t2_parallel_order_preserved_and_all_pass(self):
        """T2：jobs=3 ⇒ 全过且汇总行内 name=rc 尾巴顺序 == 套件排序（原序聚合）。"""
        for n in ("test_a_slow.py", "test_b_fast.py", "test_c_fast.py",
                  "test_d_fast.py"):
            self._suite(n, _SLOW if "slow" in n else _FAST)
        self._write_cfg(jobs=3)
        rc, out, err = self._run_check7()
        self.assertEqual(0, rc, out[-500:] + err[-300:])
        # 通过分支只有一行汇总：[7/N] ✓ 回归测试通过（4/4 套件：a=rc=0 b=rc=0 …）
        summary = [ln for ln in out.splitlines() if "回归测试通过" in ln]
        self.assertEqual(1, len(summary), out[-500:])
        tails = summary[0].split("套件：", 1)[1].rstrip("） ").split()
        order_in_report = [x.split("=", 1)[0] for x in tails]
        self.assertEqual(["test_a_slow.py", "test_b_fast.py", "test_c_fast.py",
                          "test_d_fast.py"], order_in_report,
                         "汇总行内尾巴顺序必须 == 套件排序（原序聚合，不随完成序漂移）")
        self.assertEqual(0, len(es.REGRESSION_UNVERIFIED["suites"]),
                         "全过 ⇒ 无未验证套件")

    def test_t4_parallel_vs_serial_equivalence(self):
        """T4：同一批假套件，jobs=3 与 jobs=1 的阻断结论一致。"""
        for n in ("test_a.py", "test_b.py", "test_c.py"):
            self._suite(n, _FAST)
        self._suite("test_f.py", _FAIL)
        self._write_cfg(jobs=1)
        rc1, out1, _ = self._run_check7()
        _fresh()
        self._write_cfg(jobs=3)
        rc3, out3, _ = self._run_check7()
        self.assertEqual(rc1, rc3, "两种模式阻断结论必须一致")

    def test_t5_timeout_still_REG_TIMEOUT_in_parallel(self):
        """T5：并行下超时仍判 REG_TIMEOUT（不假红），且进未验证累加器。"""
        self._suite("test_slow3.py", _SLOW3)
        self._write_cfg(jobs=2, timeout=1)
        rc, out, err = self._run_check7()
        # ⚠ 现行口径（v3.31.3 b2026111715 翻转）：REGRESSION_SKIP_BLOCKS_RELEASE=True
        #   ⇒ 超时/skip/环境受限都 rc=1 **阻断**（同时进未验证累加器，结论降级）。
        #   本用例守的是「不假红」：判定必须走**超时**通道（非 REG_FAIL）。
        self.assertEqual(1, rc, "现行口径：超时/skip/环境受限即阻断（v3.31.3）")
        joined = out + err
        self.assertIn("超时未跑完", joined, "判定必须走超时通道（不得假红成失败）")
        self.assertNotIn("回归测试失败", joined, "超时不得被判成 REG_FAIL（假红）")
        self.assertIn("test_slow3.py", es.REGRESSION_UNVERIFIED["suites"],
                      "超时必须进未验证累加器（否则结论区假绿）")

    def test_t6_parallel_fail_still_blocks(self):
        """T6：并行下真失败仍阻断（REG_FAIL 不被洗白）。"""
        self._suite("test_bad.py", _FAIL)
        self._suite("test_ok.py", _FAST)
        self._write_cfg(jobs=2)
        rc, out, err = self._run_check7()
        self.assertEqual(1, rc, "真失败必须阻断")
        self.assertIn("test_bad.py", out, "失败套件必须显式列出")

    def test_t7_exclusion_ledger_prevents_overlap(self):
        """T3 端到端：两个 racy 套件列入豁免清单 ⇒ 不并发 ⇒ 无 OVERLAP 记录。"""
        self._suite("test_racy1.py", _RACY)
        self._suite("test_racy2.py", _RACY)
        lock = os.path.join(self.tmp.name, "racy.lock")
        open(lock, "w").close()
        os.environ["RACY_LOCK"] = lock
        try:
            self._write_cfg(jobs=4, serial=["test_racy1.py", "test_racy2.py"])
            rc, out, err = self._run_check7()
            body = open(lock, encoding="utf-8").read()
            self.assertNotIn("OVERLAP", body,
                             "豁免清单内套件被并发执行 ⇒ 出现 OVERLAP 记录")
        finally:
            os.environ.pop("RACY_LOCK", None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
