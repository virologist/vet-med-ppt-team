# Ralph 专家团进化台账（跨轮状态账本）

> 任务书：`ralph_team_evolution.md`（每轮必读必写）。本文件只记**原始计数与退出码**，不写「归零/100%」。
> 仓库：`vet-med-ppt-team`，分支 `feat/claude-code-native`（不动 main，不 commit/push）。

---

## 第 1 轮｜2026-12-25

### Phase 0 只读基线锚定（22:23–22:32）

| 项 | 命令 | rc | 原始结果 |
|---|---|---|---|
| 仓库说明文件 | `ls CLAUDE.md AGENTS.md` | — | 两者均不存在（包内无项目级 CLAUDE.md/AGENTS.md） |
| harness 自检 | `python3 scripts/harness.py doctor` | 0 | version v3.31.5；pending_work=null |
| 契约巡检 | `python3 scripts/ensure_settings.py --quick` | 0 | [28/28] 契约巡检通过 |
| git 状态 | `git status -sb` | — | `## feat/claude-code-native...origin/feat/claude-code-native`；未跟踪：`ralph_team_evolution.md` |
| git 锁 | `ls .git/*.lock` | — | 无锁文件 |
| agents | `ls agents/` | — | 8 份（6 核心 + code-auditor/code-wright） |
| 样本原件 | `shasum -a 256 禽流感防控.pptx` | — | `b70d828efa7579b9…`（44,098,284 B，mtime 2026-12-24 18:02） |
| 样本工作副本 | `shasum -a 256 禽流感防控_wip/禽流感防控_工作副本.pptx` | — | `f91d80dfb861549d…`（43,675,988 B，mtime 2026-12-25 22:04；另一会话 Loop B 第 8 轮后状态） |
| 上轮账本 | `outputs/verify/ralph_evolution_ledger.md` | — | 首轮：文件不存在，本次新建 |

- 未跑 `ensure_settings.py` 全量（非 `--quick`）：宿主 broker 慢路径实测可达 30+ 分钟（`.workbuddy/run_regression.py` 注释与 2026-12-24 实测），本轮以 `--quick` 记录基线。
- Phase 1 五维生态调研：workflow `wf_f6bada68-511`，5 个只读代理，406 次工具调用，635,610 tokens，约 17 分钟。

### Phase 1 生态探测与差距诊断（22:32–22:50）

**能力探针（修后实跑）**：`python3 scripts/cc_capability_probe.py --workspace <样本目录> --json <样本>/.workbuddy/capability_report.json --quiet` → rc=1，verdict=degraded，checked_at 2026-12-25T22:49:51+08:00。

| 项 | 原始结果 |
|---|---|
| 必需 MCP | powerpoint：available |
| 必需 skill | teaching-pptx-architect：available（4 个核心脚本齐） |
| 相关 skill | vet-ppt-pipeline：available；pedagogical-design-requirements：available |
| skill 发现数 | 2581 |
| 子代理 | 6/6 available，来源 plugin-cache |
| 已配置 MCP | 42 |
| 策略层 | denied_mcp 275 项、skill_overrides_off 1547 项，来源 `~/.claude/settings.json` |
| 降级 | 3 条：mcp:fetch、mcp:markitdown、mcp:context7（策略拒绝） |
| 披露句 | 本次为降级执行：3 个可选 MCP 被策略拒绝（fetch, markitdown, context7）；须在交付报告首行披露。 |

**会话层实探**（探针是声明式，以下为真实调用）：powerpoint MCP `ppt_describe` → `ppt_open_presentation` → `ppt_check_layout` → `ppt_close_presentation` 成功；Skill teaching-pptx-architect 加载成功；Skill vet-ppt-pipeline 加载成功；Agent 派单 visual-slide-designer / ppt-producer / verifier 均成功。

**五维生态清单**

| 维度 | 已核验 | 代理提案、本轮未复核 | 缺失/缺陷 |
|---|---|---|---|
| Skills | tpa / vet-ppt-pipeline / pedagogical-design-requirements 可加载 | 三副本 skills 无漂移检查（SK-G3） | 受众层级轴机器零消费：`verify_deck.py` 中 `audience` 命中 0；`audience-profile-schema.yaml` 顶层只有 schema_version / version / time_structure / depth_scale / audiences(4) / validation，无字号等机器可读阈值；缺中职、企业培训层 |
| Subagents | 6/6 经 plugin-cache 可用；8 份 agents 与缓存 sha256 一致 | agents 无 tools frontmatter（SUB-03） | 域确认门未进适配层：`collapse confirm` 在 SKILL.md 命中 0，adapter 只有 1 处提及 collapse、无 confirm 步骤；该步只存在于 agents / harness.yaml / references |
| MCP | powerpoint 可用；3 个可选被策略拒绝 | 其余 MCP-G 系列提案 | 探针修前对 275 项 deniedMcpServers 报 available（假绿，本轮已修） |
| Hooks | 全局 settings.json 8 个事件；`~/.claude/hooks/` 下 6 个脚本读 argv[2]/$3 | — | 包内无 hooks（写后门禁无 Hook）；「hooks.json 29 条死配置」未复现（首词级核验缺失 0 条） |
| Plugins / Slash | 插件 vet-med-ppt-team 3.31.5 enabled | — | 包内无 `commands/` 目录，plugin.json 无 commands 键，不提供 slash command |

**本轮聚焦（4 项）**：① deck_surgery.fix_font 图注判定与裁判漂移（缺陷）；② 标题占位符无 title_min_pt 抬升（能力缺口）；③ 探针策略层假绿（缺陷）；④ 两套新测试纳入回归门禁（门禁闭环）。
**本轮未选**：受众层级轴（中职/企业培训层名与阈值需用户裁定）、域确认门、回归器 shared-core 兜底 → 留账。

### Phase 2 架构改造（22:38–22:55）

| # | 改动 | 文件 | TDD 证据 |
|---|---|---|---|
| 1 | fix_font 复用 `verify_deck._is_note_candidate` / `_shape_is_title_ph`，图注 run 不抬 | `scripts/deck_surgery.py` | RED 11 failures → GREEN |
| 2 | 标题占位符 run 抬到 title_min_pt（只升不降） | 同上 | RED 2 failures → GREEN（⚠ 前提修正：裁判把标题违规记入 stats.small_title 与 issues，但 red 无标题键 ⇒ 标题违规不进 P0/P1 门禁计数；见 Phase 5 MICRO-02） |
| 3 | 探针读策略层：必需 MCP 被拒 / 必需 skill 被关 → blocked；可选 MCP 被拒 / 相关 skill 被关 → degraded | `scripts/cc_capability_probe.py` | RED 7 failures → GREEN 22 tests |
| 4 | 门禁：regression_required 8→10、pre_commit 7→9；SUITES +2；`sync_zone_registry.py --confirm` 刷新免检区登记 | `config/harness.yaml`、`.workbuddy/run_regression.py`、`references/inspection-zones.yaml` | 改后 test_dead_config_disposition 2 failures、test_inspection_zone_registry_red 4 failures → 刷新后 10/10 rc=0 |

- 测试：`scripts/test_deck_surgery.py` 新建（12 tests + 14 subtests）；`scripts/test_cc_capability_probe.py` 扩到 22 tests。
- 镜像：`packages/vet-med-ppt-team/` 手动 `cp -p` 同步 5 个代码文件，sha256 逐一相同。**⚠ 此处原记「dry-run 只剩 2 处需新增」有误**：Phase 5 评审复算当时 dry-run 实为「新增 2 / 内容不同 3」（run_regression.py、harness.yaml、inspection-zones.yaml 未同步），已在 Phase 5 补同步（见下）。

### Phase 3 真实样本端到端（22:52–23:10）

E2E 副本：`禽流感防控_wip/禽流感防控_工作副本_ralphE2E.pptx`（从原稿 b70d828e 复制；不动用户工作副本 f91d80df）。

| 阶段 | 命令/工具 | rc | 耗时 | 原始结果 |
|---|---|---|---|---|
| 读取 | `harness.py loop start --loop b --task-id ralph-e2e-20261225` | 0 | — | original_unchanged=true；复用既有 `_wip/` |
| 解析 | tpa `inspect_pptx.py` | 0 | 1.46 s | 103 页；89 图 / 3 图表 / 47 表；integrity ok=false（slide37 cNvPr id='0'，位于 mc:AlternateContent > mc:Fallback > p:oleObj > p:pic，主分支 graphicFrame id=14） |
| 诊断 A | `verify_deck.py --hours 4 --caliber single-ppt --level all` | 1 | 0.55 s | gate p0=4 / p1=3 / note_coverage 0.902 / p3=51；与 Loop B `outputs/baseline_verify.json` 逐项一致 |
| 诊断 B | tpa `audit_pptx.py --strict --no-clean` | 3 | 0.34 s | 14 项检查 1 项失败（integrity）→ 报告作废 |
| 诊断 C | MCP `ppt_check_layout` s23 / s44 / s87 / s68 | — | — | s23 / s44 / s87 各 0 条；s68 5 条（1 error overlap + 4 warning） |
| 诊断 D | Agent visual-slide-designer（只读） | — | 202 s | 给出判据 / 归属 / 顺序 / 禁区 |
| 修改 ① | Agent ppt-producer → `deck_surgery.py --fix font` dry-run → apply | 0 | 218 s（成员全程） | changed 6 / unresolved 63；font_raised_title s23 / s44 / s87 24→28；font_raised s68 三段 11→12 |
| 修改 ② | `deck_surgery.py --fix geometry --pages 68` | 0 | — | changed 1（overlap_moved）；复验「元素重叠」仍 1 → 无效 → 单项回滚 |
| 复验 | `verify_deck.py --caliber single-ppt --level all` / `--level P0` | 1 / 1 | — | gate p0=1 / p1=3；字号过小(正文) 3→0；余下 P0 为课时不达标（ai_unfixable；可见 92 页，4.0 课时 single-ppt 标准 42–58 页） |
| 审计 | tpa `audit_pptx.py --strict` | 3 | — | integrity 仍失败（s37 冻结，未动） |
| 生成 | cp → `deliverables/禽流感防控_ralphE2E_20261225.pptx` | — | — | sha256 49c5f99d…（43,657,052 B）；inspect rc=0；verify rc=1（p0=1 / p1=3） |
| 独立验证 | Agent verifier（50 次工具调用） | — | 655 s | 复算三件 sha256 与自报一致；verify `--level all` / `P0` rc=1，P0=1 / P1=3，与 `ralph_r1_verify_generated.json` 相等；python-pptx：s23 / s44 / s87 标题各 1 run 28.0pt，s68 三段 12.0pt；MCP s23 / s44 / s87 issues=[]；audit rc=3（integrity）。判定：自报属实，门禁未通过 |

主控对验证官报告的抽检（不采信自报）：三件 sha256 复算一致；python-pptx 复算 s23 / s44 / s87 标题 run 均为 28.0pt；verify JSON 的 `stats.caliber=single-ppt`、`hours=4.0`、`visible_slides=92`（据此改正了本表早先误写的 `course` 口径）。

**异常与复现条件**

- 备份撞名：deck_surgery 备份名只到分钟，同一分钟两次 apply 互相覆盖（字号 apply 与 geometry apply 共用 `…_备份_20261225_2258.pptx`）。复现：同一分钟内对同一 deck 连续两次 `--apply`。
- geometry 修复无效：s68 复现，`changed=1` 但 verify「元素重叠」计数不变。
- 旧 fix_font 在优化副本上的对比（audit_before.json / audit_after_font.json）：text_overflow 29→31、caption_font_too_small 32→7；修后 dry-run 对同一副本 changed 0 / unresolved 66。
- 原稿 b70d828e、工作副本 f91d80df 收尾复验未变。
- 改前状态无法直接复算：备份撞名使改前备份被覆盖（备份与工作副本 sha 均等于改后件）。验证官把生成件拷到 /tmp、只把 6 个 run 改回 24/11pt 重建，rc=1、p0=4 / p1=3、字号过小(正文)=3、问题清单 19 条与 `verify_before.json` 相同。
- 标题抬升的视觉副作用（门禁不报）：s44、s87 标题尾句压在鸡只照片上（24pt 时止于色块边缘）；verify 与 MCP `ppt_check_layout` 对这两页均 0 条。
- MCP `read_only` 在 PowerPoint for Mac 无效，实为可编辑打开；本轮只打开 E2E 副本/生成件，未保存即关闭。

### Phase 4 批次、回归与目录治理（23:05–23:15）

- 批次 `b1798210397`：start_commit `a7d397252c12d3f9d520fa60cd5eba15d179fbee`；declared 8 文件；batch-close rc=0，closed=true，confirmed=true，confirmed_reason=evidence_ok，regression_ran 10；scope 外改动（账本、任务书等 7 项）只 note 不阻断。
- 回归：`.workbuddy/run_regression.py --batch b1798210397 --start-commit a7d3972…` → 10/10 套件 rc=0，总耗时 66.5 s（门禁名单 10 套件；仓库共 67 个 `scripts/test_*.py`，见 Phase 5 M-04）。8 套件阶段曾 2 红（test_dead_config_disposition errors=5、test_arch_drift failures=1），根因是未设 `VETMED_SHARED_CORE=$PWD/vendor/shared-core`，设后 8/8。
- **顺序偏差（如实披露）**：本轮先改代码后 `batch-open`，start_commit 仍是改动前的 HEAD。
- agents 同步：8/8 sha256 与插件缓存一致（只报告不覆盖）。
- 目录治理：复用样本根 `.workbuddy/`（本轮由 `loop start` 重建，用户此前已删除）、`禽流感防控_wip/`、`outputs/verify/`；证据 JSON 18 份落 `禽流感防控_wip/outputs/verify/ralph_r1_*`。

### Phase 5 四层进化评审（23:07–23:50）

**方式**：workflow `wf_75ea30d7-f61`，4 名只读评审（宏观 / 中观 / 微观 / 原子化）+ 4 名对抗复核者；8 个代理全部完成，672 次工具调用，1,136,122 tokens，约 28 分钟。产出 32 条发现；复核结论 32 条全部 confirmed，其中 6 条优先级被下调（MACRO-02 P0→P1、MACRO-03 P0→P1、MICRO-01 P0→P1、A8 P2→P1），其余维持。

**主控抽检（不采信复核者自报）**：复算了 mirror dry-run（当时「新增 2 / 内容不同 3」）、探针报告（configured 42 个里 22 个被策略拒绝）、`verify_deck.py:1491-1492`（red 只有正文/图注两键）、`verify_deck.py:1230-1253`（标题违规进 issues 与 stats.small_title）、`verify_deck.py:479`（关键词表）、`verify_deck.py:395-420`（继承解析链）、`deck_surgery.py`（页脚档缺失、空 run、fix_note 旧正则、备份名）、`loop_contract.py:74`（回落表 8 项）、`team-lead.md:328/343/374`（「唯一合法调度路径」）、`plugin.json`（注册 6 个 agents）、`run_regression.py`（不设 VETMED_SHARED_CORE）、`loop_a.scope`（不含 packages/）。抽检结论与复核一致，并据此改正了本账本 3 处表述（镜像 dry-run、标题「判 P0」、回归口径）。

**评审后修正（本轮闭环 4 条，TDD）**

| 评审项 | 缺陷 | 修法 | 证据 |
|---|---|---|---|
| MICRO-04 | fix_font 缺页脚档：合规 8pt 页脚会被当正文抬到 12pt（docstring 却宣称与裁判同序） | 复用裁判 `_is_footer_frame_for_font` / `_rect`，页脚 run 不动，记 `font_skipped_footer`（带 `below_floor`） | 新增 T13–T15：RED → GREEN |
| MICRO-05 | 与裁判 run 集合不等价：继承字号静默跳过（裁判会判红）、空 run 照抬并计入 changed | 字号改走裁判 `_resolve_run_sz`（run→段落 defRPr→版式→母版）；空 run 跳过；解析不出记 `font_unresolved` | 新增 T16–T18：RED → GREEN |
| MICRO-06 | 门禁名单第三份副本 `loop_contract.py` 回落表仍是 8 项 | 补两套件 | 回落表与 yaml 逐项一致（10 项） |
| MACRO-01 / A6 | 分发镜像缺 3 个文件（run_regression.py、harness.yaml、inspection-zones.yaml） | `cp -p` 同步 6 个文件（含本轮再改的 deck_surgery.py、test_deck_surgery.py、loop_contract.py） | 6 个 sha256 SAME；dry-run 现为「新增 2 / 内容不同 0 / 多出 0」，余下 2 个为工作文档（账本、任务书） |

- `scripts/test_deck_surgery.py` 19 tests 全绿；新增 T19 锁「裁判判红的 run 集合 = 修复器抬升的 run 集合」（调 `verify_deck.verify()` 实跑）。
- 批次 `b1798213272`：declared 9 / actual 20；回归 10/10 rc=0（test_deck_surgery 0.3 s、test_cc_capability_probe 0.3 s）；batch-close rc=0，closed=true，confirmed_reason=evidence_ok。
- **收批过程异常（如实记录）**：首次 batch-close rc=1，reason=`patch_discipline_violation`——本批与首轮批次 start_commit 相同，首轮 scope 内改动仍未提交，被计为本批「未声明的 scope 内改动」6 个；`batch-extend` 补声明后收批 rc=0。此前另有 2 次 rc=2 用法错误（缺 `--loop a --actor team-lead`；`--regression` 名单取错键名）。这正是 M-06 所指「批次门只写不读」的实例。

**四层结论**

| 层 | 核心结论 |
|---|---|
| 宏观 | 定位方向未被守住：共享层 `team-lead.md` 仍把 WorkBuddy 调度路径写成「唯一合法」，与适配层相反；受众层级轴机器零消费；成员名册 6/7/8 三处不一致；包内无 hooks/commands |
| 中观 | 域确认门在 Claude Code 入口零命中；收批门禁只覆盖 10/67 套件且依赖未固化的环境变量；批次门三处只写不读；写后门禁无机器触发点；镜像不在 scope |
| 微观 | 本轮 4 项改动中 3 项有缺陷（页脚档、run 集合、门禁第三副本），已在上面闭环；探针 `configured` 仍含 22 个被拒服务；标题抬升缺门禁支撑；fix_note 与裁判不同源 |
| 原子化 | 备份名只到分钟且静默覆盖（本轮实际毁掉了改前快照）；图注关键词表漏 CC BY/DOI/PMID/许可/出处；字号阈值三套口径并存；账本与任务书无落点 |

### 进化队列（下一轮）

**P0（2 项，未解决）**

- **A1 / M-01 / MICRO-07**（同一缺陷）：`deck_surgery.py:475-476` 备份名 `%Y%m%d_%H%M` 只到分钟，`shutil.copy2` 前不检查存在 ⇒ 同分钟两次 apply 覆盖前态。本轮实测字号 apply 与 geometry apply 备份同名，备份 sha 与改后件相同（改前快照丢失），报告 `backup` 字段指向的不是改前态。修复：时间戳加秒 + 存在即拒绝覆盖 + 报告记备份 sha256；补「同分钟两次 apply 产生两个备份」测试。
- **A2**：`verify_deck.py:479` `_is_note_candidate` 关键词表（来源 / Source / 图注 / PMC / CC-BY / 参考文献 / 数据来 / 引自 / http）漏 `CC BY`（空格）、`DOI`、`PMID`、`许可`、`出处`、小写 `source` ⇒ 合规许可行按正文判 P0，并会被 fix_font 抬到 12pt。修复：关键词表移入 `config/visual-rules.yaml#font.note_keywords`（裁判与修复器同源），大小写不敏感。

**P1（19 项，未验证落地）**

- **MACRO-02**：`agents/vet-med-ppt-team-team-lead.md:328/343-345/374` 把「general-purpose + assemble_domain_prompt」写成唯一合法调度路径，与 SKILL.md / adapter 的原生映射相反；适配层无 `collapse confirm` 步骤。修复：共享层加 Claude Code 分支或把调度协议外置为按平台分表的单一源。
- **MACRO-03 / A3**：门禁正文字号下限 12pt（`visual-rules.yaml:11`，注释自称「批量缩字号不得低于此值」的安全下限），而 `course-profile-defaults.md` §4.3 按受众写 20/20/18/14pt；机器对 audience 零消费。E2E 的「字号过小 3→0」是 12pt 口径的结果。
- **MACRO-04**：`audience-profile-schema.yaml`（4 层）、tpa `find_sources.py`（5 级，22/20/20/18/18pt）、`course-profile-defaults.md` §4.3 三套分类之间无机器可读桥；缺中职与企业培训层；校验把层数锁在 4。
- **MACRO-05**：`.claude-plugin/plugin.json` 注册 6 个 agents，`.codebuddy-plugin` 的 `teamInfo.memberAgents` 7 个，`agents/` 目录 8 个；探针只按 plugin.json 探测 ⇒ code-auditor / code-wright 不可派单且从不被探测（本会话 Agent 类型列表实测只有 6 个）。
- **MACRO-06**：包内无 hooks、无 commands，门禁全靠提示词（装 hooks 需用户同意）。
- **A4**：`verify_deck._resolve_run_sz` 不读 `defaultTextStyle` ⇒ 本轮三份 verify JSON 里 50 个形状记「未知」；tpa 对同批判 18.0pt。
- **A5 / M-03**：tpa `audit_pptx.py` 在 integrity 失败时把 13 项未执行的检查写成 `ok=true`（证据 JSON 假绿）；SKILL.md §3 规定的 `--strict` 正是产出该报告的命令。修复：仓库侧加只读校验门，不改 tpa。
- **A7**：账本与任务书三处无落点（不在 `loop_a.scope`、不在 `.gitignore`、不在 mirror 排除）⇒ mirror dry-run 恒 rc=1。
- **A8**：探针策略层只读 `~/.claude/settings.json` 一层，未读 settings.local.json / 工作区 settings / managed-settings。
- **MICRO-01**：探针报告 `configured` 仍裸列 22 个被策略拒绝的 MCP（与本轮修的假绿同类）；且 275 + 1547 条策略名单全量写进落在 OneDrive 目录的报告。
- **MICRO-02**：标题抬升无门禁支撑（red 无标题键），且抬升后有视觉副作用（s44 / s87 标题尾句压在照片上，门禁与 MCP 均不报）。需裁决：red 补标题键（收紧门禁）还是标题抬升降为只报告；无论哪种，抬升后须有一次视觉复检。
- **MICRO-03**：`deck_surgery.fix_note` 仍用旧正则（图\d / 图注 / 来源 / Source / 资料 / 注： / 数据来源），与裁判 `_is_note_candidate` 不同源 ⇒ fix_font 跳过的图注 run 交不出去。
- **M-02**：域确认门在 SKILL.md 命中 0；Loop B 细颗粒路径整条绕过闸 1；`gate1-check` 的坍缩判据不按 task_id 过滤。
- **M-04**：收批门禁覆盖 10/67 套件；`test_verify_deck`、`test_mirror_sync` 不在名单；`run_regression.py` 不设 `VETMED_SHARED_CORE`（本轮手工 export 才 10/10）。
- **M-05**：写后门禁无机器触发点；本轮 E2E 链在状态机与 trace 上只留 1 条事件（直接调脚本不落 trace）。
- **M-06**：批次门三处只写不读（start_commit 无 diff 消费、证据 start_commit 只判非空、actual 取全量工作树）。
- **M-07**：门禁退出码不认 `fix_class`：唯一剩余 P0 是 `ai_unfixable`（课时不达标）仍 exit 1 ⇒ 交付只能绕过门禁且无豁免留痕。是否允许带挂账交付需用户裁决。
- **M-08**：`packages/` 镜像不在 `loop_a.scope`，体检 [26] 只比提交态 ⇒ 实际分发的镜像改动无机器门禁覆盖。

**P2（3 项）**

- **MACRO-07**：8 份 agent front matter 都没有 `tools`，`harness.yaml` 的白名单在平台侧无强制力。
- **MACRO-08**：能力报告没有会话层实探回填（`session_checks` 只在 adapter 文档里要求）。
- **MICRO-08**：测试有效性——python-pptx 缺失时 skip 即通过；T6 期望值取自裁判函数（自证）；T13–T19 已补页脚 / 空 run / 继承字号 / 交接四类覆盖。

**待用户裁定**

1. 中职与企业培训层的层名与阈值（MACRO-04）。
2. 标题口径二选一：red 补「字号过小(标题)」（收紧门禁、改变历史结论）还是标题抬升降为只报告（MICRO-02）。
3. 是否允许带 `ai_unfixable` P0 挂账交付（M-07）。
4. 是否安装写后门禁 hook（MACRO-06）。
5. 账本与任务书的落点：按运行时状态处理（`.gitignore` + mirror 排除）还是纳入 scope 作 tracked SSOT（A7）。
6. code-auditor / code-wright 是否注册为插件 agent（MACRO-05）。
7. 本轮改动未进插件缓存 `~/.claude/plugins/cache/.../3.31.5/`（需 commit/push 后 `claude plugin update`，或授权手动同步）。

### 本轮结论

- **不输出 `<promise>E2E_VERIFIED</promise>`**：存在未解决 P0（2 项）与未验证落地的 P1（19 项），按任务书 §4 Phase 5 结束本轮，由下一轮继续。
- 未执行 git commit / git push。分支 `feat/claude-code-native`，HEAD 仍为 `a7d3972`。
- 收尾清理（已执行）：删除本轮自建的 E2E 副本、其备份、生成件 `deliverables/禽流感防控_ralphE2E_20261225.pptx`（sha 49c5f99d…，门禁未过，仅压测产物，各 43,657,052 B）与 `/tmp` 下 41 个本轮临时文件；`outputs/verify/ralph_r1_*` 证据 JSON 18 份保留；原稿 b70d828e、工作副本 f91d80df 清理后复算未变。
### 附记（2026-12-26 提交与推送）

用户于 2026-12-26 11:47 显式指令「测试插件/agents 功能，无 bugs 后，再更新插件，同步进插件缓存；同时 GitHub 提交和更新」——此指令覆盖任务书 §5 的「严禁 commit/push」红线，以本次指令为准执行。

- **发布前验证**（workflow `wf_d48ae704-0c7`，4 代理并行，142 s）：回归 10/10 rc=0（`run_regression.py --batch b1798213272` 项目自口径实跑）；插件 agents 实派单冒烟 2/2 成功（`vet-med-ppt-team:verifier`、`vet-med-ppt-team:visual-slide-designer`，persona_seen=true，SubagentStart hook 确认插件加载链路正常）；缓存盘点 9 文件需同步。冒烟中复确认 MACRO-05：verifier 报 plugin.json 注册 6 条目、磁盘 8 文件。
- **插件缓存同步**：`~/.claude/plugins/cache/vet-med-ppt-team/vet-med-ppt-team/3.31.5/` 手动同步 9 个文件（8 个 DIFF + 新增 `scripts/test_deck_surgery.py`），sha256 逐一 SAME；缓存 `outputs/` 3 份历史证据未动。版本仍 3.31.5（未提版），`claude plugin update` 拉不到本分支改动 ⇒ 手动同步为生效路径，需 `/reload-plugins` 或新会话生效。
- **提交清单**（feat/claude-code-native，2026-12-26）：
  - `ff78338` fix(surgery): deck_surgery 与裁判全链路同源 + 19 例测试
  - `ecae328` feat(probe): 探针策略层 + 22 例测试
  - `f87836a` feat(gates): 回归门禁 8→10 套件（yaml/回落表/免检区登记/回归器四处同步）
  - `ae5a81c` docs(adapter): 三态表补策略层语义 + 降级矩阵 4 行
  - `5504cc0` chore(mirror): 分发镜像同步 r1 全部改动（含 CHANGELOG）
  - 本提交（docs(loop)）：本台账与任务书入库 + CHANGELOG Unreleased 条目
- 推送与远端核验结果见 git log / `git status -sb`；台账本体随 docs(loop) 提交入库，推送 SHA 在提交后于会话汇报中给出。
- 待用户裁定 7 项不变（见「待用户裁定」节）。
- 降级披露：本轮为降级执行，3 个可选 MCP 被策略拒绝（fetch、markitdown、context7）。

### 附记 2（2026-12-26 切换 main 作业）

- PR #2 已合并（merge commit `be2201a`，方式与 PR #1 一致），r1 全部 6 个提交进入 main。
- 用户指令（2026-12-26 11:57）「切换到 main 拉取最新，下一轮 Ralph 继续」：**自第 2 轮起在 main 分支作业**——此口径覆盖任务书 §2「仓库仅在 feat/claude-code-native 作业、不动 main」（r1 已合并，main 即最新；任务书系用户指令文件，本轮不改其原文，下一轮以本附记与用户最新指令为准）。
- `feat/claude-code-native` 本地分支保留未删（HEAD `5013dcf` = 已合并内容）。
- 本附记提交在本地 main、暂不推送，随第 2 轮收批或用户指令一起推。




