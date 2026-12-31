---
name: vet-ppt-pipeline
description: 多专业教学/培训 PPT 的 Claude Code 原生诊断-修改流水线：先做能力探测（MCP/skills/subagents），再驱动 vet-med-ppt-team 专家团 + teaching-pptx-architect + powerpoint MCP，完成 读取→解析→细颗粒诊断→精细修改→生成 PPTX；能力缺失时按适配层降级并披露。Use when 用户要求诊断/优化/重构/精细修改教学或培训课件，或提到 /vet-ppt-pipeline、vet-ppt、专家团改课件。
---

# vet-ppt-pipeline · Claude Code 原生适配层

> 定位：**平台适配层**。共享的 `agents/`、`config/`、`references/` 是唯一来源（不按平台分叉）；
> 本 skill 只负责把 WorkBuddy 语义映射到 Claude Code 原生工具并执行门控。细则见 `references/claude-code-adapter.md`。

## 0 开工先探能力（强制，先于任何 Agent / Skill / MCP 调用）

```bash
python3 scripts/cc_capability_probe.py --workspace "<工作区>" \
  --json "<工作区>/.workbuddy/capability_report.json"
```

| rc | verdict | 动作 |
|---|---|---|
| 0 | ready | 继续 |
| 1 | degraded | 继续；交付报告首行照抄 `disclosure`（本次为降级执行…） |
| 3 | blocked | **停止**并原样输出 `blockers`（powerpoint MCP 或 teaching-pptx-architect 缺失＝阻塞） |

探针是**声明式**（脚本不能调 MCP）。会话层必须实探并写回 `capability_report.json` 的 `session_checks`：
`ppt_describe()` 实探 powerpoint 工具、用 Skill 加载 teaching-pptx-architect、确认 subagent_type 可用。
实探失败＝缺失 → 按 adapter 文档降级并披露，**不得编造工具返回**。

## 1 原生调用映射（替代 WorkBuddy 的 TeamCreate / SendMessage / general-purpose spawn）

| 需要 | Claude Code 原生用法 | 缺失时降级（须披露） |
|---|---|---|
| 专家成员 | `Agent(subagent_type="vet-med-ppt-team:<name>")`（插件 agent，人设自动注入）。**域上下文不随人设注入**（v3.31.5+ r9 补：域人格/专家面板/证据端点等只存于坍缩产物）——内容专家（dvm/verifier）派单时须把 `assemble_domain_prompt.py` 装配产物（或坍缩产物八段）附进 prompt，缺投递＝无域上下文的通用内容权威，禁止直接 spawn | `general-purpose` + 先用 `python3 scripts/assemble_domain_prompt.py --member <name> ...` 装配任务包全文作 prompt |
| 成员回传 | subagent 最终文本即回传；要求「绝对路径 + ≤800 字摘要」 | — |
| 教学设计判据 | `Skill("vet-med-ppt-team:pedagogical-design-requirements")` | 直接读 `references/pedagogical-rubric.md` |
| 课件诊断/重构 | `Skill("teaching-pptx-architect")` 七步法 | 直接调其 scripts（inspect / audit / workspace_mgr） |
| 版面第二意见 | MCP `powerpoint`：`ppt_describe()` → `ppt_run(tool="ppt_check_layout", ...)`；自动化路径 `audit_pptx.py <副本> --strict --mcp-check`（或 `mcp_probe.py --deck … --out x.json` → `--mcp-report x.json`，产 sha256 绑定的 `tpa.mcp_layout.v1`，见 tpa-integration.md §3） | 披露「未做 MCP 第二意见」，本地 audit 照跑 |
| 状态/门禁 | `python3 scripts/harness.py ...`（跨平台同一套） | — |

> 共享 `agents/*.md` 里出现的 TeamCreate/SendMessage 属 WorkBuddy 通道；在 Claude Code 一律按本表映射，
> 成员之间不得直连（仍经主理人中转）。并行闸（闸3）在**同一条消息**里发多个 Agent 调用。

## 2 五闸（L2+ 标准任务；L0/L1 先 `harness.py route --level Lx --task-id <id>` 缩放）

| 闸 | 动作 | 验收 |
|---|---|---|
| 0 冻结 | 接单九项 + **域确认**（`harness.py route --domain` → 用户裁定 → `harness.py collapse confirm`，域档案未确认 dvm 无生效域）+ `harness.py gate1-check --workspace <ws> --task-id <id>` + 用户确认 | exit 0 |
| 1 设计 | Agent dvm → Agent pedagogy（串行） | 产出落盘 + 用户确认 |
| 2 成稿 | Agent pedagogy ∥ Agent visual（并行） | 页表/版式落盘 |
| 3 交付 | `harness.py gate --deck <wip副本> --hours <N> --level all` + Agent verifier 独立复算 | 门禁 exit 0（P0=0） |
| 4 案例三源核验 | `verify_deck.py --three-source-check`（如启用） | 达标 |

每闸产物写 `<run_dir>/<task_id>__<member>.md`；跨成员信息只经主理人中转。
参数、确认门与预算：`references/dual-loop-governance.md`、`config/harness.yaml#stages`。

## 3 课件修改：Loop B 细颗粒路径（推荐用于既有课件）

```bash
python3 scripts/harness.py loop start --deck "<原稿.pptx>" --workspace "<ws>"   # 原稿只读，建/复用 <名>_wip/
# 副本在 <名>_wip/；读取→解析→诊断→修改→生成：
python3 <tpa>/scripts/inspect_pptx.py <wip副本> --out <wip>/outputs/verify/inspect.json
python3 scripts/verify_deck.py <wip副本> --json <wip>/outputs/verify/verify.json
python3 <tpa>/scripts/audit_pptx.py <wip副本> --strict --json <wip>/outputs/verify/audit.json   # 隐藏页须显式豁免时补 --allow-hidden "<理由>"（理由=台账批次号/依据+恢复条件；空理由消费门判作废，见契约 §3）
python3 scripts/audit_evidence_gate.py <wip>/outputs/verify/audit.json --json <wip>/outputs/verify/audit_gate.json   # audit 证据消费门（必跑；rc=1=作废；判定产物落盘备查）
python3 scripts/deck_surgery.py --deck <wip副本> --fix <项> --pages <页> --report <wip>/outputs/verify/surgery.json  # 先 dry-run，再 --apply
python3 scripts/harness.py gate --deck <wip副本> --hours <N> --level all
```

- 细颗粒诊断：`verify_deck` 分级（P0–P3）+ `audit_pptx` 语义/几何 + MCP `ppt_check_layout` 第二意见，三源**诊断**并列报告（区别于闸 4 的案例内容源核验）。第二意见自动化：`--mcp-check`（需 uvx ppt-mcp / `TPA_MCP_CMD`）→ audit 报告多 `geometry_mcp`（soft）/`geometry_mcp_warn`（info）两行（契约 §3）。
  **audit 源的作废判据**（契约见 `references/tpa-integration.md`）：integrity 检查 ok≠true ∨ sha256 缺失 ∨ slide_count=0 ⇒ 该报告**全部其余预注册项**（项数见契约 §3）的 ok=true 均**未执行**，不得读作通过——消费门 `audit_evidence_gate.py` rc=1 ⇒ 披露「tpa audit 证据作废」并降为两源诊断，禁止直接引用 audit JSON 的检查计数。
- 精细修改：一次一项、改前备份、改后复跑 gate；每轮 `loop add-item / verify / delta / continue`，用户确认后才进位。
- 交付：`outputs/verify/` 报告 + `<wip>/deliverables/` 版本化 PPTX + `loop freeze` / `make-gate`。

## 4 目录治理与红线

- 复用既有目录：`<名>_wip/`、`outputs/verify/`、`.workbuddy/`；新建前先 Glob；临时文件收尾即清（`/tmp` 只做中转）。
- 原稿只读（不在原稿上写/另存）；不编造工具返回；不宣称「归零/100%」，只引用原始计数；破坏性操作先停下报告；不 commit/push。
