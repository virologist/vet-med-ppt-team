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
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

AGENTS = ["vet-med-ppt-team-team-lead", "dvm-content-expert", "pedagogy-architect",
          "visual-slide-designer", "ppt-producer", "verifier"]
CORE_SCRIPTS = ["inspect_pptx.py", "audit_pptx.py", "workspace_mgr.py", "build_pptx.py"]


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
              settings=None, raw_settings=None, claude_json_denied=None):
    """构造一个假 Claude Code 环境；返回 (home, workspace, pkg)。"""
    home = root / "home"
    ws = root / "ws"
    pkg = root / "pkg"
    ws.mkdir(parents=True, exist_ok=True)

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
        "name": "vet-med-ppt-team", "version": "3.31.5",
        "agents": [f"./agents/{a}.md" for a in AGENTS],
        "skills": ["./skills/pedagogical-design-requirements"]}))

    if plugin_agents:
        cache = (home / ".claude" / "plugins" / "cache" / "vet-med-ppt-team"
                 / "vet-med-ppt-team" / "3.31.5" / "agents")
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
                           "settings", "raw_settings", "claude_json_denied")}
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
