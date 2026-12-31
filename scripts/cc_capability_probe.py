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
SKILL_CORE_SCRIPTS = ("inspect_pptx.py", "audit_pptx.py", "workspace_mgr.py", "build_pptx.py", "find_sources.py", "pptx_measure.py")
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
# r7 考证（ATOM-POL-05）：官方合法值仅四枚（settings-reference）——disabled/
# false/0/no 不是合法值，CC 忽略之；宽松匹配会把无效值误判 off。
_OFF_VALUES = {"off"}
# r9 评审（POL-F2）：官方合法值全集——非此集的值 CC 忽略（既非 on 也非 off），
# 该条目不得定案（低层合法值仍适用）。旧实现无效值定案为「非 off」⇒ 屏蔽
# 低层合法 off＝假绿（与 L68-69 考证注释自相矛盾）。
_OFFICIAL_OVERRIDE_VALUES = {"on", "name-only", "user-invocable-only", "off"}
# r7 考证（ATOM-POL-05）：skillOverrides 跨层冲突取最高层——
# managed > local(ws-local / $CONFIG_DIR 层) > project(ws) > user。
_OFFICIAL_PRECEDENCE_NOTE = ("managed > local > project > user "
                             "(code.claude.com/docs/en/settings-reference)")
# r7 评审（ATOM-POL-03）：managed 路径补 Linux/WSL 与 Windows 形态——
# 只写 macOS ⇒ 非 macOS 托管机的 managed 拒绝被静默无视。
# r8 评审（ATOM-TST-07）：抽模块级常量——测试可 monkeypatch 注入受控
# managed 文件（系统绝对路径硬编码在函数体内时夹具不密闭，managed 层
# 优先序无法单测）。
_MANAGED_CANDIDATES = (
    (Path("/Library/Application Support/ClaudeCode/managed-settings.json"),
     "managed-settings.json (macOS)"),
    (Path("/etc/claude-code/managed-settings.json"),
     "/etc/claude-code/managed-settings.json"),
    (Path("C:/Program Files/ClaudeCode/managed-settings.json"),
     "managed-settings.json (Windows)"),
)


def _policy(home: Path, workspace: os.PathLike | str | None = None) -> dict:
    """读策略层：被拒绝的 MCP 与被关闭的 skill。

    2026-12-25 实测病灶：本机 `~/.claude/settings.json` 的 deniedMcpServers 拒绝
    fetch / markitdown / context7，而探针此前只读 `~/.claude.json` 的 mcpServers
    ⇒ 把被策略拒绝的服务报成 available（假绿）；必需能力若被拒绝，阻塞规则会失效。

    r5 评审（A8）：策略层五级（managed → local → project → user），漏读任何一层
    ⇒ 该层的拒绝被无视（假绿复发）。

    r7 考证（ATOM-POL-05，官方 settings-reference）：skillOverrides 跨层冲突取
    **最高层**该 skill 条目的值——本实现按官方优先序自高向低遍历，每 skill
    **首次出现的条目即定案**（先 off 后见 on 不翻转）。

    r7 考证（ATOM-POL-04，官方 managed-mcp 文档）：建模 managed 白名单——
    `allowManagedMcpServersOnly`（仅 Managed 层有效）+ `allowedMcpServers`；
    deny 优先于 allow（白名单内但被 deny 仍 blocked）。
    """
    denied: dict[str, set] = {}
    overrides_off: dict[str, str] = {}
    overrides_decided: set = set()      # 已被更高层定案的 skill（低层不再影响）
    allowed_mcp: list = []
    managed_allow_only = False
    sources: list[str] = []
    errors: list[str] = []

    def _take_denied(doc, label: str) -> None:
        v = doc.get("deniedMcpServers")
        if isinstance(v, list):
            for item in v:
                name = item.get("serverName") if isinstance(item, dict) else item
                if isinstance(name, str) and name:
                    denied.setdefault(name, set()).add(label)

    def _take_skill_overrides(doc, label: str) -> None:
        """最高层定案语义：本层未定案的 skill 由本层定案（off 与非 off 都算定案；
        无效值不定案——CC 忽略之，低层合法值仍适用）。"""
        so = doc.get("skillOverrides")
        if isinstance(so, dict):
            for k, v2 in so.items():
                if not isinstance(k, str) or k in overrides_decided:
                    continue
                val = str(v2).strip().lower()
                if val not in _OFFICIAL_OVERRIDE_VALUES:
                    continue   # r9 评审（POL-F2）：无效值不定案（假绿防线）
                overrides_decided.add(k)
                if val in _OFF_VALUES:
                    overrides_off[k] = f"{v2}（{label}）"

    def _take_user_layer(doc, label: str) -> None:
        """非 managed 层：deniedMcpServers（跨层并集）+ skillOverrides（定案语义）。"""
        _take_denied(doc, label)
        _take_skill_overrides(doc, label)

    def _take_managed(doc, label: str) -> None:
        nonlocal managed_allow_only, allowed_mcp
        _take_denied(doc, label)
        _take_skill_overrides(doc, label)
        # ATOM-POL-04：白名单两键仅 Managed 层有效
        if doc.get("allowManagedMcpServersOnly") is True:
            managed_allow_only = True
            av = doc.get("allowedMcpServers")
            if isinstance(av, list):
                allowed_mcp = [
                    it.get("serverName") if isinstance(it, dict) else it
                    for it in av if (isinstance(it, str) and it)
                    or (isinstance(it, dict) and isinstance(it.get("serverName"), str))
                ]

    # 官方优先序自高向低：managed → ws-local → ws → $CONFIG_DIR → user-local → user
    layers: list[tuple[Path, str, object]] = []
    for mp, mlabel in _MANAGED_CANDIDATES:
        if mp.is_file():
            layers.append((mp, mlabel, _take_managed))
    # r6 评审（ATOM-POL-01）：用户层感知 CLAUDE_CONFIG_DIR（迁移布局：直接挂其下）
    cdir_env = os.environ.get("CLAUDE_CONFIG_DIR")
    w = Path(workspace) if workspace else None
    if w is not None:
        layers.append((w / ".claude" / "settings.local.json",
                       "<ws>/.claude/settings.local.json", _take_user_layer))
        layers.append((w / ".claude" / "settings.json",
                       "<ws>/.claude/settings.json", _take_user_layer))
    # r9 评审（POL-F1）：settings 两层按文件名配对 first-existing——cdir 存在该
    # 文件即不读 home 同名层。官方迁移语义：settings 与 .claude.json 一并迁入，
    # CC 不再读 home；旧实现无条件 append home 两层 ⇒ 陈旧拒绝注入真实 CC 不
    # 存在的 deny/off（假红通道，required 误阻塞 exit 3）。
    cd = Path(cdir_env).expanduser() if cdir_env else None
    for fname in ("settings.local.json", "settings.json"):
        cands = []
        if cd is not None:
            cands.append((cd / fname, f"$CLAUDE_CONFIG_DIR/{fname}"))
        cands.append((home / ".claude" / fname, f"~/.claude/{fname}"))
        picked = next((p for p, _ in cands if p.is_file()), cands[-1][0])
        picked_label = next((lb for p2, lb in cands if p2 == picked),
                            cands[-1][1])
        layers.append((picked, picked_label, _take_user_layer))

    for path, label, take in layers:
        doc, err = _read_json(path)
        if err:
            errors.append(err)
        if path.is_file():
            sources.append(str(path))
        if isinstance(doc, dict):
            take(doc, label)

    c_candidates: list[Path] = []
    if cdir_env:
        c_candidates.append(Path(cdir_env).expanduser() / ".claude.json")
    c_candidates.append(home / ".claude.json")
    c_path = next((p for p in c_candidates if p.is_file()), c_candidates[-1])
    cdoc, _cerr = _read_json(c_path)   # 坏 JSON 已由 _mcp_sources 如实记录，不重复
    if isinstance(cdoc, dict):
        _take_denied(cdoc, str(c_path))

    return {"denied_mcp": {k: sorted(v) for k, v in sorted(denied.items())},
            "skill_overrides_off": overrides_off,
            "managed_allow_only": managed_allow_only,
            "allowed_mcp": allowed_mcp,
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
        elif policy.get("managed_allow_only") and n not in (policy.get("allowed_mcp") or []):
            # r7 考证（ATOM-POL-04）：managed-only 白名单外的服务器全部被阻；
            # deny 优先于 allow——deny 分支已在上面处理，此处只拦白名单外。
            d["status"] = "denied"
            d["denied_by"] = ["managed allowlist (allowManagedMcpServersOnly)"]
        return d

    required = {n: _entry(n) for n in REQUIRED_MCP}
    optional = {n: _entry(n) for n in OPTIONAL_MCP}
    # r5 评审（MICRO-01）：configured 不得裸列被策略拒绝的 MCP——裸列会诱读为
    # 「可用」（与 2026-12-25 修掉的假绿同型）。被拒项在 configured_denied 留名，
    # 全量规模在 configured_total，诊断信息一个不少、误读面归零。
    denied_all = set(policy["denied_mcp"])
    # r9 评审（POL-F3）：白名单拒绝纳入摘要口径——allowManagedMcpServersOnly
    # 拒绝的已配置服务器同样不得裸列 configured（MICRO-01 同型假绿）
    if policy.get("managed_allow_only"):
        _allowed = set(policy.get("allowed_mcp") or [])
        denied_all |= {n for n in names if n not in _allowed}
    return {"config_files": config_files, "errors": errors,
            "configured": sorted(set(names) - denied_all),
            "configured_denied": sorted(denied_all & set(names)),
            "configured_total": len(names),
            "required": required, "optional": optional}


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
#: 会话层实探回填的合法 key（与 session_checks 三项一一对应）与 status。
_SESSION_KEYS = ("mcp", "skill", "subagent")
_SESSION_STATUSES = ("ok", "fail")


def probe(workspace, home=None, pkg_root=None, session_records=None) -> dict:
    ws = os.path.abspath(str(workspace))
    home_p = Path(home).expanduser() if home is not None else Path.home()
    pkg_p = Path(pkg_root).expanduser() if pkg_root is not None else Path(__file__).resolve().parent.parent
    # r27（MACRO-08）：回填记录先校验（fail loud）再并入判定。
    for r in (session_records or []):
        if r.get("key") not in _SESSION_KEYS:
            raise ValueError(
                f"session_records key 非法：{r.get('key')!r}——合法值 {_SESSION_KEYS}")
        if r.get("status") not in _SESSION_STATUSES:
            raise ValueError(
                f"session_records status 非法：{r.get('status')!r}——合法值 {_SESSION_STATUSES}")

    policy = _policy(home_p, ws)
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

    # r27（MACRO-08）：会话层实探回填的 fail 并入判定——与声明层同口径：
    #   必需能力（mcp/skill）实探 fail ⇒ blocked；subagent 实探 fail ⇒ degraded。
    _rec_by_key = {r["key"]: r for r in (session_records or [])}
    for _k in ("mcp", "skill"):
        _r = _rec_by_key.get(_k)
        if _r and _r["status"] == "fail":
            blockers.append({
                "capability": f"{_k}:{'powerpoint' if _k == 'mcp' else 'teaching-pptx-architect'}",
                "message": f"会话层实探确认 {_k} 能力不可用"
                           f"（{_r.get('detail') or '未给出细节'}）—— 必需能力缺失"})
    _sr = _rec_by_key.get("subagent")
    if _sr and _sr["status"] == "fail":
        degradations.append({
            "capability": "subagent:session-probe",
            "fallback": "general-purpose+persona",
            "assembler": AGENT_ASSEMBLER,
            "disclosure": f"会话层实探确认子代理派单不可用"
                          f"（{_sr.get('detail') or '未给出细节'}）→ 用 general-purpose + 装配人设执行"})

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

    # r27（MACRO-08）：回填后 session_checks 升结构化（key/status/detail）；
    #   未回填保持字符串清单 + pending（向后兼容——旧消费者不受影响）。
    if _rec_by_key:
        _base_checks = {
            "mcp": "会话层实探 MCP：ToolSearch 或直接调用 ppt_describe() 确认 powerpoint 工具可用",
            "skill": "会话层实探 skill：用 Skill 工具加载 teaching-pptx-architect（确认可读）",
            "subagent": "会话层实探 subagent：用上表 subagent_type 实际派单，或确认 /agents 列表可见",
        }
        session_checks = [
            {"key": k, "check": _base_checks[k],
             "status": _rec_by_key[k]["status"] if k in _rec_by_key else "unanswered",
             "detail": _rec_by_key[k].get("detail") or "" if k in _rec_by_key else ""}
            for k in ("mcp", "skill", "subagent")
        ]
        session_checks_status = "submitted"
    else:
        session_checks = [
            "会话层实探 MCP：ToolSearch 或直接调用 ppt_describe() 确认 powerpoint 工具可用",
            "会话层实探 skill：用 Skill 工具加载 teaching-pptx-architect（确认可读）",
            "会话层实探 subagent：用上表 subagent_type 实际派单，或确认 /agents 列表可见",
        ]
        session_checks_status = "pending"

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
        "session_checks_status": session_checks_status,
    }


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # r6 评审（ATOM-CLI-06）：tmp 名含 pid——两进程同秒并发写同一目标时
    # 共用 tmp 会互相截断半成文件（final os.replace 只保证单进程正确）。
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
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
    ap.add_argument("--record-session-check", dest="record_session_check",
                    action="append", default=None,
                    help="会话层实探回填（可多次）：key=status[:detail]，"
                         "key∈{mcp,skill,subagent}，status∈{ok,fail}；"
                         "回填后报告 session_checks 升结构化且 status=submitted")
    ap.add_argument("--quiet", action="store_true", help="不打印 stdout 报告")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.workspace):
        print(f"用法错误：workspace 不存在：{args.workspace}", file=sys.stderr)
        return EXIT_USAGE

    session_records = []
    for raw in (args.record_session_check or []):
        try:
            ks, *rest = raw.split(":", 1)
            key, status = ks.split("=", 1)
            detail = rest[0] if rest else ""
        except ValueError:
            print(f"用法错误：--record-session-check 格式应为 key=status[:detail]，"
                  f"收到 {raw!r}", file=sys.stderr)
            return EXIT_USAGE
        session_records.append(
            {"key": key.strip(), "status": status.strip(), "detail": detail.strip()})

    try:
        rep = probe(args.workspace, home=args.home, pkg_root=args.pkg_root,
                    session_records=session_records or None)
    except ValueError as e:
        print(f"用法错误：{e}", file=sys.stderr)
        return EXIT_USAGE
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
