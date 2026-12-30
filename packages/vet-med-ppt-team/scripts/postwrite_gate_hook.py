#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""postwrite_gate_hook.py — 写课件命令执行后的只读结构复验（r13 用户裁定④B）

INPUT: PostToolUse 的 stdin JSON（tool_name / tool_input.command / cwd）
OUTPUT: 静默 exit 0 —— 未命中写盘命令，或命中的课件复验**无 ERROR**
        stderr 告警 + exit 2 —— ① ooxml_lint exit 1（ERROR≥1）/ exit 2（zip 结构损坏）
                                ② **本次复验未覆盖全部目标**（超单次上限 / 超时间预算 /
                                   目标含 shell 展开静态无法确定）——「未覆盖 ≠ 通过」
POS: 插件 hooks/hooks.json 的 PostToolUse(matcher=Bash) 命令钩子。

纪律（与用户裁定逐条对齐）：
  · 只读——不写任何文件（含日志/报告），不执行被匹配的命令，只解析它的命令行；
  · 只告警——不阻断写回（PostToolUse 的 exit 2 只是把 stderr 回喂给 Claude；
    写盘早已发生，本钩子不做任何撤销动作）；
  · 判据 = ooxml_lint --level ERROR --no-geo（结构完整性；几何 GEO 组恒为 WARN 且耗时，
    hook 不判几何）；不用 verify_deck（--hours 必填且样本存在 ai_unfixable P0 噪声）；
  · **lint 退出码口径按裁定**：0/3/4 静默 exit 0（3=文件读不到、4=检查器异常，
    两者都不是「检出 ERROR」）；1/2 → stderr 告警 exit 2。
  · **hook 自身的覆盖缺口必须出声**（仓库铁律「探测受阻不得洗成通过」，r12 ENS-F1 同型）：
    超上限/超时/目标静态不可确定 ⇒ stderr 明示 + exit 2，绝不静默让人以为门禁跑过了。
    ⚠ 这三类是 hook 的覆盖缺口，不是 lint 退出码，不在裁定的「0/3/4 静默」范围内。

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
_SHELL_MAGIC = re.compile(r"[$*?`]|~")
# 脚本名 → (必须出现的 token, 禁止出现的 token, 取目标路径的选项)
RULES = {
    "deck_surgery.py": (("--apply",), (), "--deck"),
    "surgery_deck.py": ((), ("--dry-run",), "--base"),
    "inject_notes.py": ((), ("--dry-run",), "--base"),
    "template_migrate.py": (("migrate", "--confirm"), (), "--out"),
}


def _split(text):
    """punctuation-aware 分词（分隔符独立成 token）。引号不闭合 → ValueError。"""
    lex = shlex.shlex(text, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    return list(lex)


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


def _match(seg):
    """脚本须处于**命令位置**：段首直接执行，或紧跟在解释器之后（跳过 `-x` 选项）。

    返回 (脚本名, 规则) 或 None。**只认命令位置**——早期版本「段内任一 token 的 basename
    命中规则即可」会把 `--ref scripts/deck_surgery.py` 这类**参数**误当成命令（假阳性）。
    """
    if seg:
        b = os.path.basename(seg[0])
        if b in RULES:
            return b, RULES[b]
    for i, t in enumerate(seg):
        if not _INTERP.match(os.path.basename(t)):
            continue
        j = i + 1
        while j < len(seg) and seg[j].startswith("-"):
            j += 1
        if j < len(seg):
            b = os.path.basename(seg[j])
            if b in RULES:
                return b, RULES[b]
        break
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
    """按脚本的取参方式解析它会写的 .pptx（与各脚本自身解析口径一致）。"""
    if opt in ("--deck", "--out"):
        v = _opt_value(seg, opt)
        return [v] if v else []
    base = _opt_value(seg, "--base")
    if not base:
        return []
    base = _abs(base, cwd)
    rels = []
    lst = _opt_value(seg, "--decks")
    try:
        if lst:
            with open(_abs(lst, cwd), encoding="utf-8") as f:
                rels = [ln.strip() for ln in f if ln.strip()]
        else:
            with open(os.path.join(base, ".workbuddy", "deck_registry.json"),
                      encoding="utf-8") as f:
                rels = list(json.load(f)["decks"].keys())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
    return [os.path.join(base, str(rel)) for rel in rels]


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
    targets, seen = [], set()
    unresolved = []          # 静态无法确定的课件（shell 展开）
    for seg in _segments(tokens):
        if seg and os.path.basename(seg[0]) == _CD:
            if len(seg) > 1:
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
        for d in _targets(opt, seg, cur):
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
    uncovered = []          # 本次未覆盖的目标（原因 → 路径）
    t0 = time.monotonic()
    for i, p in enumerate(targets[:MAX_DECKS]):
        remain = BUDGET_S - (time.monotonic() - t0)
        if remain <= 0:
            uncovered.extend(("超出时间预算", q) for q in targets[i:MAX_DECKS])
            break
        rc, out = _lint(p, min(PER_DECK_TIMEOUT_S, remain))
        if rc is None:
            # 超时：不是「检出 ERROR」，但该课件**没验成** ⇒ 记未覆盖（不得当通过）。
            uncovered.append((out or "复验超时", p))
        elif rc in (1, 2):
            bad.append((p, rc, out))
        # rc 0/3/4 按裁定静默（3=文件读不到、4=检查器异常；都不是「检出 ERROR」）
    if len(targets) > MAX_DECKS:
        uncovered.extend(("超过单次上限", q) for q in targets[MAX_DECKS:])
    if unresolved:
        uncovered.extend(("目标含 shell 展开，静态无法确定", q) for q in unresolved)

    if not bad and not uncovered:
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
                f"[vet-med-ppt-team 写后门禁] 本次未复验到（{reason}）：{shown}{more}\n")
        sys.stderr.write(
            "[vet-med-ppt-team 写后门禁] 未覆盖 ≠ 通过——请对上述课件显式跑 "
            "python3 scripts/ooxml_lint.py <课件> --level ERROR。\n")
    sys.stderr.write("本次为只读复验（未修改任何文件、未执行被匹配的命令）；请先修复上述 ERROR 再继续。\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
