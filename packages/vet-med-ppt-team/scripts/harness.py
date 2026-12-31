#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
harness.py — vet-med-ppt-team 编排内核（确定性工程层）v3.31.6
为什么要有这个文件（2026-09-29 基线实测教训）：
  1. 苏学法（pedagogy-architect）连 spawn 三次全部 `not available`，而现行规则
     "Agent 不可用＝任务阻断" → 整条流水线在阶段 3 停摆。纪律越严，缺降级越致命。
  2. 严真奥被平台登记为 `agentType=general-purpose`（成员 MD 未注入），平台不报错，
     主理人完全不知情 → 静默降级。
  3. 全程无执行日志、无预算计数、无耗时统计，A/B 无法对比。

v3.4.0（2026-10-14 专家团治理批）：
  + R1 doctor 子命令——LLM 友好"可发现性表"，一次返回所有 9 子命令的 usage/examples
  + R2 修 budget check 矛盾（kind=None 路径返回 0 退出而非 exceeded=true）
  + R3 修 trace report 死值（event='event' 标 + stage_seconds 空字典注释 + 4 缺失成员提示）
  + R5 spawn 子命令——主理人/脚本可显式 spawn 某 agent 写 trace
  + R6 token 估算字段（input_chars/output_chars）入 trace

v3.4.1（2026-10-14 待办收尾）：
  + R11 stage 子命令——主理人编排循环在每个闸切换时显式发 stage_enter/stage_exit，
    让 trace report 的 stage_seconds 真正有数（此前无入口发事件，字段恒空）；
    带孤儿 exit 防护（同 stage 无未闭合 enter 时警告，防 stage_seconds 静默丢失）

v3.4.2（2026-10-15 P0-P3 全量执行）：
  + P0-3 verify-ref 子命令——cases_library.json 文献引用预检（假 PMID 黑名单
    + 缺 verified_at 时间戳红线 + 格式预检），不依赖 PubMed 联网实检
  + P0-1 sweep 子命令——从 CHANGELOG v3.1.0 失落的"闸外收编"能力落地：递归扫
    全量 pptx → gate 收编 deck_registry（judge_provenance 保留）
  + P1-1 stage 工具采用闭环——主理人 MD 收尾步强制 stage_seconds 贴交付物
  + P1-2 member_return/degrade 事件——成员回传与降级落 trace
  + P1-4 trace report 增 token 汇总（按 actor 聚合 + 预算使用率）

v3.4.3（2026-10-15 采用迁移批，裁决=稳健核心10项）：
  + A1 堵 --event 死值源（trace log 漏写/显式死值一律 exit 2，v3.4.0 R3 只清了已生数据）
  + A2 verify-ref 增 --online（PubMed esearch 联网核验）+ --write-back（受控写回：
    门禁→.bak 备份→写回→复检）——消除 v3.4.2 P0-2 "脚本直写绕过 verify-ref" 旁路
  + E6 doctor 首跑归档；A3 eval 周期化（外部 automation 承接，不在本文件）

v3.5.0（2026-10-17 实战经验治理批）：
  + 迭代四原则抽象（骨架冻结/方向裁决/增量门禁/检出≠判定）——规则落在
    references/adjudication-rules.md 与 config/harness.yaml#delta_gate，本文件未改逻辑
  + 页数三口径（物理/可见/导出）落在 sop-stages.md#闸1；重复指令对账协议同处

v3.6.0（2026-10-17 迭代实战治理批）：
  + 迭代四原则扩为六原则，新增"插入物避让"（v6 流程条 +8、v7 图注 +5 处自引入重叠）
    与"素材判读红线"（v7 识图发现 5 张低清新闻图 + 1 张无预设病变）
  + harness.yaml#delta_gate 扩 insert_spatial_audit / insert_font_at_creation /
    image_caption_requires_reading / caption_missing_element_policy
  + OOXML 病例 13–14（GEO-003 空间冲突 / API-001 属性名凭记忆猜测）——登记未实现

v3.7.0（2026-10-17 诊断颗粒度升级批）：
  + 七维精准诊断双路由（**历史记录**：当时量规唯一源=下游 skill teaching-ppt-studio/
    references/seven-dimension-rubric.md，本团只引路径不复制——防双源漂移。
    ⚠ 该口径已于 v3.17.0 作废，量规已内化进本包，见下方 v3.17.0 段）
  + 三级修复路由（大修/中修/细节修，按侵入性）与既有 A/B/C 三轨（按手段）正交
  + config/domain_config.yaml#ai_literacy 落维⑦ AI 融合与数智素养
  ⚠ 本批未改本文件任何逻辑；v3.5–v3.7 的变更全部落在 references/ 与 config/。
  ⚠ 本版同时修 P-1 版本对齐：docstring 与 doctor 自报版本从 v3.4.3 补齐到 v3.7.0
    （实证：v3.5–v3.7 三版推进时只改了 config/ 与 references/，本文件的版本段与
    doctor 常量被漏掉；且 .claude-plugin/plugin.json 也漏在 3.4.4——四处版本号各说各话）。
  机器背书：ensure_settings 第 14 项 check_version_consistency（版本号一致性巡检）。

v3.9.0（2026-10-22 双层 Loop 契约下沉批）：
  + loop 子命令——v3.8.x 把 loop_a/loop_b 写进 config、把五条指令与终止五类写进
    references/dual-loop-governance.md，但本文件从未含 loop 子命令，"逐轮停等""部分
    接受只冻点名条目""sha256 漂移即失效""沉默不推进"全是 Markdown 纪律。本次把可判定
    部分下沉为代码：start/intake/add-item/status/resume/continue/rework/freeze/
    verify/make-gate/block/terminate/check-path 共 13 个动作。
  + check-path 实现 loop_a.forbidden_paths 与 loop_a.scope 的写前越界校验
    （此前 dual-loop-governance §8 第 3 项自认"非代码级强制"）。
  + 机器背书：scripts/test_loop_state.py（33 例）与 ensure_settings 第 7 项
    （v3.9.0 起跑全部 test_*.py，此前只跑 test_harness.py，新增套件挂了体检看不见）。
  ⚠ 诚实边界：本段不判定条目内容的专业对错，也拦不住成员的实际写文件动作（平台无
    hook）——它校验的是"路径是否越界"与"状态推进是否合规"，不是沙箱，不得对外宣称
    "两环隔离已由代码强制"。

v3.17.0（单一数据源 / 裁判规则落地 / 质量收敛批）：
  + F2 删重复声明源：harness.yaml#budgets 的 three_source_sample_rate /
    three_source_pass_threshold 删除（与 domain_config.yaml#three_source_check 重复声明，
    而 verify_deck.py 只读后者 → 改前者静默失效）。`budget --kind three_source_*`
    改读 domain_config.yaml，输出明示 config_source 与真实执行者；缺值只告警不补内置值。
  + F3 内容判据落地：verify-envelope 不再只判"字段存在且非空"，改按
    references/result-envelope.yaml#validation.content_rules 判 confidence 裸标签、
    deliverable_summary 裸表述、status/issues 一致性、metrics 键子集——
    词表/正则/阈值全在 yaml，代码只执行；规则无执行器时显式告警。
  + F6 质量收敛判据：loop continue 落 quality_history（**报告优先**：
    --verify-json <verify_deck 报告> > --p0/--p1/--p2 手工自报；来源写进快照的
    source 字段与 trace，报告缺字段即报错不静默取 0）；
    连续 no_progress_threshold 轮 P0+P1+P2 合计未下降 → exit 1 + trace 事件 no_progress +
    终止建议（v3.17.0 B3-4：P2 已纳入——否则"只补备注覆盖率"这一有效推进会被误杀）。
    终止原因改读 harness.yaml#loop_b.termination（唯一源）。
  + 七维量规唯一源**收敛到包内**（治双副本漂移）：唯一执行源=包内
    references/seven-dimension-rubric.md；下游 skill teaching-ppt-studio 的同名副本
    **仅作上游对照源**，不一致时**一律以包内为准**。下游副本**不删除**（不在本包管辖范围，
    删除会造成引用方悬空）——收敛靠「声明 + 指向」实现。逐行 diff 结论见该文件顶部
    「差异摘要」段（下游 148 行 → 包内 208 行，本包为超集）。

本脚本把"提示词里的纪律"下沉为"代码里的约束"，全部参数读 config/harness.yaml（禁硬编码）。
它只做确定性事务（路径解析 / 状态校验 / 计数 / 日志 / 进程调用），
不做任何语义判断（识别、匹配、权衡仍归 LLM 与主理人）。

用法（推荐先跑 `python3 scripts/harness.py doctor` 看可发现性表）：
    python3 scripts/harness.py doctor     # 所有子命令的 usage/examples/exit_codes
    python3 scripts/harness.py preflight  [--team <团队名>] [--workspace <路径>]
    python3 scripts/harness.py route      --level L0|L1|L2|L3 [--domain <域id>] [--task-id <id>] [--rationale "<选型理由>"]
    python3 scripts/harness.py domain list|show [--id <域id>] [--workspace <路径>]      # v3.17.0：域档案菜单（给 LLM 选域用）
    python3 scripts/harness.py collapse list|show|confirm --id <域id> [--task-id <id>] [--rationale "<选型理由>"]  # v3.17.0：坍缩产物确认
    python3 scripts/harness.py state init|get|set|validate  [--workspace <路径>] [--stage N] [--key K --value V]
    python3 scripts/harness.py budget check|spend|reset --kind spawn|react|rework [--n 1] [--workspace <路径>]
    python3 scripts/harness.py trace log|report  [--event E] [--actor A] [--detail D] [--workspace <路径>]
    python3 scripts/harness.py spawn     --agent <成员名> --task-id <id> [--stage N] [--input-bytes N] [--output-bytes N] [--workspace <路径>]
    python3 scripts/harness.py stage     --action enter|exit --stage 0-4 [--task-id <id>] [--note <备注>] [--workspace <路径>]
    python3 scripts/harness.py gate --deck <课件.pptx> [--hours 2] [--level P0|P1|all] [--workspace <路径>]
    python3 scripts/harness.py template-audit --root <课件根目录> [--json <出>] [--require-registered] [--workspace <路径>]
    python3 scripts/harness.py loop start|intake|add-item|status|resume|continue|rework|freeze|verify|make-gate|block|terminate|check-path|batch-open|batch-close|batch-status|review|retrieval|baseline|delta|geo-baseline|defaults [--loop a|b] [--actor <写者>] [--workspace <路径>]

退出码：0=正常  1=存在需处置项（降级/预算超/状态非法）  2=用法错误  3=依赖缺失
        （⚠ gate 子命令例外：退出码 0-4 为 gate 专用质量语义，见
          config/harness.yaml#gate_exit_codes；依赖缺失/运行错误在 gate 一律 exit 4，
          不占 3「P2 阻断——备注覆盖率未达标」——r12 评审 HAR-F3）
"""

import argparse
import errno
import hashlib    # v3.9.0：Loop B 冻结/失效判定与原件只读核验的 sha256 证据
import json
import os
import re         # v3.9.0：两环目录越界校验的通配匹配
import subprocess
import sys
import tempfile
import time
import urllib.request    # v3.17.0 B3-3：textbook/regulation 存在性核验的联网通道
from datetime import datetime
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
HARNESS_YAML = os.path.join(PKG, "config", "harness.yaml")
AGENTS_DIR = os.path.join(PKG, "agents")
TEAMS_DIR = os.path.expanduser("~/.workbuddy/teams")

# ── v3.20.0：Loop 契约判定层（scripts/loop_contract.py）──────────────────
# loop_a / loop_b / delta_gate 三段 34 个叶子键里**可判定的 32 个**，唯一执行者就是它。
# 为什么延迟导入（不放在文件头 `import loop_contract`）：本文件常被当模块
#   import（test_* 用 importlib 加载），顶层硬导入失败会让**整个 harness 不可用**，
#   而契约层只服务 loop/gate 两个子命令——失败应降级这两处，不该拖垮 preflight/state。
# 导入失败**不得静默**：相关判据全部无执行器，必须显式告警（本包铁律：降级必须可见）。
_LC = None
_LC_WARNED = False
# v3.20.0：note 去重集合（进程内）——见 _lc_note 的说明。
_LC_NOTE_SEEN = set()


def _lc():
    """取 loop_contract 模块；不可用时返回 None 并**显式告警**（每进程只告警一次）。

    返回 None 意味着"这一层判据**没有执行**"——调用方必须把这句话写进输出，
    不得当成"判定通过"。
    """
    global _LC, _LC_WARNED
    if _LC is not None:
        return _LC
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import loop_contract as _m
        _LC = _m
        _LC_WARNED = False
    except Exception as e:
        _LC = None
        if not _LC_WARNED:
            _LC_WARNED = True
            print(f"⚠ loop_contract.py 导入失败（{e}）——loop_a/loop_b/delta_gate 的 32 个"
                  f"判据键**无执行器**，相关校验全部跳过（跳过 ≠ 通过）。"
                  f"请检查 scripts/loop_contract.py 是否存在且可导入。", file=sys.stderr)
    return _LC


def _lc_scalar(v):
    """把 loop_contract 的标量型返回值归一化（**哨兵，不是适配层**）。

    v3.20.0 背景：loop_contract 的 enabled / original_readonly / geo_baseline_required /
      image_caption_requires_reading / retrieval_budget 五个函数在重构期曾返回
      `(值, 是否回落)` 元组（内部 `_bool`/`_int` 漏了一层解包），而调用点是
      `if not enabled(...)` —— 非空元组恒真 ⇒ **环启用检查永不拦截**，
      正是"接线了却不设防"。现已统一为标量。

    ⚠ 为什么保留这个函数（它当前是恒等函数，不是死代码）：
      它的作用是**哨兵**——如果上游哪天又返回元组，这里**告警**而不是静默拆包。
      静默拆包 = 掩盖上游形态漂移 = 下一个"开关恒真"缺陷的入口。
      ⇒ 遇到元组即打 stderr 告警，仍返回首元素（保证旧调用点不崩），
      但这条告警会让人立刻去修上游，而不是让缺陷潜伏。
    """
    if isinstance(v, tuple):
        print(f"⚠ loop_contract 返回了元组 {v!r}（标量接口约定被破坏）——"
              f"已取首元素，但**这是上游形态漂移**，请修 scripts/loop_contract.py："
              f"标量函数必须直接返回标量，否则 `if not <开关>` 类调用点恒真。",
              file=sys.stderr)
        return v[0]
    return v


def _lc_note(notes):
    """把 loop_contract 记的 note 全部打到 stderr——回落/降级必须可见，不得吞掉。

    v3.20.0 加**进程内去重**：同一条 note 文本只打印一次。
    为什么需要去重：note 现在在**产生处**（`_loop_path_for` 等底层函数）就打印，
    调用方还会把同一批 note 透出一次——不去重则同一条回落提示打两遍，
    真正的新告警会被重复噪音淹没（本包已有的教训：告警一多就没人看）。
    去重键 = note 全文；同一进程内重复出现无信息增量。
    ⚠ 局限（如实标注）：跨进程不共享（harness 每次 CLI 调用是独立进程），
      故跨动作的同一回落会各打一次——这是有意的，不跨进程累积状态。
    """
    for n in notes or []:
        if n in _LC_NOTE_SEEN:
            continue
        _LC_NOTE_SEEN.add(n)
        print(f"⚠ {n}", file=sys.stderr)


def _judge_sources(notes, where, keys):
    """判据键的取值来源：'取自 yaml' / '回落内置值（原因）'。

    依据 loop_contract 自己记的 note 判定（note 前缀 = `<段>.<键>`），
    **不另立一份**"这些键配了没配"的判定——另立即又是一处双源。
    """
    out = {}
    for k in keys:
        hit = next((n for n in (notes or []) if n.startswith(f"{where}.{k}")), "")
        out[k] = {"source": ("回落内置值" if hit else "取自 yaml"), "note": hit}
    return out

# yaml 缺失时的兜底（与 harness.yaml **结构**同值；仅用于不阻断运行，且必须打印告警）
# v3.25.0 漂移修复（结构级，经与 harness.yaml 逐键对账）：
#   ① stages：删掉已废弃的 stage 5（六阶段残留）；gate 取值对齐 yaml 真值——
#     原副本 0–5 全写 `user_confirm`，yaml 实为
#     stage2=script_check / stage3=gate_script+verifier / stage4=three_source_check。
#     ⚠ 这不是文案问题：gate 是**闸门执行方式**，副本漂移 ⇒ yaml 不可读时
#     stage 2/3/4 的闸从「机器强制」退化成「人工确认」= 实质性护栏弱化。
#   ② gate_exit_codes：删掉已废弃的 "5"（闸4.5，yaml 只有 0–4）。
#     ⚠ 刻意**不**对齐 1–4 的文案（yaml 是长文案「P0 硬阻断——禁止写回…」，
#     副本是短口径）：文案是解释性文字，天然长短不一；护栏只锁**结构**（键集），
#     语义骨架由 `references/harness-engine.md#6` 的 GATE_EXIT_MIRROR 镜像块承载
#     （与 test_arch_drift.py 的哨兵同范式）。
_FALLBACK = {
    "stages": {
        "0": {"members": [], "gate": "user_confirm"},
        "1": {"members": [], "gate": "user_confirm"},
        "2": {"members": [], "gate": "script_check"},
        "3": {"members": [], "gate": "gate_script+verifier"},
        "4": {"members": [], "gate": "three_source_check"},
    },
    "members": {},
    "routing": {},
    "fallback": {"max_spawn_attempts": 2, "on_unavailable": "degrade"},
    "budgets": {"max_member_spawns": 8, "max_spawn_attempts_per_member": 2,
                "max_react_rounds_per_gap": 3, "max_react_rounds_total": 15,
                "max_rework_rounds_per_stage": 2, "max_stage_minutes": 20,
                # v3.17.0：删掉 three_source_sample_rate / three_source_pass_threshold——
                # 它们在 harness.yaml 里是"第二份声明"，真正被消费的是
                # config/domain_config.yaml#three_source_check（见 _load_three_source_thresholds）。
                "max_artifact_bytes": 60000},
    "context": {"handoff_mode": "path_only", "summary_max_chars": 800,
                "state_max_bytes": 32768,
                # v3.31.3 B1.5：原为空列表 ⇒ cmd_state 的判据是
                #   `if allowed and key not in allowed`（空 ⇒ 判据短路）⇒ 回退态
                #   **放行任意键**，与 yaml「白名单外的键一律拒绝写入」语义相反。
                #   对齐 yaml#context.state_allowed_keys 全部 11 键（唯一源）；
                #   ⚠ 这是第二份声明，新增 yaml 键必须同步本表（后续宜同源生成）。
                "state_allowed_keys": ["task_id", "workflow", "current_stage",
                                       "stage_history", "user_confirmations_pending",
                                       "tool_probe_results", "budget", "next_action",
                                       "compaction", "quality_history", "collapse"]},
    "observability": {"trace_file": ".workbuddy/harness_trace.jsonl"},
    "gate_exit_codes": {"0": "通过", "1": "P0 硬阻断", "2": "P1 阻断", "3": "P2 阻断",
                        "4": "运行错误"},
}


# ─────────────────────────── 配置加载 ───────────────────────────
def load_cfg():
    """读 config/harness.yaml；失败时回退内置值并显式告警（不再静默）。"""
    try:
        import yaml  # noqa
        with open(HARNESS_YAML, encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        if not isinstance(cfg, dict):
            raise ValueError("harness.yaml 解析结果不是映射")
        # YAML 里 stages 的键会被解析成 int，统一成 str 便于与命令行/JSON 对照
        if isinstance(cfg.get("stages"), dict):
            cfg["stages"] = {str(k): v for k, v in cfg["stages"].items()}
        # 退出码键同理（YAML 里写成 0/1/2/3/4 会被解析成 int）
        if isinstance(cfg.get("gate_exit_codes"), dict):
            cfg["gate_exit_codes"] = {str(k): v for k, v in cfg["gate_exit_codes"].items()}
        return cfg, True
    except Exception as e:
        print(f"⚠ harness.yaml 加载失败（{e}）→ 回退内置值。"
              f"编排护栏已降级，请修复后再继续。", file=sys.stderr)
        return dict(_FALLBACK), False


# v3.17.0：三源阈值的**唯一源** = config/domain_config.yaml#three_source_check。
# 与 verify_deck.py#_load_three_source_thresholds 同源同责（那里是执行者，这里是查询者），
# 差异只在缺值策略：本函数**不静默补内置值**——缺键即告警并返回 None，
# 由 `budget check` 按"护栏缺失"如实返回 exit 1（配了 0/null 同样视为不存在）。
# 若在此补 0.1/0.8，改配置的人会以为生效而实际没生效，正是本批要根治的"静默失效"。
_DOMAIN_CFG = os.path.join(PKG, "config", "domain_config.yaml")


def _load_three_source_thresholds():
    """读 domain_config.yaml#three_source_check 的 sample_rate / pass_threshold。

    返回 {"sample_rate": x|None, "pass_threshold": y|None}；缺值不补默认值，只告警。
    ⚠ 有意**不做缓存**：本批治的正是"改配置不生效"，进程内缓存会让长驻进程读到过期阈值，
      与 load_envelope_schema 的缓存取舍不同（schema 每次启动读一次、且变化需重启）。
    """
    out = {"sample_rate": None, "pass_threshold": None}
    try:
        import yaml
        with open(_DOMAIN_CFG, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        tsc = cfg.get("three_source_check") or {}
        if not tsc:
            print(f"⚠ {_DOMAIN_CFG}#three_source_check 缺失或为空——"
                  f"三源阈值无唯一源，harness 不补内置值（改配置请改这里）。", file=sys.stderr)
        for k in ("sample_rate", "pass_threshold"):
            v = tsc.get(k)
            if v is None:
                print(f"⚠ {_DOMAIN_CFG}#three_source_check.{k} 未配置——"
                      f"该护栏实际不存在，harness 不补内置值。", file=sys.stderr)
            else:
                out[k] = float(v)
    except Exception as e:
        print(f"⚠ domain_config.yaml#three_source_check 读取失败（{e}）——"
              f"三源阈值不可知，harness 不补内置值。", file=sys.stderr)
    return out


def load_term_reasons(cfg):
    """v3.17.0：终止原因读 harness.yaml#loop_b.termination（不再与代码里另立一份）。

    此前 LOOP_TERMINATIONS 是 harness.py 里的硬编码常量，yaml 里又写一份——
    在 yaml 加终止原因不会生效，属同型"双声明"缺陷。本函数为唯一取值口，
    yaml 不可读/为空时退回内置五类（并告警），保证不因配置缺失而整链不可用。
    """
    lb = (cfg or {}).get("loop_b") or {}
    reasons = [str(x) for x in (lb.get("termination") or []) if str(x).strip()]
    if reasons:
        return reasons
    print("⚠ harness.yaml#loop_b.termination 缺失或为空 → 退回内置终止原因清单，"
          "在 yaml 里新增的终止原因不会生效。", file=sys.stderr)
    return list(_FALLBACK_TERMINATIONS)


def now_iso():
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


# ── v3.31.1（2026-11-11 宿主 broker 幂等建目录修复 · LRN-20261111-028）─────
#: ⚠ **v3.31.2（D5）撤销了「重试参数外提」的设计**（实测否决，非改主意）：
#:   最初按「禁硬编码」把重试次数/退避下沉到 `yaml#loop_a.mkdir_retry`，
#:   但探针 8/9/10 实测证明**盲重试是错的**：
#:     · 探针3「重试 4 次内 10/10 成功」是**假象**——那次用
#:       `os.makedirs(exist_ok=True)`，而 `exist_ok=True` 会**吞掉**
#:       「目录已被建好」的假失败 ⇒ 所谓"成功"其实是 no-op；
#:     · 探针9 真失败（PermissionError）连试 3 次仅 **3/10** 成功；
#:     · 探针8 实测注入重试后单次 `mkdtemp` 耗时 **235.56s**
#:       ⇒ 盲重试把「等一次授权」放大成「等 30+ 秒」⇒ 套件成倍变慢。
#:   ⇒ 定案：**不重试**。假失败用「异常后复查 isdir」兜住（**零成本**、
#:     纯 stat、不发 broker 请求、确定有效）；真失败如实抛出。
#:   ⇒ 故本函数**无参数**，也不需要 yaml 配置键 ⇒ yaml 侧的
#:     `loop_a.mkdir_retry` 键已随之撤销（避免留下一个没人读的"假配置"）。


def ensure_dir(path):
    """确保目录存在（**幂等**：已存在则直接返回，不发起任何建目录请求）。

    ⚠ **为何不能用 `os.makedirs(d, exist_ok=True)`**（实测缺陷，非风格偏好）：
      本宿主在 `sitecustomize.py` 里劫持了 `os.makedirs`：
        · `exist_ok=False` 且目录已存在 ⇒ 走原生（快，不发请求）；
        · `exist_ok=True`  ⇒ **无条件**发起 broker 授权往返
          （`_broker_request_host_operation("mkdir", ..., recursive=True)`）。
      实测（2026-11-11，本机）：对**已存在**目录连续 4 次
      `os.makedirs(d, exist_ok=True)` ⇒ 0.31s / 5.0s / **PermissionError** / 0.43s
      ⇒ ① 每次白等约 5 秒（broker 往返）；② 约 1/4 概率直接抛
      `PermissionError: Brokered host mkdir requires an available runtime file rule`。

    ⇒ 病灶（**真实缺陷**，不是环境噪声）：
      `state_path()` / `trace_path()` / `_atomic_write_json()` 是
      **所有 loop 命令的必经路径** ⇒ `batch-open` / `batch-extend` / `batch-close`
      在本宿主有约 25% 的崩溃率 ⇒ 「最小补丁纪律」的执行入口本身不可靠。
      （测试套件同理：`tempfile.TemporaryDirectory()` 直接抛 ⇒ 既有套件
      `test_batch_gate_b19.py` 等同样挂 ⇒ 体检第 7 项只能判 REG_ENV_LIMITED。）

    ⚠ **修复口径（v3.31.1）**：先 `os.path.isdir` 判断，**已存在直接返回**（零请求）；
      不存在才调 `os.makedirs(exist_ok=True)`（一次性创建，必须走 broker）。
      ⇒ 稳态（目录已存在）**完全不触发** broker ⇒ 既不慢也不失败。

    ⚠⚠ **v3.31.2（D5）根治补丁：失败后复查 `isdir`**
      探针实测（2026-11-11 本机，10 组探针逐项取证）修正了 v3.31.1 的**认知偏差**：
        · `os.makedirs(全新路径, exist_ok=True)` 成功率仅 **5/10**（OK/ERR 完美交替）；
        · `tempfile.mkdtemp()` 成功率 **0/6**；
        · broker 响应在 `NO_RESPONSE`（读超时）与 `deny` 之间**完美交替**；
        · 失败形态严格三态循环（各 4/12 次）：
            - `None`（直接成功）⇒ 目录存在；
            - **`FileExistsError` ⇒ 目录已存在**（uuid 不撞名 ⇒ 只可能是
              broker 代建成功但**响应在 5 秒读超时中丢失**）⇒ **假失败**；
            - `PermissionError` ⇒ 目录**确实不存在**（4 秒后复查仍 False）
              ⇒ **真失败**（broker 明确拒绝）。
      ⇒ 修法（三条，缺一不可）：
        ① `isdir` 短路 —— 已存在 ⇒ 零请求（保留 v3.31.1 成果，稳态 0.00s）；
        ② **失败后复查 `isdir`** —— 捕获「假失败」⇒ 判成功。
           这一条**零成本**（纯 stat，不发 broker 请求）且**确定有效**
           （假失败占失败态的一半）。
        ③ **真失败 ⇒ 直接抛出**（**不盲重试**）。
      ⚠ **为何不做盲重试**（探针 3/8/9 实测否决）：
        · 探针3「重试 4 次内 10/10 成功」是**假象**——那次用的是
          `os.makedirs(exist_ok=True)`，而 `exist_ok=True` 会**吞掉**
          「目录已被建好」的假失败 ⇒ 所谓"成功"其实是 no-op；
        · 探针9 真失败（PermissionError）连试 3 次仅 **3/10** 成功；
        · 探针8 实测注入重试后单次 `mkdtemp` 耗时 **235.56s**
          ⇒ 盲重试会把「等一次授权」放大成「等 30+ 秒」⇒ 套件成倍变慢。
      ⇒ 故本函数**不做重试**：假失败用复查兜住（零成本），
        真失败如实抛出（让调用方与体检的 `REG_ENV_LIMITED` 归口如实可见）。
    """
    if not path:
        return path
    if os.path.isdir(path):
        return path
    # ⚠ 这里是**唯一**允许走 broker 的地方（目录不存在 ⇒ 必须真的创建）。
    #   绝不能写成 ensure_dir(path) ⇒ 无限递归（v3.31.1 批量替换时踩到过，
    #   已由 test_D4_2_no_recursive_ensure_dir 钉死）。
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        # ⚠ **根治点**：失败后复查真相——broker 可能**已代建成功**
        #   只是响应在 5 秒读超时中丢失（探针实测：假失败形态为
        #   FileExistsError ⇒ 目录确实已存在）。
        if os.path.isdir(path):
            return path
        raise
    return path


def wkspace(args):
    return os.path.abspath(args.workspace or os.getcwd())


def state_path(w):
    p = os.path.join(w, ".workbuddy")
    ensure_dir(p)          # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
    return os.path.join(p, "task_state.json")


def trace_path(w, cfg):
    rel = cfg.get("observability", {}).get("trace_file", ".workbuddy/harness_trace.jsonl")
    p = os.path.join(w, rel)
    ensure_dir(os.path.dirname(p))   # ⚠ v3.31.1：同上
    return p


def read_state(w, strict=False):
    """读 task_state.json。

    v3.17.0：**解析失败不再一律"按空状态处理"**。
      · strict=True（写入路径必须用）：抛 _StateCorrupt —— 在损坏状态上重建会把
        stage_history / task_id 全部丢掉，比读不到更危险（丢历史会被读成"从未推进"）。
      · strict=False（只读路径）：保持旧行为（打印告警 + 返回 {}），但仍**显式告警**。
    """
    sp = state_path(w)
    if not os.path.exists(sp):
        return {}
    try:
        with open(sp, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        msg = f"task_state.json 解析失败（{e}）：{sp}"
        if strict:
            raise _StateCorrupt(msg)
        print(f"⚠ {msg}，按空状态处理", file=sys.stderr)
        return {}


class _StateCorrupt(Exception):
    """task_state.json 损坏：写入路径必须拒绝（保留损坏文件供人工修）。"""


class _TaskIdConflict(Exception):
    """task_id 比对不一致：立即停止推进 + 显式报警（不得静默接受他人 task_id）。"""


def _replace_with_truth_check(src, dst, attempts=2, backoff=0.2):
    """`os.replace` 的可靠替身：**内容比对真相** + 有限重试（v3.31.2 · D5）。

    ⚠ **病灶（实测，2026-11-11）**：宿主 broker 拦 `rename` ⇒
      `PermissionError: Brokered host rename requires an available runtime file rule`
      ⇒ `batch-extend` 实测**直接失败**（栈在 `_atomic_write_json` 的
      `os.replace`）⇒ **所有 loop 命令的写状态路径**随机挂
      ⇒ 「最小补丁纪律」的执行入口不可靠。

    ⚠ **真相判定方式**：失败后比对 `src` 与 `dst` 的**内容**
      —— 一致 ⇒ rename **实际已发生**（只是响应在 5 秒读超时中丢失）⇒ 判成功。
      ⚠ **不能只看「dst 是否存在」**：状态文件**本来就存在**
      ⇒ 存在性恒真 ⇒ 判据会假绿（把「没替换」判成「替换了」）。
      ⇒ 另一条旁证：`src` 已消失 ⇒ rename 极可能已发生。

    ⚠ **不绕开 broker**：仍走原生 `os.replace` ⇒ 宿主授权决策照常进行。

    ⚠ **不静默吞错**：重试耗尽仍失败 ⇒ 如实抛出原始异常。

    ⚠⚠ **为什么 `attempts=2` 而不是 4**（2026-11-11 实测修正）：
      broker 的读超时固定 **5 秒** ⇒ 每次失败 ≈ 5 秒。
      实测：`attempts=4` 时 `_replace_with_truth_check` 单次耗时 **19.16s**
      ⇒ 直接把 `test_five_gates.py` 里 `state set` 的 30 秒超时**打爆**
      （2 个用例由「通过」变「超时失败」⇒ **修 A 引入 B**，属回归）。
      ⇒ 取 **2** 次：① 覆盖「响应丢失」这一主要假失败形态；
        ② 真失败最坏 ≈ 10 秒 + 0.2 秒退避 ⇒ 在 30 秒预算内。
      ⇒ **与「禁止盲重试」纪律一致**：重试只用于覆盖**一次**响应丢失，
        不做「等下一次放行窗口」的长等。
    """
    last = None
    for i in range(max(1, int(attempts))):
        try:
            return os.replace(src, dst)
        except Exception as exc:  # noqa: BLE001 —— 含 broker 的 PermissionError
            last = exc
            # ⚠ **根治点**：内容比对 ⇒ 判断 rename 是否实际已发生
            if os.path.exists(dst) and os.path.exists(src):
                try:
                    with open(src, "rb") as fa:
                        da = fa.read()
                    with open(dst, "rb") as fb:
                        db = fb.read()
                    if da == db:
                        return None
                except OSError:
                    pass
            elif not os.path.exists(src) and os.path.exists(dst):
                # 源已消失 ⇒ rename 极可能已发生（源被移走）
                return None
            if i + 1 < max(1, int(attempts)):
                time.sleep(backoff * (i + 1))
    raise last


def _atomic_write_json(path, obj):
    """原子写 JSON：同目录临时文件 → fsync → os.replace 覆盖。

    为什么必须原子：裸 open(path,"w") 先截断文件，进程被杀 / 磁盘满 / 并发读到
    中间态时，磁盘上留下半截 JSON → 解析失败 → 状态被当空状态处理（= 静默重置）。
    os.replace 在同一文件系统内是原子的，读者要么看到旧版要么看到新版。
    （与 Loop B 侧 _write_loop_state 同一实现，两处不再各写一套。）

    ⚠ **v3.31.2（D5）**：改用 `_replace_with_truth_check`（内容比对真相 +
      有限重试）⇒ 宿主 broker 拦 `rename` 时不再让整个命令失败
      （实测 `batch-extend` 曾因此直接挂）。
    """
    d = os.path.dirname(path)
    ensure_dir(d)           # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".taskstate.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())      # 落盘缓冲，避免 replace 后仍丢数据
        _replace_with_truth_check(tmp, path)   # 同目录 → 原子替换（带真相判定）
    except Exception:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
        raise


def _task_id_ledger_path(w):
    """task_id 台账（旁挂）：<workspace>/.workbuddy/task_state.taskid。

    为什么需要台账（v3.17.0）：文档承诺"写入前原子比对 task_id"，但状态文件里的
    task_id **本身可被手改**——只跟磁盘里的自己比，比的是"改过之后的自己"。
    实测：把文件里的 task_id 改成 t-DIFFERENT-PROCESS 后 `state set --stage 2`
    无告警、exit 0、直接推进。台账在首次写入时落盘、之后只读，成为 task_id 的
    **不随状态文件一起被改写**的锚点。
    ⚠ 诚实边界：台账挡的是"手改状态文件里的 task_id"，**不是**有写权限的恶意攻击者
    （同时改掉台账仍可绕过）——本项是防误操作与并发串台，不是防攻击者。
    """
    return os.path.join(os.path.dirname(state_path(w)), "task_state.taskid")


def _read_task_id_ledger(w):
    """读 task_id 台账；不存在返回 None，**损坏则抛错**（fail-closed，不得静默失效）。"""
    p = _task_id_ledger_path(w)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return (d or {}).get("task_id")
    except Exception as e:
        raise _TaskIdConflict(
            f"task_id 台账损坏（{e}）：{p}——无法确认任务归属，拒绝写入"
            f"（fail-closed：台账读不到就不能保证 task_id 比对有效）")


def _assert_task_id(w, new_state, expect_task_id=None, reset_ledger=False):
    """写入前的 **task_id 原子比对**（文档承诺的并发防护，v3.17.0 真正落地）。

    比对三处：台账锚点 / 磁盘上的 task_state.json / 本次操作携带的 task_id。
    任一不一致 → 抛 _TaskIdConflict：调用方必须立即停止推进 + 显式报警 + 非 0 退出。
    """
    path = state_path(w)
    if reset_ledger:
        # `state init` = 显式重建任务：新 task_id 取代旧锚点（台账随之重置）。
        # 此时不做任何比对——否则"重建任务"反而会被上一轮任务的台账挡住。
        # ⚠ 调用方（cmd_state init）负责先把损坏的旧状态文件备份留证。
        return {"ledger": None, "disk_task_id": None, "new_task_id":
                (new_state or {}).get("task_id"), "reset": True}
    ledger = _read_task_id_ledger(w)          # 损坏 → 抛错（fail-closed）
    disk = None
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                disk = json.load(f)
        except Exception as e:
            raise _StateCorrupt(f"task_state.json 解析失败（{e}）：{path}")
    disk_tid = disk.get("task_id") if isinstance(disk, dict) else None
    new_tid = (new_state or {}).get("task_id") if isinstance(new_state, dict) else None
    if expect_task_id and disk_tid and str(expect_task_id) != str(disk_tid):
        raise _TaskIdConflict(
            f"本次操作携带的 task_id={expect_task_id!r} 与状态文件里的 {disk_tid!r} "
            f"不一致——可能是在操作别人的任务，拒绝推进")
    if ledger and disk_tid and str(ledger) != str(disk_tid):
        raise _TaskIdConflict(
            f"状态文件里的 task_id={disk_tid!r} 与台账锚点 {ledger!r} 不一致——"
            f"task_state.json 的 task_id 被改写（并发防护命中），拒绝推进")
    if ledger and new_tid and str(ledger) != str(new_tid):
        raise _TaskIdConflict(
            f"本次写入的 task_id={new_tid!r} 与台账锚点 {ledger!r} 不一致——"
            f"不得改写 task_id（除非 `state init` 显式重建任务）")
    if not ledger and disk_tid:
        print(f"⚠ task_id 台账缺失（老版本遗留？）——以状态文件现有 task_id={disk_tid!r} "
              f"为锚点落台账；此后 task_id 被改写即会被拦下", file=sys.stderr)
    return {"ledger": ledger, "disk_task_id": disk_tid, "new_task_id": new_tid}


def write_state(w, st, locked=False, expect_task_id=None, reset_ledger=False):
    """写 task_state.json：原子写 + 文件锁 + task_id 原子比对（v3.17.0）。

    v3.17.0 前是裸 open(path,"w")：无临时文件、无 fsync、无 os.replace、无 task_id
    比对、无锁——而文档（agents/vet-med-ppt-team-team-lead.md:218、
    references/sop-stages.md:153）明确承诺"写入前原子比对 task_id，不一致立即停止
    推进并报警"。**同一份代码里两套标准**（Loop B 侧的 _write_loop_state 早就做了
    原子写 + _StateLock）。现在统一到同一套标准。

    ⚠ 失败一律**抛异常**（_TaskIdConflict / _StateCorrupt），由调用方转成
      "显式报警 + 非 0 退出"——绝不允许"写不下去就当没这回事"。
    """
    path = state_path(w)

    def _do():
        info = _assert_task_id(w, st, expect_task_id=expect_task_id,
                               reset_ledger=reset_ledger)
        _atomic_write_json(path, st)
        # 台账：首次写入 / 显式重建任务时落盘（锚点只认第一次或重建）
        if st.get("task_id") and (info.get("ledger") is None or info.get("reset")):
            _atomic_write_json(_task_id_ledger_path(w),
                               {"task_id": st["task_id"], "written_at": now_iso()})

    if locked:
        _do()
    else:
        with _StateLock(w, None, path=path + ".lock"):
            _do()


# ─────────────────────────── preflight ───────────────────────────
def cmd_preflight(args):
    """开工前成员可用性预检：把"静默降级"变成"显式告警"。"""
    cfg, ok = load_cfg()
    members = cfg.get("members", {})
    fb = cfg.get("fallback", {})
    w = wkspace(args)
    report = {"ts": now_iso(), "team": args.team, "members": {}, "verdict": "ok"}

    reg = {}
    if args.team:
        tp = os.path.join(TEAMS_DIR, args.team, "config.json")
        if os.path.exists(tp):
            try:
                with open(tp, encoding="utf-8") as f:
                    reg = {m["name"]: m for m in json.load(f).get("members", [])}
            except Exception as e:
                print(f"⚠ 团队配置读取失败（{e}）", file=sys.stderr)
        else:
            print(f"⚠ 未找到团队 {args.team} 的 config.json（尚未 TeamCreate？）", file=sys.stderr)

    for mid, spec in members.items():
        md = os.path.join(AGENTS_DIR, f"{mid}.md")
        item = {"md_exists": os.path.exists(md), "registered": mid in reg,
                "agent_type": reg.get(mid, {}).get("agentType"), "fallback": spec.get("fallback")}
        if not item["md_exists"]:
            item["status"] = "missing_md"
        elif reg and item["agent_type"] and item["agent_type"] != mid:
            # 关键：平台把成员回落成通用子代理 = 成员人格/红线未注入
            item["status"] = "degraded"
        elif reg and not item["registered"]:
            item["status"] = "not_spawned_yet"
        else:
            item["status"] = "ok"
        report["members"][mid] = item

    bad = [m for m, v in report["members"].items() if v["status"] in ("missing_md", "degraded")]
    if bad:
        report["verdict"] = "degraded"
        report["advice"] = (f"成员 {bad} 不可用或已被静默降级。按 harness.yaml#fallback.on_unavailable="
                            f"{fb.get('on_unavailable')} 处置：spawn 通用子代理并在任务包开头注入该成员 MD 全文；"
                            f"同一成员最多尝试 {fb.get('max_spawn_attempts')} 次，超限即上报主理人，不得无限重试。")
    # v3.21.0 F9（独立诊断发现）：`members.*.tools_whitelist` / `writes_allowed`
    #   是**职责边界声明**，**无代码强制力**——平台不支持 agent frontmatter 的 tools 字段
    #   （spawn 出的 teammate `agentType` 恒为 general-purpose），AST 读取点实测 0 处。
    #   ⇒ 在 preflight 里**显式告知**，避免主理人误以为"白名单会兜底"。
    #   真正有强制力的是代码层防线（原件只读 / 目录越界 / 单写者 / 两环不覆盖）。
    report["permission_boundary_note"] = (
        "⚠ members.*.tools_whitelist / writes_allowed 是**职责边界声明，无代码强制力**"
        "（平台限制：spawn 的 teammate 恒为 general-purpose，无法按成员限制工具）。"
        "真正有强制力的是：原件只读（loop_b.original_readonly）、目录越界写前校验"
        "（loop_a.scope/forbidden_paths）、状态文件单写者（loop_b.single_writer）、"
        "两环状态不覆盖（loop_b.coexist_with）。")
    print(f"⚠ {report['permission_boundary_note']}", file=sys.stderr)
    # v3.17.0 B3-2：preflight 事件（此前 yaml 声明了它却零产出）+ 对**已发生的降级**
    #   逐个补 degrade 事件——"成员被平台回落成 general-purpose"就是静默降级的本体，
    #   preflight 是机器唯一能抓到它的时点（抓到即留痕，不靠人自觉申报）。
    _trace(w, cfg, "preflight", "team-lead",
           {"team": args.team, "verdict": report["verdict"],
            "task_id": _resolve_task_id(args, w),
            "members": {m: v.get("status") for m, v in report["members"].items()},
            "degraded": bad})
    for mid in bad:
        spec = members.get(mid) or {}
        item = report["members"][mid]
        _trace(w, cfg, "degrade", mid,
               {"member_id": mid, "degrade_channel": spec.get("fallback"),
                "reason": ("成员 MD 缺失" if item.get("status") == "missing_md"
                           else f"平台登记 agentType={item.get('agent_type')!r} ≠ 成员 id"
                                f"（成员人格/红线未注入 = 静默降级）"),
                "detected_by": "preflight",
                # ⚠ v3.28.9（C1-c / R10）：回落链（原为 `getattr(args,"task_id","") or ""`
                #   ⇒ 落空串 ⇒ 被 R10 闸判为无归因 ⇒ 拒写 ⇒ degrade 事件消失）。
                #   ⚠ 注意：preflight 跑在 SOP 的 `state init` **之前** ⇒
                #   task_state.json 尚不存在 ⇒ 回落值会是 "adhoc"（仍是无归因）。
                #   这是**设计事实**（流程起点没有任务身份），故 degrade 的
                #   task_id 允许为空——degrade 不在 fail-closed 名单内。
                "task_id": _resolve_task_id(args, w),
                "disclosure_required": bool(fb.get("require_disclosure", True))})

    # ── v3.19.0：外部通道探针（维度 10/11/13）────────────────────
    # 此前 preflight **只查成员**（agentType 是否被平台回落），**不查任何外部通道**
    #   ⇒ Ima 凭据缺失、库不可达、MCP 未登记等状态**无人报告**（静默降级的老毛病）。
    # 探针异常**不崩 preflight**（preflight 是开工前预检，不能因探针挂了就开不了工）：
    #   探针失败 ⇒ verdict 标 degraded + 告警，按降级路径处置。
    if getattr(args, "probe_channels", False):
        report["channels"] = {"status": "skipped"}
        try:
            sys.path.insert(0, HERE)
            import probe_channels as _pc
            _cfg, _err = _pc._load_yaml(_pc.PKG / "config" / "external-tools.yaml")
            if _err:
                report["channels"] = {"status": "unavailable", "detail": _err}
                report["verdict"] = "degraded"
                print(f"⚠ 外部通道探针不可用：{_err}", file=sys.stderr)
            else:
                _probe = _pc.probe_channels(_cfg, getattr(args, "domain", "") or "")
                report["channels"] = _probe
                # 落 task_state.json#tool_probe_results（该键已在 state_allowed_keys 白名单内）
                try:
                    sp = os.path.join(os.path.abspath(w), ".workbuddy", "task_state.json")
                    ensure_dir(os.path.dirname(sp))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
                    st = {}
                    if os.path.isfile(sp):
                        with open(sp, encoding="utf-8") as f:
                            st = json.load(f)
                    if not isinstance(st, dict):
                        st = {}
                    st.setdefault("task_id", getattr(args, "task_id", "") or "adhoc")
                    st.setdefault("workflow", "WF-1")
                    st.setdefault("current_stage", 0)
                    st["tool_probe_results"] = _probe
                    tmp = sp + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        json.dump(st, f, ensure_ascii=False, indent=2)
                    # ⚠ v3.31.2（D5）：走真相判定版（宿主 broker 会拦 rename）
                    _replace_with_truth_check(tmp, sp)
                except Exception as e:
                    print(f"⚠ 探针结果落盘失败（{e}）——不影响 preflight 结论", file=sys.stderr)
                if _probe.get("scope_mismatches"):
                    report["verdict"] = "degraded"
                _sugg = _probe.get("replace_suggestions") or []
                if _sugg:
                    print("", file=sys.stderr)
                    print("── 外部通道主动提醒（可配置/可更换）──", file=sys.stderr)
                    for s in _sugg:
                        print(f"  [{s.get('severity')}] {s.get('target')}：{s.get('detail')}",
                              file=sys.stderr)
        except Exception as e:
            report["channels"] = {"status": "error", "detail": str(e)[:200]}
            report["verdict"] = "degraded"
            print(f"⚠ 外部通道探针异常（{e}）——按降级路径处置，不得静默",
                  file=sys.stderr)

    # ── B24④（第五轮诊断 N4）：spawn **前**成员通道探测 ────────────────────
    # 病灶（首跑实证）：degrade 5 条**全部同因**（agentType='general-purpose' ≠ 成员 id），
    #   且**全是事后记录**——平台把成员回落成通用子代理这件事，只有在 spawn 之后
    #   看到 trace 才知道。preflight 此前只查「工具可用性」（--probe-channels），
    #   **不查成员通道本身** ⇒ 降级从事后变不了事前。
    # 本探测做的事（轻量、无副作用、不真 spawn）：
    #   ① 读团队登记（~/.workbuddy/teams/<team>/config.json）的 agentType；
    #   ② 与 members 表逐一对照 ⇒ 不一致即判定 member_channel_mismatch；
    #   ③ 未 spawn 过（无登记）≠ 缺陷（判 not_spawned_yet），但**明确列出**，
    #      因为"拉起后才知道被回落"正是本轮的代价；
    #   ④ 对每个不匹配成员给出**降级预案**（装配脚本注入成员 MD 全文，
    #      取 harness.yaml#fallback.degrade_modes 的通道名）。
    # ⚠ 本探测**不阻断**（返回码仍由既有 missing_md/degraded 决定）——
    #   通道回落是平台行为，不是主理人的错误；拦住开工会误伤。
    if getattr(args, "probe_members", False):
        members_probe = {}
        mismatch = []
        for mid, spec in members.items():
            entry = {"registered": mid in reg,
                     "agent_type": reg.get(mid, {}).get("agentType"),
                     "expected_agent_type": mid,
                     "md_exists": os.path.exists(os.path.join(AGENTS_DIR, f"{mid}.md"))}
            if not entry["md_exists"]:
                entry["status"] = "missing_md"
            elif not entry["registered"]:
                entry["status"] = "not_spawned_yet"
                entry["note"] = ("尚未建队登记（无 agentType）——**不是缺陷**，"
                                 "但拉起后须复核：平台可能回落成 general-purpose")
            elif entry["agent_type"] != mid:
                entry["status"] = "member_channel_mismatch"
                # ⚠ members.<id>.fallback 在 harness.yaml 里是**字符串**（通道名），
                #   不是对象——早前按 dict 取 .get('channel') 会抛 AttributeError，
                #   直接把 preflight 打成 rc=4（守卫测试实证）。此处按两种形态都兼容。
                _fb_spec = spec.get("fallback")
                if isinstance(_fb_spec, dict):
                    _fb_ch = _fb_spec.get("channel") or ""
                else:
                    _fb_ch = str(_fb_spec or "")
                entry["degrade_plan"] = (
                    f"按 fallback.degrade_modes 走装配注入：spawn 通用子代理，"
                    f"并在任务包开头注入 {AGENTS_DIR}/{mid}.md 全文"
                    f"（通道 = {_fb_ch or '见 harness.yaml#fallback'}）")
                mismatch.append(mid)
            else:
                entry["status"] = "ok"
            members_probe[mid] = entry
        report["member_probe"] = {
            "status": "ran",
            "members": {k: v.get("status") for k, v in members_probe.items()},
            "mismatches": mismatch,
            "policy": ("平台把成员回落成 general-purpose ⇒ 成员人格/红线未注入 = 静默降级。"
                       "degrade 通道见 harness.yaml#fallback；装配注入是兜底，"
                       "不得当作正常路径。"),
        }
        if mismatch:
            report["verdict"] = "degraded"
            report["advice"] = (report.get("advice", "") + " " if report.get("advice") else "") + (
                f"spawn **前**通道探测发现 {len(mismatch)} 名成员通道不一致：{mismatch}"
                f"——按 member_probe.members[*].degrade_plan 预置降级预案，"
                f"或先修通道再开工。")
            print(f"⚠ spawn 前成员通道探测：{len(mismatch)} 名不一致 → {mismatch}"
                  f"（降级预案见 JSON member_probe）", file=sys.stderr)
            # ⚠ 判据字面量必须出现在 stderr：诊断报告的验收标准是
            #   「preflight 报 member_channel_mismatch」——下游脚本要能 grep 到
            #   这个码。只给中文描述 = 机器判不出，等于没报。
            print(f"  [member_channel_mismatch] {mismatch}", file=sys.stderr)
        else:
            print(f"✅ spawn 前成员通道探测：{len(members_probe)} 名成员，"
                  f"无不匹配（未登记者记 not_spawned_yet，非缺陷）", file=sys.stderr)
        _trace(w, cfg, "preflight", "team-lead",
               {"team": args.team, "probe": "members",
                "task_id": _resolve_task_id(args, w),
                "mismatches": mismatch,
                "member_status": {k: v.get("status") for k, v in members_probe.items()}})

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if bad else 0


# ─────────────────────────── route ───────────────────────────
def cmd_route(args):
    """确定性路由：复杂度 → spawn 计划（不再靠主理人临场判断）。

    v3.17.0：新增 `--domain <域id>` —— 追加**域坍缩**字段并落盘坍缩产物。
      ⚠ **除新增 `spawn_policy` 键外默认行为零变化**：不传 --domain 时，
        追加字段全部在 `if domain_id:` 分支内，plan 的键序不变。
        （`spawn_policy` 是 v3.17.0 批次 B Task#7 的增量，见下。）
      ⚠ **选哪个域是语义判断**——脚本不做关键词选域；域由主理人（LLM）读
        `domain list` 菜单后显式指定。传了不存在的域 id → **显式报错**，
        绝不静默回落默认域（动物医学）。

    v3.17.0 批次 B（Task#7）：**spawn 伪 ID 防线**。
      缘由：`config/harness.yaml#routing.L1/L3` 的 `spawn` 曾是含中文括号的
      说明字符串（如 "pedagogy-architect|dvm-content-expert（按需1-2名）"），
      不是成员 ID 数组——下游若按成员 ID 遍历 spawn 计划，拿到的是**无法解析的伪 ID**。
      修法（三处同时生效，缺一即复发）：
        ① 配置层：spawn 元素改为真 ID 数组；说明语义移到同级 `spawn_policy` 键；
        ② **本函数（执行层）**：spawn 元素逐一对照 `members` 注册表校验，
           命中伪 ID → **显式报错退出（exit 2）**，绝不静默透传；
        ③ 回归层：scripts/test_harness.py 断言四档 spawn 元素全是合法成员 ID。
      ⚠ `spawn_policy` 一并输出到 plan——它是**人读语义**，主理人据此决定
        「按需 1-2 名」到底取哪几个；不输出等于把语义丢在 yaml 里没人看。
    """
    cfg, _ = load_cfg()
    r = cfg.get("routing", {}).get(args.level)
    if not r:
        print(f"用法错误：未知复杂度 {args.level}", file=sys.stderr)
        return 2
    # ── v3.30.0 B2（升级项①）：mode 维度校验（与 L0-L3 正交）──────────
    # mode 取值域唯一源 = config/harness.yaml#routing.mode_values；
    # 不传 --mode 时按 mode_default（generate）回落——生成是默认通道，
    # 但 plan 里显式带 mode 键，让"本次走哪条通道"在机器输出可见（不再靠语义猜）。
    _mode_values = list((cfg.get("routing", {}) or {}).get("mode_values")
                        or ["generate", "check", "augment", "restructure-L1", "restructure-L2"])
    _mode_default = (cfg.get("routing", {}) or {}).get("mode_default") or "generate"
    _mode = (getattr(args, "mode", "") or "").strip() or _mode_default
    if _mode not in _mode_values:
        print(f"⛔ 非法任务 mode：{_mode!r}\n"
              f"   合法取值域（config/harness.yaml#routing.mode_values）：{_mode_values}\n"
              f"   → mode 与 L0-L3 正交：L 级定「派多少人」，mode 定「走哪条流程通道」。",
              file=sys.stderr)
        return 2
    # ── spawn 成员 ID 校验（Task#7：伪 ID 不得静默透传）──────────────
    valid_ids = set((cfg.get("members") or {}).keys())
    spawn = r.get("spawn") or []
    bad = [s for s in spawn if s not in valid_ids]
    if bad:
        print(f"⛔ {args.level}.spawn 含非法成员 ID：{bad}\n"
              f"   合法成员 ID（config/harness.yaml#members 的键）：{sorted(valid_ids)}\n"
              f"   → spawn 元素**只能是成员 ID 本身**；说明性文字请放同级 `spawn_policy` 键"
              f"（如「按需1-2名」），不得塞进 spawn 数组元素。", file=sys.stderr)
        return 2
    plan = {"level": args.level, "mode": _mode,
            "team_create": r.get("team_create"),
            "spawn": spawn, "spawn_policy": r.get("spawn_policy"),
            "confirm_gates": r.get("confirm_gates"),
            "red_team": r.get("red_team", False),
            "budgets": cfg.get("budgets", {}),
            "handoff_mode": cfg.get("context", {}).get("handoff_mode")}
    # ── v3.19.0：闸的**并行/串行**语义进 plan（此前 parallel 字段**零消费者**）──
    # 缺陷（第五次从零诊断·维度 2 实测）：`config/harness.yaml#stages` 每闸都声明了
    #   `parallel: yes|no`，但**全包无任何代码读它** ⇒ 该字段是纯声明，
    #   主理人无法从 route 输出看出「本闸成员该同时派还是排队」，
    #   而 stage 1 已因伪并行被改过（v3.17.0 批次 B）——正说明这字段有用却没人用。
    # 处置：把**本次 route 对应的闸**的 parallel 与成员清单写进 plan（消费方 = 主理人）。
    #   ⚠ L0/L1 走 routing 段（不经过 stages 闸），此时 parallel 无意义 → 不输出该键。
    _stages = cfg.get("stages") or {}
    _stage_no = {"L0": 0, "L1": 1, "L2": 2, "L3": 3}.get(str(args.level))
    if _stage_no is not None and str(_stage_no) in _stages:
        _st = _stages[str(_stage_no)] or {}
        plan["stage"] = _stage_no
        plan["stage_name"] = _st.get("name")
        plan["parallel"] = bool(_st.get("parallel", False))
        plan["parallel_members"] = list(_st.get("members") or [])
        plan["parallel_policy"] = (
            "本闸成员**并行**派发（互相无数据依赖）" if _st.get("parallel")
            else "本闸成员**串行**派发（有数据依赖，按 stages 顺序）")
    domain_id = (getattr(args, "domain", None) or "").strip()
    if domain_id:
        # ── v3.17.0：域坍缩（追加域字段 + 落盘坍缩产物）─────────────────
        profiles, err = load_domain_profiles(cfg)
        if err:
            # ── C4·键A 接线：处置策略由配置决定（含退出码），不再写死同一句话 ──
            # ⚠ 修掉的崩溃：原第二段 print 是 `f"...{config/domain-profiles.yaml}..."`
            #   ——花括号是**表达式占位符**（会被求值成 config / domain - profiles.yaml），
            #   而本文件全文**没有 `config` 名字绑定** ⇒ 真走进这条分支时抛
            #   `NameError: name 'config' is not defined`（友好报错变成崩溃）。
            #   修复口径：路径走常量拼接的普通文本，不再进 f-string 表达式位。
            return _emit_profile_missing(
                err, cfg, f"请修复 {_PROFILE_MISSING_POLICY_REL} 或去掉 --domain。")
        dom = find_domain(profiles, domain_id)
        if not dom:
            ids = ", ".join(str(x.get("id")) for x in (profiles.get("domains") or [])
                             if isinstance(x, dict))
            print(f"⛔ 未知域 id：{domain_id!r}\n"
                  f"   可用域：{ids}\n"
                  f"   → **不回落任何域**（尤其不回落默认域）：域的选择是语义判断，"
                  f"由主理人读 `domain list` 菜单后显式指定。", file=sys.stderr)
            return 2
        # ── v3.18.0：panel 选人合法性**先于落盘**校验（不落半成品）──
        _sel, _sel_status, _sel_err = _select_experts(dom, getattr(args, "panel", "") or "")
        if _sel_err:
            print(f"⛔ {_sel_err}\n"
                  f"   → 专家 id 必须是该域 expert_panel 里的真 id；"
                  f"脚本**不按关键词自动选人**（选谁是语义判断，属主理人职责）。",
                  file=sys.stderr)
            return 2
        path, payload, _created = _write_collapse_artifact(cfg, dom, args)
        status = payload.get("status")
        c = _collapse_cfg(cfg)
        pending = c.get("pending_status") or "pending_confirmation"
        confirmed = c.get("confirmed_status") or "confirmed"
        effective = bool(payload.get("effective")) and status == confirmed
        plan["domain"] = dom.get("id")
        plan["domain_profile_path"] = _domain_profiles_path(cfg)
        plan["role_persona"] = dom.get("role_persona")
        # ── v3.18.0：专家面板进 plan（供主理人输出给用户对齐）──────────
        panel_pool = payload.get("expert_panel") or []
        selected = payload.get("selected_experts") or []
        plan["expert_panel_pool"] = [
            {"id": e.get("id"), "title": e.get("title"),
             "coverage_axes": e.get("coverage_axes") or []}
            for e in panel_pool if isinstance(e, dict)
        ]
        plan["selected_experts"] = [
            {"id": e.get("id"), "title": e.get("title"),
             "duty_boundary": e.get("duty_boundary")}
            for e in selected if isinstance(e, dict)
        ]
        # 选人状态：explicit=已指定；pending_selection=该域有面板但尚未选人（待用户裁决）
        plan["expert_selection_status"] = (
            "explicit" if selected else
            ("pending_selection" if panel_pool else "no_pool"))
        if panel_pool and not selected:
            plan["expert_selection_note"] = (
                f"该域有 {len(panel_pool)} 位可选子专家，**尚未选人**——"
                f"请按主题从下列 id 中挑选后执行 "
                f"`route --level {args.level} --domain {domain_id} --panel <id1,id2>`；"
                f"**未选人时不得进入确认流程**（确认的必须是具体的人选配置）。")
        plan["collapse_artifact"] = path
        plan["collapse_status"] = status
        plan["collapse_effective"] = effective
        plan["collapse_note"] = ("已确认，已生效" if effective
                                 else "待确认，未生效（须经 `collapse confirm` 确认后域人格方可生效）")
        plan["collapse_confirmation_required"] = bool(c.get("require_user_confirmation", True))
        plan["selection_rationale_status"] = payload.get("selection_rationale_status")
    # v3.17.0 B3-2：team_create 事件（yaml 声明了它却零产出）。
    #   路由判出"本任务要建队"是建队的**决策时点**——机器唯一知道
    #   "这次任务是否真的建队、派了哪些人"的地方。L0 不建队 → 不写事件
    #   （写了就是假事件：声明了却没建队，正是本任务要治的病）。
    # 3.28.3 批次 B15：编排幂等（诊断 P-协3：trace 实测 684 次 team_create 对
    #   5 次 preflight——同任务反复重建团队记录、状态未复用）。同一
    #   (task_id, level, domain, spawn 签名) 已有 team_create 记录 ⇒ 不重复
    #   写事件，plan 里标 team_reused + 复用时间戳（消除重复创建成本）。
    if r.get("team_create"):
        sig = json.dumps({"level": args.level,
                          "spawn": sorted(spawn or []),
                          "task_id": getattr(args, "task_id", "") or "",
                          "domain": plan.get("domain")}, sort_keys=True)
        reused_ts = None
        try:
            _tp = trace_path(wkspace(args), cfg)
            if os.path.isfile(_tp):
                with open(_tp, encoding="utf-8") as f:
                    for line in f:
                        try:
                            rec = json.loads(line)
                        except Exception:
                            continue
                        if rec.get("event") != "team_create":
                            continue
                        d = rec.get("detail") or {}
                        _sig2 = json.dumps(
                            {"level": d.get("level"),
                             "spawn": sorted(d.get("spawn") or []),
                             "task_id": d.get("task_id") or "",
                             "domain": d.get("domain")}, sort_keys=True)
                        if _sig2 == sig:
                            reused_ts = rec.get("ts")
                            break
        except Exception:
            reused_ts = None   # 读失败不得阻断路由（幂等是优化，不是门禁）
        if reused_ts:
            plan["team_reused"] = True
            plan["team_reused_ts"] = reused_ts
        else:
            _trace(wkspace(args), cfg, "team_create", "team-lead",
                   {"level": args.level, "spawn": spawn,
                    "spawn_policy": r.get("spawn_policy"),
                    "confirm_gates": r.get("confirm_gates"),
                    "red_team": bool(r.get("red_team", False)),
                    # ⚠ v3.28.9（C1-c / R10）：回落链（--task-id > task_state.json > "adhoc"）
                    #   —— 原为 `or ""` ⇒ 落空串 ⇒ 被 R10 闸判为无归因 ⇒ 拒写。
                    "task_id": _resolve_task_id(args, wkspace(args)),
                    "domain": plan.get("domain")})
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


# ───────────────────── 域档案 / 坍缩（v3.17.0）────────────────────
# 域档案唯一数据源 = config/domain-profiles.yaml（路径取自 harness.yaml#collapse.profile_file）。
#
# 分工宪法（**最重要的一条**）：
#   · **选哪个域 = 语义判断** → 由主理人（LLM）读 `domain list` 菜单后显式指定；
#     本文件**严禁**用 match_hints / 关键词 / 正则 / 打分自动选域（那是规则匹配偏见）。
#   · 脚本只做确定性事务：读档案、组装、落盘、校验状态——**不猜、不判断语义**。
_DOMAIN_PROFILES_REL = "config/domain-profiles.yaml"
_EXTERNAL_TOOLS_REL = "config/external-tools.yaml"   # v3.19.1：外部工具唯一源


def _external_tools_path(cfg=None):
    """外部工具配置路径（**唯一源**：config/external-tools.yaml）。

    与 _domain_profiles_path 同模式：路径可由 yaml 覆盖（默认固定相对路径）。
    """
    rel = ((cfg or {}).get("collapse") or {}).get("external_tools_file") \
        or _EXTERNAL_TOOLS_REL
    return os.path.join(PKG, rel)


def _domain_knowledge_bases(cfg, domain_id):
    """取**归属该域**的 Ima 知识库路由（v3.19.1·S1）。

    缺陷（第六次从零诊断·S1 · 实测证据）：
      v3.19.0 把 7 个 Ima 库从 domain-profiles.yaml 迁到 config/external-tools.yaml，
      但**坍缩快照仍从域档案取**（`dom.get("knowledge_bases")`）⇒ 迁移后恒为空列表
      ⇒ 装配器渲染「本域无账号内知识库」——**与事实相反**（animal-medicine 有 7 个库），
      且与同屏的「见 external-tools.yaml」说明自相矛盾。
      ⇒ 快照层必须改从唯一源 external-tools.yaml 取，并**按 owner_scope 过滤**到本域。

    返回 (库列表, 说明字符串)：
      · 库列表 = owner_scope == domain_id 的库（无匹配则空列表——**正确**：
        computing / business-training 本就没有账号内库）
      · 说明 = 读取失败/未找到域时的告警文案（空串表示正常）
    """
    path = _external_tools_path(cfg)
    if not os.path.isfile(path):
        return [], f"外部工具配置缺失：{path}——知识库路由无法装载"
    try:
        import yaml as _yaml
        with open(path, encoding="utf-8") as f:
            data = _yaml.safe_load(f)
    except Exception as e:
        return [], f"外部工具配置读取失败：{e}——知识库路由无法装载"
    if not isinstance(data, dict):
        return [], "外部工具配置格式异常——知识库路由无法装载"
    kbs = data.get("knowledge_bases") or []
    mine = []
    for kb in kbs:
        if not isinstance(kb, dict):
            continue
        scope = str(kb.get("owner_scope") or "")
        if not scope or scope == domain_id:
            mine.append(kb)
    # ── C4·键B-a 接线：`is_user_default` 的**优先/落点**语义 ──────────────
    # 消费方：`external-tools.yaml#knowledge_bases[].is_user_default`
    #   （:196 挂在《禽病》主力库上；7 库中唯一带 share_url 的也是它）。
    # 语义（依据既有判据 scripts/test_external_tools.py:197-200）：
    #   `is_user_default: true` = **当前用户账号默认启用的那一个库**。
    #   ⚠ 它**不是过滤条件**——过滤由 `owner_scope` 独占负责（见上一段）；
    #     它是**排序优先标记**：同域多库且用户未显式指定 ⇒ 落到默认库，
    #     而不是"任取 yaml 里的第一条"。
    # 为什么必须在这一层排（150 字 Explaining）：
    #   `mine` 会被整块写进坍缩产物（→ assemble_domain_prompt.py 按此顺序渲染），
    #   ⇒ 若「哪个是默认库」只由 yaml 文件次序表达，调整条目顺序就会**静默换默认库**。
    #   ⇒ 次序必须由**声明**决定：**稳定排序**（Python sort 稳定 ⇒ 组内仍按 yaml 原序）。
    mine.sort(key=lambda kb: 0 if _is_user_default_kb(kb) else 1)
    return mine, ""


def _is_user_default_kb(kb) -> bool:
    """`is_user_default` 的宽松布尔判定（YAML 允许 true / "true" / 1 三形态）。"""
    v = (kb or {}).get("is_user_default")
    if isinstance(v, str):
        return v.strip().lower() in ("true", "yes", "on", "1")
    return bool(v)


def _domain_profiles_path(cfg=None):
    rel = ((cfg or {}).get("collapse") or {}).get("profile_file") or _DOMAIN_PROFILES_REL
    return os.path.join(PKG, rel)


def _default_gate_level(key: str, fallback: str) -> str:
    """取 sweep/gate 子命令的**默认门禁等级**（v3.19.4 B 类接线）。

    背景（35 键逐键定性时实锤的双份真相）：
      `config/visual-rules.yaml#gate.write_gate_level` / `#gate.deliver_gate_level`
      声明了 sweep（写回门禁，P0）与 gate（交付门禁，all）的默认等级，
      但 argparse 里是**硬编码** `default="P0"` / `default="all"` ——
      两者同值但互不知晓 ⇒ **改配置不改行为**。

    读不到时回落调用方给的 fallback 并**告警**（不静默：宁可有声降级，
    不要无声用旧值——与 fetch_oa_image.license_uncertain_markers 的接线同模式）。
    """
    path = os.path.join(PKG, "config", "visual-rules.yaml")
    try:
        import yaml  # noqa
        with open(path, encoding="utf-8") as f:
            rules = yaml.safe_load(f) or {}
        gate_node = rules.get("gate") or {}
        val = (gate_node.get(key) or "").strip() if isinstance(gate_node, dict) else ""
        if val in ("P0", "P1", "all"):
            return val
        # v3.19.4 补强：**键缺失/取到空** 与 **值非法** 一样必须告警——
        #   首版只在 `if val:`（值非法）时告警，而"键根本不存在"会静默走回落
        #   ⇒ 破坏性反例抓出该缺口（改坏 yaml 读取后 T6 仍绿）。
        if val:
            print(f"⚠ visual-rules.yaml#gate.{key}={val!r} 不是合法门禁等级"
                  f"（P0/P1/all），回落 {fallback!r}", file=sys.stderr)
        else:
            print(f"⚠ visual-rules.yaml#gate.{key} 缺失或为空——回落 {fallback!r}"
                  f"（门禁默认等级未从配置读到，当前用回退值）", file=sys.stderr)
    except Exception as e:
        print(f"⚠ visual-rules.yaml 读取失败（{e}）——gate.{key} 回落 {fallback!r}",
              file=sys.stderr)
    return fallback


# ══════════════════════════════════════════════════════════════════════
# 域档案不可用的处置策略（第 18 项 C4·键A 接线）
# ══════════════════════════════════════════════════════════════════════
# 为什么必须接线（**实锤的双份真相**，与修复前的 `_default_gate_level` 同构）：
#   `config/domain-profiles.yaml:57` 声明 `fallback.on_profile_missing:
#   "abort_with_error"`，其 :56 行注释明写「**由 harness.py 执行**」；
#   而 cmd_route / cmd_domain / cmd_collapse(show|confirm) 四个调用点此前
#   把同一句「不得回落任何域」写死在 print 里 ⇒ 配置与代码是**两份互不知晓的
#   同一口径** ⇒ **改配置不改行为**。
#   接线后：策略值**同时**决定「处置文案」与「退出码」，配置改了行为就跟着改。
#
# ⚠ 该键是**行为策略开关**（决定"域档案取不到时怎么办"），不是给人读的说明文案。
# ⚠ 同名不同源的另一条键：`harness.yaml#fallback`（members 的降级通道，
#   见 _FALLBACK 与 cfg.get("fallback") 的读取点）——**不是**本段，勿混接。
_PROFILE_MISSING_POLICY_REL = "config/domain-profiles.yaml"
_PROFILE_MISSING_POLICY_PATH = "config/domain-profiles.yaml#fallback.on_profile_missing"
#: 最保守策略：显式报错 + 非零退出码（不猜、不回落任何域，含默认域）
_CONSERVATIVE_PROFILE_MISSING_POLICY = "abort_with_error"
#: **已登记**策略值 → 处置文案 / 退出码（唯一源：config/domain-profiles.yaml:57）。
#: ⚠ 不为"以后可能用"预留值：没有配置对应值的条目是**不可达、也不可测**的死分支。
#:   新增策略 = 先往 domain-profiles.yaml 登记取值，再在此表补文案与退出码。
_PROFILE_MISSING_POLICIES = {
    "abort_with_error": {
        "text": "显式报错——**不得**回落任何域（含默认域）",
        "exit_code": 3,
    },
}


def _on_profile_missing_policy(profiles=None, cfg=None):
    """读 `domain-profiles.yaml#fallback.on_profile_missing`，返回 (policy, warn)。

    policy 恒为 `_PROFILE_MISSING_POLICIES` 里已登记的合法值；
    warn = 降级告警文案（正常为空串）——取不到 / 值非法时**有声回落**最保守值，
    不静默跑偏（与 `_default_gate_level()` 同范式）。

    ⚠ **为什么这里自己也读一次文件**（而不是只读入参 `profiles`）：
      四个调用点拿到 `profiles` 时它**恰好是 None**（`load_domain_profiles`
      失败即返回 `(None, err)`），而策略值就住在这个读不出来的文件里
      ⇒ 必须经 `_domain_profiles_path(cfg)` 直接读文件，否则「档案坏了」
      这条最需要策略的路径上永远读不到策略（接线形同虚设）。

    ⚠ **向后兼容：`active` 缺键一律按启用处理**（历史配置没有该键）。
      即便显式写 `active: false`，也**仍然按最保守策略处置并告警**——
      「不许静默丢域」这条警戒不可能被配置悄悄关掉。
    """
    def _fallback_node():
        """取 fallback 段；取不到返回 None（调用方据此告警并回落最保守值）。

        ⚠ **局部变量名不得叫 `node`**（v3.29.0 实测踩到的静默事故）：
          本包的既有约定是 `node = (cfg or {}).get("<块名>")`（见 :5102 的
          insight_carrier 等处），而第 18 项的静态判据
          （`ensure_settings.py:1683` 局部变量绑定）是**按文件**收集 `binds`
          ——不同函数里同名局部变量会**互相覆盖** ⇒ 用 `node` 当中间变量会把
          别人的「路径级证据」改道 ⇒ 实测副作用：多出一个伪免检段
          `harness.yaml#insight_carrier`（39 → 40 段）⇒ 登记表守卫 T8 判红。
          ⇒ 这里的中间变量一律用 **`fb_node`** 这个不撞车的名字。
        """
        if isinstance(profiles, dict):
            fb_node = profiles.get("fallback")
            if isinstance(fb_node, dict):
                return fb_node
        path = _domain_profiles_path(cfg)
        try:
            import yaml as _yaml
            with open(path, encoding="utf-8") as f:
                data = _yaml.safe_load(f)
        except Exception as e:
            print(f"⚠ {_PROFILE_MISSING_POLICY_PATH} 读取失败（{e}）", file=sys.stderr)
            return None
        if isinstance(data, dict):
            fb_node = data.get("fallback")
            if isinstance(fb_node, dict):
                return fb_node
        return None

    fb_node = _fallback_node()
    warn = ""
    if fb_node is None:
        return _CONSERVATIVE_PROFILE_MISSING_POLICY, (
            f"⚠ {_PROFILE_MISSING_POLICY_PATH} 取不到（域档案不可读或 fallback 段缺失/"
            f"格式非法）——回落最保守策略 {_CONSERVATIVE_PROFILE_MISSING_POLICY!r}"
            f"（显式报错，不回落任何域）")

    # ⚠ **v3.28.2 修正**：此处**曾有**一段读 `fb_node.get("active", True)` 的逻辑，
    #   已删除，原因有二（都是真缺陷，不是风格问题）：
    #   ① **臆造读取** —— `domain-profiles.yaml#fallback` 段**根本没有** `active` 键
    #      （该段仅含 on_profile_missing / generic_persona / generic_evidence_hierarchy /
    #      generic_safety_redlines）⇒ 读一个不存在的键并配「缺键=启用」兼容分支 = 死代码。
    #   ② **污染第 18 项判据（假绿）** —— 它让**另一个文件**的
    #      `domain_config.yaml#domains[].active`（第 18 项 C3 的 4 个待办键）因
    #      **末段键名撞车**从 `leaf_unused` 掉进 `leaf_weak` ⇒ 看起来「已接线」，
    #      实际接的是另一个文件的另一个键。
    #      ⇒ 这正是 v3.23.0 F1 明令消灭的「末段同名即算接线」假绿形态。
    #   ⇒ 处置：删除。`active` 的定性仍属 C3 待办，不得被本处顺带刷绿。
    raw = fb_node.get("on_profile_missing")
    val = raw.strip() if isinstance(raw, str) else ""
    if val in _PROFILE_MISSING_POLICIES:
        return val, ""
    if raw is None or val == "":
        warn = f"⚠ {_PROFILE_MISSING_POLICY_PATH} 缺失或为空"
    else:
        warn = (f"⚠ {_PROFILE_MISSING_POLICY_PATH}={raw!r} 不是已登记策略值"
                f"（{sorted(_PROFILE_MISSING_POLICIES)}）")
    return _CONSERVATIVE_PROFILE_MISSING_POLICY, (
        warn + f"——回落最保守策略 {_CONSERVATIVE_PROFILE_MISSING_POLICY!r}"
               f"（显式报错，不回落任何域）")


def _emit_profile_missing(err, cfg=None, fix_hint=""):
    """打印「域档案不可用」的统一处置输出，**返回该策略的退出码**。

    四个调用点共用一处渲染，防止四处说法各自漂移（此前正是这句文案被复制了
    四遍，且与 yaml 里的策略声明互不知晓）。

    输出三段：① 策略降级告警（可能为空）② 原始错误 ③ 策略生效说明 + 修复提示。
    ⚠ `fix_hint` 是**各命令自己的**下一步动作（如 route 的「去掉 --domain」）；
      「不得回落任何域」这条策略语义由配置驱动，两件事分开，不得再写死一遍。
    """
    policy, warn = _on_profile_missing_policy(None, cfg)
    if warn:
        print(warn, file=sys.stderr)
    print(f"⛔ {err}", file=sys.stderr)
    print(f"   处置策略 {_PROFILE_MISSING_POLICY_PATH}={policy!r}："
          f"{_PROFILE_MISSING_POLICIES[policy]['text']}", file=sys.stderr)
    if fix_hint:
        print(f"   {fix_hint}", file=sys.stderr)
    return _PROFILE_MISSING_POLICIES[policy]["exit_code"]


def load_domain_profiles(cfg=None):
    """读域档案。返回 (data, err)；err 非 None = 不可用。

    失败一律**显式报错**，不回落任何域（尤其不得静默回落动物医学域）——
    "显式失败"优于"静默跑偏"。域 id 缺失/重复也判非法（否则选域会指向歧义目标）。
    """
    path = _domain_profiles_path(cfg)
    try:
        import yaml  # noqa
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception as e:
        return None, f"域档案读取失败（{e}）：{path}"
    if not isinstance(data, dict):
        return None, f"域档案格式非法（顶层须是映射）：{path}"
    doms = data.get("domains")
    if not isinstance(doms, list) or not doms:
        return None, f"域档案格式非法（domains 须是非空列表）：{path}"
    ids = []
    for d in doms:
        if not isinstance(d, dict) or not str(d.get("id") or "").strip():
            return None, f"域档案格式非法（有域缺 id）：{path}"
        ids.append(str(d.get("id")))
    if len(set(ids)) != len(ids):
        return None, f"域档案格式非法（域 id 重复：{ids}）：{path}"
    return data, None


def find_domain(profiles, domain_id):
    """按 id 取域档案；取不到返回 None（**调用方必须显式报错，不得回落**）。"""
    for d in (profiles or {}).get("domains") or []:
        if isinstance(d, dict) and str(d.get("id")) == str(domain_id):
            return d
    return None


def _collapse_cfg(cfg):
    return (cfg or {}).get("collapse") or {}


def cmd_domain(args):
    """v3.17.0：域档案菜单（list）与详情（show）——**给主理人（LLM）看的选域入口**。

    ⚠ 本命令**不做任何自动匹配**：`match_hints` 是给人读的线索菜单，
      脚本不据此选域（分工宪法：面向内容语义的判断归 LLM）。
    """
    cfg, _ = load_cfg()
    profiles, err = load_domain_profiles(cfg)
    if err:
        # ── C4·键A 接线（调用点 2/4：cmd_domain 的 list / show 共用处入口）──
        return _emit_profile_missing(
            err, cfg, f"请修复 {_PROFILE_MISSING_POLICY_REL} 后重试。")
    ppath = _domain_profiles_path(cfg)
    if args.action == "list":
        items = []
        for d in profiles.get("domains") or []:
            ka = d.get("knowledge_anchor")
            ka_path = ka.get("path") if isinstance(ka, dict) else ka
            items.append({
                "id": d.get("id"),
                "display_name": d.get("display_name"),
                "match_hints": d.get("match_hints") or [],
                "knowledge_anchor": ka_path,
                "knowledge_anchor_present": bool(ka_path),
                "knowledge_anchor_note": (ka.get("note") if isinstance(ka, dict) else None),
            })
        print(json.dumps({
            "profile_file": ppath,
            "default_domain": profiles.get("default_domain"),
            "usage": "这是**给主理人（LLM）看的选域菜单**——脚本不自动选域；"
                     "选定后用 `route --level <L> --domain <id>` 落盘坍缩产物，"
                     "并须经 `collapse confirm` 确认后域人格方可生效。",
            "domains": items,
        }, ensure_ascii=False, indent=2))
        return 0
    if args.action == "show":
        d = find_domain(profiles, args.id)
        if not d:
            ids = ", ".join(str(x.get("id")) for x in (profiles.get("domains") or [])
                             if isinstance(x, dict))
            print(f"⛔ 未知域 id：{args.id!r}。可用域：{ids}", file=sys.stderr)
            return 2
        print(json.dumps({"profile_file": ppath, "domain": d,
                          "fallback": profiles.get("fallback") or {}},
                         ensure_ascii=False, indent=2))
        return 0
    return 2


def _run_dir(workspace, task_id):
    """RUN_DIR 约定 = <workspace>/.harness-runs/<task_id>（见 references/spawn-protocol.md#二）。

    坍缩产物与成员检索单（`_search_requests/`）同在 RUN_DIR 下、同级分目录，
    保证"一次任务的所有中间产物"在一处、且不散落进用户课件目录。
    """
    return os.path.join(os.path.abspath(workspace), ".harness-runs", str(task_id))


def _collapse_artifact_path(cfg, workspace, task_id, domain_id):
    c = _collapse_cfg(cfg)
    d = os.path.join(_run_dir(workspace, task_id), c.get("artifact_dir") or "_collapse")
    tpl = c.get("artifact_name_template") or "collapse_{task_id}_{domain_id}.json"
    return os.path.join(d, tpl.format(task_id=task_id, domain_id=domain_id))


def _resolve_task_id(args, workspace):
    """task_id 取值顺序（四级回落）：

    ① `--task-id`（CLI 显式）
    ② `task_state.json` 的 task_id（闸内状态机）
    ③ **Loop B 状态文件** `loopB_state.json` 的 task_id（v3.28.9 / C1-c R10 新增）
    ④ `"adhoc"`（哨兵：无归因）

    ⚠ **为什么加第 ③ 级**（实测修正，本轮第一版名单选错的根因）：
    回落链原本只有两级（CLI → task_state.json → adhoc），而
    **SOP 顺序是 `preflight → route → state init`** ⇒ `preflight` / `route`
    执行时 `task_state.json` 尚不存在 ⇒ task_id 必然落空到 "adhoc"。
    同理，闸4.5 之后的 `sediment` 若工作区没有 `task_state.json`
    （只有 `loopB_state.json`，因为 Loop B 的 `loop start` 自带 task_id），
    也会落空 ⇒ 被 R10 闸判为无归因 ⇒ **拒绝落账** ⇒ 事件消失。
    ⇒ 本级回落修的是**根因**（task_id 来源单一），不是绕过闸。

    ⚠ 本级回落**只读**，不写任何状态文件；读不到就继续落下一级。
    ⚠ Loop A 状态（`loopA_state.json`）**不在本级回落内**——它的归因键是
      批次 id，不是 task_id（见 `_trace` 注释里的两环区分）。
    """
    tid = (getattr(args, "task_id", "") or "").strip()
    if tid:
        return tid
    try:
        st = read_state(workspace, strict=False)
        if isinstance(st, dict) and st.get("task_id"):
            return str(st["task_id"])
    except Exception:
        pass
    # ③ Loop B 状态文件（只读回落）
    try:
        cfg, _ = load_cfg()
        p, _notes = _loop_path_for(cfg, workspace, "b")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                lst = json.load(f)
            if isinstance(lst, dict) and lst.get("task_id"):
                return str(lst["task_id"])
    except Exception:
        pass
    return "adhoc"


def _select_experts(dom, panel_arg):
    """按主理人指定的 id 列表，从域档案的 expert_panel 池里挑出本次坍缩的子专家。

    ⚠ **分工宪法**：脚本**只装配/校验**，不按关键词/activation_hints 自动选人
      （选谁是语义判断，属主理人职责）——因此：
      · 传了 ids → 按 id 精确取（取不到就报错，由 cmd_route 拦截）
      · 没传 ids → **不自动选**：返回空列表 + 状态 "pending_selection"，
        交由主理人裁决后用 `--panel` 重跑 route（避免"脚本替用户做专家选型"）。

    返回 (selected, status, error)：
      selected = 选中的专家条目列表（完整字段，供装配器注入）
      status   = "explicit" | "pending_selection" | "no_pool"
      error    = 非法 id 时的说明（None 表示无错）
    """
    pool = [e for e in (dom.get("expert_panel") or []) if isinstance(e, dict)]
    ids = [s.strip() for s in str(panel_arg or "").replace("，", ",").split(",") if s.strip()]
    if not pool:
        # 该域没有专家池 → 保持 v3.17.0 行为（单人格）
        return [], "no_pool", None
    if not ids:
        return [], "pending_selection", None
    by_id = {str(e.get("id")): e for e in pool if e.get("id")}
    bad = [i for i in ids if i not in by_id]
    if bad:
        return [], "invalid_selection", (
            f"未在域档案 expert_panel 中找到专家 id：{bad}；"
            f"该域可用 id：{sorted(by_id)}")
    selected = [by_id[i] for i in ids]
    return selected, "explicit", None


def _collapse_artifact_payload(cfg, dom, task_id, rationale, artifact_path, panel_arg=""):
    """组装坍缩产物（**只组装，不判断**）。

    · 选型理由由主理人（LLM）填（--rationale）；未填 → null + 状态"待补"，
      **脚本不猜**（猜出来的理由等于没对齐）。
    · 各成员的域匹配说明取自域档案的 member_bindings（**声明式**，不是脚本推断）；
      主理人的补充说明留 confirmed_note 待确认时补写。
    """
    c = _collapse_cfg(cfg)
    members = cfg.get("members") or {}
    bindings = {}
    for b in (dom.get("member_bindings") or []):
        if isinstance(b, dict) and b.get("member"):
            bindings[str(b.get("member"))] = b
    mm = []
    for mid, spec in members.items():
        b = bindings.get(str(mid)) or {}
        mm.append({
            "member": mid,
            "duty": (spec or {}).get("duty"),
            "binding": b.get("binding") or "unspecified",
            "domain_match_note": b.get("note"),
            "confirmed_note": None,      # 主理人确认时补写
        })
    for mid, b in bindings.items():
        if mid not in members:
            mm.append({"member": mid, "duty": None,
                       "binding": b.get("binding"),
                       "domain_match_note": b.get("note"),
                       "confirmed_note": None,
                       "warning": "该成员 id 未登记在 config/harness.yaml#members"})
    _kb_list, _kb_warn = _domain_knowledge_bases(cfg, dom.get("id"))
    return {
        "schema": "collapse-artifact/1",
        "created_at": now_iso(),
        "task_id": task_id,
        "domain_id": dom.get("id"),
        "domain_display_name": dom.get("display_name"),
        "domain_profile_path": _domain_profiles_path(cfg),
        "status": c.get("pending_status") or "pending_confirmation",
        "effective": False,
        "confirmed_at": None,
        "confirmed_by": None,
        "selection_rationale": rationale,
        "selection_rationale_status": "filled" if rationale else "pending_team_lead",
        "role_persona": dom.get("role_persona"),
        "role_persona_status": "proposed_pending_confirmation",
        # ── v3.18.0：专家面板（坍缩出**多名**资深专家）────────────────
        # 缘由（2026-10-25 从零诊断 G1）：规格要求「按主题/模块（如禽流感→禽流感病毒学家
        #   +禽病学家）**动态坍缩生成匹配的资深专家团队**」，
        #   但此前坍缩产物只带**单个** role_persona，成员集恒为同一批 5 人
        #   ⇒「坍缩出专家团」在数据结构与代码路径上都不存在。
        # 语义分工：
        #   · expert_panel          = 该域**可选的子专家池**（声明式，取自域档案）
        #   · selected_experts      = 本次坍缩**实际选中的子专家**（主理人指定）
        #   · role_persona          = 域级**底座人格**（保留：上场者共守的底线与风格）
        # 向后兼容：域档案无 expert_panel 时，expert_panel=[]、selected_experts=[]，
        #   装配行为与 v3.17.0 完全一致（单人格）。
        "expert_panel": dom.get("expert_panel") or [],
        "selected_experts": _select_experts(dom, panel_arg)[0],
        "content_axes": dom.get("content_axes") or [],
        "evidence_hierarchy": dom.get("evidence_hierarchy") or {},
        "image_channel": dom.get("image_channel") or {},
        # ── v3.21.1（独立复验新发现）：4 个域档案字段此前**零代码读取点** ──
        # 实测（AST 口径）：depth_scale_source / audience_profile /
        #   course_module_templates / user_supplied_sources 在 scripts/ 里**0 处读取**
        #   ⇒ 它们在 config/domain-profiles.yaml 里配了、却**从未进快照**，
        #   装配产物里也就没有 ⇒ 成员拿不到：
        #     · depth_scale_source —— **深度三档的出处**（= 该专业教学标准的要求用词），
        #       这正是"用专业标准耦合 PPT 诊断与设计"的落点；缺它 ⇒ 深度要求无据可依；
        #     · audience_profile —— 四层受众的差异（层说明/数据要求/病例形态/岗位语境）；
        #     · course_module_templates —— 该域的模块/页序模板（模块化优化的现成骨架）；
        #     · user_supplied_sources —— 用户指定源策略（优先级/冲突/可追溯规则）。
        # ⇒ 补进快照 + 装配器渲染（见 assemble_domain_prompt.py 的【二之三】段）。
        "depth_scale_source": dom.get("depth_scale_source") or {},
        "audience_profile": dom.get("audience_profile") or {},
        "course_module_templates": dom.get("course_module_templates") or [],
        "user_supplied_sources": dom.get("user_supplied_sources") or {},
        # v3.19.1·S1：知识库路由改从**唯一源** external-tools.yaml 取并按域过滤
        #   （此前从域档案取，v3.19.0 迁移后恒为空 ⇒ 装配器误渲染「本域无知识库」）
        "knowledge_bases": _kb_list,
        # ⚠ v3.19.1·S1 审计修正：**不得**硬编码为 #knowledge_bases——
        #   computing / business-training 的库路由指针本就是 #domains_without_knowledge_bases
        #   （域档案 knowledge_bases_ref 逐域不同）。硬编码会让装配器把
        #   「本域本就无库」误判成「本域应有库却没装上」⇒ 报假警。
        #   ⇒ 取域档案自己的指针（域语义，**唯一源**仍指 external-tools.yaml）。
        "knowledge_bases_ref": dom.get("knowledge_bases_ref")
                               or "config/external-tools.yaml#knowledge_bases",
        # ⚠ **不覆盖**域档案的 knowledge_bases_note（那是域语义说明）——
        #   装载告警另存独立键，避免两个来源互相覆盖（本项目核心忌讳：一份口径两处写）
        "knowledge_bases_load_warning": _kb_warn or None,
        # v3.19.1·S1：交付语言 + 域级术语表（v3.19.0 新增，此前未进快照 ⇒ 成员拿不到词条）
        "glossary": dom.get("glossary") or [],
        "delivery_language": dom.get("delivery_language") or "zh-CN",
        "language_profile_ref": "config/language-profile.yaml",
        "terminology": dom.get("terminology") or [],
        "safety_redlines": dom.get("safety_redlines") or [],
        "knowledge_anchor": dom.get("knowledge_anchor"),
        "member_domain_match": mm,
        "gate1_freeze_item": "collapsed_team_config",
        "confirm_command": c.get("confirm_command")
                          or "python3 scripts/harness.py collapse confirm --id <域id> --task-id <task_id>",
        "notes": [
            "本产物为**待确认态**：域人格（role_persona）**尚未生效**。",
            "确认命令见 confirm_command；**沉默不构成确认**，须由主理人显式执行。",
            "选型理由（selection_rationale）由主理人填写，脚本不猜。",
        ],
    }


def _write_collapse_artifact(cfg, dom, args):
    """落盘坍缩产物；返回 (path, payload, created)。

    已确认的产物**不覆盖**：确认是用户裁决，不能被再次 route 悄悄打回待确认态。
    """
    c = _collapse_cfg(cfg)
    w = wkspace(args)
    tid = _resolve_task_id(args, w)
    path = _collapse_artifact_path(cfg, w, tid, dom.get("id"))
    rationale = (getattr(args, "rationale", "") or "").strip()
    confirmed_status = c.get("confirmed_status") or "confirmed"
    old = None
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
        except Exception as e:
            # v3.23.1 W4：文件存在却解析失败 = **半截文件**（历轮踩过：并行写盘被读到一半）。
            # 静默当 None ⇒ 已填的 selection_rationale 被无告警抹掉。
            # 判定仍继续（写路径是幂等重建），但必须在 stderr 留痕。
            print(f"⚠ 坍缩产物存在但解析失败（{e}）——按无旧产物重建，"
                  f"此前已填的选型理由将丢失：{path}", file=sys.stderr)
            old = None
    if isinstance(old, dict) and old.get("status") == confirmed_status:
        return path, old, False
    payload = _collapse_artifact_payload(cfg, dom, tid, rationale, path,
                                        getattr(args, "panel", "") or "")
    if isinstance(old, dict):
        # 沿用此前已填的选型理由（本次未显式提供时不抹掉）
        if not rationale and old.get("selection_rationale"):
            payload["selection_rationale"] = old["selection_rationale"]
            payload["selection_rationale_status"] = (old.get("selection_rationale_status")
                                                      or "filled")
        payload["created_at"] = old.get("created_at") or payload["created_at"]
        payload["updated_at"] = now_iso()
    _atomic_write_json(path, payload)
    return path, payload, True


def _rationale_quality(cfg, rationale):
    """选型理由的**格式下限**判据（v3.28.2 B2）。

    缺口（本轮十三维度诊断 P1-1 实测）：`rationale_filled_by=team-lead` 只判
    「**填没填**」（status=filled / pending_team_lead），**理由质量无任何判据**——
    随便写个"待补"也能过确认门，而坍缩是全流程源头（选错域/选错人，后面五闸全白做）。

    ⚠ **宪法边界（必须读）**：本包三件事分工写死「识别/分类/权衡 = LLM 与人，
    机器只做结构与格式校验」。故本函数**不判语义质量**（不判"说得对不对"），
    只判两条**可判定**的格式下限：
      ① 长度下限 `min_chars` —— 防一句话敷衍；
      ② 占位符值 `placeholder_values` —— 防「待补 / TODO / 略」这类未展开写法
         （这是**值域格式检查**，不是内容含义匹配）。
    ⇒ 通过 ≠ 理由说得好；语义质量由管家节点在确认门（`--decision`）裁决。
    本函数把这条边界写进返回值 metrics，不装成"已经评估过质量"。

    返回 (ok, problems, metrics, block_on_fail)。
    """
    node = (cfg or {}).get("collapse") or {}
    q = node.get("rationale_quality") or {}
    problems = []
    text = (rationale or "").strip()
    try:
        min_chars = int(q.get("min_chars") or 30)
    except Exception:
        min_chars = 30
    raw_ph = q.get("placeholder_values")
    placeholders = [str(x).strip() for x in raw_ph] if isinstance(raw_ph, list) else []
    block_on_fail = q.get("block_on_fail")
    block_on_fail = True if block_on_fail is None else bool(block_on_fail)

    n = len(text)
    if n < min_chars:
        problems.append(
            f"E_RATIONALE_TOO_SHORT：选型理由仅 {n} 字（下限 {min_chars} 字）"
            f"——请写清「为什么是这个域 / 为什么是这组专家」")
    # 占位符：整串即占位符，或以占位符开头且总长仍在下限内（"待补：xxx" 且很短）
    if text and placeholders:
        low = text.strip().strip("。.，,；;：: ")
        if low in placeholders:
            problems.append(
                f"E_RATIONALE_PLACEHOLDER：选型理由为占位符写法 {low!r}"
                f"——脚本不猜理由，「待补」不构成理由")
        else:
            head = low.split("：")[0].split(":")[0].strip()
            if head in placeholders and n < min_chars * 2:
                problems.append(
                    f"E_RATIONALE_PLACEHOLDER：选型理由以占位符 {head!r} 开头且过短"
                    f"——请直接写理由正文")
    return (not problems), problems, {
        "chars": n,
        "min_chars": min_chars,
        "checked_by": "harness.py::_rationale_quality",
        "boundary": "仅格式下限（长度/占位符）；语义质量归管家节点确认门裁决",
    }, block_on_fail


def _collapse_quality_eval(cfg, obj, dom=None):
    """坍缩产物的**结构完整性**评估器（v3.28.2 B3 · 本轮诊断 P1-2 最小版）。

    缺口（实测）：坍缩是全域流程源头，但「坍缩结果的知识覆盖深度 / 领域匹配度 /
    输出准确性」**没有任何评估器与判据**（rg 评估器关键词 0 命中）。

    ⚠ **诚实边界**：本函数**不判**"覆盖够不够深 / 领域真的匹配 / 输出准确"——
    那是语义判断（三件事分工：归 LLM 与人）。它判的是**可判定的结构完整性**：
      ① `panel_subset`   —— selected_experts ⊆ expert_panel（选的人必须来自该域面板，
                            不许凭空造人）；
      ② `persona_fields` —— role_persona 四要素齐（title/background/stance/duty_boundary）；
      ③ `evidence_axes`  —— evidence_hierarchy 两条独立轴（institutional + literature）都非空；
      ④ `content_axes`   —— 知识覆盖方向非空（空 = 该域没声明教什么）；
      ⑤ `kb_routing`     —— knowledge_bases 非空，或域档案显式走"本域无库"指针；
      ⑥ `panel_hints`    —— 每个**被选中的**专家都有激活提示（activation_hints 非空）。
    ⇒ 通过 ≠ 覆盖足够；只是"结构上不是空架子"。语义评审仍归管家节点。

    返回 {"ok": bool, "score": "n/m", "checks": [{id, ok, detail}], "boundary": ...}
    """
    node = (cfg or {}).get("collapse") or {}
    qe = node.get("quality_eval") or {}
    enabled = qe.get("enabled")
    enabled = True if enabled is None else bool(enabled)
    require_hints = qe.get("require_panel_hints")
    require_hints = True if require_hints is None else bool(require_hints)
    checks = []

    def _c(cid, ok, detail=""):
        checks.append({"id": cid, "ok": bool(ok), "detail": detail})

    obj = obj or {}
    panel = obj.get("expert_panel") or (dom or {}).get("expert_panel") or []
    sel = obj.get("selected_experts") or []
    panel_ids = {str(e.get("id")) for e in panel if isinstance(e, dict) and e.get("id")}
    sel_ids = {str(e.get("id")) for e in sel if isinstance(e, dict) and e.get("id")}
    if not panel_ids:
        _c("panel_subset", True, "该域无专家面板（单人格模式）→ 不适用")
    elif not sel_ids:
        _c("panel_subset", False, "有面板但未选人（selected_experts 为空）")
    else:
        bad = sorted(sel_ids - panel_ids)
        _c("panel_subset", not bad,
           f"选中 {sorted(sel_ids)}；不在面板内的：{bad}" if bad else f"选中 {sorted(sel_ids)} ⊂ 面板")

    persona = obj.get("role_persona") or (dom or {}).get("role_persona") or {}
    need = ("title", "background", "stance", "duty_boundary")
    miss = [k for k in need if not (isinstance(persona, dict) and persona.get(k))]
    _c("persona_fields", not miss,
       f"role_persona 缺 {miss}" if miss else "四要素齐")

    eh = obj.get("evidence_hierarchy") or (dom or {}).get("evidence_hierarchy") or {}
    ins = eh.get("institutional") if isinstance(eh, dict) else None
    lit = eh.get("literature") if isinstance(eh, dict) else None
    _c("evidence_axes", bool(ins) and bool(lit),
       f"institutional={len(ins or [])} / literature={len(lit or [])}")

    axes = obj.get("content_axes") or (dom or {}).get("content_axes") or []
    _c("content_axes", bool(axes), f"{len(axes)} 条")

    kbs = obj.get("knowledge_bases")
    ref = str(obj.get("knowledge_bases_ref") or "")
    _c("kb_routing", bool(kbs) or "domains_without_knowledge_bases" in ref,
       f"库 {len(kbs or [])} 个；ref={ref or '（空）'}")

    if require_hints and sel_ids:
        no_hint = []
        for e in panel:
            if not isinstance(e, dict):
                continue
            if str(e.get("id")) in sel_ids and not (e.get("activation_hints") or []):
                no_hint.append(str(e.get("id")))
        _c("panel_hints", not no_hint,
           f"以下选中专家无激活提示：{no_hint}" if no_hint else "选中专家均有激活提示")

    n_ok = sum(1 for c in checks if c["ok"])
    return {
        "enabled": enabled,
        "ok": (n_ok == len(checks)) if enabled else True,
        "score": f"{n_ok}/{len(checks)}",
        "checks": checks if enabled else [],
        "boundary": "仅结构完整性（面板子集/人格字段/证据两轴/覆盖轴/库路由/激活提示）；"
                    "语义质量（覆盖深浅、领域是否真匹配、输出是否准确）机器不判",
    }


def cmd_collapse(args):
    """v3.17.0：坍缩产物的落盘查询与**用户确认**（确认前域人格不生效）。

    契约（规格原文：「坍缩结果须主动输出并与我对齐、**经确认后生效**」）：
      · `route --domain <id>` 落盘**待确认**产物；
      · `collapse confirm --id <id> --task-id <tid>` 才把状态改为 confirmed / effective=true；
      · 确认**要求已填选型理由**（脚本不猜理由；没有理由的确认等于没对齐）。
    """
    cfg, _ = load_cfg()
    c = _collapse_cfg(cfg)
    w = wkspace(args)
    if not c.get("enabled", True):
        print("ℹ 坍缩已禁用（config/harness.yaml#collapse.enabled=false），跳过")
        return 0

    if args.action == "list":
        root = os.path.join(os.path.abspath(w), ".harness-runs")
        items = []
        if os.path.isdir(root):
            for tid in sorted(os.listdir(root)):
                d = os.path.join(root, tid, c.get("artifact_dir") or "_collapse")
                if not os.path.isdir(d):
                    continue
                for fn in sorted(os.listdir(d)):
                    if not fn.endswith(".json"):
                        continue
                    fp = os.path.join(d, fn)
                    try:
                        with open(fp, encoding="utf-8") as f:
                            obj = json.load(f)
                    except Exception as e:
                        # v3.23.1 W4：坏文件不能静默消失（否则已确认产物在 list 里"查无此人"），
                        # 以 broken 条目显式列出（不中断整个 list）。
                        items.append({"task_id": tid, "path": fp,
                                      "status": "unparseable",
                                      "effective": False,
                                      "error": f"{type(e).__name__}: {str(e)[:80]}"})
                        continue
                    items.append({
                        "domain_id": obj.get("domain_id"),
                        "task_id": obj.get("task_id") or tid,
                        "status": obj.get("status"),
                        "effective": bool(obj.get("effective")),
                        "selection_rationale_status": obj.get("selection_rationale_status"),
                        "path": fp,
                    })
        print(json.dumps({"root": root, "count": len(items), "artifacts": items},
                         ensure_ascii=False, indent=2))
        return 0

    if args.action == "show":
        tid = _resolve_task_id(args, w)
        profiles, err = load_domain_profiles(cfg)
        if err:
            # ── C4·键A 接线（调用点 3/4：cmd_collapse show）──
            return _emit_profile_missing(
                err, cfg, f"请修复 {_PROFILE_MISSING_POLICY_REL} 后重试"
                f"（collapse show 需读域档案定位坍缩产物）。")
        dom = find_domain(profiles, args.id)
        if not dom:
            print(f"⛔ 未知域 id：{args.id!r}", file=sys.stderr)
            return 2
        path = _collapse_artifact_path(cfg, w, tid, dom.get("id"))
        if not os.path.exists(path):
            print(f"⛔ 未找到坍缩产物：{path}\n"
                  f"   → 先执行 `route --level <L> --domain {dom.get('id')} --task-id {tid}` 生成待确认产物。",
                  file=sys.stderr)
            return 1
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
        # ── v3.18.0：输出**用户对齐摘要**（"谁上场、各管哪块、为什么是他"）──
        # 规格：「坍缩结果须**先输出**并与我对齐」——只 dump 原始 JSON 不够，
        #   主理人需要一份可直接念给用户听的摘要（含未选人提示）。
        sel = obj.get("selected_experts") or []
        pool = obj.get("expert_panel") or []
        summary = {
            "domain_id": obj.get("domain_id"),
            "domain_display_name": obj.get("domain_display_name"),
            "status": obj.get("status"),
            "effective": obj.get("effective"),
            "selected_experts": [
                {"id": e.get("id"), "title": e.get("title"),
                 "coverage_axes": e.get("coverage_axes") or [],
                 "duty_boundary": e.get("duty_boundary")}
                for e in sel if isinstance(e, dict)
            ],
            "expert_panel_pool": [
                {"id": e.get("id"), "title": e.get("title")}
                for e in pool if isinstance(e, dict)
            ],
            "selection_rationale": obj.get("selection_rationale"),
            "confirmed_by": obj.get("confirmed_by"),
            "confirmed_decision": obj.get("confirmed_decision"),
            "confirmed_at": obj.get("confirmed_at"),
        }
        print("── 坍缩结果摘要（供与用户对齐）──")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        if pool and not sel:
            print("\n⚠️ 该域有专家面板但**尚未选人**——本次坍缩未指定谁上场。")
            print(f"   可选 id：{[e.get('id') for e in pool if isinstance(e, dict)]}")
            print("   → 选人后重跑 `route --level <L> --domain <id> --panel <id1,id2>`；"
                  "未选人不得进入确认流程。")
        print("\n── 坍缩产物全文 ──")
        print(json.dumps(obj, ensure_ascii=False, indent=2))
        # v3.28.2 B3：结构完整性评估（只判可判定项；语义质量机器不判）
        _qe = _collapse_quality_eval(cfg, obj, dom)
        if _qe["enabled"]:
            print("\n── 结构完整性评估（不判语义质量）──")
            print(json.dumps(_qe, ensure_ascii=False, indent=2))
        return 0

    if args.action == "confirm":
        tid = _resolve_task_id(args, w)
        profiles, err = load_domain_profiles(cfg)
        if err:
            # ── C4·键A 接线（调用点 4/4：cmd_collapse confirm）——
            #   确认前档案不可读 ⇒ 必须显式失败，不得用通用人设糊过去。
            return _emit_profile_missing(
                err, cfg, f"请修复 {_PROFILE_MISSING_POLICY_REL} 后重试"
                f"（未经确认不得进入后续阶段）。")
        dom = find_domain(profiles, args.id)
        if not dom:
            print(f"⛔ 未知域 id：{args.id!r}", file=sys.stderr)
            return 2
        path = _collapse_artifact_path(cfg, w, tid, dom.get("id"))
        if not os.path.exists(path):
            print(f"⛔ 未找到待确认的坍缩产物：{path}\n"
                  f"   → 先执行 `route --level <L> --domain {dom.get('id')} --task-id {tid}`。",
                  file=sys.stderr)
            return 1
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
        rationale = (getattr(args, "rationale", "") or "").strip() or (obj.get("selection_rationale") or "")
        if not rationale:
            print("⛔ 拒绝确认：选型理由（selection_rationale）为空。\n"
                  "   理由由**主理人**提供（脚本不猜）——请用 `--rationale \"<理由>\"` 重新执行。",
                  file=sys.stderr)
            return 1
        # ── v3.28.2 B2：选型理由**格式下限**判据（缺口见 _rationale_quality docstring）──
        #   ⚠ 只判长度/占位符这类可判定项；**语义质量机器不判**（归于管家节点）。
        _rq_ok, _rq_probs, _rq_metrics, _rq_block = _rationale_quality(cfg, rationale)
        if not _rq_ok and _rq_block:
            print(f"⛔ 拒绝确认：选型理由未达**格式下限**（{len(_rq_probs)} 处）——\n"
                  + "\n".join(f"   · {p}" for p in _rq_probs)
                  + f"\n   判据源：config/harness.yaml#collapse.rationale_quality"
                    f"（min_chars={_rq_metrics['min_chars']}）\n"
                    f"   ⚠ 本判据只查格式下限，**不判断理由说得对不对**"
                    f"（语义质量归管家节点在确认门裁决）。",
                  file=sys.stderr)
            return 1
        # ── v3.18.0：确认必须带**用户裁决语义**（--decision）+ 确认人不得是执行方自己 ──
        # 缺陷（2026-10-25 从零诊断 G2 实测）：此前 `--actor` 默认 "team-lead"，
        #   即「主理人自己确认自己」在代码层畅通无阻，且无任何"用户已阅"字段
        #   ⇒ 事后无法区分「人确认」与「自确认」，规格「经用户确认」无处落地。
        # 对照：Loop B 的 `loop continue` 缺 `--decision` 即 exit 2（沉默不构成确认）——
        #   说明本包别处做得到「强制裁决」，坍缩这条此前没做。
        decision = (getattr(args, "decision", "") or "").strip()
        if not decision:
            print("⛔ 拒绝确认：缺少 `--decision`（用户裁决语义）。\n"
                  "   规格要求「坍缩结果须先输出并与我对齐、**经确认后生效**」——"
                  "沉默不构成确认（与 `loop continue --decision` 同一纪律）。\n"
                  "   → 用 `--decision <裁决>` 重新执行，例："
                  "`--decision \"用户已阅并确认该专家团配置\"`。",
                  file=sys.stderr)
            return 2
        actor = (getattr(args, "actor", "") or "").strip()
        if not actor:
            print("⛔ 拒绝确认：未指定确认人（`--actor` 为空）。\n"
                  "   → 请显式传 `--actor user`（或真实裁决人标识）。\n"
                  "   理由：确认人不可缺省，否则事后无法区分「人确认」与「自确认」。",
                  file=sys.stderr)
            return 2
        if actor == "team-lead":
            print("⛔ 拒绝确认：`--actor team-lead` 是执行方自己，不构成「用户确认」。\n"
                  "   → 请用 `--actor user`（或真实裁决人标识）重新执行。\n"
                  "   理由：确认人是执行方 ⇒ 事后无法区分「人确认」与「自确认」。",
                  file=sys.stderr)
            return 2
        # ── v3.18.0：该域有专家池但**尚未选人** → 不得确认 ──────────
        # 规格：「坍缩出**匹配的资深专家团队**」——确认的必须是**具体的人选配置**，
        #   而不是"确认了一个域"。未选人就确认 = 确认了一个空配置。
        _pool = obj.get("expert_panel") or []
        _sel = obj.get("selected_experts") or []
        if _pool and not _sel:
            ids = [e.get("id") for e in _pool if isinstance(e, dict) and e.get("id")]
            print("⛔ 拒绝确认：该域有专家面板但**尚未选人**（selected_experts 为空）。\n"
                  f"   可选专家 id：{ids}\n"
                  "   → 先按主题选人并重新落盘："
                  f"`route --level <L> --domain {dom.get('id')} --task-id {tid} "
                  f"--panel <id1,id2>`\n"
                  "   → 理由：确认的必须是**具体的人选配置**，"
                  "「确认了一个域但没定谁上场」等于没对齐。",
                  file=sys.stderr)
            return 1
        confirmed_status = c.get("confirmed_status") or "confirmed"
        obj["status"] = confirmed_status
        obj["effective"] = True
        obj["confirmed_at"] = now_iso()
        obj["confirmed_by"] = actor
        obj["confirmed_decision"] = decision
        obj["selection_rationale"] = rationale
        obj["selection_rationale_status"] = "filled"
        # v3.28.2 B2：把格式下限校验结果**落进产物**（口径可追溯：通过≠质量好）
        obj["selection_rationale_quality"] = dict(_rq_metrics, ok=bool(_rq_ok),
                                                  problems=list(_rq_probs))
        obj["role_persona_status"] = "effective"
        obj.setdefault("notes", []).append(
            f"已由 {obj['confirmed_by']} 于 {obj['confirmed_at']} 确认：域人格生效。")
        # ── v3.28.2 B3：结构完整性评估落盘（通过 ≠ 覆盖够深；语义质量机器不判）──
        _qe = _collapse_quality_eval(cfg, obj, dom)
        obj["quality_eval"] = _qe
        _qe_block = ((cfg.get("collapse") or {}).get("quality_eval") or {}).get(
            "block_on_structural_gap")
        if _qe["enabled"] and not _qe["ok"]:
            _bad = [c["id"] for c in _qe["checks"] if not c["ok"]]
            if bool(_qe_block):
                print(f"⛔ 拒绝确认：坍缩产物结构不完整（{_qe['score']}）：{_bad}\n"
                      f"   判据源 config/harness.yaml#collapse.quality_eval"
                      f"（block_on_structural_gap=true）\n"
                      f"   ⚠ 本判据只判结构完整性，不判语义质量。", file=sys.stderr)
                return 1
            print(f"⚠ 坍缩产物结构不完整（{_qe['score']}）：{_bad}——"
                  f"已落盘并**不阻断**（block_on_structural_gap=false）；"
                  f"请人工确认这些缺口是否可接受。", file=sys.stderr)
        _atomic_write_json(path, obj)
        # 镜像进 task_state.json（白名单键 collapse；不在白名单会被静默拒绝）
        # ⚠ 仅当状态文件**已存在**时才镜像：状态文件不存在说明本任务还没 `state init`，
        #   此时凭空造一个只含 collapse 的残状态文件，会让下游 `state validate` 判非法
        #   （缺 task_id / current_stage）——宁可只留产物（产物本身就是生效依据）。
        mirrored = False
        sp = state_path(w)
        if os.path.exists(sp):
            try:
                st = read_state(w, strict=True)
                if isinstance(st, dict):
                    st["collapse"] = {
                        "domain_id": obj.get("domain_id"),
                        "task_id": obj.get("task_id"),
                        "role_persona": obj.get("role_persona"),
                        "selection_rationale": obj.get("selection_rationale"),
                        "status": obj.get("status"),
                        "effective": True,
                        "confirmed_at": obj.get("confirmed_at"),
                        "artifact": path,
                    }
                    write_state(w, st)
                    mirrored = True
            except Exception as e:
                print(f"⚠ 未能镜像进 task_state.json（{e}）——坍缩产物本身已是生效依据。",
                      file=sys.stderr)
        else:
            print(f"ℹ 未发现 task_state.json（{sp}）——本次不镜像状态；"
                  f"坍缩产物本身即生效依据。", file=sys.stderr)
        print(json.dumps({
            "ok": True,
            "domain_id": obj.get("domain_id"),
            "status": obj.get("status"),
            "effective": True,
            "confirmed_at": obj.get("confirmed_at"),
            "artifact": path,
            "state_mirrored": mirrored,
            "gate1_freeze_item": obj.get("gate1_freeze_item"),
        }, ensure_ascii=False, indent=2))
        return 0
    return 2


# ─────────────────────── gate1 冻结清单校验 ───────────────────────
def _language_profile():
    """读 config/language-profile.yaml（PPT 交付语言唯一源）。

    读不到 → 回退**内置最小集**（zh-CN + 术语标注形态），并显式告警
    （不静默：静默回退等于"声明层≠执行层"的老毛病）。
    """
    p = os.path.join(PKG, "config", "language-profile.yaml")
    try:
        import yaml
        with open(p, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if isinstance(data, dict) and data:
            return data, ""
    except Exception as e:
        return ({"default_language": "zh-CN",
                 "terminology": {"format": "中文（English, Abbreviation）"}},
                f"语言规格读取失败（{e}）——已回退内置最小集")
    return ({"default_language": "zh-CN",
             "terminology": {"format": "中文（English, Abbreviation）"}},
            "语言规格为空——已回退内置最小集")


def _delivery_language_state(intake):
    """闸1 第 7 项：交付语言就绪度（维度 6）。

    判据（v3.19.0）：
      ① 语言规格文件可读（有 default_language）；
      ② 交付语言与受众语言**一致性**检查——受众 zh-CN 而交付 en 时报不一致。
         级别取 language-profile.yaml#consistency.mismatch_policy（默认 warn，
         即不阻断：允许给中国学生出英文课件）。
    返回 (ready, detail)。
    """
    spec, warn = _language_profile()
    if warn:
        return False, warn
    default_lang = str(spec.get("default_language") or "zh-CN")
    term = spec.get("terminology") or {}
    fmt = str(term.get("format") or "")
    if not fmt:
        return False, "语言规格缺 terminology.format（术语标注形态未定义）"

    # 受众语言：intake.audience.language（可缺省 → 不判不一致）
    aud = (intake or {}).get("audience") or {}
    aud_lang = ""
    if isinstance(aud, dict):
        aud_lang = str(aud.get("language") or "").strip()
    elif isinstance(aud, str):
        aud_lang = aud.strip()

    cons = spec.get("consistency") or {}
    policy = str(cons.get("mismatch_policy") or "warn")
    detail = f"默认交付语言 {default_lang}；术语标注形态「{fmt}」"
    if aud_lang and aud_lang.lower() != default_lang.lower():
        detail += f"；⚠ 受众语言为 {aud_lang}，与默认交付语言不一致（策略 {policy}）"
        if policy == "block":
            return False, detail
    return True, detail


def _knowledge_channel_state(w):
    """闸1 第 8 项：知识库路由就绪度（维度 10/13）。

    判据（v3.19.0 立；③ 于 v3.30.0 B2 经红道 R9 变更）：
      ① 外部工具配置可读；
      ② 若工作区有探针结果（task_state.json#tool_probe_results）⇒ 读它；
         无探针结果时**不做阻断**（探针是可选的开工前检查，不是闸1 必过项），
         只报"未探测"提示；
      ③ 探针结果里若存在 **scope_mismatch**（库属其他专业）⇒ **提醒并待用户确认后放行**
         （原语义为阻断，B2 变更缘由见函数体内注释；放行不得静默，
         交付物须标注跨库使用；用户沉默不构成确认）。
    返回 (ready, detail)。
    """
    p = os.path.join(PKG, "config", "external-tools.yaml")
    if not os.path.isfile(p):
        return False, f"外部工具配置缺失：{p}"
    probe = {}
    sp = state_path(w)   # HAR-F6：与 state_path(w) 唯一入口同源（不硬编码 .workbuddy）
    if os.path.isfile(sp):
        try:
            with open(sp, encoding="utf-8") as f:
                st = json.load(f)
            if isinstance(st, dict) and isinstance(st.get("tool_probe_results"), dict):
                probe = st["tool_probe_results"]
        except Exception as e:
            # v3.23.1 W4：task_state 解析失败 ≠ 「尚未探测」——半截文件须留痕，
            # 否则人会以为没跑过探测，而实际是状态文件损坏（后续写回也会失败）。
            # 判定不变（probe 空走「建议探测」分支，不阻断）。
            print(f"⚠ task_state.json 存在但解析失败（{e}）——"
                  f"探测结果按未取得处理；该文件可能已损坏，建议检查：{sp}", file=sys.stderr)
            probe = {}
    if not probe:
        return True, ("外部工具配置就位；**尚未探测**通道"
                      "（建议开工前跑 `preflight --probe-channels`）")
    mism = probe.get("scope_mismatches") or []
    if mism:
        names = "、".join(str(m.get("library_name") or m.get("library_id")) for m in mism)
        # v3.30.0 B2（红道 R9）：阻断语义 → 提醒+确认后放行。
        #   变更缘由：库属其他专业 ≠ 内容必然不可用（用户可能就是跨专业授课/培训档任务），
        #   一刀切阻断把「应当由用户裁决」的事揽给了脚本；但**放行不得静默**——
        #   就绪判定 = 「已提醒」即成立，放行后须在交付物显式标注跨库使用。
        #   用户沉默不构成确认；探针未跑时仍走「未探测」分支。
        return True, (f"⚠ 知识库属其他专业（{names}）——**已提醒，待用户确认后放行**；"
                      f"使用前须提醒用户更换/更新为其所在专业的库；"
                      f"用户显式确认放行后，交付物须标注「跨专业知识库使用」")
    unavailable = probe.get("unavailable_channels") or []
    if unavailable:
        return True, (f"外部通道探测：{len(unavailable)} 条不可用"
                      f"（{', '.join(unavailable)}）——须按降级路径处置并向用户声明")
    return True, "外部通道探测全部可用；知识库归属无冲突"


def _task_mode_state(cfg, intake):
    """闸1 第 10 项：任务模式与深度档（v3.30.0 B2 · 升级项①）。

    判据：intake.task_mode 已登记且取值 ∈ routing.mode_values。
    mode 是新维度不是新 stage（结构不变式）；与 L0-L3 复杂度正交。
    返回 (ready, detail)。
    """
    routing = cfg.get("routing", {}) or {}
    valid = list(routing.get("mode_values")
                 or ["generate", "check", "augment", "restructure-L1", "restructure-L2"])
    v = intake.get("task_mode")
    if v in (None, "", [], {}):
        return False, ("未登记任务模式——须向用户显式确认（generate/check/augment/"
                       "restructure-L1/restructure-L2 五取值）；"
                       "静默按 generate 跑 = 检查/重构任务走错流程通道")
    v = str(v).strip()
    if v not in valid:
        return False, f"task_mode={v!r} 不在合法取值域 {valid}"
    detail = f"已确认任务模式：{v}"
    if v == "restructure-L2":
        detail += "（教学级重构：须重过闸2 反向设计三件套 + 对接 pedagogical-rubric.md 判据）"
    elif v == "restructure-L1":
        detail += "（内容级重构：保留原结构，走 Loop B delta_gate）"
    elif v == "check":
        detail += "（纯诊断：只出审计报告不改稿）"
    return True, detail


def _insight_carrier_state(w, cfg, args=None):
    """闸1 第 9 项：洞察载体目标集已登记（v3.22.0 G3 · 第二轮独立诊断 P3）。

    病灶：sop-stages 闸1 写「目标集登记完成前不得 spawn 任何成员」（硬约束），
    但 gate1-check 不校验载体 ⇒ 跳过 insights init 直接 spawn 照样放行，
    「载体是唯一事实源」退化为文档自觉。
    判据：载体文件存在且 targets 非空（init 至少登记了一个 page/module 目标）。
    逃生口：--allow-no-carrier（纯诊断单不落载体时用；输出标注降级，非静默）。
    """
    if getattr(args, "allow_no_carrier", False):
        return (True, "已用 --allow-no-carrier 显式豁免（纯诊断单）——降级留痕，不阻断")
    c = _ic_cfg(cfg)
    run_dir, _carrier_path, _parts = _ic_paths(cfg, w, "")
    # 载体按 task 级存放在 .harness-runs/<task_id>/<carrier_rel> 下；
    # 闸1 校验**任一**任务级载体（闸1 时点往往还没定 task_id，须扫全部任务目录）。
    # ⚠ 首版实现误写成 dirname(dirname(carrier_path))——task_id="" 时 carrier_path
    #   落在 .harness-runs/default/ 下，两次 dirname 只到 default/，扫不到兄弟任务目录
    #   ⇒ init 过的载体永远查不到（假阴性，实测复现）。正确基准 = run_dir 的父目录。
    base = run_dir if os.path.basename(run_dir) == ".harness-runs" else os.path.dirname(run_dir)
    found = False
    if os.path.isdir(base):
        for t in sorted(os.listdir(base)):
            cp = os.path.join(base, t, c["carrier_rel"])
            if os.path.isfile(cp):
                try:
                    d = json.load(open(cp, encoding="utf-8"))
                    if isinstance(d, dict) and d.get("targets"):
                        found = True
                        n = len(d["targets"])
                        return (True, f"载体已登记（{t}：{n} 个目标）")
                except Exception:
                    continue
    return (False, "未发现已登记目标的洞察载体——先跑 `insights init --task-id <tid> "
                   "--target <id> --kind page|module`（或纯诊断单加 --allow-no-carrier 显式豁免）")


def _scan_collapse_dirs(dirs, collapse_state):
    """在给定的一批 _collapse/ 目录里找 confirmed+effective 的坍缩产物（r6 · M-02 抽出）。"""
    for sub in dirs:
        for fn in sorted(os.listdir(sub)):
            if not (fn.startswith("collapse_") and fn.endswith(".json")):
                continue
            fp = os.path.join(sub, fn)
            try:
                with open(fp, encoding="utf-8") as f:
                    o = json.load(f)
            except Exception:
                continue
            if o.get("status") == "confirmed" and o.get("effective") is True:
                sel = o.get("selected_experts") or []
                collapse_state.update({
                    "ready": True,
                    "detail": f"已确认（域 {o.get('domain_id')}，"
                              f"选中专家 {len(sel)} 位）",
                    "artifact": fp,
                })
                return


def _session_checks_state(w):
    """r27（MACRO-08）：读 capability_report.json 验收会话层实探回填（闸1 第 11 项）。

    语义（2026-12-31 用户裁定 A「结构化回填+验收门」）：
      · 报告不存在 ⇒ ready（不阻断——探针可能未跑或在别的 workspace 跑）；
      · pending（未回填）⇒ ready + detail 披露（时序弹性：实探最迟闸4 前完成）；
      · submitted 且有 fail ⇒ **阻断**（实探确认必需能力不可用，闸1 早拦）；
      · 报告损坏 ⇒ ready + 如实记解析失败（探针侧已 fail loud，落盘产物坏不把闸1 打死）。
    """
    p = os.path.join(w, ".workbuddy", "capability_report.json")
    if not os.path.exists(p):
        return True, "无能力报告（探针未跑或在他工作区跑）——不阻断"
    try:
        with open(p, encoding="utf-8") as f:
            rep = json.load(f)
    except Exception as e:
        return True, f"能力报告解析失败（{type(e).__name__}）——不阻断，建议重跑探针"
    status = rep.get("session_checks_status")
    if status == "submitted":
        fails = [c for c in (rep.get("session_checks") or [])
                 if isinstance(c, dict) and c.get("status") == "fail"]
        if fails:
            det = "；".join(
                f"{c.get('key')} fail（{c.get('detail') or '未给出细节'}）"
                for c in fails)
            return False, f"会话层实探失败：{det}——必需能力不可用，阻断"
        return True, "会话层实探已回填且全部通过"
    return True, "会话层实探未回填（pending）——按 adapter 降级纪律执行，不阻断"


def cmd_gate1_check(args):
    """闸1 冻结清单的**机器校验**（v3.18.0 新增）。

    缺陷（2026-10-25 从零诊断 G2 实测）：`config/harness.yaml#gate1_freeze`
    声明了 6 项必须由用户逐条确认的冻结项，但**全包无任何代码读它**——
    即"该确认的到底确认了没有"完全靠主理人自觉。
    本子命令把该清单变成可校验的判据：
      · audience / hours / template / scope / acceptance —— 取自 Loop B 的 intake；
      · collapsed_team_config —— 取自坍缩产物的确认态（须 confirmed 且 effective）。

    判据来源：config/harness.yaml#gate1_freeze（**唯一源**），本函数只执行不重定义。

    退出码：0=全部就绪可进闸2；1=有未就绪项（阻断）；2=用法错误。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    items = cfg.get("gate1_freeze") or []
    if not items:
        print("⚠ config/harness.yaml#gate1_freeze 为空——闸1 无冻结清单可校验", file=sys.stderr)
        return 2

    # ── 收集各冻结项的就绪状态 ────────────────────────────────────
    # intake 来源：优先 Loop B 状态文件（intake 字段），其次 task_state.json
    # HAR-F6：路径必须走唯一源（loop_contract.state_path / state_path(w)），
    #   不得在此硬编码 .workbuddy/loopB_state.json——否则改配置/重定向不生效。
    intake = {}
    lpath = _loop_state_path(w, "b")
    if os.path.isfile(lpath):
        try:
            with open(lpath, encoding="utf-8") as f:
                lb = json.load(f)
            if isinstance(lb, dict) and isinstance(lb.get("intake"), dict):
                intake = lb["intake"]
        except Exception:
            intake = {}
    if not intake:
        tpath = state_path(w)
        if os.path.isfile(tpath):
            try:
                with open(tpath, encoding="utf-8") as f:
                    ts = json.load(f)
                if isinstance(ts, dict) and isinstance(ts.get("intake"), dict):
                    intake = ts["intake"]
            except Exception:
                intake = {}

    def _intake_ready(key):
        v = intake.get(key)
        if v in (None, [], {}, ""):
            return False, "未登记"
        if isinstance(v, dict):
            st = str(v.get("status") or "")
            if st != "confirmed":
                return False, f"状态为 {st or '未标'}（须 confirmed）"
            return True, "已确认"
        return True, "已登记"

    # 模板：包内不预置具体模板（v3.18.0 G5）—— 查工作区模板登记册
    template_state = None
    reg_p = os.path.join(os.path.abspath(w), ".workbuddy", "templates", "template_registry.json")
    if os.path.isfile(reg_p):
        try:
            with open(reg_p, encoding="utf-8") as f:
                reg = json.load(f)
            n = len(reg.get("templates") or [])
            template_state = {"ready": n > 0, "detail": f"工作区模板登记册 {n} 份"}
        except Exception as e:
            template_state = {"ready": False, "detail": f"模板登记册解析失败：{e}"}
    else:
        template_state = {"ready": False,
                          "detail": "无工作区模板登记册（<workspace>/.workbuddy/templates/"
                                    "template_registry.json）——包内不预置任何模板文件，"
                                    "请用 template_migrate.py register 登记后再进闸2"}

    # 坍缩确认态
    # r6 · M-02：--task-id 指定 ⇒ 只认该任务的坍缩产物（多任务工作区里，
    #   别的任务的确认不得替本任务放行闸1——串批假绿）。未指定 ⇒ 保持既有
    #   全扫（向后兼容），但 detail 明示「未按 task_id 过滤」，不得静默。
    _tid = str(getattr(args, "task_id", "") or "").strip()
    collapse_state = {"ready": False, "detail": "未找到坍缩产物（先 route --domain ...）"}
    if _tid:
        cdir = os.path.join(os.path.abspath(w), ".harness-runs", _tid, "_collapse")
        if os.path.isdir(cdir):
            _scan_collapse_dirs([cdir], collapse_state)
        else:
            collapse_state = {"ready": False,
                              "detail": f"任务 {_tid} 无坍缩产物"
                                        f"（.harness-runs/{_tid}/_collapse/ 不存在）"}
    else:
        cdir = os.path.join(os.path.abspath(w), ".harness-runs")
        if os.path.isdir(cdir):
            subs = [os.path.join(cdir, tid, "_collapse")
                    for tid in sorted(os.listdir(cdir))
                    if os.path.isdir(os.path.join(cdir, tid, "_collapse"))]
            _scan_collapse_dirs(subs, collapse_state)
            if collapse_state.get("ready"):
                collapse_state["detail"] += ("（⚠ 未按 task_id 过滤——多任务工作区"
                                             "可能串批，建议 gate1-check --task-id <id>）")

    checks = {
        "audience": _intake_ready("audience"),
        "hours": _intake_ready("periods"),
        "scope": _intake_ready("scope"),
        "acceptance": _intake_ready("acceptance"),
        "template": (template_state["ready"], template_state["detail"]),
        "collapsed_team_config": (collapse_state["ready"], collapse_state["detail"]),
        # ── v3.19.0 新增第 7 项：交付语言（维度 6）────────────────
        "delivery_language": _delivery_language_state(intake),
        # ── v3.19.0 新增第 8 项：知识库路由就绪度（维度 10/13）────
        "knowledge_channel": _knowledge_channel_state(w),
        # ── v3.22.0 G3 新增第 9 项：洞察载体目标集（第二轮独立诊断 P3）────
        "insight_carrier_targets": _insight_carrier_state(w, cfg, args),
        # ── v3.30.0 B2 新增第 10 项：任务模式与深度档（升级项①）──
        "task_mode": _task_mode_state(cfg, intake),
        # ── r27（MACRO-08）新增第 11 项：会话层实探回填验收 ──
        "session_checks": _session_checks_state(w),
    }

    rows, not_ready = [], []
    for it in items:
        iid = str(it.get("id") or "")
        label = str(it.get("label") or iid)
        required = bool(it.get("required", True))
        ok, detail = checks.get(iid, (False, "无校验实现（判据缺失）"))
        rows.append({"id": iid, "label": label, "required": required,
                     "ready": ok, "detail": detail})
        if required and not ok:
            not_ready.append(iid)

    out = {
        "ok": not not_ready,
        "total": len(rows),
        "not_ready": not_ready,
        "items": rows,
    }
    if getattr(args, "json", False):
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            flag = "✓" if r["ready"] else ("⚠" if not r["required"] else "✗")
            req = "" if r["required"] else "（非必填）"
            print(f"  {flag} {r['label']}{req}：{r['detail']}")
        if not_ready:
            print(f"\n⛔ 闸1 未就绪 {len(not_ready)}/{len(rows)} 项：{not_ready}")
            print("   → 未就绪项须补齐并经用户确认后方可进入闸2（闸1 是 user_confirm 门）。")
        else:
            print(f"\n✅ 闸1 全部就绪（{len(rows)}/{len(rows)}）——可进入闸2。")
    return 0 if not not_ready else 1


# ─────────────────────────── state ───────────────────────────
def cmd_state(args):
    cfg, _ = load_cfg()
    w = wkspace(args)
    allowed = cfg.get("context", {}).get("state_allowed_keys") or []
    stages = cfg.get("stages", {})

    if args.action == "init":
        # v3.17.0：原状态文件损坏时**先保留证据再重建**（不静默覆盖）
        sp = state_path(w)
        if os.path.exists(sp):
            try:
                with open(sp, encoding="utf-8") as f:
                    json.load(f)
            except Exception as e:
                bak = sp + ".corrupt"
                try:
                    # ⚠ v3.31.2（D5）：走真相判定版（宿主 broker 会拦 rename）
                    _replace_with_truth_check(sp, bak)
                except Exception as e2:
                    print(f"❌ 原 task_state.json 损坏（{e}）且无法备份（{e2}）：{sp}"
                          f"——拒绝重建（不覆盖损坏文件）", file=sys.stderr)
                    return 1
                print(f"⚠ 原 task_state.json 损坏（{e}），已保留为 {bak} 后重建"
                      f"（请人工核查其内容）", file=sys.stderr)
        st = {"task_id": args.task_id or f"t{int(time.time())}", "workflow": args.workflow or "WF-1",
              "current_stage": args.stage if args.stage is not None else 0,
              "stage_history": [], "user_confirmations_pending": [],
              "tool_probe_results": {}, "budget": {}, "next_action": "", "compaction": {}}
        try:
            write_state(w, st, reset_ledger=True)
        except (_TaskIdConflict, _StateCorrupt) as e:
            print(f"⛔ 拒绝写入：{e}", file=sys.stderr)
            return 1
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0

    # v3.17.0：非 init 动作一律**严格读**——损坏状态不得被读成"空状态"（那是静默重置）
    try:
        st = read_state(w, strict=True)
    except _StateCorrupt as e:
        print(f"⛔ 拒绝操作：{e}\n"
              f"   损坏文件已原样保留（**不覆盖、不重建**）——请人工修复，"
              f"或确认作废后删除再 `state init` 重建。", file=sys.stderr)
        return 1
    if args.action == "get":
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0
    if args.action == "validate":
        errs = []
        cs = st.get("current_stage")
        # v3.3.0：双轨期 0-4 合法（4 闸→5 闸），旧任务 0-3 仍合法；只拒绝 5+ 整数
        if not isinstance(cs, int) or cs < 0 or cs > 4:
            errs.append(f"current_stage 非法：{cs!r}（v3.3.0 双轨期 0-4 整数，不接受 M5A2 之类的便签值）")
        if allowed:
            extra = [k for k in st if k not in allowed]
            if extra:
                errs.append(f"存在白名单外的键（状态文件膨胀源头）：{extra}")
        try:
            sz = os.path.getsize(state_path(w))
            if sz > int(cfg["context"].get("state_max_bytes", 32768)):
                errs.append(f"状态文件 {sz} bytes 超过上限，必须 compaction")
        except OSError:
            pass
        print(json.dumps({"ok": not errs, "errors": errs}, ensure_ascii=False, indent=2))
        return 0 if not errs else 1
    if args.action == "set":
        # v3.17.0：读-改-写整段在锁内（避免并发写丢更新），写前做 task_id 比对
        with _StateLock(w, None, path=state_path(w) + ".lock"):
            try:
                st = read_state(w, strict=True)
            except _StateCorrupt as e:
                print(f"⛔ 拒绝写入：{e}\n"
                      f"   损坏文件已原样保留（**不覆盖、不重建**）——请人工修复。",
                      file=sys.stderr)
                return 1
            if args.stage is not None:
                # v3.3.0：双轨期 0-4 合法
                if not isinstance(args.stage, int) or args.stage < 0 or args.stage > 4:
                    print(f"拒绝写入：阶段必须是 0-4 整数（v3.3.0 双轨期），收到 {args.stage!r}", file=sys.stderr)
                    return 1
                st["current_stage"] = args.stage
                st.setdefault("stage_history", []).append(
                    {"stage": args.stage, "status": "entered", "ts": now_iso(), "summary": args.detail or ""})
            if args.key:
                if allowed and args.key not in allowed:
                    print(f"拒绝写入：{args.key} 不在 state_allowed_keys 白名单内", file=sys.stderr)
                    return 1
                try:
                    st[args.key] = json.loads(args.value)
                except Exception as e:
                    # v3.17.0：**不再静默存字符串**。旧实现在 JSON 解析失败时
                    # `st[key] = args.value`，于是 quality_history 变成字符串，
                    # 下游 isinstance(h, dict) 过滤掉 → 收敛判据 streak 恒 0（静默失效）。
                    print(f"拒绝写入：--value 不是合法 JSON（{e}）：{args.value!r}\n"
                          f"   用法：--value 的内容必须是合法 JSON。\n"
                          f"     字符串 → 显式加引号：--value '\"abc\"'（例：--value '\"gate2_spawn\"'）\n"
                          f"     数字   → --value '3'\n"
                          f"     数组   → --value '[1,2]'\n"
                          f"     对象   → --value '{{\"k\":1}}'\n"
                          f"   不做隐式字符串回落（静默存字符串会让 quality_history 之类结构化键"
                          f"变成字符串 → 下游按 dict 过滤掉 → 判据静默失效）。", file=sys.stderr)
                    return 2
            try:
                write_state(w, st, locked=True, expect_task_id=getattr(args, "task_id", "") or None)
            except _TaskIdConflict as e:
                print(f"⛔ 拒绝写入：{e}", file=sys.stderr)
                return 1
            except _StateCorrupt as e:
                print(f"⛔ 拒绝写入：{e}\n"
                      f"   损坏文件已原样保留（**不覆盖、不重建**）。", file=sys.stderr)
                return 1
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0
    if args.action == "compact":
        # v3.18.0 G6：把 `state validate` 报的那句「必须 compaction」变成**可执行的命令**。
        # 此前全包无任何 compaction 实现（grep compact 在 scripts/ 下只有 init 置 {} 与报错文案），
        #   超限后只能人工手改状态文件——而手改会绕过 task_id 台账比对、并可能写坏 JSON。
        # 压缩是**有损**操作，故必须留下账本：compaction 键记录压前字节/压后字节/丢了什么。
        with _StateLock(w, None, path=state_path(w) + ".lock"):
            try:
                st = read_state(w, strict=True)
            except _StateCorrupt as e:
                print(f"⛔ 拒绝压缩：{e}\n"
                      f"   损坏文件已原样保留（**不覆盖、不重建**）——请人工修复。",
                      file=sys.stderr)
                return 1
            if not st:
                print(f"⛔ 无状态文件可压缩：{state_path(w)}\n"
                      f"   → 先跑 `state init` 建状态，再执行 `state compact`。",
                      file=sys.stderr)
                return 1
            try:
                before = os.path.getsize(state_path(w))
            except OSError:
                before = 0
            new_st, meta = _compact_state(st, cfg)
            meta["bytes_before"] = before
            # 压后字节数必须反映**最终落盘文件**的大小，而落盘内容里含 meta 本身
            #   → 存在自指。这里用与 _atomic_write_json 完全一致的序列化方式
            #     （json.dumps(..., ensure_ascii=False, indent=2)）迭代收敛：
            #     按当前 meta 估一次 → 把估值写回 meta → 再估，直至稳定（至多 5 轮）。
            for _ in range(5):
                est = len(json.dumps(new_st, ensure_ascii=False, indent=2).encode("utf-8"))
                if est == meta.get("bytes_after"):
                    break
                meta["bytes_after"] = est
            # 原子写（复用 write_state：同目录临时文件 → fsync → os.replace）
            try:
                write_state(w, new_st, locked=True,
                            expect_task_id=getattr(args, "task_id", "") or None)
            except (_TaskIdConflict, _StateCorrupt) as e:
                print(f"⛔ 拒绝压缩写入：{e}\n"
                      f"   原状态文件已原样保留（**未改动**）。", file=sys.stderr)
                return 1
            try:
                after = os.path.getsize(state_path(w))
            except OSError:
                after = 0
            meta["bytes_after"] = after
            _trace(w, cfg, "compaction", "main",
                   {"task_id": new_st.get("task_id"),
                    "bytes_before": before, "bytes_after": after,
                    "dropped_count": sum(d.get("dropped_count", 0) for d in meta["dropped"]),
                    "dropped_keys": [d.get("key") for d in meta["dropped"]]})
            print(json.dumps({
                "ok": True,
                "bytes_before": before,
                "bytes_after": after,
                "saved_bytes": before - after,
                "max_bytes": int((cfg.get("context") or {}).get("state_max_bytes", 32768)),
                "within_limit": after <= int((cfg.get("context") or {}).get("state_max_bytes", 32768)),
                "kept": sorted(new_st.keys()),
                "must_keep": list(COMPACT_MUST_KEEP),
                "dropped": meta["dropped"],
                "dropped_count": sum(d.get("dropped_count", 0) for d in meta["dropped"]),
                "state_path": state_path(w),
            }, ensure_ascii=False, indent=2))
            return 0
    return 2


# ─────────────────────── 状态压缩（compaction）───────────────────────
# 缺陷（v3.18.0 G6 实测）：`cmd_state validate` 会报「状态文件 N bytes 超过上限，
#   必须 compaction」，但**全包没有任何 compaction 实现**——超限后只能人工手改状态文件，
#   而手改会绕过 task_id 台账比对（v3.17.0 建的并发防护）并可能写坏 JSON。
#   本段把"必须 compaction"这句报错变成**可执行的命令**。

# 必保最小集：压缩时**绝不丢弃**的键（依据 references/sop-stages.md「Compaction 最小集策略」：
#   ① task_id + workflow ② current_stage + next_action ③ 关键决策摘要 ④ 文件路径清单）。
#   tool_probe_results / budget 同属"跨会话必须知道的事实"，一并必保。
COMPACT_MUST_KEEP = ["task_id", "workflow", "current_stage", "next_action",
                     "budget", "tool_probe_results"]

# 可选白名单键：压缩后**仍超上限**时才丢弃，按此顺序（先丢可再生的）。
#   quality_history 是 loopB_state.json 的**镜像**，真源在 Loop B 侧 → 先丢它；
#   collapse 是域坍缩产物镜像、体量小 → 最后丢。
COMPACT_DROP_ORDER = ["quality_history", "collapse"]


def _compact_confirmations_pending(items):
    """只保留**未决**的确认项；已确认的从历史里剥离。

    判定：条目是 dict 且 status 属于已确认集合（confirmed/done/resolved/approved/accepted）
    → 视为已决，剥离。非 dict（字符串等）**一律保留**——无法判定时保留是安全方向
    （误丢一个待确认项 = 丢掉用户没拍板的事，比多留一条严重）。
    """
    done_status = {"confirmed", "done", "resolved", "approved", "accepted"}
    kept = []
    for it in items or []:
        if isinstance(it, dict):
            s = str(it.get("status") or it.get("state") or "").strip().lower()
            if s in done_status:
                continue
        kept.append(it)
    return kept


def _compact_stage_history(hist, keep_n):
    """只保留最近 keep_n 条 stage_history（列表尾部 = 最新）。

    返回 (保留后的列表, 被丢弃的条数)。
    """
    h = list(hist or [])
    if not isinstance(keep_n, int) or keep_n < 0 or len(h) <= keep_n:
        return h, 0
    return h[-keep_n:], len(h) - keep_n


def _compact_state(st, cfg):
    """把膨胀的状态文件裁剪回「必保最小集 + 最近 N 条历史 + 未决确认项」。

    策略（每条都有出处，不靠"感觉"裁剪）：
      ① 必保最小集（COMPACT_MUST_KEEP）——一个字节都不丢；
      ② stage_history —— 只留最近 N 条（N = config/harness.yaml#context.state_history_keep，
         默认 10）：它是状态文件**唯一无上限增长**的键（每次 `state set --stage` 追加一条），
         也是历史上撑爆状态文件的元凶；
      ③ user_confirmations_pending —— 只留未决项：已确认的确认项留在历史里没价值，
         却让每次冷启动都要重读一遍；
      ④ 其余**白名单内**的键（quality_history / collapse）默认保留；
         只有在 ①②③ 做完**仍超上限**时，才按 COMPACT_DROP_ORDER 依次丢弃
         （丢弃动作全部记进 compaction.dropped，不静默）；
      ⑤ 白名单**外**的键——按既有「拒绝写入」逻辑处理：压缩不写它们
         （`state set` 的白名单检查不因此放宽；压缩不是绕过白名单的后门）。

    返回 (新状态, 压缩元信息)。
    """
    ctx = (cfg or {}).get("context") or {}
    allowed = list(ctx.get("state_allowed_keys") or [])
    try:
        keep_n = int(ctx.get("state_history_keep", 10))
    except (TypeError, ValueError):
        keep_n = 10
    max_bytes = int(ctx.get("state_max_bytes", 32768))

    st = st if isinstance(st, dict) else {}
    dropped = []

    # ④ 白名单外的键：压缩不写（记录下来，让操作者知道有东西被拒了）
    #    ⚠ allowed 为空（配置缺失）时**不做任何判定**——宁可全留也不误删。
    unknown = [k for k in st if allowed and k not in allowed]
    for k in unknown:
        dropped.append({"key": k, "dropped_count": 1,
                        "reason": "白名单外的键——压缩不写（`state set` 的白名单检查不放宽）"})

    new = {}
    # ① 必保最小集（逐个保留原值；缺失就缺，不伪造）
    for k in COMPACT_MUST_KEEP:
        if k in st:
            new[k] = st[k]
    # ② stage_history：只留最近 N 条
    hist, n_hist = _compact_stage_history(st.get("stage_history"), keep_n)
    if "stage_history" in st or hist:
        new["stage_history"] = hist
    if n_hist:
        dropped.append({"key": "stage_history", "dropped_count": n_hist,
                        "reason": f"只保留最近 {keep_n} 条（其余是历史噪声）"})
    # ③ user_confirmations_pending：只留未决项
    if "user_confirmations_pending" in st:
        orig = st.get("user_confirmations_pending") or []
        pend = _compact_confirmations_pending(orig)
        new["user_confirmations_pending"] = pend
        if len(pend) != len(orig):
            dropped.append({"key": "user_confirmations_pending",
                            "dropped_count": len(orig) - len(pend),
                            "reason": "已确认的确认项从历史里剥离（只留未决项）"})
    # ④ 其余白名单内的键：默认保留（allowed 为空 ⇒ 原样保留全部其余键）
    if allowed:
        for k in allowed:
            if k in st and k not in new and k != "compaction":
                new[k] = st[k]
    else:
        for k, v in st.items():
            if k not in new and k != "compaction":
                new[k] = v

    # 压缩元信息（compaction 键本身必保——它是"压过没有/丢了什么"的账本）
    def _size_of(obj):
        return len(json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8"))

    # ①②③ 做完仍超上限 → 按 COMPACT_DROP_ORDER 依次丢弃可选键
    guard = 0
    while _size_of(new) > max_bytes and guard < len(COMPACT_DROP_ORDER):
        guard += 1
        key = COMPACT_DROP_ORDER[guard - 1]
        if key not in new:
            continue
        val = new.pop(key)
        dropped.append({"key": key,
                        "dropped_count": len(val) if isinstance(val, (list, dict)) else 1,
                        "reason": f"压缩后仍超 {max_bytes} bytes 上限，按优先级丢弃该可选键"})
    new["compaction"] = {
        "must_keep": list(COMPACT_MUST_KEEP),
        "dropped": dropped,
        "bytes_before": None,     # 由调用方填（需要磁盘上的原始大小）
        "bytes_after": None,
        "compacted_at": now_iso(),
        "state_history_keep": keep_n,
        "max_bytes": max_bytes,
    }
    return new, new["compaction"]


# ─────────────────────────── budget ───────────────────────────
def cmd_budget(args):
    """任务级预算计数：超限即阻断（纪律变计数）。

    v3.12.0：补齐 6 项此前「配了但从不读取」的死配置。
    根因：limit_map 只映射 spawn/react/rework 三项，而 harness.yaml#budgets 里
    还有 6 项（max_spawn_attempts_per_member / max_react_rounds_per_gap /
    max_stage_minutes / max_artifact_bytes / three_source_sample_rate /
    three_source_pass_threshold）只在 _FALLBACK 兜底字典里出现，代码从不读——
    配置写了、文档也引用了（如 sop-stages.md 引用 max_stage_minutes），
    但**没有任何执行者**，等于"看起来有护栏、实际不设防"。
    v3.17.0：后两项（three_source_*）已从 harness.yaml 删除——它们与
    domain_config.yaml#three_source_check 重复声明，而 verify_deck.py 只读后者，
    改 harness.yaml 静默无效。现 three_source_sample / three_source_pass 两个 kind
    改读 domain_config.yaml（见 threshold_map 的第三项"配置源"），
    并在输出里明示 config_source 与真实执行者。

    修法分两类，不混为一谈：
      ① 计数型（可由 harness 自己判断用没用超）→ 补进 limit_map，可 --kind check/spend
      ② 阈值型（含义属于其它脚本的判定规则，harness 不该替它执行）
        → 注册到 THRESHOLD_BUDGETS，供 `budget --kind xxx` 查询"当前配置值是什么"，
          并在输出里标明"阈值型：由 <哪个脚本> 执行，harness 只查不做"。
    两类都不再"静默失效"：要么能查，要么明确说明谁执行。
    """
    cfg, _ = load_cfg()
    b = cfg.get("budgets", {})
    limit_map = {"spawn": "max_member_spawns", "react": "max_react_rounds_total",
                 "rework": "max_rework_rounds_per_stage"}
    # v3.12.0：阈值型预算——harness 不代执行，只做「配置查得到 + 标明执行者」
    # v3.17.0：三元组第三项是**配置源**：
    #   "budgets"            → 读 config/harness.yaml#budgets.<key>
    #   "domain_three_source"→ 读 config/domain_config.yaml#three_source_check.<key>
    # 背景：three_source_* 曾在 harness.yaml 与 domain_config.yaml 两处同值声明，
    #   而 verify_deck.py 只读后者 → 改 harness.yaml 静默无效。现 harness.yaml 已删这两键，
    #   executed_by 也更正为真实执行者（verify_deck.py#_load_three_source_thresholds）。
    threshold_map = {
        "attempts": ("max_spawn_attempts_per_member",
                     "spawn-protocol.md#工具/通道不可用回退（主理人判定，不自动计数）",
                     "budgets"),
        "react_gap": ("max_react_rounds_per_gap",
                      "dvm-content-expert.md#联网检索循环（成员自评，harness 不代判）",
                      "budgets"),
        "stage_minutes": ("max_stage_minutes",
                          "sop-stages.md#超时降级（trace 侧可比对，非阻断）",
                          "budgets"),
        "artifact_bytes": ("max_artifact_bytes",
                           "harness-engine.md#产物压缩策略（成员侧自律）",
                           "budgets"),
        "three_source_sample": ("sample_rate",
                                "verify_deck.py#_load_three_source_thresholds()（three_source_check() "
                                "按 sample_rate 抽检）",
                                "domain_three_source"),
        "three_source_pass": ("pass_threshold",
                              "verify_deck.py#_load_three_source_thresholds()（three_source_check() "
                              "按 pass_threshold 判定达标）",
                              "domain_three_source"),
    }

    def _threshold_value(key, source):
        """按配置源取阈值：domain_three_source 走 domain_config.yaml，其余走 budgets。"""
        if source == "domain_three_source":
            return _load_three_source_thresholds().get(key)
        return b.get(key)

    def _threshold_source(key, source):
        if source == "domain_three_source":
            return f"config/domain_config.yaml#three_source_check.{key}"
        return f"config/harness.yaml#budgets.{key}"

    all_kinds = set(limit_map) | set(threshold_map)
    w = wkspace(args)
    st = read_state(w)
    bud = st.setdefault("budget", {})

    if args.action == "reset":
        st["budget"] = {}
        write_state(w, st)
        print(json.dumps(st["budget"], ensure_ascii=False))
        return 0

    if args.action == "check":
        # v3.4.0 R2 修：kind 缺省时不再返回"used=0 limit=0 exceeded=true"的矛盾状态
        if not args.kind:
            print(json.dumps({
                "kind": None, "used": 0, "limit": 0, "exceeded": False, "remaining": 0,
                "counter_kinds": sorted(limit_map),
                "threshold_kinds": sorted(threshold_map),
                "hint": "指定 --kind <见 counter_kinds|threshold_kinds>；"
                        "不带 --list 可列全部配置值",
            }, ensure_ascii=False))
            return 2  # 用法错误，提示重跑
        # 阈值型：查得到值，但不做 spent/exceeded 判定（执行者是别的脚本）
        if args.kind in threshold_map:
            key, owner, source = threshold_map[args.kind]
            val = _threshold_value(key, source)
            print(json.dumps({
                "kind": args.kind, "type": "threshold", "config_key": key,
                "config_source": _threshold_source(key, source),
                "value": val, "executed_by": owner,
                "note": ("阈值型预算：harness 只查配置，不计数不阻断——由执行者判定。"
                         "配成 0/null 即该护栏实际不存在，勿当已有。"
                         + ("配置源=domain_config.yaml#three_source_check.%s；"
                            "harness.yaml 不再提供此键（v3.17.0 已删 three_source_* 重复声明）。"
                            % key if source == "domain_three_source" else "")),
            }, ensure_ascii=False))
            if val in (None, 0):
                return 1      # 没配值 = 护栏缺失，如实暴露而非静默通过
            return 0
        used = bud.get(args.kind, 0)
        lim = int(b.get(limit_map.get(args.kind, ""), 0))
        print(json.dumps({"kind": args.kind, "used": used, "limit": lim,
                          "exceeded": used >= lim, "remaining": max(lim - used, 0)},
                         ensure_ascii=False))
        return 0 if used < lim else 1

    if args.action == "list":
        out = {"counter": {}, "threshold": {}}
        for k, key in sorted(limit_map.items()):
            out["counter"][k] = {"config_key": key, "limit": b.get(key),
                                 "used": bud.get(k, 0)}
        for k, (key, owner, source) in sorted(threshold_map.items()):
            out["threshold"][k] = {"config_key": key,
                                   "config_source": _threshold_source(key, source),
                                   "value": _threshold_value(key, source),
                                   "executed_by": owner}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        missing = [v["config_key"] for v in list(out["counter"].values())
                   + list(out["threshold"].values()) if v.get("limit") is None
                   and v.get("value") is None]
        if missing:
            print(f"⚠ {len(missing)} 项预算未配置：{missing}", file=sys.stderr)
            return 1
        return 0

    if args.action == "spend":
        if args.kind not in limit_map:
            print(f"用法错误：--kind {args.kind!r} 不是计数型预算；"
                  f"计数型为 {sorted(limit_map)}（阈值型不可 spend）", file=sys.stderr)
            return 2
        lim = int(b.get(limit_map.get(args.kind, ""), 0))
        used = bud.get(args.kind, 0)
        if used + args.n > lim:
            print(f"⛔ 预算阻断：{args.kind} 已用 {used}/{lim}，本次申请 {args.n}。"
                  f"按 harness.yaml 处置（上报主理人 / 走降级），不得硬冲。", file=sys.stderr)
            _trace(w, cfg, "budget_exceeded", args.actor or "main",
                   {"kind": args.kind, "used": used, "limit": lim, "n": args.n})
            return 1
        bud[args.kind] = used + args.n
        write_state(w, st)
        print(json.dumps(bud, ensure_ascii=False))
        return 0
    return 2


# ─────────────────────────── trace ───────────────────────────
class TraceTaskIdMissing(RuntimeError):
    """trace 事件缺归因键（task_id）——fail-closed 拒绝落账。

    ⚠ v3.28.9（C1-c / R10）：独立成类（**不用裸 RuntimeError**）——
      调用方要能**只**捕获这一类 ⇒ 其它运行期异常仍走 `run_command`
      的 error 事件出口（**不受本闸影响**）。

    ⚠ 冒泡要求：本异常必须从 `run_command` 的 `except BaseException`
      里**排除**并继续上抛 ⇒ 否则它会被转写成一条 `error` 事件
      ⇒ 而 `error` 若也在拒写名单里 ⇒ `_trace_error` → `_trace` 拒写
      → raise → 再被捕获 ⇒ **无限递归**。
    """


# ⚠ v3.28.9（C1-c / R10）：trace 归因键 fail-closed 名单的读取器。
#   **唯一源** = config/harness.yaml#observability.trace_task_id_required。
_TRACE_TASK_ID_REQUIRED_CACHE = None


def _trace_task_id_required(cfg):
    """取「必须带 task_id 的事件名」集合（**唯一源** = yaml#observability.trace_task_id_required）。

    ⚠ **缓存**：`_trace` 是高频写路径 ⇒ 每次都读 yaml 会造成不必要的 I/O。
    ⚠ **缓存安全性**：cfg 由每次 `load_cfg()` 读出 ⇒ 同一进程内 cfg 恒定
      ⇒ 缓存安全。**测试若要改 yaml ⇒ 须显式清缓存**
      （`_TRACE_TASK_ID_REQUIRED_CACHE = None`）——本包测试惯例。
    ⚠ **键名必须逐字引用** `trace_task_id_required` ⇒ 免检区登记表的
      `leaf_weak` 判据（末段键名在代码中 0 出现 ⇒ 弱证据）才不会把它
      算成 `leaf_weak` ⇒ **机算字段失配面最小**。
    """
    global _TRACE_TASK_ID_REQUIRED_CACHE
    if _TRACE_TASK_ID_REQUIRED_CACHE is None:
        lst = ((cfg.get("observability") or {}).get("trace_task_id_required") or [])
        _TRACE_TASK_ID_REQUIRED_CACHE = frozenset(str(x) for x in lst)
    return _TRACE_TASK_ID_REQUIRED_CACHE


# ⚠ v3.28.9（C1-c / R10）：**无归因**的 task_id 形态全集。
#   ⚠ `"adhoc"` 也在内 —— `_resolve_task_id()` 的第三级回落值就是它
#     （`--task-id` > task_state.json#task_id > "adhoc"）。
#     它**非空** ⇒ 不列它就不会被拒写，但会**归因成假任务**
#     ⇒ 那正是「把无归因伪装成有归因」⇒ 必须判为无效。
_TRACE_TASK_ID_INVALID = ("", "None", "null", "adhoc")


def _trace(w, cfg, event, actor, detail, channel="auto"):
    """写一条 trace 事件。

    ⚠ `channel` 参数（v3.28.9 / C1-c R10 · 第二版设计）：
      · `"auto"`（默认）= **程序自动产出** ⇒ 受 `trace_task_id_required` 闸约束
      · `"manual"`      = **人工补录**（`trace log` 子命令）⇒ **豁免**该闸
      （理由见下方「通道维度」注释）

    ── C1（R10）fail-closed 闸 ──────────────────────────────────────
    病灶（实测）：包内 trace 934 条里 `detail.task_id` **690 条空/缺**
      （team_create 687 空串 + reflow 208 / batch_* 25 键缺失 …）
      ⇒ `references/intelligence-metrics.md` 的 M1「GATE 停等次数 / 任务数」
        **分母根本不存在**；M2「首过任务数 / 总任务数」同理
      ⇒ 指标口径完备、采集管道断裂（R13 / C7 的硬前置）。

    ⚠ **不是一刀切**（本闸的设计前提，缺了它会打死 Loop A 整环）：
      · Loop B（课件环）事件：task_id 是**真实归因键** ⇒ 缺失即**拒写**。
      · Loop A（工程环）事件：task_id **本就不存在**，归因键是**批次 id**
        ⇒ 只要求 batch 字段非空，不要求 task_id ⇒ **不在名单内**。
      ⇒ 判据源 = `config/harness.yaml#observability.trace_task_id_required`
        （**声明哪些事件必须带 task_id**），yaml 为唯一源。

    ⚠ **只对新写入生效**：本闸**只拦"写进去"**，
      **不修改、不删除、不重写任何历史记录** ⇒ 历史 690 条仍可读、可统计
      （作为「归因缺失」的基线证据保留），不会被静默抹掉。

    ⚠ **必须 raise 而非 return None**：
      `return None` ⇒ 调用方拿 `rec` 继续用 ⇒ 下游读到 None 二次出错；
      `sys.exit(1)` ⇒ 会被 `run_command` 当运行错误捕获 ⇒ 又写一条 error
      ⇒ 而 error 若在名单里 ⇒ **无限递归**。

    ── 通道维度（v3.28.9 实测修正，**第二版设计**）────────────────────
    ⚠ **首版设计只按事件名判 ⇒ 拦错了对象**（实测：`test_harness` 2 个用例红）：
      名单里的事件名（spawn / stage_exit …）有两个**产出通道**：
        · `auto`   = **程序自动产出**（cmd_spawn / cmd_stage / cmd_sediment …）
                    ⇒ 归因键缺失是**采集管道断裂** ⇒ 该拒写。
        · `manual` = **人工补录**（`harness.py trace log --event …`）
                    ⇒ 责任人是**主理人本人**（他在补录历史事实）
                    ⇒ 闸不该拦他 ⇒ 豁免。
      首版无通道维度 ⇒ `trace log --event spawn`（不带 task_id）被拒写
      ⇒ 「trace 落盘并可按事件汇总」用例红；`stage --action exit`（孤儿告警路径，
      契约要求 rc=0 + 警告）同样被拒写 ⇒ 「stage 边界」用例红。
      ⇒ **修根因**：加 `channel` 参数，`manual` 通道豁免归因键闸。
    """
    detail = detail if isinstance(detail, dict) else {}
    # ⚠ 通道豁免：`manual` = 人工补录（主理人补录历史事实）⇒ 不受归因键闸约束。
    #   `auto`（默认）= 程序自动产出 ⇒ 受闸约束。
    if channel != "manual" and event in _trace_task_id_required(cfg):
        _tid = detail.get("task_id")
        # ⚠ 三类「无归因」形态都要挡：
        #   ① 键缺失（None） ② 空串 / "None" / "null"（上游 str(None) 落盘
        #      ⇒ 聚合去重时会算出一个叫 "None" 的**假任务**）
        #   ③ "adhoc"（`_resolve_task_id` 的回落哨兵 ⇒ 同样是无归因）
        _bad = (_tid is None
                or (isinstance(_tid, str)
                    and _tid.strip() in _TRACE_TASK_ID_INVALID))
        if _bad:
            msg = (f"⛔ trace 事件 {event!r} 缺归因键 task_id"
                   f"（当前值 {_tid!r}）——"
                   f"按 harness.yaml#observability.trace_task_id_required "
                   f"**拒绝落账**（fail-closed，不静默写空）。"
                   f"补 --task-id 后重跑。")
            print(msg, file=sys.stderr)
            raise TraceTaskIdMissing(msg)
    rec = {"ts": now_iso(), "event": event, "actor": actor, "detail": detail}
    with open(trace_path(w, cfg), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


# ── v3.17.0 B3-2：声明层≠执行层的 trace 事件补产 ──────────────────────
# 立项理由（不是"锦上添花"）：config/harness.yaml#observability.trace_events 声明了
# 12 个事件，实测只有 5 个有代码产出（gate / stage_enter / stage_exit /
# budget_exceeded / no_progress），另外 7 个是**纯声明**。
# 后果是立项级的：harness.yaml#fallback.require_disclosure=true 写着"降级必须在
# 交付物与 trace 中显式声明"，而 degrade 事件**没有任何代码产出**——
# ⇒ 降级是否发生、是否被声明，在 trace 里根本查不到。
# 这恰恰是 v2.2.0 建立整个 harness 层的原始理由（"静默降级无人察觉"）被自己重犯。
#
# 处置原则：**事件名沿用 yaml 声明的原名**（不改声明去迁就代码），写入点沿用
# 既有 `_trace()` 风格（追加式 JSONL，一行一事件），不另起一套日志。
#
# 各事件的产出点（谁在什么时候知道这件事）：
#   spawn        ← cmd_spawn（spawn 成功时）
#   spawn_failed ← cmd_spawn --failed（spawn 失败/不可用时）
#   degrade      ← cmd_spawn --failed（降级到 fallback 通道时）+ cmd_preflight
#                  （检出成员已被平台回落成通用子代理时——这正是"静默降级"本体）
#   member_return← cmd_member_return（成员回传登记）
#   preflight    ← cmd_preflight（开工前可用性预检）
#   team_create  ← cmd_route（路由判出需要建队时）
#   error        ← 各命令的异常出口（_trace_error）

# trace 事件名 → yaml 声明的全集（用于自检：声明了却没产出点 = 仍是纯声明）
# ⚠ B19（第三轮诊断 P1-2）：此常量与 yaml#observability.trace_events 是
#   **两份手工同步的声明**——B17 加 domain_pack_check 时漏了 yaml 侧、
#   v3.18.0 加 compaction 时漏了本常量侧，双向漂移各 1 项。
#   双向对账断言已入 test_trace_events（yaml 集合 == 本常量集合），
#   此后任一侧单独增删事件名都会红。
# ⚠ v3.28.9（C1-a / R9）：本常量**保持手工同步**（不改为 yaml 派生）——
#   派生会让 T4 对账断言变成「yaml == yaml」的**恒真自证** ⇒ 等于拆掉守卫。
#   本轮改为**新增第三条守卫 T11**（test_batch_gate_b19.py）：AST 扫全部
#   _trace 产出点 ⇒ 逃逸集（有产出点但未声明）必须为空。
#   ⇒ 声明面三向闭合：yaml ↔ 本常量（T4）+ 声明面 ↔ 产出面（T11）。
#   登记的 10 类此前逃逸事件：agent_spawn / insight_carrier_init / lint_passed /
#   loop_start / self_report_false / verify_ref / template_audit /
#   quality_source_unverified / sweep / eval
TRACE_EVENTS_DECLARED = ("team_create", "preflight", "spawn", "spawn_failed", "degrade",
                         "member_return", "gate", "stage_enter", "stage_exit",
                         "budget_exceeded", "error", "no_progress",
                         "batch_open", "batch_close", "batch_extend", "reflow", "member_write_check",
                         "verify_tier", "sediment", "trend", "domain_pack_check",
                         "compaction",
                         # ── r27（HAR-F10）：闸4.5 接线三事件 ──
                         "three_source_passed", "three_source_blocked",
                         "three_source_skipped",
                         # ── v3.28.9（C1-a / R9）：补齐此前逃逸的 10 类 ──
                         "agent_spawn", "insight_carrier_init", "lint_passed",
                         "loop_start", "self_report_false", "verify_ref",
                         "template_audit", "quality_source_unverified",
                         "sweep", "eval")


def _trace_error(w, cfg, event, actor, detail):
    """写一条 error 事件——**运行期异常的统一出口**。

    为什么单列：此前 harness 的异常一律向上抛（栈打到 stderr 就没了），
    trace 里查不到"哪一步炸了"。error 事件是 yaml 声明了 12 个事件之一，
    此前同样零产出。
    """
    return _trace(w, cfg, event or "error", actor, detail)




def cmd_member_return(args):
    """登记成员回传（写 trace 事件 member_return）。

    v3.17.0 B3-2 新增。此前回传**零 trace 产出**——成员交了什么、在哪个阶段、
    产物落在哪，全都只存在于主理人的对话里，事后不可审计。
    本命令把回传落成结构化事件：成员 id / task_id / status / 产物路径。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    members = cfg.get("members") or {}
    if args.agent not in members:
        print(f"⚠ agent={args.agent!r} 不在 members 表（{list(members.keys())}）"
              f"——仍记录（可能是外部 agent）", file=sys.stderr)
    detail = {
        # ⚠ v3.28.9（C1-c / R10）：回落链（--task-id > task_state.json > "adhoc"）
        "task_id": _resolve_task_id(args, w),
        "stage": getattr(args, "stage", None),
        "status": args.status,
        "artifact": args.artifact or "",
        "phase": getattr(args, "phase", "") or "",
    }
    if args.issues:
        detail["issues"] = args.issues
    if args.warnings:
        detail["warnings"] = args.warnings
    # ── B24⑤（第五轮诊断 N6）：回填成员调用耗时；超预算 ⇒ warning + 建议拆任务 ──
    # 耗时来源：优先 --elapsed-minutes（主理人显式给出，如平台返回了运行时长），
    #   否则由本命令的 --started-at 与当前时间差算（spawn 侧已登记起始时间戳）。
    # ⚠ **不阻断**：撞限的正式处置是 spawn-failed --reason quota（可重试→降级→上报），
    #   这里只做「事前可见 + 事后可归因」，避免两个执法点重复执法产生矛盾结论。
    _mb = int((cfg.get("loop_b", {}).get("budgets", {}) or {}).get("member_call_minutes", 15) or 15)
    _elapsed = getattr(args, "elapsed_minutes", None)
    _started = getattr(args, "started_at", "") or ""
    if _elapsed is None and _started:
        try:
            _t0 = datetime.strptime(_started, "%Y-%m-%dT%H:%M:%S")
            _elapsed = round((datetime.now() - _t0).total_seconds() / 60.0, 2)
        except Exception:
            _elapsed = None
    if _elapsed is not None:
        detail["elapsed_minutes"] = float(_elapsed)
        detail["member_call_budget_minutes"] = _mb
        if float(_elapsed) > _mb:
            detail["over_member_call_budget"] = True
            print(f"⚠ 成员调用耗时 {float(_elapsed):.1f} 分钟 > 预算 {_mb} 分钟"
                  f"（harness.yaml#loop_b.budgets.member_call_minutes）——"
                  f"建议**拆分任务**（一次调用只做一件事），或按 fallback 协议走降级通道。"
                  f"不阻断，但已落 trace 供事后归因。", file=sys.stderr)
    rec = _trace(w, cfg, "member_return", args.agent, detail)
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0


def cmd_spawn_failed(args):
    """登记 spawn 失败（写 trace 事件 spawn_failed，可选连带 degrade）。

    v3.17.0 B3-2 新增。spawn 失败此前只有主理人一句口头说明，trace 里查不到
    "试了几次、为什么不行、最后走了哪条降级通道"。

    3.28.3 批次 B13：reason 结构化——空 reason 的 spawn_failed 无法归因（本轮诊断
    P-断1 实测：trace 里的 spawn_failed reason=""）。改为**枚举必填**：
    timeout / tool_error / content_reject / platform_sandbox / quota / unknown，
    附加自由文本 --detail 补充上下文。旧用法（自由文本 reason）向后兼容：
    非空但不在枚举内 → 归类 unknown 并把原文挪进 detail.legacy_reason。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    fb = cfg.get("fallback") or {}
    max_attempts = int(fb.get("max_spawn_attempts", 2))
    attempt = int(getattr(args, "attempt", 1) or 1)
    # ── B13：reason 枚举必填 ──────────────────────────────────────────
    allowed = {"timeout", "tool_error", "content_reject",
               "platform_sandbox", "quota", "unknown"}
    raw_reason = (getattr(args, "reason", "") or "").strip()
    detail_extra = getattr(args, "detail", "") or ""
    if not raw_reason:
        print("⛔ --reason 必填且须为枚举值之一：timeout / tool_error / "
              "content_reject / platform_sandbox / quota / unknown\n"
              "   空 reason 的失败记录无法归因（诊断 P-断1）；"
              "补充上下文用 --detail '自由文本'。", file=sys.stderr)
        return 2
    if raw_reason in allowed:
        reason = raw_reason
    else:
        reason = "unknown"
        detail_extra = (f"legacy_reason={raw_reason}；" + detail_extra).strip("；; ")
    detail = {
        # ⚠ v3.28.9（C1-c / R10）：回落链（--task-id > task_state.json > "adhoc"）
        #   ——「adhoc」会被 R10 闸判为**无归因** ⇒ 拒写（fail-closed）。
        "task_id": _resolve_task_id(args, w),
        "stage": getattr(args, "stage", None),
        "attempt": attempt,
        "max_attempts": max_attempts,
        "reason": reason,
        "detail": detail_extra,
        "exhausted": attempt >= max_attempts,
    }
    rec = _trace(w, cfg, "spawn_failed", args.agent, detail)
    if attempt >= max_attempts:
        print(f"⚠ 该成员已尝试 {attempt}/{max_attempts} 次——按 harness.yaml#fallback."
              f"max_spawn_attempts 处置（降级或上报主理人），不得无限重试。", file=sys.stderr)
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0


def cmd_member_write_check(args):
    """成员写权限校验（3.28.3 批次 B14 · 升级方案 R2-L2 分级权限的执行器）。

    判据源：config/responsibility-matrix.yaml#write_scope（唯一源）。
    · rc=0 允许写；rc=2 拒绝（trace 记 member_write_check: allowed=false）。
    · 路径模式：`<任务>` = --workspace；`<包>` = 插件目录。目录前缀匹配，
      文件条目（如 CHANGELOG.md）走精确路径匹配。
    · 未知成员（矩阵未登记）= 无任何写权限（默认拒绝，防未登记角色越权）。
    立项理由（诊断 P-权1）：writes_allowed 只有 bool 粒度，产出期成员写入面
    此前无强制约束——verifier 改 deck 在权限面上无拦截（靠事后门禁）。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    mat_path = os.path.join(PKG, "config", "responsibility-matrix.yaml")
    if not os.path.isfile(mat_path):
        print("⛔ config/responsibility-matrix.yaml 缺失 → 写权限无判据源，"
              "拒绝放行（fail-closed）", file=sys.stderr)
        return 3
    import yaml as _yaml
    with open(mat_path, encoding="utf-8") as f:
        mat = _yaml.safe_load(f) or {}
    scope_all = mat.get("write_scope") or {}
    # ── 矩阵完整性消费（②实现读取：capabilities/escalation/audit 三段进
    #    代码路径级证据——capabilities 校验登记一致性、escalation 拒绝时给
    #    上报链、audit.record_on 自校验 trace 事件名在册）────────────────
    caps = mat.get("capabilities") or {}
    known_agents = set()
    for _face in caps.values():
        if isinstance(_face, dict):
            known_agents.update(_face.get("own") or [])
            known_agents.update(_face.get("consult") or [])
    esc = mat.get("escalation") or {}
    esc_conflict = esc.get("conflict") or "team-lead"
    esc_safety = esc.get("science_safety") or ""
    esc_platform = esc.get("platform") or ""
    audit = mat.get("audit") or {}
    record_on = audit.get("record_on") or []
    agent = (args.agent or "").strip()
    target = os.path.abspath(os.path.expanduser(args.path))
    patterns = scope_all.get(agent)
    if patterns is None or (known_agents and agent and agent not in known_agents
                            and agent != "team-lead"):
        # 未登记成员 = 零权限（默认拒绝）；capabilities 矩阵是第二道一致性闸
        _trace(w, cfg, "member_write_check", agent,
               {"path": target, "allowed": False,
                "reason": "unregistered_member",
                "escalation": esc_conflict})
        print(f"⛔ 拒绝：成员 {agent or '?'} 未在 responsibility-matrix.yaml"
              f"#write_scope 登记 ⇒ 零写权限（默认拒绝）。", file=sys.stderr)
        return 2
    allowed = False
    hit = ""
    for pat in patterns:
        resolved = pat.replace("<task>", w).replace("<包>", PKG)
        resolved = os.path.abspath(os.path.expanduser(resolved))
        if target == resolved or target.startswith(resolved + os.sep):
            allowed, hit = True, pat
            break
    _trace(w, cfg, "member_write_check", agent,
           {"path": target, "allowed": allowed,
            "pattern": hit or None,
            "reason": None if allowed else "out_of_scope",
            "escalation": esc_conflict})
    # audit.record_on 自校验：本动作的 trace 事件名必须在册（防声明-执行漂移）
    if record_on and "member_write_check" not in record_on and \
            "member_write_denied" not in record_on:
        print("⚠ audit.record_on 未包含 member_write_check（声明-执行漂移，"
              "请更新 responsibility-matrix.yaml#audit）", file=sys.stderr)
    if not allowed:
        print(f"⛔ 拒绝：{agent} 不得写 {target}\n"
              f"   允许面（write_scope）：{patterns}\n"
              f"   判据源：config/responsibility-matrix.yaml#write_scope\n"
              f"   越级上报：职责冲突→{esc_conflict}"
              + (f"｜科学安全→{esc_safety}" if esc_safety else "")
              + (f"｜平台问题→{esc_platform}" if esc_platform else ""),
              file=sys.stderr)
        return 2
    print(json.dumps({"ok": True, "agent": agent, "path": target,
                      "matched_pattern": hit}, ensure_ascii=False))
    return 0


# ─────────────────── B16 质量闭环：验证风险分级 + 沉淀动作 ────────────────
def _load_verification_tiers():
    """读 config/verification-tiers.yaml（B16 唯一源）——缺文件/缺键即 fail-closed。

    纪律：与闸4.5 护栏同款——yaml 缺键 = 护栏不存在，**不补内置值**。
    """
    import yaml as _y
    p = os.path.join(PKG, "config", "verification-tiers.yaml")
    if not os.path.isfile(p):
        return None, f"分级配置缺失：{p}——检验强度无法判定，fail-closed"
    try:
        d = _y.safe_load(open(p, encoding="utf-8")) or {}
    except Exception as e:
        return None, f"分级配置解析失败：{e}"
    missing = [k for k in ("enums", "tier_intensity", "high_risk_rules",
                           "deferred_policy", "sedimentation")
               if not d.get(k)]
    if missing:
        return None, f"分级配置缺键 {missing}——不补内置值，fail-closed"
    # 枚举完整性：tier_intensity 的每个等级都必须落在 enums.risk_tier 内
    tiers = set((d["enums"].get("risk_tier") or {}).get("values") or [])
    intens = set((d["enums"].get("verify_intensity") or {}).get("values") or [])
    bad_t = [k for k in (d["tier_intensity"] or {}) if k not in tiers]
    bad_i = [v for v in (d["tier_intensity"] or {}).values() if v not in intens]
    if bad_t or bad_i:
        return None, (f"分级配置枚举越界：未知等级 {bad_t} / 未知强度 {bad_i}"
                      f"（允许等级 {sorted(tiers)}，允许强度 {sorted(intens)}）")
    return d, None


def _classify_risk(case, rules):
    """对单个案例做风险分级（确定性判定：关键词/字段命中，不做语义判断）。"""
    hr = rules.get("high_risk_rules") or {}
    kw = hr.get("keywords") or []
    fields = hr.get("fields") or []
    text_fields = hr.get("text_fields") or []
    blob = " ".join(str(case.get(k) or "") for k in text_fields)
    hit_kw = [k for k in kw if k and k in blob]
    hit_fld = [f for f in fields if case.get(f) not in (None, False, "", [], {})]
    if hit_kw or hit_fld:
        return "high", {"matched_keywords": hit_kw, "matched_fields": hit_fld}
    low_spec = rules.get("low_risk_explicit") or {}
    if low_spec.get("field") and case.get(low_spec["field"]) == low_spec.get("value"):
        return "low", {"explicit_low": True}
    if (rules.get("medium_risk_defaults") or {}).get("apply_when_no_rule_matched"):
        return "medium", {"defaulted": True}
    return "medium", {"defaulted": True}


def cmd_verify_tier(args):
    """按风险分级给出检验强度计划（B16 · 升级方案 R5）。

    用途：闸4.5 三源核验此前对所有未核验案例一视同仁按 sample_rate 抽样；
    本命令按 config/verification-tiers.yaml 把案例分为 high/medium/low，
    映射到 full/sampled/deferred 三种检验强度，**高危全检、低危登记待办**。

    退出码：0=计划生成成功 / 1=配置缺失或判定越界（fail-closed）
            / 2=参数错 / 3=deferred 占比超限（阻断，不静默降级）
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    tiers, err = _load_verification_tiers()
    if tiers is None:
        print(f"⛔ {err}", file=sys.stderr)
        _trace(w, cfg, "verify_tier", args.actor or "verifier",
               {"verdict": "config_incomplete", "error": err})
        return 1

    lib_p = os.path.join(w, ".workbuddy", "cases", "cases_library.json")
    if not os.path.isfile(lib_p):
        print(f"⛔ 未找到案例登记册：{lib_p}——无法分级", file=sys.stderr)
        return 1
    with open(lib_p, encoding="utf-8") as f:
        lib = json.load(f)
    cases = lib.get("cases", []) if isinstance(lib, dict) else (lib or [])

    rules = tiers.get("high_risk_rules") or {}
    tmap = tiers.get("tier_intensity") or {}
    buckets = {"full": [], "sampled": [], "deferred": []}
    detail_by_case = {}
    for c in cases:
        tier, why = _classify_risk(c, tiers)
        inten = tmap.get(tier, "sampled")
        buckets.setdefault(inten, []).append(
            {"case_id": c.get("case_id"), "disease": c.get("disease_name"),
             "risk_tier": tier, "intensity": inten})
        detail_by_case[c.get("case_id")] = {"tier": tier, "intensity": inten, "why": why}

    total = len(cases) or 1
    deferred_ratio = len(buckets["deferred"]) / total
    dp = tiers.get("deferred_policy") or {}
    max_ratio = dp.get("max_deferred_ratio")
    over = (max_ratio is not None and deferred_ratio > float(max_ratio))

    plan = {"total_cases": len(cases),
            "buckets": {k: len(v) for k, v in buckets.items()},
            "deferred_ratio": round(deferred_ratio, 4),
            "max_deferred_ratio": max_ratio,
            "over_ratio": over,
            "cases": {k: buckets.get(k, []) for k in ("full", "sampled", "deferred")},
            "tier_intensity": tmap}

    # deferred 必须登记到待办清单（不得静默丢弃）
    backlog_written = None
    if buckets.get("deferred") and dp.get("require_backlog_entry"):
        rel = dp.get("backlog_rel") or ".workbuddy/verification_backlog.json"
        bp = os.path.join(w, rel)
        ensure_dir(os.path.dirname(bp))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
        backlog = {"entries": []}
        if os.path.isfile(bp):
            try:
                backlog = json.load(open(bp, encoding="utf-8")) or {"entries": []}
            except Exception:
                backlog = {"entries": []}
        known = {e.get("case_id") for e in backlog.get("entries", [])}
        for it in buckets["deferred"]:
            if it["case_id"] not in known:
                backlog.setdefault("entries", []).append(
                    {"case_id": it["case_id"], "disease": it["disease"],
                     "risk_tier": it["risk_tier"], "intensity": "deferred",
                     "reason": "低危：登记待办，后续补检", "ts": now_iso()})
        with open(bp, "w", encoding="utf-8") as f:
            json.dump(backlog, f, ensure_ascii=False, indent=2)
        backlog_written = bp

    plan["backlog_written"] = backlog_written
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    _trace(w, cfg, "verify_tier", args.actor or "verifier",
           {"total_cases": plan["total_cases"], "buckets": plan["buckets"],
            "deferred_ratio": plan["deferred_ratio"],
            "over_ratio": over, "backlog_written": backlog_written})
    if over:
        print(f"⛔ deferred 占比 {deferred_ratio:.1%} 超上限 "
              f"{float(max_ratio):.1%}——按 {dp.get('over_ratio_action')} 处置，"
              f"**不静默降级为 sampled**。", file=sys.stderr)
        return 3
    return 0


def cmd_sediment(args):
    """闸4.5 之后的**可选沉淀动作**（B16 · 升级方案 R5-闸5）。

    ⚠ 为什么不是 stage 5：既有守卫（test_five_gates::T2 + 体检[24]「阶段顺序一致
    5 级」）明确锁死 stages 恰好 0-4 且拒绝 stage 5 ⇒ 加 stage 键会与既有契约
    冲突。本动作**不占 stage 号**，是 stage 4（闸4.5）之后的可选沉淀。

    用途：把本轮任务的新知（域要点 / 案例 / 知识库引用）带 evidence_ref 回流到
    目标面——让专家团「越用越准」，而非每次从零开始。

    退出码：0=登记成功 / 1=配置缺失或证据引用不合规（fail-closed）/ 2=参数错
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    tiers, err = _load_verification_tiers()
    if tiers is None:
        print(f"⛔ {err}", file=sys.stderr)
        return 1
    sed = tiers.get("sedimentation") or {}
    targets = {t.get("id"): t for t in (sed.get("targets") or [])}
    tgt = args.target
    if tgt not in targets:
        print(f"⛔ 未知沉淀目标 {tgt!r}——允许：{sorted(targets)}", file=sys.stderr)
        return 2

    ev_ref = (args.evidence_ref or "").strip()
    if sed.get("require_evidence_ref") and not ev_ref:
        print("⛔ --evidence-ref 必填——沉淀必须可溯源（无证据的沉淀等于新增幻觉源）",
              file=sys.stderr)
        return 2
    pat = sed.get("evidence_ref_pattern")
    if pat and ev_ref:
        import re as _re
        if not _re.match(pat, ev_ref):
            print(f"⛔ --evidence-ref 不合规（须匹配 {pat}）", file=sys.stderr)
            return 2

    entry = {"target": tgt, "evidence_ref": ev_ref,
             "summary": args.summary or "",
             # ⚠ v3.28.9（C1-c / R10）：回落链（原为 `or ""` ⇒ 落空串 ⇒ 拒写）
             "task_id": _resolve_task_id(args, w),
             "actor": args.actor or "team-lead", "ts": now_iso()}
    log_p = os.path.join(w, ".workbuddy", "sedimentation_log.jsonl")
    ensure_dir(os.path.dirname(log_p))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
    with open(log_p, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    _trace(w, cfg, "sediment", entry["actor"],
           {"target": tgt, "evidence_ref": ev_ref, "task_id": entry["task_id"],
            "log": log_p})
    print(json.dumps({"ok": True, "entry": entry, "log": log_p},
                     ensure_ascii=False, indent=2))
    return 0


def cmd_degrade(args):
    """登记成员降级（写 trace 事件 degrade：成员 id / 降级通道 / 原因）。

    v3.17.0 B3-2 新增。**这是 fallback.require_disclosure 的执行者**——
    此前该声明的消费者只有人（靠自觉在交付物里写"已降级"），机器无从查证。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    fb = cfg.get("fallback") or {}
    modes = (fb.get("degrade_modes") or {})
    channel = args.channel or ""
    if channel and channel not in modes:
        print(f"⚠ 降级通道 {channel!r} 不在 harness.yaml#fallback.degrade_modes "
              f"（{list(modes.keys())}）——仍记录（便于事后发现自造通道）", file=sys.stderr)
    detail = {
        # ⚠ v3.28.9（C1-c / R10）：回落链（--task-id > task_state.json > "adhoc"）
        "task_id": _resolve_task_id(args, w),
        "stage": getattr(args, "stage", None),
        "member_id": args.agent,
        "degrade_channel": channel,
        "reason": args.reason or "",
        "disclosure_required": bool(fb.get("require_disclosure", True)),
        "fallback_on_unavailable": fb.get("on_unavailable"),
    }
    rec = _trace(w, cfg, "degrade", args.agent, detail)
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0


def cmd_trace(args):
    cfg, _ = load_cfg()
    w = wkspace(args)
    if args.action == "log":
        # v3.4.3 A1：死值防呆——漏写 --event（None）或显式传 "event" 都拒绝写入
        if not args.event or args.event == "event":
            sys.stderr.write(
                "[trace log] --event 必填且不得为死值 \"event\"（v3.4.3 A1）。\n"
                "  事件名请用语义名：gate/sweep/eval/template_audit/agent_spawn/"
                "stage_enter/stage_exit/verify_ref/doctor/preflight 等。\n")
            return 2
        try:
            d = json.loads(args.detail) if args.detail else {}
        except Exception:
            d = {"raw": args.detail}
        # ⚠ v3.28.9（C1-c / R10）：`trace log` 是**人工补录通道**
        #   ⇒ channel="manual" ⇒ **豁免**归因键闸。
        #   理由：补录的责任人是主理人本人（他在补录历史事实），
        #   而闸的目的是拦「**程序自动产出**却无归因」的采集管道断裂。
        #   ⚠ 首版设计无通道维度 ⇒ 本命令补录名单内事件（spawn/stage_exit…）
        #     时被拒写 ⇒ `test_harness` 的「trace 落盘并可按事件汇总」用例红。
        print(json.dumps(_trace(w, cfg, args.event, args.actor or "main", d,
                                channel="manual"), ensure_ascii=False))
        return 0
    if args.action == "report":
        p = trace_path(w, cfg)
        if not os.path.exists(p):
            print("（无 trace 记录）")
            return 0
        ev, by_event, by_actor, dead_event_count = [], {}, {}, 0
        # HAR-F9：解析失败行必须计数并报告，不得静默 continue 吞掉（真实失败行
        # 被吞后 report 看起来全绿，既少算 events_total 也看不出 trace 已损坏）。
        parse_failures = 0
        with open(p, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    parse_failures += 1
                    continue
                if not isinstance(r, dict):
                    # 合法 JSON 但不是 trace 记录（数组/标量）——同样计入，不静默丢
                    parse_failures += 1
                    continue
                ev.append(r)
                # v3.4.0 R3-1：event='event' 是 trace log 漏写 --event 的死值
                if r.get("event") == "event":
                    dead_event_count += 1
                by_event[r.get("event")] = by_event.get(r.get("event"), 0) + 1
                by_actor[r.get("actor")] = by_actor.get(r.get("actor"), 0) + 1
        if parse_failures:
            print(f"⚠ trace 有 {parse_failures} 行解析失败（{p}）——"
                  f"已计入 parse_failures，未进入统计", file=sys.stderr)
        # v3.4.0 R3-3：已知 6 成员 vs 实际 actor 缺口
        expected_actors = {"vet-med-ppt-team-team-lead", "dvm-content-expert",
                           "pedagogy-architect", "visual-slide-designer",
                           "ppt-producer", "verifier"}
        seen = set(by_actor.keys())
        missing_actors = expected_actors - seen
        # 阶段耗时：stage_enter → stage_exit 配对
        spans, open_at = {}, {}
        for r in ev:
            d = r.get("detail") or {}
            s = d.get("stage")
            if r.get("event") == "stage_enter" and s is not None:
                open_at[s] = r["ts"]
            elif r.get("event") == "stage_exit" and s is not None and s in open_at:
                try:
                    t0 = datetime.fromisoformat(open_at[s])
                    t1 = datetime.fromisoformat(r["ts"])
                    spans.setdefault(s, []).append(round((t1 - t0).total_seconds(), 1))
                except Exception:
                    pass
        # v3.4.2 P1-4：按 actor 聚合 token 估算 + 预算使用率
        tokens_by_actor = {}
        for r in ev:
            d = r.get("detail") or {}
            t = d.get("approx_tokens")
            if isinstance(t, (int, float)):
                a = r.get("actor", "unknown")
                tokens_by_actor[a] = tokens_by_actor.get(a, 0) + int(t)
        # 预算（从 config/harness.yaml 读，无则用默认）
        budgets_cfg = cfg.get("budgets", {}) or {}
        max_spawns = budgets_cfg.get("max_member_spawns", 8)
        max_react = budgets_cfg.get("max_react_rounds_total", 15)
        spawn_count = sum(v for k, v in by_actor.items() if k)
        usage_pct = round(spawn_count / max_spawns * 100, 1) if max_spawns else 0
        # v3.17.0 B3-2：**声明的事件 vs 实际产出**（治"声明层≠执行层"）
        #   yaml#observability.trace_events 声明了哪些事件、trace 里实际出现了哪些，
        #   两者的差集就是"声明了却没发生"——这个差集此前**没有任何机器视图**，
        #   只能靠人读 CHANGELOG 的已知瑕疵 #5 才知道 7 个事件零产出。
        declared = list((cfg.get("observability") or {}).get("trace_events") or [])
        observed = set(by_event.keys())
        declared_missing = [e for e in declared if e not in observed]
        out = {"events_total": len(ev), "by_event": by_event, "by_actor": by_actor,
               # HAR-F9：解析失败行计数（如实报告，不静默丢；按既有口径只报告不阻断）
               "parse_failures": parse_failures,
               "parse_failures_hint": (
                   f"{parse_failures} 行解析失败（trace 行非合法 JSON 对象）——未计入统计；"
                   f"请检查 trace 文件：{p}" if parse_failures else "ok"),
               "stage_seconds": {k: v for k, v in spans.items()},
               "stage_seconds_status": "未启用 stage 追踪（需显式发 stage_enter/exit 事件）" if not spans else "ok",
               "declared_events": declared,
               "declared_events_observed": [e for e in declared if e in observed],
               "declared_events_missing": declared_missing,
               "declared_events_missing_hint": (
                   f"声明了但本次 trace 未出现 {len(declared_missing)} 个事件：{declared_missing}"
                   if declared_missing else "ok（声明的事件全部有产出）"),
               "undeclared_events": sorted(observed - set(declared)),
               "undeclared_events_hint": (
                   "trace 里出现了未在 yaml#observability.trace_events 声明的事件"
                   f"（{sorted(observed - set(declared))}）——要么补登记，要么删产出点"),
               "dead_event_count": dead_event_count,
               "dead_event_hint": f"{dead_event_count} 条 event='event' 死值（trace log 漏写 --event）" if dead_event_count else "ok",
               "missing_actors": sorted(missing_actors),
               "missing_actors_hint": (f"未观测到 {len(missing_actors)} 成员事件，需 spawn 时显式 trace log"
                                       if missing_actors else "ok"),
               # v3.4.2 P1-4 成本可见性
               "tokens_by_actor": tokens_by_actor,
               "tokens_total": sum(tokens_by_actor.values()),
               "budget_usage": {
                   "spawn_used": spawn_count, "spawn_max": max_spawns,
                   "spawn_pct": usage_pct,
                   "react_max": max_react,
               },
               "first_ts": ev[0]["ts"] if ev else None, "last_ts": ev[-1]["ts"] if ev else None}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    return 2


# ─────────────────────────── gate ───────────────────────────
def _lint_supports(lint_path, flag):
    """ooxml_lint 是否接受某个命令行参数（读源码探测，不靠记忆/不靠猜）。

    为什么需要：把执行器**不认**的参数塞进 lint_cmd，argparse 会直接 exit 2 ⇒
    门禁被一个"声明了却没实现"的能力打成运行错误——与本包反复治理的
    "声明层≠执行层"同型。宁可显式告警说"没做"，也不要静默失败或误报红灯。
    """
    try:
        with open(lint_path, encoding="utf-8") as f:
            return flag in f.read()
    except Exception as e:
        print(f"⚠ 读 {lint_path} 失败（{e}）——无法确认其是否支持 {flag}，按**不支持**处理",
              file=sys.stderr)
        return False


def _gate_three_source(cfg, w, level):
    """r27（HAR-F10）：闸4.5 三源核验执行器。返回 (skipped, rc, note)。

    此前 stages 表闸4.5 gate="three_source_check" 零执行器（r17 评审记
    「三源子系统 ~840 行零 CLI 调用者」——实为编排层断链：verify_deck
    --three-source-check 活链存在，但 gate 编排不强制）⇒ 本函数把闸4.5
    接进 gate：level=all 且 enabled=true 时强制真跑，未达标 fail-closed。
    """
    if level != "all":
        return True, 0, f"level={level} 非 all——闸4.5 不在低档门禁执行"
    try:
        tsc = load_three_source_config()
    except Exception as e:
        return False, 4, f"三源配置读取失败（运行错误）：{type(e).__name__}: {e}"
    if not (isinstance(tsc, dict) and tsc.get("enabled")):
        return True, 0, "domain_config#three_source_check.enabled=false——闸4.5 配置关闭，跳过"
    vd = os.path.join(HERE, "verify_deck.py")
    if not os.path.exists(vd):
        return False, 4, "verify_deck.py 缺失（运行错误，依赖缺失非课件质量）"
    timeout = int((cfg.get("budgets") or {}).get("max_stage_minutes", 20)) * 60
    cmd = [sys.executable, vd, "--three-source-check", "--workspace", w]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, 4, f"三源核验超时（>{timeout}s）——按运行错误走缺陷回流"
    note = ((p.stderr or "") + (p.stdout or ""))[-300:]
    return False, p.returncode, note


def cmd_gate(args):
    """包装 verify_deck：统一退出码语义 + 抓 traceback + 写入 trace。
    关键：exit 4（运行错误）必须与 exit 1（P0 阻断）分流处置——
    前者是脚本/文件问题，后者才是课件质量问题，混为一谈会导致"拿脚本 bug 当红灯打回成员"。

    v3.2.0-batch2：lint 前置——ooxml_lint ERROR→exit 1 阻断；snapshot 写回前自动打点。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    # r12 对抗式自审：_gate_tid 上移到 vd 存在性检查之前——否则下方早退分支
    # 写 gate trace 时拿不到 task_id（与其余 gate 事件口径不一致）。
    _gate_tid = _resolve_task_id(args, w)
    vd = os.path.join(HERE, "verify_deck.py")
    if not os.path.exists(vd):
        # r12 评审（HAR-F3，P2）：旧实现 return 3 —— 与 gate_exit_codes[3]
        # 「P2 阻断——备注覆盖率未达标」撞码 ⇒ 依赖缺失被读成课件 P2 质量红灯。
        # verify_deck.py 缺失属依赖/环境问题 ⇒ 按运行错误 exit 4（同 docstring
        # 「脚本/文件问题，非课件质量」）。
        _trace(w, cfg, "gate", args.actor or "ppt-producer",
               {"deck": os.path.basename(args.deck), "level": args.level, "exit": 4,
                "meaning": "运行错误——verify_deck.py 缺失（依赖缺失，非课件质量）",
                "task_id": _gate_tid})
        print(f"依赖缺失（运行错误 exit 4）：{vd}——verify_deck.py 缺失属依赖/环境问题，"
              f"不得按 gate_exit_codes[3]『P2 阻断——备注覆盖率未达标』解读", file=sys.stderr)
        return 4

    # ⚠ v3.28.9（C1-c / R10）：gate 事件是 **M1 的分子**（「GATE 停等次数 / 任务数」）
    #   ⇒ 分子要能算 ⇒ gate 必须带 task_id，否则 M1 只能数分子、算不出分母。
    #   ⚠ **实测修正规格**：`gate` 事件有 **4 处**产出点，其中 2 处是
    #     **Loop A 工程环**（batch-open / batch-close 的流量事件，
    #     detail.deck = "[loopA]<bid>"）⇒ **gate 不能进 yaml 的全局名单**
    #     （进了会把工程环流量事件一起打死）。
    #   ⇒ 本处只做「**取到就带上**」：**不拒写**（gate 不在名单里）——
    #     既补齐 M1 分子侧的 task_id，又不收紧既有调用行为（零误伤）。
    #   ⚠ 回落链：--task-id > task_state.json#task_id > "adhoc"
    #     （"adhoc" 会被 R10 闸判为无归因 —— 但 gate 不在名单 ⇒ 不拒写，
    #      只是 task_id="adhoc"，归因质量差但**不阻断**）。
    #   ⚠ r12 对抗式自审：_gate_tid 赋值已上移到 vd 检查之前（早退分支也要
    #     task_id）——本处只消费。

    # v3.2.0-batch2：lint 前置（O1）
    lint = os.path.join(HERE, "ooxml_lint.py")
    # r11 评审（HAR-F1，P1）：_stage_timeout 必须在 lint 存在性判断**之外**赋值
    # ——snapshot/verify_deck 两处 subprocess.run 无条件引用它，lint 缺失时
    # UnboundLocalError 直接崩 gate（沙箱 RED 实锤 rc=4 + traceback）。
    _stage_timeout = int((cfg.get("budgets") or {}).get("max_stage_minutes", 20)) * 60
    if os.path.exists(lint):
        lint_cmd = [sys.executable, lint, args.deck]
        if getattr(args, "baseline", None):
            lint_cmd += ["--baseline", args.baseline]
        # ── v3.20.0 E：几何基线自动注入（loop_b.defaults.geo_baseline_required）──
        #   未显式 --geo-baseline 时，从 Loop B 状态里登记的 geo_baseline.path 取。
        #   登记都没有 → 只告警不阻断（gate 也用于非 Loop B 场景）。
        # ⚠ 传入前**先探执行器能力**：ooxml_lint 若不认这个参数，argparse 会直接
        #   exit 2 ⇒ gate 被一个"根本没实现的能力"打成运行错误（本包最忌的
        #   "声明了能力、执行器不存在"）。不支持即显式告警告知，不硬塞。
        gb = (getattr(args, "geo_baseline", "") or "").strip()
        gb_src = "命令行 --geo-baseline"
        if not gb:
            lcg = _lc()
            if lcg is not None:
                notes = []
                req = _lc_scalar(lcg.geo_baseline_required(cfg, notes))
                _lc_note(notes)
                if req:
                    pth, nts = _loop_path_for(cfg, w, "b")
                    _lc_note(nts)
                    stb = _read_json_readonly(pth)
                    reg = ((stb or {}).get("geo_baseline") or {}).get("path")
                    if reg and os.path.isfile(reg):
                        gb, gb_src = reg, "Loop B 状态登记（`loop geo-baseline`）"
                        print(f"[harness.gate] --geo-baseline 取自{gb_src}：{gb}",
                              file=sys.stderr)
                    else:
                        print(f"⚠ loop_b.defaults.geo_baseline_required=true，但本工作空间"
                              f"**未登记**几何基线 → 本次 lint 不带 --geo-baseline，"
                              f"V7「插入物新增重叠」判定不成立。先跑 "
                              f"`loop geo-baseline --path <模板.pptx>`。", file=sys.stderr)
            else:
                print("⚠ loop_contract 不可用 → 未做几何基线注入", file=sys.stderr)
        if gb:
            if _lint_supports(lint, "--geo-baseline"):
                lint_cmd += ["--geo-baseline", gb]
                print(f"[harness.gate] --geo-baseline 来源：{gb_src}", file=sys.stderr)
            else:
                print(f"⚠ ooxml_lint.py **不接受** --geo-baseline → 几何基线 {gb} "
                      f"未传入（来源：{gb_src}）。GEO-003「新增重叠」审计**无执行器**，"
                      f"本次不做空间避让判定（不做 ≠ 无重叠）。", file=sys.stderr)
        if getattr(args, "strict", False):
            lint_cmd += ["--strict"]
        t1 = time.time()
        # v3.19.0：subprocess 加 timeout（此前三处全部裸跑——子进程挂死 ⇒ gate 永久阻塞；
        #   上限取 harness.yaml#budgets.max_stage_minutes ×60，语义同源；r11 HAR-F1：
        #   赋值已上移到 lint 存在性判断之外，本处只消费）
        try:
            lp = subprocess.run(lint_cmd, capture_output=True, text=True,
                                timeout=_stage_timeout)
        except subprocess.TimeoutExpired:
            _trace(w, cfg, "lint_run_error", args.actor or "ppt-producer",
                   {"deck": os.path.basename(args.deck), "exit": 4,
                    "seconds": _stage_timeout, "stderr_tail": f"timeout>{_stage_timeout}s"})
            print(f"\n[harness.gate] ooxml_lint 超时（>{_stage_timeout}s）——按运行错误（exit 4）"
                  f"走缺陷回流，不当课件红灯。", file=sys.stderr)
            return 4
        lint_secs = round(time.time() - t1, 2)
        # 输出 lint 报告
        if lp.stdout:
            print(lp.stdout, end="")
        if lp.returncode == 1:
            # D11 苗子：lint ERROR 阻断
            _trace(w, cfg, "lint_blocked", args.actor or "ppt-producer",
                   {"deck": os.path.basename(args.deck), "exit": 1, "seconds": lint_secs,
                    "stderr_tail": (lp.stderr or "")[-300:]})
            print(f"\n[harness.gate] ooxml_lint ERROR 阻断（D11 苗子）耗时 {lint_secs}s —— "
                  f"请先修复 OOXML 兼容性问题再跑 verify_deck。")
            return 1
        if lp.returncode == 4:
            # lint 运行错误，不当红灯
            _trace(w, cfg, "lint_run_error", args.actor or "ppt-producer",
                   {"deck": os.path.basename(args.deck), "exit": 4, "seconds": lint_secs,
                    "stderr_tail": (lp.stderr or "")[-300:]})
            print(f"\n[harness.gate] ooxml_lint 脚本运行错误（exit 4）—— 走缺陷回流修脚本，"
                  f"不当课件红灯。", file=sys.stderr)
            return 4
        if lp.returncode != 0:
            # r12 评审（HAR-F2，P2）：ooxml_lint 的文件级失败（2=zip 损坏 / 3=文件读取
            # 失败）与任何未列出的退出码，既不得记成「lint 通过」（旧实现落到
            # lint_passed 并继续 verify_deck），也不是课件质量判据 ⇒ 按运行错误
            # （exit 4）走缺陷回流（gate_exit_codes[4]「脚本/文件问题」）。
            _trace(w, cfg, "lint_run_error", args.actor or "ppt-producer",
                   {"deck": os.path.basename(args.deck), "exit": lp.returncode,
                    "seconds": lint_secs,
                    "stderr_tail": (lp.stderr or "")[-300:]})
            print(f"\n[harness.gate] ooxml_lint 文件级失败（exit {lp.returncode}："
                  f"2=zip 损坏 / 3=文件读取失败 / 其他=未列出的退出码）——按运行错误"
                  f"（exit 4）走缺陷回流，不得记成 lint 通过。", file=sys.stderr)
            return 4
        _trace(w, cfg, "lint_passed", args.actor or "ppt-producer",
               {"deck": os.path.basename(args.deck), "exit": lp.returncode, "seconds": lint_secs})

    # v3.2.0-batch2：snapshot 写回前自动打点（O2，可选）
    snap = os.path.join(HERE, "snapshot.py")
    if os.path.exists(snap) and not getattr(args, "no_snap", False):
        snap_cmd = [sys.executable, snap, "snap", args.deck,
                    "--workspace", w, "--trigger", "auto_pre_writeback",
                    "--gate-exit", "0"]
        if getattr(args, "tag", None):
            snap_cmd += ["--tag", args.tag]
        # v3.19.0：加 timeout + **补 returncode 检查**——此前 snapshot 失败会被
        #   **静默跳过**（不查 sp.returncode ⇒ 快照没打上也继续跑门禁，
        #   "写回前自动打点"这个安全网形同虚设）
        try:
            sp = subprocess.run(snap_cmd, capture_output=True, text=True,
                                timeout=_stage_timeout)
        except subprocess.TimeoutExpired:
            _trace(w, cfg, "snapshot_run_error", args.actor or "ppt-producer",
                   {"deck": os.path.basename(args.deck), "seconds": _stage_timeout,
                    "stderr_tail": f"timeout>{_stage_timeout}s"})
            print(f"\n[harness.gate] snapshot 超时（>{_stage_timeout}s）——按运行错误（exit 4）。"
                  f"写回前打点失败**不得**静默继续。", file=sys.stderr)
            return 4
        if sp.returncode != 0:
            _trace(w, cfg, "snapshot_run_error", args.actor or "ppt-producer",
                   {"deck": os.path.basename(args.deck), "exit": sp.returncode,
                    "stderr_tail": (sp.stderr or "")[-300:]})
            print(f"\n[harness.gate] snapshot 失败（exit {sp.returncode}）——写回前自动打点"
                  f"未完成，按运行错误（exit 4）走缺陷回流，**不得静默继续**。",
                  file=sys.stderr)
            if sp.stderr:
                print(sp.stderr, end="", file=sys.stderr)
            return 4

    cmd = [sys.executable, vd, args.deck, "--hours", str(args.hours), "--level", args.level]
    if args.json:
        cmd += ["--json", args.json]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=_stage_timeout)
    except subprocess.TimeoutExpired:
        _trace(w, cfg, "gate", args.actor or "ppt-producer",
               {"deck": os.path.basename(args.deck), "level": args.level, "exit": 4,
                "meaning": "运行错误——verify_deck 超时", "seconds": _stage_timeout,
                "task_id": _gate_tid,
                "stderr_tail": f"timeout>{_stage_timeout}s"})
        print(f"\n[harness.gate] verify_deck 超时（>{_stage_timeout}s）——按运行错误（exit 4）"
              f"走缺陷回流，不当课件红灯。", file=sys.stderr)
        return 4
    secs = round(time.time() - t0, 2)
    meaning = cfg.get("gate_exit_codes", {}).get(str(p.returncode), "未知退出码")
    print(p.stdout, end="")
    if p.stderr:
        print(p.stderr, end="", file=sys.stderr)
    # ── B16：gate 事件补结构化质量计数（趋势聚合的数据源）────────────
    # 缺口（升级方案 P-质1）：trace 的 gate 事件此前只记 exit/meaning，
    #   **不记 P0/P1/P2 计数** ⇒ 「质量是否在变好/变坏」无法跨任务聚合
    #   （eval 子命令只做同任务 A/B diff，无跨任务时间序列）。
    # 修法：读 verify_deck 落盘的 JSON 报告（--json）取 gate 段计数。
    #   报告不存在 ⇒ counts 为 null 并明示（不假装有数据）。
    q_counts = None
    if getattr(args, "json", ""):
        try:
            with open(args.json, encoding="utf-8") as _f:
                _rep = json.load(_f)
            _g = _rep.get("gate") or {}
            _red = _rep.get("red") or {}
            q_counts = {
                "p0": _g.get("p0"),
                "p1": _g.get("p1"),
                "p2_block": _g.get("p2_block"),
                "p3": _g.get("p3"),
                "note_coverage": _g.get("note_coverage"),
                "rubric_count": _g.get("rubric_count"),
                "red_total": (sum(int(v) for v in _red.values())
                              if _red and all(isinstance(v, (int, float))
                                              for v in _red.values()) else None),
            }
        except Exception as _e:
            q_counts = {"error": f"报告解析失败：{type(_e).__name__}"}
    _trace(w, cfg, "gate", args.actor or "ppt-producer",
           {"deck": os.path.basename(args.deck), "level": args.level, "exit": p.returncode,
            "meaning": meaning, "seconds": secs,
            "task_id": _gate_tid,
            "counts": q_counts,
            "stderr_tail": (p.stderr or "")[-300:]})
    print(f"\n[harness.gate] exit={p.returncode}（{meaning}） 耗时 {secs}s —— "
          f"已写入 trace；exit=4 属运行错误，走缺陷回流，不得当作课件红灯打回成员。")
    # ── r27（HAR-F10）：闸4.5 接线——主门禁过且 level=all 时强制三源核验 ──
    if p.returncode == 0 and args.level == "all":
        ts_skip, ts_rc, ts_note = _gate_three_source(cfg, w, args.level)
        if ts_skip:
            _trace(w, cfg, "three_source_skipped", args.actor or "ppt-producer",
                   {"deck": os.path.basename(args.deck), "note": ts_note,
                    "task_id": _gate_tid})
            print(f"\n[harness.gate] 闸4.5 三源核验跳过：{ts_note}", file=sys.stderr)
        elif ts_rc != 0:
            _trace(w, cfg, "three_source_blocked", args.actor or "ppt-producer",
                   {"deck": os.path.basename(args.deck), "exit": ts_rc,
                    "task_id": _gate_tid, "stderr_tail": ts_note})
            ts_meaning = ("三源核验未达标（fail-closed：未查到 ≠ 通过）" if ts_rc == 1
                          else f"三源核验运行错误（exit {ts_rc}）")
            print(f"\n[harness.gate] 闸4.5 三源核验未通过（exit {ts_rc}：{ts_meaning}）"
                  f"——交付阻断（闸4.5 声明自此有机器执行器）。{ts_note}",
                  file=sys.stderr)
            return ts_rc if ts_rc in (1, 4) else 1
        else:
            _trace(w, cfg, "three_source_passed", args.actor or "ppt-producer",
                   {"deck": os.path.basename(args.deck), "exit": 0,
                    "task_id": _gate_tid})
            print("\n[harness.gate] 闸4.5 三源核验通过。")
    return p.returncode


# ─────────────────────── 产物真实性核验 ───────────────────────
def cmd_verify_artifact(args):
    """核验成员自报"已落盘"是否属实。

    实测依据（2026-09-29）：3 名成员中多人自报"已写入 XX.md"，主理人全盘检索后
    文件根本不存在；郅作基自报门禁数字（P0=13）与独立复验（P0=136）也差一个量级。
    「智能体无法准确评估自己的工作」——落盘与计数一律机器核验，自述不作交付依据。
    """
    import hashlib
    p = os.path.abspath(args.path)
    res = {"path": p, "exists": os.path.exists(p)}
    if not res["exists"]:
        res["verdict"] = "❌ 文件不存在——成员自报不实，按反自评失真处理，退回重做"
        print(json.dumps(res, ensure_ascii=False, indent=2))
        _trace(args.workspace or os.getcwd(), load_cfg()[0], "self_report_false",
               args.actor or "member", {"path": p, "reason": "file not found"})
        return 1
    b = open(p, "rb").read()
    res.update({"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()[:16]})
    if len(b) == 0:
        res["verdict"] = "❌ 文件为空"
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1
    if args.min_bytes and len(b) < args.min_bytes:
        res["verdict"] = f"⚠ 体积 {len(b)} < 期望 {args.min_bytes}，疑似内容不完整"
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1
    if args.expect_bytes and abs(len(b) - args.expect_bytes) > max(200, args.expect_bytes * 0.2):
        res["verdict"] = (f"⚠ 体积 {len(b)} 与成员自报 {args.expect_bytes} 偏差过大，"
                          f"要求成员给出绝对路径与真实字节数")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1
    res["verdict"] = "✅ 落盘属实"
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


# ─────────────────── 文献引用预检（v3.4.2 P0-3：反假 PMID）────────────
# 背景：v3.4.2 诊断实测——cases_library 3 条 ok=true 全是 PMID:12345 假引用（假号复用 3 次）。
# dvm MD 规定"核验通过 = 三个来源至少两个命中"被击穿：ok 判定无实检无时间戳。
# 本子命令对 cases_library.json 做静态预检，发现假号模式直接拒，不依赖 PubMed 实检（联网见 P0-2 真正核验）。

import re as _re_ref
_PMID_RE = _re_ref.compile(r"^PMID:\s*(\d+)$", _re_ref.I)
_DOI_RE = _re_ref.compile(r"^(?:DOI:|https?://(?:dx\.)?doi\.org/)?\s*(10\.\d{4,}/\S+)$", _re_ref.I)
# 假号黑名单：占位号、明显测试号（按 PubMed 实测无有效对应）
_FAKE_PMIDS = {"12345", "00000", "99999", "11111", "012345"}
# 旧 cases_library "ok" 无 verified_at → 一律判 unverified 候选


def _check_one_ref(src: dict, pmid_rx=None) -> dict:
    """单条来源预检：返回 {verdict, reason, fix_hint}。
    v3.4.2 红线：ok=true 但无 verified_at → 假通过（最高优先级，先判）。
    真黑名单号（PMID:12345 等占位号）即使 ok=false 也报 fake，便于核验时挑出。
    v3.17.0：PMID 格式正则改由 yaml 提供（pmid_rx），内置正则仅作缺配置时的受控兜底。
    """
    kind = (src.get("kind") or "").lower()
    ref = (src.get("ref") or "").strip()
    has_ts = bool(src.get("verified_at"))
    ok_flag = bool(src.get("ok"))
    rx = pmid_rx or _PMID_RE
    if not kind or not ref:
        return {"verdict": "invalid", "reason": "缺 kind 或 ref",
                "fix_hint": "补 kind+ref，或改 unverified=true"}
    if ok_flag and not has_ts:
        return {"verdict": "stale_ok", "reason": "ok=true 但缺 verified_at 时间戳（v3.4.2 红线）",
                "fix_hint": "改为 ok=false + verified_at 留空，或联网实检后补 verified_at"}
    if kind == "pubmed":
        m = rx.match(ref)
        if not m:
            return {"verdict": "format_err", "reason": f"PMID 格式不合规: {ref!r}",
                    "fix_hint": "应为 PMID:<数字>，如 PMID:12345678"}
        if m.group(1) in _FAKE_PMIDS:
            return {"verdict": "fake", "reason": f"PMID:{m.group(1)} 在黑名单（占位号/测试号）",
                    "fix_hint": ("降级 unverified=true（推荐保留历史但禁用）"
                                 if not ok_flag else "联网实检替换为真实 PMID")}
        if len(m.group(1)) < 6:
            return {"verdict": "suspicious", "reason": f"PMID 长度 < 6 位（{m.group(1)}）",
                    "fix_hint": "PubMed PMID 实际多 7-8 位，过短疑为占位"}
    if kind == "doi":
        if not _DOI_RE.match(ref):
            return {"verdict": "format_err", "reason": f"DOI 格式不合规: {ref!r}",
                    "fix_hint": "应为 10.xxxx/<suffix>，可带 DOI: 前缀或 doi.org URL"}
    return {"verdict": "ok", "reason": "通过预检", "fix_hint": ""}


def _static_ref_report(cases, pmid_rx=None):
    """v3.4.3 A2：静态引用预检（自 cmd_verify_ref 抽出——--online 修复后需复跑同一逻辑）。"""
    report = {"total": len(cases), "fake": [], "stale_ok": [], "suspicious": [],
              "format_err": [], "ok": [], "fake_unverified": []}
    for c in cases:
        sid = c.get("case_id", c.get("title", "?"))
        for src in (c.get("sources") or []):
            r = _check_one_ref(src, pmid_rx)
            v = r["verdict"]
            # 已 unverified 的黑名单号不阻断（仅标出便于核验时挑出）
            if v == "fake" and not src.get("ok"):
                report["fake_unverified"].append({"case_id": sid, "ref": src.get("ref"),
                                                   "reason": r["reason"]})
                continue
            report[v].append({"case_id": sid, "ref": src.get("ref"),
                              "reason": r["reason"]})
    return report


def _esearch_url(base, db, pmid, api_key=None):
    """拼 esearch URL（api_key 非空时附加 &api_key=...）。"""
    url = f"{base}?db={db}&term={pmid}%5Buid%5D&retmode=json"
    if api_key:
        url += f"&api_key={api_key}"
    return url


def _classify_net_error(exc):
    """把网络异常分成两类：rate_limit（明确的速率限制/封禁）/ network（其它）。

    NCBI 封禁的两种表现：HTTP 403（Access Denied 页面）或 HTTP 429（Too Many
    Requests）——都是明确的速率限制信号；部分网络路径下同一封禁表现为 SSL EOF
    （URLError），那类无法单次判定，靠"连续失败次数"阈值来怀疑（见 suspect_threshold）。
    """
    code = getattr(exc, "code", None)
    if code in (403, 429):
        return "rate_limit"
    return "network"


def pmid_existence_check(pmids, endpoint=None, db="pubmed", timeout=15, sleep=0.4,
                         api_key=None, max_retries=3, backoff_base=2.0,
                         backoff_cap=30.0, suspect_threshold=2, on_alarm=None,
                         abort_batch_on_rate_limit=True):
    """PubMed esearch 联网确认 PMID 是否**真实存在**（v3.17.0：参数化 + 退避）。

    返回 {pmid: True/False/None}——True=存在 False=esearch 无记录 None=网络失败。
    **False 与 None 必须分开计数**：False=证伪（该号根本不存在，是数据错）；
    None=没查到（网络故障/被封禁，是环境问题）。二者都**不得**被当作"已验证"，
    但处置不同，故返回值保留三态而不是布尔。

    v3.17.0 收尾（治 NCBI abuse 封禁）：
      · api_key：有 key 时请求带 &api_key=（NCBI 限速 3→10 req/s）。
        ⚠ **key 真值只从环境变量读**（调用方解析 yaml#…pubmed.api_key_env 得到变量名），
          本函数只接收已取到的值，**绝不**把 key 写进任何日志/报告/URL 输出。
      · 退避：遇 403/429（明确的速率限制）或连续失败达 suspect_threshold
        （疑似封禁，如 SSL EOF）→ **指数退避重试**，且**每次退避都显式告警**
        （on_alarm 回调；默认打印到 stderr）——**不静默重试到超时**。
      · 退避耗尽 → 该 PMID 记 None（网络失败），由上层计入 network_error 并阻断。
      · 熔断（abort_batch_on_rate_limit=True，默认开）：**某个 PMID 因速率限制
        重试耗尽 = 端点/限速对整批都不可用**，此时**中止本批剩余 PMID 的实查**
        （不再发请求，剩余全部记 None）——否则封禁时每条 PMID 都要赔上
        2+4+8 秒退避，整批清单会拖到无法忍受。被中止的条数**显式告警**，
        上层按 network_error 计数 → fail-closed，不静默。

    请求间 sleep（限速，NCBI 无 key 3 req/s）；None 不参与写回判定（防半核验落盘）。
    """
    import urllib.request as _u
    out = {}
    base = endpoint or "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"

    def _alarm(msg):
        if on_alarm:
            on_alarm(msg)
        else:
            print(msg, file=sys.stderr)

    consecutive_fail = 0
    aborted = False
    pmids = list(pmids)
    for idx, pmid in enumerate(pmids):
        if aborted:
            out[pmid] = None
            continue
        attempt = 0
        while True:
            try:
                url = _esearch_url(base, db, pmid, api_key)
                with _u.urlopen(url, timeout=timeout) as resp:
                    j = json.loads(resp.read().decode("utf-8"))
                ids = (j.get("esearchresult") or {}).get("idlist") or []
                out[pmid] = str(pmid) in [str(x) for x in ids]
                consecutive_fail = 0
                break
            except Exception as e:
                kind = _classify_net_error(e)
                consecutive_fail += 1
                suspected = (kind == "network"
                             and consecutive_fail >= max(1, int(suspect_threshold)))
                if kind == "rate_limit" or suspected:
                    reason = ("HTTP %s（NCBI 速率限制/封禁）" % getattr(e, "code", "?")
                              if kind == "rate_limit"
                              else "连续 %d 次连接失败（疑似触发 NCBI 速率限制）" % consecutive_fail)
                    if attempt < max_retries:
                        delay = min(backoff_base * (2 ** attempt), backoff_cap)
                        _alarm(f"⚠ 疑似触发 NCBI 速率限制（{reason}）：PMID:{pmid} "
                               f"第 {attempt + 1} 次请求失败，{delay:.1f}s 后指数退避重试"
                               f"（退避期间**不算已验证**；退避耗尽即记网络失败）")
                        time.sleep(delay)
                        attempt += 1
                        continue
                    _alarm(f"⛔ PMID:{pmid} 因速率限制连续失败 {attempt + 1} 次，退避重试耗尽"
                           f"（{reason}）——记为网络失败，**不计入已验证**；"
                           f"建议配 NCBI_API_KEY 环境变量或放慢节奏重跑")
                    out[pmid] = None
                    if abort_batch_on_rate_limit:
                        aborted = True
                        rest = len(pmids) - idx - 1
                        if rest:
                            _alarm(f"⛔ 已因速率限制中止本批剩余 {rest} 条 PMID 的实查"
                                   f"（不再发请求，全部记为网络失败）——"
                                   f"端点/限速对整批不可用，继续跑只会把每条都赔上退避时间")
                    break
                out[pmid] = None
                break
        if sleep and not aborted:
            time.sleep(sleep)  # NCBI 限速（无 key 3 req/s / 有 key 10 req/s）
    return out


def _resolve_api_key(tsc=None, alarms=None):
    """按 yaml 指定的**环境变量名**取 NCBI API key（真值只从环境读，绝不落盘）。

    yaml 里只放变量名（source_verification.pubmed.api_key_env），本函数读
    os.environ。**返回的 key 不得写进任何日志/报告**——调用方只把它交给
    pmid_existence_check 拼 URL。

    返回 (key, 说明文字)：说明文字供调用方显式告警"用没用 key"（没 key 是
    **已知环境约束**，必须让使用者知道，否则批量清单跑不完会被当成 bug）。
    """
    spec = ((tsc or {}).get("source_verification") or {}).get("pubmed") or {}
    env_name = str(spec.get("api_key_env") or "").strip()
    if not env_name:
        return "", ("ℹ 未配置 NCBI API key（yaml 未设 api_key_env）——按匿名限速 3 req/s 跑，"
                    "批量清单易触发 NCBI 封禁，建议分批+批间留间隔")
    key = os.environ.get(env_name, "").strip()
    if not key:
        return "", (f"ℹ 未取到 NCBI API key（环境变量 {env_name} 未设置）——按匿名限速 3 req/s 跑，"
                    f"批量清单易触发 NCBI 封禁，建议分批+批间留间隔")
    return key, f"ℹ 已启用 NCBI API key（取自环境变量 {env_name}，限速 10 req/s）"


# v3.31.3 方案A（B1.4 诊断订正）：此处原有零引用的 `_pmid_online_check` 薄封装，已按死代码删除。
# 「闸4.5 从不联网验 PMID」是 v3.11 的历史状态，v3.17.0 起已不成立：
#   · 裁判侧 verify_deck.py#three_source_check → kernel.pmid_existence_check(...)
#     （端点 / 时限 / 限速由 _esearch_params(tsc) 从 yaml 取，非默认参数）
#   · 编排侧 cmd_verify_ref --online → pmid_existence_check(...)（带同一组参数）
# ⇒ 把这个不带参数的薄封装「接回闸里」反而会丢掉 yaml 参数、降低核验强度；
#   正确处置是删除死封装，并由 test_plan_a_red.py 守护上述真实接线不被回退。


# ══════════════ v3.17.0 三源核验内核（存在性 / 格式 三档判定）══════════════
# 唯一实现点：verify_deck.py#three_source_check（裁判侧执行）与
#   harness.py#cmd_verify_ref（编排侧查询/写回）共用，避免同型逻辑两处各写一份
#   （"同一判据两处各写"是本包反复出现的缺陷类型）。
#
# 为什么必须重做判定口径（v3.17.0 独立诊断组实跑攻击复现）：
#   原判据 = `any(src.get("ok") is True for src in sources)` —— **自报布尔值**，
#   零存在性校验。攻击：造 3 条来源（不存在的 PMID + 不存在的 ISBN + 不存在的 GB），
#   把 ok 写成 true → 闸4.5 输出 pass_rate=1.0 / verdict=pass / exit 0；
#   交叉核验该 PMID 在 PubMed esearch count=0（根本不存在）。
#   ⇒ 判据必须从"自报"改为"实查"，且**查得到才算通过，查不到更不算通过**。
#
# 三档语义（唯一源 = config/domain_config.yaml#three_source_check.tiers）：
#   existence_verified 存在性已验证 —— 联网实查命中（当前仅 pubmed 具备该能力）
#   format_only        仅格式合规   —— 校验位/编号格式通过，**未验证存在性**
#   unverifiable       不可核验     —— 无核验器 / 格式不过 / 联网失败
# 硬约束：判定**不读 src.ok / src.verified_at**——自报布尔值不构成证据。

TIER_EXISTENCE = "existence_verified"    # 存在性已验证
TIER_FORMAT = "format_only"              # 仅格式合规（未验证存在性）
TIER_UNVERIFIABLE = "unverifiable"       # 不可核验
# 档位排序：同一 kind 下取"档位最高"的一条作为该类来源的代表
_TIER_RANK = {"existence_verified": 4, "format_only": 3, "unverifiable": 2}


# v3.17.0 收尾：**决策键**（缺了就不能继续判）vs 装饰键（缺了只影响显示）
#   口径与包内既有查询者 _load_three_source_thresholds() 一致：「缺值不补内置值」。
_DECISION_KEYS = ("sample_rate", "pass_threshold", "required_kinds",
                  "required_existence_verified", "network_failure_policy")


def load_three_source_config():
    """读 config/domain_config.yaml#three_source_check **全段**（v3.17.0）。

    缺键策略：逐键退回内置最小集并**显式告警**（不静默）。
    ⚠ 本函数**不做进程内缓存**：本包反复吃过"改配置不生效"的亏（进程内缓存会让
      长驻进程读到过期阈值），故每次调用都重新读盘。
    ⚠ **yaml 的键全量覆盖**（不只兜底集里那几个）：否则本版新增的子键
      （如 sources[].label、source_verification.pubmed.api_key_env）会被兜底集
      静默丢掉——"配了但代码读不到" = 同型静默失效。
    """
    defaults = {
        "enabled": True,
        "sample_rate": 0.1,
        "pass_threshold": 0.8,
        "sample_seed": None,
        "sources": [],
        "tiers": {"existence_verified": "存在性已验证",
                  "format_only": "仅格式合规",
                  "unverifiable": "不可核验"},
        "required_kinds": ["pubmed", "textbook", "regulation"],
        "required_existence_verified": 1,
        "network_failure_policy": "block",
        "source_verification": {},
        "format_rules": {},
    }
    out = dict(defaults)
    try:
        import yaml
        with open(_DOMAIN_CFG, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        tsc = cfg.get("three_source_check") or {}
        if not tsc:
            print(f"⚠ {_DOMAIN_CFG}#three_source_check 缺失或为空——退回内置三档判定集"
                  f"（改配置不会生效）", file=sys.stderr)
            return out
        # yaml 全量覆盖（新增子键不会被兜底集吞掉）
        for k, v in tsc.items():
            out[k] = v
        # v3.17.0 收尾（同 guard.yaml 的"缺键即红"标准 + 与包内既有查询者口径对齐）：
        #   **决策键缺失不再补内置值**——补了 = yaml 那份成装饰品（检查照跑、没消费配置）。
        #   决策键缺 → 置 None + 显式告警，由闸4.5 判"护栏缺失"并 fail-closed；
        #   纯装饰键（tiers 中文名等）保留兜底，不影响判定。
        for k in defaults:
            if k in tsc:
                continue
            if k in _DECISION_KEYS:
                out[k] = None
                print(f"⛔ {_DOMAIN_CFG}#three_source_check.{k} 未配置——该护栏实际不存在，"
                      f"**不补内置值**（补了 yaml 就成装饰品：检查照跑、但没消费配置）。"
                      f"闸4.5 将判「护栏缺失」并阻断，请补齐该键。", file=sys.stderr)
            else:
                print(f"⚠ {_DOMAIN_CFG}#three_source_check.{k} 未配置——退回内置值 "
                      f"{defaults[k]!r}（仅影响显示文案，不影响判定）", file=sys.stderr)
        return out
    except Exception as e:
        print(f"⚠ {_DOMAIN_CFG}#three_source_check 读取失败（{e}）——退回内置三档判定集"
              f"（改配置不会生效）", file=sys.stderr)
        return out


def _esearch_params(tsc=None):
    """从 yaml 取 esearch 调用参数（端点/库/时限/限速/退避），两个调用方共用。

    v3.17.0 收尾：有 NCBI key 时用更快的限速（10 req/s 上限内），无 key 用
    匿名限速（3 req/s 上限内，默认 0.4s **不调慢**）。
    """
    spec = ((tsc or {}).get("source_verification") or {}).get("pubmed") or {}
    key, note = _resolve_api_key(tsc)
    sleep = float(spec.get("rate_limit_sleep_with_key") or 0.11) if key \
        else float(spec.get("rate_limit_sleep") or 0.4)
    return {
        "endpoint": spec.get("endpoint"),
        "db": spec.get("db") or "pubmed",
        "timeout": float(spec.get("timeout_seconds") or 15),
        "sleep": sleep,
        "api_key": key,
        "max_retries": int(spec.get("max_retries", 3)),
        "backoff_base": float(spec.get("backoff_base", 2.0)),
        "backoff_cap": float(spec.get("backoff_cap", 30.0)),
        "suspect_threshold": int(spec.get("suspect_threshold", 2)),
        "abort_batch_on_rate_limit": bool(spec.get("abort_batch_on_rate_limit", True)),
        "note": note,
    }


def _source_labels(tsc=None):
    """kind → 来源类型显示名（读 yaml#three_source_check.sources[*].label）。

    v3.17.0 收尾：这三个 label 此前是"配了无人读"的死配置键（体检第 18 项 INFO）。
    现由报告真正消费——来源定档时带上显示名，报告里直接显示
    「PubMed 检索（PMID）」而不是裸 kind。改 label 会真实改变报告输出。
    """
    out = {}
    for s in ((tsc or {}).get("sources") or []):
        if isinstance(s, dict) and s.get("kind"):
            out[str(s["kind"])] = str(s.get("label") or s["kind"])
    return out


def _pmid_regex(tsc=None):
    """取 PMID 格式正则（唯一源 = yaml#three_source_check.format_rules.pmid）。

    yaml 未配该项时退回既有内置正则 `_PMID_RE` 并**显式告警**（受控逃生舱），
    不用"猜一个"的新正则——两份正则并存 = 同型双声明缺陷。
    """
    rules = ((tsc or {}).get("format_rules") or {})
    pat = rules.get("pmid")
    if not pat:
        return _PMID_RE
    try:
        return _re_ref.compile(pat)
    except Exception as e:
        print(f"⚠ yaml#three_source_check.format_rules.pmid 非法（{e}）——退回内置正则",
              file=sys.stderr)
        return _PMID_RE


def isbn_checksum_ok(code):
    """ISBN 校验位算法（ISBN-10 / ISBN-13）——**确定性结构校验**，不是存在性验证。

    ISBN-10：前 9 位权重 10..2，末位校验位权重 1（X 表示 10），和 % 11 == 0
    ISBN-13：权重 1/3 交替，和 % 10 == 0
    长度不受支持或含非数字 → False（不猜、不折算）。
    """
    c = re.sub(r"[^0-9Xx]", "", (code or ""))
    if len(c) == 10:
        if not c[:9].isdigit():
            return False
        s = sum((10 - i) * int(ch) for i, ch in enumerate(c[:9]))
        chk = 10 if c[9] == "X" else (int(c[9]) if c[9].isdigit() else -1)
        return chk >= 0 and (s + chk) % 11 == 0
    if len(c) == 13:
        if not c.isdigit():
            return False
        s = sum(int(ch) * (1 if i % 2 == 0 else 3) for i, ch in enumerate(c))
        return s % 10 == 0
    return False


def _compile_rule(pattern, key):
    """编译 yaml 规则表里的正则；缺失/非法 → (None, 原因)。

    刻意**不内置正则兜底**：内置兜底 = 又一份"看起来生效其实没生效"的声明，
    且 yaml 与代码两份正则会漂移。缺规则 → 该 kind 判「不可核验」并显式告警。

    ⚠ 传入的是**已取出的规则字符串**（调用点用 rules.get("<键>") 取），
      这样"该规则有代码读取者"能被体检第 18 项的 AST 判据真实识别到。
    """
    if not pattern:
        return None, f"未配置 {key} 规则"
    try:
        return _re_ref.compile(pattern), ""
    except Exception as e:
        return None, f"{key} 规则非法（{e}）"


def collect_pending_pmids(cases, tsc=None):
    """收集需要联网实查的 PMID 列表（去重、保序）。

    只收 kind=pubmed、PMID 格式可解析、且不在静态黑名单（占位号/测试号）里的号。
    黑名单号静态即可判"假"，不必浪费一次网络请求。
    """
    rx = _pmid_regex(tsc)
    out, seen = [], set()
    for c in (cases or []):
        for src in ((c or {}).get("sources") or []):
            if str((src or {}).get("kind") or "").strip().lower() != "pubmed":
                continue
            m = rx.match(str((src or {}).get("ref") or "").strip())
            if not m:
                continue
            pmid = m.group(1)
            if pmid in _FAKE_PMIDS or pmid in seen:
                continue
            seen.add(pmid)
            out.append(pmid)
    return out


def _net_fetch(url, spec, want_json=False):
    """带重试/退避/限速的联网抓取（v3.17.0 B3-3：textbook/regulation 存在性核验用）。

    纪律（与 pubmed 通道一致）：
      · 超时 / 重试次数 / 退避基数 / 限速间隔**全部从 yaml 读**，代码不内置 —— 内置兜底
        = 又一份"看起来生效其实没生效"的声明（本包宪法）。
      · 失败**不静默**：返回 (None, 错误串)，由调用方决定退 format_fallback 还是
        判 network_error（fail-closed），绝不假装"没查到 = 不存在"（未命中 ≠ 证伪）。

    Args:
        url: 完整 URL（已由调用方按 yaml 模板拼好）
        spec: yaml#source_verification.<kind> 全段（取 timeout/retry/backoff/rate_limit）
        want_json: True = 解析为 JSON 返回 dict；False = 返回原始 bytes

    Returns:
        (data, err)：成功时 err=None；失败时 data=None 且 err 为可读原因
    """
    import time as _t
    import json as _json

    timeout = float(spec.get("timeout_seconds") or 25)
    max_retries = int(spec.get("max_retries") or 2)
    backoff_base = float(spec.get("backoff_base") or 3.0)
    backoff_cap = float(spec.get("backoff_cap") or 20.0)
    rate_sleep = float(spec.get("rate_limit_sleep") or 0)

    last_err = None
    for attempt in range(max_retries + 1):
        if rate_sleep and attempt > 0:
            _t.sleep(rate_sleep)          # 实测 opac.nlc.cn 连发即被限速 ⇒ 请求间必须睡
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0 (harness-three-source-verify)"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            if want_json:
                return _json.loads(raw.decode("utf-8", "replace")), None
            return raw, None
        except Exception as e:            # 网络类失败：退避后重试，不做语义判定
            last_err = f"{type(e).__name__}: {e}"
            if attempt < max_retries:
                _t.sleep(min(backoff_base * (2 ** attempt), backoff_cap))
    return None, last_err


def _verify_isbn_checksum(ref, res, rules, tiers):
    """ISBN 校验位（确定性结构校验）——**仅格式合规**，不代表书存在。"""
    rx, err = _compile_rule(rules.get("isbn_candidate"), "isbn_candidate")
    if rx is None:
        res["reason"] = f"ISBN 校验不可用：{err}"
        return res
    norm = re.sub(r"[^0-9Xx]", "", ref)
    m = rx.search(norm)
    if not m:
        res["reason"] = f"未找到 ISBN 号：{ref!r}"
        return res
    code = m.group(0)
    if isbn_checksum_ok(code):
        res["tier"] = TIER_FORMAT
        res["tier_label"] = tiers.get(TIER_FORMAT) or "仅格式合规"
        res["reason"] = f"ISBN 校验位通过：{code}（**仅格式合规，未验证存在性**）"
    else:
        res["reason"] = f"ISBN 校验位不通过：{code}"
    return res


def _verify_gb_number_format(ref, res, rules, tiers):
    """国标/公告编号格式（确定性结构校验）——**仅格式合规**，不代表标准存在。"""
    rx, err = _compile_rule(rules.get("gb_number"), "gb_number")
    rx2, err2 = _compile_rule(rules.get("announcement_no"), "announcement_no")
    if rx is None and rx2 is None:
        res["reason"] = f"国标编号校验不可用：{err or err2}"
        return res
    if (rx and rx.search(ref)) or (rx2 and rx2.search(ref)):
        res["tier"] = TIER_FORMAT
        res["tier_label"] = tiers.get(TIER_FORMAT) or "仅格式合规"
        res["reason"] = f"编号格式合规：{ref!r}（**仅格式合规，未验证存在性**）"
    else:
        res["reason"] = f"国标/公告编号格式不合规：{ref!r}"
    return res


def _verify_isbn_online(ref, res, spec, rules, tiers, tsc):
    """textbook 存在性核验（v3.17.0 B3-3 实现）：按 yaml 的 endpoints 逐个实查。

    判定纪律（**不能核验的字段不得计入已验证**）：
      · 任一端点**命中** → 存在性已验证（该 ISBN 在该书目库中存在）
      · 两端点**均未命中** → 判「不可核验」+ 显式告警，**不判证伪**
        （未命中只说明"这两个库覆盖里没有"，不等于"这本书不存在"——
         实测 OpenLibrary 对中文教材覆盖稀疏，国图才覆盖中文书目）
      · 网络失败 → 退 format_fallback（校验位），仍不计入已验证 + 显式告警
    """
    rx, err = _compile_rule(rules.get("isbn_candidate"), "isbn_candidate")
    if rx is None:
        res["reason"] = f"ISBN 候选正则不可用：{err}"
        return res
    norm = re.sub(r"[^0-9Xx]", "", ref)
    m = rx.search(norm)
    if not m:
        res["reason"] = f"未找到 ISBN 号：{ref!r}（无法联网核验）"
        return res
    code = m.group(0)

    endpoints = spec.get("endpoints") or []
    if not endpoints:
        res["reason"] = "yaml#source_verification.textbook.endpoints 为空（无法联网核验）"
        return _verify_isbn_checksum(ref, res, rules, tiers)

    hits, misses, neterr = [], [], []
    for ep in endpoints:
        url_tpl = ep.get("url") or ""
        if "{isbn}" not in url_tpl:
            misses.append(f"{ep.get('id')}: url 模板缺 {{isbn}} 占位")
            continue
        url = url_tpl.replace("{isbn}", code)
        if str(ep.get("method") or "GET").upper() != "GET":
            misses.append(f"{ep.get('id')}: 暂只支持 GET")
            continue
        want_json = bool(ep.get("json_hit_path"))
        data, e = _net_fetch(url, spec, want_json=want_json)
        if e is not None:
            neterr.append(f"{ep.get('id')}: {e}")
            continue
        # 命中判据：JSON 端点看 json_hit_path 数值；HTML 端点看"未命中固定文案"
        if want_json:
            path = str(ep.get("json_hit_path") or "")
            cur = data
            for part in path.split("."):
                cur = (cur or {}).get(part) if isinstance(cur, dict) else None
            try:
                val = float(cur or 0)
            except (TypeError, ValueError):
                val = 0.0
            if val >= float(ep.get("json_hit_min") or 1):
                hits.append(ep.get("id"))
            else:
                misses.append(ep.get("id"))
        else:
            blob = data or b""
            absent = str(ep.get("absent_marker") or "")
            min_bytes = int(ep.get("min_hit_bytes") or 0)
            text = blob.decode("utf-8", "replace")
            # 二级判据（实测）：命中页显著大于未命中页；未命中页含固定文案
            if absent and absent not in text and len(blob) >= min_bytes:
                hits.append(ep.get("id"))
            else:
                misses.append(ep.get("id"))

    if hits:
        res["tier"] = TIER_EXISTENCE
        res["tier_label"] = tiers.get(TIER_EXISTENCE) or "存在性已验证"
        res["verified_by"] = hits
        res["reason"] = (f"ISBN:{code} 联网实查命中端点 {hits}（存在性已验证；"
                         f"未命中端点 {misses or '无'}）")
        return res

    if neterr and not misses:
        # 全部端点网络失败 → 退格式校验（仍不计入已验证），fail-closed 不谎报
        res["network_error"] = True
        out = _verify_isbn_checksum(ref, res, rules, tiers)
        out["reason"] = (f"联网核验失败（{'; '.join(neterr)}）——退回格式校验；"
                         f"**不计入已验证**")
        return out

    # 均未命中：不判证伪（覆盖不足 ≠ 书不存在）
    res["tier"] = TIER_UNVERIFIABLE
    res["tier_label"] = tiers.get(TIER_UNVERIFIABLE) or "不可核验"
    res["reason"] = (f"ISBN:{code} 在 {misses} 均未命中——**不判证伪**"
                     f"（未命中只说明这些库覆盖里没有，不等于书不存在）"
                     f"；网络异常：{'; '.join(neterr) or '无'}")
    return res


def _verify_gb_online(ref, res, spec, rules, tiers, tsc):
    """regulation 存在性核验（v3.17.0 B3-3 实现）：查全国标准信息公共服务平台。

    实测语义（**必须按实测实现，不得想当然**）：
      · 检索按**标准号前缀**匹配，不是"号-年"精确匹配：查「GB 10648」会同时返回
        GB 10648-1999[废止] 与 GB 10648-2013[现行]
      · 返回的 C_STD_CODE 夹 `<sacinfo>` 标记，比对前须剥
      · 只覆盖国家标准（GB/GB-T）；行业标准（NY/T 等）与公告号实测 total=0
        ⇒ 非国标号不走此端点，退格式校验并显式登记为「人工核验项」

    判定：
      · 命中且号+年份完全一致 → 存在性已验证（附 STATE/发布日期/实施日期）
      · 命中但只同号不同年 → 仅格式合规 + 告警（该号存在，但此年份版本未登记）
      · STATE 为废止/被代替 → 仍判存在，但置 state_warning（引用已废止标准是真错误）
      · 网络失败 / 非国标 → 退 gb_number_format（不计入已验证）
    """
    endpoint = spec.get("endpoint") or ""
    if not endpoint:
        res["reason"] = "yaml#source_verification.regulation.endpoint 缺失"
        return _verify_gb_number_format(ref, res, rules, tiers)

    rx, err = _compile_rule(rules.get("gb_number"), "gb_number")
    if rx is None:
        res["reason"] = f"国标编号正则不可用：{err}"
        return res
    m = rx.search(ref)
    if not m:
        # 非 GB 国标号（行业标准 NY/T、SN/T，或公告号）→ 该端点**不覆盖**（实测 total=0），
        # 判「不可核验」并显式登记为人工核验项；不得拿"格式不合规"误导——
        # 它格式是合规的，只是本端点查不到（实测特性，非编号错误）。
        out = _verify_gb_number_format(ref, res, rules, tiers)
        ann_rx, _ = _compile_rule(rules.get("announcement_no"), "announcement_no")
        is_ann = bool(ann_rx and ann_rx.search(ref))
        note = "公告号" if is_ann else "非 GB 国标号（行业标准/其它编号体系）"
        if out.get("tier") == TIER_FORMAT:
            out["reason"] += (f"；⚠ {note}——国标平台不覆盖，"
                              f"**列入人工核验项**（不等于编号错误）")
        else:
            out["tier"] = TIER_UNVERIFIABLE
            out["tier_label"] = tiers.get(TIER_UNVERIFIABLE) or "不可核验"
            out["reason"] = (f"{note}：{ref!r}——国标平台不覆盖（实测 total=0），"
                             f"**列入人工核验项**")
        return out
    std_no = m.group(0)

    import urllib.parse as _up
    q = _up.quote(std_no)
    url = f"{endpoint}?{spec.get('query_param') or 'searchText'}={q}" \
          f"&current=1&size={int(spec.get('page_size') or 10)}"
    data, e = _net_fetch(url, spec, want_json=True)
    if e is not None:
        res["network_error"] = True
        out = _verify_gb_number_format(ref, res, rules, tiers)
        out["reason"] = (f"国标平台联网失败（{e}）——退回格式校验；**不计入已验证**")
        return out

    rows = (data or {}).get("rows") or []
    try:
        total = float((data or {}).get("total") or 0)
    except (TypeError, ValueError):
        total = 0.0
    if total < float(spec.get("json_hit_min") or 1) or not rows:
        out = _verify_gb_number_format(ref, res, rules, tiers)
        if out.get("tier") == TIER_FORMAT:
            out["reason"] += f"；国标平台未登记 {std_no}（人工核验项）"
        return out

    # 剥 <sacinfo> 标记后比对"号+年份完全一致"
    strip_rx = spec.get("strip_markers") or "<sacinfo>|</sacinfo>"
    def _norm_code(s):
        s = re.sub(strip_rx, "", str(s or ""))
        return re.sub(r"[\s\-—]", "", s).upper()

    want = _norm_code(std_no)
    exact = None
    for r in rows:
        if _norm_code(r.get(spec.get("field_code") or "C_STD_CODE")) == want:
            exact = r
            break

    if exact is None:
        res["tier"] = TIER_FORMAT
        res["tier_label"] = tiers.get(TIER_FORMAT) or "仅格式合规"
        codes = [_norm_code(r.get(spec.get("field_code") or "C_STD_CODE")) for r in rows]
        res["reason"] = (f"国标平台命中同号不同年：{std_no} 未完全匹配，命中 {codes}"
                         f"——**仅格式合规**（该号存在，此年份版本未登记）")
        return res

    state = str(exact.get(spec.get("field_state") or "STATE") or "").strip()
    res["tier"] = TIER_EXISTENCE
    res["tier_label"] = tiers.get(TIER_EXISTENCE) or "存在性已验证"
    res["verified_by"] = ["std_samr_gov_cn"]
    res["std_state"] = state
    res["std_name"] = exact.get(spec.get("field_name") or "C_C_NAME")
    res["std_issue_date"] = exact.get(spec.get("field_issue_date") or "ISSUE_DATE")
    res["std_act_date"] = exact.get(spec.get("field_act_date") or "ACT_DATE")
    res["reason"] = (f"国标平台命中 {std_no}（STATE={state}｜"
                     f"{res['std_name']}｜实施 {res['std_act_date']}）")
    if state and state not in ("现行", "即将实施"):
        # 引用已废止/被代替标准是真错误——此前格式校验完全查不出来
        res["state_warning"] = True
        res["reason"] += f"；⚠ **该标准已 {state}——引用它是真错误**"
    return res


def classify_source(src, tsc=None, online=None):
    """给**单条来源**定档 → {kind, ref, tier, tier_label, reason, refuted, network_error}。

    ⚠ 判定**不读 src.ok / src.verified_at**：那是自报值，v3.17.0 实测可被纯编造骗过。
      · existence_verified 只能由**联网实查命中**得到；
      · format_only 由确定性结构校验得到（ISBN 校验位 / 国标编号格式），**不代表存在**；
      · 联网失败（None）既不是"已验证"也不是"证伪"，单列 network_error 并告警。
    """
    online = online or {}
    src = src or {}
    kind = str(src.get("kind") or "").strip().lower()
    ref = str(src.get("ref") or "").strip()
    tsc = tsc or {}
    sv = (tsc.get("source_verification") or {})
    rules = (tsc.get("format_rules") or {})
    tiers = (tsc.get("tiers") or {})
    labels = _source_labels(tsc)
    res = {"kind": kind, "label": labels.get(kind) or kind, "ref": ref,
           "tier": TIER_UNVERIFIABLE,
           "tier_label": tiers.get(TIER_UNVERIFIABLE) or "不可核验",
           "reason": "", "refuted": False, "network_error": False}
    if not kind or not ref:
        res["reason"] = "缺 kind 或 ref"
        return res
    spec = (sv.get(kind) or {})
    mode = spec.get("mode")
    if not mode:
        res["reason"] = f"kind={kind} 无核验器（yaml#source_verification 未配该 kind）"
        return res

    if mode == "online_esearch":
        rx = _pmid_regex(tsc)
        m = rx.match(ref)
        if not m:
            res["reason"] = f"PMID 格式不合规：{ref!r}"
            return res
        pmid = m.group(1)
        if pmid in _FAKE_PMIDS:
            res["reason"] = f"PMID:{pmid} 在静态黑名单（占位号/测试号）"
            return res
        if pmid not in online:
            res["reason"] = f"PMID:{pmid} 未纳入本批联网核验（无实查结论）"
            return res
        verdict = online[pmid]
        if verdict is True:
            res["tier"] = TIER_EXISTENCE
            res["tier_label"] = tiers.get(TIER_EXISTENCE) or "存在性已验证"
            res["reason"] = f"PubMed esearch 命中 PMID:{pmid}（实查存在）"
        elif verdict is False:
            res["refuted"] = True
            res["reason"] = f"PubMed esearch 无此记录：PMID:{pmid}（实查**不存在**）"
        else:
            res["network_error"] = True
            res["reason"] = f"PMID:{pmid} 联网核验失败（网络/端点异常，未取得结论）"
        return res

    if mode == "isbn_online":
        # v3.17.0 B3-3：由"仅格式合规"升级为"可实查存在性"；失败退 format_fallback
        return _verify_isbn_online(ref, res, spec, rules, tiers, tsc)

    if mode == "gb_online":
        # v3.17.0 B3-3：由"仅格式合规"升级为"可实查存在性 + 现行状态"；失败退 format_fallback
        return _verify_gb_online(ref, res, spec, rules, tiers, tsc)

    if mode == "isbn_checksum":
        return _verify_isbn_checksum(ref, res, rules, tiers)

    if mode == "gb_number_format":
        return _verify_gb_number_format(ref, res, rules, tiers)

    # ── v3.23.1 W3：未知 mode **显式告警到 stderr**（不改变判定）─────────
    # 背景（第三轮盘点）：此分支行为本身是 **fail-closed 正确设计**——
    #   res 默认 tier=TIER_UNVERIFIABLE，不可核验档不计入已验证 ⇒ 案例判否，不静默放行。
    #   但 reason 只进了返回结构，**stderr 无声**：若将来有人在 yaml 里新增 mode 名
    #   却拼错（如 online_e_search），所有该类来源会**全部静默落不可核验档**，
    #   三源核验整批判否——人要到案例清单里逐条翻 reason 才能发现根因是拼错 mode。
    # 修法：判定的 fail-closed 语义不动；补一条 stderr 告警，
    #   让「配置声明了脚本不认识的 mode」在命令输出层**第一眼可见**。
    #   已登记的合法 mode 集合 = 本函数上方各分支（online_esearch / isbn_online /
    #   gb_online / isbn_checksum / gb_number_format）。
    print(f"⚠ three_source_check：kind={kind} 声明的核验方式 mode={mode!r} 未实现——"
          f"该来源按「不可核验」处理（fail-closed）。\n"
          f"   → 合法 mode：online_esearch / isbn_online / gb_online / "
          f"isbn_checksum / gb_number_format；请核对 "
          f"config/domain_config.yaml#three_source_check.source_verification 的拼写。",
          file=sys.stderr)
    res["reason"] = f"kind={kind} 的核验方式 mode={mode!r} 未实现——判「不可核验」"
    return res


def verify_three_source_case(case, tsc=None, online=None):
    """给**单案例**定档 → 案例级判定（口径见下，唯一源 = yaml#three_source_check）。

    判定口径：
      ① required_kinds 里每一类都须有 1 条达到「存在性已验证」或「仅格式合规」的来源
         （格式不过 / 无核验器 / 联网失败都不算该类已提供）——堵死"只留 1 条来源也能过"；
      ② 其中至少 required_existence_verified 条达到「存在性已验证」（"仅格式合规"不计入）；
      ③ 被实查**证伪**的来源若承担该类职责 → 案例判否（明示原因，不静默）；
      ④ 联网核验**失败** → 案例判「未取得结论」，不得计为已验证。
    """
    tsc = tsc or {}
    online = online or {}
    case = case or {}
    sources = case.get("sources") or []
    per_src = [classify_source(s, tsc, online) for s in sources]
    kinds_cfg = tsc.get("required_kinds") or []
    try:
        need_exist = int(tsc.get("required_existence_verified", 1))
    except Exception:
        need_exist = 1
    kind_status = {}
    for k in kinds_cfg:
        cands = [r for r in per_src if r["kind"] == k]
        if not cands:
            kind_status[k] = {"status": "missing", "reason": f"无 {k} 类来源",
                              "label": _source_labels(tsc).get(k) or k,
                              "ref": "", "refuted": False, "network_error": False}
            continue
        best = max(cands, key=lambda r: _TIER_RANK.get(r["tier"], 0))
        st = {"status": best["tier"], "reason": best["reason"], "ref": best["ref"],
              "label": best.get("label") or k,
              "refuted": best["refuted"], "network_error": best["network_error"]}
        if best["refuted"]:
            st["status"] = "refuted"
        elif best["network_error"]:
            st["status"] = "network_error"
        kind_status[k] = st
    exist_count = sum(1 for r in per_src if r["tier"] == TIER_EXISTENCE)
    refuted_all = [r for r in per_src if r["refuted"]]
    net_err_all = [r for r in per_src if r["network_error"]]
    bad_kinds = [k for k, v in kind_status.items()
                 if v["status"] in ("missing", TIER_UNVERIFIABLE, "refuted", "network_error")]
    if net_err_all:
        verdict = "network_incomplete"
    elif any(v["status"] == "refuted" for v in kind_status.values()):
        verdict = "refuted"
    elif bad_kinds:
        verdict = "insufficient_sources"
    elif exist_count < need_exist:
        verdict = "not_existence_verified"
    else:
        verdict = "pass"
    return {
        "case_id": case.get("case_id"),
        "title": case.get("title"),
        "deck_path": case.get("deck_path"),
        "verdict": verdict,
        "existence_verified": exist_count,
        "format_only": sum(1 for r in per_src if r["tier"] == TIER_FORMAT),
        "unverifiable": sum(1 for r in per_src if r["tier"] == TIER_UNVERIFIABLE),
        "refuted": len(refuted_all),
        "network_error": len(net_err_all),
        "kind_status": kind_status,
        "sources": per_src,
    }


def cmd_verify_ref(args):
    """v3.4.2 P0-3（v3.4.3 A2 增强）：cases_library.json 文献引用预检。
    默认：静态预检（假 PMID/格式错/缺时间戳红线），只读。
    --online：对未核验的 pubmed 来源联网 PubMed esearch 确认，命中补 ok+verified_at。
    --write-back：受控写回（静态门禁 → .bak 备份 → 写回 → 复检；net_err>0 拒写）。
    背景：v3.4.2 P0-2 曾用一次性脚本直写 cases_library.json 绕过本命令（诊断 3.1 实证）——
    A2 后「联网核验+写回」收编为本命令唯一受控路径，旁路消除。
    exit 0=全过；1=存在需处置项；2=文件错。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    p = os.path.abspath(args.path)
    if not os.path.isfile(p):
        print(f"❌ cases_library 不存在: {p}", file=sys.stderr)
        return 2
    try:
        d = json.loads(open(p, encoding="utf-8").read())
    except Exception as e:
        print(f"❌ 解析失败: {e}", file=sys.stderr)
        return 2
    cases = d.get("cases", d) if isinstance(d, dict) else d
    tsc = load_three_source_config()          # v3.17.0：PMID 格式正则与联网参数的唯一源
    pmid_rx = _pmid_regex(tsc)
    report = _static_ref_report(cases, pmid_rx)

    # ── v3.4.3 A2：--online 联网核验（esearch 命中 → 补 ok+verified_at）──
    # v3.17.0 关键修复：原实现只核验"缺 ok / 缺 verified_at"的来源——
    #   于是**编造**的来源只要把 ok=true + verified_at 写上，就**永远不会被实查**，
    #   静态预检也查不出（不在 5 个占位号黑名单里）→ 假核验闭环。
    #   现改为：**所有**格式可解析的 pubmed 来源一律实查；实查证伪的来源写回时
    #   强制降级 ok=false（自报"已核验"与实查结论冲突时，以实查为准）。
    #   ⚠ 溯源声明（主理人 2026-10-24 裁决批准保留）：**本行为 v3.17.0 越出
    #   闸4.5 范围**，因属**同一缺陷根因**（"自报 ok=true 的编造来源永不被实查"
    #   在 verify-ref 与闸4.5 是同一个出口）——治本需要两处同改，不是无关改动。
    online_summary = None
    if getattr(args, "online", False):
        todo = {}
        for c in cases:
            for src in (c.get("sources") or []):
                if (src.get("kind") or "").lower() != "pubmed":
                    continue
                m = pmid_rx.match((str(src.get("ref") or "").strip()))
                if not m or m.group(1) in _FAKE_PMIDS:
                    continue
                todo.setdefault(m.group(1), []).append(src)
        online_summary = {"checked": len(todo), "hit": 0, "miss": 0, "net_err": 0,
                          "refuted_pmids": []}
        if todo:
            # v3.17.0 收尾：api_key（真值只从环境变量读）+ 可配限速 + 遇速率限制指数退避
            ep = _esearch_params(tsc)
            print(ep["note"], file=sys.stderr)
            res = pmid_existence_check(sorted(todo), **{
                k: ep[k] for k in ("endpoint", "db", "timeout", "sleep", "api_key",
                                   "max_retries", "backoff_base", "backoff_cap",
                                   "suspect_threshold", "abort_batch_on_rate_limit")})
            for pmid, verdict in res.items():
                if verdict is True:
                    for src in todo[pmid]:
                        src["ok"] = True
                        src["verified_at"] = datetime.now().astimezone().isoformat(
                            timespec="seconds")
                    online_summary["hit"] += 1
                elif verdict is False:
                    for src in todo[pmid]:
                        # 实查证伪 → 自报的 ok=true 必须降级（否则假核验继续存活）
                        src["ok"] = False
                        src["verified_at"] = ""
                    online_summary["miss"] += 1
                    online_summary["refuted_pmids"].append(pmid)
                else:
                    online_summary["net_err"] += 1
            # 联网修复后复跑静态预检（ok 补齐后 stale_ok 应清零）
            report = _static_ref_report(cases, pmid_rx)
        print(f"🌐 online 核验：checked={online_summary['checked']} "
              f"hit={online_summary['hit']} miss={online_summary['miss']} "
              f"net_err={online_summary['net_err']}")
        if online_summary["refuted_pmids"]:
            print(f"⚠ 实查证伪（PubMed 无此记录，来源 ok 已降级为 false）："
                  f"{online_summary['refuted_pmids'][:20]}"
                  f"{' …' if len(online_summary['refuted_pmids']) > 20 else ''}",
                  file=sys.stderr)

    # ── v3.4.3 A2：--write-back 受控写回（门禁 → 备份 → 写回 → 复检）──
    wrote_back = False
    if getattr(args, "write_back", False):
        blockers = (report["fake"] or report["stale_ok"] or report["suspicious"]
                    or report["format_err"])
        net_partial = bool(online_summary and online_summary.get("net_err", 0) > 0)
        if blockers:
            print("🚫 拒绝写回：静态预检存在需处置项（先处置再 --write-back）",
                  file=sys.stderr)
        elif net_partial:
            print("🚫 拒绝写回：--online 存在网络失败条目（防半核验状态落盘，"
                  "重跑至 net_err=0 再写）", file=sys.stderr)
        else:
            bak = p + ".bak"
            with open(bak, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=2)
            with open(p, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=2)
            report = _static_ref_report(cases, pmid_rx)   # 写回后复检
            wrote_back = True
            print(f"💾 已写回 {p}（备份 {bak}）；复检 fake={len(report['fake'])} "
                  f"stale_ok={len(report['stale_ok'])} suspicious={len(report['suspicious'])}")
    # v3.17.0：结论必须区分"静态预检通过"与"存在性已实查"——
    #   旧版无论是否实查都打「✅ 全过」，实测把编造的 PMID 判成全过（自报 ok=true 即可）。
    #   现在：实查证伪 / 网络失败（未取得结论）一律非 0，且结论原文写明核验层级。
    static_bad = bool(report["fake"] or report["stale_ok"]
                      or report["suspicious"] or report["format_err"])
    refuted = list((online_summary or {}).get("refuted_pmids") or [])
    net_err = int((online_summary or {}).get("net_err", 0) or 0)
    if static_bad:
        verdict = "❌ 存在需处置项（静态预检）"
        rc = 1
    elif refuted:
        verdict = f"❌ 实查证伪 {len(refuted)} 条来源（引用在 PubMed 不存在）"
        rc = 1
    elif net_err:
        verdict = (f"⚠ 核验未完成（网络失败 {net_err} 条，未取得结论）"
                   f"——**不得读作「已通过」**")
        rc = 1
    elif online_summary:
        verdict = "✅ 全过（静态预检 + PubMed 联网实查）"
        rc = 0
    else:
        verdict = ("✅ 静态预检全过（**未验证存在性**——存在性须 --online 实查，"
                   "静态预检判不了「像真的但不存在」的引用）")
        rc = 0
    summary = {
        "total": report["total"],
        "fake_count": len(report["fake"]),
        "stale_ok_count": len(report["stale_ok"]),
        "suspicious_count": len(report["suspicious"]),
        "format_err_count": len(report["format_err"]),
        "ok_count": len(report["ok"]),
        "fake_unverified_count": len(report["fake_unverified"]),
        "verdict": verdict,
        "details": {k: v for k, v in report.items() if k != "total" and v},
        # v3.17.0：静态预检**只判格式与占位号**，判不了"像真的但不存在"——
        #   实查结论单列，避免结论被读成"引用都真实存在"。
        "existence_check": {
            "performed": bool(getattr(args, "online", False)),
            "note": "静态预检不验证存在性；存在性结论以 --online 实查为准",
            "online_summary": online_summary,
        },
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    _trace(w, cfg, "verify_ref", args.actor or "verifier",
           {"path": p, "fake": len(report["fake"]),
            "stale_ok": len(report["stale_ok"]), "suspicious": len(report["suspicious"]),
            "online": bool(getattr(args, "online", False)),
            "write_back": wrote_back,
            "online_summary": online_summary})
    return rc


# ─────────────────── 回传信封机器校验（B2）───────────────────
# v3.12.0：字段定义改为**读 references/result-envelope.yaml**（单一数据源）。
# 缘由：v3.11.0 及之前包内有三套互斥 schema（spawn-protocol.md 自称唯一权威源要求
# {from,stage,artifact,warnings,evidence_used,next_recommendation}，本文件校验
# {agent_id,task_id,phase,status,confidence,deliverable_summary}，agent MD 又一套），
# 按前者产出的**合规**信封会被本校验器判缺字段——自相矛盾，根因是"多处各自定义"。
# 现在：yaml 定义 → 本校验器读取 → agent MD 引用，三者同源。
_ENVELOPE_SCHEMA_CACHE = None


def load_envelope_schema(pkg_dir=None):
    """加载 references/result-envelope.yaml；失败回退内置常量（受控逃生舱）。

    不用内置常量当默认路径——那正是本缺陷的成因（代码里另立一套定义）。
    """
    global _ENVELOPE_SCHEMA_CACHE
    if _ENVELOPE_SCHEMA_CACHE is not None:
        return _ENVELOPE_SCHEMA_CACHE
    base = pkg_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, "references", "result-envelope.yaml")
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            sc = yaml.safe_load(f)
        if not isinstance(sc, dict) or not sc.get("required"):
            raise ValueError("schema 缺 required 字段")
        _ENVELOPE_SCHEMA_CACHE = sc
        return sc
    except Exception as e:
        print(f"⚠ 回传信封 schema 读取失败（{e}），回退内置常量", file=sys.stderr)
        _ENVELOPE_SCHEMA_CACHE = {
            "required": ["agent_id", "task_id", "phase", "status",
                         "confidence", "deliverable_summary"],
            "status_enum": ["success", "partial", "failed", "blocked"],
            "legacy_aliases": {"from": "agent_id", "stage": "phase",
                               "artifact": "deliverable_summary",
                               "warnings": "issues",
                               "evidence_used": "evidence",
                               "next_recommendation": "next_agent_hint"},
            "validation": {"reject_legacy_keys": True, "strict_status_enum": True,
                           "normalize_before_check": True},
        }
        return _ENVELOPE_SCHEMA_CACHE




def _envelope_status_set():
    return set(load_envelope_schema()["status_enum"])


def _normalize_envelope(env, schema=None):
    """把旧字段名归一化为新名（from→agent_id 等）。

    为什么要归一而不是直接判失败：既有 trace 里存着旧 schema 的信封，
    硬判失败会让历史回溯全线变红。归一后在报告里标注 normalized_keys，
    做到"能读旧、能写新、旧名不再被新产出使用"。
    """
    sc = schema or load_envelope_schema()
    aliases = sc.get("legacy_aliases") or {}
    if not aliases:
        return env, []
    renamed = {}
    for old, new in aliases.items():
        if old in env and new not in env:
            env[new] = env.pop(old)
            renamed[old] = new
    return env, renamed


def _extract_envelope(text):
    """从 markdown 文本里取出第一个 JSON 对象（优先 ```json 代码块）。"""
    import re as _re
    m = _re.search(r"```json\s*(\{.*?\})\s*```", text, _re.S)
    if m:
        return m.group(1)
    m = _re.search(r"\{.*\}", text, _re.S)
    return m.group(0) if m else None


# ── v3.17.0：内容判据执行器 ───────────────────────────────────────────
# 为什么单独成段：fields.*.rule 写了语义（confidence 禁裸标签、deliverable_summary
# 禁裸表述），但校验器只判"字段存在且非空"，规则与校验器是两套。
# 设计约束（与 result-envelope.yaml#validation.content_rules 配套）：
#   · 词表 / 正则 / 阈值 / 严重度**全部来自 yaml**，本段只做执行，不自带任何词表；
#   · 规则 id 与执行器一一对应；yaml 声明了规则但这里没注册执行器 → 显式告警
#     （防止又出现"规则写了没人执行"的同型缺陷）。
def _rule_has_evidence(s, patterns):
    """按 yaml 给的正则列表判断字符串里有没有"可复核依据"（任一命中即有）。"""
    import re as _re2
    for p in patterns or []:
        pat = p.get("pattern") if isinstance(p, dict) else p
        if not pat:
            continue
        try:
            if _re2.search(pat, s):
                return True, p.get("id") if isinstance(p, dict) else str(pat)
        except Exception as e:
            print(f"⚠ content_rules 正则不可编译（{pat!r}）：{e}——该证据项按未命中处理",
                  file=sys.stderr)
    return False, None


def _rule_confidence_not_bare(env, rule):
    """confidence 不得是裸标签：命中裸值集合，或过短且不含任何证据。"""
    fld = rule.get("field") or "confidence"
    s = str(env.get(fld, "") or "").strip()
    bares = [str(x).strip().lower() for x in (rule.get("bare_values") or [])]
    if s.lower() in bares:
        return False, f"{fld}={s!r} 命中裸值集合 {sorted(set(bares))}"
    ok, _ = _rule_has_evidence(s, rule.get("evidence_patterns"))
    if not ok and len(s) < int(rule.get("max_bare_length", 20)):
        return False, (f"{fld}={s!r} 长度 {len(s)} < {rule.get('max_bare_length', 20)} "
                       f"且不含任何依据（数字计数/文件路径/命令或工具名）")
    return True, ""


def _rule_deliverable_summary_verifiable(env, rule):
    """deliverable_summary 不得是裸表述：命中裸词集且无可验证计数，或过短且无可验证计数。

    ⚠ 关键细节（v3.17.0 实测修正）：命中裸词后要把**裸词本身从文本里剔除**再判
    "有没有可验证计数"（开关：evidence_check_excludes_bare_terms）。原因：
    "问题已修复归零" 里的"归零"含汉字数字"零"，会被证据正则当成"有计数"而漏网——
    裸表述自己给自己提供了计数，判据就废了。
    """
    fld = rule.get("field") or "deliverable_summary"
    s = str(env.get(fld, "") or "").strip()
    minlen = int(rule.get("min_verifiable_length", 24))
    # ① 先判裸词：命中则"剔除裸词后"再看有没有可验证计数（顺序不能反，
    #    否则裸词里的汉字数字会先被当成计数，判据直接失灵）
    hits = [t for t in (rule.get("bare_terms") or []) if str(t) in s]
    if hits:
        residue = s
        for t in hits:
            residue = residue.replace(str(t), "")
        if rule.get("evidence_check_excludes_bare_terms", True):
            ok2, _ = _rule_has_evidence(residue, rule.get("evidence_patterns"))
            if ok2:
                # 剔除裸词后仍有落盘路径/计数 → 只是措辞瑕疵，不是自评失真
                return True, ""
        return False, (f"{fld}={s!r} 命中裸词集 {hits}，且剔除裸词后的剩余文本"
                       f"{residue.strip()!r} 不含可验证计数（数字/路径）")
    # ② 未命中裸词：有过短且无可验证计数 → 判失败
    ok, _ = _rule_has_evidence(s, rule.get("evidence_patterns"))
    if not ok and len(s) < minlen:
        return False, (f"{fld}={s!r} 长度 {len(s)} < {minlen} 且不含可验证计数"
                       f"（数字/路径）——须写明落盘路径与原始 P0/P1/P2 计数")
    return True, ""


def _rule_status_issues_consistency(env, rule):
    """status 与 fields.status.criteria 的一致性：success 时 issues 必须为空。"""
    stt = str(env.get("status", "") or "").strip().lower()
    issues = env.get("issues")
    non_empty = bool(issues) if isinstance(issues, (list, dict, str)) else issues not in (None, "", 0)
    if stt == "success" and non_empty:
        return False, (f"status=success 但 issues 非空（{issues!r}）——按 "
                       f"fields.status.criteria 应为 partial/failed/blocked")
    return True, ""


def _rule_metrics_keys_subset(env, rule):
    """metrics 的键应是 fields.metrics.known_keys 的子集；越界键只告警（severity=warn）。

    v3.17.0：yaml 侧把 `keys`（硬限）改名为 `known_keys`（已知键白名单）。
    改名原因：硬限 2 键会把成员逼到「删指标」或「谎报键名」，比不登记更糟。
    兼容：若 yaml 仍是旧键 `keys`（老包/老配置），继续读它——但这是**显式的
    版本兼容**，不是"缺键补内置值"的静默兜底。
    """
    sc = load_envelope_schema()
    mf = (sc.get("fields") or {}).get("metrics") or {}
    allowed = set(mf.get("known_keys") or mf.get("keys") or [])
    m = env.get("metrics")
    if not isinstance(m, dict):
        return True, ""
    extra = sorted(set(m.keys()) - allowed)
    if extra:
        return False, f"metrics 含未登记键 {extra}；已登记键 {sorted(allowed)}"
    return True, ""


def _load_domain_ids():
    """读 config/domain-profiles.yaml 的域 id 集合（信封 domain 字段的枚举源）。

    v3.17.0 新增。**缺键即红**——domain 的枚举源读不到就不能校验 domain，
    静默放行等于让 domain 字段变成装饰品（与第 21/22 项同型盲区）。
    """
    import os as _os
    p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                      "..", "config", "domain-profiles.yaml")
    try:
        import yaml as _y
        with open(p, encoding="utf-8") as f:
            d = _y.safe_load(f) or {}
        doms = d.get("domains") or []
        ids = [x.get("id") for x in doms if isinstance(x, dict) and x.get("id")]
        return ids, None
    except Exception as e:
        return [], f"读 config/domain-profiles.yaml 失败（{e}）——域枚举源不可用，域字段无法校验"


def _rule_domain_in_profile(env, rule):
    """domain 必须在 config/domain-profiles.yaml 的域 id 集合内。

    v3.17.0 新增。通用化后信封必须能自证「这批产出属于哪个域」；
    域 id 写错会让 trace 与台账按域聚合时归错桶，故判失败（severity=fail）。
    """
    v = env.get("domain")
    if v in (None, ""):
        return True, ""                       # 未坍缩/未标域 → 不判失败
    if not isinstance(v, str):
        return False, f"domain 必须是字符串，收到 {type(v).__name__}：{v!r}"
    ids, err = _load_domain_ids()
    if err:
        return False, f"域枚举源不可用——{err}（不得静默放行，否则 domain 字段形同装饰品）"
    if v not in ids:
        return False, f"domain={v!r} 不在 config/domain-profiles.yaml 的域 id 集合内；合法值：{ids}"
    return True, ""


def _rule_routing_structure(env, rule):
    """routing 若提供，必须含 level / members / collapse_artifact 三个子键。

    v3.17.0 新增。它把「本次产出属于哪次路由与哪次坍缩」钉死在信封里，
    是通用化后可追溯性的最小保证。
    """
    r = env.get("routing")
    if r in (None, ""):
        return True, ""
    if not isinstance(r, dict):
        return False, f"routing 必须是对象，收到 {type(r).__name__}：{r!r}"
    need = ["level", "members", "collapse_artifact"]
    miss = [k for k in need if k not in r]
    if miss:
        return False, f"routing 缺子键 {miss}；结构见 references/result-envelope.yaml#fields.routing"
    if not isinstance(r.get("members"), list):
        return False, f"routing.members 必须是数组，收到 {type(r.get('members')).__name__}"
    return True, ""


# 规则 id → 执行器（新增 yaml 规则必须在此登记，否则校验器会告警"无执行者"）
_CONTENT_RULE_EXECUTORS = {
    "confidence_not_bare": _rule_confidence_not_bare,
    "deliverable_summary_verifiable": _rule_deliverable_summary_verifiable,
    "status_issues_consistency": _rule_status_issues_consistency,
    "metrics_keys_subset": _rule_metrics_keys_subset,
    "domain_in_profile": _rule_domain_in_profile,
    "routing_structure": _rule_routing_structure,
}


def _eval_content_rules(env, sc):
    """按 yaml#validation.content_rules 逐条执行内容判据。

    返回 (violations, warnings, disabled, unimplemented)，元素形如
    {"id":..., "severity":..., "rule_ref":..., "detail":..., "message":...}。
    """
    rules = ((sc.get("validation") or {}).get("content_rules") or [])
    violations, warnings, disabled, unimplemented = [], [], [], []
    for r in rules:
        if not isinstance(r, dict):
            continue
        rid = r.get("id") or "<无名规则>"
        if not r.get("enabled", True):
            disabled.append({"id": rid, "reason": r.get("disabled_reason", "").strip()})
            continue
        fn = _CONTENT_RULE_EXECUTORS.get(rid)
        if fn is None:
            unimplemented.append({"id": rid, "rule_ref": r.get("rule_ref", "")})
            continue
        ok, detail = fn(env, r)
        if ok:
            continue
        item = {"id": rid, "severity": r.get("severity", "fail"),
                "field": r.get("field", ""), "rule_ref": r.get("rule_ref", ""),
                "detail": detail, "message": r.get("message", ""),
                "defined_at": "references/result-envelope.yaml#validation.content_rules.%s" % rid}
        (violations if item["severity"] == "fail" else warnings).append(item)
    return violations, warnings, disabled, unimplemented


def cmd_verify_envelope(args):
    """校验成员回传的 result_envelope（把约定变成代码）。

    缘由（2026-10-04）：result_envelope 由 commit 7013f87 引入，但只写在 MD 里，
    成员"自觉遵守"——实测自报失真 4/4 个版本复发，说明约定必须有执行者。
    v3.12.0：字段改读 references/result-envelope.yaml，消除多套 schema 互斥。
    v3.17.0：新增**内容判据**——此前只判字段存在且非空，`confidence:"高"` 能过；
    现在按 yaml#validation.content_rules 逐条判裸标签/裸表述/status-issues 一致性/
    metrics 键子集，规则与词表全在 yaml（改 yaml 即改校验器）。
    """
    p = os.path.abspath(args.path)
    res = {"path": p, "exists": os.path.exists(p)}
    if not res["exists"]:
        res["verdict"] = "❌ 文件不存在"
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1
    text = open(p, encoding="utf-8").read()
    blob = _extract_envelope(text)
    if not blob:
        res["verdict"] = "❌ 未找到 result_envelope JSON 块"
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1
    try:
        env = json.loads(blob)
    except Exception as e:
        res["verdict"] = f"❌ result_envelope 不可解析：{e}"
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1

    sc = load_envelope_schema()
    vcfg = sc.get("validation") or {}
    # 旧字段名检测（在归一之前，先看清对方给了什么）
    aliases = sc.get("legacy_aliases") or {}
    legacy_hit = [k for k in env if k in aliases]
    if vcfg.get("normalize_before_check", True):
        env, renamed = _normalize_envelope(env, sc)
        if renamed:
            res["normalized_keys"] = renamed
    if vcfg.get("reject_legacy_keys", True) and legacy_hit and not res.get("normalized_keys"):
        res["verdict"] = (f"❌ 使用旧版字段名：{legacy_hit}；现行字段见 "
                          f"references/result-envelope.yaml，请改用新名")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1

    required = sc["required"]
    missing = [k for k in required if k not in env or env.get(k) in (None, "")]
    res["envelope"] = env
    res["missing"] = missing
    if missing:
        res["verdict"] = (f"❌ 信封缺字段：{missing}（判 partial，退回补充；"
                          f"字段定义见 references/result-envelope.yaml）")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1
    st = str(env.get("status", "")).lower()
    allowed = _envelope_status_set()
    if st not in allowed:
        res["verdict"] = f"❌ status 取值非法：{st!r}（应为 {'/'.join(sorted(allowed))}）"
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1

    # v3.17.0：内容判据（只判存在性拦不住 confidence:"高" 这类自评失真）
    violations, warns, disabled, unimpl = _eval_content_rules(env, sc)
    res["content_rules"] = {
        "checked": len(((sc.get("validation") or {}).get("content_rules") or [])),
        "violations": violations, "warnings": warns,
        "disabled": [{"id": d["id"], "reason": d["reason"]} for d in disabled],
    }
    if unimpl:
        # 规则已声明但无执行者 = 又一套"写了不执行"，必须显式暴露
        print(f"⚠ {len(unimpl)} 条 content_rules 已启用但 harness.py 无对应执行器："
              f"{[u['id'] for u in unimpl]}——规则当前未生效，请补注册。", file=sys.stderr)
        res["content_rules"]["unimplemented"] = unimpl
    if violations:
        refs = "；".join(f"{v['rule_ref']}（{v['defined_at']}）" for v in violations)
        res["verdict"] = (f"❌ 信封内容不合规：{len(violations)} 条——"
                          + " | ".join(f"[{v['id']}] {v['detail']}" for v in violations)
                          + f"（判据见 {refs}）")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1
    if warns:
        res["content_warnings"] = warns
        for w in warns:
            print(f"⚠ [{w['id']}] {w['detail']}——{w['message']}"
                  f"（判据见 {w['rule_ref']}，{w['defined_at']}）", file=sys.stderr)
    # 产物路径真实性交叉核验（若有 artifact/deliverable 字段）
    art = env.get("deliverable") or env.get("artifact_path") or ""
    if isinstance(art, str) and art.startswith("/") and not os.path.exists(art):
        res["verdict"] = f"⚠ 信封声明的产物不存在：{art}（疑自评失真，先落盘再放行）"
        res["verdict_ok"] = True          # 字段齐备，但需人工处理
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    res["verdict"] = "✅ 信封合规" + (f"（含 {len(warns)} 条告警，见 content_warnings）" if warns else "")
    res["verdict_ok"] = True
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


# ─────────────────── 模板审计（v3.2.0-batch3）───────────────────
def cmd_template_audit(args):
    """模板盘点 + 登记册审计一步跑（薄封装 theme_fingerprint.batch_report）。

    用途：批量迁移前的"先查册"闸门——未登记指纹的课件不许直接换模板
    （用户裁决 2：换模板前先查此册，复用先登记）。
    """
    sys.path.insert(0, HERE)
    try:
        from theme_fingerprint import batch_report
    except Exception as e:
        print(f"依赖缺失：theme_fingerprint 导入失败（{e}）", file=sys.stderr)
        return 3
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f"用法错误：--root 不是目录：{root}", file=sys.stderr)
        return 2

    report = batch_report(Path(root))
    reg_p = os.path.join(wkspace(args), ".workbuddy", "templates", "template_registry.json")
    registered = set()
    if os.path.exists(reg_p):
        try:
            with open(reg_p, encoding="utf-8") as f:
                # 登记册结构：{"schema_version":…, "templates":[{…, "fingerprint":{"theme":…}}]}
                for e in json.load(f).get("templates", []):
                    fp = e.get("fingerprint", {})
                    theme = fp.get("theme") if isinstance(fp, dict) else fp
                    if theme:
                        registered.add(theme)
        except Exception as e:
            print(f"⚠ 登记册解析失败（{e}），按空册处理", file=sys.stderr)

    # 盘点分布：distribution=[{fingerprint,count,…}] → {fp: count}
    fps = {d["fingerprint"]: d["count"] for d in report.get("distribution", [])
           if isinstance(d, dict) and d.get("fingerprint")}
    matched = sorted(fps.keys() & registered)
    unregistered = sorted(fps.keys() - registered)
    out = {
        "ts": now_iso(), "root": root,
        "decks": report.get("total_decks"), "unique_fps": report.get("unique_fingerprints"),
        "registry_path": reg_p, "registry_size": len(registered),
        "registered_fps": matched, "unregistered_fps": unregistered,
        "verdict": "all_registered" if not unregistered else "has_unregistered",
    }
    if unregistered:
        out["advice"] = (f"指纹 {unregistered} 未登记。先 register 再迁移："
                         f"python template_migrate.py register <模板.pptx> --name <名> "
                         f"--use-case <场景> --domain <学科>")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if args.json:
        ensure_dir(os.path.dirname(os.path.abspath(args.json)) or ".")   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    cfg, _ = load_cfg()
    _trace(wkspace(args), cfg, "template_audit", "main",
           {"root": root, "decks": out["decks"], "unregistered": len(unregistered)})
    return 1 if (unregistered and args.require_registered) else 0


# ─────────────────── 双层 Loop 状态机（v3.9.0：文档契约 → 代码约束） ───────────────────
# 背景（2026-10-22 核对实证）：v3.8.0/3.8.1 把 loop_a/loop_b 写进了 config/harness.yaml，
#   五条指令与终止五类写进了 references/dual-loop-governance.md，但 harness.py **从未含
#   loop 子命令**——"逐轮停等""部分接受只冻点名条目""sha256 漂移即失效""沉默不推进"
#   全是靠主理人自觉遵守的 Markdown 纪律，同一份治理文档 §8 第 3 项自认"非代码级强制"。
# 本段把其中**可确定性判定**的部分下沉为代码：状态读写、决策语义、预算触顶、冻结失效、
#   原件只读核验、制作前置门、两环目录越界校验。
# 诚实边界：本段**不判定**条目的专业内容对错（仍归成员与主理人），也不拦截成员的实际
#   写文件动作（平台层无 hook）——它校验"路径是否越界"与"状态推进是否合规"，不是沙箱。

# v3.17.0：终止原因的唯一源改为 harness.yaml#loop_b.termination（见 load_term_reasons）。
#   本常量降级为**兜底**：仅当 yaml 缺失/为空时启用，且启用时打印告警。
#   ⚠ 不要在这里新增终止原因——加了也不会生效（这正是本批要修的"双声明静默失效"）。
_FALLBACK_TERMINATIONS = ["成功完成", "等待用户", "能力或证据阻塞", "达到预算但未完成", "用户取消"]
LOOP_TERMINATIONS = _FALLBACK_TERMINATIONS   # 兼容旧引用；实际判定一律走 load_term_reasons(cfg)
LOOP_INTAKE_A = ["audience", "periods", "template", "scope", "acceptance"]  # A 类五项：缺一即停


def _intake_item_state(v):
    """判定一个 A 类 intake 项的**就绪态**。返回 (state, detail)。

    state 取值：
      "missing"    —— 未登记 / 空值
      "unconfirmed"—— 已登记但**未确认**（dict 且 status != "confirmed"）
      "confirmed"  —— 已确认

    ⚠ v3.18.0 新增「unconfirmed」态（缺陷 D2，2026-10-25 从零诊断实测复现）：
      此前 intake 校验只判 `not intake.get(k)`，于是 A 类五项若值为
      `{"value": "...", "status": "suggested"}`（**已填但未确认**），
      `intake.get(k)` 为真 → 直接判 confirmed 并放行，与
      `references/task-intake-checklist.md` 的「存在 suggested 即不得进入制作」矛盾。
      ⇒ 未确认 ≠ 已确认，必须分开判。

    兼容性：
      · 纯标量 / 字符串 → 保持旧行为（非空即算已确认），不破坏既有纯标量用法；
      · list           → 非空即算已登记（list 元素若为 dict 且含 status，
                          则要求至少一个 status == "confirmed"）；
      · dict           → 必须 status == "confirmed"。
    """
    if v in (None, [], {}, ""):
        return "missing", "未登记"
    if isinstance(v, dict):
        st = str(v.get("status") or "").strip()
        if st == "confirmed":
            return "confirmed", "已确认"
        if st:
            return "unconfirmed", f"已登记但状态为 {st}（须 confirmed）"
        return "unconfirmed", "已登记但未标 status（须 confirmed）"
    if isinstance(v, list):
        dicts = [x for x in v if isinstance(x, dict)]
        if dicts:
            if any(str(x.get("status") or "").strip() == "confirmed" for x in dicts):
                return "confirmed", "已确认"
            return "unconfirmed", "已登记但无 confirmed 条目"
        return "confirmed", "已登记"
    return "confirmed", "已登记"




def _intake_a_gaps(intake):
    """把 A 类五项分成两组：**缺失**（没登记）与**未确认**（登记了但 status 非 confirmed）。

    返回 (missing, unconfirmed) 两个列表，二者元素均为 A 类键名。
    · missing     —— 键不存在，或值为空（None / "" / 空 list / 空 dict）
    · unconfirmed —— 值非空但 `_intake_item_state(v)` 判为 "unconfirmed"

    为什么必须区分这两组：两者对主理人的**处置动作不同**——
      缺失 → "还没问，去问"；未确认 → "问过了但用户没拍板，去追认"。
    混在一个 missing_A 里等于把"未确认"伪装成"缺失"，用户会以为没登记过，
    从而绕过"追认"这一步直接重填——那正是 D2 缺陷得以放行的心理路径。
    """
    intake = intake if isinstance(intake, dict) else {}
    missing, unconfirmed = [], []
    for k in LOOP_INTAKE_A:
        state, _detail = _intake_item_state(intake.get(k))
        if state == "missing":
            missing.append(k)
        elif state == "unconfirmed":
            unconfirmed.append(k)
    return missing, unconfirmed


def _sha256_file(path):
    """文件 sha256——冻结/失效判定与原件只读核验的唯一证据源（禁凭印象说话）。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _loop_path_for(cfg, w, loop, notes=None):
    """状态文件路径（**唯一源**：loop_contract.state_path）+ 回落 note 交调用方透出。

    v3.20.0 修一处**真实漂移**：配置写 Loop A 状态在 `<包>/.workbuddy/loopA_state.json`，
    而代码此前硬写 `<工作区>/.workbuddy/loopA_state.json` —— 两处不一致，
    "改 loop_a.state_file 不生效"。Loop B 两者恰好同值（`<工作区>/.workbuddy/`），
    故此漂移长期无人发现。改完后 Loop A 状态落到包目录（`.workbuddy/` 已被 .gitignore 忽略）。
    """
    notes = notes if notes is not None else []
    lc = _lc()
    if lc is None:
        notes.append("loop_contract 不可用 → 状态文件路径回落到 "
                     "<工作区>/.workbuddy/loop{X}_state.json"
                     "（此时改 loop_a/loop_b.state_file 不生效）")
        p = os.path.join(w, ".workbuddy", f"loop{loop.upper()}_state.json")
    else:
        _before = len(notes)
        p, notes = lc.state_path(cfg, w, loop, notes)
        # v3.20.0：note 在**产生处**就打到 stderr——不依赖调用方记得透出。
        # 理由：note 只放在返回值里，一旦某个调用方忘了传出去，这条回落就静默消失，
        # 而"静默回落"正是本包反复吃亏的形态（看起来有护栏、实际没设防）。
        # _lc_note 自带进程内去重 ⇒ 外层再透出一次不会重复刷屏。
        _lc_note(notes[_before:])
    ensure_dir(os.path.dirname(os.path.abspath(p)))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
    return p, notes


def _loop_state_path(w, loop):
    """兼容既有 20+ 处调用点：内部取 cfg 转调 loop_contract，回落 note 打到 stderr。"""
    cfg, _ = load_cfg()
    p, notes = _loop_path_for(cfg, w, loop)
    _lc_note(notes)
    return p


def _state_lock_path(w, loop):
    return _loop_state_path(w, loop) + ".lock"


def _loop_mark_writer(st, actor):
    """写者留痕（loop_b.single_writer 的配套面：谁改的状态必须可查）。"""
    st["last_writer"] = (actor or "").strip() or "未声明"
    return st


class _StateLockError(Exception):
    """取状态锁失败（超时 / OSError）：调用方必须非零退出，不得按「已加锁」继续。"""


class _StateLock:
    """状态文件的跨进程文件锁（v3.12.0；v3.17.0 泛化到 task_state.json）。

    为什么需要：`_write_loop_state` 全包 20 处调用，且都是「读 JSON → 改内存 → 写回」的
    读-改-写模式。两个 harness 进程并发跑（如主理人一边 freeze 一边 verify）会：
      ① 后写者覆盖先写者 → 丢条目（lost update）
      ② 裸 open(w) 截断后崩溃 → 文件半截，JSON 解析失败 → 状态被当空状态处理（更糟：静默重置）
    两者都不会产生「schema 字段对不上」那种症状，故与信封互斥是两回事——
    信封互斥的根因是"多处各自定义 schema"（见 references/result-envelope.yaml），
    本锁解决的是并发写的丢更新与半写问题。

    实现：fcntl.flock 排他锁，跨进程有效（Windows 无 fcntl 时退化为进程内互斥并告警）。
    用法：with _StateLock(w, loop): st = _read_loop_state(...); ... ; _write_loop_state(...)

    v3.17.0：新增 path 参数——task_state.json 不是 Loop 状态文件（路径不同），
      但**并发写丢更新/半写**是同一个问题，故复用同一把锁的实现（不再各写一套）。
      ⚠ flock 绑定在 open file description 上：**同一进程重复加锁会自死锁**，
        故调用方需用 write_state(..., locked=True) 表达"我已持锁"。

    v3.32.0（HAR-F5）：**flock 失败不再静默继续**。
      旧实现捕获 OSError 后只打一行 stderr 就 return self —— 调用方以为"已加锁"
      照常读-改-写，两个进程并发写仍会丢更新；而且 trace 里查不到这次锁失败，
      违反 fallback.require_disclosure「降级必须显式声明」。
      现口径：
        · OSError / 超时 ⇒ 显式告警 + 写 trace（event=degrade）+ 抛 _StateLockError
          ⇒ 经 run_command 统一出口变非零退出（4），拒绝在不可靠互斥下继续；
        · 无 fcntl（Windows）⇒ 显式告警 + 写 trace（明确降级为进程内互斥后继续）。
      ⚠ timeout 此前是死参数（flock(LOCK_EX) 无限阻塞）；现用 LOCK_NB 轮询
        真正兑现超时预算，超时即按失败处理（不再无限等待）。
    """

    def __init__(self, w, loop=None, timeout=5.0, path=None):
        self.w = w
        self.loop = loop
        self.path = path if path else _state_lock_path(w, loop)
        self.timeout = timeout
        self._fh = None
        self._acquired = False

    def _disclose(self, kind, msg, exc=None):
        """锁失败必须显式告警 + 落 trace（fallback.require_disclosure=true）。"""
        print(msg, file=sys.stderr)
        try:
            cfg, _ = load_cfg()
            detail = {"component": "state_lock", "kind": kind,
                      "lock_path": self.path, "loop": self.loop or "task_state",
                      "timeout_s": self.timeout, "message": msg[:500]}
            if exc is not None:
                detail["exception"] = f"{type(exc).__name__}: {exc}"
            _trace(self.w, cfg, "degrade", "harness", detail)
        except Exception as te:
            # trace 写失败不得掩盖原始锁失败（告警已在上面打出）
            print(f"⚠ 状态锁失败事件未能写入 trace：{te}", file=sys.stderr)

    def _close_fh(self):
        if self._fh is not None:
            try:
                self._fh.close()
            except Exception:
                pass
            self._fh = None

    def __enter__(self):
        ensure_dir(os.path.dirname(self.path))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
        self._fh = open(self.path, "a+")
        try:
            import fcntl
        except ImportError:
            # Windows / 无 fcntl：退化为进程内锁（只防线程，不防跨进程）——明确降级并留痕
            self._disclose("no_fcntl",
                           "⚠ 无 fcntl，Loop 状态锁退化为进程内（跨进程并发写仍需串行调度）")
            return self
        deadline = time.monotonic() + max(0.0, float(self.timeout or 0))
        while True:
            try:
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                self._acquired = True
                return self
            except OSError as e:
                # EACCES / EAGAIN = 其他进程正持有锁 ⇒ 在超时预算内轮询重试
                held = e.errno in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK)
                if held and time.monotonic() < deadline:
                    time.sleep(0.05)
                    continue
                kind = "timeout" if held else "oserror"
                msg = (f"⚠ 取状态锁失败（{'超时' if held else 'OSError'}）：{e}"
                       f"（{self.path}）——拒绝按「已加锁」继续"
                       f"（两个 harness 进程并发写会丢更新）")
                self._close_fh()
                self._disclose(kind, msg, e)
                raise _StateLockError(msg) from e

    def __exit__(self, *exc):
        if self._fh is not None:
            if self._acquired:
                try:
                    import fcntl
                    fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
                except Exception:
                    pass
            self._close_fh()
        self._acquired = False
        return False   # 不吞异常


def _read_loop_state(w, loop):
    """读 Loop 状态；不存在返回 None（与 task_state.json 并存，不复用其路径）。"""
    sp = _loop_state_path(w, loop)
    if not os.path.exists(sp):
        return None
    try:
        with open(sp, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠ loop{loop.upper()}_state.json 解析失败（{e}），按空状态处理", file=sys.stderr)
        return None


def _write_loop_state(w, loop, st):
    """原子写：先写同目录临时文件 → fsync → os.replace 覆盖。

    为什么必须原子（v3.12.0）：原实现裸 open(path,"w") 会先截断文件。若此刻进程被杀 /
    磁盘满 / 并发读到中间态，磁盘上留下半截 JSON；`_read_loop_state` 解析失败会
    「按空状态处理」——等于静默把整个 Loop 状态重置，比丢几条更严重。
    os.replace 在同一文件系统内是原子的，读者要么看到旧版要么看到新版，不存在半截态。

    v3.17.0：实现下沉到 _atomic_write_json()，与 task_state.json 共用同一份原子写
    （此前同文件里两套标准：Loop B 侧有原子写，task_state 侧裸写）。
    """
    path = _loop_state_path(w, loop)
    _atomic_write_json(path, st)


def _loop_quality_snapshot(st, rnd, p0, p1, p2, source="", extra=None):
    """记录一轮结束时的质量快照（P0/P1/P2 计数），供"有无进展"判定。

    v3.17.0：loop_b.budgets.no_progress_threshold 此前零命中——配了阈值但没有任何
    执行者，缺陷数不再下降这件事机器检不出来。本函数是它的落点。
    同一轮重复记录按"后者覆盖前者"处理（返修后复测值应为最新值）。

    source（v3.17.0 F6 补）：数据从哪来——"verify_json|<报告路径>"（verify_deck 机器复算，
    优先）或 "manual"（成员/主理人自报，未经交叉核验）。**必须写进快照**：
    只知道数字不知道来源，就等于无法判断这个数能不能信（本包"工具自报不算数"纪律）。
    """
    # v3.17.0 B3-4：p0p1p2 与 p0p1 并存 —— 收敛判据改看三者合计（见
    #   _loop_no_progress_streak）；保留 p0p1 供既有报表/旧快照兼容消费。
    snap = {"round": int(rnd), "p0": int(p0), "p1": int(p1), "p2": int(p2),
            "p0p1": int(p0) + int(p1),
            "p0p1p2": int(p0) + int(p1) + int(p2), "ts": now_iso()}
    if source:
        snap["source"] = source
    if extra:
        snap.update(extra)
    hist = [h for h in (st.get("quality_history") or []) if int(h.get("round", -1)) != int(rnd)]
    hist.append(snap)
    hist.sort(key=lambda h: int(h.get("round", 0)))
    st["quality_history"] = hist
    return snap


class _QualityReportError(Exception):
    """--verify-json 取数失败：code=3 报告不存在，code=2 不可解析/缺字段/课件不匹配。"""

    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


def _deck_binding_targets(st):
    """本轮 loop 的「目标课件」集合：原件 + 工作副本目录。

    v3.17.0 B2-2：--verify-json 报告必须绑定到本轮课件。此前只校验报告**结构**，
    从不校验它对应哪份 pptx（课件路径只在 stats.file，代码不读它）——
    实测把**另一份完全不同的课件**的报告喂进来，照单全收并参与收敛判定。
    """
    out = []
    src = (st or {}).get("source_ppt") or {}
    if src.get("path"):
        out.append(("原件", os.path.realpath(os.path.abspath(src["path"]))))
    wip = (st or {}).get("wip_dir")
    if wip:
        out.append(("工作副本目录", os.path.realpath(os.path.abspath(wip))))
    return out


def _report_deck_matches(rfile, targets):
    """报告的 stats.file 是否落在本轮目标课件内 → (是否匹配, 命中标签)。

    比较用 realpath（macOS 的 /var → /private/var 软链会让 abspath 失配）。
    """
    rp = os.path.realpath(os.path.abspath(rfile))
    for label, t in targets or []:
        if rp == t:
            return True, label
        if os.path.isdir(t) and rp.startswith(t.rstrip(os.sep) + os.sep):
            return True, label
    return False, ""


def _load_quality_from_verify_json(path, expect_deck=None):
    """从 `verify_deck.py --json` 报告里取本轮 P0/P1/P2（**报告优先**于手工自报）。

    为什么必须有这条路（v3.17.0 F6）：`--p0/--p1/--p2` 手工值理论上可注水，而
    verify_deck 早就有 `--json` 报告——机器复算的结果必须是第一数据源，人手填的只能
    当"没有报告时的次选"，并且要在输出里标明未核验。

    失败策略（铁律：不静默）：
      · 文件不存在 → code 3（依赖缺失）
      · 顶层不是对象 / 缺 gate 段 / gate 缺 p0|p1 / 既无 p2 也无 p2_block → code 2
      · **v3.17.0 B2-2**：缺 stats 段 / 缺 stats.file / 报告对应**别的课件** → code 2
    两种都不退回手工值、**也不按 0 处理**——静默取 0 会造出"本轮缺陷为 0"的假象，
    比不取数更危险（会让 no_progress 判据反向失灵）。
    """
    p = os.path.abspath(path)
    if not os.path.isfile(p):
        raise _QualityReportError(
            f"报告不存在：{p}（先用 `verify_deck.py <课件> --hours N --level all "
            f"--json <路径>` 产出再进位）", 3)
    try:
        with open(p, encoding="utf-8") as f:
            rep = json.load(f)
    except Exception as e:
        raise _QualityReportError(f"报告不可解析：{p}（{e}）", 2)
    if not isinstance(rep, dict):
        raise _QualityReportError(f"报告顶层不是对象：{p}（{type(rep).__name__}）", 2)

    # ── v3.17.0 B2-2：报告与本轮课件的绑定校验（此前**只校验结构，不校验归属**）──
    stats = rep.get("stats")
    if not isinstance(stats, dict):
        raise _QualityReportError(
            f"报告缺 stats 段：{p}（顶层键 {sorted(rep)}）——无法确认这份报告对应哪份课件，"
            f"拒绝采用（宁可无数据，不拿错课件的数据算收敛）", 2)
    rfile = stats.get("file")
    if not rfile or not isinstance(rfile, str):
        raise _QualityReportError(
            f"报告 stats.file 缺失或非法：{p}（stats 键 {sorted(stats)}）——"
            f"无法确认这份报告对应哪份课件，拒绝采用", 2)
    if expect_deck:
        ok, label = _report_deck_matches(rfile, expect_deck)
        if not ok:
            targets = "；".join(f"{lab}={t}" for lab, t in expect_deck)
            raise _QualityReportError(
                f"报告对应的是**另一份课件**：stats.file={rfile!r}，"
                f"本轮目标课件（{targets}）——拒绝采用"
                f"（拿别处课件的报告喂收敛判据 = 拿别人的成绩单算自己的进度）", 2)

    gate = rep.get("gate")
    if not isinstance(gate, dict):
        raise _QualityReportError(
            f"报告缺 gate 段：{p}（顶层键 {sorted(rep)}）——确认这是 verify_deck --json 的产物？", 2)

    def _req_int(k):
        if k not in gate:
            raise _QualityReportError(
                f"报告 gate 缺 {k}：{p}（gate 键 {sorted(gate)}）——不按 0 处理，先修报告", 2)
        v = gate[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise _QualityReportError(
                f"报告 gate.{k} 不是数值：{v!r}（{type(v).__name__}）——不猜、不折算", 2)
        return int(v)

    p0, p1 = _req_int("p0"), _req_int("p1")
    # P2：报告给的是 p2_block(布尔) + note_coverage，没有 p2 计数；
    #   有 gate.p2 数值就用数值，否则按 p2_block 折算 1/0，并把折算口径写进快照（可追溯）
    if isinstance(gate.get("p2"), int) and not isinstance(gate.get("p2"), bool):
        p2, p2_basis = int(gate["p2"]), "gate.p2"
    elif "p2_block" in gate:
        p2, p2_basis = (1 if bool(gate["p2_block"]) else 0), "gate.p2_block(bool→1/0)"
    else:
        raise _QualityReportError(
            f"报告 gate 既无 p2 也无 p2_block：{p}（gate 键 {sorted(gate)}）——不按 0 处理", 2)
    return {"p0": p0, "p1": p1, "p2": p2, "p2_basis": p2_basis,
            "note_coverage": gate.get("note_coverage"), "path": p}


def _loop_no_progress_streak(hist):
    """连续多少轮 P0+P1+P2 合计「未下降」（相邻两轮逐一比较，遇下降即归零）。

    语义：比较次数 = len(hist)-1；连续 N 次"没变好"即触发（N 取自 no_progress_threshold）。
    只有 1 条快照时无从比较 → 返回 0（宁可不判，也不凭空触发）。

    v3.17.0 B3-4：**P2 纳入判据**（此前只比 p0p1）。
      缺陷场景（实测可构造）：一轮只把「备注覆盖率」补达标（P2 阻断解除，
      p2: 1 → 0），P0/P1 一个没动 ⇒ 旧判据看 p0p1 持平 → 判「无进展」并终止，
      而**质量实际在推进**（P2 门禁从阻断变通过）。这是把"有效推进"误杀为"空转"。
      方向说明（**不可搞反**）：P0/P1/P2 在本包口径里**同向**——都是"缺陷/
      阻断计数"，**越少越好**；P2 阻断的语义是「备注覆盖率**未达标**」
      （1=未达标/阻断，0=达标），不是"覆盖率百分比"本身，故可直接相加。
      若将来把 p2 改成"覆盖率百分比（越高越好）"，本函数必须同步改向，
      不能简单相加。

    向后兼容：旧快照可能没有 p0p1p2 键 → 用 p0p1 + p2 现算（p2 缺失按 0）。
    """
    hist = [h for h in (hist or []) if isinstance(h, dict)]
    if len(hist) < 2:
        return 0

    def _total(h):
        if h.get("p0p1p2") is not None:
            return int(h["p0p1p2"])
        return int(h.get("p0p1", 0)) + int(h.get("p2", 0) or 0)

    streak = 0
    for prev, cur in zip(hist, hist[1:]):
        if _total(cur) >= _total(prev):
            streak += 1
        else:
            streak = 0
    return streak


def _loop_hist(st, action, detail):
    """追加一条不可删的流水——'每轮用户批准可追溯'（验收清单第 5 项）靠它落地。"""
    st.setdefault("history", []).append(
        {"ts": now_iso(), "action": action, "detail": detail})


def _spans_without_envelope(st, w, cfg, bid):
    """B21③：spawn-信封对账——返回本批期间登记的 spawn 中**无回传信封**的清单。

    病灶（第四轮诊断 F2）：`spawn` 命令是登记器，真实拉起靠宿主平台——
    「登记的 spawn」与「真实发生并回传的 spawn」无对账机制（self-report
    最后死角）。本函数把缺口**可见化**（不阻断，收批时列 warning）。

    对账口径：
      · spawn 侧：cmd_spawn 带 --envelope <path> 时把信封 sha256 回填进
        detail.envelope_sha256（成员回传信封落盘后主理人回填）；
      · 本函数扫 trace 中本批时间窗（batch_open 之后）的 spawn 事件，
        无 envelope_sha256 的即「未对账」。
    """
    try:
        tp = trace_path(w, cfg)
        if not os.path.isfile(tp):
            return []
        opened_at = None
        b = (st.get("batches") or {}).get(bid) or {}
        opened_at = b.get("opened_at")
        out = []
        bad = 0
        with open(tp, encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except Exception:
                    bad += 1        # r25：坏行计数（不再静默 continue）
                    continue
                if rec.get("event") != "spawn":
                    continue
                if opened_at and rec.get("ts", "") < opened_at:
                    continue    # 本批开闸前的 spawn 不属于本批
                d = rec.get("detail") or {}
                if not d.get("envelope_sha256"):
                    out.append({"agent": rec.get("actor", "?"),
                                "task_id": d.get("task_id", ""),
                                "ts": rec.get("ts", "")})
        if bad:
            # r25：坏行可见 ≠ 阻断——「对账干净」与「数据损坏」必须可区分
            print(f"⚠ spawn-信封对账：trace 有 {bad} 行损坏（已跳过，不计入对账）",
                  file=sys.stderr)
        return out
    except Exception as e:
        # r25：对账失败 stderr 可见（保留「不得阻断收批」语义——可见 ≠ 阻断）
        print(f"⚠ spawn-信封对账失败（不阻断收批）：{type(e).__name__}: {e}",
              file=sys.stderr)
        return []    # 对账失败不得阻断收批（可见化是增强，不是门禁）


def _loop_counts(st):
    items = st.get("items", {})
    frozen = [k for k, v in items.items() if v.get("status") == "frozen"]
    invalid = [k for k, v in items.items() if v.get("status") == "invalidated"]
    pending = [k for k, v in items.items() if v.get("status") not in ("frozen", "invalidated")]
    return {"frozen": frozen, "invalidated": invalid, "pending": pending}


def _loop_fix_class_counts(st):
    """按 fix_class 统计条目数（B24③ 的挂账可观测面）。

    分类三值：ai（AI 可修）/ human（须人拍板）/ ai_unfixable（AI 修不了）。
    缺省 ai —— 与 config/visual-rules.yaml#fix_class.default 一致，
    且保证**不传 --fix-class 的存量条目行为不变**。
    ⚠ 只做计数（集合/计数是确定性判定）；"这条具体能不能修"是语义判断，归人。
    """
    out = {"ai": 0, "human": 0, "ai_unfixable": 0}
    for _k, _v in (st.get("items") or {}).items():
        if not isinstance(_v, dict):
            continue
        _fc = str(_v.get("fix_class") or "ai")
        if _fc not in out:
            _fc = "ai"          # 未知分类不静默丢弃，落缺省（与登记面缺省一致）
        out[_fc] += 1
    out["total"] = sum(out[k] for k in ("ai", "human", "ai_unfixable"))
    return out


def _resolve_placeholders(p, w):
    """把 harness.yaml 里的 <包> / <工作区> 占位符解析成真实绝对路径。

    v3.20.0：转调 `loop_contract.resolve_placeholders`（**替换规则的唯一源**）。
      两处各写一份 = 同口径双源（本包已多次吃亏：改一边另一边不知道）。
      仅当 loop_contract 导入失败时才走下面的降级分支——此时 `_lc()` 已显式告警。
    """
    lc = _lc()
    if lc is None:
        return str(p).replace("<包>", PKG).replace("<工作区>", w)
    return lc.resolve_placeholders(p, w)


def _in_scope_dirs(t, ps):
    """t 是否落在目录白名单 ps 内。

    scope 写的是**目录**（`<包>/scripts`），须按"目录内"判定而非精确相等——
    否则 `<包>/scripts/harness.py` 永远不在白名单里。
    """
    return any(t == p or t.startswith(p.rstrip("/") + "/") for p in ps)


def _loop_a_scope_check(cfg, w, target):
    """Loop A 写前越界校验（loop_a.forbidden_paths + loop_a.scope）——**唯一实现**。

    同一份判定供两处消费：`loop check-path` 与 `loop batch-open` 的声明文件校验。
    若各写一份，改 scope 时只改一处 ⇒ 另一处的"越界拦截"就成了摆设
    （dual-loop-governance.md §8 第 3 项自认"非代码级强制"的同型病）。

    返回 (ok, msg, detail)；ok=False 时 msg 可直接打印。
    """
    la = cfg.get("loop_a", {}) or {}
    t = os.path.abspath(target)
    forb = [_resolve_placeholders(p, w) for p in (la.get("forbidden_paths") or [])]
    hits = [p for p in forb if _glob_match(t, p)]
    if hits:
        return False, (f"Loop A 越界：{t}\n   命中禁区 {hits}——"
                       f"Loop A 只许改专家团自身，不得触碰用户课件目录。"), \
            {"kind": "forbidden", "path": t, "hits": hits}
    scope = [_resolve_placeholders(p, w) for p in (la.get("scope") or [])]
    if scope and not _in_scope_dirs(t, scope):
        return False, f"Loop A 越权：{t} 不在白名单 scope 内（{scope}）。", \
            {"kind": "out_of_scope", "path": t, "scope": scope}
    return True, "", {"kind": "ok", "path": t, "scope": scope, "forbidden": forb}


def _parse_csv(s):
    """逗号分隔列表（--files / --regression / --elements 共用）。"""
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def _git_pkg(argv):
    """在**包目录**跑 git；返回 (stdout, 失败原因)。失败时 stdout=None。

    Loop A 改的是包内文件，故工作副本状态只能问包目录的 git——不能拿 cwd 的
    仓库状态冒充（那正是"拿别人的成绩单算自己的进度"同型错误）。
    """
    try:
        p = subprocess.run(["git", "-C", PKG] + list(argv),
                           capture_output=True, text=True, timeout=20)
    except Exception as e:
        return None, f"git 不可用（{type(e).__name__}: {e}）"
    if p.returncode != 0:
        return None, ((p.stderr or p.stdout or "").strip()[:200] or f"git exit {p.returncode}")
    return p.stdout, ""


def _git_changed_files(scope=None):
    """包目录当前改动文件的**绝对路径**集合。不可得时返回 (None, 原因)。

    ⚠ 必须转成绝对路径：声明文件（--files）是绝对路径，两边口径不一致 ⇒
      集合差集把"确实声明过的文件"也算成越界改动（实测即踩到：声明
      scripts/harness.py 却被判 undeclared_changes）——假阳性与漏判同样致命。

    ⚠ v3.28.7（2026-11-04 两态区分修正 · LRN-20261104-006）：
      **本函数不过滤 scope**（全量返回），两态区分下移到
      `loop_contract.patch_discipline_check`：
        · scope 内未声明 ⇒ 硬拒（保住最小补丁纪律）
        · scope 外超出   ⇒ note 不阻断（保住「工作区洁净度 ≠ 生产判据」）
      ⚠ 上一版曾在此处按 scope 过滤 ⇒ scope 内的未声明改动也不再被检出
        ⇒ `patch_discipline=minimal` 实质失效（实测 42/0 假绿）。
        保留 `scope` 形参仅为**接口兼容**（调用方仍可传，但不再影响返回集）。
    """
    out, why = _git_pkg(["status", "--porcelain", "-uall"])
    if out is None:
        return None, why
    changed = []
    for line in out.splitlines():
        if len(line) < 4:
            continue
        rest = line[3:].strip()
        if " -> " in rest:          # 重命名：R  old -> new
            old, new = rest.split(" -> ", 1)
            changed += [old.strip().strip('"'), new.strip().strip('"')]
        else:
            changed.append(rest.strip().strip('"'))
    # ⚠ v3.31.1（2026-11-11 目录折叠口径修复 · LRN-20261111-026）：
    #   `git status --porcelain`（默认 -unormal）把**未跟踪目录**折叠成目录名
    #   （`?? references/approved-examples/`），而声明集存的是**目录内文件**
    #   （`references/approved-examples/README.md`）⇒ 同一份改动两侧口径不一致
    #   ⇒ 已声明文件反被判 `undeclared_changes` 硬拒（假阳性），且**新增文件
    #   漏检**（只看到目录名，看不到目录内实际改了哪些文件）⇒ 最小补丁纪律
    #   双重失效：既误拒又漏判。
    #   修法：`-uall` 展开为逐文件，**再**用 os.walk 兜底扫描目录条目
    #   （-uall 对已 git 跟踪的目录也逐文件展开；未跟踪目录同理）。
    #   反向保护：声明集里的**目录**声明（如 `--files references/approved-examples`）
    #   仍应视为覆盖其下文件 ⇒ 比对时按「声明目录 ⇒ 覆盖目录内文件」归一。
    resolved = []
    for c in changed:
        if not c:
            continue
        ap = os.path.abspath(os.path.join(PKG, c))
        if os.path.isdir(ap):
            for root, dirs, files in os.walk(ap):
                dirs[:] = [d for d in dirs if d != ".git"]
                for fn in files:
                    resolved.append(os.path.abspath(os.path.join(root, fn)))
        else:
            resolved.append(ap)
    # 去重但保序
    seen, uniq = set(), []
    for p in resolved:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq, ""


def _pre_edit_snapshot(declared):
    """MESO-03：开工快照——逐声明文件记录「开批时刻是否已有未提交改动」。

    病灶：patch_discipline 只对账「收批时刻改动集合 ⊆ 声明集合」；若声明文件
    在**开批前**就已是 dirty（上一批没收干净 / 外部进程改过），收批时这些旧账
    会被算进本批 actual ⇒ 纪律误判。快照留痕后 close 浮出，归因有客观依据
    （不改纪律判定，只补可回放证据层）。
    git 不可得时 dirty=None + error 留痕——**不得静默当 clean**（同型病：
    「拿不到证据」冒充「证据显示干净」）。
    """
    snap = {}
    for ap in declared:
        rel = os.path.relpath(ap, PKG)
        out, why = _git_pkg(["status", "--porcelain", "--", rel])
        if out is None:
            snap[rel] = {"dirty": None, "worktree_blob": None, "error": why}
            continue
        dirty = bool(out.strip())
        ent = {"dirty": dirty, "worktree_blob": None}
        if dirty:
            h, _w = _git_pkg(["hash-object", ap])
            ent["worktree_blob"] = (h or "").strip() or None
        snap[rel] = ent
    return snap


def _resolve_declared_file(f):
    """声明文件解析：绝对路径原样；相对路径优先按 cwd，其次按**包根**（Loop A 改的是包内文件）。"""
    if os.path.isabs(f):
        return os.path.abspath(f)
    c = os.path.abspath(f)
    if os.path.exists(c):
        return c
    pk = os.path.abspath(os.path.join(PKG, f))
    if os.path.exists(pk):
        return pk
    return c


def _glob_match(path, pattern):
    """通配匹配（fnmatch 不认 ** 的递归语义，此处自行转正则）。

    规则：`**/` → 任意层级目录；`**` → 任意字符；`*` → 单层非分隔符；`?` → 单字符。
    """
    out, i = "", 0
    pat = pattern.replace("\\", "/")
    while i < len(pat):
        if pat[i:i + 3] == "**/":
            out += "(?:.*/)?"     # 也匹配零层：<工作区>/**/*.pptx 命中工作区根下的 pptx
            i += 3
            continue
        if pat[i:i + 2] == "**":
            out += ".*"
            i += 2
            continue
        if pat[i] == "*":
            out += "[^/]*"
        elif pat[i] == "?":
            out += "[^/]"
        else:
            out += re.escape(pat[i])
        i += 1
    return re.match("^" + out + "$", path.replace("\\", "/")) is not None


def _parse_kv_list(s):
    """解析 'I-001,I-002' 或 'I-001=a.md,I-002=b.md' 形式的命令行参数。"""
    out = []
    for part in (s or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            out.append((k.strip(), v.strip()))
        else:
            out.append((part, ""))
    return out


# ── v3.20.0 B：Loop A 批次门（loop_a 三件套的执行者）────────────────────
def _loop_a_state(cfg, w):
    """读 Loop A 状态（不存在 → 空字典）；返回 (st, path)。"""
    p, notes = _loop_path_for(cfg, w, "a")
    _lc_note(notes)
    if not os.path.exists(p):
        return {}, p
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return (d if isinstance(d, dict) else {}), p
    except Exception as e:
        print(f"⚠ loopA_state.json 解析失败（{e}），按空状态处理", file=sys.stderr)
        return {}, p


def _loop_reflow(args, cfg):
    """缺陷回流台账校验（v3.28.2 B1 · Loop A D6/P0-1 缺口的执行器）。

    背景（本轮十三维度诊断实测）：Loop A 长期存在「**改规则不改输出**」——
    config/references 的判据条款改了、判据代码也改了，同一任务重跑的产出却
    **毫无变化**，而全包没有任何触发记录与台账（rg「回流/改规则不改输出」0 命中）。
    ⇒ 规则改动与产出效果之间无可回证的链路。

    本动作把「改规则」升级为「须附产出证据」：读台账 → 逐条校验字段齐备、
    产出证据或豁免齐备、`rule_hash_after` 与**当前文件** sha256 一致（防事后改账）。

    ⚠ 只读动作：不改任何状态文件。台账路径优先级 = --file > yaml#defect_reflow.ledger。
    """
    lc = _lc()
    notes = []
    rc = lc.defect_reflow_cfg(cfg, notes)
    rel = (getattr(args, "file", "") or "").strip() or rc["ledger"]
    path = rel if os.path.isabs(rel) else os.path.join(PKG, rel)
    if not os.path.isfile(path):
        print(f"⛔ 缺陷回流台账不存在：{path}\n"
              f"   → 台账唯一源 = config/harness.yaml#defect_reflow.ledger"
              f"（{rc['ledger']}）；禁另建平行台账。", file=sys.stderr)
        return 3
    try:
        import yaml  # noqa
        with open(path, encoding="utf-8") as f:
            ledger = yaml.safe_load(f) or {}
    except Exception as e:
        print(f"⛔ 台账解析失败（{type(e).__name__}: {e}）：{path}", file=sys.stderr)
        return 4
    # ── 计算 rule_ref 涉及文件的 sha256（每文件一次）─────────────────────
    file_hashes = {}
    for e in (ledger.get("entries") or []) if isinstance(ledger, dict) else []:
        if not isinstance(e, dict):
            continue
        ref = str(e.get("rule_ref") or "").split("#", 1)[0].strip()
        if not ref or ref in file_hashes:
            continue
        fp = ref if os.path.isabs(ref) else os.path.join(PKG, ref)
        if os.path.isfile(fp):
            try:
                with open(fp, "rb") as f:
                    file_hashes[ref] = hashlib.sha256(f.read()).hexdigest()
            except Exception:
                pass
    ok, problems, summary = lc.defect_reflow_check(cfg, ledger, file_hashes, notes)
    _lc_note(notes)
    print(json.dumps({"ok": ok, "ledger": path, "entries": summary["entries"],
                      "hashed_files": sorted(file_hashes),
                      "problems": problems, "notes": notes},
                     ensure_ascii=False, indent=2))
    if not ok:
        print(f"⛔ 缺陷回流台账不通过：{len(problems)} 处"
              f"（判据源 config/harness.yaml#defect_reflow）", file=sys.stderr)
        return 1
    print(f"[reflow] ✓ 台账合规（{summary['entries']} 条：字段齐备、"
          f"产出证据/豁免齐备、rule_hash_after 与当前文件一致）")
    return 0


def _regression_suite_exists(name):
    """B19：回归套件名真实性判据（batch-close 用）。

    合法形态（满足其一）：
      · name == "ensure_settings"（内置执行器，非 test_ 前缀形态）；
      · scripts/<name>.py 存在（声明名本身带 test_ 前缀，如 test_domain_pack）；
      · scripts/test_<name>.py 存在（声明名是裸名，如 test_harness 声作 harness——
        regression_required 历史三项就是裸名形态）。
    为什么必须 fail-closed：收批证据（回归清单）本身无真实性核验时，
    「声明跑过」与「真的跑过」在状态文件里不可区分——这是 v3.4.2
    verify-artifact 治过的 self-report 失真在批次门上的复发。
    """
    n = str(name or "").strip()
    if not n:
        return False
    if n == "ensure_settings":
        return True
    sc = os.path.join(PKG, "scripts")
    return os.path.isfile(os.path.join(sc, f"{n}.py")) or \
        os.path.isfile(os.path.join(sc, f"test_{n}.py"))


def _batch_seq(bid):
    """B19：批次 id 的排序键——b<unix秒> 形态取数值；非形态按字符串排序兜底。"""
    s = str(bid or "")
    if s.startswith("b") and s[1:].isdigit():
        return (1, int(s[1:]))
    return (0, s)


def _open_batches(batches):
    """**未闭合且未废弃**的批次 id 列表（口径真源，单一函数）。

    病灶（任务F·病灶⑤，主理人 2026-11-04 隔离取证）：
      `batch-gc --drop-open` 的 `before_open` 统计**认** `abandoned`，
      而 `batch-close` 的归属校验 `opened_ids` **不认** ⇒
      两处对「什么算未闭合批次」的口径不一致 ⇒
      **标记废弃 ≠ 判定废弃** ⇒ 已显式废弃的批次仍会被算进
      `batch-close` 的「最新未闭合批次」候选集 ⇒
      ① 真正的最新批次可能因一个已废弃的更晚批次而收不掉（stale 误拦）
      ② `batch-gc` 报告的 open 数与 `batch-close` 实际认定的 open 数对不上
         ⇒ 操作成功但效果为零。

    判据（三重合取，与 `batch-gc` 的 `before_open` 逐字对齐）：
      是 dict 形态  ∧  未 closed  ∧  未 abandoned

    ⚠ 返回 **list** 而非 set：下游 `max(opened_ids, key=_batch_seq)` 需要
      可迭代有序容器，且 JSON 输出里 `"open_batches": opened_ids` 要求可序列化。
      list 保序（dict 插入序），满足全部下游用法。
    """
    return [k for k, v in batches.items()
            if isinstance(v, dict) and not v.get("closed")
            and not v.get("abandoned")]


# ── 任务F·病灶②：回归实测证据（evidence）通道 ───────────────────────────
# 病灶（P0 级纪律漏洞，主理人 2026-11-04 20:15–20:18 实测取证）：
#   `b["regression_ran"] = ran` 里的 ran 就是 `--regression` **命令行传入的名字列表**
#   —— 它是**声明**，不是实测。B19 的真实性校验只验「套件名真实存在」，
#   **从不验「套件是否真跑过」**。⇒ 纯声明即可收批：实测 b1793794707 在 **1 秒内**
#   完成 open→close，却记录了 7 项回归清单（这 7 项从未真正执行）。
#   连带：契约测试若传满 `loop_a.regression_required`，可**凭空闭合真包账本里
#   任意一个最新的 open 批次**。
#
# ⚠ B19 自己的注释（harness.py:5872 一带）写着「『跑过回归』可以是幻觉声明
#   （self-report 失真的最新变种）」——本批就是补上该防护的**下一层**：
#   从「名字像真的」升级到「**证据是真的**」。
#
# 语义分列（**不改字段名**，避免破坏既有测试与账本读取点）：
#   · regression_ran       —— **声明**（--regression 传入的名字列表），保持既有行为
#   · regression_verified  —— **实测**（--regression-evidence 提供的证据清单）
#   · confirmed            —— 账本里**唯一**代表「这批验收过」的标记
#   · confirmed_reason     —— confirmed 的理由（evidence_ok / no_regression_evidence
#                             / evidence_rc_nonzero）
#
# 降级规则（fail-closed，但不过度阻断——过度阻断会让所有历史批次命令失效）：
#   ┌ 情形                                   │ 行为                                    │
#   ├────────────────────────────────────────┼────────────────────────────────────────┤
#   │ 有 evidence，覆盖全部名单，每项 rc=0    │ confirmed=true，正常收批                │
#   │ 有 evidence，某项 rc≠0                 │ **rc=1 拒绝收批**，点名哪一项失败        │
#   │ 无 evidence                            │ **不拒绝**（向后兼容），confirmed=false  │
#   │                                        │ + confirmed_reason=no_regression_evidence │
#   │                                        │ + regression_verified=[] + stderr ⚠ 警告 │
#   │ 有 evidence 但套件名对不上 --regression │ **rc=2 拒绝**（fail-closed，防张冠李戴） │
#   └────────────────────────────────────────┴────────────────────────────────────────┘
#
# ⚠ 关键理由：`confirmed: true` 是账本里唯一代表「这批验收过」的标记。
#   若未提供实测证据却仍置 confirmed=true ⇒ 漏洞原样保留 ⇒ **必须降级**。
#   但**不阻断**（否则历史批次命令全部失效，且「降级」本身已把信息落进账本）。


class _EvidenceError(Exception):
    """回归实测证据不可用（文件缺失 / JSON 非法 / 结构非法）。

    区分于「证据显示失败」：证据**不可用** ⇒ rc=2（用法错，fail-closed）；
    证据**可用但某项 rc≠0** ⇒ rc=1（回归失败）。
    """

    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


#: v3.31.4 方案A（B1.2）：最近一次加载的证据文件的批次归属（裁决层读取）
_EVIDENCE_LAST_PAYLOAD = {}


def _load_regression_evidence(path):
    """读并解析回归实测证据文件（--regression-evidence）。

    证据文件格式（唯一格式）：
        {
          "suites": [
            {"suite": "ensure_settings", "rc": 0, "duration_s": 2451.3},
            {"suite": "test_harness",     "rc": 0, "duration_s": 12.1}
          ]
        }

    返回 (suites, path_abs)；suites 为规范化后的 list[dict]（含 suite/rc/duration_s）。

    失败一律抛 _EvidenceError（rc=2，fail-closed）——理由同
    `_load_quality_from_verify_json`：证据不可得时**不按 0 处理、不静默取默认**，
    静默取 0 会造出「回归全绿」的假象（比不取数更危险）。
    """
    p = os.path.abspath(str(path))
    if not os.path.isfile(p):
        raise _EvidenceError(f"实测证据文件不存在：{p}")
    try:
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
    except Exception as e:
        raise _EvidenceError(f"实测证据文件不可解析：{p}（{type(e).__name__}: {e}）")
    if not isinstance(doc, dict):
        raise _EvidenceError(
            f"实测证据顶层不是对象：{p}（{type(doc).__name__}）——"
            f"期望 {{'suites': [...]}}")
    raw = doc.get("suites")
    if not isinstance(raw, list) or not raw:
        raise _EvidenceError(
            f"实测证据缺 suites 段或为空：{p}（顶层键 {sorted(doc)}）——"
            f"期望 {{'suites': [{{'suite': ..., 'rc': ...}}]}}")
    suites = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise _EvidenceError(
                f"实测证据 suites[{i}] 不是对象：{p}（{type(item).__name__}）")
        name = str(item.get("suite") or "").strip()
        if not name:
            raise _EvidenceError(f"实测证据 suites[{i}] 缺 suite 名：{p}")
        rc = item.get("rc")
        if isinstance(rc, bool) or not isinstance(rc, int):
            raise _EvidenceError(
                f"实测证据 suites[{i}]（{name}）的 rc 非法：{rc!r}——"
                f"须为整数（0=通过，非 0=失败）")
        dur = item.get("duration_s")
        if isinstance(dur, bool) or not isinstance(dur, (int, float)):
            dur = None
        _item = {"suite": name, "rc": int(rc),
                 "duration_s": float(dur) if dur is not None else None}
        # v3.31.4 方案A（B1.1③）：透传 status（skip/timeout/环境受限标记）——
        #   裁决层据此拒收「rc=0 但未实跑」的套件（旧版规范化把它丢了）。
        _st = str(item.get("status") or "").strip()
        if _st:
            _item["status"] = _st
        suites.append(_item)
    # v3.31.4 方案A（B1.2）：把证据文件顶层的批次归属挂到本函数属性上，
    #   供 _regression_evidence_verdict 读取（模块级单次调用契约，无并发）。
    global _EVIDENCE_LAST_PAYLOAD
    _EVIDENCE_LAST_PAYLOAD = {"batch_id": str(doc.get("batch_id") or ""),
                              "start_commit": str(doc.get("start_commit") or "")}
    return suites, p


def _evidence_suite_names(suites):
    """证据里的套件名集合（去重）。"""
    return {str(s.get("suite") or "").strip() for s in (suites or [])
            if str(s.get("suite") or "").strip()}


def _evidence_failures(suites):
    """证据里 rc≠0 的项（按证据文件里的出现顺序）。"""
    return [s for s in (suites or []) if int(s.get("rc") or 0) != 0]


def _regression_evidence_verdict(args, ran, batch=None):
    """回归实测证据裁决（batch-close 用）——**声明**与**实测**分列的判定层。

    返回一个 dict：
      ok        —— bool，是否放行收批
      rc        —— 拒绝时的退出码（1=证据显示失败 / 2=证据不可用或张冠李戴）
      reason    —— reason 码（放行时为 confirmed_reason）
      confirmed —— 放行后账本里的 confirmed 值（**唯一**代表「这批验收过」）
      verified  —— 放行后落账的 regression_verified（实测证据列表）
      detail    —— 补充信息（写进 JSON 输出与 trace）

    ⚠ **不静默取默认**：证据不可得时既不按「全绿」也不按「全红」处理，
      而是按 rc=2 fail-closed（证据不可用 = 用法错），批次保持 open。
    """
    ev_path = (getattr(args, "regression_evidence", "") or "").strip()
    ran_names = {str(x).strip() for x in (ran or []) if str(x).strip()}

    # ── 情形 A：未提供实测证据 ⇒ 放行但**降级**（向后兼容 + 漏洞封堵）────
    if not ev_path:
        return {"ok": True, "rc": 0, "reason": "no_regression_evidence",
                "confirmed": False, "verified": [],
                "detail": {"evidence": None,
                           "warning": "本次收批未提供实测证据 ⇒ 账本只能记录「声明」，"
                                      "不能记录「已验证」"}}

    # ── 情形 B：提供了证据 ⇒ 解析（不可用 ⇒ rc=2 fail-closed）──────────
    try:
        suites, abs_path = _load_regression_evidence(ev_path)
    except _EvidenceError as e:
        return {"ok": False, "rc": int(getattr(e, "code", 2) or 2),
                "reason": "evidence_invalid", "confirmed": False, "verified": [],
                "detail": {"evidence": os.path.abspath(ev_path),
                           "error": str(e),
                           "hint": "实测证据格式：{\"suites\": [{\"suite\": ..., "
                                   "\"rc\": 0, \"duration_s\": ...}]}"}}

    ev_names = _evidence_suite_names(suites)

    # ── 情形 B-1：套件名与 --regression 名单对不上 ⇒ rc=2（防张冠李戴）──
    #   两个方向都算「对不上」：
    #     · missing —— 证据少一项（没覆盖全部名单 ⇒ 有声明项没实测）
    #     · extra   —— 证据多一项（名单外的套件 ⇒ 张冠李戴/别的批次的证据）
    missing = sorted(ran_names - ev_names)
    extra = sorted(ev_names - ran_names)
    if missing or extra:
        return {"ok": False, "rc": 2, "reason": "evidence_suite_mismatch",
                "confirmed": False, "verified": [],
                "detail": {"evidence": abs_path,
                           "declared": sorted(ran_names),
                           "evidence_suites": sorted(ev_names),
                           "missing": missing, "extra": extra,
                           "hint": "实测证据的套件集合必须与 --regression 名单**完全一致**"
                                   "（少一项 = 有声明无实测；多一项 = 张冠李戴）"}}

    # ── 情形 B-2：证据可用但某项 rc≠0 ⇒ rc=1 拒绝收批（点名哪项失败）──
    fails = _evidence_failures(suites)
    if fails:
        return {"ok": False, "rc": 1, "reason": "evidence_rc_nonzero",
                "confirmed": False, "verified": [],
                "detail": {"evidence": abs_path,
                           "failed": [{"suite": s["suite"], "rc": s["rc"],
                                       "duration_s": s["duration_s"]} for s in fails],
                           "hint": "实测证据显示回归失败 ⇒ 不得收批"}}

    # ── 情形 B-2b（v3.31.4 方案A · B1.1③ 第二层）：证据含 skip ⇒ 拒收 ────
    #   「rc=0 但套件被 skip/timeout/环境受限」= 改坏生产代码也能收批的旁路。
    #   判据与 ensure_settings#has_env_skip 同构：status 字段非空即为跳过
    #   （run_regression 只在套件未实跑完成时写 status）。
    skips = [s for s in (suites or []) if str(s.get("status") or "").strip()]
    if skips:
        return {"ok": False, "rc": 1, "reason": "evidence_contains_skip",
                "confirmed": False, "verified": [],
                "detail": {"evidence": abs_path,
                           "skipped": [{"suite": s["suite"],
                                        "status": s.get("status")} for s in skips],
                           "hint": "证据含 skip/timeout/环境受限的套件 ⇒ 该套件**未实跑**，"
                                   "不得作为「已验证」收批（B1.1③：skip 阻断发布）。"
                                   "先消除跳过根因再重跑回归"}}

    # ── 情形 B-2c（v3.31.4 方案A · B1.2）：证据缺批次归属 ⇒ 拒收 ────────
    #   旧版证据无 batch_id/start_commit ⇒ 旧批次的证据可复用收新批（张冠李戴）。
    #   run_regression 已升级为写批次归属；缺失即旧格式证据，fail-closed。
    ev_batch = _EVIDENCE_LAST_PAYLOAD.get("batch_id", "")
    ev_start = _EVIDENCE_LAST_PAYLOAD.get("start_commit", "")
    # r6 评审（F1）：优先用**已解析**的批次 id——免 --batch 的单开批路径上
    # args.batch 是空串，拿它对账必假阳性拒收（closing_batch=""）。
    want_batch = str((batch or {}).get("id")
                     or getattr(args, "batch", "") or "").strip()
    if not ev_batch or not ev_start:
        return {"ok": False, "rc": 2, "reason": "evidence_missing_batch_binding",
                "confirmed": False, "verified": [],
                "detail": {"evidence": abs_path,
                           "hint": "证据缺 batch_id/start_commit（旧格式）⇒ 无法证明"
                                   "证据属于本批 ⇒ 不得收批（B1.2）。请用升级后的 "
                                   "run_regression.py 重新生成证据"}}
    if ev_batch != want_batch:
        return {"ok": False, "rc": 2, "reason": "evidence_batch_mismatch",
                "confirmed": False, "verified": [],
                "detail": {"evidence": abs_path, "evidence_batch": ev_batch,
                           "closing_batch": want_batch,
                           "hint": "证据属于批次 " + ev_batch + "，不能用来收批次 "
                                   + want_batch + "（张冠李戴防护，B1.2）"}}

    # ── 情形 B-2d（r5 · M-06）：证据 start_commit 须等于批次 start_commit ──
    #   病灶：B1.2 只对 batch_id，start_commit 只判非空 ⇒ 旧批次的证据改个
    #   batch_id 就能收新批（张冠李戴的第二条通道）。
    #   r6 评审（F2）：比较用**互相前缀**（任一方是另一方的前缀即同基线）——
    #   [:12] 截断对 <12 位输入（git 默认短格式 7 位）必假阳性；批次无
    #   start_commit（非 git 环境）时跳过不校验。
    _want_start = str((batch or {}).get("start_commit") or "").strip()
    if _want_start and ev_start:
        if not (ev_start.startswith(_want_start) or _want_start.startswith(ev_start)):
            return {"ok": False, "rc": 2, "reason": "evidence_start_commit_mismatch",
                    "confirmed": False, "verified": [],
                    "detail": {"evidence": abs_path,
                               "evidence_start_commit": ev_start[:12],
                               "batch_start_commit": _want_start[:12],
                               "hint": "证据产生于另一基线（start_commit 不符）⇒ 不能证明"
                                       "它属于本批 ⇒ 不得收批（M-06）"}}

    # ── 情形 B-3：证据齐备且全绿 ⇒ confirmed=true（正常收批）───────────
    return {"ok": True, "rc": 0, "reason": "evidence_ok",
            "confirmed": True, "verified": suites,
            "detail": {"evidence": abs_path, "batch_id": ev_batch,
                       "start_commit": ev_start[:12],
                       "suites": sorted(ev_names)}}


def _loop_batch(args, cfg, w, actor=""):
    """Loop A 批次门：batch-open / batch-close / batch-status。

    为什么这三条必须由代码执行（此前它们是 harness.yaml#loop_a 里的纯声明，零读取者）：
      · confirm_before_each_batch —— "每批修改前停一次"无人拦就等于没写；
      · patch_discipline=minimal —— **改动集合 ⊆ 声明集合**是可判定的；
        "改得多不多、该不该改"不可判定（代码不碰，也不宣称自己判了）；
      · regression_required —— 缺一即不合格："跑了两项就算了"是 Loop A 最典型的
        自评失真入口（自评失真在本包已反复造成返工）。

    ⚠ 状态文件走 loop_a.state_file（**包目录**下），与 Loop B 状态互不干扰。

    ⚠ v3.32.0（HAR-F11）：批次门与 `--loop a` 的非批次动作写**同一个** Loop A
    账本（loop_a.state_file）⇒ 两个写者必须共用同一把锁，否则并发时后写者
    用旧快照覆盖先写者（丢更新），且批次门的读-判-写事务完全不受保护。
    锁取 _StateLock(w, "a")（= 账本路径 + ".lock"）⇒ 与 cmd_loop 的
    `--loop a` 分支完全一致 ⇒ 两边互斥。
    ⚠ batch-status 是**只读**：写方走原子写（临时文件 → rename）⇒ 读方只会
    看到旧版或新版、不会看到半截态 ⇒ 只读不持锁（免被写方长事务无谓阻塞）。
    """
    action = getattr(args, "action", "")
    if action == "batch-status":
        lc = _lc()
        st, path = _loop_a_state(cfg, w)
        return _loop_batch_dispatch(args, cfg, w, actor, lc, st, path)
    with _StateLock(w, "a"):
        lc = _lc()
        st, path = _loop_a_state(cfg, w)
        return _loop_batch_dispatch(args, cfg, w, actor, lc, st, path)


def _loop_batch_dispatch(args, cfg, w, actor, lc, st, path):
    """批次门各动作的分派（读-判-写已在调用方的 _StateLock 内）。

    ⚠ 拆出来的原因：HAR-F11 要求**整段读-判-写**在锁内完成 ⇒ 状态读取
    必须在持锁之后发生（否则读到的快照可能已被别的写者覆盖）。
    """
    batches = st.setdefault("batches", {}) if isinstance(st.get("batches"), dict) \
        else st.setdefault("batches", {})

    # ── batch-status：当前批次 + **每个判据键的取值来源**（回落必须可见）──
    if args.action == "batch-status":
        notes = []
        bcfg = lc.loop_a_batch_cfg(cfg, notes)
        src = _judge_sources(notes, "loop_a", list(bcfg.keys()))
        judge = {k: {"value": bcfg[k], "source": src[k]["source"], "note": src[k]["note"]}
                 for k in bcfg}
        bid = (getattr(args, "batch", "") or "").strip()
        pick = {bid: batches[bid]} if bid and bid in batches else dict(batches)
        out = {"loop": "A", "state_file": path, "batches": pick, "judge": judge,
               "batch_id": bid, "notes": notes}
        if bid and bid not in batches:
            out["warning"] = f"批次 {bid} 未登记（已登记的：{sorted(batches)}）"
        _lc_note(notes)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    # ── B20 ③（第三轮诊断 P2-1）：batch-gc 批次历史压缩 ──────────────────
    # 病灶：71 批次 / 200KB 无限膨胀（对照 snapshot LRU keep=3、task_state
    #   state_history_keep=10——loopA 批次是唯一无压缩策略的状态面）；
    #   28 个测试残留未闭合批次稀释「未闭合=在途」信号。
    # 策略：**显式触发**（不自动）——closed 且超出保留数（默认 20）的批次
    #   压入 st["archived_batches"] 摘要区（只留 id/theme/closed_at 三元组）；
    #   误开批次走 --drop-open 显式废弃（标记 abandoned，不静默删——留痕可溯）。
    if args.action == "batch-gc":
        keep = getattr(args, "keep", 0) or 0
        dry = bool(getattr(args, "dry_run", False))
        drop_ids = _parse_csv(getattr(args, "drop_open", ""))
        # 保留数取自 yaml#loop_a.batch_history_keep（B20 新增键），回落 20
        # r40 MESO-05：bcfg 恒取（history_keep 也要用）——此前只在 keep<=0 分支取，
        #   传 --keep 时 bcfg 未定义 ⇒ history_keep 无从读。
        notes = []
        bcfg = lc.loop_a_batch_cfg(cfg, notes)
        if keep <= 0:
            keep = int(bcfg.get("batch_history_keep", 20) or 20)
        _lc_note(notes)
        closed_ids = sorted((k for k, v in batches.items()
                             if isinstance(v, dict) and v.get("closed")),
                            key=_batch_seq)
        # closed 且超出最近 keep 个 ⇒ 待压缩
        to_archive = closed_ids[:-keep] if len(closed_ids) > keep else []
        arch = st.setdefault("archived_batches", [])
        # r40 MESO-05：history 压缩保留数（超出的移入 archived_history，不删除）
        hist = st.get("history") if isinstance(st.get("history"), list) else []
        hkeep = int(bcfg.get("history_keep", 200) or 200)
        plan = {"archive": to_archive, "drop_open": drop_ids,
                "keep": keep, "dry_run": dry,
                "history_archive": max(0, len(hist) - hkeep),
                "history_keep": hkeep,
                "before_batches": len(batches),
                "before_open": len(_open_batches(batches))}
        # 误开批次显式废弃：只允许废弃**未闭合**批次，且必须给出理由级参数（显式列出 id）
        for did in drop_ids:
            if did not in batches:
                print(json.dumps({"ok": False, "reason": "unknown_batch",
                                  "batch": did, "batch_id": did,
                                  "hint": "--drop-open 只接受已登记的批次 id"},
                                 ensure_ascii=False, indent=2), file=sys.stderr)
                return 2
            if batches[did].get("closed"):
                print(json.dumps({"ok": False, "reason": "batch_already_closed",
                                  "batch": did, "batch_id": did,
                                  "hint": "closed 批次走 archive 路径，不走 drop-open"},
                                 ensure_ascii=False, indent=2), file=sys.stderr)
                return 2
        if dry:
            plan["after_batches"] = len(batches) - len(to_archive) - len(drop_ids)
            print(json.dumps({"ok": True, "mode": "dry-run", "plan": plan},
                             ensure_ascii=False, indent=2))
            return 0
        for k in to_archive:
            b = batches[k]
            arch.append({"id": b.get("id", k), "theme": b.get("theme", ""),
                         "closed_at": b.get("closed_at", ""),
                         "archived_at": now_iso()})
            del batches[k]
        for k in drop_ids:
            batches[k]["abandoned"] = True
            batches[k]["abandoned_at"] = now_iso()
        _loop_mark_writer(st, actor)
        _loop_hist(st, "batch_gc", {"archived": len(to_archive),
                                    "dropped_open": len(drop_ids), "keep": keep})
        # r40 MESO-05：history 压缩（本次 batch_gc 流水之后）——超 history_keep 的
        #   最老条目移入 archived_history（不删除，可追溯）
        _hist_now = st.get("history") or []
        if len(_hist_now) > hkeep:
            st.setdefault("archived_history", []).extend(_hist_now[:-hkeep])
            st["history"] = _hist_now[-hkeep:]
        _trace(w, cfg, "batch_close", actor,
               {"loop": "a", "action_detail": "batch-gc",
                "archived": len(to_archive), "dropped_open": len(drop_ids),
                "keep": keep})
        _atomic_write_json(path, st)
        print(json.dumps({"ok": True, "archived": len(to_archive),
                          "dropped_open": len(drop_ids), "keep": keep,
                          "batches_now": len(batches),
                          "archived_total": len(arch), "state_file": path},
                         ensure_ascii=False, indent=2))
        return 0

    # ── batch-open：开工前声明 + 越界校验 + 起基线 commit ────────────────
    if args.action == "batch-open":
        files = _parse_csv(getattr(args, "files", ""))
        if not files:
            print("用法错误：batch-open 必须带 --files a.py,b.py——"
                  "loop_a.patch_discipline=minimal 要求**开工前**声明本批将改动的文件"
                  "（不声明即无从判定是否最小）", file=sys.stderr)
            return 2
        declared, rejected = [], []
        for f in files:
            ap = _resolve_declared_file(f)
            ok, msg, detail = _loop_a_scope_check(cfg, w, ap)
            if ok:
                declared.append(ap)
            else:
                rejected.append({"file": f, "resolved": ap, "kind": detail.get("kind"),
                                 "reason": msg})
        if rejected:
            print(json.dumps({"ok": False, "rejected": rejected,
                              "note": "声明文件必须先过 Loop A 越界校验"
                                      "（loop_a.scope / loop_a.forbidden_paths）"},
                             ensure_ascii=False, indent=2))
            print(f"⛔ {len(rejected)} 个声明文件越界/越权 → 批次未开"
                  f"（Loop A 只许改专家团自身，不得触碰用户课件目录）", file=sys.stderr)
            return 1
        notes = []
        bcfg = lc.loop_a_batch_cfg(cfg, notes)
        _lc_note(notes)
        bid = (getattr(args, "batch", "") or "").strip() or f"b{int(time.time())}"
        # r6 评审（F3）：同 id 重开 ⇒ 拒绝（rc=2），既有批次原样保留——
        # 旧实现静默整体替换字典（declared_files / pre_edit_snapshot 一并丢失，
        # 无告警）；同秒双开（自动 id 撞车）同此护栏。
        if bid in batches:
            print(json.dumps({"ok": False, "reason": "batch_id_already_exists",
                              "batch": bid, "batch_id": bid,
                              "hint": "该 id 已登记（显式重复 --batch 或同秒自动 id 撞车）"
                                      "——请换 id 或用 batch-gc 清理误开批次"},
                             ensure_ascii=False, indent=2))
            print(f"⛔ 批次 {bid} 已存在 → 开批被拒，既有批次未动", file=sys.stderr)
            return 2
        commit, why = _git_pkg(["rev-parse", "HEAD"])
        if commit is None:
            print(f"⚠ 取 start_commit 失败：{why}——本批**无起始 commit**，"
                  f"事后无法机器回溯「本批改动了什么」", file=sys.stderr)
            commit = ""
        batches[bid] = {
            "id": bid,
            "theme": getattr(args, "note", "") or "",
            "declared_files": declared,
            "pre_edit_snapshot": _pre_edit_snapshot(declared),
            "patch_discipline": bcfg["patch_discipline"],
            "regression_required": list(bcfg["regression_required"]),
            "opened_at": now_iso(),
            "start_commit": (commit or "").strip() or None,
            "confirmed": False, "closed": False,
        }
        _loop_mark_writer(st, actor)
        _loop_hist(st, "batch_open", {"batch": bid, "files": declared,
                                      "theme": getattr(args, "note", "") or ""})
        # ── B13：批次动作入 trace（P-断3——batch 动作此前只在 state.history，
        #    不在统一 trace 账本 ⇒ 产出链路端到端不可回放）────────────────
        _pre_edited = [k for k, v in batches[bid]["pre_edit_snapshot"].items()
                       if v.get("dirty")]
        _trace(w, cfg, "batch_open", actor,
               {"batch": bid, "loop": getattr(args, "loop", "a"),
                "theme": getattr(args, "note", "") or "",
                "files": [str(f) for f in declared],
                "pre_edited": _pre_edited})
        # ── B21②：批次生命周期接入 gate 事件面（第四轮诊断 F3 可行子集）─────
        # 病灶：gate/verify_tier/trend/sediment 全 0 条——B16 质量闭环三机制
        #   建好后**零生产数据**（Loop A 不产课件，事件面等 Loop B）。
        # 本接线不越权 Loop B：把**工程环自身**的批次生命周期映射进 gate 事件
        #   （deck→batch、counts.p0=开批即拒数），trend 首次有真实数据流。
        # 口径：batch-open 的 p0=越界拒收文件数（declared 全过=0），
        #   p1=0（开批无 warning 面）；deck 字段承载 bid（trend 按 deck 聚合
        #   天然变成按批次聚合）。
        _trace(w, cfg, "gate", actor,
               {"deck": f"[loopA]{bid}", "level": "batch-open", "exit": 0,
                "meaning": "批次开闸（工程环流量）",
                "counts": {"p0": len(rejected), "p1": 0,
                           "declared_files": len(declared)}})
        _atomic_write_json(path, st)
        print(json.dumps({"ok": True, "batch": batches[bid], "batch_id": bid, "state_file": path,
                          "notes": notes}, ensure_ascii=False, indent=2))
        return 0

    # ── batch-extend：受控追加本批声明文件（v3.31.1）────────────────────
    # 病灶（本轮实测）：声明集在 batch-open 时**冻结**且无追加入口 ⇒ 开工后
    #   发现要改的文件不在声明里，只能「废弃重开」或手工改 state json
    #   （绕过留痕）。本轮真实触发：开批后才发现要改
    #   scripts/loop_contract.py 与 agents/*.md，工具不给路径 ⇒
    #   "最小补丁纪律"这条**为了防越权**的纪律，反过来把正常工程动作堵死。
    # 判据（保持纪律强度，不开后门）：
    #   ① 追加文件须过**同一套** Loop A 越界校验（_loop_a_scope_check）——
    #      禁区和 scope 白名单一视同仁；
    #   ② 只能追加到**未闭合、未废弃**的批次（已收批的批次声明集是历史事实，
    #      改它等于事后改账）；
    #   ③ 追加必须**留痕**（state.history + trace 记 before/after 与新增项）；
    #   ④ 只允许**追加**（union），不允许删改既有声明项（避免"先宽后窄"洗白）。
    if args.action == "batch-extend":
        bid = (getattr(args, "batch", "") or "").strip()
        if not bid:
            opened = _open_batches(batches)
            if len(opened) == 1:
                bid = opened[0]
            elif not opened:
                print("用法错误：当前无未关闭批次；batch-extend 须带 --batch <id>",
                      file=sys.stderr)
                return 2
            else:
                print(f"用法错误：有 {len(opened)} 个未关闭批次（{opened}）——"
                      f"须用 --batch <id> 明确指定（不得猜）", file=sys.stderr)
                return 2
        b = batches.get(bid)
        if not isinstance(b, dict):
            print(f"用法错误：批次 {bid} 未登记", file=sys.stderr)
            return 2
        if b.get("closed"):
            print(f"⛔ 批次 {bid} 已收批——声明集是**历史事实**，不得事后改账；"
                  f"如需新改动请开新批次（batch-open）", file=sys.stderr)
            return 1
        if b.get("abandoned"):
            print(f"⛔ 批次 {bid} 已废弃（abandoned）——不得追加声明",
                  file=sys.stderr)
            return 1
        files = _parse_csv(getattr(args, "files", ""))
        if not files:
            print("用法错误：batch-extend 必须带 --files a.py,b.py"
                  "（无新增声明项则本命令无意义）", file=sys.stderr)
            return 2
        declared, rejected = [], []
        for f in files:
            ap = _resolve_declared_file(f)
            ok, msg, detail = _loop_a_scope_check(cfg, w, ap)
            if ok:
                declared.append(ap)
            else:
                rejected.append({"file": f, "resolved": ap, "kind": detail.get("kind"),
                                 "reason": msg})
        if rejected:
            print(json.dumps({"ok": False, "batch_id": bid, "rejected": rejected,
                              "note": "追加声明文件必须先过 Loop A 越界校验"
                                      "（loop_a.scope / loop_a.forbidden_paths）"},
                             ensure_ascii=False, indent=2))
            print(f"⛔ {len(rejected)} 个追加文件越界/越权 → 声明集**未改**", file=sys.stderr)
            return 1
        before = list(b.get("declared_files") or [])
        before_set = {os.path.abspath(x) for x in before}
        added = [p for p in declared if os.path.abspath(p) not in before_set]
        skipped = [p for p in declared if os.path.abspath(p) in before_set]
        b["declared_files"] = before + added
        b["declared_extended_at"] = now_iso()
        # MESO-03：追加文件同样要留「追加时刻是否已 dirty」快照（既有条目不丢）
        if added:
            snap_old = dict(b.get("pre_edit_snapshot") or {})
            snap_old.update(_pre_edit_snapshot(added))
            b["pre_edit_snapshot"] = snap_old
        _pre_edited = [os.path.relpath(p, PKG) for p in added
                       if (b.get("pre_edit_snapshot") or {})
                       .get(os.path.relpath(p, PKG), {}).get("dirty")]
        _loop_mark_writer(st, actor)
        _loop_hist(st, "batch_extend",
                   {"batch": bid, "added": added, "skipped_already_declared": skipped,
                    "declared_before": len(before), "declared_after": len(b["declared_files"])})
        _trace(w, cfg, "batch_extend", actor,
               {"batch": bid, "loop": "a", "added": [str(x) for x in added],
                "skipped": [str(x) for x in skipped],
                "declared_before": len(before), "declared_after": len(b["declared_files"]),
                "pre_edited": _pre_edited})
        _atomic_write_json(path, st)
        print(json.dumps({"ok": True, "batch": bid, "batch_id": bid, "added": added,
                          "skipped_already_declared": skipped,
                          "declared_before": len(before),
                          "declared_after": len(b["declared_files"]),
                          "state_file": path}, ensure_ascii=False, indent=2))
        return 0

    # ── batch-close：确认 → 回归 → 最小补丁 → 收批 ──────────────────────
    bid = (getattr(args, "batch", "") or "").strip()
    if not bid:
        # ⚠ 2026-11-04（任务F·病灶⑤）：同口径收敛到 `_open_batches()`——
        #   已废弃（abandoned）的批次**不算**「未关闭批次」，
        #   否则误开废弃批次会让本批误报「有 N 个未关闭批次」而拒绝收批。
        opened = _open_batches(batches)
        if len(opened) == 1:
            bid = opened[0]
        elif not opened:
            print("用法错误：当前无未关闭批次；batch-close 须带 --batch <id>", file=sys.stderr)
            return 2
        else:
            print(f"用法错误：有 {len(opened)} 个未关闭批次（{opened}）——"
                  f"须用 --batch <id> 明确指定（不得猜）", file=sys.stderr)
            return 2
    b = batches.get(bid)
    if not isinstance(b, dict):
        print(f"用法错误：批次 {bid} 未登记（已登记：{sorted(batches)}）", file=sys.stderr)
        return 2

    notes_all = []
    notes = []
    bcfg = lc.loop_a_batch_cfg(cfg, notes)
    notes_all.extend(notes)
    _lc_note(notes)

    # ① 每批修改前停一次（confirm_before_each_batch）
    if bcfg["confirm_before_each_batch"] and not getattr(args, "confirmed", False):
        print(f"⛔ 批次 {bid} 未获确认（loop_a.confirm_before_each_batch=true）——"
              f"**每批修改前停一次，未确认不动手**；确认后加 --confirmed 重跑。",
              file=sys.stderr)
        print(json.dumps({"ok": False, "batch": bid, "batch_id": bid, "reason": "not_confirmed",
                          "judge_source": "取自 yaml#loop_a.confirm_before_each_batch",
                          "notes": notes_all}, ensure_ascii=False, indent=2))
        return 1

    # ② 回归必跑齐（regression_required）
    ran = _parse_csv(getattr(args, "regression", ""))
    # r35 MESO-02③：未显式给 --regression 但给了 --regression-evidence ⇒ 由证据 suites
    # 派生声明名单（仍经下方 regression_check + 证据双向校验，不放松）。
    if not ran:
        _evp = (getattr(args, "regression_evidence", "") or "").strip()
        if _evp and os.path.isfile(_evp):
            try:
                with open(_evp, encoding="utf-8") as _f:
                    _ev0 = json.load(_f)
                ran = [str(s.get("suite")) for s in (_ev0.get("suites") or [])
                       if isinstance(s, dict) and s.get("suite")]
                if ran:
                    print(f"ℹ 未显式给 --regression ⇒ 由证据 suites 派生声明名单（{len(ran)} 项）",
                          file=sys.stderr)
            except Exception as _e:
                print(f"⚠ 读证据失败（{_e!r}）——--regression 派生为空", file=sys.stderr)
    notes = []
    okr, missing, required, extra = lc.regression_check(cfg, ran, notes)
    notes_all.extend(notes)
    _lc_note(notes)
    if not okr:
        print(json.dumps({"ok": False, "batch": bid, "batch_id": bid, "reason": "regression_incomplete",
                          "missing": missing, "required": required, "ran": ran,
                          "extra": extra, "notes": notes_all},
                         ensure_ascii=False, indent=2))
        print(f"⛔ 回归缺 {len(missing)} 项（共需 {len(required)} 项）：{missing}——"
              f"跑齐再收批（loop_a.regression_required）；"
              f"「跑了两项就算了」是最常见的自评失真入口", file=sys.stderr)
        return 1

    # ── B19 ②b（第三轮诊断 P1-1）：回归套件名真实性校验 ──────────────────
    # 病灶（本轮隔离实证）：传 nonexist_suite 被静默接受且 ok:true——
    #   「跑过回归」可以是幻觉声明（self-report 失真的最新变种）。
    # 判据：声明的每个套件须对应 scripts/test_<name>.py 或 ensure_settings
    #   （内置执行器）——未知名 ⇒ rc=2 拒绝且**不落状态**（fail-closed）。
    unknown = [r for r in ran if not _regression_suite_exists(r)]
    if unknown:
        _trace(w, cfg, "batch_close", actor,
               {"batch": bid, "loop": "a", "ok": False,
                "reason": "unknown_regression_suite",
                "unknown": unknown})
        print(json.dumps({"ok": False, "batch": bid, "batch_id": bid,
                          "reason": "unknown_regression_suite",
                          "unknown_suites": unknown,
                          "hint": "每个声明的套件须对应 scripts/test_<name>.py "
                                  "或 ensure_settings",
                          "notes": notes_all}, ensure_ascii=False, indent=2))
        print(f"⛔ 回归清单含 {len(unknown)} 个不存在的套件：{unknown}——"
              f"「跑过回归」不得是幻觉声明（B19）；批次保持 open", file=sys.stderr)
        return 2

    # ── B19 ②c（第三轮诊断 P1-1 连带）：闭合批次归属校验 ──────────────────
    # 病灶（本轮实证）：诊断探针用假套件名顺手闭合了 28 天前的旧批次
    #   （b1793532390）——任意已开批次可被后续任意一次 batch-close 闭合。
    # 判据：不带 --batch 时若存在多个未闭合批次，**只允许闭合最近开的一个**
    #   （误开批次应显式走 batch-gc 清理，而不是被顺手闭合）。
    # ⚠ 2026-11-04（任务F·病灶⑤）：口径改走 `_open_batches()` 单一真源——
    #   **已废弃（abandoned）的批次不计入**候选集。原实现只判 `closed`，
    #   与 `batch-gc --drop-open` 的 `before_open` 口径漂移 ⇒
    #   「显式废弃」在 batch-close 侧无效 ⇒ 真正的最新批次被已废弃批次误拦。
    opened_ids = _open_batches(batches)
    if opened_ids and bid in opened_ids and bid != max(opened_ids, key=_batch_seq):
        newest = max(opened_ids, key=_batch_seq)
        _trace(w, cfg, "batch_close", actor,
               {"batch": bid, "loop": "a", "ok": False,
                "reason": "stale_batch_close", "newest_open": newest})
        print(json.dumps({"ok": False, "batch": bid, "batch_id": bid, "reason": "stale_batch_close",
                          "newest_open_batch": newest,
                          "open_batches": opened_ids,
                          "hint": "存在更新的未闭合批次——旧批次不得被顺手闭合；"
                                  "确要关闭请先用 loop batch-gc 清理误开批次",
                          "notes": notes_all}, ensure_ascii=False, indent=2))
        print(f"⛔ 批次 {bid} 不是最新未闭合批次（最新：{newest}）——"
              f"旧批次不得被后续调用顺手闭合（B19）", file=sys.stderr)
        return 2

    # ③ 最小补丁纪律（patch_discipline）：实际改动集合 ⊆ 声明集合
    # ⚠ v3.28.7（2026-11-04 两态区分 · LRN-20261104-006）：
    #   `actual` 取**全量**（不过滤），两态区分交给 `patch_discipline_check`：
    #     · scope 内未声明 ⇒ 硬拒（保住最小补丁纪律）
    #     · scope 外超出   ⇒ note 不阻断（保住「工作区洁净度 ≠ 生产判据」）
    #   ⚠ 上一版在此处按 scope 过滤 ⇒ scope 内未声明改动漏检 ⇒ 纪律实质失效。
    _scope_abs = [_resolve_placeholders(p, w) for p in ((cfg.get("loop_a", {}) or {}).get("scope") or [])]
    actual, why = _git_changed_files()
    if actual is None:
        print(f"⚠ 实际改动集合不可得：{why}——**未做**改动集合比对，"
              f"不得据此宣称已遵守最小补丁纪律", file=sys.stderr)
        notes_all.append(f"实际改动集合不可得（{why}）——改动集合比对**未执行**")
    notes = []
    okp, problems, declared = lc.patch_discipline_check(
        cfg, b.get("declared_files"), actual, notes, scope=_scope_abs)
    notes_all.extend(notes)
    _lc_note(notes)
    if not okp:
        print(json.dumps({"ok": False, "batch": bid, "batch_id": bid, "reason": "patch_discipline_violation",
                          "problems": [{"kind": k, "detail": d} for k, d in problems],
                          "declared": declared, "actual": actual,
                          "pre_edit_snapshot": b.get("pre_edit_snapshot"),
                          "notes": notes_all},
                         ensure_ascii=False, indent=2))
        print(f"⛔ 最小补丁纪律不通过（loop_a.patch_discipline="
              f"{bcfg['patch_discipline']}）：{[d for _k, d in problems]}", file=sys.stderr)
        return 1

    # ── ④ 任务F·病灶②：回归**实测证据**裁决（声明 vs 实测分列）────────────
    # 病灶：regression_ran 记的是 --regression 传入的**名字列表**（纯声明），
    #   B19 只验「名字真实存在」不验「真跑过」⇒ 纯声明即可收批。
    # 判据：--regression-evidence 提供实测证据（rc 逐项）。
    #   有证据且全绿 ⇒ confirmed=true；某项 rc≠0 ⇒ rc=1；名对不上 ⇒ rc=2；
    #   无证据 ⇒ 放行但 confirmed 降级为 false（向后兼容，漏洞不留后门）。
    _ev = _regression_evidence_verdict(args, ran, batch=b)
    if not _ev["ok"]:
        _trace(w, cfg, "batch_close", actor,
               {"batch": bid, "loop": "a", "ok": False,
                "reason": _ev["reason"], "regression": ran,
                "evidence": _ev["detail"].get("evidence")})
        print(json.dumps({"ok": False, "batch": bid, "batch_id": bid, "reason": _ev["reason"],
                          "regression_ran": ran,
                          "regression_verified": [],
                          "confirmed": False,
                          "detail": _ev["detail"], "notes": notes_all},
                         ensure_ascii=False, indent=2))
        if _ev["reason"] == "evidence_rc_nonzero":
            _failed = _ev["detail"].get("failed") or []
            _failed_txt = ", ".join(
                "{}(rc={})".format(f.get("suite"), f.get("rc")) for f in _failed)
            print(f"⛔ 回归实测证据显示失败（{len(_failed)} 项 rc≠0）：{_failed_txt}——"
                  f"不得收批；批次保持 open", file=sys.stderr)
        elif _ev["reason"] == "evidence_suite_mismatch":
            print(f"⛔ 实测证据与 --regression 名单不一致："
                  f"缺 {len(_ev['detail'].get('missing') or [])} 项 "
                  f"{_ev['detail'].get('missing')}；"
                  f"多 {len(_ev['detail'].get('extra') or [])} 项 "
                  f"{_ev['detail'].get('extra')}——"
                  f"实测证据必须与声明清单**完全一致**（防张冠李戴）；批次保持 open",
                  file=sys.stderr)
        elif _ev["reason"] == "evidence_contains_skip":
            _skips = _ev["detail"].get("skipped") or []
            _skips_txt = ", ".join(
                "{}({})".format(s.get("suite"), s.get("status")) for s in _skips)
            print(f"⛔ [evidence_contains_skip] 实测证据含 skip/timeout/环境受限"
                  f"（{_skips_txt}）——被跳过的套件**未实跑**，不得作为「已验证」收批"
                  f"（B1.1③）；先消除跳过根因再重跑回归；批次保持 open", file=sys.stderr)
        elif _ev["reason"] == "evidence_missing_batch_binding":
            print("⛔ [evidence_missing_batch_binding] 实测证据缺 batch_id/"
                  "start_commit（旧格式证据）——无法证明它属于本批，不得收批"
                  "（B1.2）；用升级后的 run_regression.py 重新生成证据；批次保持 open",
                  file=sys.stderr)
        elif _ev["reason"] == "evidence_batch_mismatch":
            print(f"⛔ [evidence_batch_mismatch] 实测证据属于批次 "
                  f"{_ev['detail'].get('evidence_batch')}，不能用来收批次 "
                  f"{_ev['detail'].get('closing_batch')}（张冠李戴防护，B1.2）；"
                  f"用本批 id 重跑 run_regression；批次保持 open", file=sys.stderr)
        elif _ev["reason"] == "evidence_start_commit_mismatch":
            print(f"⛔ [evidence_start_commit_mismatch] 实测证据产生于另一基线："
                  f"证据 start_commit={_ev['detail'].get('evidence_start_commit')} ≠ "
                  f"批次 start_commit={_ev['detail'].get('batch_start_commit')}——"
                  f"不能证明它属于本批，不得收批（M-06）；--start-commit 从 "
                  f"`git rev-parse HEAD` 取，禁止手拼；批次保持 open", file=sys.stderr)
        else:
            # r28（P3）：兜底必须亮 reason 名——r27 实锤 evidence_start_commit_mismatch
            # 曾落此打出「不可用：None」（语义误导 + 排障需直调 verdict）。
            print(f"⛔ [reason={_ev['reason']}] 回归实测证据判定未通过——"
                  f"detail：{json.dumps(_ev['detail'], ensure_ascii=False)}——"
                  f"批次保持 open（证据不可得时不按 0 处理）", file=sys.stderr)
        return int(_ev["rc"])

    verified = _ev["verified"]
    confirmed = bool(_ev["confirmed"])
    confirmed_reason = _ev["reason"]
    if not confirmed:
        # 无实测证据 ⇒ 放行但**必须显式告警**（不得静默降级：
        # 静默降级会让「没验证过」看起来像「验证过」——同型病复发）
        print("⚠ 本次收批未提供实测证据 ⇒ 账本只能记录「声明」，不能记录「已验证」"
              "（regression_ran=声明，regression_verified=[]，confirmed=false）",
              file=sys.stderr)
        notes_all.append("未提供回归实测证据（--regression-evidence）——"
                         "本批只记录「声明」，不记录「已验证」；confirmed 降级为 false")

    b["closed"] = True
    b["confirmed"] = confirmed
    b["confirmed_reason"] = confirmed_reason
    b["closed_at"] = now_iso()
    b["regression_ran"] = ran
    b["regression_verified"] = verified
    b["actual_files"] = actual
    _loop_mark_writer(st, actor)
    _loop_hist(st, "batch_close", {"batch": bid, "regression": ran,
                                   "regression_verified": verified,
                                   "confirmed": confirmed,
                                   "confirmed_reason": confirmed_reason,
                                   "actual": actual, "declared": declared})
    # ── B13：batch_close 入 trace（同 batch_open，统一账本可回放）────────
    _trace(w, cfg, "batch_close", actor,
           {"batch": bid, "loop": getattr(args, "loop", "a"),
            "confirmed": bool(getattr(args, "confirmed", False)),
            "regression": ran,
            "regression_verified": verified,
            "batch_confirmed": confirmed,
            "confirmed_reason": confirmed_reason,
            "actual_files": [str(f) for f in (actual or [])]})
    # ── B21③：spawn-信封对账（第四轮诊断 F2）────────────────────────────
    # 收批时列 warning：本批期间登记的 spawn 若无回传信封落盘，逐条点名
    # （self-report 最后死角的**可见化**——不阻断，但不得静默）。
    _spawns_wo_env = _spans_without_envelope(st, w, cfg, bid)
    if _spawns_wo_env:
        print(f"⚠ 本批有 {len(_spawns_wo_env)} 个 spawn 登记未见回传信封"
              f"（对账详情见 trace batch_close.envelopes_missing）", file=sys.stderr)
    # ── B21②：收批成功的 gate 事件（工程环流量；trend 数据源）────────────
    # 口径：p0=0（收批即全部校验通过），p1=无信封 spawn 数（warning 面可见），
    # counts 同时带工程环结构化计数（回归数/改动文件数），trend 可聚合。
    _trace(w, cfg, "gate", actor,
           {"deck": f"[loopA]{bid}", "level": "batch-close", "exit": 0,
            "meaning": "批次收口（工程环流量）",
            "counts": {"p0": 0, "p1": len(_spawns_wo_env),
                       "regression_ran": len(ran),
                       "files_changed": len(actual or [])},
            "envelopes_missing": _spawns_wo_env or None})
    _atomic_write_json(path, st)
    print(json.dumps({"ok": True, "batch": b, "batch_id": bid, "state_file": path,
                      "notes": notes_all}, ensure_ascii=False, indent=2))
    return 0


# ── v3.20.0 C6：默认档视图（loop_b.defaults.*）───────────────────────────
def _loop_defaults(args, cfg, w):
    """`loop defaults`——默认档展示 / 引用核验 / 生成 intake 待确认模板。

    为什么这是真接线而不是"把默认值打印出来"：
      · **引用核验**（--check-refs）：默认档里 5 个"指向包内文件"的键做存在性核验，
        改了文件名会立刻红（此前是引用悬空无人知）；
      · **模板生成**（--out）：产物里所有条目 status=suggested，制作前置门只认
        confirmed ⇒ "不得用仓库默认值冒充用户确认"这条铁律由**代码**保证，
        而不是靠人记得住。
    """
    lc = _lc()
    if lc is None:
        print("⛔ loop_contract 不可用 → 默认档（loop_b.defaults.*）无执行器，"
              "无法展示（未展示 ≠ 无默认档）", file=sys.stderr)
        return 3
    notes = []
    d = lc.defaults_view(cfg, notes)
    okref, missing, present = lc.defaults_ref_check(cfg, notes)
    out = {
        # r25（HAR 自检员遗留②）：标签如实回显请求值——此前硬编码 "B"，
        #   --loop a 也被告知是 B。数据来源仍明示 loop_b.defaults（Loop A
        #   无默认档语义，不假装「A 有自己的默认档」）。
        "loop": (getattr(args, "loop", "b") or "b").upper(),
        "defaults_source": "loop_b.defaults",
        "workspace": w,
        "defaults": d,
        "defaults_refs": {
            "ok": bool(okref),
            "present": [{"key": k, "ref": v} for k, v in present],
            "missing": [{"key": k, "ref": v} for k, v in missing],
        },
        "notes": list(notes),
    }
    outpath = (getattr(args, "out", "") or "").strip()
    if outpath:
        tpl = lc.intake_template_from_defaults(cfg, notes)
        tpl["_generated_by"] = "harness.py loop defaults --out"
        tpl["_generated_at"] = now_iso()
        p = os.path.abspath(outpath)
        ensure_dir(os.path.dirname(p) or ".")   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
        with open(p, "w", encoding="utf-8") as f:
            json.dump(tpl, f, ensure_ascii=False, indent=2)
        out["intake_template_written"] = p
        out["intake_template"] = tpl
        print(f"⚠ 已生成 intake 待确认模板：{p}\n"
              f"   所有条目 status=suggested —— **suggested ≠ confirmed**："
              f"须逐项请用户确认后改为 confirmed，制作前置门（loop make-gate）只认 confirmed"
              f"（不得用仓库默认值冒充用户确认）。", file=sys.stderr)
    out["notes"] = list(notes)
    _lc_note(notes)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if getattr(args, "check_refs", False) and not okref:
        print(f"⛔ 默认档引用的包内文件缺失 {len(missing)} 项："
              f"{[k for k, _v in missing]}——引用悬空会让下游按不存在的档案办事",
              file=sys.stderr)
        return 1
    return 0


# ─────────────────── 洞察载体（v3.21.0 · 多专家单载体） ───────────────────
# 定位：围绕**同一份给定内容**（PPT 某页 / 某个知识模块），多专家的洞察与设计
#   汇入**同一份载体**；载体是全程唯一事实源，轮报/冻结/验收全部从它投影。
# 背景（真实病灶）：闸 2「严真奥 → 苏学法」与闸 3「苏学法 ∥ 屠明熙」并行，
#   但产物落**三处**⇒ 同一目标上的内容/教学/视觉建议分散无共同落点：
#   冲突无处显形、合并靠 800 字摘要（必然丢信息）、追溯断裂。
#
# ★ 「目标上互斥、载体上共享」：同轴内不重复做（那才是重复劳动），
#   同一目标上的多轴条目并存（三轴看同一份内容的三个侧面）——不是重复劳动。
#   ⇒ 脚本只检出「多轴并存 ⇒ 待人工裁决」，**不判是否冲突**（语义判断归人）。
#
# ⚠ 判据层（scripts/insight_carrier.py）用**延迟导入**：本文件常被当模块 import，
#   顶层硬导入失败会让整个 harness 不可用；而载体层只服务 insights 一个子命令。
#   导入失败**不得静默**——相关判据全部无执行器，必须显式告警。
_IC = None
_IC_WARNED = False


def _ic():
    """取 insight_carrier 判定层；不可用返回 None 并**显式告警**（每进程只告警一次）。"""
    global _IC, _IC_WARNED
    if _IC is not None:
        return _IC
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import insight_carrier as _m
        _IC = _m
        _IC_WARNED = False
    except Exception as e:
        _IC = None
        if not _IC_WARNED:
            _IC_WARNED = True
            print(f"⚠ insight_carrier.py 导入失败（{e}）——洞察载体的判据"
                  f"**无执行器**，insights 子命令全部不可用（不可用 ≠ 通过）。"
                  f"请检查 scripts/insight_carrier.py 是否存在且可导入。", file=sys.stderr)
    return _IC


def _ic_cfg(cfg):
    """取载体编排参数（config/harness.yaml#insight_carrier）。

    ⚠ 这里**真的读取**那 8 个键——ensure_settings 第 18 项（死配置巡检）
      按 AST 真实读取点判定，只认 `x.get("键")` / `x["键"]` / 字典字面量键三种形态。
      不读 ⇒ 该键被判死配置 ⇒ **阻断发布**（v3.20.0 起第 18 项已改为阻断）。
    """
    node = (cfg or {}).get("insight_carrier")
    if not isinstance(node, dict):
        node = {}
    axes = node.get("axes")
    if not isinstance(axes, dict):
        axes = {}
    return {
        "schema_ref": node.get("schema_ref") or "references/insight-carrier.yaml",
        "carrier_rel": node.get("carrier_rel") or "_insights/carrier.json",
        "parts_rel": node.get("parts_rel") or "_insights/parts",
        "block_on_unadjudicated": node.get("block_on_unadjudicated")
        if node.get("block_on_unadjudicated") is not None else True,
        "axes": axes,
        # ⚠ **轴↔成员映射的三个子键必须显式读**（不是只读父键 "axes"）：
        #   ensure_settings 第 18 项（死配置巡检）按 AST 真实读取点判定，
        #   嵌套映射的**子键**只有代码里出现 `axes.get("content")` 这类字面量才会被认账——
        #   只读父键 ⇒ 三个子键被判死配置 ⇒ **阻断发布**。
        #   实测（2026-10-26）：显式读子键后死配置从 3 条归 0。
        "axis_members": {
            "content": axes.get("content"),
            "pedagogy": axes.get("pedagogy"),
            "visual": axes.get("visual"),
        },
        "report_projection": node.get("report_projection")
        if isinstance(node.get("report_projection"), list) else [],
    }


def _ic_paths(cfg, w, task_id):
    """载体的三个路径：RUN_DIR / 载体文件 / 分片目录。"""
    c = _ic_cfg(cfg)
    run_dir = os.path.join(w, ".harness-runs", str(task_id or "default"))
    carrier = os.path.join(run_dir, c["carrier_rel"])
    parts = os.path.join(run_dir, c["parts_rel"])
    return run_dir, carrier, parts


def _ic_read_json(path, default=None):
    """只读读 JSON；不存在返回 default。"""
    if not os.path.isfile(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠ {os.path.basename(path)} 解析失败（{e}）——按空处理", file=sys.stderr)
        return default


def _ic_write_json(path, data):
    """原子写 JSON（与既有 `_atomic_write_json` 同源，避免半截文件）。"""
    _atomic_write_json(path, data)


def _carrier_to_parts(carrier):
    """把载体还原成"分片列表"（供 merge_parts 消费）。

    为什么需要：merge_parts 吃的是分片形态 `{task_id, member, axis, round, entries}`，
    而载体形态是 `{targets:[{target_id, target_kind, insights:[...]}]}`——
    两种形态不通用，直接把载体当分片传进去会让 `entries` 取空 ⇒ **原条目被丢弃**。
    这里按「每目标一组 insights」还原成分片，保持条目原样（`_origin` 等溯源字段不丢）。
    """
    out = []
    for t in (carrier or {}).get("targets") or []:
        entries = t.get("insights") or []
        if not entries:
            continue
        origin = str(entries[0].get("_origin") or "")
        member = origin.split("/")[0] if "/" in origin else ""
        out.append({
            "task_id": (carrier or {}).get("task_id") or "",
            "member": member,
            "axis": str(entries[0].get("axis") or ""),
            "round": entries[0].get("round") or 0,
            "entries": entries,
        })
    return out


def _pending_adjudications(w, cfg=None, loop="b"):
    """读载体里的**待人工裁决**条目数（v3.22.0 G4）。

    病灶（第二轮独立诊断 P4）：`no_progress` 收敛判据只看 verify_deck 的
    P0/P1/P2 缺陷数 ⇒ **看不到"洞察条目积压未裁决"这种真实的不收敛形态**：
    冲突挂 5 轮没人裁，但课件 P0 已降为 0 ⇒ 机器判"已收敛" ⇒ 任务带着矛盾收口。
    ⇒ 本函数把载体的 needs_adjudication 计数取出来，并进质量快照（extra 字段
      `pending_adjudications`），非零时在 continue 输出里**显式告警**。

    边界：**只计数、不判严重度**（哪条该先裁是语义判断，归主理人）。
    载体不存在 ⇒ 返回 0（没有载体 = 这次不用洞察载体，不是缺陷）。
    """
    c = _ic_cfg(cfg or {})
    try:
        ic = _ic()
        if ic is None:
            return 0
        # ⚠ **扫全部任务目录**（v3.22.0 修正）：初版从 loop 状态文件取 task_id，
        #   而 `insights init --task-id T-1` 写的是 `_runs/T-1/`；两处 task_id 来源不一致
        #   ⇒ 载体找不到、待裁决数恒 0（实测复现）。
        #   ⇒ 与 `_insight_carrier_state` 同口径：**遍历** `.harness-runs/*/` 下所有载体。
        total = 0
        runs = os.path.join(os.path.abspath(w), ".harness-runs")
        if not os.path.isdir(runs):
            return 0
        for tid in sorted(os.listdir(runs)):
            cp = os.path.join(runs, tid, c["carrier_rel"])
            if not os.path.isfile(cp):
                continue
            try:
                with open(cp, encoding="utf-8") as f:
                    carrier = json.load(f)
            except Exception:
                continue
            na = carrier.get("needs_adjudication")
            if isinstance(na, list):
                total += len(na)
            else:
                # 载体里没这字段 ⇒ 用 detect_conflicts 现算（同一判据，不另立一套）
                total += len(ic.detect_conflicts(carrier, None, []))
        return total
    except Exception:
        return 0


def cmd_insights(args):
    """洞察载体子命令组（v3.21.0 · 多专家单载体）。

    六个动作：
      init    登记目标集（page=稳定页面ID / module=教学知识模块章节级）
      add     合并一个分片（成员写的）进载体；重复 insight_id ⇒ exit 1 不静默覆盖
      merge   合并全部分片
      verify  结构校验 + 冲突检出（多轴并存 ⇒ 待人工裁决）
      render  渲染轮报第 1、2 项（从载体投影，不另写一份）
      freeze  算稳定 digest 写回载体

    退出码：0=正常 / 1=有需处置项（冲突或校验失败） / 2=用法错误 / 3=依赖缺失。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    ic = _ic()
    action = getattr(args, "action", "") or ""
    c = _ic_cfg(cfg)

    if ic is None:
        print(f"⛔ insight_carrier 不可用 → `insights {action}` **无执行器**，拒绝执行"
              f"（无执行器 ≠ 通过）。请检查 scripts/insight_carrier.py。", file=sys.stderr)
        return 3

    notes = []
    task_id = getattr(args, "task_id", "") or ""
    # ── v3.22.0 G6：除 init 外，动作缺 --task-id ⇒ **拒绝执行** ──────────
    # 病灶（第二轮独立诊断 P6，实测亲踩）：`insights add` 不带 --task-id 时
    #   task_id 缺省 "" ⇒ _ic_paths 用 "default" ⇒ 产物静默落进
    #   `_runs/default/_insights/carrier.json` —— **跨任务混载体**（A 任务的分片
    #   进 B 任务的 default 载体），且 rc=0 无任何告警，事后难拆。
    # ⇒ init 容忍（它就是建载体，必须先有 task 概念）；其余动作一律要求显式指定。
    #   注意：--task-id 缺省不是"用 default"，而是"你没说清是哪个任务的载体"。
    if action != "init" and not task_id:
        print(f"用法错误：`insights {action}` 必须带 --task-id <任务ID>——"
              f"载体按任务隔离（RUN_DIR=<workspace>/.harness-runs/<task_id>），"
              f"缺省会落进 default 载体并与其他任务混装。", file=sys.stderr)
        return 2
    # ⚠ v3.28.9（C1-c / R10）：`init` 也**必须**带 task_id。
    #   原设计「init 容忍（它就是建载体，必须先有 task 概念）」——
    #   但 `init` 会写 `insight_carrier_init` 事件，而该事件在
    #   yaml#observability.trace_task_id_required 名单内（task_id 是真实归因键）
    #   ⇒ task_id 缺失时事件会被 R10 闸**拒写**（fail-closed）⇒
    #   命令跑到一半才炸、载体已建 ⇒ 状态不一致。
    #   ⇒ 改为**入口处显式要求**：缺 task_id 即用法错误（rc=2），不产生副作用。
    if action == "init" and not task_id:
        print("用法错误：`insights init` 必须带 --task-id <任务ID>——"
              "本命令会写 insight_carrier_init 事件（归因键 task_id，"
              "R10 fail-closed 名单内）⇒ 缺 task_id 时事件会被拒写，"
              "载体却已建 ⇒ 状态不一致。", file=sys.stderr)
        return 2
    run_dir, carrier_path, parts_dir = _ic_paths(cfg, w, task_id)

    # ── init：登记目标集（幂等；已存在不���空）─────────────────────────
    if action == "init":
        tid = getattr(args, "target", "")
        kind = getattr(args, "kind", "") or ""
        if not tid or not kind:
            print("用法错误：init 必须带 --target <target_id> --kind page|module", file=sys.stderr)
            return 2
        allowed = ["page", "module"]
        if kind not in allowed:
            print(f"用法错误：--kind 只能是 {allowed}（module 严格指教学知识模块/章节，"
                  f"不是任意文本片段）", file=sys.stderr)
            return 2
        carrier = _ic_read_json(carrier_path) or {
            "schema_version": 1, "task_id": task_id, "targets": [],
            "merge_errors": [], "needs_adjudication": [],
        }
        carrier.setdefault("targets", [])
        existing = [t for t in carrier["targets"]
                    if str(t.get("target_id")) == str(tid)]
        if existing:
            print(json.dumps({"ok": True, "created": False, "reason": "目标已登记（幂等）",
                              "target_id": tid, "target_kind": kind,
                              "carrier": carrier_path}, ensure_ascii=False, indent=2))
            return 0
        carrier["targets"].append({"target_id": tid, "target_kind": kind, "insights": []})
        ensure_dir(os.path.dirname(carrier_path))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
        _ic_write_json(carrier_path, carrier)
        _trace(w, cfg, "insight_carrier_init", "team-lead",
               {"task_id": task_id, "target_id": tid, "target_kind": kind})
        print(json.dumps({"ok": True, "created": True, "target_id": tid,
                          "target_kind": kind, "carrier": carrier_path,
                          "parts_dir": parts_dir}, ensure_ascii=False, indent=2))
        return 0

    # ── add：合并一个分片 ────────────────────────────────────────────
    if action == "add":
        pf = getattr(args, "part", "")
        if not pf:
            print("用法错误：add 必须带 --part <分片JSON>", file=sys.stderr)
            return 2
        # ── v3.22.0 G6（第二轮独立诊断 P6）：add/merge/verify/freeze 缺 --task-id ⇒ 拒跑 ──
        # 病灶（实测可复现）：task_id 缺省 "" → _ic_paths 落 .harness-runs/default/
        #   ⇒ A 任务的分片静默写进 default 载体，跨任务混载体且无告警，事后难拆。
        # init 可以容忍缺省（首次登记本来就没有历史载体）；其余四个动作必须显式指定。
        if not task_id:
            print("用法错误：add 必须带 --task-id <任务ID>——缺省会静默写进 default 载体，"
                  "跨任务混载体（第二轮独立诊断 G6）。init 可不带；"
                  "add/merge/verify/render/freeze 一律必带。", file=sys.stderr)
            return 2
        if not os.path.isfile(pf):
            print(f"依赖缺失：分片不存在 {pf}", file=sys.stderr)
            return 3
        part = _ic_read_json(pf)
        if part is None:
            print(f"用法错误：分片不可解析 {pf}", file=sys.stderr)
            return 2
        ok, errors = ic.validate_part(part, None, notes)
        _lc_note(notes)
        # ── 分片成员 ↔ 轴 的映射校验（消费 config/harness.yaml#insight_carrier.axes）──
        # 为什么必须查：分片文件名是 `<member>__<axis>.json`，但**文件可以放错**——
        # 严真奥把内容写进 pedagogy 轴的分片，条目本身 axis 字段对得上，检查就漏了。
        # 这里按配置里登记的「轴 → 成员」映射核对，**轴对成员不对 = 落盘事故**。
        # 诚实边界：映射表可被改（改配置即改判据），但**改错了就是错**——须与成员身份一致。
        paxis = str(part.get("axis") or "")
        pmember = str(part.get("member") or "")
        expect_member = (c.get("axis_members") or {}).get(paxis)
        if expect_member and pmember and pmember != str(expect_member):
            errors = list(errors) + [{
                "field": "member", "code": "E_AXIS_MEMBER_MISMATCH",
                "detail": f"分片 axis={paxis!r} 按配置应对应成员 {expect_member!r}，"
                          f"实际是 {pmember!r}——分片被放错轴（落盘事故）"
                          f"（源 config/harness.yaml#insight_carrier.axes）"}]
        if not ok:
            print(f"⛔ 分片校验失败（{len(errors)} 项）——**不合并**（半合法分片不得静默入库）：",
                  file=sys.stderr)
            for e in errors[:20]:
                print(f"     · {e.get('field')}[{e.get('code')}]：{e.get('detail')}", file=sys.stderr)
            return 1
        carrier = _ic_read_json(carrier_path) or {
            "schema_version": 1, "task_id": task_id, "targets": [],
            "merge_errors": [], "needs_adjudication": [],
        }
        # ── 把已有载体**还原成分片形态**再合并（2026-10-26 实测修的真 bug）──
        #   缺陷：`merge_parts` 吃的是分片形态 `{task_id, member, axis, round, entries}`，
        #   而载体形态是 `{targets:[{target_id, insights:[...]}]}`——直接把它当分片传进去，
        #   `part.get("entries")` 为空 ⇒ **原有条目全部丢失** ⇒ add 变成"替换"而非"合并"，
        #   第二个分片把第一个静默冲掉了（这正是"不静默覆盖"纪律的反面）。
        #   实测：add 第 1 个分片后再 add 第 2 个，第 1 个的条目消失。
        existing_parts = _carrier_to_parts(carrier)
        merged = ic.merge_parts(existing_parts + [part], None, notes)
        merged["task_id"] = task_id or merged.get("task_id") or ""
        # 合并产物里 targets 已含旧数据，merge_parts 会把 carrier 自身的 insights 也收进来
        ensure_dir(os.path.dirname(carrier_path))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
        _ic_write_json(carrier_path, merged)
        _lc_note(notes)
        merr = merged.get("merge_errors") or []
        if merr:
            print(f"⛔ 合并报错 {len(merr)} 项（**未静默覆盖**，两版均留痕）：", file=sys.stderr)
            for e in merr[:20]:
                print(f"     · [{e.get('code')}] {e.get('detail')}", file=sys.stderr)
            return 1
        print(json.dumps({"ok": True, "merged_targets": len(merged.get("targets") or []),
                          "carrier": carrier_path,
                          "entries_merged": len(part.get("entries") or [])},
                         ensure_ascii=False, indent=2))
        return 0

    # ── merge：合并全部分片 ──────────────────────────────────────────
    if action == "merge":
        if not task_id:
            print("用法错误：merge 必须带 --task-id <任务ID>（缺省会读/写 default 载体，"
                  "跨任务混载体——第二轮独立诊断 G6）", file=sys.stderr)
            return 2
        carrier = _ic_read_json(carrier_path) or {
            "schema_version": 1, "task_id": task_id, "targets": [],
            "merge_errors": [], "needs_adjudication": [],
        }
        parts = []
        if os.path.isdir(parts_dir):
            for fn in sorted(os.listdir(parts_dir)):
                if not fn.endswith(".json"):
                    continue
                p = _ic_read_json(os.path.join(parts_dir, fn))
                if p is not None:
                    parts.append(p)
        merged = ic.merge_parts([carrier] + parts, None, notes)
        merged["task_id"] = task_id or merged.get("task_id") or ""
        _ic_write_json(carrier_path, merged)
        _lc_note(notes)
        merr = merged.get("merge_errors") or []
        n_ins = sum(len(t.get("insights") or []) for t in merged.get("targets") or [])
        print(json.dumps({"ok": not merr, "parts_merged": len(parts),
                          "targets": len(merged.get("targets") or []),
                          "insights": n_ins, "merge_errors": merr,
                          "carrier": carrier_path}, ensure_ascii=False, indent=2))
        return 1 if merr else 0

    # ── verify：结构校验 + 冲突检出 ──────────────────────────────────
    if action == "verify":
        if not task_id:
            print("用法错误：verify 必须带 --task-id <任务ID>（缺省会读/写 default 载体，"
                  "跨任务混载体——第二轮独立诊断 G6）", file=sys.stderr)
            return 2
        carrier = _ic_read_json(carrier_path)
        if carrier is None:
            print(f"依赖缺失：载体不存在 {carrier_path}"
                  f"（先跑 `insights init` 与 `insights add`）", file=sys.stderr)
            return 3
        conflicts = ic.detect_conflicts(carrier, None, notes)
        _lc_note(notes)
        # 结构性再校验：每条条目单独过一遍 validate_entry
        bad = []
        for t in carrier.get("targets") or []:
            for e in t.get("insights") or []:
                e2 = {k: v for k, v in e.items() if not k.startswith("_")}
                ok, errs, _ = ic.validate_entry(e2, None, notes)
                if not ok:
                    bad.append({"insight_id": e2.get("insight_id"), "errors": errs})
        carrier["needs_adjudication"] = conflicts
        _ic_write_json(carrier_path, carrier)
        out = {"ok": (not conflicts) and (not bad), "targets": len(carrier.get("targets") or []),
               "invalid_entries": bad, "needs_adjudication": conflicts,
               "block_on_unadjudicated": c.get("block_on_unadjudicated", True)}
        if conflicts:
            print(f"⛔ {len(conflicts)} 个目标存在**多轴并存**的待裁决条目"
                  f"——需人工裁决（脚本不判是否冲突，语义归人）：", file=sys.stderr)
            for cf in conflicts:
                print(f"     · {cf.get('target_id')}（{cf.get('target_kind')}）："
                      f"轴 {cf.get('axes')} → 条目 {cf.get('insight_ids')}", file=sys.stderr)
        if bad:
            print(f"⛔ {len(bad)} 条条目结构不合规：", file=sys.stderr)
            for b in bad[:20]:
                print(f"     · {b.get('insight_id')}", file=sys.stderr)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        if conflicts and c.get("block_on_unadjudicated", True):
            return 1
        return 1 if bad else 0

    # ── render：轮报投影 ─────────────────────────────────────────────
    if action == "render":
        if not task_id:
            print("用法错误：render 必须带 --task-id <任务ID>（缺省会读/写 default 载体，"
                  "跨任务混载体——第二轮独立诊断 G6）", file=sys.stderr)
            return 2
        carrier = _ic_read_json(carrier_path)
        if carrier is None:
            print(f"依赖缺失：载体不存在 {carrier_path}", file=sys.stderr)
            return 3
        rep = ic.render_round_report(carrier, None, notes)
        _lc_note(notes)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0

    # ── freeze：稳定 digest 写回 ─────────────────────────────────────
    if action == "freeze":
        if not task_id:
            print("用法错误：freeze 必须带 --task-id <任务ID>（缺省会读/写 default 载体，"
                  "跨任务混载体——第二轮独立诊断 G6）", file=sys.stderr)
            return 2
        carrier = _ic_read_json(carrier_path)
        if carrier is None:
            print(f"依赖缺失：载体不存在 {carrier_path}", file=sys.stderr)
            return 3
        conflicts = ic.detect_conflicts(carrier, None, notes)
        if conflicts and c.get("block_on_unadjudicated", True):
            print(f"⛔ 存在 {len(conflicts)} 个未裁决冲突——**不冻结**"
                  f"（冻结 = 认这份载体为定稿；带着未裁决的冲突冻结等于把矛盾焊死）",
                  file=sys.stderr)
            print(json.dumps({"ok": False, "needs_adjudication": conflicts},
                             ensure_ascii=False, indent=2))
            return 1
        digest = ic.freeze_digest(carrier)
        carrier["frozen_digest"] = digest
        carrier["frozen_at"] = now_iso()
        _ic_write_json(carrier_path, carrier)
        print(json.dumps({"ok": True, "frozen_digest": digest,
                          "frozen_at": carrier["frozen_at"],
                          "carrier": carrier_path}, ensure_ascii=False, indent=2))
        return 0

    print(f"用法错误：未知 action {action!r}", file=sys.stderr)
    return 2


def cmd_loop(args):
    """双层 Loop 状态机（v3.9.0）：把 dual-loop-governance.md 的可判定条款下沉为代码。

    覆盖的硬约束（对应 round-review-sop.md 条款）：
      · 沉默/超时不构成确认 → continue 必须显式带 --decision，缺省即 exit 2
      · 部分接受只冻点名条目 → freeze 只改 --items 列出的项，其余保持 pending
      · 返修仍属当前轮 → rework 不改 current_round，只累加 rework_count
      · sha256 漂移即批准失效 → verify 重算哈希，不一致标记 invalidated 并 exit 1
      · 预算触顶只暂停不宣布通过 → continue 超 max_rounds 写「达到预算但未完成」并 exit 1
      · 原件只读 → verify/make-gate 比对启动时的 sha256+size+mtime
      · 两环目录隔离 → check-path 校验写入目标是否越界

    v3.20.0（判据层接线批）：上面每条的**判据**此前都是代码里的字面量或文档里的
      Markdown，harness.yaml#loop_a / #loop_b / #delta_gate 的 34 个键里 32 个
      **零读取者**（配了不生效）。现在判据一律经 `scripts/loop_contract.py` 取：
      · enabled / state_file / coexist_with / single_writer / original_readonly
      · round_review.*（沉默不确认 / 部分接受 / 返修不进位 / 失效口径 / 轮报项数）
      · budgets.retrieval_budget_per_round / defaults.*（默认档与引用核验）
      · loop_a 批次门（先确认 / 最小补丁 / 回归必跑）
      · delta_gate（基线字段 / 自引入阻断 / 报告格式 / 空间审计 / 判读留痕 / 挂账）
      ⚠ 诚实边界：contract 层只做**确定性判定**（路径、集合、计数、格式、守恒）。
      "最小到什么程度算最小""判读是否属实""要不要改方向"仍归人与 LLM，
      代码不得宣称自己判了。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    loop = (args.loop or "b").lower()
    lb = cfg.get("loop_b", {}) or {}
    la = cfg.get("loop_a", {}) or {}
    budgets = dict(lb.get("budgets", {}) or {})
    lc = _lc()
    actor = (getattr(args, "actor", "") or "").strip()

    # ── v3.20.0 A4：环启用检查（loop_a/loop_b.enabled 此前**零读取者**）────────
    # 此前把 enabled 改成 false，脚本行为一字不变——"停用某环"在代码层无法表达。
    if lc is not None:
        notes = []
        en = _lc_scalar(lc.enabled(cfg, loop, notes))
        _lc_note(notes)
        if not en:
            print(f"⛔ Loop {loop.upper()} 已在 harness.yaml#loop_{loop}.enabled=false 停用——"
                  f"拒绝执行 `{args.action}`（check-path 同样拒绝）。"
                  f"确需启用请改配置并说明原因。", file=sys.stderr)
            return 1
    else:
        print(f"⚠ loop_contract 不可用 → **未做** loop_{loop}.enabled 检查（按启用处理）",
              file=sys.stderr)

    # ── v3.20.0 A5：单写者校验（loop_{loop}.single_writer）───────────────────
    # 只读动作（status/resume）不校验：它们不改状态，不构成"越权写"。
    # r25（HAR 自检员遗留①）：按实际 --loop 分流取段——此前硬读 loop_b ⇒
    #   Loop A 的写者纪律被 loop_b 的键决定（声明未接线）。
    if args.action not in ("status", "resume"):
        if lc is not None:
            notes = []
            okw, msgw, _writer = lc.single_writer_check(cfg, actor, notes, loop=loop)
            if not okw:
                _lc_note(notes)
                print(f"⛔ {msgw}", file=sys.stderr)
                return 1
            if not actor:
                # 未声明写者：note 与 msg 说的是同一件事，合并成一行（不重复刷屏）
                print(f"⚠ {msgw}——显式声明：--actor <成员> 或环境变量 VET_LOOP_ACTOR",
                      file=sys.stderr)
            else:
                _lc_note(notes)
        else:
            print("⚠ loop_contract 不可用 → **未做** 单写者校验（loop_b.single_writer）",
                  file=sys.stderr)

    # ── v3.20.0 B：Loop A 批次门（仅 --loop a；Loop A 状态独立于 Loop B）────
    if args.action in ("batch-open", "batch-close", "batch-status", "batch-gc",
                       "batch-extend"):
        if loop != "a":
            print(f"用法错误：`{args.action}` 属 Loop A（改专家团工程），须带 --loop a；"
                  f"处理用户课件用 Loop B。", file=sys.stderr)
            return 2
        if lc is None:
            print("⛔ loop_contract 不可用 → 批次门（confirm_before_each_batch / "
                  "patch_discipline / regression_required）无执行器，拒绝开工"
                  "（不开工 ≠ 已确认）。", file=sys.stderr)
            return 3
        return _loop_batch(args, cfg, w, actor)

    # ── v3.20.0 C：默认档展示（纯配置视图，不依赖 Loop B 状态是否存在）──────
    if args.action == "defaults":
        return _loop_defaults(args, cfg, w)

    # ── v3.28.2 B1：缺陷回流台账（Loop A 专属：「改规则不改输出」留痕面）────
    if args.action == "reflow":
        if loop != "a":
            print(f"用法错误：`reflow` 属 Loop A（改专家团工程），须带 --loop a；"
                  f"处理用户课件用 Loop B。", file=sys.stderr)
            return 2
        if lc is None:
            print("⛔ loop_contract 不可用 → 缺陷回流台账无判据执行器，拒绝给出结论",
                  file=sys.stderr)
            return 3
        rc_reflow = _loop_reflow(args, cfg)
        # ── B13：reflow 结果入 trace（统一账本可回放）────────────────────
        _trace(w, cfg, "reflow", getattr(args, "actor", "") or "team-lead",
               {"loop": "a", "file": getattr(args, "file", "") or "",
                "ok": rc_reflow == 0})
        return rc_reflow

    # ── check-path：写前越界校验（Loop A 禁区 = 用户课件目录；Loop B 禁区 = 包目录与原件）
    if args.action == "check-path":
        target = os.path.abspath(args.path)
        if loop == "a":
            # v3.20.0：越界判定抽到 _loop_a_scope_check，与 batch-open 共用同一份
            ok, msg, detail = _loop_a_scope_check(cfg, w, target)
            if not ok:
                print(f"⛔ {msg}", file=sys.stderr)
                return 1
            print(json.dumps({"ok": True, "loop": "A", "path": target}, ensure_ascii=False))
            return 0
        # Loop B
        if target.startswith(PKG):
            print(f"⛔ Loop B 越界：{target} 属于专家包目录——"
                  f"单课件诉求不得改全局规则（须在 Loop A 单独立项）。", file=sys.stderr)
            return 1
        st = _read_loop_state(w, "b")
        src = (st or {}).get("source_ppt", {}).get("path")
        if src and os.path.abspath(src) == target:
            # v3.20.0 D：原件只读改为读 loop_b.original_readonly（此前是硬编码纪律）
            notes = []
            ro = lc.original_readonly(cfg, notes) if lc is not None else True
            _lc_note(notes)
            if lc is None:
                print("⚠ loop_contract 不可用 → original_readonly 未判定（按 true 处理）",
                      file=sys.stderr)
            if ro:
                print(f"⛔ Loop B 越界：{target} 是原件，只读；改动必须落在工作副本 "
                      f"{(st or {}).get('wip_dir')}。", file=sys.stderr)
                return 1
            print(f"⚠ loop_b.original_readonly=false —— 允许写回原件 {target}。"
                  f"关闭原件只读＝放弃「改动必须落在工作副本」这条护栏，"
                  f"须用户知情；本判定**不校验**写入内容。", file=sys.stderr)
        print(json.dumps({"ok": True, "loop": "B", "path": target}, ensure_ascii=False))
        return 0

    # ── start：启动（建状态、存档原件指纹、建工作副本目录）
    if args.action == "start":
        # HAR-F7：start 是 Loop B 专属（状态 schema 是课件任务）；--loop a 此前
        # 被忽略、照样读写 loopB_state.json（跨环污染）⇒ 显式用法错误拒收。
        if loop != "b":
            print("用法错误：`start` 属于 Loop B（处理用户课件），须带 --loop b（或不传）；"
                  "Loop A 走 batch-open 等批次门动作。", file=sys.stderr)
            return 2
        if not args.deck:
            print("用法错误：start 必须带 --deck <原 PPTX>", file=sys.stderr)
            return 2
        deck = os.path.abspath(args.deck)
        if not os.path.isfile(deck):
            print(f"依赖缺失：原课件不存在 {deck}", file=sys.stderr)
            return 3
        if not deck.lower().endswith((".pptx", ".ppt")):
            print(f"用法错误：--deck 必须是 .pptx/.ppt，收到 {deck}", file=sys.stderr)
            return 2
        # ── v3.20.0 A6：并存不覆盖守卫（loop_b.coexist_with）──────────────
        # 判什么：Loop B 状态文件与五道闸的 task_state.json 是否解析到**同一路径**。
        #   撞车 ⇒ 写 Loop 状态会直接覆盖既有状态机（round-review-sop.md#10 要防的事故）。
        #   此键此前**零读取者**：把 state_file 改成 coexist_with 的值，系统照样启动。
        pth, notes = _loop_path_for(cfg, w, "b")
        if lc is not None:
            okc, msgc, paths = lc.coexist_guard(cfg, w, notes)
            _lc_note(notes)
            if not okc:
                print(f"⛔ {msgc}", file=sys.stderr)
                return 2
            print(f"[loop] 并存守卫：{msgc}", file=sys.stderr)
        else:
            paths = {"state_file": pth, "coexist_with": ""}
            print("⚠ loop_contract 不可用 → **未做**「并存不覆盖」守卫"
                  "（loop_b.coexist_with）；若 state_file 与 task_state.json 撞车，"
                  "写 Loop 状态会覆盖五道闸的状态机", file=sys.stderr)
        # ── HAR-F4：start 的「读既有状态→判是否已存在→写新状态」是读-改-写事务，
        #    必须与其余写点同持 _StateLock——不持锁时并发 start/resume 会互相
        #    覆盖（丢更新）；_write_loop_state 本身只保证原子、不保证互斥。
        with _StateLock(w, "b"):
            st = _read_loop_state(w, "b")
            if st and not st.get("termination") and not args.force:
                print(f"⛔ 已存在未结束的 Loop B 任务（第 {st.get('current_round')} 轮）。"
                      f"用 `loop resume` 恢复，或加 --force 重建（会丢失冻结记录）。", file=sys.stderr)
                return 1
            base = os.path.splitext(os.path.basename(deck))[0]
            # ── v3.23.0 F5：wip 相对路径按 **workspace** 解析（不再按 cwd）────────────
            # 病灶（第三轮从零诊断 P-5，实测可复现）：
            #   原实现 `os.path.abspath(args.wip)` —— 相对路径按**当前工作目录**解析，
            #   而同一函数里 `state_file` 落在 `workspace/.workbuddy/` ⇒ **两个基准不一致**。
            #   后果：`cd <专家包目录> && python3 scripts/harness.py ... --wip 相对名`
            #   ⇒ 工作副本目录建在**专家包本体里**（实测在包根生成 `测试课件/`）。
            #   该目录被 .gitignore 遮蔽 ⇒ git status 仍显示"干净"，
            #   而本包用**文件拷贝**发布到 OneDrive 镜像与包内 `packages/` 镜像
            #   ⇒ **脏目录会被一起带走**（发布污染）。
            #   同时违反包内 loop_b.original_readonly「原件只读」纪律。
            # 修法：相对路径以 workspace 为基准；并加一道守卫——
            #   解析结果落在专家包目录内 ⇒ 拒绝并提示（防再次污染发布物）。
            if args.wip:
                wip = (args.wip if os.path.isabs(args.wip)
                       else os.path.join(w, args.wip))
                wip = os.path.abspath(wip)
            else:
                wip = os.path.join(os.path.dirname(deck), f"{base}_wip")
            _exp_root = os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            _wip_real = os.path.realpath(wip)
            if _wip_real == _exp_root or _wip_real.startswith(_exp_root + os.sep):
                print(f"⛔ 拒绝：工作副本目录落在**专家包目录内**（{_wip_real}）——"
                      f"运行期产物会污染发布物（.gitignore 遮蔽 ⇒ git 看不出来，"
                      f"但文件拷贝式发布会带走）。\n"
                      f"   → 改用 --workspace 内的相对路径，或绝对路径。", file=sys.stderr)
                return 1
            stt = os.stat(deck)
            # 预算可确认参数：轮次上限允许任务级覆盖（dual-loop-governance 要求"提出为可确认参数"）
            eff_budgets = dict(budgets)
            if args.max_rounds:
                eff_budgets["max_rounds"] = args.max_rounds
            st = {
                "loop": "B", "task_id": args.task_id or f"b{int(time.time())}",
                "created_at": now_iso(),
                "source_ppt": {"path": deck, "sha256": _sha256_file(deck),
                               "size": stt.st_size, "mtime": datetime.fromtimestamp(
                                   stt.st_mtime).astimezone().replace(microsecond=0).isoformat()},
                "wip_dir": wip,
                "intake": {k: None for k in LOOP_INTAKE_A} | {"confirmed": False},
                "current_round": 1, "items": {}, "budgets": eff_budgets,
                # v3.17.0：质量快照序列（每轮 continue 带 --p0/--p1/--p2 追加一条；
                # 供 no_progress_threshold 收敛判据消费）
                "quality_history": [],
                "blockers": [], "termination": None,
                "awaiting_user_confirm": True,   # 启动即待确认：未对齐九项不得开工
                "last_decision": None, "history": [],
                # v3.20.0 A6：把并存守卫判定的两条绝对路径**写进状态**（可追溯：
                # 事后能查"当时 Loop 状态写在哪、与谁并存"，不靠记忆）
                "_paths": {"state_file": paths.get("state_file"),
                           "coexist_with": paths.get("coexist_with")},
            }
            _loop_mark_writer(st, actor)
            ensure_dir(wip)   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
            _loop_hist(st, "start", {"deck": deck, "wip": wip, "actor": actor or "未声明"})
            _write_loop_state(w, loop, st)
            _trace(w, cfg, "loop_start", "team-lead", {"task_id": st["task_id"], "deck": deck, "wip": wip})
            print(json.dumps(st, ensure_ascii=False, indent=2))
            return 0

    # HAR-F7：状态文件按 --loop 分流（loop a ⇒ loopA_state.json，loop b ⇒
    # loopB_state.json）——此前这里硬编码 "b" ⇒ `--loop a` 的 status/resume 等
    # 非批次动作读写的都是 Loop B 账本（跨环污染）。
    st = _read_loop_state(w, loop)
    if st is None:
        hint = ("先跑 `loop start --deck <原PPTX>`" if loop == "b"
                else "Loop A 状态由 batch-open 等批次门动作建立")
        print(f"依赖缺失：loop{loop.upper()}_state.json 不存在，{hint}", file=sys.stderr)
        return 3
    if st.get("termination") and args.action not in ("status", "resume", "terminate"):
        print(f"⛔ 任务已终止（{st['termination']}），不得再执行 {args.action}。", file=sys.stderr)
        return 1

    # ── v3.12.0：状态事务加锁 ────────────────────────────────────────
    # 上面这次 _read_loop_state 与下面 10+ 分支里的 _write_loop_state 构成一个
    # 「读-改-写」事务。两个 harness 进程并发跑（主理人一边 freeze 一边 verify、
    # 或自动化脚本并发调 add-item）会丢更新（后写者用旧快照覆盖先写者的改动）。
    # 这里把锁提到「读完状态」之前，持有到函数结束，保证事务内不被他人插入。
    # 只读动作（status/resume/terminate）也加锁——它们不写，但可能读到写了一半的状态；
    # 原子写已保证不会读到半截 JSON，加锁额外保证读到的是"某个已提交版本"而非中间态。
    _lock = _StateLock(w, loop)
    _lock.__enter__()
    try:
        st = _read_loop_state(w, loop)   # 持锁后重读，确保用的是最新快照
        # v3.20.0 A5：谁在推进本轮状态，落盘留痕。
        #   只读动作（status/resume）**不打标**——否则 status 会把落盘值在内存里
        #   改成 '未声明' 并打印出来，与磁盘上真实值不一致（可观测性反被污染）。
        if args.action not in ("status", "resume"):
            _loop_mark_writer(st, actor)
        return _loop_dispatch(args, cfg, w, loop, st, budgets)
    finally:
        _lock.__exit__()


def _loop_dispatch(args, cfg, w, loop, st, budgets):
    """loop 状态机各动作分派（v3.12.0 从 cmd_loop 抽出，以便整体包在锁内）。

    注意：函数体原样承接 cmd_loop 的后续分支，调用方已持锁并已读完最新状态。
    """
    lb = cfg.get("loop_b", {}) or {}
    la = cfg.get("loop_a", {}) or {}
    # ── intake：九项登记（A 类五项齐 + **全部 confirmed** 才算 confirmed）
    # v3.18.0 D2：此前只判 `not intake.get(k)`（非空即算确认），导致 A 类五项以
    #   {"status": "suggested"}（未确认）登记时被判为已确认并放行进制作——
    #   与 references/task-intake-checklist.md:158-159「存在 suggested 即不得进入制作」
    #   直接矛盾。现统一走 _intake_a_gaps()：区分「缺失」与「未确认」两组。
    if args.action == "intake":
        if not args.file:
            print("用法错误：intake 必须带 --file <九项JSON>", file=sys.stderr)
            return 2
        try:
            with open(args.file, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"用法错误：--file 解析失败（{e}）", file=sys.stderr)
            return 2
        intake = st.setdefault("intake", {})
        if getattr(args, "replace", False):
            # ── v3.18.0：--replace 整体替换 ──────────────────────
            # 缺陷（实测发现）：intake 此前是**增量合并**——本次文件里删掉的键
            #   在状态文件里**永远删不掉**（旧值仍在）⇒ 用户/主理人"撤回某一项"
            #   在系统里无法表达，缺失项会一直显示为已登记。
            #   ⇒ 提供显式 --replace：本次文件即完整快照（未出现的键视为未登记）。
            #   默认仍是合并（**向后兼容**既有递进式登记流程）。
            intake.clear()
        for k, v in data.items():
            intake[k] = v
        missing, unconfirmed = _intake_a_gaps(intake)
        # ⚠ intake["confirmed"] 的语义与类型**不变**（仍是 bool），保持向后兼容：
        #   它现在的含义从"五项非空"收紧为"五项齐且全部 confirmed"。
        intake["confirmed"] = not (missing or unconfirmed)
        _loop_hist(st, "intake", {"filled": sorted(data.keys()),
                                  "missing": missing, "unconfirmed": unconfirmed})
        _write_loop_state(w, loop, st)
        # missing_A 字段名保留（兼容既有消费方）；新增 unconfirmed_A 区分"未确认"。
        out = {"confirmed": intake["confirmed"], "missing_A": missing,
               "unconfirmed_A": unconfirmed}
        if unconfirmed:
            out["note"] = (f"A 类五项中有 {len(unconfirmed)} 项登记了但 status 不是 confirmed"
                           f"（{unconfirmed}）——须先在轮报中请用户追认，"
                           f"存在 suggested 即不得进入制作")
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if not (missing or unconfirmed) else 1

    # ══ v3.20.0 C：Loop B 判据动作（此前全是 harness.yaml 里的纯声明，零执行者）══
    lc = _lc()

    # ── review：轮报登记（loop_b.round_review.required + required_items）────
    if args.action == "review":
        if not args.file:
            print("用法错误：review 必须带 --file <轮报JSON>", file=sys.stderr)
            return 2
        try:
            with open(args.file, encoding="utf-8") as f:
                payload = json.load(f)
        except Exception as e:
            print(f"用法错误：--file 解析失败（{e}）", file=sys.stderr)
            return 2
        if lc is None:
            print("⛔ loop_contract 不可用 → 轮报完整性**未判定**（未判定 ≠ 通过）",
                  file=sys.stderr)
            return 3
        notes = []
        ok, n, need = lc.round_review_check(cfg, payload, notes)
        _lc_note(notes)
        rnd = str(st.get("current_round", 1))
        if not ok:
            print(f"⛔ 轮报缺 {max(need - n, 0)} 项（实到 {n} 项，共需 {need} 项）——"
                  f"本轮无效，须补齐后再进位（round-review-sop.md#5；required_items 取自 "
                  f"harness.yaml#loop_b.round_review.required_items）", file=sys.stderr)
            print(json.dumps({"ok": False, "round": rnd, "items_given": n,
                              "items_required": need, "notes": notes},
                             ensure_ascii=False, indent=2))
            return 1
        st.setdefault("round_reviews", {})[rnd] = payload
        _loop_hist(st, "round_review", {"round": rnd, "items": n, "required": need})
        _write_loop_state(w, loop, st)
        print(json.dumps({"ok": True, "round": rnd, "items_given": n,
                          "items_required": need, "notes": notes},
                         ensure_ascii=False, indent=2))
        return 0

    # ── retrieval：检索预算计数（loop_b.budgets.retrieval_budget_per_round）──
    if args.action == "retrieval":
        if lc is None:
            print("⛔ loop_contract 不可用 → 检索预算**未计数**"
                  "（配了上限而机器从不计数，正是本批要治的病）", file=sys.stderr)
            return 3
        rnd = str(st.get("current_round", 1))
        used_map = st.setdefault("retrieval_used", {})
        add = int(getattr(args, "n", 1) or 0)
        used = int(used_map.get(rnd, 0) or 0) + add
        used_map[rnd] = used
        notes = []
        try:
            okb, msg = lc.retrieval_check(cfg, used, notes)
        except Exception as e:
            # 上游执行器内部错误 ⇒ **不静默按通过处理**：未判定即未判定。
            okb, msg = False, (f"检索预算执行器内部错误（{type(e).__name__}: {e}）——"
                               f"预算**未判定**，不得当作未超限")
        _lc_note(notes)
        _loop_hist(st, "retrieval", {"round": rnd, "used": used, "n": add})
        _write_loop_state(w, loop, st)
        print(json.dumps({"round": rnd, "used": used, "ok": bool(okb), "msg": msg,
                          "notes": notes}, ensure_ascii=False, indent=2))
        if not okb:
            print(f"⛔ {msg}", file=sys.stderr)
            return 1
        return 0

    # ── baseline：增量基线登记（delta_gate.baseline_fields）───────────────
    if args.action == "baseline":
        if not args.file:
            print("用法错误：baseline 必须带 --file <基线JSON>", file=sys.stderr)
            return 2
        try:
            with open(args.file, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"用法错误：--file 解析失败（{e}）", file=sys.stderr)
            return 2
        if lc is None:
            print("⛔ loop_contract 不可用 → 基线字段**未校验**（未校验 ≠ 合规）",
                  file=sys.stderr)
            return 3
        notes = []
        ok, missing, fields = lc.baseline_check(cfg, data, notes)
        _lc_note(notes)
        if not ok:
            print(f"⛔ 基线缺 {len(missing)} 个必填字段：{missing}——"
                  f"字段名来自 harness.yaml#delta_gate.baseline_fields"
                  f"（共 {len(fields)} 项：{fields}）", file=sys.stderr)
            print(json.dumps({"ok": False, "missing": missing, "required_fields": fields,
                              "notes": notes}, ensure_ascii=False, indent=2))
            return 1
        st["baseline"] = data
        _loop_hist(st, "baseline", {"fields": fields})
        _write_loop_state(w, loop, st)
        print(json.dumps({"ok": True, "baseline": data, "required_fields": fields,
                          "notes": notes}, ensure_ascii=False, indent=2))
        return 0

    # ── delta：增量门禁总判（delta_gate.*）───────────────────────────────
    if args.action == "delta":
        vjson = getattr(args, "verify_json", "") or ""
        if not vjson:
            print("用法错误：delta 必须带 --verify-json <verify_deck 报告>", file=sys.stderr)
            return 2
        try:
            q = _load_quality_from_verify_json(vjson, expect_deck=_deck_binding_targets(st))
        except _QualityReportError as e:
            print(f"⛔ 质量取数失败（--verify-json {vjson}）：{e}", file=sys.stderr)
            return e.code
        if lc is None:
            print("⛔ loop_contract 不可用 → 增量门禁**未判定**（未判定 ≠ 无自引入）",
                  file=sys.stderr)
            return 3
        cur = {"p0": q["p0"], "p1": q["p1"], "p2": q["p2"]}
        notes = []
        v = lc.delta_verdict(cfg, st.get("baseline"), cur, notes)
        bad_fmt = [r for r in (v.get("reports") or []) if not r.get("ok")]
        lj = (getattr(args, "lint_json", "") or "").strip()
        lint_rep = None
        if lj:
            if not os.path.isfile(lj):
                print(f"依赖缺失：--lint-json 报告不存在 {lj}", file=sys.stderr)
                return 3
            try:
                with open(lj, encoding="utf-8") as f:
                    lint_rep = json.load(f)
            except Exception as e:
                print(f"用法错误：--lint-json 解析失败（{e}）", file=sys.stderr)
                return 2
        oks, msgs, nov = lc.spatial_audit_check(cfg, lint_rep, notes)
        _lc_note(notes)
        print(json.dumps({
            "baseline": (st.get("baseline") or {}), "current": cur,
            "increased": v.get("increased"), "reports": v.get("reports"),
            "spatial_audit": {"ok": bool(oks), "msg": msgs, "new_overlap": nov},
            "blocked": bool(v.get("blocked")), "reason": v.get("reason"),
            "notes": notes}, ensure_ascii=False, indent=2))
        if v.get("blocked"):
            print(f"⛔ 增量门禁阻断（delta_gate.block_on_new_defects）：自引入 "
                  f"{[i.get('metric') for i in (v.get('increased') or [])]} ——"
                  f"存量缺陷挂账不阻断，**自引入必须清零**", file=sys.stderr)
            return 1
        if bad_fmt:
            print(f"⛔ 增量报告格式不合规（delta_gate.report_format）："
                  f"{[r.get('report') for r in bad_fmt]}", file=sys.stderr)
            return 1
        if not oks:
            print(f"⛔ {msgs}", file=sys.stderr)
            return 1
        return 0

    # ── geo-baseline：几何基线登记（loop_b.defaults.geo_baseline_required）──
    if args.action == "geo-baseline":
        gp = (getattr(args, "geo_baseline", "") or "").strip()
        if not gp:
            print("用法错误：geo-baseline 必须带 --geo-baseline <模板.pptx>", file=sys.stderr)
            return 2
        p = os.path.abspath(gp)
        if not os.path.isfile(p):
            print(f"依赖缺失：几何基线模板不存在 {p}", file=sys.stderr)
            return 3
        st["geo_baseline"] = {"path": p, "sha256": _sha256_file(p), "ts": now_iso()}
        _loop_hist(st, "geo_baseline", {"path": p})
        _write_loop_state(w, loop, st)
        print(json.dumps({"ok": True, "geo_baseline": st["geo_baseline"]},
                         ensure_ascii=False, indent=2))
        return 0

    # ── add-item：条目登记（八字段中的可判定部分落盘）
    if args.action == "add-item":
        if not args.item:
            print("用法错误：add-item 必须带 --item <item_id>", file=sys.stderr)
            return 2
        items = st.setdefault("items", {})
        if args.item in items and not args.force:
            print(f"⛔ 条目 {args.item} 已存在（状态 {items[args.item].get('status')}）。"
                  f"加 --force 覆盖。", file=sys.stderr)
            return 1
        fp = os.path.abspath(args.file) if args.file else ""
        # ── v3.20.0 D6：图像类图注条目（--caption）的两条判据 ──────────────
        #  ① 判读留痕（delta_gate.image_caption_requires_reading）：判读不出的特征不得写
        #  ② 要素挂账（delta_gate.caption_missing_element_policy）：缺项**显式挂账**，禁静默省略
        # 诚实边界：代码执行的是"有没有判读记录"与"缺项有没有写出来"，
        #   **不判**记录内容真假、图注写得对不对——那归人与复核。
        cap = None
        elements = []
        if getattr(args, "caption", False):
            if lc is None:
                print("⛔ loop_contract 不可用 → 图像类图注的判读留痕与要素核验**未判定**",
                      file=sys.stderr)
                return 3
            notes = []
            okr, msgr = lc.image_caption_check(cfg, getattr(args, "read_log", "") or "", notes)
            _lc_note(notes)
            if not okr:
                print(f"⛔ {msgr}", file=sys.stderr)
                return 2
            elements = _parse_csv(getattr(args, "elements", ""))
            notes2 = []
            cap = lc.caption_check(cfg, elements, notes2)
            _lc_note(notes2)
        items[args.item] = {
            "item_id": args.item, "page_id": args.page or "", "file": fp,
            "sha256": _sha256_file(fp) if fp and os.path.isfile(fp) else None,
            "status": "pending", "round": st.get("current_round", 1),
            "decision": None, "decided_at": None, "rework_count": 0,
            "severity": args.severity or "", "owner": args.owner or "",
            # ── B24③：条目的可修复性分类（ai / human / ai_unfixable）──
            # 缺省 ai（不传即按 AI 可修处理，**不影响存量行为**）；
            # ai_unfixable ⇒ 该条**不进 AI 施工清单**，进人工挂账区。
            "fix_class": (getattr(args, "fix_class", "") or "ai"),
        }
        # 分类合法性校验（枚举外即拒，避免"拼错的分类"静默混入）
        _fc = items[args.item].get("fix_class")
        if _fc not in ("ai", "human", "ai_unfixable"):
            print(f"⛔ --fix-class 取值非法：{_fc!r}——允许：ai / human / ai_unfixable",
                  file=sys.stderr)
            return 2
        if cap is not None:
            items[args.item].update({
                "caption": True,
                "read_log": getattr(args, "read_log", "") or "",
                "caption_elements_given": elements,
                "caption_policy": cap.get("policy"),
                "caption_base_elements": cap.get("base_elements"),
                "caption_elements_source": cap.get("source"),
            })
            if cap.get("missing"):
                items[args.item]["caption_todo"] = cap["missing"]
                if not cap.get("executed", True):
                    items[args.item]["caption_todo_note"] = (
                        f"delta_gate.caption_missing_element_policy={cap.get('policy')!r} "
                        f"无执行器——缺项**未挂账**，不得据此宣称已按策略处置")
        todo = items[args.item].get("caption_todo") or []
        _loop_hist(st, "add-item", {"item": args.item, "page": args.page, "file": fp,
                                    "caption": bool(cap is not None),
                                    "caption_todo": todo})
        _write_loop_state(w, loop, st)
        print(json.dumps(items[args.item], ensure_ascii=False, indent=2))
        if todo:
            print(f"⛔ 图注要素缺 {len(todo)} 项已挂账：{todo}——"
                  f"delta_gate.caption_missing_element_policy="
                  f"{cap.get('policy')!r} 要求显式挂账（禁静默省略）；"
                  f"补齐后重跑 `loop add-item --caption --force`", file=sys.stderr)
            return 1
        return 0

    # ── status：摘要（含原件是否被改动）
    if args.action == "status":
        c = _loop_counts(st)
        src = st.get("source_ppt", {})
        orig_ok = None
        if os.path.isfile(src.get("path", "")):
            orig_ok = (_sha256_file(src["path"]) == src.get("sha256"))
        # v3.20.0 D7：把此前"配了没人读"的判据状态补进 status（可观测 ≠ 已生效，
        #   但不可观测一定不知道有没有生效）
        _rnd_s = str(st.get("current_round", 1))
        _rr_notes, _bud_notes = [], []
        _rr_cfg = lc.round_review_cfg(cfg, _rr_notes) if lc is not None else {}
        _bud = _lc_scalar(lc.retrieval_budget(cfg, _bud_notes)) if lc is not None else None
        _lc_note(_rr_notes + _bud_notes)
        print(json.dumps({
            "task_id": st.get("task_id"), "current_round": st.get("current_round"),
            "awaiting_user_confirm": st.get("awaiting_user_confirm"),
            "last_decision": st.get("last_decision"),
            "frozen": len(c["frozen"]), "pending": len(c["pending"]),
            "invalidated": len(c["invalidated"]),
            "blockers": st.get("blockers", []), "termination": st.get("termination"),
            "original_unchanged": orig_ok,
            "intake_confirmed": st.get("intake", {}).get("confirmed", False),
            # 轮审判据（loop_b.round_review.*）
            "round_review": {
                "cfg": _rr_cfg or "loop_contract 不可用 → 未取到",
                "registered_this_round": bool(
                    (st.get("round_reviews") or {}).get(_rnd_s)),
                "items": (len((st.get("round_reviews") or {}).get(_rnd_s) or {})
                          if isinstance((st.get("round_reviews") or {}).get(_rnd_s), dict)
                          else None),
            },
            # 检索预算（loop_b.budgets.retrieval_budget_per_round）
            "retrieval": {"budget_per_round": _bud,
                          "used_this_round": int(
                              (st.get("retrieval_used") or {}).get(_rnd_s, 0) or 0)},
            # 增量门禁前置物（delta_gate.baseline_required / geo_baseline_required）
            "baseline_registered": bool(st.get("baseline")),
            "geo_baseline_registered": bool((st.get("geo_baseline") or {}).get("path")),
            "geo_baseline": st.get("geo_baseline"),
            "last_writer": st.get("last_writer"),
            # v3.17.0：质量收敛判据的可观测面（no_progress_threshold 此前零命中，
            # 现在每轮 continue 带 --p0/--p1/--p2 即落 quality_history）
            "quality_history": st.get("quality_history", []),
            "no_progress_streak": _loop_no_progress_streak(st.get("quality_history") or []),
            "no_progress_threshold": (st.get("budgets") or {}).get(
                "no_progress_threshold", (lb.get("budgets") or {}).get("no_progress_threshold", 2)),
            # ── B24③：缺陷可修复性的**挂账计数**（机器可读的摘要面）──────
            # 为什么加这一段：status 是摘要视图（不吐 items 明细），而"人工挂账区
            # 里压着几条 AI 修不了的缺陷"是**必须随时可见**的经营指标——
            # 不可观测 = 不知道有没有生效（v3.20.0 D7 的同源教训）。
            # 明细仍在 loopB_state.json#items[*].fix_class 与 worklist 报告里。
            "fix_class_counts": _loop_fix_class_counts(st),
        }, ensure_ascii=False, indent=2))
        return 0 if orig_ok is not False else 1

    # ── resume：断线恢复（只报，不推进；必须等用户确认）
    if args.action == "resume":
        c = _loop_counts(st)
        st["awaiting_user_confirm"] = True      # 恢复后一律先等确认，禁止自动续跑
        _loop_hist(st, "resume", {"round": st.get("current_round"),
                                  "frozen": len(c["frozen"]), "pending": len(c["pending"])})
        _write_loop_state(w, loop, st)
        print(json.dumps({
            "message": (f"恢复到第 {st.get('current_round')} 轮，已冻结 {len(c['frozen'])} 条，"
                        f"待办 {len(c['pending'])} 条；已置 awaiting_user_confirm=true，"
                        f"等您确认后再继续。"),
            "current_round": st.get("current_round"),
            "awaiting_user_confirm": True,
            "frozen_items": c["frozen"], "pending_items": c["pending"],
            "blockers": st.get("blockers", []),
            "wip_dir": st.get("wip_dir"),
        }, ensure_ascii=False, indent=2))
        return 0

    # ── continue：进位（沉默不构成确认 → 必须显式 --decision）
    if args.action == "continue":
        if not args.decision:
            # v3.20.0 D：默认口径改为读 loop_b.round_review.silent_is_not_approval
            #   （此前"沉默不构成确认"是代码里的硬编码纪律，yaml 里配了同义键却零读取者）
            notes = []
            rr0 = lc.round_review_cfg(cfg, notes) if lc is not None else {}
            _lc_note(notes)
            if lc is None or rr0.get("silent_is_not_approval", True):
                print("⛔ 拒绝进位：continue 必须显式带 --decision accept|partial_accept。"
                      "沉默、超时、成员自评均不构成用户确认（round-review-sop.md#4）。",
                      file=sys.stderr)
                return 2
            print("⚠ loop_b.round_review.silent_is_not_approval=false —— 缺 --decision "
                  "按 decision='implicit' 继续。⚠ 关闭此开关＝**沉默可被当作同意**，"
                  "与 round-review-sop.md#4 相反，须用户明确知情；"
                  "此处仅忠实执行配置，不替用户判断是否妥当。", file=sys.stderr)
            args.decision = "implicit"
        if args.decision not in ("accept", "partial_accept", "implicit"):
            print(f"⛔ {args.decision} 不进位：返修用 `loop rework`，暂停/终止用 `loop terminate`。",
                  file=sys.stderr)
            return 1
        # ── v3.20.0 C：本轮轮报（loop_b.round_review.required + required_items）──
        # 位置：--decision 校验之后、**预算校验之前**——轮报缺失属"本轮无效"，
        #   与"轮次用尽"是两回事，先判前者才不会把无效轮次算进预算。
        if lc is not None:
            notes = []
            rr = lc.round_review_cfg(cfg, notes)
            _lc_note(notes)
            if rr.get("required"):
                rnd_s = str(st.get("current_round", 1))
                payload = (st.get("round_reviews") or {}).get(rnd_s)
                if not payload:
                    print(f"⛔ 本轮（第 {rnd_s} 轮）**无轮报**：轮报六项缺 → 本轮无效"
                          f"（round-review-sop.md#5）——先 `loop review --file <轮报JSON>` "
                          f"再进位；项数要求取自 "
                          f"harness.yaml#loop_b.round_review.required_items="
                          f"{rr.get('required_items')}", file=sys.stderr)
                    return 1
                okr, nr, needr = lc.round_review_check(cfg, payload, notes)
                _lc_note(notes)
                if not okr:
                    print(f"⛔ 本轮轮报缺 {max(needr - nr, 0)} 项（实到 {nr} 项，"
                          f"共需 {needr} 项）→ 本轮无效（round-review-sop.md#5）",
                          file=sys.stderr)
                    return 1
        else:
            print("⚠ loop_contract 不可用 → **未做**轮报校验"
                  "（loop_b.round_review.required）", file=sys.stderr)
        c = _loop_counts(st)
        if args.decision == "partial_accept" and not c["pending"]:
            print("⚠ 声明 partial_accept 但无 pending 条目——按 accept 处理（进位）。",
                  file=sys.stderr)
        if st.get("awaiting_user_confirm") and not args.confirmed:
            print("⛔ 状态为等待用户确认；确认后加 --confirmed 再进位。", file=sys.stderr)
            return 1
        beff = dict(budgets)
        beff.update(st.get("budgets") or {})   # 任务级覆盖优先（用户在启动时确认的参数）
        maxr = int(beff.get("max_rounds", 8))
        nxt = int(st.get("current_round", 1)) + 1
        if nxt > maxr:
            st["termination"] = "达到预算但未完成"
            _loop_hist(st, "budget_exhausted", {"max_rounds": maxr, "attempted": nxt})
            _write_loop_state(w, loop, st)
            _trace(w, cfg, "budget_exceeded", "team-lead",
                   {"loop": loop.upper(), "kind": "rounds", "attempted": nxt,
                  "limit": maxr})
            print(f"⛔ 轮次预算触顶（{maxr} 轮）：置终止态「达到预算但未完成」，"
                  f"**暂停并报告，不宣布通过**。如需继续须用户上调 max_rounds 并确认。",
                  file=sys.stderr)
            return 1
        # v3.17.0 F6：质量收敛判据——每轮结束（进位时）记该轮 P0/P1/P2 快照。
        # 为什么挂在 continue：一轮的产出在此刻定稿，是唯一能拿到"本轮真实缺陷数"的时点；
        # 而 loop_b.budgets.no_progress_threshold 此前**零命中**（配了无执行者），
        # 五类终止条件全是工作量/交互维度，机器检不出"缺陷数已不再下降"。
        rnd_end = int(st.get("current_round", 1))
        snap = None
        vjson = getattr(args, "verify_json", "") or ""
        manual_given = args.p0 is not None or args.p1 is not None or args.p2 is not None
        allow_unverified = bool(getattr(args, "allow_unverified", False))

        # ── v3.17.0 B2-2：手工填数受限（治"递减假数序列"绕过）────────────
        # 攻击实测：手工 --p0 逐轮递减（9→7→5→3）能让每轮都判"有进展"，
        #   真实情况该课件 P0 恒为 3、从未变好，收敛判据永不触发。
        # 规则：一旦 quality_history 里已出现**非 verify_json 来源**的条目，
        #   后续轮次**强制**要求 --verify-json；逃生口 --allow-unverified 须留痕
        #   （写 blockers + trace 事件 + 快照 source=manual_unverified）。
        prior_hist = st.get("quality_history") or []
        prior_manual = [(h.get("round"), h.get("source")) for h in prior_hist
                        if not str(h.get("source") or "").startswith("verify_json|")]
        # ── B23①（第五轮诊断 N7·最重 P1）：质量来源硬约束 ────────────────────
        # 病灶（真实首跑实证）：T-xuexue-20261103 首跑 quality_history[0].source
        #   = "manual"（主理人手填）—— B16 把 verify-tier 机制建好了（命令在 doctor 表里、
        #   风险分级/跨任务趋势/沉淀三件套齐全），但**调度面无人接线**：
        #   continue 走的是"手填 --p0/--p1/--p2"这条没有任何交叉核验的路，
        #   自报数一路走到 make-gate，verify-tier 的产物全程零消费。
        # 处置（与 round_review.silent_is_not_approval 同源纪律——「自报数不算验收」）：
        #   质量数来源必须满足 harness.yaml#loop_b.budgets.quality_source_required
        #   （当前唯一合法值 = "verify"）⇒ 手工 --p0/--p1/--p2 一律 rc=1 硬拦。
        # 逃生口 --allow-unverified 保留（登记 blocker + trace + 快照标 unverified，
        #   make-gate 阻断）——理由：纯文档轮/无课件轮确实拿不到 verify_deck 报告，
        #   完全堵死会让流水线停摆；但**默认路径必须走机器复算**。
        _qsrc_req = str((beff.get("quality_source_required") or "verify")).strip()
        # ⚠ 配置键必须**真的参与判定**（v3.20.0「配了不生效」的血泪教训）：
        #   合法来源枚举 = {"verify"}（机器复算）。若被改成别的值 ⇒ 显式报错退出，
        #   **不得**静默回落成"照样拦"或"照样放行"——否则改配置形同虚设。
        _QSR_ALLOWED = ("verify",)
        if _qsrc_req not in _QSR_ALLOWED:
            print(f"⛔ 配置非法：harness.yaml#loop_b.budgets.quality_source_required="
                  f"{_qsrc_req!r} 不在允许枚举 {_QSR_ALLOWED}——"
                  f"合法来源仅机器复算（verify_deck --json）。拒绝执行，"
                  f"请先修配置（不得以「配了不生效」的方式绕过质量来源纪律）。",
                  file=sys.stderr)
            return 2
        if manual_given and not vjson and not allow_unverified:
            # 两个退出码各司其职（合并为一段判定，避免 rc=2 分支变成死代码）：
            #   rc=1 → 首轮就用自报数（无历史污染）⇒ 违反「质量来源」纪律；
            #   rc=2 → 历史里已有非机器复算来源的快照 ⇒ 属**历史污染**，须先清账。
            if prior_manual:
                print(f"⛔ 拒绝进位：quality_history 已存在**非机器复算来源**的质量快照 "
                      f"{prior_manual[:5]}——手工 --p0/--p1/--p2 理论可注水，"
                      f"历史轮已用手工值则后续轮次必须改用 --verify-json <verify_deck 报告>。\n"
                      f"   确无报告可显式声明 --allow-unverified（会登记 blocker 事件、"
                      f"快照标 source=manual_unverified，且 make-gate 会阻断）。", file=sys.stderr)
                return 2
            print(f"⛔ 拒绝进位：本轮质量数来自**手工自报**（--p0/--p1/--p2），"
                  f"而 harness.yaml#loop_b.budgets.quality_source_required={_qsrc_req!r}"
                  f" 要求来源为机器复算（verify_deck --json 报告）。\n"
                  f"   理由：自报数理论上可注水，且第五轮生产实证显示——手工自报一路走到"
                  f"制作门，全程无任何机器交叉核验（verify-tier 的产物零消费）。\n"
                  f"   正确做法：\n"
                  f"     ① `verify_deck.py <课件> --hours N --level all --json <报告>` 出报告；\n"
                  f"     ② `loop continue --decision accept --confirmed --verify-json <报告>`；\n"
                  f"   确无报告（如纯文档轮）须显式声明 --allow-unverified：会登记 blocker 事件、"
                  f"快照标 source=manual_unverified，且 make-gate 会阻断。", file=sys.stderr)
            return 1

        if vjson:
            # 报告优先：verify_deck 机器复算 > 手工自报（自报理论可注水）
            try:
                q = _load_quality_from_verify_json(vjson, expect_deck=_deck_binding_targets(st))
            except _QualityReportError as e:
                print(f"⛔ 质量取数失败（--verify-json {vjson}）：{e}——"
                      f"不静默退回手工值、也不按 0 处理。请产出有效报告后重试；"
                      f"确无报告请去掉 --verify-json 改用 --p0/--p1/--p2"
                      f"（输出会标 source=manual 未核验）。", file=sys.stderr)
                return e.code
            src = f"verify_json|{q['path']}"
            extra = {"p2_basis": q["p2_basis"], "note_coverage": q["note_coverage"],
                     "report_path": q["path"]}
            if manual_given and (args.p0, args.p1, args.p2) != (q["p0"], q["p1"], q["p2"]):
                extra["manual_ignored"] = {"p0": args.p0, "p1": args.p1, "p2": args.p2}
                print(f"⚠ 手工 --p0/--p1/--p2（{args.p0}/{args.p1}/{args.p2}）与报告"
                      f"（{q['p0']}/{q['p1']}/{q['p2']}）冲突：**以报告为准**"
                      f"（工具自报不算数），手工值仅存证不采用。", file=sys.stderr)
            # v3.22.0 G4：待裁决条目数并进质量快照（非零即"带着矛盾在推进"）
            _pend_adj = _pending_adjudications(w, cfg, loop=loop)
            if _pend_adj:
                extra["pending_adjudications"] = _pend_adj
                print(f"⚠ 洞察载体有 {_pend_adj} 个目标**待人工裁决**（多轴并存）——"
                      f"已记入本轮质量快照。课件缺陷数下降**不等于**任务收敛："
                      f"未裁决的冲突会让 `insights verify` / `insights freeze` 继续阻断，"
                      f"请先裁决再进位。", file=sys.stderr)
            snap = _loop_quality_snapshot(st, rnd_end, q["p0"], q["p1"], q["p2"],
                                          source=src, extra=extra)
            _loop_hist(st, "quality_snapshot", snap)
        elif manual_given:
            # v3.17.0：source 区分 "manual"（首轮自报）与 "manual_unverified"
            #   （已用过自报值后又用 --allow-unverified 强行自报）——后者留痕更重。
            src = "manual_unverified" if (prior_manual or allow_unverified) else "manual"
            extra = {"unverified": "自报值，未经 --verify-json 交叉核验"}
            if allow_unverified:
                extra["allow_unverified"] = True
                extra["reason"] = ("显式逃生口：已声明本轮质量数无机器复算报告可依"
                                   "（降级为未核验自报）")
                st.setdefault("blockers", []).append(
                    {"kind": "unverified_quality_source",
                     "detail": f"第 {rnd_end} 轮质量数来自手工自报（--allow-unverified）："
                               f"p0={args.p0 or 0} p1={args.p1 or 0} p2={args.p2 or 0}；"
                               f"未经 verify_deck 报告交叉核验，不得据此宣布达标",
                     "ts": now_iso()})
                _loop_hist(st, "quality_source_unverified",
                           {"round": rnd_end, "p0": args.p0 or 0, "p1": args.p1 or 0,
                            "p2": args.p2 or 0})
                _trace(w, cfg, "quality_source_unverified", "team-lead",
                       {"loop": loop.upper(), "round": rnd_end, "p0": args.p0 or 0,
                        "p1": args.p1 or 0, "p2": args.p2 or 0,
                        "note": "手工自报（--allow-unverified）——非机器复算"})
                print(f"⚠ 本轮质量数取自手工 --p0/--p1/--p2 且带 --allow-unverified："
                      f"已登记 blocker 事件（kind=unverified_quality_source），"
                      f"快照 source={src}，make-gate 会因此阻断。", file=sys.stderr)
            snap = _loop_quality_snapshot(st, rnd_end, args.p0 or 0, args.p1 or 0, args.p2 or 0,
                                          source=src, extra=extra)
            _loop_hist(st, "quality_snapshot", snap)
            if not allow_unverified:
                print("⚠ 本轮质量数取自手工 --p0/--p1/--p2（source=manual）："
                      "自报值未经 verify_deck 报告交叉核验，可信度低于 --verify-json。",
                      file=sys.stderr)
        st["current_round"] = nxt
        st["awaiting_user_confirm"] = False
        st["last_decision"] = args.decision
        _loop_hist(st, "continue", {"from": nxt - 1, "to": nxt, "decision": args.decision})
        _write_loop_state(w, loop, st)

        # 收敛判定：连续 N 轮 P0+P1 合计未下降 → 触发终止建议（不自动终止：
        # 终止需用户裁决，代码只给结论与证据）
        nthr = int(beff.get("no_progress_threshold", 2))
        streak = _loop_no_progress_streak(st.get("quality_history") or [])
        if streak >= nthr:
            hist = st.get("quality_history") or []
            detail = {"loop": loop.upper(), "round": rnd_end, "next_round": nxt,
                      "threshold": nthr, "streak": streak,
                      "p0p1_series": [h.get("p0p1") for h in hist],
                      "quality_history": hist,
                      "quality_sources": [h.get("source") for h in hist],
                      "suggested_termination": "连续 N 轮无质量进展"}
            _loop_hist(st, "no_progress", detail)
            _write_loop_state(w, loop, st)
            _trace(w, cfg, "no_progress", "team-lead", detail)
            msg = (f"连续 {streak} 轮无质量进展（阈值 no_progress_threshold={nthr}，"
                   f"取自 harness.yaml#loop_b.budgets）：P0+P1 序列 "
                   f"{detail['p0p1_series']} 未下降 → 触发终止建议"
                   f"「连续 N 轮无质量进展」。继续硬做不再减少缺陷，"
                   f"请改方向或请用户裁决（`loop terminate --reason 连续 N 轮无质量进展`）。")
            print(json.dumps({"current_round": nxt, "decision": args.decision,
                              "no_progress": True, "threshold": nthr, "streak": streak,
                              "p0p1_series": detail["p0p1_series"],
                              "quality_sources": detail["quality_sources"],
                              "suggested_termination": "连续 N 轮无质量进展",
                              "message": msg}, ensure_ascii=False, indent=2))
            print(f"⛔ {msg}", file=sys.stderr)
            return 1
        print(json.dumps({"current_round": nxt, "decision": args.decision,
                          "no_progress": False,
                          "quality_snapshot": snap,
                          "quality_source": (snap or {}).get("source"),
                          "no_progress_streak": streak,
                          "no_progress_threshold": nthr,
                          "note": f"每轮最多处理 {budgets.get('max_items_per_round', 5)} 条"
                                  f"（loop_b.budgets.max_items_per_round）"},
                         ensure_ascii=False, indent=2))
        return 0

    # ── worklist：施工清单生成器（B24③ · 治 N2「AI 不可修复缺陷混入施工清单」）──
    # 病灶（首跑实证）：几何版式修复连续三轮证伪（重叠 4→16→19），AI 修不了的
    #   缺陷（文字墙要拆页、课时不达标要增删页、缺题页要真实字段）与可修缺陷
    #   混在同一张施工清单里 ⇒ 白烧 3 轮，且中途引入过自引入缺陷。
    # 处置：本动作把 issues 按 fix_class 分流成三张清单并落盘：
    #   ai           → AI 施工清单（确定性可修，主理人派工对象）
    #   human        → 人工确认区（AI 可出方案，须人拍板）
    #   ai_unfixable → 人工挂账区（AI 修不了，**不进 AI 清单**）
    # ⚠ 诚实边界：分流依据是**问题类型登记**（visual-rules.yaml#fix_class），
    #   不是语义判断——代码不判断"这一条具体能不能修"。
    if args.action == "worklist":
        src_json = (getattr(args, "verify_json", "") or "").strip()
        if not src_json:
            print("用法错误：worklist 必须带 --verify-json <verify_deck --json 报告路径>",
                  file=sys.stderr)
            return 2
        try:
            with open(os.path.abspath(src_json), encoding="utf-8") as f:
                rep = json.load(f)
        except FileNotFoundError:
            print(f"⛔ 报告不存在：{src_json}", file=sys.stderr)
            return 3
        except Exception as e:
            print(f"⛔ 报告不可解析：{src_json}（{e}）", file=sys.stderr)
            return 2
        if not isinstance(rep, dict):
            print(f"⛔ 报告顶层不是对象：{src_json}", file=sys.stderr)
            return 2
        issues = rep.get("issues")
        if not isinstance(issues, list):
            print(f"⛔ 报告缺 issues 段：{src_json}（顶层键 {sorted(rep)}）", file=sys.stderr)
            return 2
        notes = []
        if lc is None:
            print("⚠ loop_contract 不可用 → fix_class 分流**未判定**"
                  "（全部落缺省 ai）", file=sys.stderr)
            split = {"ai": list(issues), "human": [], "ai_unfixable": [],
                     "default": "ai"}
        else:
            split = lc.fix_class_split(issues, notes)
            _lc_note(notes)
        wl = {
            "ts": now_iso(),
            "task_id": st.get("task_id", ""),
            "round": st.get("current_round", 1),
            "source_report": os.path.abspath(src_json),
            "default_fix_class": split.get("default", "ai"),
            "ai": split.get("ai", []),
            "human": split.get("human", []),
            "ai_unfixable": split.get("ai_unfixable", []),
            "counts": {k: len(split.get(k, [])) for k in ("ai", "human", "ai_unfixable")},
            "policy": ("ai_unfixable 条目**不进 AI 施工清单**，进人工挂账区——"
                       "AI 修不了，白烧轮次（首跑实证：三轮证伪）。"
                       "分类唯一源 = config/visual-rules.yaml#fix_class"),
        }
        out_path = (getattr(args, "out", "") or "").strip()
        if out_path:
            op = os.path.abspath(out_path)
            ensure_dir(os.path.dirname(op))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
            with open(op, "w", encoding="utf-8") as f:
                json.dump(wl, f, ensure_ascii=False, indent=2)
            wl["written_to"] = op
        st.setdefault("worklists", {})[str(st.get("current_round", 1))] = {
            "source_report": wl["source_report"],
            "counts": wl["counts"],
            "written_to": wl.get("written_to", ""),
            "ts": wl["ts"],
        }
        _loop_hist(st, "worklist", {"counts": wl["counts"],
                                     "source_report": wl["source_report"]})
        _write_loop_state(w, loop, st)
        print(json.dumps(wl, ensure_ascii=False, indent=2))
        if wl["counts"]["ai_unfixable"]:
            print(f"⚠ {wl['counts']['ai_unfixable']} 条缺陷**AI 不可修复**（"
                  f"已分流到人工挂账区，不进 AI 施工清单）——"
                  f"理由逐条见 ai_unfixable[].fix_class_reason。", file=sys.stderr)
        return 0

    # ── rework：返修（仍属当前轮，不进位；超单条目上限即挂阻塞）
    if args.action == "rework":
        if not args.item:
            print("用法错误：rework 必须带 --item <item_id>", file=sys.stderr)
            return 2
        items = st.setdefault("items", {})
        it = items.get(args.item)
        if not it:
            print(f"用法错误：条目 {args.item} 未登记（先 `loop add-item`）", file=sys.stderr)
            return 2
        rnd_before = st.get("current_round")
        # v3.20.0 D：返修是否进位改读 loop_b.round_review.rework_stays_in_round
        notes = []
        rrc = lc.round_review_cfg(cfg, notes) if lc is not None else {}
        _lc_note(notes)
        stays = True if lc is None else bool(rrc.get("rework_stays_in_round", True))
        if lc is None:
            print("⚠ loop_contract 不可用 → rework_stays_in_round 未取到，"
                  "按 true（返修不进位）处理", file=sys.stderr)
        it["rework_count"] = int(it.get("rework_count", 0)) + 1
        it["status"] = "pending"
        beff = dict(budgets)
        beff.update(st.get("budgets") or {})
        mx = int(beff.get("max_rework_per_item", 2))
        if not stays:
            st["current_round"] = int(rnd_before or 1) + 1
            print(f"⚠ loop_b.round_review.rework_stays_in_round=false —— 返修**进位**到第 "
                  f"{st['current_round']} 轮（默认 true：返修仍属当前轮，不消耗轮次配额）。"
                  f"关闭此开关＝返修也吃轮次预算，须用户知情。", file=sys.stderr)
        _loop_hist(st, "rework", {"item": args.item, "count": it["rework_count"],
                                  "round": rnd_before, "note": args.note or "",
                                  "stays_in_round": stays})
        if it["rework_count"] > mx:
            st.setdefault("blockers", []).append(
                {"kind": "rework_exhausted", "item": args.item,
                 "detail": f"单条目返修 {it['rework_count']} 次 > 上限 {mx}；"
                           f"方向层面问题应走「换方向」：该条目作废、新条目入 pending",
                 "ts": now_iso()})
            _write_loop_state(w, loop, st)
            print(f"⛔ 条目 {args.item} 返修 {it['rework_count']} 次超上限 {mx}，已挂阻塞；"
                  f"轮次为 {st.get('current_round')}"
                  f"（rework_stays_in_round={'true：返修不进位' if stays else 'false：已进位'}）。",
                  file=sys.stderr)
            return 1
        _write_loop_state(w, loop, st)
        print(json.dumps({"item": args.item, "rework_count": it["rework_count"],
                          "current_round": st.get("current_round"),
                          "round_unchanged": bool(stays)},
                         ensure_ascii=False, indent=2))
        return 0

    # ── freeze：冻结（部分接受只冻点名条目；绑定 file + sha256 + round + decided_at）
    if args.action == "freeze":
        if not args.items:
            print("用法错误：freeze 必须带 --items I-001,I-002", file=sys.stderr)
            return 2
        if not args.decision:
            print("用法错误：freeze 必须带 --decision accept|partial_accept", file=sys.stderr)
            return 2
        # v3.20.0 D：部分接受是否只冻点名条目 → 读 loop_b.round_review
        notes = []
        rrf = lc.round_review_cfg(cfg, notes) if lc is not None else {}
        _lc_note(notes)
        only_named = True if lc is None else bool(
            rrf.get("partial_accept_freezes_only_named", True))
        if lc is None:
            print("⚠ loop_contract 不可用 → partial_accept_freezes_only_named 未取到，"
                  "按 true（只冻点名条目）处理", file=sys.stderr)
        if args.decision == "partial_accept":
            named = _parse_kv_list(args.items)
            wildcard = [iid for iid, _p in named if str(iid).strip() in ("*", "all")]
            if (not named or wildcard) and only_named:
                print(f"⛔ partial_accept 必须**点名**具体条目：--items 为空或含通配 "
                      f"{wildcard}（loop_b.round_review.partial_accept_freezes_only_named=true）——"
                      f"通配＝全冻＝实质上的 accept，与「只冻点名条目」矛盾", file=sys.stderr)
                return 2
            if (not named or wildcard) and not only_named:
                print(f"⚠ loop_b.round_review.partial_accept_freezes_only_named=false ——"
                      f"允许 {wildcard or '空 --items'} 这类非点名冻结。"
                      f"⚠ 关闭此开关＝「部分接受」可能连带冻结未点名条目，须用户知情。",
                      file=sys.stderr)
        items = st.setdefault("items", {})
        pairs = _parse_kv_list(args.items)
        rnd = st.get("current_round", 1)
        frozen, skipped = [], []
        for iid, fpath in pairs:
            it = items.get(iid)
            if not it:
                skipped.append({"item": iid, "reason": "未登记"})
                continue
            if fpath:
                fp = os.path.abspath(fpath)
                if not os.path.isfile(fp):
                    skipped.append({"item": iid, "reason": f"文件不存在 {fp}"})
                    continue
                it["file"] = fp
                it["sha256"] = _sha256_file(fp)
            it.update({"status": "frozen", "round": rnd, "decision": args.decision,
                       "decided_at": now_iso()})
            frozen.append(iid)
        st["last_decision"] = args.decision
        _loop_hist(st, "freeze", {"frozen": frozen, "skipped": skipped,
                                  "decision": args.decision, "round": rnd})
        _write_loop_state(w, loop, st)
        c = _loop_counts(st)
        print(json.dumps({"frozen_now": frozen, "skipped": skipped,
                          "frozen_total": len(c["frozen"]), "pending_total": len(c["pending"]),
                          "note": "部分接受：未点名条目保持 pending，不消耗轮次配额"},
                         ensure_ascii=False, indent=2))
        return 0 if not skipped else 1

    # ── verify：批准失效核验 + 原件未改动（验收清单第 1、5 项的机器背书）
    if args.action == "verify":
        # ── v3.20.0 D：两条判据口径改为读配置（此前都是代码里的硬纪律）──────
        notes = []
        ro = True if lc is None else _lc_scalar(lc.original_readonly(cfg, notes))
        rrv = lc.round_review_cfg(cfg, notes) if lc is not None else {}
        inval = str((rrv.get("invalidation") if lc is not None else None) or "sha256")
        _lc_note(notes)
        if lc is None:
            print("⚠ loop_contract 不可用 → original_readonly / invalidation 未取到，"
                  "按 true / 'sha256' 处理（**未读配置**，不是配置说 true）", file=sys.stderr)
        problems = []
        src = st.get("source_ppt", {})
        if ro:
            if os.path.isfile(src.get("path", "")):
                cur = _sha256_file(src["path"])
                if cur != src.get("sha256"):
                    problems.append({"kind": "original_modified", "path": src["path"],
                                     "detail": "原件 sha256 与启动时不一致——原件必须只读，立即停止并上报"})
            else:
                problems.append({"kind": "original_missing", "path": src.get("path"),
                                 "detail": "原件不见了，立即停止并上报"})
        else:
            print(f"⚠ loop_b.original_readonly=false —— **不比对**原件 sha256"
                  f"（关闭原件只读＝允许改原件）。本次**未判定**原件是否被改，"
                  f"输出里的 original_unchanged 不代表「未改」。", file=sys.stderr)
        if inval == "sha256":
            for iid, it in st.get("items", {}).items():
                if it.get("status") != "frozen":
                    continue
                fp = it.get("file")
                if not fp or not os.path.isfile(fp):
                    it["status"] = "invalidated"
                    problems.append({"kind": "frozen_file_missing", "item": iid, "file": fp,
                                     "detail": "冻结内容文件缺失，批准失效"})
                    continue
                if _sha256_file(fp) != it.get("sha256"):
                    it["status"] = "invalidated"
                    problems.append({"kind": "sha256_drift", "item": iid, "file": fp,
                                     "detail": "内容文件已改，该条目批准自动失效，必须重审"})
        else:
            print(f"⚠ loop_b.round_review.invalidation={inval!r} —— 当前只有 'sha256' "
                  f"有执行器，**未做**条目 sha256 漂移判定（未判定 ≠ 无漂移）："
                  f"冻结条目的批准**不因内容改动自动失效**，须人工确认口径", file=sys.stderr)
        out = {
            "ok": not problems,
            "problems": problems,
            "original_readonly": bool(ro),
            "original_unchanged": (bool(ro) and not any(
                p.get("kind") in ("original_modified", "original_missing")
                for p in problems)) if ro else None,
            "invalidation_mode": (inval if inval == "sha256"
                                  else f"{inval}（无执行器，未判定）"),
            "frozen": len(_loop_counts(st)["frozen"]),
            "notes": notes,
        }
        if problems:
            _loop_hist(st, "verify_failed", {"problems": problems})
            _write_loop_state(w, loop, st)
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 1
        _loop_hist(st, "verify_ok", {"frozen": len(_loop_counts(st)["frozen"])})
        _write_loop_state(w, loop, st)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    # ── make-gate：制作前置门（round-review-sop.md#8 三条 + 九项 A 类齐备）
    if args.action == "make-gate":
        c = _loop_counts(st)
        reasons = []
        intake = st.get("intake", {})
        if not intake.get("confirmed"):
            # v3.18.0 D2：与 cmd_loop intake 走**同一个**判定函数 _intake_a_gaps()，
            #   理由里必须写明是"未确认"还是"缺失"——两者的处置动作不同：
            #   缺失 = 还没问；未确认 = 问过了但用户没拍板（须追认）。
            miss, unconf = _intake_a_gaps(intake)
            if miss:
                reasons.append(f"A 类五项未齐（缺 {miss}）——不得用仓库默认值冒充（A 类真源 = LOOP_INTAKE_A，5 项）")
            if unconf:
                reasons.append(
                    f"A 类五项有 {len(unconf)} 项**未确认**（{unconf}）："
                    f"登记了但 status 不是 confirmed——存在 suggested 即不得进入制作，"
                    f"须先在轮报中请用户追认")
            if not miss and not unconf:
                # A 类五项其实都齐且都 confirmed，但 confirmed 标记为 false——
                #   说明标记与实际不一致（可能被人手改过），必须显式暴露而不是放行。
                reasons.append("intake.confirmed 标记为 false，但 A 类五项实际齐备且均已确认——"
                               "标记与内容不一致，请重跑 `loop intake` 同步后再进制作")
        if c["pending"]:
            reasons.append(f"仍有 {len(c['pending'])} 条未冻结：{c['pending'][:10]}")
        if c["invalidated"]:
            reasons.append(f"{len(c['invalidated'])} 条批准已失效（sha256 漂移），须重审")
        if st.get("blockers"):
            reasons.append(f"存在 {len(st['blockers'])} 条未清阻塞")
        src = st.get("source_ppt", {})
        if os.path.isfile(src.get("path", "")) and _sha256_file(src["path"]) != src.get("sha256"):
            reasons.append("原件已被改动（只读纪律被破坏）")
        # ── v3.17.0 B2-2：quality_history 来源合规性（让 manual 来源**可被下游发现**）──
        # 此前 quality_history[].source 只被 `loop status` 打印，**无任何下游消费者**
        # 读它做门禁 → 手工填的数能一路走到制作门而不被发现。现 make-gate 是消费者：
        #   · 已进位（current_round > 1）却没有质量快照 → 无收敛数据，不得放行；
        #   · 存在非 verify_json 来源的快照 → 未经机器复算，不得据此宣布达标。
        # ⚠ "已进位却无快照"只在**真的走过轮次**时判定：从未 continue 过的 Loop
        #   （current_round == 1）本就无快照，不是质量问题，不阻断。
        rounds_done = int(st.get("current_round", 1)) - 1
        qhist = st.get("quality_history") or []
        if rounds_done > 0:
            if not qhist:
                reasons.append(f"已进位 {rounds_done} 轮但 quality_history 为空——"
                               f"收敛判据无数据，须用 --verify-json 报告补记质量快照")
            else:
                bad_src = [(h.get("round"), h.get("source")) for h in qhist
                           if not str(h.get("source") or "").startswith("verify_json|")]
                if bad_src:
                    reasons.append(f"quality_history 含 {len(bad_src)} 条**非机器复算来源**"
                                   f"的质量快照（须为 verify_json|...）：{bad_src[:5]}")
        # ── v3.20.0 C：制作前置门追加两条（此前是 yaml 声明、无执行者）──────
        if lc is not None:
            notes = []
            if _lc_scalar(lc.geo_baseline_required(cfg, notes)):
                if not (st.get("geo_baseline") or {}).get("path"):
                    reasons.append(
                        "未登记几何基线（loop_b.defaults.geo_baseline_required=true）——"
                        "先 `loop geo-baseline --path <模板.pptx>`，否则成品 lint 的 "
                        "V7 新增重叠（GEO-003）无从判定")
            if lc.delta_gate_cfg(cfg, notes).get("baseline_required"):
                if not st.get("baseline"):
                    reasons.append(
                        "未登记增量基线（delta_gate.baseline_required=true）——"
                        "先 `loop baseline --file <基线JSON>`（字段取自 "
                        "delta_gate.baseline_fields），否则自引入缺陷无从计算")
            _lc_note(notes)
        else:
            print("⚠ loop_contract 不可用 → **未做**几何基线/增量基线的登记校验"
                  "（geo_baseline_required / baseline_required）", file=sys.stderr)
        if reasons:
            _loop_hist(st, "make_gate_blocked", {"reasons": reasons})
            _write_loop_state(w, loop, st)
            print(json.dumps({"ok": False, "reasons": reasons}, ensure_ascii=False, indent=2))
            return 1
        _loop_hist(st, "make_gate_passed", {"frozen": len(c["frozen"])})
        _write_loop_state(w, loop, st)
        print(json.dumps({"ok": True, "frozen": len(c["frozen"]),
                          "note": "制作期遇内容问题须退回内容轮，不得擅自改写已批准内容"},
                         ensure_ascii=False, indent=2))
        return 0

    # ── block：登记能力/证据阻塞（不降级冒充，必须带核验方法）
    if args.action == "block":
        st.setdefault("blockers", []).append(
            {"kind": args.kind or "unspecified", "detail": args.note or "", "ts": now_iso()})
        _loop_hist(st, "block", {"kind": args.kind, "note": args.note})
        _write_loop_state(w, loop, st)
        print(json.dumps(st["blockers"], ensure_ascii=False, indent=2))
        return 1   # 有阻塞即非正常态

    # ── terminate：五类终止（穷举，不得自造）
    if args.action == "terminate":
        # v3.17.0：终止原因读 harness.yaml#loop_b.termination（唯一源），
        # 不再用代码里另立的常量——否则在 yaml 加原因不生效（同型双声明缺陷）
        reasons = load_term_reasons(cfg)
        if args.reason not in reasons:
            print(f"用法错误：--reason 必须是已登记终止原因之一 {reasons}"
                  f"（源：harness.yaml#loop_b.termination）", file=sys.stderr)
            return 2
        if args.reason == "成功完成" and not args.confirmed:
            c = _loop_counts(st)
            if c["pending"]:
                print(f"⛔ 仍有 {len(c['pending'])} 条未冻结，不得报「成功完成」。", file=sys.stderr)
                return 1
        st["termination"] = args.reason
        st["awaiting_user_confirm"] = (args.reason == "等待用户")
        _loop_hist(st, "terminate", {"reason": args.reason, "note": args.note or ""})
        _write_loop_state(w, loop, st)
        print(json.dumps({"termination": args.reason, "ts": now_iso(),
                          "state_kept": _loop_state_path(w, loop)}, ensure_ascii=False, indent=2))
        return 0

    return 2


# ─────────────────────────── main ───────────────────────────
def _read_json_readonly(path):
    """只读读 JSON；文件不存在或解析失败返回 None（**不创建、不修改任何文件**）。

    为什么不用 `read_state` / `_read_loop_state`：那两个都会经 `os.makedirs` 顺带
    建出 `.workbuddy/` 目录，且 `read_state` 在解析失败时会打印告警并按空状态处理。
    doctor 是**纯只读**的探针（iron-rules.md:73 定为"冷启动/任何新会话首查"），
    它跑一次不该在工作空间里留下任何痕迹，故自己走一条纯读路径。
    """
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"⚠ {os.path.basename(path)} 解析失败（{e}），按无此状态处理", file=sys.stderr)
        return None


def _pending_work(w, cfg=None):
    """扫工作空间里的**未完成任务**，产出冷启动可执行的恢复指引。

    cfg（v3.20.0）：Loop B 状态文件路径**必须**由 harness.yaml#loop_b.state_file 决定
      （唯一源）。传 None 时内部 load_cfg()（调用方 cmd_doctor 已有 cfg，直接传即可）。

    背景（D3 实测缺陷）：`cmd_doctor` 此前**完全不读** `loopB_state.json` /
    `task_state.json`——会话中断后"是否恢复、从哪恢复"完全靠主理人（LLM）的记忆，
    而 references/iron-rules.md:73 把 doctor 定为「冷启动/任何新会话首查」。
    记忆不可靠 ⇒ 会话一断，"第 2 轮还有 3 条待冻结"这种事实就查不到了。

    判定口径：
      · loopB_state.json 存在且 `termination` 为空 → 未结束 → 报 kind="loopB"
        （termination 非空 = 已终止，属历史，无需恢复）
      · task_state.json 存在且 `current_stage` 不为 0 → 未完成 → 报 kind="task"
        （current_stage == 0 = 任务刚初始化、尚未开工，无需恢复）

    返回值：
      · 无任何未完成项 → `None`（doctor 输出里为 null，**不输出空壳**）
      · 有一项 → 该项字典（顶层带 `kind`，字段即 spec 要求的那几个）
      · 有多项 → 以**优先级最高**的那项为主（顶层 `kind` + 该项字段），
        其余放进 `also_pending` 列表（不丢信息）。

    优先级：loopB > task。理由：loopB 处在"逐轮冻结/制作门"链条上，
    恢复它需要逐条追认（动作更重、更不可逆），先报它更安全。
    """
    entries = []

    # ── Loop B：未终止即未完成 ────────────────────────────────
    # v3.20.0 A3：路径改走 loop_contract.state_path（此前硬写
    #   <工作区>/.workbuddy/loopB_state.json —— 与 loop_b.state_file 是**双份声明**，
    #   改配置不生效）。这里只做路径解析、**不用** _loop_path_for（它会 makedirs，
    #   而 doctor 是纯只读探针，跑一次不该在工作空间留痕迹）。
    notes = []
    lcf = _lc()
    if lcf is not None:
        _lb_path, _ = lcf.state_path(cfg if cfg is not None else load_cfg()[0], w, "b", notes)
    else:
        _lb_path = os.path.join(w, ".workbuddy", "loopB_state.json")
        notes.append("loop_contract 不可用 → Loop B 状态路径回落到 "
                     "<工作区>/.workbuddy/loopB_state.json")
    _lc_note(notes)
    lb = _read_json_readonly(_lb_path)
    if isinstance(lb, dict) and not lb.get("termination"):
        c = _loop_counts(lb)
        hist = lb.get("history") or []
        last_ts = hist[-1].get("ts") if hist and isinstance(hist[-1], dict) else None
        entries.append({
            "kind": "loopB",
            "current_round": lb.get("current_round"),
            "pending_items": c["pending"],
            "frozen_items": c["frozen"],
            "last_action_ts": last_ts or lb.get("created_at"),
            # resume_hint 必须是**可直接执行**的命令串（不是散文描述）：
            # `loop resume` 只报不推进并置 awaiting_user_confirm=true（等用户确认）。
            "resume_hint": f"python3 scripts/harness.py loop resume --workspace {w}",
        })

    # ── task：current_stage != 0 即已开工未完成 ───────────────
    ts = _read_json_readonly(os.path.join(w, ".workbuddy", "task_state.json"))
    if isinstance(ts, dict) and ts.get("current_stage") not in (None, 0):
        entries.append({
            "kind": "task",
            "current_stage": ts.get("current_stage"),
            "next_action": ts.get("next_action", ""),
            # 冷启动恢复入口 = 读状态最小集（references/sop-stages.md:207 的
            # "Read task_state.json 最小集"），next_action 指明读完之后该干什么。
            "resume_hint": f"python3 scripts/harness.py state get --workspace {w}",
        })

    # ── v3.21.0 F8：闸 4.5（案例三源核验）未收口也要提示 ──────────────
    # 缺口实测（独立诊断维度 5/12）：`pending_work` 只查 loopB 未终止与 task.current_stage != 0，
    #   **不查闸 4.5**——而闸 4.5 的产物是 cases_library.json 里 `unverified=true` 的条目
    #   （references/sop-stages.md#闸4.5 §6：核验不过留 unverified=true + 不阻断入库）。
    #   ⇒ 流程走到闸 4.5 停住（stage 4 已收口、但库还没核完）时，冷启动**查不到**未完成工作
    #   ⇒ 恢复指引缺失。判据：cases_library 里有 unverified=true 条目。
    try:
        _cl = os.path.join(w, ".workbuddy", "cases", "cases_library.json")
        _clib = _read_json_readonly(_cl)
        if isinstance(_clib, dict):
            _cases = _clib.get("cases") or _clib.get("cases_list") or []
            if isinstance(_cases, list):
                _unv = [c for c in _cases
                        if isinstance(c, dict) and c.get("unverified") is True]
                if _unv:
                    entries.append({
                        "kind": "three_source",
                        "unverified_count": len(_unv),
                        "total_cases": len(_cases),
                        "detail": f"{len(_unv)}/{len(_cases)} 条病例未完成三源核验"
                                  f"（闸 4.5 未收口）",
                        "resume_hint": f"python3 scripts/case_extract.py audit --workspace {w}",
                    })
    except Exception:
        pass   # 查不到不报错（不是每次都有病例库）

    if not entries:
        return None
    primary = entries[0]
    if len(entries) > 1:
        primary = dict(primary)
        primary["also_pending"] = entries[1:]
    return primary


# v3.20.0 F：loop 子命令的**动作明细表**（可发现性）。
#   为什么必须单列：doctor 的 command 行只有一行 usage，23 个动作塞不进"一句话用途"；
#   新动作若只写在 argparse 的 choices 里，LLM 冷启动**无从得知**（argparse 只在
#   运行时报错）⇒ 又一处"有实现、不可发现"——与本包治的"有声明、无执行"同型。
#   每条给出：判据来源（取自哪个 yaml 键）+ 退出码语义。
LOOP_ACTION_DOC = [
    # (动作, 环, 用途, 关键参数, 判据来源, 退出码)
    ("start", "B", "建状态 / 存原件指纹 / 建工作副本", "--deck [--wip --task-id --max-rounds]",
     "loop_b.state_file + coexist_with（并存守卫）", "0 建成 / 2 用法错+并存撞车 / 3 依赖缺失"),
    ("intake", "B", "九项登记（A 类五项齐且全 confirmed）", "--file [--replace]",
     "references/task-intake-checklist.md", "0 齐 / 1 缺或未确认"),
    ("add-item", "B", "条目登记", "--item [--page --file --severity --owner --caption --read-log --elements]",
     "delta_gate.image_caption_requires_reading / caption_missing_element_policy",
     "0 正常 / 1 有挂账 / 2 用法错+缺判读记录"),
    ("status", "B", "状态摘要（只读）", "无",
     "loop_b.round_review.* / budgets.retrieval_budget_per_round", "0 / 1 原件已改"),
    ("resume", "B", "断线恢复（只报不推进）", "无", "round-review-sop.md#4", "0"),
    ("continue", "B", "进位（须先有本轮轮报）",
     "--decision [--confirmed --verify-json --p0/--p1/--p2 --allow-unverified]",
     "loop_b.round_review.required/required_items/silent_is_not_approval + budgets.max_rounds",
     "0 进位 / 1 被拦或预算触顶 / 2 缺裁决或质量取数失败 / 3 报告不存在"),
    ("rework", "B", "返修", "--item [--note]", "loop_b.round_review.rework_stays_in_round",
     "0 / 1 超单条目上限"),
    ("freeze", "B", "冻结（部分接受只冻点名条目）", "--items --decision",
     "loop_b.round_review.partial_accept_freezes_only_named", "0 / 1 有跳过 / 2 用法错"),
    ("verify", "B", "批准失效核验 + 原件只读", "无",
     "loop_b.original_readonly + round_review.invalidation", "0 / 1 有问题"),
    ("make-gate", "B", "制作前置门", "无",
     "delta_gate.baseline_required + loop_b.defaults.geo_baseline_required", "0 放行 / 1 阻断"),
    ("block", "B", "登记阻塞", "--kind --note", "—", "1（有阻塞即非正常态）"),
    ("terminate", "B", "终止（原因穷举）", "--reason [--confirmed --note]",
     "loop_b.termination（唯一源）", "0 / 1 未冻结完 / 2 自造原因"),
    ("check-path", "A/B", "写前越界校验", "--path --loop",
     "loop_a.scope / loop_a.forbidden_paths / loop_b.original_readonly", "0 放行 / 1 越界 / 2 用法错"),
    ("batch-open", "A", "开批次（声明改动文件 + 越界校验 + 记起始 commit）",
     "--files [--batch --note]", "loop_a.scope/forbidden_paths + patch_discipline/regression_required",
     "0 开成 / 1 声明文件越界 / 2 缺 --files"),
    ("batch-close", "A", "收批次（确认→回归→最小补丁→实测证据裁决）",
     "[--batch] --confirmed --regression a,b,c [--regression-evidence <json>]",
     "loop_a.confirm_before_each_batch / regression_required / patch_discipline",
     "0 收批 / 1 未确认或回归缺或改动超范围或实测证据 rc≠0 / "
     "2 用法错或未知套件或旧批次或证据不可用或套件名对不上"),
    ("batch-status", "A", "批次与判据来源（取自 yaml / 回落内置值）", "[--batch]", "loop_a.*", "0"),
    ("batch-extend", "A", "追加本批声明文件（过同一套越界校验 + 留痕；只增不删）",
     "--files [--batch]", "loop_a.scope/forbidden_paths + patch_discipline=minimal",
     "0 追加成功 / 1 越界或批次已闭合或已废弃 / 2 缺 --files"),
    ("batch-gc", "A", "批次历史压缩（closed 超保留数压入 archived 摘要区；误开批次显式废弃）",
     "[--keep N] [--drop-open <id,...>] [--dry-run]",
     "loop_a.batch_history_keep（B20 新增，缺省 20）",
     "0 完成（或 dry-run） / 2 用法错"),
    ("review", "B", "轮报登记（六项齐全且非空）", "--file",
     "loop_b.round_review.required + required_items", "0 齐 / 1 缺项 / 2 用法错"),
    ("retrieval", "B", "检索次数计数（超预算即停）", "--n",
     "loop_b.budgets.retrieval_budget_per_round", "0 / 1 超预算"),
    ("baseline", "B", "增量基线登记", "--file", "delta_gate.baseline_fields", "0 / 1 缺字段 / 2 用法错"),
    ("delta", "B", "增量门禁总判（自引入 + 报告格式 + 空间审计）",
     "--verify-json [--lint-json]",
     "delta_gate.block_on_new_defects / report_format / insert_spatial_audit",
     "0 通过 / 1 阻断 / 2 用法错 / 3 报告缺失"),
    ("geo-baseline", "B", "几何基线登记（模板 pptx）", "--geo-baseline",
     "loop_b.defaults.geo_baseline_required", "0 / 2 缺参数 / 3 文件不存在"),
    ("defaults", "B", "默认档展示 / 引用核验 / 生成 intake 待确认模板",
     "[--check-refs --out <文件>]", "loop_b.defaults.*", "0 / 1 引用悬空 / 3 无执行器"),
]


# ═══════════════════════════════════════════════════════════════════════
# v3.31.0：任务级工作地图 + `next` 命令
# ═══════════════════════════════════════════════════════════════════════
#: 工作地图路径（相对包根）；唯一源 = references/work-map.yaml
WORK_MAP_REL = os.path.join("references", "work-map.yaml")


def _load_work_map():
    """读 references/work-map.yaml；失败返回 (None, 原因)。

    失败**不静默**：工作地图是本包新增的「任务级导航」，
    读不到就必须让调用方知道（否则 next 会给不出下一步 = 冷启动失效）。
    """
    path = os.path.join(PKG, WORK_MAP_REL)
    if not os.path.isfile(path):
        return None, f"工作地图文件不存在：{path}"
    try:
        import yaml  # noqa
        with open(path, encoding="utf-8") as f:
            wm = yaml.safe_load(f)
    except Exception as e:
        return None, f"工作地图解析失败：{type(e).__name__}: {str(e)[:100]}"
    if not isinstance(wm, dict):
        return None, f"工作地图不是映射：{path}"
    return wm, None


def _wm_stage(wm, stage):
    """取工作地图里某一闸的定义（stage 号可为 int/str）。"""
    for item in (wm.get("stages") or []):
        if not isinstance(item, dict):
            continue
        try:
            if int(item.get("stage")) == int(stage):
                return item
        except (TypeError, ValueError):
            continue
    return None


def cmd_next(args):
    """v3.31.0：任务级导航——回答「现在在哪 / 下一步跑什么 / 还缺什么 / 怎么算过」。

    为什么需要（2026-11-11 真实运行取证）：
      · `doctor` 返回 28 个子命令 + `pending_work`，**不回答**任务级问题；
      · 实测 `gate1-check` 报「闸1 未就绪 1/11 项：task_mode」，而 `doctor` 的
        pending_work 仍指向另一个 Loop B 任务 ⇒ **两个真源不联动**，
        冷启动的 AI 无从判断「先补 task_mode 还是先做 Loop B」；
      · 操作说明散落在 8+ 处人读文档，冷启动要读几千行才知道下一步。

    本命令做四件事（全部**只读**，不写任何状态文件）：
      1. 定位当前阶段（Loop B 轮次 / task_state.current_stage / 闸1 就绪度）；
      2. 给出**该阶段的下一步动作**（取自工作地图 actions 段，命令可直接照跑）；
      3. 列出**未满足项**（复用既有唯一判据 gate1-check，不重造轮子）；
      4. 给出该阶段的**验收条件**（机器可判 + 需人工各列）。

    退出码：0=有明确下一步；1=卡住（有未满足项）；2=用法错误；3=依赖缺失。
    """
    w = wkspace(args)
    wm, err = _load_work_map()
    if wm is None:
        print(f"✗ {err}", file=sys.stderr)
        print("   → 工作地图缺失 ⇒ 本包的任务级导航不可用（不是「无待办」）",
              file=sys.stderr)
        return 3

    stages = wm.get("stages") or []
    objective = wm.get("objective") or {}
    actions = wm.get("actions") or {}

    # ── 1) 定位当前阶段 ────────────────────────────────────────────
    cur_stage = None
    where = []
    # 优先 task_state（闸位真源），其次 Loop B 轮次
    ts = _read_json_readonly(os.path.join(w, ".workbuddy", "task_state.json"))
    if isinstance(ts, dict) and ts.get("current_stage") not in (None, 0):
        try:
            cur_stage = int(ts.get("current_stage"))
            where.append(f"task_state.json：current_stage={cur_stage}")
        except (TypeError, ValueError):
            pass
    if cur_stage is None:
        # Loop B 有未完成 ⇒ 从轮次推断（轮次 → 闸的映射见工作地图）
        lb = _read_json_readonly(os.path.join(w, ".workbuddy", "loopB_state.json"))
        if isinstance(lb, dict) and not lb.get("termination"):
            where.append(f"loopB_state.json：第 {lb.get('current_round')} 轮未结束")
            cur_stage = 1   # Loop B 未完成 ⇒ 处在设计/成稿阶段
    if cur_stage is None:
        cur_stage = 0
        where.append("无未完成的状态记录 ⇒ 视为闸1（任务冻结）起点")

    # ── 2) 闸1 就绪度（复用唯一判据）──────────────────────────────
    gate1_ready = None
    gate1_missing = []
    try:
        import subprocess
        r = subprocess.run([sys.executable, os.path.join(PKG, "scripts", "harness.py"),
                            "gate1-check", "--workspace", w],
                           capture_output=True, text=True, timeout=120)
        gate1_ready = (r.returncode == 0)
        for ln in (r.stdout or "").splitlines():
            if ln.strip().startswith("✗"):
                gate1_missing.append(ln.strip().lstrip("✗ ").strip())
    except Exception as e:
        gate1_ready = None
        where.append(f"gate1-check 探测受阻（{type(e).__name__}）——按未检查登记，不判缺陷")

    # ── 3) 组装输出 ───────────────────────────────────────────────
    cur = _wm_stage(wm, cur_stage) or {}
    out = {
        "schema": "workmap-next/1",
        "workspace": w,
        "objective": {
            "goal": objective.get("goal"),
            "deliverable": objective.get("deliverable"),
        },
        "current": {
            "stage": cur_stage,
            "name": cur.get("name"),
            "gate": cur.get("gate"),
            "where": where,
            "gate1_ready": gate1_ready,
        },
        "next_actions": {
            "open": actions.get("open") or [],
            "per_stage": actions.get("per_stage") or [],
            "spawn": actions.get("spawn") or [],
            "member_return": actions.get("member_return") or [],
            "degrade": actions.get("degrade") or [],
            "gate4": actions.get("gate4") or [],
            "close": actions.get("close") or [],
        },
        "acceptance": {
            "machine": cur.get("acceptance") or [],
            "machine_check": cur.get("machine_check"),
            "human": (wm.get("boundary") or {}).get("human") or [],
        },
        "missing": gate1_missing,
        "branches": cur.get("branch"),
    }

    if getattr(args, "json", False):
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print("═" * 64)
        print(f"目标：{out['objective']['goal']}")
        print(f"交付：{out['objective']['deliverable']}")
        print("═" * 64)
        print(f"\n【现在在哪】stage {cur_stage} · {cur.get('name')}（门禁：{cur.get('gate')}）")
        for x in where:
            print(f"   · {x}")
        if gate1_ready is True:
            print("   · 闸1 十一项就绪 ✓")
        elif gate1_ready is False:
            print(f"   · ⚠ 闸1 未就绪 {len(gate1_missing)} 项：")
            for x in gate1_missing:
                print(f"       - {x}")
        print("\n【下一步动作】（可直接照跑）")
        seq = (actions.get("open") if cur_stage == 0 else actions.get("per_stage")) or []
        for i, c in enumerate(seq, 1):
            print(f"   {i}. {c}")
        if cur.get("machine_check"):
            print(f"   → 本闸机器判据：python3 scripts/harness.py {cur['machine_check']}")
        print("\n【验收条件】")
        print("   机器可判：")
        for a in out["acceptance"]["machine"]:
            print(f"     - {a}")
        print("   须人工：")
        for a in out["acceptance"]["human"]:
            print(f"     - {a}")
        if cur.get("branch"):
            print(f"\n【关键分支】{cur['branch']}")
        if gate1_missing:
            # r18：结论行必须走 **stdout**（同提交 f42716c 的测试 _run_next 只读 stdout；
            #   且成功结论「✅ 无未满足项」就在 stdout ⇒ 打 stderr 属意外不对称——
   #   仓库惯例 rc=1 结论打 stdout（60:22 抽样）；rc=1 语义不变。
            print(f"\n⛔ 卡住：{len(gate1_missing)} 项未满足，补齐并经用户确认后方可进入下一闸。")
            return 1
        print("\n✅ 无未满足项（机器面）；语义与审美仍需人工终审。")
    return 0


def cmd_doctor(args):
    """v3.4.0 R1：LLM 友好"可发现性表"——一次返回所有子命令的 usage/examples/exit_codes。
    根因（2026-10-14 实测 6 步 3 步参数错位）：argparse 仅在运行时暴露错误，
    AI 冷启动/新会话无 README 可查，本子命令填补"可发现性"缺口。

    v3.18.0 D3：新增顶层 `pending_work` 段——冷启动**自动发现**未完成任务
      （扫 loopB_state.json / task_state.json，见 `_pending_work`）。
      无未完成项时该段为 null（不输出空壳）。本命令**只读**，不写任何状态文件。
    """
    cfg, _ = load_cfg()
    table = [
        # (子命令, 一句话用途, 必填参数, 常用可选, 退出码, 示例)
        ("doctor",     "可发现性表（你正在看）",                     "无",      "无",          "0", "harness.py doctor"),
        # v3.31.0：任务级导航——冷启动先跑这个，答「现在在哪/下一步/缺什么/验收条件」
        ("next",       "v3.31.0：任务级导航（工作地图 → 现在在哪/下一步/缺什么/验收条件）",
                     "无", "--workspace/--json", "0/1/2/3", "harness.py next --workspace <工作区>"),
        ("preflight",  "开工前成员可用性预检",                        "--team",  "--workspace", "0/1", "harness.py preflight --team vet-med-ppt-team"),
        ("route",      "复杂度 L0-L3 → spawn 计划",                  "--level", "--workspace", "0/1", "harness.py route --level L2"),
        ("state",      "任务状态机读写（init/get/set/validate/compact）", "action",  "--stage/--key/--value", "0/1/2", "harness.py state set --stage 1 --key deliverable --value <path>"),
        ("budget",     "预算计数（spawn/react/rework）",             "action",  "--kind/--n",  "0/1/2", "harness.py budget check --kind spawn"),
        ("trace",      "执行日志 JSONL（log/report）",                "action",  "--event/--actor/--detail", "0/2", "harness.py trace report"),
        ("spawn",      "v3.4.0：显式记录某成员 spawn（带 token 估算）",  "--agent", "--task-id/--input-bytes/--output-bytes", "0/1/2", "harness.py spawn --agent dvm-content-expert --task-id t1 --input-bytes 1200 --output-bytes 800"),
        ("member-return", "v3.17.0 B3-2：登记成员回传（写 trace member_return）", "--agent", "--task-id/--stage/--status/--artifact", "0", "harness.py member-return --agent dvm-content-expert --task-id t1 --stage 2 --status success --artifact out/blueprint.md"),
        ("spawn-failed", "v3.17.0 B3-2：登记 spawn 失败（写 trace spawn_failed）", "--agent", "--task-id/--attempt/--reason", "0", "harness.py spawn-failed --agent pedagogy-architect --task-id t1 --attempt 1 --reason '平台返回 not available'"),
        ("degrade",    "v3.17.0 B3-2：登记成员降级（写 trace degrade）", "--agent", "--task-id/--channel/--reason", "0", "harness.py degrade --agent pedagogy-architect --task-id t1 --channel general-purpose+persona --reason 'spawn 2 次均 not available'"),
        ("stage",      "v3.4.1：显式发 stage_enter/exit（填 stage_seconds）", "--action/--stage", "--task-id/--note", "0/2", "harness.py stage --action enter --stage 1"),
        ("gate",       "包装 verify_deck（lint+snap+gate 一体）",     "--deck",  "--hours/--level/--baseline/--tag", "0/1/2/3/4", "harness.py gate --deck x.pptx --hours 1"),
        ("domain-pack-check", "B17：域包五件套 machine-check（通用化齐备度判定）", "无", "--actor/--workspace", "0/1/3", "harness.py domain-pack-check --workspace <课程工作区>"),
        ("verify-tier", "B16：按风险分级给出检验强度计划（高危全检/低危待办）", "无", "--actor/--workspace", "0/1/3", "harness.py verify-tier --workspace <课程工作区>"),
        ("sediment", "B16：闸4.5 之后的可选沉淀动作（带 evidence_ref 回流）", "--target", "--evidence-ref/--summary/--task-id", "0/1/2", "harness.py sediment --target domain_profile --evidence-ref domain-profiles.yaml#avian"),
        ("trend", "B16：跨任务质量趋势聚合（trace gate 计数时间序列）", "无", "--actor/--workspace", "0/1", "harness.py trend --workspace <课程工作区>"),
        ("verify-artifact", "核验成员自报落盘（反自评失真硬校验）",    "--path",  "--expect-bytes/--min-bytes", "0/1", "harness.py verify-artifact --path x.md --expect-bytes 1200"),
        ("verify-ref",     "v3.4.2 P0-3：cases_library 文献引用预检（假 PMID/格式错/缺时间戳）", "--path", "--online/--write-back", "0/1/2", "harness.py verify-ref --path cases_library.json --online --write-back"),
        ("sweep",         "v3.4.2 P0-1：递归扫全量 pptx → 收编 deck_registry（v3.1.0 失落的闸外能力）", "--root", "--hours/--level/--max-decks", "0/1/3/4", "harness.py sweep --root <工作区>"),
        ("eval",          "v3.4.2 P3-3：自动化演进环（基线 vs 当前 sweep diff）", "--root", "--reset-baseline", "0/1/2", "harness.py eval --root <工作区> --reset-baseline"),
        ("verify-envelope", "校验 result_envelope JSON 六字段",       "--path",  "无",          "0/1", "harness.py verify-envelope --path <成员产出.md>"),
        ("template-audit",  "模板指纹盘点 + 登记册审计",              "--root",  "--json/--require-registered", "0/1", "harness.py template-audit --root /Users/.../课程目录"),
        ("loop",  "v3.9.0 双层 Loop 状态机；v3.20.0 扩到 23 个动作（新增批次门 batch-open/close/status 与判据动作 review/retrieval/baseline/delta/geo-baseline/defaults；判据全部取自 config/harness.yaml#loop_a|loop_b|delta_gate）", "action", "--loop/--actor/--deck/--items/--decision/--reason/--verify-json/--lint-json/--geo-baseline/--files/--batch/--regression/--n/--elements/--read-log/--out/--check-refs/--p0/--p1/--p2/--allow-unverified", "0/1/2/3", "harness.py loop review --file <轮报6项JSON> && harness.py loop continue --decision accept --confirmed --verify-json <verify_deck报告.json>（v3.20.0：进位前必须有本轮轮报；报告优先于手工 --p0/--p1/--p2）"),
        ("domain", "v3.17.0：内容域档案菜单与详情（**给 LLM 看的选域菜单**，脚本不自动匹配）", "action", "--id", "0/2/3", "harness.py domain list"),
        ("collapse", "v3.17.0：坍缩产物查询与确认（**确认前域人格不生效**）", "action", "--id/--task-id/--decision/--actor/--rationale", "0/1/2/3", "harness.py collapse confirm --id computing --task-id T-1 --decision \"用户已阅并确认该专家团配置\" --actor user --rationale \"用户主题为 Python 入门，需要该域的通用教学专家配置\"（v3.31.3 审计补齐：--decision/--actor 为 confirm 必填，缺一即 exit 2；须先 route --domain 落盘待确认产物）"),
        # v3.21.0 补：gate1-check 此前**只在 argparse 里、不在 doctor 表里**——
        #   ⇒ 对 LLM 冷启动不可见（不可发现 = 对 LLM 不存在），闸1 冻结自检白拿。
        #   实测（2026-10-26 独立诊断）：argparse 23 个子命令 vs doctor 表 22 个，缺口即此。
        ("gate1-check", "v3.18.0：闸1 冻结清单就绪度校验（十一项；未就绪 exit 1 阻断）", "无", "--json", "0/1/3", "harness.py gate1-check --workspace <工作区>"),
        ("insights", "v3.21.0 洞察载体：多专家围绕**同一份给定内容**（PPT 某页 / 某个知识模块）"
                     "的洞察与设计汇入**同一份载体**；载体是全程唯一事实源，轮报/冻结/验收全部从它投影。"
                     "★ 目标上互斥、载体上共享：同轴内不重复做，同一目标上的多轴条目并存是正常的"
                     "（脚本只检出多轴并存⇒待人工裁决，不判是否冲突）", "action",
         "--task-id/--target/--kind/--part", "0/1/2/3",
         "harness.py insights init --task-id T-1 --target s12 --kind page && "
         "harness.py insights add --part <RUN_DIR>/_insights/parts/dvm-content-expert__content.json && "
         "harness.py insights verify"),
    ]
    out = {"version": "v3.31.6", "executable": __file__,
           "global_options": ["--workspace <工作空间>（可写在子命令前/后）"],
           # v3.18.0 D3：冷启动自动发现未完成任务；无未完成项时为 null（不输出空壳）。
           # v3.20.0 A3：路径由 loop_b.state_file 决定（传 cfg，不再硬写 loopB_state.json）
           "pending_work": _pending_work(wkspace(args), cfg),
           "exit_codes": {
               "0": "正常通过",
               "1": "存在需处置项（降级/预算超/状态非法/P0 阻断）",
               "2": "用法错误（缺参数/参数非法）",
               "3": "依赖缺失（脚本/文件未找到）",
               "4": "运行错误（脚本 bug/IO 异常）",
               "5": "闸4.5 三源核验未达标"
           },
           "commands": [
               {"name": n, "purpose": p, "required": r, "optional": o,
                "exit": e, "example": x}
               for (n, p, r, o, e, x) in table
           ],
           # v3.20.0 F：loop 23 个动作的明细表（每个动作的判据来源 = 取自哪个 yaml 键）
           #   可发现性：新动作若不可见于 doctor，等于对 LLM 冷启动不存在。
           "loop_actions": [
               {"action": a, "loop": lp, "purpose": pu, "args": ag,
                "judge_source": src, "exit_codes": ec}
               for (a, lp, pu, ag, src, ec) in LOOP_ACTION_DOC
           ]}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_spawn(args):
    """v3.4.0 R5：主理人/脚本可显式 spawn 某 agent 写 trace。
    解决：trace 之前只能在 gate/lint/template_audit 三处自动写，4 成员（dvm/pedagogy/
    visual/verifier）零事件。spawn 子命令让"主理人调了 dvm"这件事有 trace。

    v3.17.0 B3-2：补写 yaml 声明的 `spawn` 事件。
      此前本命令只写 `agent_spawn`——而 harness.yaml#observability.trace_events 声明的
      12 个事件里**没有** agent_spawn、有的却是 `spawn` ⇒ 声明层与执行层错位
      （同一型病：声明了却没产出点 / 产出了却没声明）。
      处置：写两条——
        · `spawn`      = **yaml 声明的事件名**，detail 含成员 id / 任务 id / 阶段
                         （新增断言据此判定"声明的事件真有产出"）；
        · `agent_spawn` = 保留给既有文档与既有 trace（references/iron-rules.md#B3、
                         agents/…-team-lead.md 的闸动作序列都点名它），**不删**
                         ——删事件名会让既有文档立刻变成假引用。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    members = cfg.get("members", {})
    if args.agent not in members:
        print(f"⚠ agent={args.agent!r} 不在 members 表（{list(members.keys())}）"
              f"——仍记录（可能是外部 agent）", file=sys.stderr)
    detail = {
        # ⚠ v3.28.9（C1-c / R10）：回落链（--task-id 已 required=True ⇒ 恒有值；
        #   仍走回落链以防未来 CLI 改动把它变可选）
        "task_id": _resolve_task_id(args, w),
        "stage": getattr(args, "stage", None),
        "input_chars": getattr(args, "input_bytes", 0),
        "output_chars": getattr(args, "output_bytes", 0),
    }
    if detail["input_chars"] or detail["output_chars"]:
        detail["approx_tokens"] = round((detail["input_chars"] + detail["output_chars"]) / 4)
    # ── B15：上下文预算（升级方案 R3）——注入量超限告警入 trace ──────────
    # 执行点=cmd_spawn 的 input_chars（spawn 注入的上下文体量）；
    # 预算源=harness.yaml#context.per_stage_inject_cap（字符数，0=不限）。
    cap = int((cfg.get("context") or {}).get("per_stage_inject_cap", 0) or 0)
    if cap and detail["input_chars"] and detail["input_chars"] > cap:
        detail["context_over_budget"] = True
        detail["context_budget_cap"] = cap
        print(f"⚠ 上下文预算超限：注入 {detail['input_chars']} 字 > 上限 {cap} 字"
              f"（harness.yaml#context.per_stage_inject_cap）——"
              f"按闸序优先裁剪：先裁拓展阅读类素材，保判据类内容。", file=sys.stderr)
    # ── B21③：spawn-信封对账——回传信封落盘后回填 sha256（消除登记与
    #    真实回传的对账死角）。信封须符合 result-envelope 六必填（只验存在
    #    与可解析，语义由 verifier 判）。
    env_path = str(getattr(args, "envelope", "") or "").strip()
    if env_path:
        ep = Path(env_path).expanduser()
        if not ep.is_file():
            print(f"用法错误：--envelope 指向的信封文件不存在：{ep}", file=sys.stderr)
            return 2
        try:
            _env = json.loads(ep.read_text(encoding="utf-8"))
            _env_missing = [k for k in ("agent_id", "task_id", "phase", "status",
                                        "confidence", "deliverable_summary")
                            if k not in _env]
            if _env_missing:
                print(f"用法错误：信封缺 result-envelope 六必填字段：{_env_missing}",
                      file=sys.stderr)
                return 2
        except Exception as e:
            print(f"用法错误：信封不是合法 JSON（{type(e).__name__}）", file=sys.stderr)
            return 2
        detail["envelope_sha256"] = _sha256_file(ep)
        detail["envelope_path"] = str(ep)
    # ── B24⑤（第五轮诊断 N6）：成员调用分钟预算护栏——登记**起始时间戳**──
    # 病灶（首跑实证）：严真奥撞 429 中断，撞限前无任何预警；且成员调用**时长全程
    #   无记录** ⇒ 事后无法回答"这次调用是不是已经超了合理预算"。
    # 处置：spawn 时记 started_at + budget（取 harness.yaml#loop_b.budgets.
    #   member_call_minutes，默认 15）→ member-return 回填 elapsed_minutes →
    #   超时落 trace warning + 建议拆任务（**不阻断**，撞限协议由 spawn-failed
    #   --reason quota 兜底；此处只做事前可见，不重复执法）。
    _mb = int((cfg.get("loop_b", {}).get("budgets", {}) or {}).get("member_call_minutes", 15) or 15)
    detail["member_call_started_at"] = now_iso()
    detail["member_call_budget_minutes"] = _mb
    rec = _trace(w, cfg, "spawn", args.agent, detail)
    _trace(w, cfg, "agent_spawn", args.agent, detail)      # 兼容既有文档/既有 trace
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0


def cmd_sweep(args):
    """v3.4.2 P0-1：闸外收编（v3.1.0 失落的"冷启动合法"基础能力终于落地）。

    背景：v3.4.2 诊断实测——CHANGELOG v3.1.0 自 v3.1.0 至 HEAD 声称"harness.py sweep 已实现+16/16 测试通过"，
    但 git 全历史确认 harness.py 从未含 sweep 子命令；deck_registry.json 的 generator 字段一直自称由它生成。
    连带：台账仅覆盖 4 份课件（3.7%），工作区 108 份 pptx 在监管外。本子命令一次性补救。

    行为：
      1. 递归扫 --root 下所有 .pptx（自动跳过 _trash_*、~ 临时文件、.snapshots 快照库）；
      2. 每份跑 verify_deck.py SSOT 门禁（--hours 默认 2，--level P0）；
      3. 收编到 <workspace>/.workbuddy/deck_registry.json：decks[<name>] = {p0/p1/p3/visible_pages/age_days/first_seen/judge_provenance}；
      4. 写 trace event=sweep；判定 exit 0=全过、1=部分阻断、3=依赖缺失、4=运行错误、2=用法错。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f"用法错误：--root 不是目录：{root}", file=sys.stderr)
        return 2
    vd = os.path.join(HERE, "verify_deck.py")
    if not os.path.isfile(vd):
        print(f"依赖缺失：{vd}", file=sys.stderr)
        return 3
    hours = float(getattr(args, "hours", 2) or 2)
    level = getattr(args, "level", "P0") or "P0"
    max_decks = int(getattr(args, "max_decks", 0) or 0)  # 0=不限

    # 扫盘：递归 .pptx，过滤 _trash_/~/snapshots/.git
    skip_dirs = ("_trash_", "~", ".snapshots", ".git", "node_modules")
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        for fn in filenames:
            if not fn.lower().endswith(".pptx"):
                continue
            if fn.startswith("~$"):
                continue
            found.append(os.path.join(dirpath, fn))
    if max_decks and len(found) > max_decks:
        print(f"⚠ 发现 {len(found)} 份，仅处理前 {max_decks} 份（其余由下次 sweep 补）")
        found = found[:max_decks]

    now_iso = datetime.now().astimezone().isoformat(timespec="seconds")
    decks = {}
    p0_total = p1_total = p3_total = 0
    blocked = []
    errors = []
    t0 = time.time()
    for i, deck in enumerate(found, 1):
        name = os.path.basename(deck)
        # 用临时 JSON 文件收集门禁结果（避免 stdout 污染）
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            tmp_json = tf.name
        try:
            r = subprocess.run([sys.executable, vd, deck, "--hours", str(hours),
                                "--level", level, "--json", tmp_json],
                               capture_output=True, text=True, timeout=180)
            if r.returncode == 4:
                # 走缺陷回流（脚本问题，非课件质量）
                errors.append({"deck": name, "exit": 4,
                               "stderr_tail": (r.stderr or "")[-200:]})
                continue
            try:
                rep = json.loads(open(tmp_json, encoding="utf-8").read())
            except Exception as e:
                errors.append({"deck": name, "exit": 5, "reason": f"JSON 解析失败: {e}"})
                continue
            g = rep.get("gate", {})
            stats = rep.get("stats", {})
            jdg = rep.get("judge", {})
            p0 = g.get("p0", 0); p1 = g.get("p1", 0); p3 = g.get("p3", 0)
            p0_total += p0; p1_total += p1; p3_total += p3
            if p0 > 0:
                blocked.append(name)
            entry = {
                "deck_path": deck,
                "visible_pages": stats.get("visible_pages", stats.get("total_slides")),
                "total_slides": stats.get("total_slides"),
                "hours": hours,
                "first_seen": now_iso,
                "age_days": 0,
                "gate": {"P0": p0, "P1": p1, "P3": p3,
                          "note_coverage": g.get("note_coverage")},
                "judge_provenance": {
                    "SSOT": "vet-med-ppt-team/scripts/verify_deck.py",
                    "SSOT_version": jdg.get("version", "3.0.0"),
                    "thresholds": jdg.get("thresholds",
                                          "vet-med-ppt-team/config/visual-rules.yaml"),
                    "hours_caliber": f"sweep --hours {hours}（CSV 显式/默认）",
                    "level_arg": level,
                },
            }
            decks[name] = entry
            if i % 10 == 0 or i == len(found):
                print(f"  [{i}/{len(found)}] {name}  P0={p0} P1={p1} P3={p3}", file=sys.stderr)
        finally:
            try: os.unlink(tmp_json)
            except OSError: pass

    elapsed = round(time.time() - t0, 1)
    # 收编到 deck_registry.json
    reg_p = os.path.join(w, ".workbuddy", "deck_registry.json")
    ensure_dir(os.path.dirname(reg_p))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
    reg = {
        "version": 8,
        "updated": now_iso,
        "generator": ("harness.py sweep v3.4.2（v3.1.0 CHANGELOG 声称的'闸外收编'能力实际于 v3.4.2 落地）"
                      "——递归扫 --root 全量 pptx → 逐份 SSOT 门禁 → 收编 deck_registry，不依赖 checkpoint"),
        "judge_provenance": {
            "SSOT": "vet-med-ppt-team/scripts/verify_deck.py",
            "SSOT_version": "3.0.0",
            "thresholds": "vet-med-ppt-team/config/visual-rules.yaml",
            "hours_caliber": f"sweep --hours {hours}（CSV 显式/默认，绝不按页数反推）",
        },
        "counters": {
            "decks": len(decks), "P0_total": p0_total, "P1_total": p1_total,
            "P3_total": p3_total, "P0_blocked_decks": len(blocked),
            "sweep_errors": len(errors), "elapsed_seconds": elapsed,
        },
        "P0_blocked_list": blocked,
        "decks": decks,
    }
    # HAR-F8：与同包其他状态写点同走 _atomic_write_json（临时文件→fsync→
    # os.replace）；sweep 是长任务，裸 open("w") 截断后崩溃/并发读会留下半截台账。
    _atomic_write_json(reg_p, reg)
    print(f"✅ sweep 完成：扫描 {len(found)} 份 → 收编 {len(decks)} 份 → P0阻断 {len(blocked)} 份"
          f"（耗时 {elapsed}s）→ 写入 {reg_p}")
    _trace(w, cfg, "sweep", "harness",
           {"root": root, "found": len(found), "admitted": len(decks),
            "P0_total": p0_total, "P1_total": p1_total, "P0_blocked": len(blocked),
            "errors": len(errors), "elapsed_seconds": elapsed, "hours": hours, "level": level})
    return 1 if (blocked or errors) else 0


def cmd_eval(args):
    """v3.4.2 P3-3：自动化演进环——同任务重跑 diff（A/B 演进基线）。

    用途：固化 v3.4.0/v3.4.1 重构时手写的"同任务重跑对比"工作流为代码子命令。
    工作流：
      1. 存当前 deck_registry 为 baseline（若无）；
      2. 跑 sweep 收编当前全量课件；
      3. diff 两次报告的 counters.P0_total / P1_total / P0_blocked_decks / errors；
      4. 输出 diff 报告，写 trace event=eval。

    退出码：0=无恶化、1=有 P0 恶化、2=参数错。
    """
    import shutil
    cfg, _ = load_cfg()
    w = wkspace(args)
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f"用法错误：--root 不是目录：{root}", file=sys.stderr)
        return 2
    reg_path = os.path.join(w, ".workbuddy", "deck_registry.json")
    baseline_path = os.path.join(w, ".workbuddy", "deck_registry.eval_baseline.json")
    sweep_args = type("A", (), {"root": root, "hours": float(getattr(args, "hours", 2) or 2),
                                  "level": "P0", "max_decks": 0, "actor": "harness",
                                  "workspace": w})()
    if not os.path.exists(reg_path):
        print(f"❌ 当前 deck_registry 不存在：{reg_path}（先跑 sweep 生成基线）", file=sys.stderr)
        return 2
    if getattr(args, "reset_baseline", False) or not os.path.exists(baseline_path):
        shutil.copyfile(reg_path, baseline_path)
        print(f"📌 已存基线：{baseline_path}")
        rc = cmd_sweep(sweep_args)
        print(f"   sweep exit={rc}")
        return 0 if rc == 0 else 1
    # 有基线：跑当前 sweep 然后 diff
    before = json.load(open(baseline_path, encoding="utf-8"))
    rc = cmd_sweep(sweep_args)
    after = json.load(open(reg_path, encoding="utf-8"))
    bc = before.get("counters", {})
    ac = after.get("counters", {})
    diff = {
        "decks": ac.get("decks", 0) - bc.get("decks", 0),
        "P0_total": ac.get("P0_total", 0) - bc.get("P0_total", 0),
        "P1_total": ac.get("P1_total", 0) - bc.get("P1_total", 0),
        "P0_blocked_decks": ac.get("P0_blocked_decks", 0) - bc.get("P0_blocked_decks", 0),
        "sweep_errors": ac.get("sweep_errors", 0) - bc.get("sweep_errors", 0),
        "elapsed_seconds": round(ac.get("elapsed_seconds", 0) - bc.get("elapsed_seconds", 0), 1),
    }
    print(f"\n=== A/B 演进 diff（基线 → 当前） ===")
    for k, v in diff.items():
        arrow = "↑" if v > 0 else ("↓" if v < 0 else "·")
        print(f"  {k:24s} {arrow} {v:+d}" if isinstance(v, int) else f"  {k:24s} {arrow} {v}")
    # 评价
    regress = []
    if diff["P0_total"] > 0:
        regress.append(f"P0_total 上升 {diff['P0_total']}")
    if diff["P0_blocked_decks"] > 0:
        regress.append(f"P0_blocked_decks 上升 {diff['P0_blocked_decks']}")
    if diff["sweep_errors"] > 0:
        regress.append(f"sweep_errors 上升 {diff['sweep_errors']}")
    if regress:
        print(f"\n⚠ 演进恶化: {'; '.join(regress)}")
    else:
        print("\n✅ 演进无恶化（P0/P1/errors 全部持平或下降）")
    # trace
    _trace(w, cfg, "eval", "harness", {"diff": diff, "regress": regress, "rc_sweep": rc})
    # 产物
    out = os.path.join(w, ".workbuddy", "artifacts", "v342_verify", "eval_diff.json")
    ensure_dir(os.path.dirname(out))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"before": bc, "after": ac, "diff": diff, "regress": regress,
                   "ts": datetime.now().astimezone().isoformat(timespec="seconds")},
                  f, ensure_ascii=False, indent=2)
    print(f"  diff 报告: {out}")
    return 1 if regress else 0


def cmd_trend(args):
    """跨任务质量趋势聚合（B16 · 升级方案 R5）。

    缺口（升级方案 P-质1）：eval 子命令只做**同任务** A/B diff（sweep 基线 vs 当前），
    回答「这次比上次好不好」；**跨任务时间序列**（本月各次任务的 P0/P1 走势）无
    任何实现 ⇒ 「专家团整体是否在变好」无法回答。
    数据源：trace 的 gate 事件（B16 起带 counts 结构化计数）。

    口径：
      · 按 trace 记录顺序（时间序）逐条聚合 gate 事件；
      · counts 缺失（老事件或未带 --json 的运行）→ 计入「无数据」桶，
        **不当作 0**（把无数据当 0 = 假装质量为零，是假的趋势）；
      · 阻断判定基于**有计数**的事件序列，趋势方向 = 末次 vs 首次。

    退出码：0=聚合成功 / 1=trace 不存在 / 2=参数错
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    tp = trace_path(w, cfg)
    if not os.path.isfile(tp):
        print(f"⛔ 未找到 trace：{tp}", file=sys.stderr)
        return 1
    gates, no_data, bad_lines = [], 0, 0
    with open(tp, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                bad_lines += 1      # r25（HAR 自检员遗留③a）：坏行计数，不再静默丢弃
                continue
            if r.get("event") != "gate":
                continue
            c = (r.get("detail") or {}).get("counts")
            if not isinstance(c, dict) or c.get("p0") is None:
                no_data += 1
                continue
            gates.append({"ts": r.get("ts"), "actor": r.get("actor"),
                          "deck": (r.get("detail") or {}).get("deck"),
                          "exit": (r.get("detail") or {}).get("exit"),
                          "p0": c.get("p0"), "p1": c.get("p1"),
                          "note_coverage": c.get("note_coverage")})

    def _trend(key):
        vals = [g[key] for g in gates if isinstance(g.get(key), (int, float))]
        if len(vals) < 2:
            return {"first": vals[0] if vals else None, "last": vals[-1] if vals else None,
                    "delta": None, "n": len(vals),
                    "verdict": "数据不足（<2 个有计数的 gate 事件）"}
        delta = vals[-1] - vals[0]
        return {"first": vals[0], "last": vals[-1], "delta": delta, "n": len(vals),
                "verdict": ("改善" if delta < 0 else
                            ("恶化" if delta > 0 else "持平"))}

    rep = {"total_gate_events": len(gates) + no_data,
           "with_counts": len(gates), "without_counts": no_data,
           "bad_lines": bad_lines,
           "p0_trend": _trend("p0"), "p1_trend": _trend("p1"),
           "series": gates,
           "note": "counts 缺失的事件计入 without_counts，**不当作 0**；"
                   "JSON 损坏行计入 bad_lines（r25）"}
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    out = os.path.join(w, ".workbuddy", "artifacts", "quality_trend.json")
    ensure_dir(os.path.dirname(out))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print(f"\n趋势报告：{out}")
    _trace(w, cfg, "trend", args.actor or "team-lead",
           {"total_gate_events": rep["total_gate_events"],
            "with_counts": rep["with_counts"],
            "p0_delta": rep["p0_trend"]["delta"],
            "p1_delta": rep["p1_trend"]["delta"]})
    return 0


# ─────────────────── B17 通用化转型：域包五件套 machine-check ──────────────
def _load_domain_pack_contract():
    """读 config/domain-pack-contract.yaml（B17 唯一源）——缺文件/缺键即 fail-closed。"""
    import yaml as _y
    p = os.path.join(PKG, "config", "domain-pack-contract.yaml")
    if not os.path.isfile(p):
        return None, f"域包契约缺失：{p}——齐备度无法判定，fail-closed"
    try:
        d = _y.safe_load(open(p, encoding="utf-8")) or {}
    except Exception as e:
        return None, f"域包契约解析失败：{e}"
    missing = [k for k in ("assets", "exemption", "probe_domain", "cross_domain_guard")
               if not d.get(k)]
    if missing:
        return None, f"域包契约缺键 {missing}——不补内置值，fail-closed"
    if not d.get("assets"):
        return None, "域包契约 assets 为空——五件套判据不存在，fail-closed"
    return d, None


def _asset_present(dom, asset):
    """判某域某资产面是否齐备（确定性：任一承载字段非空即齐备）。"""
    for f in (asset.get("fields") or []):
        v = dom.get(f)
        if v is None:
            continue
        if isinstance(v, (str, list, dict)) and len(v) == 0:
            continue
        return True, f
    return False, None


def cmd_domain_pack_check(args):
    """域包五件套 machine-check（B17 · 升级方案 R6 通用化转型）。

    用途：判「一个域包是否接好了」——五类资产（词条 / 知识库面 / 深度标尺 /
    受众画像 / 模块模板）是否齐备。体检[23] 管的是「不该有的词」（域专有词残留），
    本命令管的是「该有的资产缺没缺」——**两个方向都要可查**。

    退出码：0=全部域齐备 / 1=契约缺失或存在未豁免的 required 缺口（fail-closed）
            / 2=参数错 / 3=跨域串味命中
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    contract, err = _load_domain_pack_contract()
    if contract is None:
        print(f"⛔ {err}", file=sys.stderr)
        return 1

    prof_path = os.path.join(PKG, "config", "domain-profiles.yaml")
    try:
        import yaml as _y
        prof = _y.safe_load(open(prof_path, encoding="utf-8")) or {}
    except Exception as e:
        print(f"⛔ 域档案解析失败：{e}", file=sys.stderr)
        return 1
    domains = {str(d.get("id")): d for d in (prof.get("domains") or [])
               if isinstance(d, dict) and d.get("id")}

    ex_cfg = contract.get("exemption") or {}
    ex_fields = set(ex_cfg.get("required_fields") or [])
    # 豁免登记的域清单（唯一源在契约里声明 ⇒ 禁在代码里硬编码域名）
    _ex_decl_domains = ex_cfg.get("registered_domains") or []
    # ⚠ **链式路径读取**（B17）：豁免登记是**映射**结构（域 → 资产 → {reason}），
    #   按整条路径取 ⇒ 体检[18] 死配置巡检的「路径级证据」判据成立。
    #   （若用列表 + 索引取 `e["domain"]`，只构成「末段键名撞车」的弱证据 ⇒ 假绿。）
    ex_key = ex_cfg.get("location", "").split("#")[-1]
    ex_path = f"domain-profiles.yaml#{ex_key}"
    ex_raw = prof.get(ex_key)
    ex_map = {}
    if isinstance(ex_raw, dict):
        # ⚠ **块级消费 + 动态遍历**（B18 修正 B17 的语义裂缝）：
        #   B17 原实现为满足体检[18] 的路径级证据，改用「registered_domains 白名单 +
        #   字面量下标链」逐个取值——**代价是语义被破坏**（独立对抗性验证实测）：
        #     · 白名单外的**域**与**资产条目被静默忽略**（登记了也不生效）；
        #     · 上限检查统计的是「被读取的条数」而非「登记的条数」
        #       ⇒ 实测登记 4 条豁免（上限 3）仍判 verdict=pass、weak 为空
        #       ⇒ **契约写的「超上限 ⇒ 判滥用并阻断」完全没被执行**（假绿）。
        #   现改为：**整块取走**豁免段（`domain_profiles_config["domain_pack_exemptions"]`
        #   —— 块级证据：父级路径被代码整块取走 ⇒ 该子树随父级被消费，
        #   体检[18] 的块级证据判据成立）+ **动态遍历**读全部条目（语义完整）。
        #   ⇒ 同时满足「块级证据成立」与「不漏读任何登记条目」。
        domain_profiles_config = prof
        _ex_block = domain_profiles_config["domain_pack_exemptions"]
        for _d, _assets in _ex_block.items():
            if not isinstance(_assets, dict):
                continue
            for _a, _rec in _assets.items():
                if not isinstance(_rec, dict):
                    continue
                ex_map.setdefault(str(_d), {})[str(_a)] = {
                    "domain": str(_d), "asset": str(_a),
                    "reason": _rec.get("reason", ""),
                    "_path": f'{ex_path}["{_d}"]["{_a}"]',
                }
    max_ex = ex_cfg.get("max_exemptions_per_domain", 3)

    assets = contract.get("assets") or []
    report = {"domains": {}, "contract_version": contract.get("version")}
    missing_required, weak, abuse = [], [], []
    for did, dom in domains.items():
        exs = ex_map.get(did, {})
        faces, miss = [], []
        for a in assets:
            ok, field = _asset_present(dom, a)
            aid = str(a.get("id"))
            lvl = a.get("level") or "required"
            ex = exs.get(aid)
            ex_valid = bool(ex) and ex_fields.issubset(set(ex.keys())) and \
                all(ex.get(k) for k in ex_fields)
            if ok:
                faces.append({"asset": aid, "status": "ok", "field": field})
            elif ex_valid:
                faces.append({"asset": aid, "status": "exempted",
                              "reason": ex.get("reason"), "level": lvl})
            else:
                faces.append({"asset": aid, "status": "missing", "level": lvl,
                              "note": a.get("note")})
                if lvl == "required":
                    miss.append(aid)
                else:
                    weak.append(f"{did}#{aid}")
        # ── B18：豁免滥用**真阻断**（契约原文：超上限 ⇒ 判「豁免滥用」并阻断）──
        #   B17 原实现只把它塞进 weak（提示级不阻断）⇒ 实测登记 4 条（上限 3）
        #   仍 verdict=pass ⇒ **契约与实现不一致 = 假绿**。
        #   现改为：超上限 ⇒ 进 abuse 列表 ⇒ 判 rc=1 阻断。
        if len(exs) > max_ex:
            abuse.append(f"{did}:豁免数 {len(exs)} > 上限 {max_ex}")
        req_faces = [f for f in faces if f["status"] == "ok"]
        report["domains"][did] = {
            "faces": faces,
            "required_ok": sum(1 for f in faces
                               if f["status"] == "ok" and f.get("level") != "recommended"
                               or (f["status"] == "ok" and f.get("level") is None)),
            "missing_required": miss,
            "exemptions": len(exs),
        }
        if miss:
            missing_required.append(f"{did}:{','.join(miss)}")

    # 跨域串味哨兵（确定性：标识串精确匹配）
    cg = contract.get("cross_domain_guard") or {}
    cross_hits = []
    if cg.get("enabled"):
        prof_text = open(prof_path, encoding="utf-8", errors="replace").read()
        for rule in (cg.get("forbidden_cross_refs") or []):
            fd = str(rule.get("from_domain") or "")
            dom = domains.get(fd)
            if not dom:
                continue
            blob = json.dumps(dom, ensure_ascii=False)
            for token in (rule.get("must_not_contain") or []):
                if token and token in blob:
                    cross_hits.append({"domain": fd, "token": token})

    probe = (contract.get("probe_domain") or {}).get("domain")
    probe_state = None
    if probe and probe in report["domains"]:
        pd = report["domains"][probe]
        probe_state = {"domain": probe,
                       "complete": not pd["missing_required"],
                       "missing": pd["missing_required"]}

    report["missing_required"] = missing_required
    report["weak"] = weak
    report["exemption_abuse"] = abuse
    report["cross_domain_hits"] = cross_hits
    report["probe_domain"] = probe_state
    report["verdict"] = ("pass" if (not missing_required and not cross_hits
                                   and not abuse)
                         else ("cross_domain_contamination" if cross_hits
                               else ("exemption_abuse" if abuse
                                     else "missing_required_assets")))

    # 落盘报告（供跨任务趋势看齐备度演进）
    rel = (contract.get("report") or {}).get("rel") or ".workbuddy/domain_pack_report.json"
    rp = os.path.join(w, rel)
    ensure_dir(os.path.dirname(rp))   # ⚠ v3.31.1：不用 os.makedirs(exist_ok=True)（宿主 broker 会拦）
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    _trace(w, cfg, (contract.get("report") or {}).get("trace_event") or "domain_pack_check",
           args.actor or "team-lead",
           {"verdict": report["verdict"],
            "missing_required": missing_required,
            "exemption_abuse": abuse,
            "cross_domain_hits": len(cross_hits),
            "probe": probe_state,
            "report": rp})

    if cross_hits:
        print(f"⛔ 跨域串味命中：{cross_hits}——某域引用了别域专有资产标识",
              file=sys.stderr)
        return 3
    if abuse:
        print(f"⛔ 豁免滥用（{len(abuse)} 处）：{abuse}\n"
              f"   契约：config/domain-pack-contract.yaml#exemption.max_exemptions_per_domain"
              f" —— 豁免不是万能钥匙；请**删掉不必要的豁免**或**提高上限并说明理由**",
              file=sys.stderr)
        return 1
    if missing_required:
        print(f"⛔ {len(missing_required)} 个域存在未豁免的 required 缺口："
              f"{missing_required}\n   处置：① 补齐该域资产（域档案是唯一源）"
              f"② 或在 config/domain-profiles.yaml#domain_pack_exemptions 显式登记豁免"
              f"（三要素齐备：domain / asset / reason）", file=sys.stderr)
        return 1
    if weak:
        print(f"⚠ recommended 级缺口（不阻断）：{weak}")
    return 0


def cmd_stage(args):
    """v3.4.1 R11：主理人编排循环在每个闸切换时显式发 stage_enter/stage_exit。

    背景：trace report 的 stage_seconds 配对逻辑（stage_enter → stage_exit 算 ts 差）
    自 v3.4.0 起就写好了，但**没有任何入口发这两个事件**——字段恒为空字典，
    report 只能标"未启用 stage 追踪"。本子命令补上入口。

    与 state set --stage 的分工：
      state 管任务状态机（task_state.json 持久，回答"现在在第几闸"）；
      stage 管执行轨迹（trace.jsonl 追加，回答"每闸实际花了多少秒"）。
      二者都写，互不替代。
    """
    cfg, _ = load_cfg()
    w = wkspace(args)
    if args.action not in ("enter", "exit"):
        print(f"拒绝：--action 只接 enter|exit（收到 {args.action!r}）", file=sys.stderr)
        return 2
    if not isinstance(args.stage, int) or args.stage < 0 or args.stage > 4:
        print(f"拒绝：--stage 必须是 0-4 整数（v3.3.0 双轨期），收到 {args.stage!r}", file=sys.stderr)
        return 2
    # stage_name 从 harness.yaml#stages 读（禁硬编码闸名）
    stages = cfg.get("stages", {})
    stage_name = (stages.get(str(args.stage)) or {}).get("name", f"闸{args.stage}")
    detail = {"stage": args.stage, "stage_name": stage_name,
              # ⚠ v3.28.9（C1-c / R10）：回落链（原为 args.task_id，可为 None）
              "task_id": _resolve_task_id(args, w), "note": args.note or ""}
    # 孤儿 exit 防护：report 配对要求同 stage 先有未闭合 enter（s in open_at），
    # 缺 enter 的 exit 会被静默跳过 → stage_seconds 少一段无人知晓。此处提前检查。
    if args.action == "exit":
        p = trace_path(w, cfg)
        open_cnt = 0
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        r = json.loads(line)
                    except Exception:
                        continue
                    d = r.get("detail") or {}
                    if d.get("stage") != args.stage:
                        continue
                    if r.get("event") == "stage_enter":
                        open_cnt += 1
                    elif r.get("event") == "stage_exit":
                        open_cnt -= 1
        if open_cnt <= 0:
            print(f"⚠ stage={args.stage}（{stage_name}）无未闭合的 stage_enter——"
                  f"本次 exit 是孤儿事件，trace report 不会把它计入 stage_seconds", file=sys.stderr)
    # ⚠ v3.28.9（C1-c / R10 · 第二版设计）：`stage` 是**主理人显式编排动作**
    #   ⇒ channel="manual" ⇒ 豁免归因键闸。
    #   理由（实测证据，非推断）：
    #     · 包内命令菜单的官方示例 = `harness.py stage --action enter --stage 1`
    #       ⇒ **不带 --task-id** ⇒ 生产用法就是不带
    #       ⇒ 若走 auto 通道（受闸约束）⇒ **打断生产 SOP**。
    #     · `--task-id` 在 parser 里是**可选**（default=""）⇒ 契约上允许不带。
    #     · 孤儿 exit 是**告警路径**（契约要求 rc=0 + stderr 含「孤儿」）
    #       ⇒ 事件**必须落账**，否则告警了却查不到。
    #   ⇒ 与 `trace log` 同归「显式调用」通道 ⇒ 豁免。
    rec = _trace(w, cfg, f"stage_{args.action}", args.actor or "vet-med-ppt-team-team-lead",
                 detail, channel="manual")
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser(description="vet-med-ppt-team 编排内核（确定性工程层）v3.31.6")
    ap.add_argument("--workspace", help="工作空间路径（默认 cwd）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def _ws(sp):  # 允许 --workspace 写在子命令之前或之后
        sp.add_argument("--workspace", default=argparse.SUPPRESS, help="同主命令的 --workspace")

    p = sub.add_parser("doctor", help="v3.4.0：可发现性表——所有子命令的 usage/examples/exit_codes")
    _ws(p)
    p.set_defaults(func=cmd_doctor)

    # v3.31.0：任务级导航（工作地图 → 现在在哪/下一步/缺什么/验收条件）
    p = sub.add_parser("next", help="v3.31.0：任务级导航——现在在哪 / 下一步 / 缺什么 / 验收条件")
    _ws(p)
    p.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    p.set_defaults(func=cmd_next)

    p = sub.add_parser("preflight", help="开工前成员可用性与静默降级预检")
    p.add_argument("--team", default="", help="团队名（读 ~/.workbuddy/teams/<team>/config.json）")
    p.add_argument("--task-id", dest="task_id", default="",
                   help="任务 id（写入 preflight / degrade 事件，便于事后对账）")
    # v3.19.0：外部通道探针（维度 10/11/13）——此前 preflight 只查成员，不查通道
    p.add_argument("--probe-channels", dest="probe_channels", action="store_true",
                   help="同时探测外部 skill/MCP 通道（Ima 库 / PubMed / fetch / 机构端点），"
                        "结果落 task_state.json#tool_probe_results，并输出**主动更换提醒**")
    p.add_argument("--domain", default="",
                   help="配合 --probe-channels：当前任务域 id（用于知识库归属核对）")
    # ── B24④：spawn 前成员通道探测（治「degrade 从事后变事前」）──────────────
    p.add_argument("--probe-members", dest="probe_members", action="store_true",
                   help="spawn **前**逐成员探测通道（平台 agentType 对照 members 表）；"
                        "不一致 ⇒ member_channel_mismatch 并给降级预案（不阻断）")
    _ws(p)
    p.set_defaults(func=cmd_preflight)

    p = sub.add_parser("route", help="复杂度 → spawn 计划")
    p.add_argument("--level", required=True, choices=["L0", "L1", "L2", "L3"])
    # v3.30.0 B2（升级项①）：任务模式维度（与 L0-L3 正交）
    p.add_argument("--mode", default="",
                   help="任务模式（取值域 = routing.mode_values）：generate=生成（默认）/ "
                        "check=检查（只出审计报告不改稿）/ augment=增补 / "
                        "restructure-L1=重构·内容级 / restructure-L2=重构·教学级（须重过闸2）。"
                        "不传按 mode_default（generate）回落并在 plan 显式输出")
    # v3.17.0：域坍缩——追加域字段并落盘坍缩产物（未确认不生效）
    p.add_argument("--domain", default="",
                   help="内容域 id（见 `domain list` 菜单）；不传则**输出与改造前逐字节一致**。"
                        "域由主理人显式指定，脚本不做关键词自动匹配")
    p.add_argument("--task-id", dest="task_id", default="",
                   help="任务 ID（坍缩产物落盘用；不传则读 task_state.json 的 task_id）")
    p.add_argument("--rationale", default="",
                   help="选型理由（**主理人填**，脚本不猜）；不填则坍缩产物标记为待补")
    # v3.18.0：专家面板选人——逗号分隔的 expert_panel id
    p.add_argument("--panel", default="",
                   help="坍缩选中的子专家 id（逗号分隔，取自该域 expert_panel）。"
                        "**主理人显式指定**——脚本不按关键词自动选人")
    _ws(p)
    p.set_defaults(func=cmd_route)

    # v3.17.0：域档案菜单（给主理人/LLM 看的选域入口；脚本不自动匹配）
    p = sub.add_parser("domain", help="v3.17.0：内容域档案菜单与详情（list / show）")
    p.add_argument("action", choices=["list", "show"])
    p.add_argument("--id", default="", help="show：域 id（kebab-case）")
    _ws(p)
    p.set_defaults(func=cmd_domain)

    # v3.17.0：坍缩产物查询与用户确认（确认前域人格不生效）
    p = sub.add_parser("collapse", help="v3.17.0：坍缩产物查询与确认（list / show / confirm）")
    p.add_argument("action", choices=["list", "show", "confirm"])
    p.add_argument("--id", default="", help="域 id")
    p.add_argument("--task-id", dest="task_id", default="", help="任务 ID")
    p.add_argument("--rationale", default="",
                   help="confirm：选型理由（主理人填；为空则拒绝确认）")
    # v3.18.0：--decision 改为**必填语义**（缺失即 exit 2，沉默不构成确认）
    p.add_argument("--decision", default="",
                   help="confirm：**用户裁决语义**（必填；缺失即拒绝确认）。"
                        "例：\"用户已阅并确认该专家团配置\"")
    # v3.18.0：--actor 默认值由 "team-lead" 改为空 —— 执行方自己不算「用户确认」；
    #   留空时按「未指定确认人」拒绝（须显式传 user 或真实裁决人标识）
    p.add_argument("--actor", default="",
                   help="confirm：确认人标识（**不得**填 team-lead——执行方自己不构成用户确认；"
                        "例：user / 用户本人标识）")
    _ws(p)
    p.set_defaults(func=cmd_collapse)

    # v3.18.0：闸1 冻结清单的机器校验（gate1_freeze 十一项；项数真源 = config/harness.yaml#gate1_freeze）
    p = sub.add_parser("gate1-check", help="闸1 冻结清单就绪度校验（十一项；未就绪 exit 1 阻断）")
    p.add_argument("--json", action="store_true", help="以 JSON 输出")
    p.add_argument("--allow-no-carrier", dest="allow_no_carrier", action="store_true",
                   help="v3.22.0 G3：纯诊断单不落洞察载体时的显式豁免（输出标注降级，非静默）")
    p.add_argument("--task-id", dest="task_id", default="",
                   help="r6 · M-02：只认该任务的坍缩确认产物（多任务工作区防串批；缺省全扫并明示风险）")
    _ws(p)
    p.set_defaults(func=cmd_gate1_check)

    p = sub.add_parser("state", help="状态机读写与校验")
    # v3.18.0 G6：新增 compact——`state validate` 报「必须 compaction」时，
    #   给的是一条**可执行命令**而不是一句没有下文的报错。
    p.add_argument("action", choices=["init", "get", "set", "validate", "compact"])
    p.add_argument("--workflow", default="WF-1")
    p.add_argument("--stage", type=int)
    # v3.17.0：task_id 原子比对的显式入口——带上它才能验证"本次操作属于这个任务"
    p.add_argument("--task-id", dest="task_id", default="",
                   help="state init/set：本任务 ID（init 时用于指定；set 时用于比对——"
                        "与状态文件里的 task_id 不一致即拒绝推进）")
    p.add_argument("--key"); p.add_argument("--detail")
    # v3.17.0：--value 只接受合法 JSON（旧的"解析失败就存字符串"会让
    # quality_history 之类结构化键变字符串 → 下游按 dict 过滤 → 判据静默失效）
    p.add_argument("--value",
                   help="set：值必须是**合法 JSON**；字符串须显式加引号，"
                        "例如 --value '\"gate2_spawn\"'（不带引号会被拒绝并报错，"
                        "不再静默存成字符串）")
    _ws(p)
    p.set_defaults(func=cmd_state)

    p = sub.add_parser("budget", help="任务级预算计数")
    # v3.12.0：新增 list 动作（列出全部预算及其执行者）；--kind 不再硬编码 choices，
    # 否则 argparse 会在 cmd_budget 之前就拒掉新增的阈值型 kind。
    p.add_argument("action", choices=["check", "spend", "reset", "list"])
    p.add_argument("--kind", default="",
                   help="计数型 spawn|react|rework；阈值型 attempts|react_gap|"
                        "stage_minutes|artifact_bytes|three_source_sample|three_source_pass"
                        "（v3.17.0：three_source_* 改读 config/domain_config.yaml#three_source_check）")
    p.add_argument("--n", type=int, default=1)
    p.add_argument("--actor", default="main")
    _ws(p)
    p.set_defaults(func=cmd_budget)

    p = sub.add_parser("trace", help="执行日志（JSONL）")
    p.add_argument("action", choices=["log", "report"])
    # v3.4.3 A1：堵死值源——v3.4.0 R3 只清了已生死值，default="event" 未堵会再生；
    # log 时必须显式传 --event，漏写或显式传 "event" 一律 exit 2
    p.add_argument("--event", default=None)
    p.add_argument("--actor", default="main")
    p.add_argument("--detail", default="{}")
    _ws(p)
    p.set_defaults(func=cmd_trace)

    # v3.4.0 R5：spawn 子命令——显式记录某成员 spawn 写 trace
    p = sub.add_parser("spawn", help="v3.4.0：显式记录某成员 spawn（带 token 估算）")
    p.add_argument("--agent", required=True, help="成员名（dvm-content-expert/pedagogy-architect/...）")
    p.add_argument("--task-id", required=True, help="任务 ID（state.task_id 锚定）")
    p.add_argument("--stage", type=int, default=None, help="当前闸号（0-4）")
    p.add_argument("--input-bytes", type=int, default=0, help="输入 token 估算（按 1 token ≈ 4 chars）")
    p.add_argument("--output-bytes", type=int, default=0, help="输出 token 估算（按 1 token ≈ 4 chars）")
    p.add_argument("--envelope", default="",
                   help="B21③：成员回传信封文件路径（result-envelope 六必填）；"
                        "回填 sha256 进 spawn 事件——收批时对账无信封 spawn 列 warning")
    _ws(p)
    p.set_defaults(func=cmd_spawn)

    # ── v3.17.0 B3-2：补齐 yaml 声明却无产出点的 trace 事件入口 ────────
    # 立项理由：config/harness.yaml#observability.trace_events 声明 12 个事件，
    #   实测 7 个零产出（含 degrade / member_return / spawn_failed / error）——
    #   其中 degrade 是 fallback.require_disclosure 的唯一执行者，缺它 =
    #   "降级是否发生、是否声明"在 trace 里查不到（v2.2.0 建 harness 的原始理由被自己重犯）。
    p = sub.add_parser("member-return",
                       help="v3.17.0 B3-2：登记成员回传（写 trace 事件 member_return）")
    p.add_argument("--agent", required=True, help="回传成员 id")
    p.add_argument("--task-id", dest="task_id", default="", help="任务 id")
    p.add_argument("--stage", type=int, default=None, help="阶段号（0-4）")
    p.add_argument("--status", default="", help="回传状态（success/partial/failed/blocked）")
    p.add_argument("--artifact", default="", help="产物落盘路径")
    p.add_argument("--phase", default="", help="阶段标识")
    p.add_argument("--issues", default="", help="阻塞/缺口摘要")
    p.add_argument("--warnings", default="", help="警告摘要")
    # ── B24⑤：成员调用耗时回填（预算护栏）────────────────────────────────
    p.add_argument("--elapsed-minutes", dest="elapsed_minutes", type=float, default=None,
                   help="member-return：本次成员调用耗时（分钟）。超 "
                        "harness.yaml#loop_b.budgets.member_call_minutes 落 warning "
                        "（不阻断），建议拆分任务")
    p.add_argument("--started-at", dest="started_at", default="",
                   help="member-return：spawn 时刻（ISO 'YYYY-MM-DDTHH:MM:SS'）——"
                        "不给 --elapsed-minutes 时按它与当前时间差算耗时")
    _ws(p)
    p.set_defaults(func=cmd_member_return)

    p = sub.add_parser("spawn-failed",
                       help="v3.17.0 B3-2：登记 spawn 失败（写 trace 事件 spawn_failed）")
    p.add_argument("--agent", required=True, help="成员 id")
    p.add_argument("--task-id", dest="task_id", default="", help="任务 id")
    p.add_argument("--stage", type=int, default=None, help="阶段号（0-4）")
    p.add_argument("--attempt", type=int, default=1, help="第几次尝试（对照 fallback.max_spawn_attempts）")
    p.add_argument("--reason", default="", help="失败原因枚举（B13 必填）：timeout/tool_error/content_reject/platform_sandbox/quota/unknown")
    p.add_argument("--detail", default="", help="自由文本补充上下文（归入 trace detail.detail）")
    _ws(p)
    p.set_defaults(func=cmd_spawn_failed)

    p = sub.add_parser("member-write-check",
                       help="3.28.3 批次 B14：成员写权限校验（responsibility-matrix#write_scope）")
    p.add_argument("--agent", required=True, help="成员 id（矩阵未登记 = 零权限）")
    p.add_argument("--path", required=True, help="待写入目标路径")
    _ws(p)
    p.set_defaults(func=cmd_member_write_check)

    p = sub.add_parser("verify-tier",
                       help="B16：按风险分级给出检验强度计划（verification-tiers.yaml）")
    p.add_argument("--actor", default="verifier")
    _ws(p)
    p.set_defaults(func=cmd_verify_tier)

    p = sub.add_parser("sediment",
                       help="B16：闸4.5 之后的可选沉淀动作（带 evidence_ref 回流）")
    p.add_argument("--target", required=True,
                   help="沉淀目标 id（domain_profile / case_library / knowledge_base）")
    p.add_argument("--evidence-ref", dest="evidence_ref", default="",
                   help="证据引用（必填，须匹配 verification-tiers.yaml 的 pattern）")
    p.add_argument("--summary", default="", help="沉淀摘要（一句话说清沉淀了什么）")
    p.add_argument("--task-id", dest="task_id", default="")
    p.add_argument("--actor", default="vet-med-ppt-team-team-lead")
    _ws(p)
    p.set_defaults(func=cmd_sediment)

    p = sub.add_parser("degrade",
                       help="v3.17.0 B3-2：登记成员降级（写 trace 事件 degrade——"
                            "fallback.require_disclosure 的执行者）")
    p.add_argument("--agent", required=True, help="被降级的成员 id")
    p.add_argument("--task-id", dest="task_id", default="", help="任务 id")
    p.add_argument("--stage", type=int, default=None, help="阶段号（0-4）")
    p.add_argument("--channel", default="",
                   help="降级通道（general-purpose+persona / script_pipeline，"
                        "取自 harness.yaml#fallback.degrade_modes）")
    p.add_argument("--reason", default="", help="降级原因（必填语义）")
    _ws(p)
    p.set_defaults(func=cmd_degrade)

    # v3.4.1 R11：stage 子命令——编排循环显式发 stage_enter/exit，填补 stage_seconds
    p = sub.add_parser("stage", help="v3.4.1：显式发 stage_enter/stage_exit（填 trace report 的 stage_seconds）")
    p.add_argument("--action", required=True, choices=["enter", "exit"], help="进入闸 / 离开闸")
    p.add_argument("--stage", type=int, required=True,
                   help="闸号 0-4（0=闸1冻结 1=闸2设计 2=闸3成稿 3=闸4交付 4=闸4.5三源核验）")
    p.add_argument("--actor", default="vet-med-ppt-team-team-lead")
    p.add_argument("--task-id", default="", help="任务 ID（可选，建议与 state.task_id 一致）")
    p.add_argument("--note", default="", help="人读备注（如：闸2 设计确认通过）")
    _ws(p)
    p.set_defaults(func=cmd_stage)

    # v3.4.2 P0-1：sweep 子命令——CHANGELOG v3.1.0 失落的闸外收编能力终于落地
    p = sub.add_parser("sweep", help="v3.4.2 P0-1：递归扫全量 .pptx → SSOT 门禁 → 收编 deck_registry")
    p.add_argument("--root", required=True, help="课件根目录（递归扫 .pptx，自动跳过 _trash_/~/snapshots）")
    p.add_argument("--hours", type=float, default=2,
                   help="课时口径（默认 2＝批量台账统一档，非交付口径；"
                        "交付门禁用 gate --hours 必填。禁止按页数反推）")
    # v3.19.4（35 键逐键定性·B 类接线）：默认等级改从 yaml 读
    #   （visual-rules.yaml#gate.write_gate_level，原硬编码 "P0" ⇒ 双份真相：
    #   改配置不改行为）。读不到才回落 "P0" 并告警。
    p.add_argument("--level", choices=["P0", "P1", "all"],
                   default=_default_gate_level("write_gate_level", "P0"),
                   help="门禁等级（默认从 config/visual-rules.yaml#gate.write_gate_level 读）")
    p.add_argument("--max-decks", type=int, default=0, help="0=不限；>0 时仅处理前 N 份（分批 sweeP 用）")
    p.add_argument("--actor", default="harness")
    _ws(p)
    p.set_defaults(func=cmd_sweep)

    # v3.4.2 P3-3：eval 子命令——自动化演进环（A/B 重跑 diff）
    p = sub.add_parser("eval", help="v3.4.2 P3-3：自动化演进环（基线 vs 当前 sweep diff）")
    p.add_argument("--root", required=True, help="课件根目录（同 sweep）")
    p.add_argument("--hours", type=float, default=2,
                   help="课时口径（默认 2＝批量台账统一档，与 sweep 对齐；"
                        "非交付口径）")
    p.add_argument("--reset-baseline", action="store_true",
                   help="存当前 deck_registry 为新基线（首次跑或主动重置）")
    _ws(p)
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("domain-pack-check",
                       help="B17：域包五件套 machine-check（通用化齐备度判定）")
    p.add_argument("--actor", default="vet-med-ppt-team-team-lead")
    _ws(p)
    p.set_defaults(func=cmd_domain_pack_check)

    p = sub.add_parser("trend",
                       help="B16：跨任务质量趋势聚合（trace gate 事件计数时间序列）")
    p.add_argument("--actor", default="vet-med-ppt-team-team-lead")
    _ws(p)
    p.set_defaults(func=cmd_trend)

    p = sub.add_parser("gate", help="包装 verify_deck，统一退出码语义并落 trace")
    p.add_argument("--deck", required=True)
    # r11 评审（JD-F4）：gate 是交付门禁 ⇒ 课时必须显式声明（default=2 会以
    # 未申报的 2 课时档凭空判「课时不达标」——verify_deck v3.0.0 点名消灭的
    # 病灶在包装层复活）。sweep/eval 的 default=2 是批量台账统一档，语义不同。
    p.add_argument("--hours", type=float, required=True,
                   help="课时数（交付门禁必填：1 / 1.5 / 2 / 3 / 4——不得默认，"
                        "防凭空判课时不达标）")
    # ⚠ v3.28.9（C1-c / R10）：gate 事件是 **M1 的分子**（「GATE 停等次数 / 任务数」）
    #   ⇒ 分子要能算，分母也得能算 ⇒ gate 必须带 task_id。
    #   ⚠ 参数**可选**（default=""）⇒ 旧调用不破；缺省时从 task_state.json 回落。
    p.add_argument("--task-id", dest="task_id", default="",
                   help="gate：任务 ID（缺省时从 task_state.json 的 task_id 回落；"
                        "两者皆无则回落 'adhoc' ⇒ 视为**无归因**，按 R10 闸拒写）")
    # v3.19.4（35 键逐键定性·B 类接线）：默认等级改从 yaml 读
    #   （visual-rules.yaml#gate.deliver_gate_level，原硬编码 "all" ⇒ 双份真相）
    p.add_argument("--level", default=_default_gate_level("deliver_gate_level", "all"),
                   choices=["P0", "P1", "all"])
    p.add_argument("--json", dest="json", default="")
    p.add_argument("--actor", default="ppt-producer")
    # v3.2.0-batch2：lint/snap 集成参数
    p.add_argument("--baseline", default=None, help="ooxml_lint 基线对照（original 副本）")
    # v3.20.0 E：几何基线（GEO-003 新增重叠判定）。未显式给时，若
    #   loop_b.defaults.geo_baseline_required=true 且 Loop B 状态已登记，自动注入。
    p.add_argument("--geo-baseline", dest="geo_baseline", default="",
                   help="ooxml_lint 几何基线（模板 .pptx，用于判定插入物新增重叠）")
    p.add_argument("--strict", action="store_true", help="lint 强模式")
    p.add_argument("--no-snap", action="store_true", help="跳过 snapshot 写回前打点")
    p.add_argument("--tag", default=None, help="snapshot 里程碑标签")
    _ws(p)
    p.set_defaults(func=cmd_gate)

    p = sub.add_parser("verify-artifact", help="核验成员自报落盘是否属实（反自评失真硬校验）")
    p.add_argument("--path", required=True)
    # ⚠ v3.31.5：help 串里的 `%` 必须写成 `%%` ——argparse 的 help 走
    #   `help_string % params` 插值（`%(prog)s` 一类占位符），裸 `%` 会被当成
    #   格式符。Python 3.14 起 `_check_help` 在 **add_argument 阶段**就调
    #   `_expand_help`（3.11/3.12/3.13 只在 format_help 渲染时插值）⇒ 裸 `%`
    #   让 `harness.py --help` 直接 ValueError: badly formed help string，
    #   即整个 CLI 在 3.14 下不可用（rc=1，连子命令都进不去）。
    #   实测：3.11/3.12/3.13 rc=0，3.14 rc=1（argparse.py:1748 _check_help）。
    #   守卫见 scripts/test_harness.py::test_help_strings_free_of_bare_percent。
    p.add_argument("--expect-bytes", type=int, default=0, help="成员自报的字节数（允许 ±20%%）")
    p.add_argument("--min-bytes", type=int, default=0)
    p.add_argument("--actor", default="member")
    _ws(p)
    p.set_defaults(func=cmd_verify_artifact)

    # v3.4.2 P0-3：文献引用预检（反假 PMID 机器防御）；v3.4.3 A2 增联网核验+受控写回
    p = sub.add_parser("verify-ref", help="v3.4.2 P0-3：cases_library.json 文献引用预检（假 PMID/格式错/缺时间戳；A2 增 --online 联网核验 + --write-back 受控写回）")
    p.add_argument("--path", required=True, help="cases_library.json 绝对路径")
    p.add_argument("--online", action="store_true",
                   help="v3.4.3 A2：PubMed esearch 联网核验未 verified 的 PMID，命中补 ok+verified_at")
    p.add_argument("--write-back", dest="write_back", action="store_true",
                   help="v3.4.3 A2：受控写回（静态门禁→.bak 备份→写回→复检；net_err>0 拒写）")
    p.add_argument("--actor", default="verifier")
    _ws(p)
    p.set_defaults(func=cmd_verify_ref)

    p = sub.add_parser("verify-envelope", help="校验成员回传 result_envelope 六字段（约定→代码）")
    p.add_argument("--path", required=True)
    _ws(p)
    p.set_defaults(func=cmd_verify_envelope)

    p = sub.add_parser("template-audit", help="模板指纹盘点 + 登记册审计（换模板前先查册）")
    p.add_argument("--root", required=True, help="课件根目录（递归盘点）")
    p.add_argument("--json", dest="json", default="", help="审计结果落盘路径")
    p.add_argument("--require-registered", action="store_true",
                   help="存在未登记指纹时 exit 1（批量迁移前闸门）")
    _ws(p)
    p.set_defaults(func=cmd_template_audit)

    # v3.9.0：双层 Loop 状态机——把 dual-loop-governance.md 的可判定条款下沉为代码
    p = sub.add_parser("loop", help="v3.9.0 双层 Loop 状态机 + v3.20.0 判据层（批次门 batch-open/close/status；判据动作 review/retrieval/baseline/delta/geo-baseline/defaults）")
    p.add_argument("action", choices=["start", "intake", "add-item", "status", "resume",
                                      "continue", "rework", "freeze", "verify",
                                      "make-gate", "block", "terminate", "check-path",
                                      # B24③：施工清单生成器（按 fix_class 分流三张清单）
                                      "worklist",
                                      # v3.20.0 B：Loop A 批次门（仅 --loop a）
                                      "batch-open", "batch-close", "batch-status",
                                      # v3.31.1：声明集受控追加（开工后发现要改的文件，
                                      #   补一条留痕路径，避免"为了防越权的纪律反过来堵死
                                      #   正常工程动作"——详见 _loop_batch 的 batch-extend 分支）
                                      "batch-extend",
                                      # B20（第三轮 P2-1）：批次历史压缩（显式触发，不自动）
                                      "batch-gc",
                                      # v3.20.0 C：Loop B 判据动作
                                      "review", "retrieval", "baseline", "delta",
                                      "geo-baseline", "defaults",
                                      # v3.28.2 B1：Loop A 缺陷回流台账（只读校验）
                                      "reflow"])
    p.add_argument("--loop", choices=["a", "b"], default="b", help="A=专家团工程进化 / B=旧课件逐轮优化")
    # v3.20.0 A5：写者身份（loop_b.single_writer 的留痕面）
    p.add_argument("--actor", default=os.environ.get("VET_LOOP_ACTOR", ""),
                   help="推进本轮状态的写者（默认取环境变量 VET_LOOP_ACTOR；"
                        "唯一写者由 harness.yaml#loop_b.single_writer 定）")
    p.add_argument("--deck", help="start：原 PPTX 绝对路径（只读，存档 sha256/size/mtime）")
    p.add_argument("--wip", help="start：工作副本目录（默认 <课件名>_wip/）")
    p.add_argument("--task-id", dest="task_id", default="", help="start：任务 ID")
    p.add_argument("--max-rounds", dest="max_rounds", type=int, default=0,
                   help="start：任务级轮次上限（覆盖 harness.yaml#loop_b.budgets.max_rounds，须经用户确认）")
    p.add_argument("--file", help="intake：九项 JSON 路径 / add-item：条目内容文件路径")
    p.add_argument("--replace", action="store_true",
                   help="intake：本次文件即**完整快照**（未出现的键视为未登记）。"
                        "默认是增量合并（向后兼容递进式登记）")
    p.add_argument("--items", help="freeze：条目 ID 列表，形如 I-001,I-002 或 I-001=a.md,I-002=b.md")
    p.add_argument("--item", help="rework：条目 ID")
    p.add_argument("--page", help="add-item：稳定页面 ID（如 s12）")
    p.add_argument("--severity", default="", help="add-item：P0/P1/P2")
    # ── B24③：条目可修复性分类 ────────────────────────────────────────────
    p.add_argument("--fix-class", dest="fix_class", default="ai",
                   choices=["ai", "human", "ai_unfixable"],
                   help="add-item：本条的可修复性（缺省 ai）。"
                        "ai_unfixable ⇒ 不进 AI 施工清单，进人工挂账区"
                        "（治「AI 修不了的缺陷混进施工清单」——首跑实证三轮证伪）")
    p.add_argument("--owner", default="", help="add-item：dvm/pedagogy/visual")
    p.add_argument("--decision", choices=["accept", "partial_accept", "rework", "pause"],
                   help="continue/freeze：用户裁决（不传即拒绝进位——沉默不构成确认）")
    p.add_argument("--confirmed", action="store_true", help="continue/terminate：已获用户确认")
    p.add_argument("--reason", help="terminate：已登记终止原因之一（harness.yaml#loop_b.termination）")
    # v3.17.0 F6：continue 带本轮 P0/P1/P2 计数 → 落 quality_history，
    # 供 loop_b.budgets.no_progress_threshold 的"连续 N 轮无质量进展"判据消费
    p.add_argument("--p0", type=int, default=None, help="continue：本轮结束时的 P0 缺陷数")
    p.add_argument("--p1", type=int, default=None, help="continue：本轮结束时的 P1 缺陷数")
    p.add_argument("--p2", type=int, default=None, help="continue：本轮结束时的 P2 缺陷数")
    p.add_argument("--verify-json", dest="verify_json", default="",
                   help="continue：verify_deck.py --json 产出的报告路径（**优先于** --p0/--p1/--p2："
                        "机器复算 > 手工自报；缺字段/不可解析/对应别的课件即报错，不静默取 0）")
    # v3.17.0 B2-2：手工填数的显式逃生口——留痕（blocker 事件 + trace + 快照 source），
    #   不得成为默认；用了它 make-gate 会阻断。
    p.add_argument("--allow-unverified", dest="allow_unverified", action="store_true",
                   help="continue：**逃生口**——允许在已有手工自报历史后继续用手工 "
                        "--p0/--p1/--p2（会登记 blocker 事件、快照标 source=manual_unverified，"
                        "make-gate 阻断；默认不允许）")
    # ── v3.20.0 B：Loop A 批次门参数 ─────────────────────────────────────
    p.add_argument("--files", default="",
                   help="batch-open：本批将改动的文件（逗号分隔，先过 loop_a.scope/forbidden_paths）")
    p.add_argument("--batch", default="", help="batch-*：批次 id（默认 b<时间戳>）")
    p.add_argument("--regression", default="",
                   help="batch-close：已跑回归项（逗号分隔；缺一即不收批，"
                        "取自 harness.yaml#loop_a.regression_required）")
    # ── 任务F·病灶②：回归实测证据（声明 vs 实测分列）─────────────────────
    p.add_argument("--regression-evidence", dest="regression_evidence", default="",
                   help="batch-close：**实测**回归证据 JSON 路径（{\"suites\": "
                        "[{\"suite\": ..., \"rc\": 0, \"duration_s\": ...}]}）——"
                        "与 --regression（**声明**）分列落账：证据齐备且全绿 ⇒ "
                        "confirmed=true；某项 rc≠0 ⇒ exit 1；套件名对不上 ⇒ exit 2；"
                        "未提供 ⇒ 放行但 confirmed 降级为 false（confirmed_reason="
                        "no_regression_evidence）")
    # ── B20：batch-gc 参数（批次历史压缩，显式触发）───────────────────────
    p.add_argument("--keep", type=int, default=0,
                   help="batch-gc：closed 批次保留数（默认取 yaml#loop_a.batch_history_keep，缺省 20）")
    p.add_argument("--drop-open", dest="drop_open", default="",
                   help="batch-gc：显式废弃的误开批次 id（逗号分隔；标记 abandoned 留痕，不静默删）")
    p.add_argument("--dry-run", dest="dry_run", action="store_true",
                   help="batch-gc：只打印压缩计划，不落状态")
    # ── v3.20.0 C：Loop B 判据动作参数 ────────────────────────────────────
    p.add_argument("--n", type=int, default=1,
                   help="retrieval：本次检索次数（累加到本轮，超 "
                        "loop_b.budgets.retrieval_budget_per_round 即停）")
    p.add_argument("--lint-json", dest="lint_json", default="",
                   help="delta：ooxml_lint --json 报告（供 GEO-003 新增重叠判定）")
    p.add_argument("--geo-baseline", dest="geo_baseline", default="",
                   help="geo-baseline：几何基线模板 .pptx（登记进 Loop B 状态，"
                        "供 gate 自动注入 lint）")
    p.add_argument("--out", default="",
                   help="defaults：由 loop_b.defaults 生成 intake 待确认模板并落盘"
                        "（所有条目 status=suggested，须逐项请用户确认后改 confirmed）")
    p.add_argument("--check-refs", dest="check_refs", action="store_true",
                   help="defaults：默认档引用的包内文件有缺失即 exit 1（防引用悬空）")
    # ── v3.20.0 D6：图像类图注条目（add-item --caption）───────────────────
    p.add_argument("--read-log", dest="read_log", default="",
                   help="add-item --caption：图像判读记录（delta_gate."
                        "image_caption_requires_reading=true 时必填）")
    p.add_argument("--elements", default="",
                   help="add-item --caption：已给的图注要素（逗号分隔；缺项按 "
                        "delta_gate.caption_missing_element_policy 显式挂账）")
    p.add_argument("--caption", action="store_true",
                   help="add-item：本条目是**图像类图注**（触发判读留痕 + 要素挂账）")
    p.add_argument("--kind", default="", help="block：阻塞类型（capability/evidence/...）")
    p.add_argument("--note", default="", help="人读备注（batch-open 时作批次主题）")
    p.add_argument("--path", help="check-path：待写入的目标路径（越界校验）")
    p.add_argument("--force", action="store_true", help="start/add-item：允许覆盖既有记录")
    _ws(p)
    p.set_defaults(func=cmd_loop)

    # ── v3.21.0：洞察载体（多专家单载体）─────────────────────────────
    p = sub.add_parser("insights",
                       help="v3.21.0 洞察载体：多专家围绕同一份给定内容的洞察与设计"
                            "汇入同一份载体（唯一事实源）")
    p.add_argument("action", choices=["init", "add", "merge", "verify", "render", "freeze"],
                   help="init=登记目标集 / add=合并分片 / merge=合并全部分片 / "
                        "verify=结构校验+冲突检出 / render=轮报投影 / freeze=算 digest 冻结")
    p.add_argument("--task-id", dest="task_id", default="",
                   help="任务 ID（决定 RUN_DIR：<工作区>/.harness-runs/<task_id>）")
    p.add_argument("--target", default="",
                   help="init：目标标识（page 形态=稳定页面 ID 如 s12；"
                        "module 形态=教学知识模块/章节级标识）")
    p.add_argument("--kind", default="",
                   help="init：目标种类 page|module（module 严格指教学知识模块/章节，"
                        "不是任意文本片段——管家节点已裁决）")
    p.add_argument("--part", default="", help="add：成员写的分片 JSON 路径")
    _ws(p)
    p.set_defaults(func=cmd_insights)

    a = ap.parse_args()
    sys.exit(run_command(a))


def run_command(a):
    """执行子命令并统一处理运行期异常 → 写 trace 事件 error。

    v3.17.0 B3-2 新增（**error 事件**是 yaml 声明的 12 个事件里最后一个零产出的）。
      此前 harness 抛异常 = 栈打到 stderr 就没了，trace 里查不到"哪一步炸了"
      ⇒ 编排现场无法复盘。现在统一在此捕获：写一条 error 事件（带子命令名、
      argv、异常类型与消息），再按既有语义返回退出码 4（运行错误——非课件质量，
      不得当作红灯打回成员，见 harness.yaml#gate_exit_codes）。

    抽成独立函数（而不是内联在 main 里）的原因：**可测**——
    异常路径若只在 __main__ 里，就没有任何测试能覆盖它（这正是本包反复吃亏的
    "不可达路径"型缺陷）。
    """
    try:
        return a.func(a)
    except SystemExit:
        raise
    except TraceTaskIdMissing:
        # ⚠ v3.28.9（C1-c / R10）：**必须排除并冒泡**——
        #   若把它捕获成 error 事件 ⇒ 而 error 若也在拒写名单里
        #   ⇒ _trace_error → _trace 拒写 → raise → 再被捕获 ⇒ **无限递归**。
        #   语义：这是「归因缺失」的**显式拒绝**，不是运行错误 ⇒
        #   不写 error 事件，直接上抛给调用方（退出码语义见调用处）。
        raise
    except BaseException as e:
        try:
            cfg, _ = load_cfg()
            w = wkspace(a)
            fn = getattr(a, "func", None)
            exc_name = type(e).__name__
            _trace_error(w, cfg, "error", "harness",
                         {"command": getattr(fn, "__name__", "?") if fn else "?",
                          "argv": sys.argv[1:], "exception": exc_name,
                          "message": str(e)[:500]})
            # ── B13：沙箱类错误的降级提示（诊断 P-断2）──────────────────
            # Brokered host 沙箱限制（mkdir/写盘被拒）此前只留裸 traceback，
            # 用户不知道"换个环境就能跑"。识别为平台沙箱类 ⇒ 输出操作指引，
            # 并把归类提示写进 stderr（trace 的 argv/exception 已够归因）。
            sandbox_markers = ("Brokered host", "sandbox",
                               "Operation not permitted")
            is_sandbox = (exc_name == "PermissionError"
                          or any(m in str(e) for m in sandbox_markers))
            if is_sandbox:
                print("ℹ 该错误疑似 **平台沙箱限制**（命令需要写工作区外的路径或"
                      "执行受控操作）。处置建议：\n"
                      "  ① 在系统终端直接运行同一命令（沙箱外）：\n"
                      f"     cd {Path.cwd()} && python3 scripts/{Path(sys.argv[0]).name} "
                      + " ".join(sys.argv[1:]) + "\n"
                      "  ② 或授权本会话的沙箱豁免后重试。\n"
                      "  （trace 已记录该次失败：exception=" + exc_name + "）",
                      file=sys.stderr)
        except Exception:
            pass    # trace 写失败不得掩盖原始异常
        import traceback as _tb
        print(f"⛔ harness 运行异常：{type(e).__name__}: {e}", file=sys.stderr)
        _tb.print_exc()
        return 4


if __name__ == "__main__":
    # v3.31.3 方案B：CLI 退出约定唯一化——main() 内部自行 sys.exit，
    # 此处统一为 sys.exit(main())（零行为差异，且兼容未来 main 返回 int 的场景）。
    sys.exit(main())
