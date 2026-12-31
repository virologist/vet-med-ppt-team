# Claude Code 原生适配层（v3.31.5+ · Loop A）

> 本文件是 `skills/vet-ppt-pipeline/SKILL.md` 的细则源：**平台差异只放适配层**（本 skill + `scripts/cc_capability_probe.py` + 本文件），
> 共享的 `agents/`、`config/`、`references/` **不按平台分叉**。规则真身仍在 `config/harness.yaml` 与既有 references。

## 1. 平台差异映射（WorkBuddy → Claude Code）

| 语义 | WorkBuddy 通道 | Claude Code 原生 | 依据 |
|---|---|---|---|
| 建团/派单 | TeamCreate + Agent spawn（`subagent_type=general-purpose`，人设需装配注入） | `Agent(subagent_type="vet-med-ppt-team:<成员名>")`：插件 agent 的 MD 即系统提示，**人设自动注入** | 插件缓存 `agents/*.md`；`plugin.json#agents` |
| 成员回传 | SendMessage 回传主理人 | subagent **最终文本即回传**；仍要求「绝对路径 + ≤800 字摘要」落盘契约 | `references/spawn-protocol.md` |
| 跨成员信息流 | 只经主理人中转 | 同左（沿用）；并行时在**同一条消息**发多个 Agent 调用 | 主理人 MD 协作机制 |
| 判据 skill | 无统一入口 | `Skill("teaching-pptx-architect")`、`Skill("vet-med-ppt-team:pedagogical-design-requirements")` | 已装 skill 目录 |
| 版面 MCP | 外部脚本 / 手工 | MCP `powerpoint`：`ppt_describe()` → `ppt_run(tool="ppt_check_layout", ...)`；自动化第二意见 `audit_pptx.py <副本> --strict --mcp-check`（或 `mcp_probe.py` → `--mcp-report`，见 tpa-integration.md §3） | 本机 `~/.claude.json#mcpServers` |
| 状态机/门禁 | `harness.py` | **同一套** `harness.py`（跨平台无差异） | `references/harness-engine.md` |

共享 `agents/*.md` 里出现的 TeamCreate / SendMessage 字样属 WorkBuddy 平台；Claude Code 会话一律按上表解释。

## 2. 能力探测（`scripts/cc_capability_probe.py`）

### 2.1 判定面

- **MCP**（必需：`powerpoint`；可选：`pubmed` / `firecrawl` / `fetch` / `markitdown` / `context7`）
  来源 = `~/.claude.json#mcpServers` + `~/.claude.json#projects[<workspace>].mcpServers` + `<workspace>/.mcp.json`。
- **Skills**（必需：`teaching-pptx-architect`，并校验核心 scripts：inspect_pptx / audit_pptx / workspace_mgr / build_pptx / find_sources——清单唯一源 `scripts/cc_capability_probe.py#SKILL_CORE_SCRIPTS`，r32 起不再在本文硬编码个数）
  来源 = `~/.claude/skills/*/SKILL.md` + `<workspace>/.claude/skills/*/SKILL.md` + `~/.claude/plugins/cache/**/skills/*/SKILL.md`。
- **Subagents**（期望名单来自包内 `.claude-plugin/plugin.json#agents`，条数以该文件为准——探针动态读取比对，勿在文档写死数字；r9 评审 DOC-F2：「共 6 名」注释自 v3.31.3 增补起即过期）
  来源优先级：插件缓存 `plugins/cache/*/*/*/agents/<名>.md`（`subagent_type=vet-med-ppt-team:<名>`）
  → `~/.claude/agents/<名>.md` → `<workspace>/.claude/agents/<名>.md`（后两者 `subagent_type=<名>`）
  → 仅包内 `agents/<名>.md`（`package-only`，须降级）。
- **策略层**（2026-12-25 起；此前只读磁盘与配置，存在假绿）
  来源 = `~/.claude/settings.json#deniedMcpServers` + `~/.claude.json#deniedMcpServers` + `~/.claude/settings.json#skillOverrides`。
  被拒绝的 MCP 状态记 `denied`（附 `denied_by` 来源），被关闭的 skill 记 `disabled`；
  **必需**能力被拒绝/关闭 ⇒ `blocked`；**可选** MCP 被拒绝或相关 skill 被关闭 ⇒ `degraded`（须披露）。
  策略层读不出（坏 JSON）⇒ 进 `notices`，按「未拒绝」处理，会话层实探仍是兜底。

### 2.2 三态与退出码

| verdict | rc | 含义 | 动作 |
|---|---|---|---|
| `ready` | 0 | 必需能力齐备，无降级 | 继续 |
| `degraded` | 1 | 必需齐备，但子代理未安装（降级 general-purpose+persona）、可选 MCP 被策略拒绝、或相关 skill 被关闭 | 继续，**首行披露** |
| `blocked` | 3 | `powerpoint` MCP 或 `teaching-pptx-architect` 缺失/不完整/被策略拒绝或关闭 | **停止**，输出 `blockers` 阻塞报告 |

### 2.3 声明式 vs 会话层实探（不编造）

脚本**不能调用** MCP 工具（宿主会话级）⇒ 探针只做**配置可达性**（`probe_level: declarative`），
并在 `session_checks` 列出必须由主代理实探的三项：`ppt_describe()`、`Skill(...)` 加载、subagent_type 可派单。
**r27（MACRO-08）起回填走 CLI 通道**：实探后重跑
`cc_capability_probe.py --record-session-check mcp=ok:<细节> --record-session-check skill=ok --record-session-check subagent=ok --json <同路径>`
——报告 `session_checks` 升结构化（{key,check,status,detail}）且 `session_checks_status: submitted`；
实探 fail 判级与声明层同口径（mcp/skill⇒blocked、subagent⇒degraded）。
验收门在 `harness.py gate1-check` 第 11 项：pending ⇒ 披露不阻断；submitted 有 fail ⇒ **闸1 阻断**。
未回填时的旧指引（手工追加 `session_verified` 字段）废弃——无 schema 的手写回填过不了验收门。
配置文件中的 `env` / `headers` 一律不进入报告（防泄密）。

## 3. 降级矩阵（缺失时如何降级 + 披露）

| 缺失 | 降级动作 | 披露句（写入交付报告/回复首部） |
|---|---|---|
| powerpoint MCP | **不降级 → 阻塞**（必需） | `⛔ 阻塞：必需能力缺失（mcp:powerpoint）…` |
| teaching-pptx-architect skill | **不降级 → 阻塞**（必需；可先用 `find_sources`/自查 skill 目录） | `⛔ 阻塞：必需能力缺失（skill:teaching-pptx-architect）…` |
| 某成员子代理未安装 | `general-purpose` + `assemble_domain_prompt.py --member <名> --task-file ... --collapse-artifact ...` 装配全文作 prompt（域未确认不得装配） | `本次为降级执行：N 个子代理未安装 → general-purpose+persona…` |
| 可选 MCP（pubmed 等） | 跳过对应检索，改用 `probe_channels.py` 的 HTTP 通道或本地教材证据 | `可选通道未配置：…（不影响主流程）` |
| 可选 MCP 被策略拒绝（deniedMcpServers） | 本次不做该能力；**不得改用等价服务绕过策略** | `本次为降级执行：N 个可选 MCP 被策略拒绝（…）` |
| 相关 skill 被策略关闭（skillOverrides=off） | 改读包内 `references/` 对应文档 | `本次为降级执行：N 个相关 skill 被策略关闭（…）` |
| 必需 MCP/skill 被策略拒绝或关闭 | **不降级 → 阻塞** | `⛔ 阻塞：必需能力缺失（mcp:… / skill:…）…` |
| 版面 MCP 不可用（实探失败） | 仅跑本地 `verify_deck.py` + teaching-pptx-architect 审计 | `未做 MCP 第二意见（powerpoint 不可用）` |
| tpa audit 证据作废（integrity 失败 / sha256 空 / slide_count=0） | `audit_evidence_gate.py` 判 rc=1 ⇒ 该源弃用，降为两源诊断（verify_deck + MCP）；不得引用其未执行预注册项的 ok=true（项数以契约 §3 为准，随 tpa 版本变化，**不硬编码**） | `tpa audit 证据作废：integrity 失败，其余预注册项未执行 ⇒ 降为两源诊断` |

**红线**：不得编造工具返回；不得把「降级执行」写成「正常完成」；不得宣称「归零 / 100%」，只引用原始计数。

## 4. 同步检查（只报告，不覆盖）

比对仓库 `agents/*.md` 与 Claude Code 已安装副本的 sha256（插件缓存与 `~/.claude/agents/`），差异仅报告、不自动覆盖：

```bash
# 仓库侧 vs 已安装（插件缓存 / ~/.claude/agents）
shasum -a 256 agents/*.md
shasum -a 256 ~/.claude/plugins/cache/vet-med-ppt-team/*/*/agents/*.md
shasum -a 256 ~/.claude/agents/*.md 2>/dev/null
```

安装新版插件后需 `/plugin` 重新加载才会生效；旧缓存版本仍在时以缓存内版本为准并在报告注明版本号。

## 5. 目录治理

- Loop B 工作副本：`<课件名>_wip/`（`harness.py loop start` 默认）；原稿只读。
- 验证报告：`outputs/verify/`（`verify_deck.py` / teaching-pptx-architect 审计 / `ppt_check_layout` / capability 报告）。
- 运行状态与 trace：`.workbuddy/`（复用，不另建新目录）；新建前先 Glob 确认是否已有。
- 临时文件（渲染中间件、截图、/tmp 中转）收尾即清；素材与终稿保留在 `_wip/deliverables/`。
