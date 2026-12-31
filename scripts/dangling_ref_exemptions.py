#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dangling_ref_exemptions.py — 悬空脚本引用检查的**共享豁免单一源**（r17 ENS-F8）。

INPUT: 无（纯常量模块；两侧按路径加载，不依赖包内相对 import ⇒
       ensure_settings.py 与 check_contracts.py 都能用它，且不引入循环依赖）。
OUTPUT: 三组豁免规则 + 一个纯判定函数 `is_exempt_ref()`。
POS: 契约层（`scripts/check_contracts.py`）与体检层（`scripts/ensure_settings.py`
     第 17 项）**双轨**悬空引用检查的豁免口径唯一出处。

## 为什么要有这个模块（r17 ENS-F8 实证）

两条轨都在查「文档引用的脚本/路径是否真实存在」，但**各有各的豁免规则**：
  · 体检第 17 项：`known_external` 白名单（外部脚本登记）+ 跳过 `$`/`<` 前缀的
    变量/占位符路径 + 跳过 `~`/`/` 开头的绝对路径；
  · 契约 C8：`_FUTURE_MARKERS`（前瞻性引用：说「将来要建」）+
    `_QUOTE_MARKERS`（引述旧文本）+ 跳过含 glob（`*`）的路径。
两套规则**互不相通** ⇒ 同一份文档在两轨可能给出**不同结论** ⇒
「两轨都绿」并不能证明「无悬空引用」（其中一个洞就是另一个的盲区）。

## 统一口径（本模块给出的三条规则）

1. `EXTERNAL_SCRIPTS` —— 显式登记的**外部脚本**（不在本包 scripts/ 内但合法引用：
   联邦共享件、tpa 外部 skill、WorkBuddy 内置 skill 等）。登记 = 承认这是外部依赖。
   **按 basename 匹配**（登记项是文件名，不是全路径）——否则登记了也命中不了。
2. `LINE_MARKERS` —— **前瞻性引用**与**引述旧文本**的行级标记。该行说的不是
   「现在应存在的文件」⇒ 不判悬空。
3. `PLACEHOLDER_PREFIXES` / `GLOB_CHARS` —— **静态不可判定**的形态：
   shell 变量前缀（`$`）、尖括号占位符（`<`）、绝对路径前缀（`/`、`~`）、
   含 glob 通配（`*`）的路径 ⇒ 不判（它们本就是合法引用形态）。

⚠ **统一的是「豁免」，不是「判据」**：两轨扫描范围与判定形态仍各自不同
（第 17 项扫 agents/ + references/ + README/INSTALL，判「包内 scripts/ 无此文件」；
C8 扫 references/agents/config/scripts/.learnings + README/CHANGELOG，
判「相对包根不存在」）。本模块只保证**同一份豁免口径** ⇒ 消除「两轨结论互相矛盾」。
"""
from __future__ import annotations

import os

#: 显式登记的外部脚本（basename 集合）——见 ensure_settings 第 17 项原白名单。
#:   ⚠ 登记即「承认这是外部依赖」：新增外部依赖必须登记并在其 MD 标注来源。
EXTERNAL_SCRIPTS = frozenset({
    # v3.12.0：课程工作区脚本（agent MD 引用为「职责已被承接」的论据）
    "registry_rebuild.py", "repair_p0_v200.py",
    # 外部：WorkBuddy 内置 expert-manager skill
    "validate_expert.py",
    # v3.25.0：联邦共享件（**不随本包分发**，只存在于安装态/仓库结构下）——
    #   `assemble_spawn_prompt.py` 由 shared-core/ 提供，本包 scripts/ 下只有
    #   同名 shim（转发到 shared-core）⇒ 文档里引用 shared-core/ 下的真实文件
    #   是正确的，不是悬空引用。
    "assemble_spawn_prompt.py",
    # r2（2026-12-26）：teaching-pptx-architect（tpa）外部 skill 的脚本——
    #   引用出自 references/tpa-integration.md 的调用契约（§1 脚本清单），
    #   源码在 tpa skill 目录（<tpa>/scripts/），按任务书 §1 解耦原则
    #   **不进本包分发** ⇒ 属外部依赖，与 shared-core 同口径登记。
    "inspect_pptx.py", "pptx_common.py", "find_sources.py",
    "fetch_images.py", "render_diagram.py", "workspace_mgr.py",
    "build_pptx.py", "audit_pptx.py", "mcp_probe.py", "pptx_measure.py",
})

#: **前瞻性引用**标记：该行在说「将来要建的文件」，不是「现在应存在的文件」。
FUTURE_MARKERS = ("首次接单", "按需建", "待建", "将来", "尚未建立", "创建后",
                   "本域尚无", "原文依据见", "含 PDF 归档路径", "本地摘要文件",
                   "本地归档", "示例", "例如", "eg.", "如 `")

#: **引述旧文本**标记：该行在**转述旧文本**（如「初版注释写 xxx（已更正）」），
#:   提到的路径是「历史状态」，不是「当前应存在的文件」⇒ 不判。
QUOTE_MARKERS = ("初版", "更正", "此前写", "原为", "曾写", "旧注释",
                 "已改为", "改为「", "原写")

#: 两类行级标记的并集（单一源，两轨同读）。
LINE_MARKERS = tuple(FUTURE_MARKERS) + tuple(QUOTE_MARKERS)

#: 静态不可判定的前缀：shell 变量（`$`）、尖括号占位符（`<`）、绝对路径（`/`、`~`）。
PLACEHOLDER_PREFIXES = ("$", "<", "/", "~")

#: glob 通配字符（路径里含它 ⇒ 静态不可判定）。
GLOB_CHARS = ("*", "**")


def is_external_ref(ref, path_exists=None):
    """该引用是否属「已登记的外部脚本」。

    Args:
        ref: 引用串（裸文件名或带路径）
        path_exists: 可选回调 `path_exists(rel) -> bool`；给定且命中外部白名单时
            **仍以白名单为准**（外部脚本不在包内，路径本就不存在）。
    Returns: True = 已登记的外部脚本（豁免）
    """
    if not ref:
        return False
    base = os.path.basename(str(ref))
    if base in EXTERNAL_SCRIPTS:
        return True
    return False


def is_placeholder_ref(ref):
    """该引用是否属「静态不可判定的形态」（变量/占位符/绝对路径/glob）⇒ 不判悬空。"""
    if not ref:
        return False
    s = str(ref)
    if any(ch in s for ch in GLOB_CHARS):
        return True
    if s.startswith(PLACEHOLDER_PREFIXES):
        return True
    return False


def is_exempt_ref(ref, line=None):
    """综合豁免判定（单一源，两轨同读）。

    Args:
        ref: 引用串
        line: 该引用所在**行**文本（可省；给了则查行级标记）
    Returns: True = 豁免（不判悬空）
    """
    if is_placeholder_ref(ref):
        return True
    if is_external_ref(ref):
        return True
    if line:
        if any(k in line for k in LINE_MARKERS):
            return True
    return False
