"""按局号配对比较两批 duel 回放（同一 seed-base 时 g<局号> 是同一盘）。

用法：
  python paired.py <回放目录A> <回放目录B> [--name 我方名字前缀]

输出每局胜负的配对表 + McNemar 精确检验。
"""
import collections
import math
import pathlib
import sys


def winner(path, mine):
    """返回 'A'（我方赢）、'B'（对手赢）、'D'（平）。"""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    names = {}
    last = None
    for ln in lines:
        if ln.startswith("PLAYER "):
            toks = ln.split()
            names[int(toks[1])] = toks[3]
        elif ln.startswith("S "):
            last = ln
    if last is None:
        return None
    parts = last.split("|")
    alive = []
    for i, blk in enumerate(parts[1:]):
        v = blk.split()
        if len(v) != 18:
            continue
        if v[0] == "1":
            alive.append(i)
    if len(alive) != 1:
        return "D"
    who = names.get(alive[0], "")
    return "A" if who.startswith(mine) else "B"


def main():
    a_dir, b_dir = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    mine_a = sys.argv[3] if len(sys.argv) > 3 else ""
    mine_b = sys.argv[4] if len(sys.argv) > 4 else mine_a
    ra = {p.name: winner(p, mine_a) for p in a_dir.glob("g*.txt")}
    rb = {p.name: winner(p, mine_b) for p in b_dir.glob("g*.txt")}
    keys = sorted(set(ra) & set(rb))
    both = collections.Counter()
    for k in keys:
        both[(ra[k], rb[k])] += 1
    n = len(keys)
    wa = sum(1 for k in keys if ra[k] == "A")
    wb = sum(1 for k in keys if rb[k] == "A")
    print(f"配对局数 {n}")
    print(f"  A 批胜率 {wa}/{n} = {wa / n:.1%}    B 批胜率 {wb}/{n} = {wb / n:.1%}"
          f"    差 {(wb - wa) / n:+.1%}")
    print("  配对表（行=A批，列=B批）：")
    for x in "ABD":
        row = "  ".join(f"{x}->{y}:{both[(x, y)]:4d}" for y in "ABD")
        print("    " + row)
    disc = both[("B", "A")] + both[("A", "B")]
    only_b = both[("B", "A")]         # A 批输、B 批赢（机制帮忙）
    only_a = both[("A", "B")]         # A 批赢、B 批输（机制帮倒忙）
    print(f"  只 B 胜 {only_b}，只 A 胜 {only_a}（变化局 {disc}）")
    if disc:
        p = 0.0
        for i in range(0, min(only_b, only_a) + 1):
            p += math.comb(disc, i)
        p = min(1.0, 2 * p / 2 ** disc)
        print(f"  McNemar 精确双尾 p = {p:.4f}")


if __name__ == "__main__":
    main()
