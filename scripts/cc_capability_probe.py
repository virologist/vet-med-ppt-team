#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
INPUT:  Claude Code 本机配置（全部只读）：~/.claude.json（全局 mcpServers + projects[<ws>].mcpServers）、
        <workspace>/.mcp.json、~/.claude/skills、<workspace>/.claude/skills、~/.claude/plugins/cache/**/skills、
        ~/.claude/agents、<workspace>/.claude/agents、~/.claude/plugins/cache/**/agents、包内 agents/ + .claude-plugin/plugin.json、
        ~/.claude/settings.json（策略层：deniedMcpServers / skillOverrides；2026-12-25 起）与 ~/.claude.json#deniedMcpServers
OUTPUT: 能力探测报告 JSON（schema vmp.cc-capability.v1）：MCP / skills / subagents 三面三态 + 策略层 + 降级计划 + 披露句；
        stdout 默认打印 JSON，--json 落盘，--quiet 静默。
POS:    Claude Code 适配层（skills/vet-ppt-pipeline）的开工探针。只读、声明式：
        · 脚本**不能**调用 MCP 工具 → MCP 只做「配置可达性」判定，真实可用性由会话层实探后回填
          （session_checks 列出必须实探的项）；脚本不伪造「已调用成功」。
        · 配置文件里的 env/headers 一律不进入报告（防泄密）。

退出码：0 = ready（必需能力齐备）；1 = degraded（可用但须披露降级）；3 = blocked（必需能力缺失 → 停止）；
        2 = 用法错误。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

SCHEMA = "vmp.cc-capability.v1"
EXIT_READY, EXIT_DEGRADED, EXIT_USAGE, EXIT_BLOCKED = 0, 1, 2, 3

REQUIRED_MCP = ("powerpoint",)
OPTIONAL_MCP = ("pubmed", "firecrawl", "fetch", "markitdown", "context7")
REQUIRED_SKILLS = ("teaching-pptx-architect",)
SKILL_CORE_SCRIPTS = ("inspect_pptx.py", "audit_pptx.py", "workspace_mgr.py", "build_pptx.py")
RELATED_SKILLS = ("teaching-pptx-architect", "vet-ppt-pipeline",
                  "pedagogical-design-requirements")
AGENT_ASSEMBLER = "scripts/assemble_domain_prompt.py"
DEFAULT_PLUGIN = "vet-med-ppt-team"

_FM_NAME = re.compile(r"^name:\s*[\"']?([A-Za-z0-9_.-]+)", re.M)


def _now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _norm(p) -> str:
    q = os.path.expanduser(str(p))
    try:
        return os.path.realpath(q) if os.path.exists(q) else os.path.normpath(os.path.abspath(q))
    except OSError:
        return os.path.normpath(q)


def _read_json(path: Path):
    """返回 (data|None, err|None)；坏 JSON 不崩溃，把错误如实带出。"""
    try:
        with path.open(encoding="utf-8") as f:
            return json.load(f), None
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError) as e:
        return None, f"{path}: {type(e).__name__}: {e}"


# ── 策略层（deniedMcpServers / skillOverrides）──────────────────────
_OFF_VALUES = {"off", "false", "disabled", "0", "no"}


def _policy(home: Path) -> dict:
    """读策略层：被拒绝的 MCP 与被关闭的 skill。

    2026-12-25 实测病灶：本机 `~/.claude/settings.json` 的 deniedMcpServers 拒绝
    fetch / markitdown / context7，而探针此前只读 `~/.claude.json` 的 mcpServers
    ⇒ 把被策略拒绝的服务报成 available（假绿）；必需能力若被拒绝，阻塞规则会失效。
    """
    denied: dict[str, set] = {}
    overrides_off: dict[str, str] = {}
    sources: list[str] = []
    errors: list[str] = []

    def _take_denied(doc, label: str) -> None:
        v = doc.get("deniedMcpServers")
        if not isinstance(v, list):
            return
        for item in v:
            name = item.get("serverName") if isinstance(item, dict) else item
            if isinstance(name, str) and name:
                denied.setdefault(name, set()).add(label)

    s_path = home / ".claude" / "settings.json"
    sdoc, serr = _read_json(s_path)
    if serr:
        errors.append(serr)
    if s_path.is_file():
        sources.append(str(s_path))
    if isinstance(sdoc, dict):
        _take_denied(sdoc, "~/.claude/settings.json")
        so = sdoc.get("skillOverrides")
        if isinstance(so, dict):
            for k, v in so.items():
                if isinstance(k, str) and str(v).strip().lower() in _OFF_VALUES:
                    overrides_off[k] = str(v)

    c_path = home / ".claude.json"
    cdoc, _cerr = _read_json(c_path)   # 坏 JSON 已由 _mcp_sources 如实记录，不重复
    if isinstance(cdoc, dict):
        _take_denied(cdoc, "~/.claude.json")

    return {"denied_mcp": {k: sorted(v) for k, v in sorted(denied.items())},
            "skill_overrides_off": overrides_off,
            "sources": sources, "errors": errors}


# ── MCP ─────────────────────────────────────────────────────────────
def _mcp_sources(workspace: os.PathLike | str, home: Path, policy: dict) -> dict:
    names: dict[str, set] = {}
    errors: list[str] = []
    config_files: list[str] = []

    cfg_candidates = []
    cdir = os.environ.get("CLAUDE_CONFIG_DIR")
    if cdir:
        cfg_candidates.append(Path(cdir).expanduser() / ".claude.json")
    cfg_candidates.append(home / ".claude.json")
    cfg_path = next((p for p in cfg_candidates if p.is_file()), cfg_candidates[-1])

    doc, err = _read_json(cfg_path)
    if err:
        errors.append(err)
    if cfg_path.is_file():
        config_files.append(str(cfg_path))
    if isinstance(doc, dict):
        srv = doc.get("mcpServers")
        if isinstance(srv, dict):
            for n in srv:
                names.setdefault(str(n), set()).add("~/.claude.json")
        projects = doc.get("projects")
        if isinstance(projects, dict):
            ws_n = _norm(workspace)
            for key, val in projects.items():
                if not isinstance(val, dict) or _norm(key) != ws_n:
                    continue
                psrv = val.get("mcpServers")
                if isinstance(psrv, dict):
                    for n in psrv:
                        names.setdefault(str(n), set()).add("~/.claude.json#projects")

    mcp_json = Path(workspace) / ".mcp.json"
    doc2, err2 = _read_json(mcp_json)
    if err2:
        errors.append(err2)
    if mcp_json.is_file():
        config_files.append(str(mcp_json))
    if isinstance(doc2, dict):
        srv2 = doc2.get("mcpServers")
        if isinstance(srv2, dict):
            for n in srv2:
                names.setdefault(str(n), set()).add("<workspace>/.mcp.json")

    def _entry(n: str) -> dict:
        srcs = sorted(names.get(n, ()))
        d = {"status": "available" if srcs else "missing", "sources": srcs}
        if n in policy["denied_mcp"]:
            d["status"] = "denied"
            d["denied_by"] = policy["denied_mcp"][n]
        return d

    required = {n: _entry(n) for n in REQUIRED_MCP}
    optional = {n: _entry(n) for n in OPTIONAL_MCP}
    return {"config_files": config_files, "errors": errors,
            "configured": sorted(names), "required": required, "optional": optional}


# ── Skills ──────────────────────────────────────────────────────────
def _skill_name(md: Path) -> str:
    try:
        with md.open(encoding="utf-8", errors="replace") as f:
            head = f.read(4096)
    except OSError:
        return md.parent.name
    m = _FM_NAME.search(head)
    return m.group(1) if m else md.parent.name


def _skill_files(home: Path, workspace: os.PathLike | str) -> list[Path]:
    roots = [home / ".claude" / "skills",
             Path(workspace) / ".claude" / "skills"]
    found: list[Path] = []
    for r in roots:
        if r.is_dir():
            found.extend(sorted(r.glob("*/SKILL.md")))
    cache = home / ".claude" / "plugins" / "cache"
    if cache.is_dir():
        found.extend(sorted(cache.glob("*/*/*/skills/*/SKILL.md")))
        found.extend(sorted(cache.glob("*/*/skills/*/SKILL.md")))
    return found


def _skills(home: Path, workspace: os.PathLike | str, policy: dict) -> dict:
    by_name: dict[str, list[Path]] = {}
    for md in _skill_files(home, workspace):
        by_name.setdefault(_skill_name(md), []).append(md)

    def _detail(md: Path, with_scripts: bool) -> dict:
        d = {"path": str(md.parent), "skill_md": str(md)}
        if with_scripts:
            sdir = md.parent / "scripts"
            checks = {s: (sdir / s).is_file() for s in SKILL_CORE_SCRIPTS}
            d["scripts"] = checks
            d["status"] = "available" if all(checks.values()) else "incomplete"
        return d

    required = {}
    for n in REQUIRED_SKILLS:
        cands = by_name.get(n, [])
        if not cands:
            required[n] = {"status": "missing", "path": None, "scripts": {}}
            continue
        details = [_detail(c, True) for c in cands]
        pick = next((x for x in details if x["status"] == "available"), details[0])
        required[n] = pick

    related = {}
    for n in RELATED_SKILLS:
        if n in REQUIRED_SKILLS:
            continue
        cands = by_name.get(n, [])
        related[n] = {"status": "available" if cands else "missing",
                      "path": str(cands[0].parent) if cands else None}

    # 策略层：被 skillOverrides 关闭的 skill 一律 disabled（即使磁盘上存在）
    off = policy["skill_overrides_off"]
    for n, d in required.items():
        if n in off:
            d["status"] = "disabled"
            d["override"] = off[n]
    for n, d in related.items():
        if n in off:
            d["status"] = "disabled"
            d["override"] = off[n]

    return {"required": required, "related": related,
            "discovered_count": len(by_name)}


# ── Subagents ───────────────────────────────────────────────────────
def _expected_agents(pkg_root: Path) -> tuple[str, list[str]]:
    plugin_name = DEFAULT_PLUGIN
    expected: list[str] = []
    pj, _ = _read_json(pkg_root / ".claude-plugin" / "plugin.json")
    if isinstance(pj, dict):
        plugin_name = str(pj.get("name") or plugin_name)
        ag = pj.get("agents")
        if isinstance(ag, list):
            expected = [Path(str(a)).stem for a in ag if str(a).strip()]
    if not expected:
        adir = pkg_root / "agents"
        if adir.is_dir():
            expected = sorted(p.stem for p in adir.glob("*.md"))
    return plugin_name, expected


def _subagents(home: Path, workspace: os.PathLike | str, pkg_root: Path) -> dict:
    plugin_name, expected = _expected_agents(pkg_root)
    ws = Path(workspace)

    cache_dirs: list[Path] = []
    cache = home / ".claude" / "plugins" / "cache"
    for pat in ("*/*/*/agents", "*/*/agents"):
        if cache.is_dir():
            cache_dirs.extend(sorted(p for p in cache.glob(pat) if p.is_dir()))

    installed: dict[str, dict] = {}
    for n in expected:
        hit = next((d for d in cache_dirs if (d / f"{n}.md").is_file()), None)
        if hit is not None:
            installed[n] = {"status": "available", "via": "plugin-cache",
                            "subagent_type": f"{plugin_name}:{n}",
                            "path": str(hit / f"{n}.md")}
            continue
        h = home / ".claude" / "agents" / f"{n}.md"
        if h.is_file():
            installed[n] = {"status": "available", "via": "home-agents",
                            "subagent_type": n, "path": str(h)}
            continue
        w = ws / ".claude" / "agents" / f"{n}.md"
        if w.is_file():
            installed[n] = {"status": "available", "via": "workspace-agents",
                            "subagent_type": n, "path": str(w)}
            continue
        p = pkg_root / "agents" / f"{n}.md"
        installed[n] = {"status": "package-only" if p.is_file() else "missing",
                        "via": None, "subagent_type": "general-purpose",
                        "path": str(p) if p.is_file() else None}
    return {"plugin_name": plugin_name, "expected": expected, "installed": installed}


# ── 汇总 ────────────────────────────────────────────────────────────
def probe(workspace, home=None, pkg_root=None) -> dict:
    ws = os.path.abspath(str(workspace))
    home_p = Path(home).expanduser() if home is not None else Path.home()
    pkg_p = Path(pkg_root).expanduser() if pkg_root is not None else Path(__file__).resolve().parent.parent

    policy = _policy(home_p)
    mcp = _mcp_sources(ws, home_p, policy)
    skills = _skills(home_p, ws, policy)
    subs = _subagents(home_p, ws, pkg_p)

    blockers: list[dict] = []
    degradations: list[dict] = []
    notices: list[str] = []

    for n in REQUIRED_MCP:
        ent = mcp["required"][n]
        if ent["status"] == "denied":
            blockers.append({
                "capability": f"mcp:{n}",
                "message": f"必需 MCP '{n}' 已被策略拒绝（deniedMcpServers："
                           f"{', '.join(ent.get('denied_by') or [])}）—— 必需能力不可用"})
        elif ent["status"] != "available":
            blockers.append({
                "capability": f"mcp:{n}",
                "message": f"Claude Code MCP 配置中未找到必需服务 '{n}'"
                           f"（已查 ~/.claude.json、projects[ws]、.mcp.json）—— 必需能力缺失"})
    for n in REQUIRED_SKILLS:
        st = skills["required"][n]
        if st["status"] == "disabled":
            blockers.append({"capability": f"skill:{n}",
                             "message": f"必需 skill '{n}' 已被策略关闭（skillOverrides="
                                        f"{st.get('override')}）—— 必需能力不可用"})
        elif st["status"] == "missing":
            blockers.append({"capability": f"skill:{n}",
                             "message": f"未找到必需 skill '{n}'（~/.claude/skills、工作区 .claude/skills、插件缓存）"})
        elif st["status"] == "incomplete":
            miss = [s for s, ok in st.get("scripts", {}).items() if not ok]
            blockers.append({"capability": f"skill:{n}",
                             "message": f"skill '{n}' 存在但核心脚本缺失：{', '.join(miss)}"})

    for n, info in subs["installed"].items():
        if info["status"] == "available":
            continue
        degradations.append({
            "capability": f"subagent:{n}",
            "fallback": "general-purpose+persona",
            "assembler": AGENT_ASSEMBLER,
            "disclosure": f"子代理 '{n}' 未安装（{info['status']}）→ 用 general-purpose + 装配人设执行"})

    denied_opt = [n for n in OPTIONAL_MCP if mcp["optional"][n]["status"] == "denied"]
    for n in denied_opt:
        degradations.append({
            "capability": f"mcp:{n}",
            "fallback": "无（策略拒绝；不得改用等价服务绕过）",
            "disclosure": f"可选 MCP '{n}' 已被策略拒绝（deniedMcpServers："
                          f"{', '.join(mcp['optional'][n].get('denied_by') or [])}）→ 本次不做该能力"})
    for n, info in skills["related"].items():
        if info["status"] == "disabled":
            degradations.append({
                "capability": f"skill:{n}",
                "fallback": "直接读 references/ 下对应文档",
                "disclosure": f"相关 skill '{n}' 已被策略关闭（skillOverrides="
                              f"{info.get('override')}）→ 改读包内文档"})

    miss_opt = [n for n in OPTIONAL_MCP if mcp["optional"][n]["status"] == "missing"]
    if miss_opt:
        notices.append("可选 MCP 未配置（不影响主流程）：" + ", ".join(miss_opt))
    for e in policy["errors"]:
        notices.append(f"策略层读取失败（{e}）：按『未拒绝』处理，会话层实探仍须执行")

    if blockers:
        verdict, code = "blocked", EXIT_BLOCKED
        disclosure = ("⛔ 阻塞：必需能力缺失（" + "；".join(b["capability"] for b in blockers)
                      + "）。请向上级/用户输出阻塞报告并停止，不得假装完成。")
    elif degradations:
        verdict, code = "degraded", EXIT_DEGRADED
        parts = []
        sub_names = [d["capability"].split(":", 1)[1] for d in degradations
                     if d["capability"].startswith("subagent:")]
        mcp_names = [d["capability"].split(":", 1)[1] for d in degradations
                     if d["capability"].startswith("mcp:")]
        sk_names = [d["capability"].split(":", 1)[1] for d in degradations
                    if d["capability"].startswith("skill:")]
        if sub_names:
            parts.append(f"{len(sub_names)} 个子代理未安装 → general-purpose+persona"
                         f"（{AGENT_ASSEMBLER} 装配）")
        if mcp_names:
            parts.append(f"{len(mcp_names)} 个可选 MCP 被策略拒绝（{', '.join(mcp_names)}）")
        if sk_names:
            parts.append(f"{len(sk_names)} 个相关 skill 被策略关闭（{', '.join(sk_names)}）")
        disclosure = "本次为降级执行：" + "；".join(parts) + "；须在交付报告首行披露。"
    else:
        verdict, code = "ready", EXIT_READY
        disclosure = ""

    session_checks = [
        "会话层实探 MCP：ToolSearch 或直接调用 ppt_describe() 确认 powerpoint 工具可用",
        "会话层实探 skill：用 Skill 工具加载 teaching-pptx-architect（确认可读）",
        "会话层实探 subagent：用上表 subagent_type 实际派单，或确认 /agents 列表可见",
    ]

    return {
        "schema": SCHEMA,
        "platform": "claude-code",
        "checked_at": _now_iso(),
        "workspace": ws,
        "home": str(home_p),
        "probe_level": "declarative",
        "verdict": verdict,
        "exit_code": code,
        "capabilities": {"mcp": mcp, "skills": skills, "subagents": subs,
                         "policy": policy},
        "blockers": blockers,
        "degradations": degradations,
        "notices": notices,
        "disclosure": disclosure,
        "session_checks": session_checks,
    }


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Claude Code 能力探针（MCP / skills / subagents 三面三态 + 降级披露）")
    ap.add_argument("--workspace", default=os.getcwd(),
                    help="工作区目录（默认当前目录；用于 projects[ws].mcpServers 与工作区 skills/agents）")
    ap.add_argument("--home", default=None, help="覆盖 HOME（测试夹具用）")
    ap.add_argument("--pkg-root", default=None, help="专家包根（默认：本脚本上两级）")
    ap.add_argument("--json", default="", help="报告写入 JSON 文件")
    ap.add_argument("--quiet", action="store_true", help="不打印 stdout 报告")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.workspace):
        print(f"用法错误：workspace 不存在：{args.workspace}", file=sys.stderr)
        return EXIT_USAGE

    rep = probe(args.workspace, home=args.home, pkg_root=args.pkg_root)
    if args.json:
        try:
            _write_json(Path(args.json).expanduser(), rep)
        except OSError as e:
            print(f"写报告失败：{e}", file=sys.stderr)
            return EXIT_USAGE
    if not args.quiet:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    if rep["disclosure"] and not args.quiet:
        print(rep["disclosure"], file=sys.stderr)
    return int(rep["exit_code"])


if __name__ == "__main__":
    sys.exit(main())
