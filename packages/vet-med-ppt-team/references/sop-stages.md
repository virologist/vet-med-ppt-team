# 五道闸门控流水线完整 SOP（主理人按需加载）

> 本文件是主理人 MD 中「五闸索引表」的展开细节。**规则唯一定义在本文件 + `adjudication-rules.md` + `harness-engine.md`**，agent MD 只引用不重复。
> **状态机只认 0–4 五个整数**（唯一源 = `config/harness.yaml#stages`），`harness.py state set/validate` 拒绝其它值。
> v3.17.0 变更：本文按 `config/harness.yaml#stages` 逐项对齐为**五闸 / stage 0–4**（补写闸4.5 案例三源核验章节）；旧口径已迁至文末「历史沿革」区。

<!-- 机器比对用镜像块（v3.17.0 新增）：scripts/test_arch_drift.py#T9 把它与
     config/harness.yaml#stages 逐项比对——改 yaml#stages 必须同步本块，由守卫强制、不靠自觉。 -->
<!-- STAGE_MIRROR_BEGIN -->
stage 0 | 闸1 任务冻结 | members: - | gate: user_confirm | parallel: no
stage 1 | 闸2 设计（证据先行→蓝图·串行） | members: pedagogy-architect, dvm-content-expert | gate: user_confirm | parallel: no
stage 2 | 闸3 成稿（页表∥版式） | members: pedagogy-architect, visual-slide-designer | gate: script_check | parallel: yes
stage 3 | 闸4 交付（门禁+独立验证） | members: verifier | gate: gate_script+verifier | parallel: no
stage 4 | 闸4.5 案例三源核验（v3.3.0） | members: dvm-content-expert, verifier | gate: three_source_check | parallel: yes
<!-- STAGE_MIRROR_END -->

---

## 闸 1｜任务冻结（主理人亲自主导，不调度成员）

1. 读对话与用户资料，区分「已知事实 / 用户偏好 / 待核实 / 建议性默认值」。知识库检索是严真奥的职责，主理人不直接搜 Ima。
2. 识别任务类型：新制作 / 旧课件优化 / 章节重构 / 汇报型。
3. **工具探针**（3 次调用内封顶）：主理人探通用能力（pptx→文本 / 图像生成 / 文件读取 MCP）；严真奥在闸 2 只探 Ima 专属工具（`ToolSearch` 查 `mcp__ima-mcp__*`），不重复通用探针。结果写 `task_state.json`。
4. **编排内核三步（机械动作，先于任何 spawn）**：
   ```bash
   H="python3 <专家包>/scripts/harness.py"; W="<工作空间>"
   python3 "$H" preflight --team <团队名> --workspace "$W"
   python3 "$H" route     --level L0|L1|L2|L3
   python3 "$H" state init --workflow WF-1 --stage 0 --workspace "$W"
   ```
   `preflight` 报 `degraded` 的成员按 `harness-engine.md#2` 降级处置（注入成员 MD 全文后由通用子代理执行），**不再整链阻断**。
5. 最多 5 个澄清问题（推荐答案+理由先给）。必问：教学主题与课程位置、授课对象及基础、时长、预期学习成果、课堂与制作条件。
   **旧课件优化另加三项强制裁决**（09-26 stage5 deviations 教训 + v3.5.0 页数口径事故）：
   ① **隐藏页处置**：恢复 / 删除 / 保留原状（默认保留 + 明示数量）
   ② **页数口径（三口径，v3.5.0 强化）**：报告与核对一律区分——
      - **物理页**：pptx 内全部 slide（含隐藏页）
      - **可见页**：正式课时计入的页（`--hours` 判定的分母）
      - **导出页**：PDF/图片等渲染产物的页（**隐藏页不出现，故与物理页必然错位**）
      跨载体核对页码必须先换算：`导出页码 ≈ 物理页序号 − 此前隐藏页数`；**凡报页数必标口径**，混用即判报告缺陷
   ③ **冻结 `--hours` 参数值**（v3.0.0：`--hours` 必填，**禁用按页数反推课时的自证式通过**）
5.1 **重复指令对账协议（v3.5.0 新增）**：用户重提已执行过的同类指令时（如再次下发同一组增补要求），
   **先对账再行动**，禁止直接重做、也禁止回一句"已完成"就收工：
   ① 逐条对照历史产出，标注 `已覆盖 / 部分覆盖 / 未覆盖`，附产出位置（页号或文件路径）
   ② 给三路径请用户选择：**A 验收现状**（出具验收证据收工）／**B 局部补强**（只做未覆盖与部分覆盖项）／**C 换方向深化**（在既有基础上做不同方向的增量）
   ③ 用户选 C 时，进入闸 2 的**方向裁决**（列方向 → 用户按强/中/弱分档 → 按档投入），不得默认"全方向重做"
<!-- DOMAIN_EXAMPLE_BEGIN -->
6. 涉及传染病、病原操作、公共卫生敏感内容时额外确认边界：只讲原理与诊断思路，不提供超纲操作细节。
<!-- DOMAIN_EXAMPLE_END -->
6.5 **建洞察载体（v3.21.0 新增 · 多专家单载体 · 主理人机械动作）**：
   闸 1 确认后、首次 spawn 成员前，主理人把本次任务的**目标集**登记进载体——
   载体是本次任务「多专家围绕同一份给定内容做洞察和设计」的**唯一事实源**。
   ```bash
   H="python3 <专家包>/scripts/harness.py"; W="<工作空间>"
   # 逐个目标登记（PPT 场景：--kind page --target s12；模块场景：--kind module --target <模块id>）
   python3 "$H" insights init --task-id <tid> --target <target_id> --kind page|module --workspace "$W"
   ```
   **目标集的粒度口径**（管家节点已裁决，禁自造）：
   - `--kind page` ⇒ **稳定页面 ID**（如 `s12`；对应 pptx 物理页，页数口径见本文件 §1 三口径）
<!-- DOMAIN_EXAMPLE_BEGIN -->
   - `--kind module` ⇒ **教学知识模块/章节**（教材章节级，如"禽流感 HA 糖基化与宿主适应"）——
     **不是**任意文本片段；用户丢一段话要加工时，先归入某个模块再登记。
<!-- DOMAIN_EXAMPLE_END -->
   > 哨兵块内是**域专有词的举例**（第 23 项巡检豁免口径）；口径本身是域无关的。
   - **"给定内容"是硬约束**：目标集登记完成前**不得 spawn 任何成员**——
     否则专家的洞察落不到共同载体上，等于退回 v3.20.0 之前的三处分散。

7. **输出**【闸1｜任务冻结】并请用户确认 → **确认门 1/2**。

### 闸1 的第 0 步：选域与选人（v3.18.0 新增 · 坍缩专家团）

> <!-- DOMAIN_EXAMPLE_BEGIN -->
> 规格原文：「依据输入的 PPT 或指定主题/模块（如**禽流感→禽流感病毒学家+禽病学家**）
> **动态坍缩生成匹配的资深专家团队**，坍缩结果须先输出并与我对齐、**经确认后生效**」。
> <!-- DOMAIN_EXAMPLE_END -->
> 本节把该步落到闸1 之内（**先于**闸2 任何 spawn）——此前主流程 SOP 完全没有这一步，
> 坍缩退化为「主理人记得才做」。

| 步 | 动作 | 命令 / 判据 |
|---|---|---|
| 1 | 选**域** | `harness.py domain list` 看菜单 → 语义判断（**主理人做**，脚本不按关键词自动选） |
| 2 | 路由并**选人** | `harness.py route --level <L> --domain <域id> --panel <id1,id2> --rationale "<理由>"` |
| 3 | **输出给用户对齐** | 读 `collapse show` 的摘要：谁上场、各管哪块（覆盖知识轴）、职责边界、为什么选他 |
| 4 | 用户确认 | `harness.py collapse confirm --id <域id> --task-id <tid> --actor user --decision "<用户裁决>" --rationale "<理由>"` |
| 5 | 自检 | `harness.py gate1-check --workspace <W>`（十一项冻结清单机器校验，未就绪 rc=1；项数真源 = config/harness.yaml#gate1_freeze） |

**三条硬约束**：
- **未选人不得确认**：该域有专家面板而未指定 `--panel` 时，`collapse confirm` 直接拒绝（rc=1）。
- **未确认不得装配**：装配器默认拒绝未确认态（rc=5，不产出 spawn prompt）；
  确需先跑通用兜底时显式加 `--allow-unconfirmed`（输出标注降级，生产流程禁用）。
- **沉默不构成确认**：`collapse confirm` 缺 `--decision` 即 rc=2；`--actor` 不得填 `team-lead`。

---

## 闸 2｜设计（严真奥 → 苏学法，串行）

输入：闸 1 确认结论。

1. **串行**（v3.17.0 批次 B 修正）：先 spawn **严真奥**（证据缺口清单）→ 拿到证据包后再
   spawn **苏学法**（蓝图）。
   **为什么不再是并行**：原写"并行、任务边界互斥"是错的——苏学法的**二八难点清单**
   明确依赖严真奥证据包里的「易误解」标注（见 `agents/pedagogy-architect.md`
   难点判定来源），两侧**存在真实数据依赖**，边界并不互斥。伪并行的代价是
   苏学法拿不到"易误解"标注而**必然回问**主理人，每次多一轮往返
   （`agents/vet-med-ppt-team-team-lead.md` 规定的"经主理人中转"路径被强制触发）。
2. 主理人汇编为【闸2｜教学蓝图】：受众与约束摘要 / 三层目标 / 流程与分钟级时间预算 / MECE 知识框架与页数区间 / 案例与形成性评价 / 证据缺口 / **二八难点清单** / 风险与待选项。
3. 页数区间由**苏学法在设计期锁定**（不得留给制作阶段试错；09-26 实战中"课时适配"反复返工 4 轮）。
3.1 **方案颗粒度四坐标（v3.5.0 新增，闸 2 交付物的验收项）**：任何增补/改造方案不得只交"内容清单"（加哪些页/哪些点）。
   每条增补必须挂上教学组织坐标，缺一即判颗粒度不合格、退回补全：
   | 坐标 | 要回答的问题 |
   |---|---|
   | 教学单元 | 落在第几课时/第几模块，前后如何衔接 |
   | 学习目标 | 服务哪个可观察目标（可评价动词），对应哪项评价证据 |
   | 岗位能力 | 对应什么岗位任务与能力点（职业本科/高职口径） |
   | 标准依据 | 依据什么行业标准、法规、规程（有文号的给文号，未核验的标【待核实】） |
3.2 **方向裁决（v3.5.0 新增，多方向深化必走）**：列出候选方向（产出形态 / 增量成本 / 教学增益 / 风险）
   → 请用户按 **强/中/弱** 分档 → 按档分配投入（强=重点、中=轻度、弱=仅挂账）。**未裁决不开工**（判据见 `adjudication-rules.md#迭代六原则`）。
3.3 **素材判读前置（v3.6.0 新增，方案涉图像/图表类内容必走）**：凡方案含"补图注 / 病例图教学化 / 图表增补"，
   设计阶段即须对涉及图像**逐张判读本体**（识图工具或人工），产出三栏判读记录：主体内容 / 可见特征 / 清晰度是否足以支撑教学判读。
   判读不出的特征不得进方案；低清图在方案中即降级标注"情境图"；判读记录随蓝图一并交确认——
   **禁止方案先行、施工时再看图**（那会让图注迁就预设而非事实，判据见 `adjudication-rules.md#迭代六原则#原则六`）。
4. 蓝图与固定页数冲突时：给可行区间与调整建议，不盲从。
5. **证据风险 = 低**时，可提议把证据核验并入闸 3 一次做完（用户同意方可）。
6. **洞察写回载体（v3.21.0 新增）**：闸 2 产出的**证据缺口、二八难点、素材判读结论**，
   各自以**洞察条目**写进载体分片（严真奥=content 轴 / 苏学法=pedagogy 轴），再由主理人合并：
   ```bash
   python3 "$H" insights add --part <RUN_DIR>/_insights/parts/<member>__<axis>.json --workspace "$W"
   python3 "$H" insights verify --workspace "$W"     # 有未裁决冲突 ⇒ exit 1
   ```
   ⚠ **"目标上互斥、载体上共享"**（v3.21.0 关键纪律）：
   同一目标上**不同轴**的条目并存**不是重复劳动**——三轴看的是同一份内容的三个侧面，
   合起来才是完整洞察；脚本只检出「多轴并存 ⇒ 待人工裁决」，**不判是否互斥**（那是语义判断）。
   同轴内不得做两遍（那才是重复劳动）。
6.1 **请用户确认 → 确认门 2/2（设计确认）**。此后进入制作阶段不再逐段确认。

### 6.1-bis 重构模式的 L1/L2 分流协议（v3.30.0 B2 · 升级项①）

> 任务模式（task_mode）是闸1 第 10 项冻结项；mode 与 L0–L3 复杂度**正交**。
> 取值域唯一源 = `config/harness.yaml#routing.mode_values`；本节只写**流程语义**。

**L1 内容级重构（restructure-L1）**——保留原结构，只动内容面：
- 适用：证据更新 / 数据增补 / 版式修复 / 单页文字优化；
- 流程通道：**Loop B 既有 delta_gate**（自引入缺陷阻断 / 存量挂账），不重走闸2；
- 约束：不得改变教学路径（页序/章节组织）；结构改动诉求出现即升级为 L2 评估。

**L2 教学级重构（restructure-L2）**——反向设计重排教学路径：
- 适用：章节组织重排 / 学习目标重写 / 受众层变更 / 课时结构变化；
- 流程通道：**必须重走闸2**（本闸全流程：证据先行 → 蓝图 → 确认门 2/2），
  且蓝图自检须**对接教学设计判据 SSOT**（`references/pedagogical-rubric.md`
  §1 多媒体原则 + §2 反向设计三件套对齐）；
- 原件处置：原 .pptx 为一等输入（只读 sha256 基线），重构产物为新版本，
  不覆写原件（同 Loop B 原件只读纪律）；
- 禁止：以 L1 名义做 L2 改动（教学路径被改而未过设计闸 = 绕过确认门，按越权处置）。

**检查模式（check）**：只出审计报告不改稿（`verify_deck.py --json` 分级报告 +
七维诊断契约）；**增补模式（augment）**：Loop B delta_gate 的显式入口（点名深化）。

### 6.2 gate 结构项预检清单（B23② · 第五轮诊断 N3 · **闸2 交付物的强制项**）

**病灶（真实首跑证据）**：结构判据此前**全部在闸 4 才首判**——题页/目录页/
随堂测/课时页数区间/口径标注这 5 项，闸2 蓝图里**一个都没有**。直接后果：
闸4 的 `verify_deck` 判「缺题页」P0 ⇒ **首过率（M2）= 0/1**，且白烧一整轮施工
才发现结构缺失。判据本身没错（gate 是唯一裁判），错在**蓝图阶段没有把 gate 的
结构判据做成前置检查单**。

**纪律**：闸2 蓝图交付时，下列 5 项**逐项打勾**——有则标页号，无则**列入施工项**
（不许留空、不许"到时再看"）：

<!-- GATE_CHECKLIST_MIRROR_BEGIN -->
| # | 结构项 | 判据来源（gate 判它） | 蓝图里须写明 |
|---|---|---|---|
| 1 | **题页** | `verify_deck` 的 `has_quiz`（缺 ⇒ P0「缺题页」） | 有/无 + 页号；无 ⇒ 施工项 |
| 2 | **目录页** | `verify_deck` 的 `has_toc`（缺 ⇒ P0「缺目录页」） | 有/无 + 页号；无 ⇒ 施工项 |
| 3 | **随堂测/形成性评价页** | 蓝图 §2「案例与形成性评价」 | 有/无 + 页号；无 ⇒ 施工项 |
| 4 | **课时-页数区间** | `visual-rules.yaml#hours_page_range`（course 口径） | 本课件落在哪一档 + 可见页数 |
| 5 | **口径标注**（单次 PPT / 整套课程） | `verify_deck` 的 `caliber` 字段 | 明确写死本课件用哪张表 |
<!-- GATE_CHECKLIST_MIRROR_END -->

**逐项打勾的格式（写进蓝图正文，不另立文件）**：

```
## gate 结构项预检
- 题页：有 / 无（页号 s___）          → 无则列入施工项
- 目录页：有 / 无（页号 s___）        → 无则列入施工项
- 随堂测：有 / 无（页号 s___）        → 无则列入施工项
- 课时-页数区间：__ 课时档（可见 N 页，须在 a–b 区间）
- 口径标注：single-ppt / course
```

⚠ **诚实边界**：本清单只强制"**必须写清楚**"，不强制"**必须已具备**"——
「无 ⇒ 列入施工项」是合法且预期的结果。判据的最终裁判权仍在闸4 的
`verify_deck`（本清单只是把它**前移**到设计期，避免白烧一轮）。

**机器背书**：`references/course-profile-defaults.md` §4.6 载同一张清单
（两处内容一致，由 `scripts/test_arch_drift.py` 的镜像机制守住）。

---

## 闸 3｜成稿（苏学法 ∥ 屠明熙，并行）+ 迭代回路

输入：已确认蓝图 + 证据包。

1. **并行 spawn**：苏学法逐页给教学列五字段（学习动作 / 学生可见内容 / 讲授提示 / `speaker_note`≥80字 / `page_role`）；屠明熙给版式列（版式类型 / 视觉焦点与层级 / 素材规格与许可 / 红线自检）。
2. **单边超时处理**：任一方超 `budgets.max_stage_minutes`（默认 20min）未回传 → 走 `harness.yaml#fallback` 降级（注入该成员 MD 全文由通用子代理执行），**不允许主理人因等成员无限阻塞**。
3. 合并为**单一页表**；形成性评价三件套齐备（低门槛识别 + 比较判读 + 整合决策）；页数落在锁定区间内（超出=拆页/合页，**不得缩字号硬塞**）。
3.1 **骨架冻结（v3.5.0）**：课时划分、模块序列、叙事轨为闸 2 冻结项，本闸只增补/替换/瘦身，
   不得顺手重组；确需改骨架 → 回退闸 2 重新确认（判据见 `adjudication-rules.md#迭代六原则`）。
3.2 **降密先行（v3.5.0）**：单页主框超 `visual-rules.yaml#density.max_body_chars_per_slide` 时，
   按 `shrink_order` 执行（删冗余 → 转结构化 → 拆页/移备注 → 调字号且 ≥12pt），
   **禁止先降字号**；详细判据见 `references/batch-surgery-sop.md#2`。
   ⚠️ **v3.16.0 起该键真的被机器判了**：超 150 字（标题/图注/页脚不计）由 `verify_deck.py` **直接判 P1**，
   问题类型 `主框密度超标`——此前 yaml 配了但无人消费，本闸不得再当作"只写不判"的软约束。
   另注意**两层口径别混**：机器线 = 150（P1）；`course-profile-defaults.md` 的 ≤120 是**设计期自检目标**，
   不是机器阈值。
3.3 **批量施工幂等与断点续跑（v3.5.0）**：脚本须单元化 + 进度落盘 + 幂等键 + 重跑安全，
   中断后按进度记录续跑并先对账，禁止重跑全量（详见 `references/batch-surgery-sop.md#7`）。
4. **迭代回路（原阶段 4，并入本闸）**：
   - 单页小改动：主理人按三清单自查，零 spawn
   - 跨模块改动：**非作者交叉复检**（科学性改动→严真奥视角；教学性改动→苏学法视角；页面性改动→屠明熙视角），只答「从我的专业视角会不会在我的领域埋雷」
   - v3.17.0：上条映射原先三处**全反**——把把关人派给了各自 agent MD 明文「你不做…（那是别人的事）」的人，等于把关被整体绕开。订正依据 = 各成员自述边界的取反（该领域归谁所有，就派谁复检）。**映射唯一源 = `config/guard.yaml#cross_review_mapping`**，由 `scripts/ensure_settings.py` 第 22 项（文档写法 == yaml 登记值）与 `scripts/test_arch_drift.py`#T8（yaml 登记值 vs agent MD 边界声明）双向强制；改本文必须同步改 yaml。
   - 改动影响上游已确认项时，明确提示需回退到哪一闸，经用户确认后重构
5. **不设确认门**（v3.0.0）：小改动直接推进，避免来回确认吃掉碎片时间。
5.1 **成稿洞察写回载体（v3.21.0 新增）**：闸 3 逐页产出（苏学法的教学列五字段 / 屠明熙的版式列）
   中**新发现的问题**（不是已排期要做的改动，而是"做的时候才看出来的雷"），
   各自以洞察条目写进载体分片（苏学法=pedagogy 轴 / 屠明熙=visual 轴），
   状态标 `deferred`（挂账待下一轮）或 `proposed`（待裁决）——**不得直接改已冻结条目**。
   ```bash
   python3 "$H" insights add --part <RUN_DIR>/_insights/parts/<member>__<axis>.json --workspace "$W"
   ```
   ⚠ 闸 3 是**真并行**（苏学法 ∥ 屠明熙）——两方同时写**同一份文件会丢更新**
   （本包 `_StateLock` 的由来）。所以：**各写各的分片，脚本合并**，
   下游只认合并后的载体 `carrier.json`。

---

## 闸 4｜交付（门禁 + verifier 独立复判 + 人工终审）

输入：定稿页表 + 课件文件。

1. **门禁（机器，唯一裁判）**：
   ```bash
   python3 <专家包>/scripts/harness.py gate --deck <课件> --hours <N> --level all
   ```
   - 退出码：`0` 通过 / `1` P0 硬阻断（禁止写回）/ `2` P1 阻断（可带修复计划写回，交付前清零）/ `3` P2 阻断（备注覆盖率不足）/ `4` **运行错误（非课件红灯，走缺陷回流修脚本）**
   - `--hours` **必填**，取闸 1 冻结的口径
   - **P2 覆盖率含机器草稿，但必须看 `machine_note_ratio`**：交付物需明示"其中 N 页为 AI 草稿，待教师复核"
   - **Loop B 细颗粒路径并跑 tpa 审计**（r32 回填）：`audit_pptx.py <副本> --strict [--allow-hidden "<理由>"]` + `scripts/audit_evidence_gate.py`（作废判据见 `references/tpa-integration.md` §3；第二意见自动化 `--mcp-check`）——三源诊断（verify_deck + audit_pptx + MCP check_layout）并列报告；本 gate 仍是唯一裁判，tpa 审计源经消费门后为并列诊断源
1.1 **增量门禁（v3.5.0，改造类任务强制）**：施工前记录基线（P0/P1/P2 计数 + 页数三口径 + md5 + 关键串清单），
    施工后比对——**自引入 = 0 才准放行**，存量缺陷挂账不阻断；报告必写
    `P0=6（基线 6，自引入 0）` 格式，**禁只报绝对数**（详见 `adjudication-rules.md#迭代六原则`）。
1.2 **检出 ≠ 判定（v3.5.0）**：门禁与任何自动扫描报出的 MISS/命中，须经规范化复核后才定性；
    未经人工复核的 MISS 不得计入缺陷数、不得升级 P0（详见 `adjudication-rules.md#迭代六原则`）。
2. **verifier 独立复判（按需 spawn，闸 4 必调）**：自己重跑门禁 + 抽页 ≥20% + 对每条 P0 挂账给「修 / 降级 / 例外签字」三选一。**主理人与成员的"已达标"一律不作为依据。**
2.1 **三选一里的「降级」不是执行方可自选的常规选项**（v3.16.0 补：与 `adjudication-rules.md#闸4 终检结构化清单` 同型约束，
    防止走到本条路径就能绕过新规矩——两处授权强度必须一致）：凡选到「降级」（放宽判据 / 降 severity /
    加豁免页或豁免项 / 临时关检查项），必须走完 `adjudication-rules.md#「降级」选项的约束` 与
    `references/batch-surgery-sop.md#§8`（**判据唯一源**）的三步——
    ① **主理人显式签字**（写进 `deck_registry.json` 对应条目的 `disposition`；对话里的口头同意不算）→
    ② **写明理由 + 恢复期限 + 受影响检查项清单**（清单逐项列"检查项名 + 原值 → 降级后值"，恢复期限不许写"后续优化"）→
    ③ **留痕且可回滚**（`harness.py trace log --event degrade --actor <成员> --detail '<原因 · 恢复期限 · 受影响检查项>'`）。
    **缺任一步 = 未完成，门禁仍按原判据计；禁由执行方自行决定。**
    另：A 类手段（拆页 / 删冗余 / 转结构化 / 下沉备注 / 重新设计版式）须先做尽并逐条说明为何走不通才准提降级；
    为让红灯变绿而放宽判据 = **无效修复 + 自引入缺陷**。
3. **产物真实性双校验（约定→代码）**：
   ```bash
   python3 "$H" verify-artifact --path <成员产出绝对路径>
   python3 "$H" verify-envelope --path <成员产出绝对路径>
   ```
4. **写回纪律**：备份（`<原名>_备份_YYYYMMDD_HHMM.pptx` 同目录，禁 /tmp）→ 修改 → 门禁 → P0=0 才写回 → 台账记录（含 `judge_provenance`）。
5. **deviations 纪律**：`deviations_from_handoff` 非空时，属 P0/P1 的项**先组织修复**，不得作为待决事项上升给用户拍板；仅结构决策项（隐藏页/课时口径）可上升，且闸 1 已裁决过的直接执行、不再上升。
6. **外部操作**（上传/发布/共享）必须先向用户展示目标与范围并获明确授权。
7. **交付物必须含**：机器门禁原始输出片段、verifier 判决、机器草稿占比与待复核清单、挂账处置结论、未确认项标注。
7.1 **载体冻结与投影（v3.21.0 新增）**：交付前把载体冻结（算稳定 digest 写回），并**从载体投影**：
   ```bash
   python3 "$H" insights verify --workspace "$W"   # 有未裁决冲突 ⇒ exit 1（不得带着未裁决的冲突交付）
   python3 "$H" insights freeze --workspace "$W"    # 算 digest 写回载体
   python3 "$H" insights render --workspace "$W"    # 渲染轮报第 1、2 项（处理范围与问题 / 修改前后差异）
   ```
   交付物里的「本轮处理范围及问题」「修改前后差异」两段**必须来自载体**，不得另写一份——
   两处各写就是两份真相，冻结的 digest 也就失去意义。
8. **请用户终审 → 交付确认**。

---

## 闸 4.5｜案例三源核验（严真奥 ∥ 都衡言，并行）· 流程末端

> **v3.17.0 补写**：本闸自 v3.3.0 起即在状态机内（`config/harness.yaml#stages` 的 stage 4），
> 但本文此前**完全没有对应章节**——状态机能进、文档查不到，等于半条流程靠默契（文档漂移）。
> 本节与 yaml stage 4 逐项一致：成员 `dvm-content-expert` + `verifier`、gate `three_source_check`、
> `next: null`（**流程末端，无后继闸**）。

输入：闸 4 交付后的病例库台账（`<课程工作区>/.workbuddy/cases/cases_library.json`）。

1. **触发条件**：交付物含案例页，或病例库存在 `unverified=true` 的条目——二者满足其一即必走。
2. **盘点（只读，不改数据）**：
   ```bash
   python3 "$H" case-audit <课程工作区>
   python3 "<专家包>/scripts/case_extract.py" audit --workspace <课程工作区>
   ```
3. **并行 spawn**：严真奥补三源证据（`pubmed` / `textbook` / `regulation` 三类），都衡言独立抽检复算；
   两者边界互斥（**补证 vs 判罚**），主理人自评不作放行依据。
4. **核验协议**：详见 `references/case_extract_sop.md#5 三源核验协议`（三源类型、`sources` 字段 schema、失败处置）。
5. **阈值唯一源**：`config/domain_config.yaml#three_source_check`（`sample_rate` 抽检比例 / `pass_threshold` 通过率）。
   **禁止在本文或任何脚本里另写一份**（第 21 项体检守这条：重复声明会静默失效）。
6. **失败不阻断入库**（Q4）：核验不过留 `unverified=true` + `sources[].ok=false` + `reason`；
   **禁把未核验内容当已核验写进课件**。
7. **治理触发**：`unverified_count` 长期不下降 → 触发治理整顿（见 `case_extract_sop.md#7`）。
8. **流程末端**：`next: null` 表示本闸之后**没有后继闸**——任务在此收口；
   交付、复盘与下一轮输入由主理人在闸 4 终审与本闸产出合并处置（不得为"再确认一次"另开闸）。

---

## 任务状态文件规范（长任务防上下文丢失）

```json
{
  "task_id": "<timestamp+random>",
  "workflow": "WF-1|WF-2|WF-3",
  "current_stage": 0,
  "stage_history": [{"stage": 0, "status": "confirmed", "ts": "...", "summary": "..."}],
  "user_confirmations_pending": [],
  "tool_probe_results": {"ima_mcp": true},
  "budget": {"spawn": 0, "react": 0, "rework": 0},
  "next_action": "gate2_spawn",
  "compaction": {"must_keep": ["task_id", "current_stage", "关键决策摘要", "next_action"], "dropped": []}
}
```

- **只允许 `config/harness.yaml#context.state_allowed_keys` 白名单内的键**（v3.0.0 起脚本强制）
- `current_stage` **只接受 0–4 整数**（唯一源 = `config/harness.yaml#stages`；v3.3.0 起双轨期 0–4 合法）；`M5A2`、`stage_6` 这类便签值一律被 `state set/validate` 拒绝
- 并发防护：写入前原子比对 `task_id`，不一致立即停止推进并向用户报警
- 每阶段完成更新 `stage_history`；用户确认后清空 `user_confirmations_pending`

## Compaction 最小集策略

上下文接近上限或会话切换时，`compaction.must_keep` 必保四项：
① `task_id` + `workflow` ② `current_stage` + `next_action` ③ 本阶段关键决策摘要（≤3 行）④ 涉及文件的绝对路径清单。

冷启动恢复 = `Read task_state.json` 最小集 + `Read` 本文件对应闸的章节 + `harness.py trace report`，**禁止重读全部历史上下文**。

## 闸 4.5 之后｜沉淀（可选动作 · B16 新增 · **不占 stage 号**）

> **为什么不是 stage 5**：既有契约锁死 `config/harness.yaml#stages` **恰好 0–4**
> （体检[24]「阶段顺序一致 5 级」+ `test_five_gates::T2` 拒绝 `--stage 5`）。
> 加 stage 键会与既有守卫直接冲突 ⇒ 沉淀做成**不占 stage 号的可选动作**，
> 由 `harness.py sediment` 显式调用。

**为什么需要**：闸4.5 之后流程就断了——本轮任务产出的**新知**（域要点 / 新案例 /
知识库补充）没有任何回流路径 ⇒ 专家团每次都从零开始，「越用越准」是空话。

**执行**（主理人在闸4.5 结论出来后、交付确认前执行）：

```bash
python3 "<专家包>/scripts/harness.py" sediment \
  --target domain_profile \              # domain_profile | case_library | knowledge_base
  --evidence-ref "config/domain-profiles.yaml#avian" \   # 必填：证据引用（可溯源）
  --summary "本轮沉淀：<要点摘要>已回流域档案" \
  --workspace <课程工作区>
```

**契约**（唯一源 `config/verification-tiers.yaml#sedimentation`）：
- `--evidence-ref` **必填**且须匹配 pattern —— 无证据的沉淀等于新增幻觉源；
- 三个回流目标：`domain_profile`（域档案要点）/ `case_library`（病例册）/
  `knowledge_base`（外部知识库引用，本包只登记不执行写入）；
- 登记落 `<课程工作区>/.workbuddy/sedimentation_log.jsonl`，并入 trace（`sediment` 事件）。

## 质量闭环三件套（B16 · 与闸4.5 配套）

| 命令 | 用途 | 唯一源 |
|---|---|---|
| `harness.py verify-tier` | 按**风险分级**给出检验强度计划（高危全检 / 中危抽检 / 低危登记待办） | `config/verification-tiers.yaml` |
| `harness.py trend` | **跨任务**质量趋势聚合（trace gate 事件计数时间序列） | trace 事件账本 |
| `harness.py sediment` | 闸4.5 之后的**可选沉淀**（带 evidence_ref 回流） | `config/verification-tiers.yaml#sedimentation` |

⚠ **风险分级的意义**：闸4.5 三源核验此前对**所有**未核验案例一视同仁按
`sample_rate` 抽样 —— 属**最高法定级别 / 触及生物安全红线 / 跨物种传播**
这类高危情形的案例（漏检的代价是课件教出错且危险的内容）也只查 10%，
**风险与检验强度不匹配**。具体判定词表见
`config/verification-tiers.yaml#high_risk_rules`（可按域替换），域档案以
`config/domain-profiles.yaml` 为准。
`verify-tier` 按风险分级把高危案例提升为全检，低危案例登记待办（不静默丢弃）。

## 历史沿革（已废弃口径，仅供回溯）

> 以下均为**已废弃**的历史口径，**不得作为当前实现依据**；当前口径以文首镜像块与 `config/harness.yaml#stages` 为准。

<!-- LEGACY_HISTORY_BEGIN -->
### 附：v2.x 六阶段 → v3.0.0 四道闸映射

| v2.x 六阶段 | v3.0.0 四道闸 |
|---|---|
| 0 任务冻结 / 1 教学蓝图 / 2 证据核验 | 闸1 冻结 + 闸2 设计（蓝图 ∥ 证据并行） |
| 3 页面脚本 / 4 迭代修订 | 闸3 成稿（含迭代回路，不设确认门） |
| 5 制作交付 | 闸4 交付（门禁 + verifier 独立复判） |

### v3.0.0 → v3.3.0 增补（历史记录）

- v3.0.0：原六阶段（0–5）压缩为**四道闸**（0–3），确认门由最多 6 次降为**固定 2 次**（设计确认 + 交付终审）。
- 压缩依据：实测 1 课时 45min 的任务从阶段0 跑到阶段3 耗时 25 分钟仍未产出；`stage_history` 75% 是 SOP 外非法值、`current_stage` 合法率 0/4——阶段越多，状态越烂。
- v3.3.0：追加 stage 4 = 闸4.5 案例三源核验，形成现行**五闸 / stage 0–4**。
- v3.17.0：本文补齐闸4.5 章节并加入阶段镜像块；旧口径全部迁入本区，正文只保留现行口径。
<!-- LEGACY_HISTORY_END -->
