"""对手是怎么瞄的？（用回放反推投掷者的瞄准超前量）

对每一次"某人被某人的镖打死"，我们能从回放里拿到：
  - 出镖帧 r、出镖位置 R、去程方向 u（单位向量，回放里就是 vx vy/1000）
  - 我们（被打的人）在 r-off 帧的位置 P 和速度 V
假设投掷者用的是"看到的那一帧位置 + 速度 × L"，那么他瞄的点是 aim = P + V*L，
预期方向是 (aim - R)。比较它和 u 的夹角，网格搜 (off, L) 取夹角最小的组合。

用法：
    python aim_law.py <回放目录> [--name 前缀] [--who enemy|me]
"""
import argparse
import collections
import glob
import math
import os

ALIVE, X, Y, VX, VY, FACE, ST, TIMER, AX, AY, CD, EXPOSE, KILLS, MSG, VIS, DEAD_T, CAUSE, KILLER = range(18)
DST, DX, DY, DVX, DVY, DLEFT, DAGE = range(7)


def parse(path):
    cfg, frames = {}, []
    with open(path, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("CFG "):
                for kv in ln[4:].split():
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        try:
                            cfg[k] = int(v)
                        except ValueError:
                            pass
            elif ln.startswith("S "):
                parts = ln.split("|")
                t = int(parts[0].split()[1])
                people, darts = [], []
                for blk in parts[1:]:
                    v = [int(x) for x in blk.split()]
                    if len(v) == 18:
                        people.append(v)
                    elif len(v) == 7:
                        darts.append(v)
                frames.append((t, people, darts))
            elif ln.startswith("PLAYER "):
                toks = ln.split()
                frames.append(("name", int(toks[1]), toks[3]))
    names = {}
    states = []
    for f in frames:
        if f[0] == "name":
            names[f[1]] = f[2]
        else:
            states.append(f)
    return cfg, names, states


def release_frame(states, owner, death_t):
    """返回 (帧号, 帧) ：这一帧里 owner 的镖刚变成 out。"""
    prev = None
    last = None
    for i, (t, people, darts) in enumerate(states):
        if t > death_t:
            break
        st = darts[owner][DST]
        if prev is not None and st == 1 and prev != 1:
            last = i
        prev = st
    return last


def angle_between(ax, ay, bx, by):
    na = math.hypot(ax, ay)
    nb = math.hypot(bx, by)
    if na < 1e-9 or nb < 1e-9:
        return 180.0
    c = max(-1.0, min(1.0, (ax * bx + ay * by) / (na * nb)))
    return math.degrees(math.acos(c))


def analyse(path, mine, who):
    cfg, names, states = parse(path)
    if len(names) != 2:
        return []
    out = []
    for i, (t, people, darts) in enumerate(states):
        if t == 0:
            continue
        for q in range(len(people)):
            p = people[q]
            if p[ALIVE] or p[CAUSE] != 1 or p[KILLER] < 0 or p[KILLER] >= len(people):
                continue
            k = p[KILLER]
            victim_is_mine = names[q].startswith(mine)
            if (who == "enemy") != victim_is_mine:
                continue  # who=enemy: 我们被打死; who=me: 我们打死别人
            ri = release_frame(states, k, t)
            if ri is None or ri + 1 >= len(states):
                continue
            r, rp, rd = states[ri]
            if rd[k][DST] != 1:
                continue
            R = (rd[k][DX], rd[k][DY])
            u = (rd[k][DVX], rd[k][DVY])
            if u[0] == 0 and u[1] == 0:
                continue
            best = None
            for off in range(3, 9):
                j = i - off
                if j < 0:
                    continue
                _, pp, _ = states[j]
                if q >= len(pp):
                    continue
                P = (pp[q][X], pp[q][Y])
                V = (pp[q][VX], pp[q][VY])
                if math.hypot(V[0], V[1]) < 100:
                    continue
                for L in range(0, 19):
                    aim = (P[0] + V[0] * L, P[1] + V[1] * L)
                    d = (aim[0] - R[0], aim[1] - R[1])
                    err = angle_between(d[0], d[1], u[0], u[1])
                    if best is None or err < best[2]:
                        best = (off, L, err)
            if best is None:
                continue
            rng = math.hypot(people[q][X] - R[0], people[q][Y] - R[1])
            flight = max(1, int(rng / 850))
            out.append(dict(L=best[1], off=best[0], err=best[2], rng=rng, flight=flight,
                            m=best[1] - best[0]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--name", default="control")
    ap.add_argument("--who", choices=["enemy", "me"], default="enemy")
    a = ap.parse_args()
    files = (sorted(glob.glob(os.path.join(a.target, "g*.txt")))
             if os.path.isdir(a.target) else [a.target])
    rows = []
    for p in files:
        try:
            rows += analyse(p, a.name, a.who)
        except Exception:  # noqa: BLE001
            pass
    if not rows:
        print("no samples")
        return
    n = len(rows)
    good = [r for r in rows if r["err"] < 6.0]
    print(f"样本 {n} 次（其中 {len(good)} 次能被'位置+速度×L'解释到 6° 以内 = "
          f"{len(good) * 100.0 / n:.0f}%）")
    if good:
        hist = collections.Counter(r["m"] for r in good)
        print("可辨识量 m = L - off（以出镖那一步为基准的超前步数；恒速时 off/L 互相抵消）：")
        for m in sorted(hist):
            bar = "#" * int(hist[m] * 60.0 / len(good))
            print(f"  m={m:3d}  {hist[m] * 100.0 / len(good):5.1f}%  {bar}")
        ms = sorted(r["m"] for r in good)
        print(f"  m 中位数 {ms[len(ms) // 2]}   平均 {sum(ms) / len(ms):.2f}")
        fh = collections.Counter(r["m"] - (2 + r["flight"]) for r in good)
        print("  m - (2+flight) 分布（0 = 按'出镖时的位置+整段飞行时间'超前，负 = 超前不足）：")
        for k in sorted(fh):
            print(f"    {k:+d}: {fh[k]}")


if __name__ == "__main__":
    main()
