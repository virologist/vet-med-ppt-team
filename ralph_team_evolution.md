# 通用教学/培训 PPT 智能体专家团 · Claude Code 原生改造与闭环进化任务书

## 1. 专家团定位与通用化目标
将原面向 WorkBuddy 的 `vet-med-ppt-team` 及 `/vet-ppt-pipeline`，持续诊断、修复并升维为 **Claude Code 原生、跨专业、跨教学层级（中职/高职/本科/研究生/企业培训）的通用教学 PPT 诊断与修改智能体专家团**。
- **核心解耦原则**：平台差异全部下沉至适配层；共享的 `agents/`、`config/`、`references/` 不分叉；学科专业知识（如兽医/禽病）通过外部 Skill（如 `teaching-pptx-architect`、book skills）按需挂载，严禁硬编码在通用专家团内核中。
- **职责边界（6 角色协作契约）**：主控编排只管路由、批处理与门控，不直接改稿；诊断/教学法/内容重构/视觉配图/确定性校验各司其职，严禁越权输出或跳过校验门。

## 2. 固定路径与只读边界
- **工作仓库**：`/Users/biodog/Library/CloudStorage/OneDrive-Personal/GPT/Claude/vet-med-ppt-team`（仅在 `feat/claude-code-native` 分支作业，严禁触碰 `main`）
- **核心依赖 Skill**：`/Users/biodog/Library/CloudStorage/OneDrive-Personal/GPT/Claude/teaching-pptx-architect`
- **真实测试样本**：`/Users/biodog/Library/CloudStorage/OneDrive-Personal/养禽与禽病防治/M4A1_禽流感/禽流感防控.pptx`（原件绝对只读，所有修改仅限在 `<name>_wip/` 副本中执行）
- **跨轮状态账本**：`outputs/verify/ralph_evolution_ledger.md`（每轮必读必写，记录轮次、基线退出码、生态清单、问题队列、改动文件与实测计数）

## 3. Claude Code 环境主动调研与耦合协议
每轮（或首轮锚定后按需复核）主动扫描当前 Claude Code 运行环境的全部可用能力，按「已核验 / 待核验 / 缺失」建表，并按适配性动态激活：
1. **Skills**：扫描 `~/.claude/skills/`、`~/.agents/skills/` 及项目内技能（含 Agent 开发、诊断、self-improvement、`teaching-pptx-architect` 等）。
2. **Subagents**：核验仓库 `agents/` 与 Claude Code 已安装 agents 的可用性及委派协议。
3. **MCP Servers**：核验 `powerpoint` MCP 及检索/图库/科研绘图类 MCP。
4. **Hooks & Plugins & Slash Commands**：检查 `.claude/settings.json`、`.claude/commands/` 及已启用插件，识别可耦合的自动化校验 Hook（如写后自动跑门禁/字数校验）或工作流命令。
- **强制降级与阻塞规则**：
  - `powerpoint` MCP 或 `teaching-pptx-architect` 任一缺失 → 立即停止，输出结构化阻塞报告，严禁假装完成。
  - `/vet-ppt-pipeline` 不存在 → 先 `Glob` 检索可复用文件，再按适配层规范创建。
  - 其他辅助能力缺失 → 触发显式降级并在脚本/日志中披露，能力发现与降级逻辑必须落到可执行脚本与测试，禁止只写提示词文字。

## 4. 闭环 Loop 执行流程（每轮严格按序执行）

### Phase 0｜只读基线锚定（首轮必做，后续轮次核对账本）
- 读取 `CLAUDE.md`、`config/harness.yaml`、`agents/` 全部 6 份配置及 `outputs/verify/ralph_evolution_ledger.md`。
- 运行 `harness.py doctor` 与 `ensure_settings.py`，记录原始基线退出码（基线已有的失败项单列，不计入本次引入回归）。
- 检查 `.git` 状态及是否存在 OneDrive 同步锁文件（如 `.git/index.lock` 或冲突副本）；若存在同步风险，立即暂停并报告。

### Phase 1｜生态探测与差距诊断
- 执行第 3 节五维环境调研；结合上一轮账本中的失败项与 P0/P1 进化队列，确定本轮最高优先级的修复/升维目标（单轮聚焦 1–3 个高杠杆改动，避免失控扩散）。

### Phase 2｜架构改造与能力落地
- 按「适配层隔离 + 能力发现/降级脚本化 + Hooks/Skills/Subagents 耦合」执行修改，确保每个改动都有对应测试或可验证产物。

### Phase 3｜真实样本端到端压测
- 在 `<name>_wip/` 副本上对 `禽流感防控.pptx` 跑通完整链路：`读取 → 解析 → 细颗粒诊断 → 精细修改 → 生成 PPTX`。
- 逐阶段记录：耗时/状态、通过数、失败数、异常信息、发生阶段与最小复现条件。

### Phase 4｜自动化回归与目录治理
- 每批修改使用 `loop batch-open/close` 包裹；回归运行 `ensure_settings`、`test_harness`、`test_five_gates`、`test_arch_drift`，如实记录原始通过/失败计数。
- 目录治理：复用 `_wip/`、`outputs/verify/`、`.workbuddy/`；新建任何目录或文件前先 `Glob` 查重；收尾清理无关临时文件。
- 同步检查：比对仓库 `agents/` 与 Claude Code 已安装 agents 的 `sha256`，仅报告差异，严禁自动覆盖。

### Phase 5｜四层链式进化评审（驱动下一轮或收敛退出）
- 基于本轮实测数据，从 **宏观（通用化架构与生态耦合）、中观（多 Agent 协作流与批处理效率）、微观（单页教学诊断与修改质量）、原子化（脚本健壮性、Hook 触发、提示词信噪比）** 四个层级做批判性复盘。
- 将识别出的高价值进化项按 `P0（阻塞/缺陷） / P1（高复利升维） / P2（远期建议）` 写入 `outputs/verify/ralph_evolution_ledger.md`：
  - 若存在未解决的 **P0** 或尚未验证落地的 **P1** → 保留在本轮账本，结束本轮，由下一轮继续闭环执行。
  - 若 **P0 = 0** 且本轮规划的 **P1 全部落地并通过端到端 + 回归验证** → 仅将 P2 列为后续建议，进入退出汇总。

## 5. 质量标准与绝对红线
- 严禁编造任何工具返回值、退出码或测试结果。
- 严禁宣称“归零”“100%通过”“全部完美”，只允许引用原始计数（如 `14/15 passed，1 baseline fail`）。
- 遇到破坏性操作（覆盖原件、删除非临时文件、强覆已安装 agents）必须立即停下报告。
- 严禁执行 `git commit` 或 `git push`（由用户在循环外人工复核后执行）。

## 6. 退出与汇总
仅当所有 P0 清零、目标 P1 落地、真实样本端到端全链路跑通、回归测试无新增失败且同步检查完成时，输出完整汇总报告（通过项/失败项原始计数、异常与复现条件、sha256 差异表、性能/稳定性/复用性及 P2 升维建议），并在末尾独占一行打印：
<promise>E2E_VERIFIED</promise>
