#!/usr/bin/env python3
# tools_ffi/analyze_darts.py
# 分析 DARTLOG：astra 实证闪避率 vs 模型覆盖是否系统性悲观
# 用法: python3 analyze_darts.py <dartlog文件>
import sys
import re
import statistics

KV_RE = re.compile(r'([A-Za-z_]\w*)=(-?\d+)')
EN_RE = re.compile(r'e(\d+)\s*((?:[A-Za-z_]\w*=-?\d+\s*)+)')

BUCKETS = [
    ("<2500", 0, 2500),
    ("2500-3500", 2500, 3500),
    ("3500-4500", 3500, 4500),
    ("4500-5500", 4500, 5500),
    (">=5500", 5500, None),
]
GRAZE_D = 300
DESIGN_LINE = 0.25


def parse_kv(s):
    return {k: int(v) for k, v in KV_RE.findall(s)}


def parse_enemies(s):
    out = {}
    for m in EN_RE.finditer(s):
        out[int(m.group(1))] = parse_kv(m.group(2))
    return out


def load(path):
    """返回 [(thr, dist, sp, minD, kill)]，minD 可能为 None。"""
    stacks = {0: [], 1: []}
    pairs = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if not line.startswith("DG "):
                continue
            try:
                left, _, right = line.partition("|")
                lkv = parse_kv(left)
                kind = "REL" if " REL " in left else ("RES" if " RES " in left else None)
                if kind is None or "thr" not in lkv or "t" not in lkv:
                    continue
                thr = lkv["thr"]
                if thr not in (0, 1):
                    continue
                if kind == "REL":
                    stacks[thr].append((lkv["t"], parse_enemies(right)))
                else:  # RES
                    res_en = parse_enemies(right)
                    hit = None
                    hm = re.search(r'\bhit=(-?\d+)', left)
                    if hm:
                        hit = int(hm.group(1))
                    rel = None
                    if stacks[thr]:
                        rel = stacks[thr].pop()  # 最近前一条 REL
                    # 逐敌段配对：优先同 index，否则退回 REL 首敌
                    rel_en = rel[1] if rel else {}
                    keys = list(res_en.keys()) or [0]
                    for k in keys:
                        re_seg = res_en.get(k) or {}
                        rr = rel_en.get(k) or (rel_en.get(0) if rel_en else None)
                        dist = rr.get("d") if rr else None
                        sp = rr.get("sp") if rr else None
                        minD = re_seg.get("minD")
                        kill = 1 if (hit is not None and hit != -1) else 0
                        pairs.append((thr, dist, sp, minD, kill))
            except Exception:
                continue
    return pairs


def bucket_of(d):
    if d is None:
        return None
    for label, lo, hi in BUCKETS:
        if d >= lo and (hi is None or d < hi):
            return label
    return None


def rate(k, n):
    return None if n == 0 else k / n


def fmt_rate(r):
    return "  n/a " if r is None else f"{r * 100:5.1f}%"


def fmt_med(v):
    return "  n/a" if v is None else f"{v:7.0f}"


def main():
    if len(sys.argv) < 2:
        print("usage: analyze_darts.py <dartlog>", file=sys.stderr)
        sys.exit(2)
    pairs = load(sys.argv[1])

    groups = {1: [], 0: []}
    for p in pairs:
        groups[p[0]].append(p)

    print("=" * 72)
    print("DARTLOG 分析：实证闪避率 vs 模型覆盖")
    print(f"配对样本: thr=1(astra) {len(groups[1])} 镖, thr=0(ours) {len(groups[0])} 镖")
    print("=" * 72)

    summary = {}
    for thr, name in ((1, "astra (thr=1)"), (0, "ours  (thr=0)")):
        rows = groups[thr]
        print()
        print(f"--- {name} ---")
        print(f"{'距离桶':<12}{'镖数':>6}{'kill':>6}{'kill率':>9}{'minD中位':>10}{'擦身(<300)':>12}")
        near_k = near_n = 0
        for label, lo, hi in BUCKETS:
            sel = [r for r in rows if bucket_of(r[1]) == label]
            n = len(sel)
            k = sum(r[4] for r in sel)
            mins = [r[3] for r in sel if r[3] is not None]
            med = statistics.median(mins) if mins else None
            graze = sum(1 for m in mins if m < GRAZE_D)
            print(f"{label:<12}{n:>6}{k:>6}{fmt_rate(rate(k, n)):>9}"
                  f"{fmt_med(med):>10}{graze:>8}/{n if n else 0:<3}")
            if hi is not None and hi <= 4500:
                near_k += k
                near_n += n
        r_near = rate(near_k, near_n)
        summary[thr] = r_near
        print(f"{'dist<4500':<12}{near_n:>6}{near_k:>6}{fmt_rate(r_near):>9}")

        # 速度分桶
        print()
        print(f"  目标速度分桶 kill 率 ({name}):")
        print(f"  {'速度':<10}{'镖数':>6}{'kill':>6}{'kill率':>9}")
        for lab, cond in (("sp=0 静止", lambda s: s == 0),
                          ("sp>0 移动", lambda s: s is not None and s > 0)):
            sel = [r for r in rows if r[2] is not None and cond(r[2])]
            n = len(sel)
            k = sum(r[4] for r in sel)
            print(f"  {lab:<10}{n:>6}{k:>6}{fmt_rate(rate(k, n)):>9}")

    print()
    print("=" * 72)
    print("判据对照（DESIGN.md 确诊线：dist<4500 桶 kill 率 >= 25%）")
    for thr, name in ((1, "astra"), (0, "ours")):
        r = summary[thr]
        verdict = "n/a" if r is None else ("达标(>=25%)" if r >= DESIGN_LINE else "未达标(<25%)")
        print(f"  {name:<6} dist<4500 kill率 = {fmt_rate(r).strip()}  -> {verdict}")
    print("=" * 72)


if __name__ == "__main__":
    main()
