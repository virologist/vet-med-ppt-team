#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""postwrite_gate_hook.py — 写课件命令执行后的只读结构复验（r13 用户裁定④B）

INPUT: PostToolUse 的 stdin JSON（tool_name / tool_input.command / cwd）
OUTPUT: 静默 exit 0 —— 未命中写盘命令，或命中的课件复验**无 ERROR**
        stderr 告警 + exit 2 —— 三类「不得洗成通过」的情形，各带**各自的补救指引**：
        ① **检出问题**：ooxml_lint exit 1（ERROR≥1）/ exit 2（zip 结构损坏）
                      ⇒ 「复验未通过」+ linter 输出尾部 + 「修复上述 ERROR 再继续」
        ② **未执行复验**：超单次上限 / 超时间预算 / 目标或 --base/--decks/cd 含 shell 展开
                      （静态无法确定）⇒ 「本次未覆盖」+ 「未覆盖 ≠ 通过」+ 手工复验命令
        ③ **复验未完成**（已尝试但没取得可信结论）：exit 4（依赖缺失/检查过程崩溃/
                      检查器异常）· exit 3（目标在复验前已不存在）· 未知退出码（含信号
                      终止负值）· 复验超时/无法启动 · 复验器脚本缺失
                      ⇒ 「复验未完成 ≠ 通过」+（若有输出）linter 输出尾部（诊断依据）
                        + 按原因分类的补救指引
POS: 插件 hooks/hooks.json 的 PostToolUse(matcher=Bash) 命令钩子。

纪律（与用户裁定逐条对齐）：
  · 只读——不写任何文件（含日志/报告），不执行被匹配的命令，只解析它的命令行；
  · 只告警——不阻断写回（PostToolUse 的 exit 2 只是把 stderr 回喂给 Claude；
    写盘早已发生，本钩子不做任何撤销动作）；
  · 判据 = ooxml_lint --level ERROR --no-geo（结构完整性；几何 GEO 组恒为 WARN 且耗时，
    hook 不判几何）；不用 verify_deck（--hours 必填且样本存在 ai_unfixable P0 噪声）；
  · **lint 退出码口径**（r14 用户裁定：B2 改判）：
      0  = 复验通过 → 静默 exit 0；
      1/2 = 检出 ERROR / zip 损坏 → 告警 exit 2（**例外**：exit 2 但 stderr 是
            "can't open file" ⇒ 是解释器打不开脚本 ⇒ 归「复验未完成」，不是 zip 损坏）；
      **3/4/未知码/超时/无法启动/脚本缺失 = 没取得可信结论 → 「复验未完成」告警 exit 2**
      （此前 rc=4 静默 exit 0 ⇒ 复验根本没跑成却报「无告警」＝假绿；
        ooxml_lint.py:62-66 缺 lxml、:173-178 检查过程崩溃、:180-185 检查器异常
        fail-closed 三处来源同归此口径）；
  · **hook 自身的覆盖缺口必须出声**（仓库铁律「探测受阻不得洗成通过」，r12 ENS-F1 同型）：
    超上限/超时/目标静态不可确定/lint 运行错误/未知退出码 ⇒ stderr 明示 + exit 2，
    绝不静默让人以为门禁跑过了。**含 --base/--decks/cd 参数上的 shell 展开**
    （r13 存量假绿：`--base $PWD/c` 未展开时静默 exit 0，而真 shell 会展开并真的写盘）。

⚠ 选项语义对齐 argparse（否则口径漂移 ⇒ 假阳性/假阴性）：
  · **必须出现**的开关（--apply / --confirm / migrate 子命令）按 **argparse store_true
    口径**判「独立 token」——`--apply=1` 会被 argparse 判错 ⇒ 命令根本不会写盘 ⇒ 不必复验；
  · **禁止出现**的开关（--dry-run）按「出现即跳过」判，容忍 `--dry-run=true` 形态
    （宁可少告警，不制造假阳性）。
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import time

LINT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ooxml_lint.py")
MAX_DECKS = 25            # 单次最多复验的课件数（超出部分记「未覆盖」并明示）
BUDGET_S = 45.0           # 总时间预算（hooks.json timeout=60s，留余量）
PER_DECK_TIMEOUT_S = 30.0
MAX_DETAIL = 5            # 失败详情最多展开几份，其余只列路径
TAIL_CHARS = 1200
PUNCT = set("();<>|&")
_INTERP = re.compile(r"^(python[0-9.]*|py)$")
_WRAPPERS = {"bash", "sh", "zsh", "dash", "ksh"}
_CD = "cd"
_SHELL_MAGIC = re.compile(r"[$*?`~\[\]{}]")
# 脚本名 → (必须出现的 token, 禁止出现的 token, 取目标路径的选项)
RULES = {
    "deck_surgery.py": (("--apply",), (), "--deck"),
    "surgery_deck.py": ((), ("--dry-run",), "--base"),
    "inject_notes.py": ((), ("--dry-run",), "--base"),
    "template_migrate.py": (("migrate", "--confirm"), (), "--out"),
    # r39 ATOM-05：snapshot.py rollback <deck> <target> 是 .pptx 写盘路径（目标为位置参数）
    "snapshot.py": (("rollback",), (), "@pos1"),
}


def _logical_lines(text):
    """按**引号外**换行切逻辑行；`\\<换行>` 按 shell 语义删除并并入本行（r32 ATOM-01）。

    为什么先切行：shlex 把换行当空白 ⇒ `cd X\\npython3 … --apply` 被并成一段、
    cd 分支整段 `continue` 吞掉写盘命令 ⇒ 静默 fail-open（r32 对抗复核实测）。
    引号内换行原样保留（`bash -c "…\\n…"` 由 _segments 的 wrapper 分支再拆）。
    """
    text = text.replace("\r\n", "\n")
    lines, cur, quote = [], [], None
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if quote is None:
            if c == "\\" and i + 1 < n and text[i + 1] == "\n":
                i += 2                      # 续行：shell 删除反斜杠+换行
                continue
            if c == "\\" and i + 1 < n:
                cur.append(c); cur.append(text[i + 1]); i += 2; continue
            if c in ("'", '"'):
                quote = c; cur.append(c); i += 1; continue
            if c == "\n":
                lines.append("".join(cur)); cur = []; i += 1; continue
            cur.append(c); i += 1; continue
        cur.append(c)
        if quote == '"' and c == "\\" and i + 1 < n:
            cur.append(text[i + 1]); i += 2; continue
        if c == quote:
            quote = None
        i += 1
    if cur:
        lines.append("".join(cur))
    return lines


def _split(text):
    """punctuation-aware 分词（分隔符独立成 token；引号外换行 = 命令分隔符）。

    r32 ATOM-01：逐逻辑行分词，行间补 `;` 分隔 token（与 `&&`/`;` 同等地被
    `_segments` 切段）。引号不闭合 → ValueError（维持原契约）。
    """
    out = []
    for i, line in enumerate(_logical_lines(text)):
        if i:
            out.append(";")
        lex = shlex.shlex(line, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        out.extend(lex)
    return out


def _segments(tokens, depth=0):
    """按分隔符切段；`bash -c "…"` 的命令串再拆一层（≤2 层）。

    ⚠ 只对 **wrapper 的 -c 参数** 再切分——早期版本对「任何含空白的引号整串」都切，
      导致 `echo "python3 scripts/deck_surgery.py --apply"` 被当成真命令（假阳性）。
    """
    out, seg = [], []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t and all(c in PUNCT for c in t):
            if seg:
                out.append(seg)
            seg = []
            i += 1
            continue
        if (depth < 2 and os.path.basename(t) in _WRAPPERS
                and i + 2 < len(tokens) and tokens[i + 1].startswith("-")
                and "c" in tokens[i + 1]):
            # `bash -c "…"` / `zsh -lc "…"`：-c 与其它短选项合并（-lc/-ic）时同样适用
            try:
                sub = _split(tokens[i + 2])
            except ValueError:
                sub = []
            out.extend(_segments(sub, depth + 1))
            i += 3
            continue
        seg.append(t)
        i += 1
    if seg:
        out.append(seg)
    return out


_PREFIX_WORDS = {"env", "sudo", "time", "nohup", "command", "exec"}


def _cmd_index(seg):
    """命令词位置（r36 ATOM-04）：跳过 VAR=值 赋值与 env/sudo/time 等前缀词。

    只认**命令位置**的解释器——`echo python3 scripts/deck_surgery.py --apply`
    里的 python3 是 echo 的参数，不是命令（旧 _match 扫段内任意解释器 token ⇒ 假阳性）。
    """
    i = 0
    while i < len(seg):
        t = seg[i]
        bt = os.path.basename(t)
        if bt == "env":
            i += 1
            while i < len(seg) and (seg[i].startswith("-") or "=" in seg[i]):
                i += 1
            continue
        if "=" in t and not t.startswith("-"):
            i += 1
            continue
        if bt in _PREFIX_WORDS:
            i += 1
            continue
        break
    return i


def _match(seg):
    """脚本须处于**命令位置**：命令词 basename 在规则表，或命令词是解释器且其后
    紧跟脚本（跳过 `-x` 选项）。r36 ATOM-04：解释器只认命令位置（前缀词/赋值后）。

    返回 (脚本名, 规则) 或 None。**只认命令位置**——早期版本「段内任一 token 的 basename
    命中规则即可」会把 `--ref scripts/deck_surgery.py` 这类**参数**误当成命令（假阳性）。
    """
    if not seg:
        return None
    i = _cmd_index(seg)
    if i >= len(seg):
        return None
    b = os.path.basename(seg[i])
    if b in RULES:
        return b, RULES[b]
    if _INTERP.match(b):
        j = i + 1
        while j < len(seg) and seg[j].startswith("-"):
            j += 1
        if j < len(seg):
            b2 = os.path.basename(seg[j])
            if b2 in RULES:
                return b2, RULES[b2]
    return None


def _has(seg, flag):
    """选项是否出现（容忍 `--flag=value` 形态）——用于**禁止出现**的开关。"""
    return any(t == flag or t.startswith(flag + "=") for t in seg)


def _has_exact(seg, flag):
    """选项是否以**独立 token** 出现——argparse 的 store_true 动作（--apply/--confirm）
    只接受这种形态；`--apply=1` 会被 argparse 判错 ⇒ 该命令根本不会写盘。"""
    return flag in seg


def _opt_values(seg, opt):
    """取某选项的**全部**取值；argparse 同名选项取**末个**⇒这里也取末个。"""
    vals = []
    for i, t in enumerate(seg):
        if t == opt and i + 1 < len(seg):
            vals.append(seg[i + 1])
        elif t.startswith(opt + "="):
            vals.append(t[len(opt) + 1:])
    return vals


def _opt_value(seg, opt):
    vals = _opt_values(seg, opt)
    return vals[-1] if vals else None


def _abs(path, cwd):
    p = os.path.expanduser(path)
    if not os.path.isabs(p):
        p = os.path.join(cwd, p)
    return os.path.normpath(p)


def _magic(path):
    """目标路径是否含 shell 展开（$VAR / glob / ~ / 反引号）——静态无法确定实际文件。"""
    return bool(_SHELL_MAGIC.search(path or ""))


def _targets(opt, seg, cwd):
    """按脚本的取参方式解析它会写的 .pptx（与各脚本自身解析口径一致）。

    返回 (目标列表, 静态无法确定的原因 or None)。原因非 None ⇒ **一个目标都不可知**
    （例如 --base/--decks 里带 shell 展开）——此时必须出声说「没复验到」，
    绝不静默当「复验通过」（对抗审查 high/medium：r13 存量假绿，
    `--base $PWD/c` 未展开时静默 exit 0，而真 shell 会展开并真的写盘）。
    """
    if opt == "@pos1":
        # r39 ATOM-05：snapshot.py rollback <deck> <target> —— deck 为子命令后第 1 个
        # 位置参数（跳过 --workspace 等带值选项与其值）。
        k = None
        for i, t in enumerate(seg):
            if os.path.basename(t) == "snapshot.py":
                k = i
                break
        if k is None:
            return [], None
        vals, skip = [], False
        for t in seg[k + 1:]:
            if skip:
                skip = False
                continue
            if t.startswith("--"):
                if t in ("--workspace", "--max", "--keep", "--tag", "--trigger",
                         "--gate-exit"):
                    skip = True
                continue
            vals.append(t)
        if len(vals) >= 2 and vals[0] == "rollback":
            return [vals[1]], None
        return [], None
    if opt in ("--deck", "--out"):
        v = _opt_value(seg, opt)
        if not v:
            return [], None
        return [v], None
    base = _opt_value(seg, "--base")
    if not base:
        return [], None
    if _magic(base):
        return [], f"--base 含 shell 展开（{base}）"
    base = _abs(base, cwd)
    rels = []
    lst = _opt_value(seg, "--decks")
    if lst and _magic(lst):
        return [], f"--decks 清单路径含 shell 展开（{lst}）"
    try:
        if lst:
            with open(_abs(lst, cwd), encoding="utf-8") as f:
                rels = [ln.strip() for ln in f if ln.strip()]
        else:
            with open(os.path.join(base, ".workbuddy", "deck_registry.json"),
                      encoding="utf-8") as f:
                rels = list(json.load(f)["decks"].keys())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return [], None
    return [os.path.join(base, str(rel)) for rel in rels], None


def _lint(deck, timeout):
    """跑 ooxml_lint；返回 (rc, 合并输出)。超时/无法启动返回 (None, 原因)。"""
    try:
        p = subprocess.run([sys.executable, LINT, "--level", "ERROR", "--no-geo", deck],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "超时"
    except OSError as e:
        return None, f"无法启动 ooxml_lint：{e}"
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _linter_missing(out):
    """Python 解释器打不开脚本时也返回 exit 2（"can't open file … No such file"）——
    与「zip 结构损坏」同码但语义相反。别把「没验成」报成「检出缺陷」。"""
    text = (out or "").lower()
    return "can't open file" in text or "no such file or directory" in text


def main():
    raw = sys.stdin.read()
    if not raw.strip():
        return 0
    try:
        payload = json.loads(raw)
    except ValueError:
        return 0
    if not isinstance(payload, dict) or payload.get("tool_name") != "Bash":
        return 0
    ti = payload.get("tool_input")
    command = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(command, str) or not command.strip():
        return 0
    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not cwd:
        cwd = os.getcwd()
    try:
        tokens = _split(command)
    except ValueError:
        return 0

    # ---- 段内推进工作目录（`cd X && …` ⇒ 相对路径按 X 解析）----
    cur = cwd
    cwd_unknown = False       # `cd $DIR` ⇒ 工作目录静态不可确定 ⇒ 相对路径不可信
    targets, seen = [], set()
    unresolved = []          # 静态无法确定的目标（shell 展开）
    for seg in _segments(tokens):
        if seg and os.path.basename(seg[0]) == _CD:
            if len(seg) > 1:
                if _magic(seg[1]):
                    # `cd $DIR` ⇒ 目录静态不可确定 ⇒ 后续相对路径解析不可信
                    # （对抗审查 high：r13 存量假绿——真 shell 会展开并真的写盘）
                    unresolved.append(f"cd 目标含 shell 展开（{seg[1]}）")
                    cwd_unknown = True
                    continue
                cur = _abs(seg[1], cur)
            else:
                cur = os.path.expanduser("~")
            continue
        m = _match(seg)
        if not m:
            continue
        _, (need, forbid, opt) = m
        if any(not _has_exact(seg, f) for f in need) or any(_has(seg, f) for f in forbid):
            continue
        if cwd_unknown:
            unresolved.append(f"工作目录含 shell 展开，本段目标无法定位（{seg[0]}）")
            continue
        paths, why = _targets(opt, seg, cur)
        if why:
            unresolved.append(why)
            continue
        for d in paths:
            p = os.path.expanduser(d)
            if _magic(p):
                unresolved.append(d)
                continue
            p = _abs(p, cur)
            key = os.path.normcase(p)
            if key in seen:
                continue
            seen.add(key)
            if p.lower().endswith(".pptx") and os.path.isfile(p):
                targets.append(p)
    if not targets and not unresolved:
        return 0

    bad = []                # 复验出问题的（路径, rc, 输出）
    uncovered = []          # 本次**未执行**复验的目标（原因 → 路径）
    inconclusive = []       # 已尝试复验但**没取得可信结论**（原因 → 路径, 输出, kind）
    if not os.path.isfile(LINT):
        # 复验器脚本本身缺失 ⇒ Python 解释器会以 rc=2「can't open file」退出——
        # 那会被误读成「zip 结构损坏」（把「没验成」说成「检出缺陷」）。先自检。
        sys.stderr.write(
            f"[vet-med-ppt-team 写后门禁] 复验未完成（复验器脚本缺失：{LINT}）："
            f"本次**没有复验任何课件**——不是「无 ERROR」。\n")
        sys.stderr.write(
            "[vet-med-ppt-team 写后门禁] 复验未完成 ≠ 通过——请先修复复验器（确认 "
            "scripts/ooxml_lint.py 存在），再显式跑 "
            "python3 scripts/ooxml_lint.py <课件> --level ERROR --no-geo。\n")
        sys.stderr.write("本次为只读复验（未修改任何文件、未执行被匹配的命令）；"
                         "请先完成上述复验再继续。\n")
        return 2
    t0 = time.monotonic()
    for i, p in enumerate(targets[:MAX_DECKS]):
        remain = BUDGET_S - (time.monotonic() - t0)
        if remain <= 0:
            uncovered.extend(("超出时间预算", q) for q in targets[i:MAX_DECKS])
            break
        rc, out = _lint(p, min(PER_DECK_TIMEOUT_S, remain))
        if rc is None:
            # 超时/无法启动：不是「检出 ERROR」，但该课件**没验成** ⇒ 记「复验未完成」。
            reason = out or "复验超时"
            inconclusive.append((reason, p, "", "timeout"))
        elif rc == 2 and _linter_missing(out):
            # Python 解释器打不开脚本时也是 exit 2（不是 zip 损坏）——别把
            # 「没验成」报成「检出缺陷」（对抗审查 low）。
            inconclusive.append(("ooxml_lint 脚本无法执行（解释器打不开脚本）", p, out, "linter"))
        elif rc in (1, 2):
            bad.append((p, rc, out))
        elif rc == 3:
            # 课件在复验前已不存在（isfile 过滤与 lint 启动之间的竞态：文件可在这窗口
            # 被删/被 OneDrive 同步移走）⇒ 没验成 ⇒ 「复验未完成」，不得静默。
            inconclusive.append(("ooxml_lint exit 3：目标在复验前已不存在", p, out, "target"))
        elif rc == 4:
            # r14（用户裁定：B2 改判为告警）——ooxml_lint exit 4 = **它自己没跑成**。
            #   三处来源（ooxml_lint.py）：:62-66 缺 lxml 依赖 → sys.exit(4)；
            #   :173-178 检查过程崩溃 → return 4；:180-185 任一检查器异常 fail-closed
            #   → return 4（其契约明写「结果不可信…不得当作『0 ERROR 通过』放行」）。
            #   此前按裁定原文静默 exit 0 ⇒ 复验根本没跑成却报「无告警」＝假绿。
            #   改判：**「复验未完成」**——与超时/未知码同属「没验成」通道。
            inconclusive.append(
                ("ooxml_lint 运行错误 exit 4（依赖缺失 / 检查过程崩溃 / 检查器异常；"
                 "结果不可信，非课件质量结论）", p, out, "linter"))
        elif rc != 0:
            # 未枚举的退出码（含信号终止的负值，如 lxml C 扩展段错误 -11 / OOM -9）
            # ——同型 fail-open 残余缺口：落空分支即被洗成「通过」。一律「复验未完成」。
            inconclusive.append(
                (f"ooxml_lint 未知退出码 {rc}（既非通过也非已知失败码；"
                 f"负值＝被信号终止）", p, out, "linter"))
        # rc 0 = 复验通过（静默）。
    if len(targets) > MAX_DECKS:
        uncovered.extend(("超过单次上限", q) for q in targets[MAX_DECKS:])
    if unresolved:
        uncovered.extend(("目标含 shell 展开，静态无法确定", q) for q in unresolved)

    if not bad and not uncovered and not inconclusive:
        return 0

    for p, rc, out in bad[:MAX_DETAIL]:
        why = "退出码 1：ERROR≥1" if rc == 1 else "退出码 2：zip 结构损坏（PowerPoint 可能打不开）"
        sys.stderr.write(f"[vet-med-ppt-team 写后门禁] ooxml_lint 复验未通过（{why}）：{p}\n")
        tail = (out or "").strip()[-TAIL_CHARS:]
        if tail:
            sys.stderr.write("---- ooxml_lint --level ERROR 输出尾部 ----\n" + tail + "\n")
    if len(bad) > MAX_DETAIL:
        rest = "、".join(os.path.basename(x) for x, _rc, _o in bad[MAX_DETAIL:MAX_DETAIL + 5])
        more = len(bad) - MAX_DETAIL
        sys.stderr.write(
            f"[vet-med-ppt-team 写后门禁] ooxml_lint 复验未通过（另有 {more} 份）：{rest}"
            f"{'…' if more > 5 else ''}\n")
    if uncovered:
        by_reason = {}
        for reason, p in uncovered:
            by_reason.setdefault(reason, []).append(p)
        for reason, paths in by_reason.items():
            shown = "、".join(os.path.basename(x) for x in paths[:MAX_DETAIL])
            more = f"（另有 {len(paths) - MAX_DETAIL} 份）" if len(paths) > MAX_DETAIL else ""
            sys.stderr.write(
                f"[vet-med-ppt-team 写后门禁] 本次未覆盖（未执行复验·{reason}）：{shown}{more}\n")
        sys.stderr.write(
            "[vet-med-ppt-team 写后门禁] 未覆盖 ≠ 通过——这些课件**没有被复验过**；"
            "请对上述课件显式跑 python3 scripts/ooxml_lint.py <课件> --level ERROR --no-geo。\n")
    if inconclusive:
        by_reason = {}
        for reason, p, _out, _kind in inconclusive:
            by_reason.setdefault(reason, []).append(p)
        for reason, paths in by_reason.items():
            shown = "、".join(os.path.basename(x) for x in paths[:MAX_DETAIL])
            more = f"（另有 {len(paths) - MAX_DETAIL} 份）" if len(paths) > MAX_DETAIL else ""
            sys.stderr.write(
                f"[vet-med-ppt-team 写后门禁] 复验未完成（{reason}）：{shown}{more}\n")
        # 诊断依据必须带出来（对抗审查 B2/C2）：rc=1/2 都打印 linter 输出尾部，
        # 「没验成」若不带原因，用户只知道「失败」不知道「为何」——且**不是**课件有 ERROR。
        for _reason, p, out, _kind in inconclusive[:MAX_DETAIL]:
            tail = (out or "").strip()[-TAIL_CHARS:]
            if tail:
                sys.stderr.write(
                    f"---- ooxml_lint 输出尾部（{os.path.basename(p)}）----\n" + tail + "\n")
        # 补救指引**按原因分类**（对抗审查 low）：复验器自身故障 ≠ 目标不在原处 ≠ 超时。
        kinds = {k for _r, _p, _o, k in inconclusive}
        sys.stderr.write(
            "[vet-med-ppt-team 写后门禁] 复验未完成 ≠ 通过——这些课件**没有取得可信结论**"
            "（不是「无 ERROR」）。\n")
        if "linter" in kinds:
            sys.stderr.write(
                "  · 复验器自身没跑成 ⇒ 先按上面的报错排查复验器（缺 lxml：pip install lxml；"
                "检查器异常：看输出尾部里的检查器名；脚本缺失：确认 scripts/ooxml_lint.py 存在）。\n")
        if "target" in kinds:
            sys.stderr.write(
                "  · 目标在复验前已不在原处 ⇒ 确认写盘是否真的落盘（路径是否变了/被移走）。\n")
        if "timeout" in kinds:
            sys.stderr.write(
                f"  · 复验超时（单份 {PER_DECK_TIMEOUT_S:g}s / 总预算 {BUDGET_S:g}s）"
                "⇒ 加大预算或分批复验。\n")
        sys.stderr.write(
            "  修好后再显式跑 python3 scripts/ooxml_lint.py <课件> --level ERROR --no-geo。\n")
    # 收尾句：与 r13 保持字节一致（仅 bad 时），混合场景才拆分提示
    pending = bool(inconclusive or uncovered)
    if bad and not pending:
        sys.stderr.write("本次为只读复验（未修改任何文件、未执行被匹配的命令）；"
                         "请先修复上述 ERROR 再继续。\n")
    else:
        sys.stderr.write("本次为只读复验（未修改任何文件、未执行被匹配的命令）。\n")
        if bad:
            sys.stderr.write("请先修复上述 ERROR 再继续。\n")
        if pending:
            sys.stderr.write("请先完成上述复验再继续。\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
