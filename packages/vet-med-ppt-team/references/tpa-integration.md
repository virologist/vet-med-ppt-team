# teaching-pptx-architect（tpa）集成契约

> **定位**：tpa 是**外部 skill**（`~/.claude/skills/teaching-pptx-architect`，源码
> `/Users/biodog/Library/CloudStorage/OneDrive-Personal/GPT/Claude/teaching-pptx-architect`），
> 按任务书 §1 解耦原则「学科/平台能力经外部 Skill 按需挂载，严禁硬编码进专家团内核」。
> 本文件是**调用契约**（消费什么、怎么判真伪、阈值口径），不是 tpa 文档的拷贝；tpa 自身
> 以其 `SKILL.md` 为准，本文件只锁「本包 ↔ tpa」的接缝。tpa 升级后须复核本文的
> §3 作废判据与 §4 阈值表（r2 起由 Ralph 每轮 Phase 1 抽查）。

## 1. 脚本清单与七步法映射

| tpa 脚本 | 作用 | 本包消费方式 |
|---|---|---|
| `workspace_mgr.py` | prepare/checkpoint/publish 工作区治理 | 七步重构路径用；Loop B 细颗粒路径用本包 `harness.py loop start`（复用既有 `_wip/`），两者不混用 |
| `inspect_pptx.py` | 逐页解析（每页 JSON 缓存） | Loop B 第 2 步「解析」；`--out` 落 `outputs/verify/inspect.json` |
| `find_sources.py` | `standards --audience <id>` 出阈值；`book-plan` 出教材区间 | 阈值见本文 §4；book 挂载见 `book-skills-protocol`（tpa 侧） |
| `build_pptx.py` | apply spec（restyle/add-diagram 等） | 七步重构路径用；Loop B 用本包 `deck_surgery.py` |
| `audit_pptx.py` | 14 项预注册语义/几何审计（`--strict --no-clean`）；`--mcp-check`/`--mcp-report` 另加 geometry_mcp/geometry_mcp_warn 两行；隐藏页豁免 `--allow-hidden "<理由>"`（见 §3） | 必须经本文 §3 消费门读取 |
| `pptx_common.py` | heal_shape_ids / save_atomic | 被上述脚本内部引用，不直接调用 |
| `pptx_measure.py` | 度量引擎（inspect_pptx 与 audit_pptx 共用同一份度量；estimate_text_fit / 对比度 / 动画安全等） | 被内部引用，不直接调用（r36 MACRO-03 补登记） |
| `mcp_probe.py` | MCP check_layout 第二意见探针：stdio JSON-RPC 连 ppt-mcp（open→check_layout→close），产 sha256/scope 绑定的 `tpa.mcp_layout.v1` 报告，供 `audit_pptx.py --mcp-report <json>` / `--mcp-check` 消费 | 第二意见自动化路径：`audit_pptx.py <副本> --strict --mcp-check`（需 uvx ppt-mcp / env `TPA_MCP_CMD`）；本包 `cc_capability_probe.py` 是**可用性探针**（另一件事，不替代） |
| `render_diagram.py` / `fetch_images.py` | 绘图 / 配图 | 按需；产物走包内 `figure-assets.yaml` 治理 |

五档路由（Keep / Patch / Split / Diagram / Rebuild）属**七步重构路径**的判据；Loop B
细颗粒修改不整页重排，不适用 Split/Rebuild 两档。

## 2. 红线对齐（两包重合项以更严者为准）

| tpa 红线 | 本包对应 | 差异处置 |
|---|---|---|
| 原稿只读（不写/不另存/不移动） | 同（`loop start` 校验 original sha256） | 一致 |
| 单页 ≤120 字、正文 ≥18pt、留白 ≥25% | `visual-rules.yaml#density`（150 字主框上限）+ `body_min_pt 12pt` | **两套口径并存**：18pt 是 tpa 的设计目标，12pt 是本包门禁安全下限（评审 MACRO-03/A3，受众分层阈值待用户裁定）；本文只登记差异，不擅自统一 |
| 修改必有据（why 标签写 changelog） | `deck_surgery` 报告 + `loop batch` 台账 | 一致 |
| 零幻觉（区间外标【待补】） | KERNEL R2（引用带 PMID/DOI，未验证标注） | 一致 |
| 动画白名单（仅段落淡入 presetID=10） | 包内无动画判据 ⇒ 采纳 tpa 口径 | tpa 侧执行 |
| 页数只增不减（delete 被脚本拒绝） | 包内无删页工具 | 一致（缺页类缺陷走隐藏/重排） |

## 3. audit JSON 消费契约（**必须经 `scripts/audit_evidence_gate.py`**）

tpa `audit_pptx.py` 预注册 14 项检查（源码 :249-256，即使未执行也写 `ok=true`）；
**integrity 检查失败时提前返回**（:272-279，行号为 2026-12-26 时点快照），返回体里其余
13 项仍是预注册的（时点数：14 项预注册 − integrity 一项；项数漂移由
`test_tpa_contract.T1` 机器锁定，消费门 `REQUIRED_MIN_CHECKS` 随契约 §5 同步复核）——
`ok=true`——直接读 JSON 会把「未执行」误读成「通过」（r1 评审 A5/M-03 实证：
103 页课件 audit rc=3，13 项 ok=true 全是未评估）。

**作废判据（三选一即作废，rc=1）**：
1. 任一 `id=="integrity"` 的检查 `ok != true`；
2. `sha256` 为 null / 缺失；
3. `slide_count == 0`。

处置：作废 ⇒ 该源弃用，降为**两源诊断**（verify_deck + MCP ppt_check_layout），
交付报告首行披露「tpa audit 证据作废：integrity 失败，其余 N 项未执行」；
**严禁**直接引用 audit JSON 的 checks 计数。gate 用法：
`python3 scripts/audit_evidence_gate.py <audit.json> [--json out.json]`。

**可选检查行（`--mcp-report` / `--mcp-check`，tpa 2026-12-24 17bf88b 起）**：
带 MCP 第二意见时 audit JSON 的 `checks` 由 14 项增至 16 项——新增 `geometry_mcp`
（severity=soft：MCP `ppt_check_layout` 的 error 项）与 `geometry_mcp_warn`（severity=info：
warning 仅记录）。语义：`--gate` 只拦 hard（soft 不拦）；`--strict` 下任一 soft fail ⇒ rc≠0；
`--exempt` 可豁免 `geometry_mcp`；MCP 报告 sha256 与 deck 不符 / 覆盖不足 / MCP 未跑完 ⇒
`geometry_mcp` 判失败（detail 写明原因）。消费门 `audit_evidence_gate.judge` 的判据不变：
integrity ok ∧ sha256 非空 ∧ slide_count>0 ∧ `len(checks) ≥ 14`（14→16 仍满足）∧
hard_fail 只计 severity==hard 的失败行。`--baseline <原稿>` 时另出 `meaning_drift`（info）。

**隐藏页口径（`--allow-hidden "<理由>"`，tpa 2026-12-24 a014bc6 起）**：
`hidden_slide` 是预注册 soft：课件含隐藏页即判失败（`--strict` 下 rc≠0）。本包把隐藏页
当**合规处置**（缺页修法/课堂删页）⇒ 需显式确认：`audit_pptx.py <副本> --strict
--allow-hidden "<理由>"`——`hidden_slide` 置 ok 且理由写入 `rep["allow_hidden"]`
（`{"reason": ..., "slides": [...]}`）。**签字纪律**：理由必须写「台账批次号/签字依据 +
恢复条件」；空理由等于暗门豁免——消费门 `audit_evidence_gate.judge` 对空理由判作废
（r32 起），摘要行透出 allow_hidden 的 slides+理由。

## 4. 受众阈值表（tpa 五级，`find_sources.py standards` / `standards_fallback.json`）

| tpa 受众 id | 正文下限 | 单页正文上限 | 备注字数/页 | 互动间隔 |
|---|---|---|---|---|
| secondary-vocational（中职） | 22pt | 100 字 | 260 字 | 8 min |
| vocational-college（高职） | 20pt | 110 字 | 240 字 | 8 min |
| vocational-bachelor（职业本科） | 20pt | 115 字 | 220 字 | 10 min |
| research-bachelor（普通本科/研究型） | 18pt | 120 字 | 200 字 | 12 min |
| graduate（研究生） | 18pt | 120 字 | 180 字 | 12 min |

**与包内受众轴的缺口**（评审 MACRO-04，待用户裁定后接线）：本包
`references/audience-profile-schema.yaml` 只有 4 层（dazhuan / jiceng_yixian /
zhiye_benke_benke / yanjiusheng），与上表无机器可读映射；`verify_deck.py` 的
字号门禁是单一 `body_min_pt=12pt`，不按受众分层（`--audience` 参数未建）。
接线前，本表只作**设计参考**，不作门禁依据。

## 5. 版本漂移防护

- 本包不镜像 tpa 代码；tpa 路径经探针（`cc_capability_probe.py` 的 required skill
  `teaching-pptx-architect`，校验核心脚本存在性）确认后才可调用。
- tpa 升级后：重跑一轮 Loop B 真实样本（任务书 §4 Phase 3）+ 核对本文 §3 判据
  是否仍与 audit_pptx.py 源码一致（行号为 2026-12-26 时点，源码变更后以判据语义为准）。
