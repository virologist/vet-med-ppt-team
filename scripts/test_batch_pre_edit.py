# -*- coding: utf-8 -*-
"""MESO-03：batch-open / batch-extend 开工快照（pre_edit_snapshot）。

病灶：patch_discipline 只对账「收批时刻改动集合 ⊆ 声明集合」。若声明文件在
**开批前**就已是 dirty（上一批没收干净 / 外部进程改过），收批时这些旧账会被
算进本批 actual ⇒ 纪律误判。开工快照把「开批时刻已 dirty」逐文件留痕，
close 输出浮出，归因裁决有客观依据（不改纪律判定，只补可回放证据层）。

判据：
  · batch-open：快照落 batches[bid].pre_edit_snapshot（逐文件 dirty + worktree_blob）；
  · batch-extend：只对**新增**声明文件补快照，既有条目不丢；
  · trace 的 batch_open / batch_extend 事件带 pre_edited 列表；
  · batch-close 成功输出整批字典 ⇒ 快照自动浮出（不得另行抹掉）；
  · git 不可得 ⇒ dirty=None + error 留痕（**不得静默当 clean**）。
"""
import contextlib
import io
import json
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import harness  # noqa: E402
from test_batch_gate_b19 import _TmpLoopA, _args, _run, _jout  # noqa: E402

PKG = harness.PKG


def _rel(ap):
    return os.path.relpath(ap, PKG)


class _GitPkgFixture:
    """按 argv[0] 分发的假 _git_pkg；未知子命令回落真函数（不挡 rev-parse 等）。"""

    def __init__(self, status_out="", status_fail=None):
        self.status_out = status_out
        self.status_fail = status_fail
        self._orig = harness._git_pkg

    def __call__(self, argv):
        sub = argv[0]
        if sub == "status":
            if self.status_fail is not None:
                return None, self.status_fail
            return self.status_out, ""
        if sub == "hash-object":
            return "f" * 40 + "\n", ""
        return self._orig(argv)

    def install(self):
        harness._git_pkg = self

    def restore(self):
        harness._git_pkg = self._orig


class TestPreEditSnapshot(_TmpLoopA):
    """T_p1–T_p5：开工快照全链路。"""

    def _open_with(self, files, fixture, batch="b2000000000"):
        fixture.install()
        try:
            return self._open(files=files, batch=batch)
        finally:
            fixture.restore()

    def test_T_p1_dirty_file_marked_and_traced(self):
        """T_p1：开批前已 dirty ⇒ 快照 dirty=true + worktree_blob；trace 带 pre_edited。"""
        ap = os.path.join(PKG, "scripts", "harness.py")
        rel = _rel(ap)
        fx = _GitPkgFixture(status_out=f" M {rel}\n")
        rc, so, _se = self._open_with(ap, fx)
        self.assertEqual(rc, 0, so[:300])
        st = self._state()
        snap = st["batches"]["b2000000000"]["pre_edit_snapshot"]
        self.assertTrue(snap[rel]["dirty"])
        self.assertEqual(snap[rel]["worktree_blob"], "f" * 40)
        # trace 事件浮出 pre_edited
        tf = os.path.join(self.w, ".workbuddy", "harness_trace.jsonl")
        ev = [json.loads(l) for l in open(tf, encoding="utf-8")]
        opens = [e for e in ev if e.get("event") == "batch_open"]
        self.assertTrue(opens, "batch_open 未见 trace 事件")
        self.assertIn(rel, opens[-1]["detail"]["pre_edited"])

    def test_T_p2_clean_file_not_marked(self):
        """T_p2：开批前 clean ⇒ dirty=false、worktree_blob=None。"""
        ap = os.path.join(PKG, "scripts", "harness.py")
        rel = _rel(ap)
        fx = _GitPkgFixture(status_out="")
        rc, so, _se = self._open_with(ap, fx)
        self.assertEqual(rc, 0, so[:300])
        snap = self._state()["batches"]["b2000000000"]["pre_edit_snapshot"]
        self.assertFalse(snap[rel]["dirty"])
        self.assertIsNone(snap[rel]["worktree_blob"])

    def test_T_p3_extend_snapshots_only_added(self):
        """T_p3：extend 只补**新增**文件快照；既有条目不丢。"""
        ap1 = os.path.join(PKG, "scripts", "harness.py")
        ap2 = os.path.join(PKG, "scripts", "loop_contract.py")
        rel1, rel2 = _rel(ap1), _rel(ap2)
        fx = _GitPkgFixture(status_out="")            # open 时两者均 clean
        rc, _so, _se = self._open_with(ap1, fx)
        self.assertEqual(rc, 0)
        # extend：loop_contract.py 已 dirty（开批后、追加声明前被改）
        fx.status_out = f" M {rel2}\n"
        fx.install()
        try:
            rc, so, _se = _run(_args(action="batch-extend", loop="a",
                                     workspace=self.w, batch="b2000000000",
                                     files=ap2))
        finally:
            fx.restore()
        self.assertEqual(rc, 0, so[:300])
        snap = self._state()["batches"]["b2000000000"]["pre_edit_snapshot"]
        self.assertIn(rel1, snap, "open 时的既有快照条目被 extend 抹掉")
        self.assertFalse(snap[rel1]["dirty"])
        self.assertTrue(snap[rel2]["dirty"])

    def test_T_p4_close_output_surfaces_snapshot(self):
        """T_p4：close 成功输出整批字典 ⇒ pre_edit_snapshot 自动浮出。"""
        ap = os.path.join(PKG, "scripts", "harness.py")
        rel = _rel(ap)
        fx = _GitPkgFixture(status_out=f" M {rel}\n")
        rc, _so, _se = self._open_with(ap, fx)
        self.assertEqual(rc, 0)
        rc, so, se = self._close("b2000000000", ",".join(self._req()))
        self.assertEqual(rc, 0, se[:300])
        out = _jout(so)
        self.assertTrue(out.get("ok"))
        snap = out["batch"]["pre_edit_snapshot"]
        self.assertTrue(snap[rel]["dirty"])

    def test_T_p5_git_unavailable_marks_unknown(self):
        """T_p5：git 不可得 ⇒ dirty=None + error 留痕（不得静默当 clean）。"""
        ap = os.path.join(PKG, "scripts", "harness.py")
        rel = _rel(ap)
        fx = _GitPkgFixture(status_fail="git 不可用（模拟）")
        rc, so, _se = self._open_with(ap, fx)
        self.assertEqual(rc, 0, so[:300])
        ent = self._state()["batches"]["b2000000000"]["pre_edit_snapshot"][rel]
        self.assertIsNone(ent["dirty"])
        self.assertTrue(ent.get("error"))


if __name__ == "__main__":
    unittest.main()
