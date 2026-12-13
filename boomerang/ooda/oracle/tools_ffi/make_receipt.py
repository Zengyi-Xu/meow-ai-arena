#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tools_ffi/make_receipt.py

常驻工具：从小黑回传的 RESULT/ 目录自动生成 RECEIPT.md 骨架。

用法:
    python3 tools_ffi/make_receipt.py <RESULT_DIR>

行为:
  1. 列出目录下全部文件（名 / 字节数 / 修改时间）。
  2. 若存在 DONE.txt / VERIFIED.txt，正则提取两遍数值与差值声明。
  3. 若存在 machine.txt，原样引用前 3 行。
  4. 若存在 bt_r1.txt / bt_r2.txt（JSON），解析头部 candidate/config/games_added。
  5. 与 VERIFIED 声明比对：声明中提到的文件是否都真实存在。
  6. 写出 RECEIPT.md（若已存在且含“终审结论”字样则跳过，不覆盖）。

约束: 纯标准库；对 RESULT 目录只读；仅写入 RECEIPT.md 一个文件；
      任何文件缺失/编码异常/JSON 损坏均容错，不抛栈。
"""

import json
import os
import re
import sys
from datetime import datetime

# ---------------------------------------------------------------- 常量

RECEIPT_NAME = "RECEIPT.md"
GUARD_MARK = "终审结论"

NUM_RE = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?![\w.])")

# 两遍数值：带标签的行
PASS_LABEL_RE = re.compile(
    r"(?:第\s*[一二12]\s*遍|pass\s*[-_]?\s*[12]|run\s*[-_]?\s*[12]|"
    r"round\s*[-_]?\s*[12]|一遍|二遍|两遍|first\s*pass|second\s*pass)",
    re.IGNORECASE,
)
# 差值声明
DIFF_RE = re.compile(
    r"(?:差值|差异|delta|diff|Δ|偏差|残差|误差|abs\s*diff)",
    re.IGNORECASE,
)
# 声明中提到的文件名（形如 xxx.txt / xxx.json / 路径片段）
MENTION_RE = re.compile(
    r"([A-Za-z0-9_][A-Za-z0-9_.\-/]*\.(?:txt|json|md|csv|log|yaml|yml|py|dat|bin))"
)

PASS_KEYS = ("candidate", "config", "games_added")


# ---------------------------------------------------------------- 工具函数

def read_text(path):
    """容错读取文本；失败返回 None。"""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except Exception:
        return None


def list_files(d):
    """返回 [(name, size, mtime_str)]，按名字排序；目录也列出并标注。"""
    rows = []
    try:
        names = sorted(os.listdir(d))
    except Exception as exc:
        return None, "无法列目录: %s" % exc
    for name in names:
        full = os.path.join(d, name)
        try:
            st = os.stat(full)
            size = st.st_size
            mt = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            kind = "dir" if os.path.isdir(full) else "file"
        except Exception:
            size, mt, kind = -1, "?", "?"
        rows.append((name, size, mt, kind))
    return rows, None


def extract_numbers(text):
    """从文本中抽取全部数值（字符串形式，保序去重）。"""
    if not text:
        return []
    seen, out = set(), []
    for m in NUM_RE.finditer(text):
        tok = m.group(0)
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def extract_pass_values(text):
    """
    提取两遍数值。
    返回 [(label, value_str, raw_line)]，尽量识别“第一遍/第二遍/pass1/pass2”。
    """
    hits = []
    if not text:
        return hits
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if PASS_LABEL_RE.search(s):
            nums = extract_numbers(s)
            # 去掉行首可能出现的序号型标签数字（如 "1." "2)"）
            label_m = PASS_LABEL_RE.search(s)
            label = label_m.group(0).strip() if label_m else "?"
            val = None
            for n in nums:
                # 跳过与标签重复的数字（如 "第1遍" 中的 1）
                if label and n.lstrip("+-") == label.lstrip("第遍 "):
                    continue
                val = n
                break
            hits.append((label, val if val is not None else "(无数值)", s))
    return hits


def extract_diff_claims(text):
    """提取差值声明行。"""
    out = []
    if not text:
        return out
    for line in text.splitlines():
        s = line.strip()
        if s and DIFF_RE.search(s):
            out.append(s)
    return out


def extract_mentions(text):
    """提取声明中提到的文件名（basename 去重，保序）。"""
    out = []
    if not text:
        return out
    for m in MENTION_RE.finditer(text):
        base = os.path.basename(m.group(1).strip())
        if base and base not in out:
            out.append(base)
    return out


def head_lines(text, n=3):
    if not text:
        return []
    lines = text.splitlines()
    return lines[:n]


def parse_bt_header(path):
    """
    解析 bt_r1.txt / bt_r2.txt 的 JSON 头部字段。
    返回 dict: {'ok': bool, 'error': str|None, 'fields': {...}, 'raw_head': str|None}
    """
    res = {"ok": False, "error": None, "fields": {}, "raw_head": None}
    text = read_text(path)
    if text is None:
        res["error"] = "读取失败"
        return res
    res["raw_head"] = text[:200]
    try:
        data = json.loads(text)
    except Exception as exc:
        res["error"] = "JSON 解析失败: %s" % exc
        return res
    if not isinstance(data, dict):
        res["error"] = "顶层不是 JSON 对象 (%s)" % type(data).__name__
        return res
    for k in PASS_KEYS:
        if k in data:
            v = data[k]
            if isinstance(v, (dict, list)):
                try:
                    res["fields"][k] = json.dumps(v, ensure_ascii=False, sort_keys=True)
                except Exception:
                    res["fields"][k] = repr(v)
            else:
                res["fields"][k] = str(v)
    res["ok"] = True
    return res


# ---------------------------------------------------------------- 渲染

def fmt_size(n):
    if n is None or n < 0:
        return "?"
    return "%d B" % n


def render(rows, done_txt, verified_txt, machine_txt, bt1, bt2, mentions, missing,
           dirpath, errors):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    present = set(name for name, _sz, _mt, _k in rows)
    L = []
    L.append("# RECEIPT — RESULT 目录回执骨架")
    L.append("")
    L.append("- 目录: `%s`" % dirpath)
    L.append("- 生成时间: %s" % now)
    L.append("- 生成工具: `tools_ffi/make_receipt.py`（自动骨架，终审由主代理填写）")
    L.append("")

    # 1. 文件清单
    L.append("## 1. 文件清单")
    L.append("")
    if rows is None:
        L.append("> 无法列出目录内容。")
    elif not rows:
        L.append("> 目录为空。")
    else:
        L.append("| # | 文件名 | 类型 | 字节数 | 修改时间 |")
        L.append("|---|--------|------|--------|----------|")
        for i, (name, size, mt, kind) in enumerate(rows, 1):
            L.append("| %d | `%s` | %s | %s | %s |" % (i, name, kind, fmt_size(size), mt))
        L.append("")
        L.append("合计 %d 项。" % len(rows))
    L.append("")

    # 2. 两遍数值
    L.append("## 2. 两遍数值 / 差值声明")
    L.append("")
    done_pass = extract_pass_values(done_txt)
    ver_pass = extract_pass_values(verified_txt)
    done_diff = extract_diff_claims(done_txt)
    ver_diff = extract_diff_claims(verified_txt)

    if done_txt is None and verified_txt is None:
        L.append("> 未找到 DONE.txt / VERIFIED.txt，两遍数值缺失。")
    else:
        all_pass = done_pass + [p for p in ver_pass if p not in done_pass]
        if all_pass:
            L.append("| 来源 | 标签 | 数值 | 原文 |")
            L.append("|------|------|------|------|")
            for label, val, raw in all_pass:
                src = "VERIFIED" if (label, val, raw) in ver_pass else "DONE"
                L.append("| %s | %s | %s | %s |" % (src, label, val, raw.replace("|", "\\|")))
        else:
            L.append("- 未识别到带标签的两遍数值行。")
        L.append("")
        diffs = []
        for tag, arr in (("DONE", done_diff), ("VERIFIED", ver_diff)):
            for d in arr:
                if d not in diffs:
                    diffs.append(d)
        if diffs:
            L.append("差值声明：")
            L.append("")
            for d in diffs:
                L.append("- %s" % d)
        else:
            L.append("- 未识别到差值声明行。")
        L.append("")
        dn = extract_numbers(done_txt)
        vn = extract_numbers(verified_txt)
        if dn or vn:
            L.append("原始数值抽取（供人工核对）：")
            L.append("")
            if dn:
                L.append("- DONE.txt: %s" % ", ".join(dn[:40]))
            if vn:
                L.append("- VERIFIED.txt: %s" % ", ".join(vn[:40]))
            L.append("")

    # 3. machine 要点
    L.append("## 3. machine 要点（machine.txt 前 3 行，原样引用）")
    L.append("")
    if machine_txt is None:
        L.append("> 未找到 machine.txt。")
    else:
        hl = head_lines(machine_txt, 3)
        if not hl:
            L.append("> machine.txt 为空。")
        else:
            L.append("```text")
            for line in hl:
                L.append(line)
            L.append("```")
    L.append("")

    # 4. bt_r1 / bt_r2
    L.append("## 4. bt_r1 / bt_r2 头部字段")
    L.append("")
    for tag, info in (("bt_r1.txt", bt1), ("bt_r2.txt", bt2)):
        L.append("### %s" % tag)
        L.append("")
        if info is None:
            L.append("- 文件不存在。")
            L.append("")
            continue
        if not info["ok"]:
            L.append("- 解析失败：%s" % info["error"])
            if info["raw_head"]:
                L.append("- 头部片段：")
                L.append("```text")
                L.append(info["raw_head"].strip()[:200])
                L.append("```")
            L.append("")
            continue
        if not info["fields"]:
            L.append("- JSON 有效，但未发现 candidate / config / games_added 字段。")
            L.append("")
        else:
            for k in PASS_KEYS:
                if k in info["fields"]:
                    v = info["fields"][k]
                    if len(v) > 300:
                        v = v[:300] + " …(截断)"
                    L.append("- `%s`: %s" % (k, v))
            L.append("")

    # 5. 声明比对
    L.append("## 5. VERIFIED 声明比对")
    L.append("")
    if verified_txt is None:
        L.append("> 未找到 VERIFIED.txt，无法比对声明文件。")
    elif not mentions:
        L.append("- VERIFIED.txt 中未识别到被声明的文件名。")
    else:
        L.append("| 声明文件 | 是否存在 |")
        L.append("|----------|----------|")
        for name in mentions:
            L.append("| `%s` | %s |" % (name, "是" if name in present else "**否**"))
        L.append("")
        if missing:
            L.append("- **缺失 %d 项**: %s" % (len(missing), ", ".join("`%s`" % m for m in missing)))
        else:
            L.append("- 声明中提到的文件全部存在。")
    L.append("")

    # 6. 异常标记
    L.append("## 6. 异常标记")
    L.append("")
    flags = []
    if rows is not None and not rows:
        flags.append("RESULT 目录为空")
    if done_txt is None:
        flags.append("缺少 DONE.txt")
    if verified_txt is None:
        flags.append("缺少 VERIFIED.txt")
    if machine_txt is None:
        flags.append("缺少 machine.txt")
    for tag, info in (("bt_r1.txt", bt1), ("bt_r2.txt", bt2)):
        if info is None:
            flags.append("缺少 %s" % tag)
        elif not info["ok"]:
            flags.append("%s 解析异常（%s）" % (tag, info["error"]))
    if missing:
        flags.append("VERIFIED 声明文件缺失: %s" % ", ".join(missing))
    if errors:
        flags.extend(errors)
    if not flags:
        L.append("- 无（自动检查未发现异常）。")
    else:
        for f in flags:
            L.append("- [ ] %s" % f)
    L.append("")

    # 7. 终审（留空）
    L.append("## 7. 终审结论")
    L.append("")
    L.append("<!-- 主代理在此填写终审结论；本行以下由 make_receipt.py 保留为空。 -->")
    L.append("")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- 主流程

def main(argv):
    if len(argv) < 2:
        sys.stderr.write("用法: python3 make_receipt.py <RESULT_DIR>\n")
        return 2

    dirpath = argv[1]
    if not os.path.isdir(dirpath):
        sys.stderr.write("错误: 目录不存在或不是目录: %s\n" % dirpath)
        return 2

    errors = []

    def p(name):
        return os.path.join(dirpath, name)

    done_txt = read_text(p("DONE.txt")) if os.path.exists(p("DONE.txt")) else None
    if os.path.exists(p("DONE.txt")) and done_txt is None:
        errors.append("DONE.txt 读取失败")
    verified_txt = read_text(p("VERIFIED.txt")) if os.path.exists(p("VERIFIED.txt")) else None
    if os.path.exists(p("VERIFIED.txt")) and verified_txt is None:
        errors.append("VERIFIED.txt 读取失败")
    machine_txt = read_text(p("machine.txt")) if os.path.exists(p("machine.txt")) else None
    if os.path.exists(p("machine.txt")) and machine_txt is None:
        errors.append("machine.txt 读取失败")

    bt1 = parse_bt_header(p("bt_r1.txt")) if os.path.exists(p("bt_r1.txt")) else None
    bt2 = parse_bt_header(p("bt_r2.txt")) if os.path.exists(p("bt_r2.txt")) else None

    rows, err = list_files(dirpath)
    if err:
        errors.append(err)
    present = set()
    if rows:
        present = set(n for (n, _s, _m, _k) in rows)

    mentions = extract_mentions(verified_txt)
    missing = [m for m in mentions if m not in present]

    # 覆盖保护
    receipt_path = p(RECEIPT_NAME)
    if os.path.exists(receipt_path):
        old = read_text(receipt_path)
        if old and GUARD_MARK in old:
            sys.stderr.write(
                "跳过: %s 已存在且含“%s”字样，不覆盖。\n" % (RECEIPT_NAME, GUARD_MARK)
            )
            return 0

    body = render(rows, done_txt, verified_txt, machine_txt, bt1, bt2,
                  mentions, missing, dirpath, errors)

    try:
        with open(receipt_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body)
    except Exception as exc:
        sys.stderr.write("错误: 写入 %s 失败: %s\n" % (receipt_path, exc))
        return 1

    sys.stdout.write("已生成 %s（%d 字节）\n" % (receipt_path, len(body.encode("utf-8"))))
    if errors:
        sys.stdout.write("提示: %d 项异常，见“异常标记”节。\n" % len(errors))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
