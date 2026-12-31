#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mirror_sync.py — 仓库根 ⇄ 分发镜像 的安全同步器（v3.27.0 · L-7）

══════════════════════════════════════════════════════════════════════
为什么需要这个文件（三次真实事故）：
  ① **删除传播**：有人用了 `rsync -a --delete` ⇒ 仓库根的删除被**传播**到镜像
     ⇒ `settings.json` 一次丢失（根因是宿主 ExpertPluginService 删除该文件，见 INSTALL.md FAQ）。
  ② **自复制**：有人忘了排除 `packages` ⇒ rsync 把镜像目录**同步进它自己**
     ⇒ 产出嵌套的 `packages/packages/vet-med-ppt-team/`（5.6MB 污染）。
  ③ **忘记同步**：改完包根没同步 ⇒ 根与镜像内容漂移（曾出现镜像差集 1 个文件）。

本脚本把上述「人工纪律」固化成代码，要点：
  · **默认 dry-run**：只打印「将要做什么 + 差异清单」，**不写任何文件**。
    —— 这是铁律（对齐既有 `release-sync.sh` 约定：dry-run 默认，`--confirm` 才真推）。
  · **排除清单硬编码**在本文件里，不靠调用方记得传参数。
    ★ `packages` 在清单内 ⇒ **不可能**自复制（事故 ② 结构性封死）。
  · **默认不做删除传播**：镜像多出来的文件只**报告**，不删。
    —— 只有显式 `--prune` 才会删，且逐条列出待删文件供人工确认。
  · **同步前自动备份**：将被覆盖的文件先备份到 `packages/.mirror_backups/<时间戳>/`。
    —— 镜像漂移意味着镜像里可能有根上不存在的内容，覆盖会丢东西。
    —— 备份按时间戳名只保留最新 5 份（MIR-F5），超出自动清理；`--no-backup-prune` 可显式关闭。
  · **同步后逐文件校验**：用 `diff -q` 比对根与镜像，打印「零差异」或差异清单。

用法：
    python3 scripts/mirror_sync.py                 # dry-run（默认，不写任何文件）
    python3 scripts/mirror_sync.py --confirm       # 真正执行同步
    python3 scripts/mirror_sync.py --prune         # 额外允许删除镜像多出的文件
    python3 scripts/mirror_sync.py --no-backup-prune  # 关闭备份目录自动清理（默认保留最新 5 份）
    python3 scripts/mirror_sync.py --pkg-root DIR  # 指定包根（默认由脚本位置推导）

退出码：
    0 = 成功（dry-run 且完全无差异；或已同步且「必须修的差异」已清零）
    1 = 存在差异且未同步（dry-run 发现差异 ⇒ CI 可据此发现漂移）
    2 = 用法/环境错误（包根不存在等）

⚠ 「差异」分两类，性质不同（贯穿全文）：
  · **必须修**（根有镜像无 / 内容不同）⇒ 同步会修好 ⇒ 修完即清零。
  · **镜像多出**（镜像有根无）⇒ 默认**不删**（纪律：不做删除传播）
    ⇒ 它会一直存在 ⇒ dry-run 仍报 rc=1（这是**如实报告**，不是失败）。
"""

import argparse
import filecmp
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# ───────────────────────────────────────────────────── 排除清单（硬编码）
#: 目录/文件排除模式。语义与 rsync `--exclude` 一致：按** basename **匹配，
#: 即「任意层级」出现该名字就排除（`rsync --exclude=packages` 也是这个语义）。
#:
#: ★ `packages` 是**最关键**的一条：镜像位于 `<包根>/packages/<包名>/`，
#:   若不排除它，rsync/本脚本会把镜像同步进它自己 ⇒ 嵌套 `packages/packages/`
#:   （事故 ②）。它在清单里 ⇒ 事故 ② 结构性不可能复发。
#: ★ `vetmed-iso*` 对齐 v3.26.0 补的 .gitignore 规则（隔离副本残留）。
#:
#: ⚠ 这些是**同步**层面的排除（不进入镜像）。
#:   `.workbuddy` 是运行时 trace 目录，不该进分发包。
EXCLUDE_PATTERNS = (
    ".git",
    "__pycache__",
    ".pytest_cache",
    "*.pyc",
    ".DS_Store",
    ".workbuddy",
    "packages",
    "vetmed-iso*",
    # ── 2026-11-04：外部并行写入者污染隔离 ──
    # `02-design/` 是 Agent Harness 专家团的工作产物目录（P1 设计阶段），
    #   属**另一个任务**的落点，不属本专家包结构 ⇒ 不进分发镜像。
    #   与 `.gitignore` 的口径保持一致（两边都排 ⇒ 不会「git 收了但镜像没有」
    #   或「镜像有但 git 没有」的漂移）。
    "02-design",
    # `03-code/` 同理：本批（2026-11-04）的 coder 产出物落点
    #   （改动说明 / 交付说明等过程文档），属**工作产物**而非分发内容。
    #   ⚠ 口径必须与 `.gitignore` 一致（.gitignore 已含 `03-code/`）
    #   ⇒ 否则会漂移出「git 收了但镜像有」（过程文档进分发包）。
    "03-code",
    # ── 2026-11-23：外部并行写入者（Agent Harness 专家团 / CLI 工具链）运行时目录 ──
    # 实测：跑一次 SOP 后 dry-run 报「需新增 363 个」，逐条核对几乎全是
    #   `.harness-kb/`（断点状态）、`.omc/`（会话缓存）、`.remember/`（记忆快照）、
    #   `receipts/`（工具签名回执）——均属本机运行状态，不是分发内容。
    # ⚠ 与普通运行时目录的区别：`.omc/` / `.remember/` 只被**用户级**
    #   ~/.config/git/ignore 忽略，本同步器看不到 gitignore ⇒ 不在此硬编码，
    #   一次 `--confirm` 就会把 363 个本机状态文件塞进分发镜像（比漏同步更严重）。
    # 口径与 02-design/03-code 一致：两边都排，避免「git 收了但镜像没有」的漂移。
    ".harness-kb",
    ".omc",
    ".remember",
    # r10 实战（D10）：tpa workspace_mgr 的课件基准快照（inspect/verify 时
    # 在仓库根生成 .snapshots/<课件>/）被 --confirm 同步进镜像包，收批后人工
    # 双清——本条防复发。
    ".snapshots",
    # r11 评审（MIR-F2，P1）：.gitignore:45 已把 .harness-runs/ 定性为运行时
    # 目录（harness.py 在 <workspace>/.harness-runs/<task_id>/ 落盘），*.tmp
    # 同为 gitignore:20 临时件——git 不收、镜像全收 = 永久漂移，与 .snapshots
    # 同型。补双排（D10 用例同批验证）。
    ".harness-runs",
    "*.tmp",
    # ── 2026-12-26（r2）：Ralph loop / 桌面端运行时目录 ──
    # `.claude/ralph-loop.local.md`（loop 自指状态）与 `logs/`——本机运行状态，
    #   不是分发内容。与 `.gitignore` 的 `.claude/` 同口径（两边都排，防漂移）。
    ".claude",
    "receipts",
)

#: ★ v3.28.0：版本迭代机制的**运行时状态**目录（相对包根）。
#:
#: ★★ v3.28.0 收尾修正（实测踩坑，第 6 个真缺陷的连带项）：
#:   策略真源已从 `.versionctl/config.json` **上移**到
#:   `config/version-policy.yaml`（入库 ⇒ 跨版本存活），
#:   `.versionctl/` 退化为**纯运行时状态**（本地副本 + 日志 + 归档区 + 自举锚点）
#:   且**整体 gitignored**。
#:
#:   ⇒ 故此处的路径级排除也必须**整体排除 `.versionctl`**：
#:     否则镜像里会带上「自举锚点里的控制面副本」与本机 journal
#:     ⇒ ① 分发包泄漏本机操作痕迹 ② 镜像与版本层口径漂移。
#:
#: ★ 与 .gitignore 的口径必须严格一致：
#:   .gitignore 排 `.versionctl/`（整体）
#:   ⇒ 同步层与版本层看到的是同一批文件 ⇒ 不会出现「git 收了但镜像没有」
#:      或「镜像有但 git 没有」的漂移。
#:
#: ⚠ 策略真源 `config/version-policy.yaml` **不受此排除影响**
#:   （它在 `config/` 下，正常同步进镜像）。
EXCLUDE_REL_PATHS = (
    ".versionctl",
)

#: v3.31.4 方案A（B1.2）：从「目录级排除」里**重新纳入**的文件清单（相对包根）。
#: `run_regression.py` 是 8 套件回归的唯一执行器 + 证据生成器，其证据格式
#: 必须随发布版本化 ⇒ 纳入 tracked 与镜像（与 .gitignore 的三段例外链口径一致）。
#: ⚠ 与 .gitignore 口径必须严格一致 ⇒ 不会出现「git 收了但镜像没有」的漂移。
REINCLUDE_REL_FILES = (
    ".workbuddy/run_regression.py",
)

#: 镜像目录名（相对于包根）：`packages/<包名>/`。
#: 默认与包根同名；可用 `--mirror-name` 覆盖。
DEFAULT_MIRROR_NAME = "vet-med-ppt-team"

#: 备份目录名（相对于包根的 `packages/` 下）：`packages/.mirror_backups/<时间戳>/`。
BACKUP_DIRNAME = ".mirror_backups"

#: 镜像目录名在**包根内**的父目录名。
MIRROR_PARENT = "packages"

#: 备份目录名的时间戳格式（`<YYYYMMDD-HHMMSS>`）：**只认这种名字** =
#:   本脚本自己建的备份目录（MIR-F5 护栏①：非此格式的条目一律不删）。
BACKUP_TS_RE = re.compile(r"^\d{8}-\d{6}$")

#: 备份目录保留份数（MIR-F5 · 用户裁定方案 A，N=5）。
BACKUP_KEEP_DEFAULT = 5

#: 子进程探测超时（秒）——与 ensure_settings 侧 `git rev-parse` 的 timeout=30 同口径。
#: ⚠ ENS-F7：无 timeout ⇒ 慢网/大仓挂死体检；超时属「探测受阻」，必须显式判红。
GIT_LS_TREE_TIMEOUT_S = 30
DIFF_QUERY_TIMEOUT_S = 30


# ───────────────────────────────────────────────────── 基础工具
def is_excluded(name: str) -> bool:
    """该** basename **是否命中排除清单。

    语义与 rsync `--exclude` 一致：按 basename 匹配 ⇒ 任意层级同名都排除。
    """
    return any(fnmatch.fnmatch(name, pat) for pat in EXCLUDE_PATTERNS)


def is_excluded_rel(rel_path: str) -> bool:
    """该**相对路径**是否命中路径级排除清单（v3.28.0）。

    语义与 rsync `--exclude-from` 的路径规则一致：
    目录前缀匹配 ⇒ 该目录**整棵**不进镜像。

    ⚠ v3.28.0 实测踩坑：这里**不能用** `lstrip("./")` ——
      `str.lstrip` 按**字符集**剥离，不是按前缀 ⇒ ".versionctl/archive"
      会变成 "versionctl/archive"（**开头的点被吃掉**）
      ⇒ 路径级排除静默失效 ⇒ 归档区照样进镜像。
      ⇒ 必须用精确的「去 `./` 前缀」写法。
    """
    p = str(rel_path).replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    p = p.lstrip("/")
    for pat in EXCLUDE_REL_PATHS:
        if p == pat or p.startswith(pat + "/"):
            return True
    return False


def is_reincluded(rel_path: str) -> bool:
    """该相对路径是否属于「目录级排除但文件级重新纳入」的例外（v3.31.4）。

    ⚠ 仅对 `.workbuddy` 这类**目录级排除**生效；`.git`/`__pycache__` 等
    basename 级排除不设例外（它们在任何位置都不该进镜像）。
    """
    p = str(rel_path).replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    p = p.lstrip("/")
    return p in REINCLUDE_REL_FILES


def is_excluded_path(rel_path: str) -> bool:
    """该**相对路径**是否整体命中排除规则（逐路径判定，MIR-F3）。

    语义：**任一**路径组件命中 basename 排除清单 ⇒ 整条路径被排除
    （与 iter_files 的目录剪枝一致：排除目录本身 ⇒ 其下文件也排除）；
    另含路径级排除 EXCLUDE_REL_PATHS（`.versionctl/...`）。
    ⚠ REINCLUDE_REL_FILES 的例外不在这里判定——调用方须先用 is_reincluded() 放行。
    """
    p = str(rel_path).replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    p = p.lstrip("/")
    if not p:
        return False
    if any(is_excluded(part) for part in p.split("/")):
        return True
    return is_excluded_rel(p)


def iter_files(root: Path):
    """遍历 root 下所有「应同步」文件，返回 {相对路径: 绝对路径}。

    排除清单在**任意层级**生效（目录剪枝 + 文件过滤）；
    路径级排除（v3.28.0）额外按**相对路径**剪枝。
    """
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        # 目录剪枝：被排除的目录整棵不进（`.git`/`packages`/`__pycache__`…）
        # v3.31.4（B1.2）：若某目录下有「文件级重新纳入」的例外（run_regression.py），
        #   则该目录入口本身要保留进入（只剪它的其它子内容）——否则 os.walk
        #   根本不会走到例外文件所在目录，例外永不生效。
        dirnames[:] = [d for d in dirnames
                       if not is_excluded(d)
                       or any(r.startswith(str((Path(dirpath) / d).relative_to(root)).replace("\\", "/") + "/")
                              for r in REINCLUDE_REL_FILES)]
        # ★ 路径级剪枝（v3.28.0）：`.versionctl/archive` / `.versionctl/journal`
        for d in list(dirnames):
            rel = str((Path(dirpath) / d).relative_to(root))
            if is_excluded_rel(rel):
                dirnames.remove(d)
        for fn in filenames:
            if is_excluded(fn):
                continue
            full = Path(dirpath) / fn
            rel = full.relative_to(root)
            rel_str = str(rel).replace("\\", "/")
            # v3.31.4（B1.2）：上面对例外目录剪枝做了放行（让 os.walk 能走到
            #   .workbuddy/run_regression.py），但那同时把整目录的子文件放行了。
            #   这里在**文件级**补精确闸门：路径中任一父目录组件命中 basename
            #   排除（.workbuddy/_logs/_inject/__pycache__…）⇒ 只有 REINCLUDE
            #   白名单里的文件才收，其余一律跳过（实测：不放行时 .workbuddy
            #   下 36 个运行时文件全进镜像，203→240）。
            parts = rel_str.split("/")[:-1]
            under_excluded_dir = any(is_excluded(p) for p in parts)
            if under_excluded_dir and not is_reincluded(rel_str):
                continue
            if is_excluded_rel(rel_str) and not is_reincluded(rel_str):
                continue
            out[rel_str] = full
    return out


def iter_dirs(root: Path):
    """遍历 root 下所有「应同步」的**目录**（相对路径集合）。

    仅用于删除传播后的空目录清理 ⇒ 必须与 iter_files 用同一套排除规则，
    否则会把根上存在、镜像上也不该动的空目录误删。
    """
    out = set()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not is_excluded(d)]
        # ★ 路径级剪枝（v3.28.0）：与 iter_files 保持同一套规则
        for d in list(dirnames):
            rel = str((Path(dirpath) / d).relative_to(root))
            if is_excluded_rel(rel):
                dirnames.remove(d)
        rel = Path(dirpath).relative_to(root)
        if str(rel) != ".":
            out.add(str(rel))
        for d in dirnames:
            out.add(str(rel / d) if str(rel) != "." else d)
    return out


def same_content(a: Path, b: Path) -> bool:
    """两个文件内容是否逐字节相同（不比元数据）。"""
    try:
        return filecmp.cmp(str(a), str(b), shallow=False)
    except OSError:
        return False


def _fmt_list(items, limit=20):
    """把路径列表格式化成可读文本（超量截断并给出总数）。"""
    items = sorted(items)
    if not items:
        return "    （无）"
    lines = [f"    - {p}" for p in items[:limit]]
    if len(items) > limit:
        lines.append(f"    …… 另有 {len(items) - limit} 个（未逐条列出）")
    return "\n".join(lines)


# ───────────────────────────────────────────────────── 差异计算
def compute_diff(src_root: Path, mirror_root: Path):
    """算出根与镜像的差异。

    返回 (missing, differing, extra)：
      · missing  —— 根有、镜像无 ⇒ 需新增
      · differing—— 两边都有但内容不同 ⇒ 需覆盖
      · extra    —— 镜像有、根无 ⇒ 「镜像多出的文件」（**默认不删**，只报告）
    """
    src = iter_files(src_root)
    dst = iter_files(mirror_root) if mirror_root.is_dir() else {}

    missing = []
    differing = []
    for rel, s in src.items():
        d = dst.get(rel)
        if d is None:
            missing.append(rel)
        elif not same_content(s, d):
            differing.append(rel)

    extra = [rel for rel in dst if rel not in src]
    return missing, differing, extra


# ───────────────────────────────────────────────────── 备份
def backup_files(mirror_root: Path, rels, backup_dir: Path):
    """把镜像中即将被覆盖/删除的文件复制到备份目录。

    返回实际备份的文件数。备份保留**相对路径结构**，便于人工比对与回滚。
    """
    if not rels:
        return 0
    n = 0
    for rel in sorted(rels):
        src = mirror_root / rel
        if not src.is_file():
            continue
        dst = backup_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(dst))
        n += 1
    return n


# ───────────────────────────────────────────────────── 备份保留（MIR-F5）
def prune_old_backups(backup_root: Path, keep: int = BACKUP_KEEP_DEFAULT):
    """只保留最新 `keep` 个「本脚本自己建的」备份目录，删除更旧的（MIR-F5）。

    返回 (removed, kept, skipped) 三个名字列表：
      · removed —— 已删除的旧备份目录名（升序）
      · kept    —— 保留的时间戳备份目录名（升序）
      · skipped —— 未被触碰的非备份条目（名字不合格式/非目录/符号链接）+ 删除失败的

    ⚠ 删除不可逆 ⇒ 三条硬护栏：
      ① 只删名字**严格**匹配 `<YYYYMMDD-HHMMSS>` 且是真目录（非符号链接）的条目
         —— `.mirror_backups/` 下人手放置的其他东西一律不碰；
      ② 按名字排序保留最新 keep 个（时间戳名的字典序 == 时间序）；
      ③ keep <= 0 ⇒ 视为关闭清理，不删任何东西（只回报现状供审计）。
    """
    if not backup_root.is_dir():
        return [], [], []
    ts_dirs, skipped = [], []
    for p in sorted(backup_root.iterdir(), key=lambda x: x.name):
        if p.is_dir() and not p.is_symlink() and BACKUP_TS_RE.match(p.name):
            ts_dirs.append(p)
        else:
            skipped.append(p.name)
    if keep <= 0:
        return [], [p.name for p in ts_dirs], skipped
    keep_dirs = ts_dirs[-keep:]
    removed = []
    for p in ts_dirs[:-keep]:
        try:
            shutil.rmtree(str(p))
            removed.append(p.name)
        except OSError:
            # 删不掉 ⇒ 如实并入 skipped（不静默、也不假装已删）
            skipped.append(p.name)
    return removed, [p.name for p in keep_dirs], sorted(skipped)


def _report_backup_prune(backup_root: Path, keep: int):
    """执行一次备份保留清理并打印可审计结果（删了几个 / 保留了哪些）。"""
    removed, kept, skipped = prune_old_backups(backup_root, keep)
    print(f"  备份保留：上限 {keep} 份 · 删除 {len(removed)} 个旧备份 · "
          f"保留 {len(kept)} 个：{', '.join(kept) if kept else '（无）'}")
    if removed:
        print(f"    已删除（不可逆）：{', '.join(removed)}")
    if skipped:
        print(f"    跳过/未处理（未删除）：{', '.join(skipped[:10])}"
              + (f" …… 另 {len(skipped) - 10} 项" if len(skipped) > 10 else ""))


# ───────────────────────────────────────────────────── 同步执行
def do_sync(src_root: Path, mirror_root: Path, missing, differing, extra,
            prune: bool, backup_root: Path, backup_keep=None):
    """真正执行同步。返回 (新增数, 覆盖数, 删除数, 备份目录 或 None)。

    `backup_keep`：None = 关闭备份目录清理；int = 同步写入镜像前把备份目录裁剪到
    最多保留 keep 份（MIR-F5：本轮新建的备份也计入保留集合 ⇒ 同步后总数 ≤ keep）。
    """
    ts = time.strftime("%Y%m%d-%H%M%S")
    backup_dir = backup_root / ts

    # ① 先备份「将被覆盖」的文件（镜像漂移时镜像里可能有根上没有的内容 ⇒ 覆盖会丢东西）
    to_backup = list(differing)
    if prune:
        to_backup += list(extra)
    n_backup = backup_files(mirror_root, to_backup, backup_dir)

    # ①b MIR-F5：备份有界（用户裁定方案 A · N=5）——在写入镜像**前**裁剪，
    #     本轮新建的备份已落盘 ⇒ 也计入保留集合（不会 5 份旧 + 1 份新 = 6 份）。
    if backup_keep is not None:
        _report_backup_prune(backup_root, backup_keep)

    # ② 新增 + 覆盖
    n_new = 0
    n_upd = 0
    for rel in missing:
        s = src_root / rel
        d = mirror_root / rel
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(s), str(d))
        n_new += 1
    for rel in differing:
        s = src_root / rel
        d = mirror_root / rel
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(s), str(d))
        n_upd += 1

    # ③ 删除传播（**仅在 --prune 显式开启时**；默认关闭 ⇒ 事故 ① 结构性封死）
    n_del = 0
    if prune:
        for rel in extra:
            d = mirror_root / rel
            if d.is_file():
                d.unlink()
                n_del += 1
        # 清理因删除而空掉的目录（从深到浅）
        # ⚠ 两条护栏：
        #   ① 不得删掉镜像根本身（否则下一轮同步会失去目标目录）；
        #   ② **不得**删掉「根上也存在」的空目录（那不是残留，是包内容的一部分）
        #      ⇒ 用同一套排除规则算出根侧目录集合，据此判别。
        src_dirs = iter_dirs(src_root)
        for dirpath, dirnames, filenames in os.walk(mirror_root, topdown=False):
            p = Path(dirpath)
            if p.resolve() == mirror_root.resolve():
                continue
            rel_dir = str(p.relative_to(mirror_root))
            if rel_dir in src_dirs:
                continue  # 根上也有 ⇒ 是包内容，不是残留
            if not dirnames and not filenames:
                try:
                    os.rmdir(dirpath)
                except OSError:
                    pass

    return n_new, n_upd, n_del, (backup_dir if n_backup else None)


# ───────────────────────────────────────────────────── 运行时残留检测
def find_runtime_residue(mirror_root: Path):
    """找出镜像里「本应被排除、却仍残留」的文件（相对路径列表）。

    ★★ v3.28.0 收尾修正（实测踩坑）：
      `--prune` 的删除传播只处理 `extra`（**受管文件集之外**）的项。
      但 `.versionctl/` 这类**被排除规则挡掉**的目录，其残留文件
      （例如上一轮同步留下的 `.versionctl/config.json`）**根本不在受管集里**
      ⇒ `--prune` **永远清不掉它们**
      ⇒ 旧版本内容会长期滞留在分发包里。

      —— 实测：`mirror_sync --prune` 输出「镜像多出 0 个」，
         但磁盘上 `packages/vet-med-ppt-team/.versionctl/config.json` 仍在。

      ⇒ 本函数**独立**于受管集，直接扫描镜像里的排除路径 ⇒ 找出残留。

    ★★ v3.32.0（MIR-F3）：旧实现只扫 EXCLUDE_REL_PATHS（`.versionctl`）——
      basename 级排除**目录**（`__pycache__` / `.pytest_cache` / `.workbuddy` /
      `.snapshots` / `.harness-runs` / `.omc` …）内部的残留对 prune / 残留扫描 /
      备份**全部不可见**：iter_files 在目录处整棵剪掉 ⇒ 既不在 extra，也不在本
      函数旧扫描范围 ⇒ `--purge-runtime` 永远清不掉。
      ⇒ 改为**逐路径判定**（is_excluded_path）：镜像里任一路径组件命中排除清单
        （且不是 REINCLUDE 例外）⇒ 记入残留。
    """
    residue = []
    if not mirror_root.is_dir():
        return residue
    for dirpath, _dirnames, filenames in os.walk(mirror_root):
        rel_dir = str(Path(dirpath).relative_to(mirror_root)).replace("\\", "/")
        if rel_dir == ".":
            rel_dir = ""
        for fn in filenames:
            rel = f"{rel_dir}/{fn}" if rel_dir else fn
            if is_reincluded(rel):
                continue          # `.workbuddy/run_regression.py` 按设计进镜像 ⇒ 非残留
            if is_excluded_path(rel):
                residue.append(rel)
    return sorted(residue)


# ───────────────────────────────────────────────────── 同步后校验
def verify_with_diff(src_root: Path, mirror_root: Path):
    """用 `diff -q` 逐文件校验根与镜像。

    返回 (差异分类, 受管文件数)。差异分类为 dict：
      · ``missing`` —— 根有、镜像无（**必须修**：镜像内容不全）
      · ``differing`` —— 两边都有但内容不同（**必须修**：镜像内容过期）
      · ``extra``   —— 镜像有、根无（**按默认纪律保留**：不删，只报告）

    ⚠ 三类差异性质不同 ⇒ 不能混为一谈：
      「必须修」的两类说明同步没做到位；
      「extra」在**默认模式**下是**预期结果**（纪律：默认不做删除传播）
      ⇒ 不能把它算成同步失败，否则默认模式永远无法「零差异」。
    """
    src = iter_files(src_root)
    dst = iter_files(mirror_root) if mirror_root.is_dir() else {}
    missing = []
    differing = []
    n = 0
    for rel, s in sorted(src.items()):
        d = dst.get(rel)
        if d is None:
            missing.append(rel)
            continue
        n += 1
        # 用系统 diff -q 做**独立于本脚本 copy 逻辑**的内容比对
        try:
            rc = subprocess.run(["diff", "-q", str(s), str(d)],
                                capture_output=True,
                                timeout=DIFF_QUERY_TIMEOUT_S).returncode
        except subprocess.TimeoutExpired:
            # ⚠ ENS-F7：超时属「探测受阻」⇒ **不得**洗成「一致」（假绿）；
            #   归入必须修的差异 ⇒ 调用方据此判红（rc=1）并提示人工复核。
            print(f"  ⚠ diff -q 超时（>{DIFF_QUERY_TIMEOUT_S}s）：{rel} "
                  f"—— 按差异判红（探测受阻不得洗成通过）", file=sys.stderr)
            differing.append(rel)
            continue
        if rc != 0:
            differing.append(rel)
    extra = sorted(rel for rel in dst if rel not in src)
    return {
        "missing": missing,
        "differing": differing,
        "extra": extra,
    }, n


# ───────────────────────────────────────────────────── 提交态一致性（供体检复用）
_PACKAGES_ROOT_SENTINEL = "_packages_root"


def _split_tree_records(raw, sha_pos=2):
    """把 `git ls-tree -r -z` / `git ls-files -s -z` 输出分桶为 (root_side, mirrors)。

    · 比对键是 **(mode, sha) 二元组**——r22 ENS-F4 漏检①：git 提交树记录 mode
      （100644 vs 100755），旧实现只取 sha ⇒ 同 blob 不同 mode 的提交态漂移
      不可见（可执行位丢失进发布）。
    · `sha_pos`：两种输出格式 sha 位置不同——
      ls-tree `<mode> <type> <sha>` ⇒ 2；ls-files `<mode> <sha> <stage>` ⇒ 1。
      （r22 落地时踩过：staged 比对误用 parts[2] 拿到 stage 常量 "0" ⇒
      两侧全同 ⇒ differing 恒空 = 又一种假绿。）
    · `packages/<file>`（**直下裸文件**，不属于任何镜像层）收进伪镜像
      `_PACKAGES_ROOT_SENTINEL`，以 (None, None) 占位 ⇒ 走通用比对自然落在
      extra（「镜像多出」=只报告不删口径）——r22 ENS-F4 漏检②：旧实现静默
      丢弃 ⇒ 容器污染不可见（r2 rsync 自复制事故即此家族的目录形态）。
    · ls-files 冲突态（stage≠0）会对同一路径输出多行 ⇒ 后行覆盖前行
      （本仓无冲突场景，不引入 unmerged 特判）。
    """
    root_side = {}
    mirrors = {}
    container = []
    for rec in raw.split("\0"):
        if not rec:
            continue
        meta, path = rec.split("\t", 1)
        parts = meta.split()
        key = (parts[0], parts[sha_pos])
        if path.startswith("packages/"):
            rest = path[len("packages/"):]
            name, _, rel = rest.partition("/")
            if rel:
                mirrors.setdefault(name, {})[rel] = key
            else:
                container.append(rest)
        else:
            root_side[path] = key
    if container:
        mirrors[_PACKAGES_ROOT_SENTINEL] = {p: (None, None) for p in container}
    return root_side, mirrors


def _diff_sides(root_side, mirrors):
    """通用根⇄侧比对：{镜像名: (missing, differing, extra)}。"""
    out = {}
    for name, mirror_side in mirrors.items():
        missing = sorted(set(root_side) - set(mirror_side))
        extra = sorted(set(mirror_side) - set(root_side))
        differing = sorted(
            k for k in set(root_side) & set(mirror_side)
            if root_side[k] != mirror_side[k])
        out[name] = (missing, differing, extra)
    return out


def git_committed_parity(repo_root: Path):
    """比较**提交态**（HEAD）的「根侧」与各「镜像侧」内容是否一致。

    自动发现镜像：提交树里凡是 ``packages/<子目录>/...`` 的都算镜像侧
    （不写死镜像名 ⇒ 换个目录名/多个镜像都能用）。

    返回 {镜像名: (missing, differing, extra)}；无镜像则返回 {}。
      · missing  —— 根有、镜像无（**必须修**）
      · differing—— 两边都有但内容不同（**必须修**）
      · extra    —— 镜像有、根无（镜像里的历史残留；**只报告不删**）

    ⚠ **为什么体检要查「提交态」而不是工作区**：
      工作区在「改包但还没同步镜像」的正常开发中间态里**必然**有差异
      （根侧改了、镜像还没跟）⇒ 用工作区比对会**常态性假红**。
      而提交态是**发布单元**：一旦提交了漂移的组合，说明那次发布就带上了漂移。
      ⇒ 提交态比对 = 零假红 + 仍能抓住真实事故（历史提交里确有 3 次漂移）。

    ⚠ 依赖 git ⇒ 非 git 仓库 / 无 HEAD 时返回 None（调用方应「不判定」而非判红）。
    """
    try:
        raw = subprocess.run(
            ["git", "-C", str(repo_root), "ls-tree", "-r", "-z", "HEAD"],
            capture_output=True,
            timeout=GIT_LS_TREE_TIMEOUT_S).stdout.decode(
                "utf-8", "surrogateescape")
    except subprocess.TimeoutExpired as e:
        # ⚠ ENS-F7：超时 = 探测受阻。**不得**静默回落 None —— 上层会把 None
        #   当成「非 git 仓库」而跳过（假绿）；显式抛出 ⇒ 上层 check_mirror_committed_parity
        #   的 except Exception 分支判红（沿用 r12 ENS-F1「探测受阻不得洗成通过」口径）。
        raise TimeoutError(
            f"git ls-tree 超时（>{GIT_LS_TREE_TIMEOUT_S}s）——探测受阻不得洗成通过"
        ) from e
    except OSError:
        return None
    if not raw:
        return None

    root_side, mirrors = _split_tree_records(raw)
    return _diff_sides(root_side, mirrors)


def git_staged_parity(repo_root: Path):
    """比较 **staged 态**（index）的「根侧」与各「镜像侧」——r22 ENS-F4 漏检③。

    ⚠ 为什么 HEAD 态之外还要比 index：HEAD 比对只能抓「已提交的漂移」；
      「两侧 add 完、还没 commit」的窗口里 HEAD 仍是旧的一致态 ⇒ commit 前
      的体检（收批门禁正落在这个窗口）看不到即将进入提交态的漂移 ⇒
      「可发布」结论超前于真实提交内容。index 是**下一次提交的正文**，
      比它 = 在漂移进入发布前拦住。

    ⚠ 防误伤（与 T9c 同理由）：仅工作区改动（未 add）不进 index ⇒ 不报；
      「改包但还没同步镜像」的正常开发中间态不假红。

    返回与 git_committed_parity 同构 {镜像名: (missing, differing, extra)}；
    index 无内容（刚 init / 全部已提交且无 staged）⇒ {}；
    git 不可用 ⇒ None（调用方按「探测受阻」处理，不洗成通过）。
    """
    try:
        raw = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "-s", "-z"],
            capture_output=True,
            timeout=GIT_LS_TREE_TIMEOUT_S).stdout.decode(
                "utf-8", "surrogateescape")
    except subprocess.TimeoutExpired as e:
        raise TimeoutError(
            f"git ls-files 超时（>{GIT_LS_TREE_TIMEOUT_S}s）——"
            f"探测受阻不得洗成通过"
        ) from e
    except OSError:
        return None
    if not raw:
        return {}
    root_side, mirrors = _split_tree_records(raw, sha_pos=1)
    # staged 语义＝「有 staged 差异才报告」：全空条目不出现在结果里
    #（HEAD 态不同——全空条目表示「有镜像且一致」，必须保留）。
    return {n: t for n, t in _diff_sides(root_side, mirrors).items()
            if t[0] or t[1] or t[2]}


# ───────────────────────────────────────────────────── 包根解析
def resolve_pkg_root(explicit=None) -> Path:
    """解析包根。

    优先级：`--pkg-root` 显式参数 > 环境变量 `VETMED_MIRROR_PKG_ROOT`
            > 由脚本自身位置推导（`<包根>/scripts/mirror_sync.py` → `<包根>`）。

    ⚠ **禁硬编码绝对路径** ⇒ 默认值只由 `__file__` 推导。
    ⚠ 可注入 ⇒ 自动化测试能在临时沙盒里跑（绝不碰生产 `packages/`）。
    """
    if explicit:
        return Path(explicit).expanduser().resolve()
    env = os.environ.get("VETMED_MIRROR_PKG_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    return Path(__file__).resolve().parent.parent


def _guess_mirror_name(root: Path) -> str:
    """推断镜像目录名。

    优先取 `packages/` 下**唯一**存在的子目录名（跟随实际布局，不写死）；
    没有或多个 ⇒ 回落到默认名。
    ⚠ 回落到默认名而不是报错：镜像还没建出来时，也应能报「需新增 N 个文件」。
    """
    pkg_dir = root / MIRROR_PARENT
    if pkg_dir.is_dir():
        subs = [d.name for d in pkg_dir.iterdir()
                if d.is_dir() and not d.name.startswith(".")]
        if len(subs) == 1:
            return subs[0]
    return DEFAULT_MIRROR_NAME


# ───────────────────────────────────────────────────── 主流程
def main(argv=None, pkg_root=None) -> int:
    """主入口。

    `pkg_root` 参数可注入包根（测试用沙盒）；CLI 走 `--pkg-root`。
    """
    ap = argparse.ArgumentParser(
        prog="mirror_sync.py",
        description="仓库根 ⇄ 分发镜像 的安全同步器（默认 dry-run，不写任何文件）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "退出码：\n"
            "  0 = 成功（dry-run 且完全无差异；或已同步且「必须修的差异」已清零）\n"
            "  1 = 存在差异且未同步（dry-run 发现差异 ⇒ CI 可发现漂移）\n"
            "  2 = 用法/环境错误\n"
            "\n"
            "⚠ 「差异」分两类，性质不同：\n"
            "  · 必须修（根有镜像无 / 内容不同）⇒ 同步会修好\n"
            "  · 镜像多出（镜像有根无）  ⇒ 默认**不删**（--prune 才删）⇒ 仍在 ⇒ rc=1\n"
        ),
    )
    ap.add_argument("--confirm", action="store_true",
                    help="真正执行同步（默认 dry-run：只报告，不写任何文件）")
    ap.add_argument("--prune", action="store_true",
                    help="额外允许删除「镜像多出的文件」（默认关闭；关闭时只报告不删）")
    ap.add_argument("--purge-runtime", action="store_true",
                    help="清理镜像里「本应被排除却仍残留」的运行时文件"
                         "（如 .versionctl/）—— --prune 清不掉它们，"
                         "因为它们根本不在受管文件集里")
    ap.add_argument("--no-backup-prune", action="store_true",
                    help=f"关闭备份目录自动清理（默认开启：.mirror_backups/ 按时间戳"
                         f"只保留最新 {BACKUP_KEEP_DEFAULT} 份，其余删除）——"
                         f"需要人工接管备份时显式加此开关")
    ap.add_argument("--pkg-root", default=None,
                    help="指定包根（默认由脚本位置推导；也可用环境变量 "
                         "VETMED_MIRROR_PKG_ROOT）")
    ap.add_argument("--mirror-name", default=None,
                    help=f"镜像目录名（默认 {DEFAULT_MIRROR_NAME}）")
    args = ap.parse_args(argv)

    root = resolve_pkg_root(args.pkg_root or pkg_root)
    if not root.is_dir():
        print(f"✗ 包根不存在：{root}", file=sys.stderr)
        return 2

    mirror_name = args.mirror_name or _guess_mirror_name(root)
    mirror_root = root / MIRROR_PARENT / mirror_name
    backup_root = root / MIRROR_PARENT / BACKUP_DIRNAME

    mode = "确认执行" if args.confirm else "预演（dry-run）"
    print("=" * 66)
    print(f"镜像同步 · {mode}")
    print("=" * 66)
    print(f"包根（源）  ：{root}")
    print(f"镜像（目标）：{mirror_root}")
    print(f"排除清单    ：{', '.join(EXCLUDE_PATTERNS)}")
    print(f"删除传播    ：{'开启（--prune）' if args.prune else '关闭（默认·仅报告不删）'}")
    print(f"备份保留    ："
          f"{'关闭（--no-backup-prune）' if args.no_backup_prune else f'最多 {BACKUP_KEEP_DEFAULT} 份（超出自动清理）'}")
    print()

    missing, differing, extra = compute_diff(root, mirror_root)

    print(f"【差异清单】新增 {len(missing)} 个 / 内容不同 {len(differing)} 个 / "
          f"镜像多出 {len(extra)} 个")
    print()
    print("  需新增（根有·镜像无）：")
    print(_fmt_list(missing))
    print()
    print("  需覆盖（两边都有·内容不同）：")
    print(_fmt_list(differing))
    print()
    print("  镜像多出（镜像有·根无）：")
    print(_fmt_list(extra))
    if extra and not args.prune:
        print("    ↑ 默认**不做删除传播**（--prune 未开启 ⇒ 只报告、不删）。")
        print("      若确认这些文件确实该删，请显式加 --prune 重跑。")
    print()

    # ── ★ 运行时残留（被排除规则挡掉、却仍留在镜像里的文件）
    #   ★★ `--prune` 清不掉它们（不在受管集里）⇒ 需独立检测与清理。
    residue = find_runtime_residue(mirror_root)
    print(f"  运行时残留（应被排除却仍在镜像）：{len(residue)} 个")
    print(_fmt_list(residue))
    if residue:
        print("    ↑ 这类文件**不在受管文件集里** ⇒ `--prune` 清不掉。")
        print("      需显式加 `--purge-runtime` 才会清理。")
    print()

    if not args.confirm:
        print("─" * 66)
        print("预演模式：未写入任何文件。确认无误后加 --confirm 真正执行。")
        total = len(missing) + len(differing) + len(extra) + len(residue)
        if total:
            print(f"结论：存在 {total} 处差异（rc=1，便于 CI 发现漂移）。")
            return 1
        print("结论：根与镜像零差异，无需同步（rc=0）。")
        return 0

    # ── 真正执行
    print("─" * 66)
    print("开始同步……")
    # ⚠ MIR-F4：主同步路径（备份/复制/删除）可能中途抛 OSError ⇒ 必须显式报错并
    #   **非零退出**——绝不能让半新半旧的镜像假装成功。为何不做自动回滚：
    #   回滚本身要再写磁盘（同一故障盘上可能同样失败）、会抹掉人工同时段的改动，
    #   且「已备份旧内容在 backup_root」已足以人工恢复 ⇒ 选「明确报错 + 非零 rc」。
    try:
        n_new, n_upd, n_del, backup_dir = do_sync(
            root, mirror_root, missing, differing, extra,
            prune=args.prune, backup_root=backup_root,
            backup_keep=None if args.no_backup_prune else BACKUP_KEEP_DEFAULT)
    except OSError as e:
        print(f"✗ 同步中断：{type(e).__name__}: {e}", file=sys.stderr)
        print("   ⚠ 镜像可能处于「半新半旧」状态（已完成的写入未回滚）——**这不是成功**。",
              file=sys.stderr)
        print(f"   → 处置：排除磁盘/权限故障后重跑 `--confirm`；被覆盖的旧文件"
              f"已尽力备份在 {backup_root} 下的时间戳目录。", file=sys.stderr)
        return 1
    # ── 运行时残留清理（**独立于 --prune**；先备份再删）
    n_purge = 0
    if args.purge_runtime and residue:
        ts = time.strftime("%Y%m%d-%H%M%S")
        pdir = backup_root / ts
        # ★★ 收尾修正（实测踩坑）：备份目录**必须先建**。
        #   漏建 ⇒ `shutil.copy2` 抛 FileNotFoundError ⇒ 被 `except OSError`
        #   **静默吞掉** ⇒ 文件**没删也没报错** ⇒ 残留永远清不掉，
        #   而用户看到的是「命令成功」⇒ **静默失败**（最坏的一类缺陷）。
        #   —— 实测：沙盒里 `backup_root` 不存在 ⇒ D7d 判红。
        pdir.mkdir(parents=True, exist_ok=True)
        purge_failed = []
        for rel in residue:
            f = mirror_root / rel
            if not f.is_file():
                continue
            try:
                bak = pdir / rel
                bak.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(f), str(bak))
                f.unlink()
                n_purge += 1
            except OSError as e:
                # ★ 失败**必须显式报告** ⇒ 不得静默吞（否则用户以为清干净了）
                purge_failed.append((rel, str(e)))
        # 清理空目录
        for dirpath, dirnames, filenames in os.walk(mirror_root, topdown=False):
            p = Path(dirpath)
            if p.resolve() == mirror_root.resolve():
                continue
            if not dirnames and not filenames:
                try:
                    os.rmdir(dirpath)
                except OSError:
                    pass
        if n_purge:
            print(f"  运行时残留已清理 {n_purge} 个（备份：{pdir}）")
        if purge_failed:
            print(f"  ⚠ 有 {len(purge_failed)} 项残留清理失败（**已保留原文件**）：")
            for rel, err in purge_failed[:10]:
                print(f"     {rel}：{err}")
            if len(purge_failed) > 10:
                print(f"     …… 另有 {len(purge_failed) - 10} 项")
    print(f"  新增 {n_new} 个 / 覆盖 {n_upd} 个 / 删除 {n_del} 个")
    if backup_dir:
        print(f"  备份目录：{backup_dir}")
    else:
        print("  （无文件被覆盖/删除 ⇒ 无需备份）")
    print()

    # ── 同步后校验（用 diff -q 逐文件比对）
    print("【同步后校验】（diff -q 逐文件比对）")
    cats, n_checked = verify_with_diff(root, mirror_root)
    must_fix = cats["missing"] + cats["differing"]
    if must_fix:
        print(f"  ✗ 仍有 {len(must_fix)} 处必须修的差异：",
             file=sys.stderr)
        if cats["missing"]:
            print("    仅根有（镜像缺）:")
            print(_fmt_list(cats["missing"]))
        if cats["differing"]:
            print("    内容不同（镜像过期）:")
            print(_fmt_list(cats["differing"]))
        print()
        print("结论：同步后校验未通过（rc=1）。")
        return 1

    if cats["extra"]:
        # ⚠ 默认模式下这属于**预期**：纪律要求「默认不做删除传播」
        print(f"  ✓ 根侧受管文件零差异（{n_checked} 个逐字节一致）")
        print(f"  ⚠ 镜像多出 {len(cats['extra'])} 个文件（按默认纪律**保留未删**）：")
        print(_fmt_list(cats["extra"]))
        print("    ↑ 若确认这些文件该删，用 `--confirm --prune` 重跑。")
        print()
        print("结论：同步完成，「必须修的差异」已清零；镜像多出项按默认纪律保留（rc=0）。")
        return 0
    print(f"  ✓ 零差异（{n_checked} 个受管文件逐字节一致）")
    print()
    print("结论：同步完成且校验零差异（rc=0）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
