#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_cc_capability_probe.py — Claude Code 能力探针的判据测试（定红证明）

本文件锁住 cc_capability_probe.py 的契约：
  · 三态：ready(0) / degraded(1) / blocked(3) —— 必需缺失必阻断，可选缺失只披露；
  · 必需能力：powerpoint MCP + teaching-pptx-architect skill（含核心脚本）；
  · 子代理发现：插件缓存 > ~/.claude/agents > 工作区 agents > 仅包内（降级 general-purpose）；
  · MCP 发现来源：~/.claude.json（全局 + projects[ws]）+ <workspace>/.mcp.json；
  · 不泄密：配置里的 env/headers 绝不进入报告；坏 JSON 不崩溃而是如实 blocked；
  · CLI：--json 落盘、退出码与 verdict 一致。

⚠ 全程用临时 home/workspace/pkg 夹具，不碰真实 ~/.claude.json 与凭据。
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent

AGENTS = ["vet-med-ppt-team-team-lead", "dvm-content-expert", "pedagogy-architect",
          "visual-slide-designer", "ppt-producer", "verifier"]
CORE_SCRIPTS = ["inspect_pptx.py", "audit_pptx.py", "workspace_mgr.py", "build_pptx.py", "find_sources.py", "pptx_measure.py"]


def _load_mod():
    spec = importlib.util.spec_from_file_location(
        "cc_capability_probe", HERE / "cc_capability_probe.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["cc_capability_probe"] = m
    spec.loader.exec_module(m)
    return m


def _w(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _agent_md(name: str) -> str:
    return (f"---\nname: {name}\ndescription: \"test agent {name}\"\n"
            f"displayName:\n  en: \"X\"\nmaxTurns: 10\n---\nbody\n")


def _make_env(root: Path, *, mcp=None, skill=True, skill_scripts=True,
              plugin_agents=True, home_agents=False, workspace_agents=False,
              package_agents=True, ws_mcp=None, project_mcp=None,
              raw_config=None, secret_env=False,
              settings=None, raw_settings=None, claude_json_denied=None,
              user_local_settings=None, ws_settings=None, ws_local_settings=None):
    """构造一个假 Claude Code 环境；返回 (home, workspace, pkg)。"""
    home = root / "home"
    ws = root / "ws"
    pkg = root / "pkg"
    ws.mkdir(parents=True, exist_ok=True)
    # r5 评审 A8：策略层五级候选的另外三层（用户本地 / 工作区共享 / 工作区本地）
    if user_local_settings is not None:
        _w(home / ".claude" / "settings.local.json",
           json.dumps(user_local_settings, ensure_ascii=False))
    if ws_settings is not None:
        _w(ws / ".claude" / "settings.json",
           json.dumps(ws_settings, ensure_ascii=False))
    if ws_local_settings is not None:
        _w(ws / ".claude" / "settings.local.json",
           json.dumps(ws_local_settings, ensure_ascii=False))

    if raw_config is not None:
        _w(home / ".claude.json", raw_config)
    else:
        cfg = {"mcpServers": {}}
        for name in (mcp if mcp is not None else ("powerpoint",)):
            entry = {"command": "uvx", "args": ["x"]}
            if secret_env:
                entry["env"] = {"SECRET_TOKEN": "sk-test-DO-NOT-LEAK"}
                entry["headers"] = {"Authorization": "Bearer LEAKME-123"}
            cfg["mcpServers"][name] = entry
        if project_mcp is not None:
            cfg["projects"] = {str(ws): {"mcpServers": {
                n: {"command": "x"} for n in project_mcp}}}
        _w(home / ".claude.json", json.dumps(cfg, ensure_ascii=False))

    if claude_json_denied is not None:
        cfg_p = home / ".claude.json"
        cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
        cfg["deniedMcpServers"] = list(claude_json_denied)
        _w(cfg_p, json.dumps(cfg, ensure_ascii=False))

    if raw_settings is not None:
        _w(home / ".claude" / "settings.json", raw_settings)
    elif settings is not None:
        _w(home / ".claude" / "settings.json",
           json.dumps(settings, ensure_ascii=False))

    if ws_mcp is not None:
        _w(ws / ".mcp.json", json.dumps(
            {"mcpServers": {n: {"command": "x"} for n in ws_mcp}}))

    if skill:
        sk = home / ".claude" / "skills" / "teaching-pptx-architect"
        _w(sk / "SKILL.md",
           "---\nname: teaching-pptx-architect\ndescription: tpa\n---\n# tpa\n")
        if skill_scripts:
            for s in CORE_SCRIPTS:
                _w(sk / "scripts" / s, "# stub\n")

    if package_agents:
        for a in AGENTS:
            _w(pkg / "agents" / f"{a}.md", _agent_md(a))
    _w(pkg / ".claude-plugin" / "plugin.json", json.dumps({
        "name": "vet-med-ppt-team", "version": "3.31.6",
        "agents": [f"./agents/{a}.md" for a in AGENTS],
        "skills": ["./skills/pedagogical-design-requirements"]}))

    if plugin_agents:
        cache = (home / ".claude" / "plugins" / "cache" / "vet-med-ppt-team"
                 / "vet-med-ppt-team" / "3.31.6" / "agents")
        for a in AGENTS:
            _w(cache / f"{a}.md", _agent_md(a))
    if home_agents:
        for a in AGENTS:
            _w(home / ".claude" / "agents" / f"{a}.md", _agent_md(a))
    if workspace_agents:
        for a in AGENTS:
            _w(ws / ".claude" / "agents" / f"{a}.md", _agent_md(a))
    return home, ws, pkg


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="cc-probe-"))
        self.mod = _load_mod()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _probe(self, **kw):
        env_kw = {k: kw.pop(k) for k in list(kw)
                  if k in ("mcp", "skill", "skill_scripts", "plugin_agents",
                           "home_agents", "workspace_agents", "package_agents",
                           "ws_mcp", "project_mcp", "raw_config", "secret_env",
                           "settings", "raw_settings", "claude_json_denied",
                           "user_local_settings", "ws_settings", "ws_local_settings")}
        home, ws, pkg = _make_env(self.root, **env_kw)
        return self.mod.probe(ws, home=home, pkg_root=pkg), home, ws, pkg


class TestVerdicts(Base):
    def test_ready_when_required_and_plugin_agents_present(self):
        r, *_ = self._probe()
        self.assertEqual(r["schema"], "vmp.cc-capability.v1")
        self.assertEqual(r["verdict"], "ready")
        self.assertEqual(r["exit_code"], 0)
        self.assertEqual(r["blockers"], [])
        self.assertEqual(r["degradations"], [])
        self.assertEqual(r["disclosure"], "")
        self.assertEqual(r["probe_level"], "declarative")
        self.assertTrue(r["session_checks"], "必须给出会话层实探清单")
        mcp = r["capabilities"]["mcp"]["required"]["powerpoint"]
        self.assertEqual(mcp["status"], "available")
        self.assertIn("~/.claude.json", mcp["sources"])
        sk = r["capabilities"]["skills"]["required"]["teaching-pptx-architect"]
        self.assertEqual(sk["status"], "available")
        self.assertTrue(sk["scripts"]["audit_pptx.py"])
        sub = r["capabilities"]["subagents"]["installed"]["dvm-content-expert"]
        self.assertEqual(sub["status"], "available")
        self.assertEqual(sub["via"], "plugin-cache")
        self.assertEqual(sub["subagent_type"], "vet-med-ppt-team:dvm-content-expert")

    def test_missing_powerpoint_mcp_blocks(self):
        r, *_ = self._probe(mcp=("pubmed",))
        self.assertEqual(r["verdict"], "blocked")
        self.assertEqual(r["exit_code"], 3)
        caps = [b["capability"] for b in r["blockers"]]
        self.assertIn("mcp:powerpoint", caps)
        self.assertIn("向上级/用户输出阻塞报告", r["disclosure"])

    def test_missing_teaching_skill_blocks(self):
        r, *_ = self._probe(skill=False)
        self.assertEqual(r["verdict"], "blocked")
        self.assertEqual(r["exit_code"], 3)
        self.assertIn("skill:teaching-pptx-architect",
                      [b["capability"] for b in r["blockers"]])

    def test_incomplete_skill_scripts_blocks(self):
        r, *_ = self._probe(skill_scripts=False)
        self.assertEqual(r["verdict"], "blocked")
        b = [x for x in r["blockers"]
             if x["capability"] == "skill:teaching-pptx-architect"][0]
        self.assertIn("inspect_pptx.py", b["message"])
        sk = r["capabilities"]["skills"]["required"]["teaching-pptx-architect"]
        self.assertEqual(sk["status"], "incomplete")

    def test_bad_config_json_does_not_crash_and_blocks_honestly(self):
        r, *_ = self._probe(raw_config="{not json at all")
        self.assertEqual(r["verdict"], "blocked")
        self.assertEqual(r["exit_code"], 3)
        self.assertTrue(r["capabilities"]["mcp"]["errors"],
                        "坏配置必须如实记录错误，不得静默当空")
        self.assertIn("mcp:powerpoint", [b["capability"] for b in r["blockers"]])


class TestSessionCheckRecording(Base):
    """r27（MACRO-08）：会话层实探回填 —— 结构化 session_checks + fail 判级同口径。"""

    _OK3 = [{"key": "mcp", "status": "ok", "detail": "ppt_describe() 通"},
            {"key": "skill", "status": "ok"},
            {"key": "subagent", "status": "ok"}]

    def test_pending_by_default(self):
        """未回填 ⇒ session_checks_status=pending，session_checks 仍字符串清单（向后兼容）。"""
        r, *_ = self._probe()
        self.assertEqual(r["session_checks_status"], "pending")
        self.assertTrue(r["session_checks"])
        self.assertTrue(all(isinstance(x, str) for x in r["session_checks"]))

    def test_submit_all_ok_stays_ready(self):
        """回填三项全 ok ⇒ submitted + 结构化数组，verdict 不因回填降级。"""
        r, home, ws, pkg = self._probe()
        r2 = self.mod.probe(ws, home=home, pkg_root=pkg,
                            session_records=self._OK3)
        self.assertEqual(r2["session_checks_status"], "submitted")
        self.assertTrue(all(isinstance(c, dict) for c in r2["session_checks"]))
        by_key = {c["key"]: c for c in r2["session_checks"]}
        self.assertEqual(by_key["mcp"]["status"], "ok")
        self.assertEqual(by_key["mcp"]["detail"], "ppt_describe() 通")
        self.assertEqual(by_key["subagent"]["status"], "ok")
        self.assertEqual(r2["verdict"], "ready")
        self.assertEqual(r2["exit_code"], 0)

    def test_submit_subagent_fail_degrades(self):
        """实探 subagent fail ⇒ degraded（与声明层未安装同口径）。"""
        r, home, ws, pkg = self._probe()
        r2 = self.mod.probe(ws, home=home, pkg_root=pkg, session_records=[
            {"key": "subagent", "status": "fail", "detail": "派单 404"}])
        self.assertEqual(r2["verdict"], "degraded")
        self.assertIn("subagent:session-probe",
                      [d["capability"] for d in r2["degradations"]])
        sr = [d for d in r2["degradations"]
              if d["capability"] == "subagent:session-probe"][0]
        self.assertIn("派单 404", sr["disclosure"])

    def test_submit_mcp_fail_blocks(self):
        """实探必需 MCP fail ⇒ blocked（必需能力不可用，与声明层同口径）。"""
        r, home, ws, pkg = self._probe()
        r2 = self.mod.probe(ws, home=home, pkg_root=pkg,
                            session_records=[{"key": "mcp", "status": "fail"}])
        self.assertEqual(r2["verdict"], "blocked")
        self.assertEqual(r2["exit_code"], 3)

    def test_submit_skill_fail_blocks(self):
        """实探必需 skill fail ⇒ blocked。"""
        r, home, ws, pkg = self._probe()
        r2 = self.mod.probe(ws, home=home, pkg_root=pkg,
                            session_records=[{"key": "skill", "status": "fail"}])
        self.assertEqual(r2["verdict"], "blocked")

    def test_invalid_key_fails_loud(self):
        """非法 key ⇒ ValueError（fail loud，不静默吞）。"""
        with self.assertRaises(ValueError):
            self.mod.probe(str(self.root),
                           session_records=[{"key": "bogus", "status": "ok"}])

    def test_invalid_status_fails_loud(self):
        """非法 status ⇒ ValueError。"""
        with self.assertRaises(ValueError):
            self.mod.probe(str(self.root),
                           session_records=[{"key": "mcp", "status": "maybe"}])


class TestDiscovery(Base):
    def test_workspace_mcp_json_contributes_powerpoint(self):
        r, *_ = self._probe(mcp=(), ws_mcp=("powerpoint",))
        self.assertEqual(r["verdict"], "ready")
        src = r["capabilities"]["mcp"]["required"]["powerpoint"]["sources"]
        self.assertIn("<workspace>/.mcp.json", src)

    def test_project_scoped_mcp_json_contributes_powerpoint(self):
        r, *_ = self._probe(mcp=(), project_mcp=("powerpoint",))
        self.assertEqual(r["verdict"], "ready")
        src = r["capabilities"]["mcp"]["required"]["powerpoint"]["sources"]
        self.assertIn("~/.claude.json#projects", src)

    def test_home_agents_stand_in_as_native_subagent(self):
        r, *_ = self._probe(plugin_agents=False, home_agents=True)
        self.assertEqual(r["verdict"], "ready")
        sub = r["capabilities"]["subagents"]["installed"]["verifier"]
        self.assertEqual(sub["status"], "available")
        self.assertEqual(sub["via"], "home-agents")
        self.assertEqual(sub["subagent_type"], "verifier")

    def test_workspace_agents_stand_in_as_native_subagent(self):
        r, *_ = self._probe(plugin_agents=False, workspace_agents=True)
        self.assertEqual(r["verdict"], "ready")
        sub = r["capabilities"]["subagents"]["installed"]["verifier"]
        self.assertEqual(sub["via"], "workspace-agents")

    def test_package_agents_only_degrades_with_disclosure(self):
        r, *_ = self._probe(plugin_agents=False)
        self.assertEqual(r["verdict"], "degraded")
        self.assertEqual(r["exit_code"], 1)
        self.assertEqual(len(r["degradations"]), len(AGENTS))
        d = r["degradations"][0]
        self.assertEqual(d["fallback"], "general-purpose+persona")
        self.assertEqual(d["assembler"], "scripts/assemble_domain_prompt.py")
        self.assertTrue(r["disclosure"].startswith("本次为降级执行"))
        sub = r["capabilities"]["subagents"]["installed"]["dvm-content-expert"]
        self.assertEqual(sub["status"], "package-only")
        self.assertEqual(sub["subagent_type"], "general-purpose")

    def test_secret_values_never_leak_into_report(self):
        r, *_ = self._probe(secret_env=True)
        blob = json.dumps(r, ensure_ascii=False)
        self.assertNotIn("sk-test-DO-NOT-LEAK", blob)
        self.assertNotIn("LEAKME-123", blob)
        self.assertNotIn("Authorization", blob)


class TestPolicy(Base):
    """策略层（~/.claude/settings.json 的 deniedMcpServers / skillOverrides）必须参与判定。

    病灶（2026-12-25 实测）：本机 settings.json 的 deniedMcpServers 拒绝 fetch / markitdown /
    context7，而探针只读 ~/.claude.json 的 mcpServers ⇒ 把被策略拒绝的服务报成 available（假绿）。
    必需能力若被策略拒绝，阻塞规则会失效。
    """

    def test_denied_required_mcp_blocks(self):
        r, *_ = self._probe(settings={"deniedMcpServers": [{"serverName": "powerpoint"}]})
        self.assertEqual(r["verdict"], "blocked")
        self.assertEqual(r["exit_code"], 3)
        caps = [b["capability"] for b in r["blockers"]]
        self.assertIn("mcp:powerpoint", caps)
        self.assertIn("策略", r["blockers"][0]["message"])
        self.assertEqual(r["capabilities"]["mcp"]["required"]["powerpoint"]["status"],
                         "denied")

    def test_denied_optional_mcp_degrades_with_disclosure(self):
        r, *_ = self._probe(mcp=("powerpoint", "fetch"),
                            settings={"deniedMcpServers": [{"serverName": "fetch"}]})
        self.assertEqual(r["verdict"], "degraded")
        self.assertEqual(r["exit_code"], 1)
        caps = [d["capability"] for d in r["degradations"]]
        self.assertIn("mcp:fetch", caps)
        self.assertTrue(r["disclosure"].startswith("本次为降级执行"))
        self.assertIn("fetch", r["disclosure"])
        self.assertEqual(r["capabilities"]["mcp"]["optional"]["fetch"]["status"], "denied")

    def test_denied_mcp_string_form_in_claude_json(self):
        r, *_ = self._probe(mcp=("powerpoint", "fetch"),
                            claude_json_denied=["fetch"])
        self.assertEqual(r["verdict"], "degraded")
        self.assertEqual(r["capabilities"]["mcp"]["optional"]["fetch"]["status"], "denied")

    def test_skill_override_off_blocks_required(self):
        r, *_ = self._probe(settings={"skillOverrides": {"teaching-pptx-architect": "off"}})
        self.assertEqual(r["verdict"], "blocked")
        self.assertEqual(r["exit_code"], 3)
        caps = [b["capability"] for b in r["blockers"]]
        self.assertIn("skill:teaching-pptx-architect", caps)
        self.assertEqual(r["capabilities"]["skills"]["required"]
                         ["teaching-pptx-architect"]["status"], "disabled")

    def test_skill_override_off_degrades_related(self):
        r, *_ = self._probe(settings={"skillOverrides": {"vet-ppt-pipeline": "off"}})
        self.assertEqual(r["verdict"], "degraded")
        caps = [d["capability"] for d in r["degradations"]]
        self.assertIn("skill:vet-ppt-pipeline", caps)

    def test_skill_override_on_or_absent_keeps_ready(self):
        r, *_ = self._probe(settings={"skillOverrides": {"teaching-pptx-architect": "on"}})
        self.assertEqual(r["verdict"], "ready")
        r2, *_ = self._probe(settings={"skillOverrides": {}})
        self.assertEqual(r2["verdict"], "ready")

    def test_bad_settings_json_does_not_crash(self):
        r, *_ = self._probe(raw_settings="{not json")
        self.assertEqual(r["verdict"], "ready", "策略层读不出时不得崩溃，也不得凭空阻断")
        self.assertTrue(any("策略" in n for n in r["notices"]),
                        "策略层读取失败须进 notices")

    def test_policy_values_never_leak_secrets(self):
        r, *_ = self._probe(settings={
            "deniedMcpServers": [{"serverName": "fetch"}],
            "env": {"SECRET_TOKEN": "sk-test-DO-NOT-LEAK"},
            "skillOverrides": {"teaching-pptx-architect": "on"}})
        blob = json.dumps(r, ensure_ascii=False)
        self.assertNotIn("sk-test-DO-NOT-LEAK", blob)
        self.assertNotIn("Authorization", blob)

    def test_policy_reported_in_capabilities(self):
        r, *_ = self._probe(settings={"deniedMcpServers": [{"serverName": "fetch"}]})
        pol = r["capabilities"]["policy"]
        self.assertIn("fetch", pol["denied_mcp"])
        self.assertTrue(pol["sources"])

    # ── r5 评审 A8：策略层须读**全部五层** settings ──────────────────────
    def test_A8_workspace_settings_denials_take_effect(self):
        """A8：工作区 .claude/settings.json 的拒绝须生效（旧实现只读用户层）。"""
        r, *_ = self._probe(ws_settings={"deniedMcpServers": [{"serverName": "fetch"}]})
        self.assertEqual(r["capabilities"]["mcp"]["optional"]["fetch"]["status"], "denied")
        self.assertTrue(
            any("<ws>" in lbl or "ws" in lbl
                for lbl in r["capabilities"]["mcp"]["optional"]["fetch"]["denied_by"]),
            "denied_by 须点名工作区层来源")
        self.assertEqual(r["verdict"], "degraded")

    def test_A8_user_local_settings_denials_take_effect(self):
        """A8：用户层 settings.local.json 的拒绝须生效。"""
        r, *_ = self._probe(
            user_local_settings={"deniedMcpServers": [{"serverName": "fetch"}]})
        self.assertEqual(r["capabilities"]["mcp"]["optional"]["fetch"]["status"], "denied")

    def test_A8_ws_local_settings_denials_take_effect(self):
        """A8：工作区 settings.local.json 的拒绝须生效。"""
        r, *_ = self._probe(
            ws_local_settings={"deniedMcpServers": [{"serverName": "fetch"}]})
        self.assertEqual(r["capabilities"]["mcp"]["optional"]["fetch"]["status"], "denied")

    # ── r5 评审 MICRO-01：configured 不得裸列被策略拒绝的 MCP ────────────
    def test_MICRO01_configured_excludes_denied(self):
        """MICRO-01：configured 只列**未被拒**的配置（裸列被拒项会诱读为可用）。"""
        r, *_ = self._probe(mcp=("powerpoint", "fetch"),
                            settings={"deniedMcpServers": [{"serverName": "fetch"}]})
        m = r["capabilities"]["mcp"]
        self.assertNotIn("fetch", m["configured"],
                         "configured 不得含被策略拒绝的 MCP（误读为可用＝假绿同型）")
        self.assertEqual(m.get("configured_total"), 2,
                         "configured_total 须保留全量规模（含被拒）")
        self.assertIn("fetch", m.get("configured_denied", []),
                      "被拒配置须在 configured_denied 留名（诊断可见）")


class TestPolicyConfigDir(unittest.TestCase):
    """r6 原子化层评审 ATOM-POL-01：_policy 须感知 CLAUDE_CONFIG_DIR。

    病灶：用户层候选硬编码 home（settings.json / settings.local.json /
    .claude.json），而 CC 设 CLAUDE_CONFIG_DIR 后三者一并迁入该目录 ⇒
    探针读到陈旧/缺失文件，拒绝被无视（假绿复发）。同文件 _mcp_sources
    已按 CLAUDE_CONFIG_DIR 取 .claude.json——两处读取路径分叉。
    """

    def setUp(self):
        self.mod = _load_mod()
        self._td = tempfile.TemporaryDirectory()
        self.home = Path(self._td.name) / "home"
        self.ws = Path(self._td.name) / "ws"
        self.ws.mkdir(parents=True, exist_ok=True)
        (self.home / "stale").mkdir(parents=True, exist_ok=True)
        # r9 评审（TEST-F3）：隔离宿主 CLAUDE_CONFIG_DIR——真实用户配置层混入
        # 夹具判定 ⇒ 通过与否取决于宿主环境（可复现 flaky）。
        _p = unittest.mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": ""})
        _p.start()
        self.addCleanup(_p.stop)
        # 真实 home 层无任何拒绝（旧路径读到的是「干净」文件）
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        (self.home / ".claude" / "settings.json").write_text("{}", encoding="utf-8")

    def tearDown(self):
        self._td.cleanup()

    def test_user_layer_follows_claude_config_dir(self):
        cdir = self.home / "stale" / "cc-config"
        cdir.mkdir(parents=True, exist_ok=True)
        # CC 语义：CLAUDE_CONFIG_DIR 等价 ~/.claude ⇒ settings.json 在其根
        (cdir / "settings.json").write_text(
            json.dumps({"deniedMcpServers": [{"serverName": "powerpoint"}]}),
            encoding="utf-8")
        with unittest.mock.patch.dict(os.environ,
                                      {"CLAUDE_CONFIG_DIR": str(cdir)}):
            pol = self.mod._policy(self.home, self.ws)
        self.assertIn("powerpoint", pol["denied_mcp"],
                      "CLAUDE_CONFIG_DIR 下的用户层拒绝必须被读取（假绿复发通道）")

    def test_dot_claude_json_also_follows_config_dir(self):
        cdir = self.home / "stale" / "cc-config"
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / ".claude.json").write_text(
            json.dumps({"deniedMcpServers": ["fetch"]}), encoding="utf-8")
        with unittest.mock.patch.dict(os.environ,
                                      {"CLAUDE_CONFIG_DIR": str(cdir)}):
            pol = self.mod._policy(self.home, self.ws)
        self.assertIn("fetch", pol["denied_mcp"],
                      "CLAUDE_CONFIG_DIR 下的 .claude.json 拒绝必须被读取")

    def test_home_settings_ignored_when_cdir_set(self):
        """r9 评审（POL-F1）：设 cdir 后 home 两层 settings 不再被读（官方迁移
        语义——settings 与 .claude.json 一并迁入，CC 不读 home；与 _mcp_sources
        对 .claude.json 的 first-existing 口径一致）。旧实现无条件读 home ⇒
        陈旧拒绝注入真实 CC 不存在的 deny/off（假红通道，required 误阻塞 exit 3）。"""
        cdir = self.home / "stale" / "cc-config"
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / "settings.json").write_text("{}", encoding="utf-8")
        (self.home / ".claude" / "settings.json").write_text(json.dumps({
            "deniedMcpServers": [{"serverName": "fetch"}],
            "skillOverrides": {"teaching-pptx-architect": "off"},
        }, ensure_ascii=False), encoding="utf-8")
        with unittest.mock.patch.dict(os.environ,
                                      {"CLAUDE_CONFIG_DIR": str(cdir)}):
            pol = self.mod._policy(self.home, self.ws)
        self.assertNotIn("fetch", pol["denied_mcp"],
                         "迁移后 home 陈旧拒绝不得计入（假红通道 POL-F1）")
        self.assertNotIn("teaching-pptx-architect", pol["skill_overrides_off"],
                         "迁移后 home 陈旧 off 不得计入")
        self.assertNotIn(str(self.home / ".claude" / "settings.json"),
                         pol["sources"], "迁移后 sources 不得含 home 层 settings")
        self.assertIn(str(cdir / "settings.json"), pol["sources"],
                      "cdir 层 settings 应在 sources（被读的那份）")


class TestPolicyPrecedence(unittest.TestCase):
    """r7 · ATOM-POL-05：skillOverrides 跨层冲突取**最高层**（官方语义考证结论）。

    CC 优先序：managed > local(ws-local) > project(ws) > user——当前实现是
    「顺序遍历、先到先得」（user 在 ws 前 ⇒ user 的 off 盖掉 ws 的 on，与
    官方相反）。合法值仅 on / name-only / user-invocable-only / off（无
    disabled/false/0/no——宽松匹配会把无效值误判 off）。
    """

    def setUp(self):
        self.mod = _load_mod()
        self._td = tempfile.TemporaryDirectory()
        self.home = Path(self._td.name) / "home"
        self.ws = Path(self._td.name) / "ws"
        self.ws.mkdir(parents=True, exist_ok=True)
        # r9 评审（TEST-F3）：隔离宿主 CLAUDE_CONFIG_DIR（夹具密闭性）
        _p = unittest.mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": ""})
        _p.start()
        self.addCleanup(_p.stop)

    def tearDown(self):
        self._td.cleanup()

    def _pol(self, home_layers, ws_layers):
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        (self.home / ".claude" / "settings.json").write_text(
            json.dumps(home_layers.get("user", {}), ensure_ascii=False))
        if "user_local" in home_layers:
            (self.home / ".claude" / "settings.local.json").write_text(
                json.dumps(home_layers["user_local"], ensure_ascii=False))
        (self.ws / ".claude").mkdir(parents=True, exist_ok=True)
        (self.ws / ".claude" / "settings.json").write_text(
            json.dumps(ws_layers.get("ws", {}), ensure_ascii=False))
        if "ws_local" in ws_layers:
            (self.ws / ".claude" / "settings.local.json").write_text(
                json.dumps(ws_layers["ws_local"], ensure_ascii=False))
        return self.mod._policy(self.home, self.ws)

    def test_higher_layer_on_overrides_lower_off(self):
        """ws 层 on 须压过 user 层 off（官方：local/project > user）。"""
        pol = self._pol(
            home_layers={"user": {"skillOverrides": {"x": "off"}}},
            ws_layers={"ws": {"skillOverrides": {"x": "on"}}})
        self.assertNotIn("x", pol["skill_overrides_off"],
                         "高层 on 被低层 off 盖掉＝优先序颠倒（ATOM-POL-05）")

    def test_invalid_override_value_does_not_decide(self):
        """r9 评审（POL-F2）：无效值（disabled/0/no）CC 忽略——不得定案，低层
        合法 off 仍适用。旧实现无效值定案为「非 off」⇒ 屏蔽低层 off＝假绿。"""
        pol = self._pol(
            home_layers={"user": {"skillOverrides": {"x": "off"}}},
            ws_layers={"ws_local": {"skillOverrides": {"x": "disabled"}}})
        self.assertIn("x", pol["skill_overrides_off"],
                      "ws 无效值被 CC 忽略 ⇒ user 层合法 off 应适用（POL-F2 假绿）")

    def test_managed_off_beats_everything(self):
        """managed 层 off 是最高层 ⇒ 压过 ws-local 的 on（r8 TST-07：候选常量
        模块级化后，monkeypatch 注入受控 managed 文件即可单测）。"""
        managed_dir = Path(self._td.name) / "managed"
        managed_dir.mkdir(parents=True, exist_ok=True)
        (managed_dir / "managed-settings.json").write_text(json.dumps({
            "skillOverrides": {"s": "off"},
            "allowManagedMcpServersOnly": True,
            "allowedMcpServers": ["powerpoint"],
        }, ensure_ascii=False))
        fake_candidates = ((managed_dir / "managed-settings.json",
                            "managed-settings.json (test)"),)
        self.mod._MANAGED_CANDIDATES = fake_candidates
        pol = self._pol(
            home_layers={},
            ws_layers={"ws_local": {"skillOverrides": {"s": "on"}}})
        self.assertIn("s", pol["skill_overrides_off"],
                      "managed 层 off 未压过 ws-local 的 on＝优先序颠倒")
        # 反向对照：候选集为空 ⇒ managed 层不参与 ⇒ s 定为 on（证明注入有效）
        self.mod._MANAGED_CANDIDATES = ()
        pol2 = self._pol(
            home_layers={},
            ws_layers={"ws_local": {"skillOverrides": {"s": "on"}}})
        self.assertNotIn("s", pol2["skill_overrides_off"],
                         "空候选集下 s 仍判 off＝测试未真正经由受控文件驱动")
        self.assertTrue(pol2.get("managed_allow_only") is False or not pol2.get(
            "managed_allow_only"), "空候选集下不应读到 managed 白名单")

    def test_off_values_restricted_to_official_set(self):
        """非法值（disabled/0/no）不得判 off（官方合法值仅四枚，CC 会忽略无效值）。"""
        pol = self._pol(
            home_layers={"user": {"skillOverrides": {
                "a": "disabled", "b": "0", "c": "no", "d": "off"}}},
            ws_layers={})
        self.assertEqual(sorted(pol["skill_overrides_off"]), ["d"],
                         "仅官方值 off 判 off；无效值须忽略（与 CC 行为一致）")


class TestManagedAllowlist(unittest.TestCase):
    """r7 · ATOM-POL-04：allowedMcpServers + allowManagedMcpServersOnly 白名单建模。

    官方语义考证（code.claude.com/docs/en/managed-mcp）：allowManagedMcpServersOnly
    仅 Managed 层有效，置 true 后只认 managed allowlist；**deny 优先于 allow**。
    """

    def setUp(self):
        self.mod = _load_mod()
        self._td = tempfile.TemporaryDirectory()
        self.home = Path(self._td.name) / "home"
        self.home.mkdir(parents=True, exist_ok=True)
        self.ws = Path(self._td.name) / "ws"
        self.ws.mkdir(parents=True, exist_ok=True)
        # r9 评审（TEST-F3）：隔离宿主 CLAUDE_CONFIG_DIR（夹具密闭性）
        _p = unittest.mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": ""})
        _p.start()
        self.addCleanup(_p.stop)

    def tearDown(self):
        self._td.cleanup()

    def _probe_with_managed(self, allowed, deny=None):
        """经 _mcp_sources 走完整判定（白名单 effect 落在 entry.status）。"""
        (self.home / ".claude.json").write_text(json.dumps(
            {"mcpServers": {"powerpoint": {"command": "x"},
                            "fetch": {"command": "x"}}}), encoding="utf-8")
        pol = self.mod._policy(self.home, self.ws)
        pol["managed_allow_only"] = True
        pol["allowed_mcp"] = list(allowed)
        if deny:
            pol["denied_mcp"] = deny
        return self.mod._mcp_sources(self.ws, self.home, pol)

    def test_allowlist_excludes_unlisted(self):
        m = self._probe_with_managed(["powerpoint"])
        self.assertEqual(m["required"]["powerpoint"]["status"], "available")
        self.assertEqual(m["optional"]["fetch"]["status"], "denied",
                         "managed-only 白名单外的服务器须判 denied（ATOM-POL-04）")
        self.assertIn("managed allowlist",
                      " ".join(m["optional"]["fetch"].get("denied_by") or []))

    def test_deny_beats_allowlist(self):
        """官方：deny 优先于 allow（白名单内但被 deny ⇒ 仍 blocked）。"""
        m = self._probe_with_managed(["powerpoint"],
                                     deny={"powerpoint": ["managed-settings.json"]})
        self.assertEqual(m["required"]["powerpoint"]["status"], "denied",
                         "deny 优先于 allowlist（官方语义）")

    def test_flag_outside_managed_layer_is_ignored(self):
        """allowManagedMcpServersOnly 写在非 managed 层 ⇒ 无效（官方：仅 Managed 层）。"""
        (self.ws / ".claude").mkdir(parents=True, exist_ok=True)
        (self.ws / ".claude" / "settings.local.json").write_text(json.dumps(
            {"allowManagedMcpServersOnly": True,
             "allowedMcpServers": []}), encoding="utf-8")
        pol = self.mod._policy(self.home, self.ws)
        self.assertFalse(pol.get("managed_allow_only"),
                         "非 managed 层的该键须忽略（官方：仅 Managed 层有效）")
        self.assertFalse(pol.get("allowed_mcp"))

    def test_allowlist_denial_in_configured_summary(self):
        """r9 评审（POL-F3）：白名单拒绝须纳入 configured/configured_denied 口径
        （MICRO-01 自述：configured 不得裸列被策略拒绝的 MCP）。旧实现白名单拒绝
        不进 denied_all ⇒ fetch 裸列 configured 而 optional.status=denied，摘要与
        条目互相矛盾（假绿同型）。"""
        m = self._probe_with_managed(["powerpoint"])
        self.assertNotIn("fetch", m["configured"],
                         "白名单外的已配置服务器不得裸列 configured（POL-F3）")
        self.assertIn("fetch", m["configured_denied"],
                      "白名单拒绝须在 configured_denied 留名")

    def test_managed_layer_deny_digested(self):
        """r9 评审（TEST-F1）：managed 层 deniedMcpServers 正向覆盖——删除
        _take_managed 的 deny 消化分支时此例必须红（「deny 消化丢失」历史病灶
        在 managed 层复发的守卫；r7 病灶同型）。"""
        managed_dir = Path(self._td.name) / "managed"
        managed_dir.mkdir(parents=True, exist_ok=True)
        (managed_dir / "managed-settings.json").write_text(json.dumps(
            {"deniedMcpServers": [{"serverName": "fetch"}]}, ensure_ascii=False),
            encoding="utf-8")
        self.mod._MANAGED_CANDIDATES = ((managed_dir / "managed-settings.json",
                                         "managed-settings.json (test)"),)
        (self.ws / ".claude").mkdir(parents=True, exist_ok=True)
        (self.ws / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
        pol = self.mod._policy(self.home, self.ws)
        self.assertIn("fetch", pol["denied_mcp"],
                      "managed 层 deny 消化丢失＝历史病灶复发无守卫（TEST-F1）")


class TestRealPkgRoster(unittest.TestCase):
    """r6 评审 MACRO-05：真包成员名册一致性（plugin.json 注册 == agents/ 目录）。

    病灶：.claude-plugin 注册 6 个、.codebuddy-plugin 注册 7 个、agents/ 目录 8 个
    ⇒ code-auditor / code-wright 不可派单且从不被探针探测（名册三处漂移）。
    """

    PKG = HERE.parent

    def test_roster_plugin_json_matches_agents_dir(self):
        for manifest in (".claude-plugin/plugin.json", ".codebuddy-plugin/plugin.json"):
            mp = self.PKG / manifest
            if not mp.is_file():
                continue
            reg = json.loads(mp.read_text(encoding="utf-8")).get("agents") or []
            reg_names = {r.split("/")[-1].removesuffix(".md") for r in reg}
            dir_names = {p.stem for p in (self.PKG / "agents").glob("*.md")}
            self.assertEqual(reg_names, dir_names,
                             f"{manifest} 的 agents 注册与 agents/ 目录脱节"
                             f"（缺 {sorted(dir_names - reg_names)}，"
                             f"多 {sorted(reg_names - dir_names)}）"
                             f"——未注册成员不可派单也不被探测（MACRO-05）")


class TestCli(Base):
    def _run(self, argv):
        buf_out, buf_err = [], []
        import io
        from contextlib import redirect_stdout, redirect_stderr
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            rc = self.mod.main(argv)
        return rc

    def test_cli_writes_json_and_returns_exit_code(self):
        home, ws, pkg = _make_env(self.root)
        out = self.root / "reports" / "cap.json"
        rc = self._run(["--workspace", str(ws), "--home", str(home),
                        "--pkg-root", str(pkg), "--json", str(out), "--quiet"])
        self.assertEqual(rc, 0)
        rep = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(rep["verdict"], "ready")
        self.assertEqual(rep["capabilities"]["mcp"]["required"]["powerpoint"]["status"],
                         "available")

    def test_cli_blocked_exit_code(self):
        home, ws, pkg = _make_env(self.root, mcp=("pubmed",))
        out = self.root / "cap.json"
        rc = self._run(["--workspace", str(ws), "--home", str(home),
                        "--pkg-root", str(pkg), "--json", str(out), "--quiet"])
        self.assertEqual(rc, 3)
        rep = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(rep["verdict"], "blocked")


if __name__ == "__main__":
    unittest.main()
