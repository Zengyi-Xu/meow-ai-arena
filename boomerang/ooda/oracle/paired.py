#!/usr/bin/env python3
"""Paired comparison of two sim binaries over a fixture schedule."""
import math, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
import fixture as F

def one(job):
    (sim, opp, mp, sd, seat) = job
    r = subprocess.run([str(sim), "batch", opp, str(mp), str(sd), "1", str(seat)],
                       capture_output=True, text=True)
    for ln in r.stdout.splitlines():
        if ln.startswith("G "):
            return int(ln.split("winner")[1].split()[0])
    return None

def main():
    a, b = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    seeds = F.parse_seeds(sys.argv[3]) if len(sys.argv) > 3 else list(range(21001, 21006))
    opps = (sys.argv[4] if len(sys.argv) > 4 else "astra,fable,opus,sol,carbon").split(",")
    maps = [F.MAPS[m] for m in ["twinlakes","yinyang","icefloes","ruins","skybridge","stonecircle"]]
    workers = 7
    jobs = [(opp, mp, sd, seat) for opp in opps for mp in maps for sd in seeds for seat in (0, 1)]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        ra = list(ex.map(lambda j: one((a, *j)), jobs))
        rb = list(ex.map(lambda j: one((b, *j)), jobs))
    n = len(jobs)
    wa = wb = 0
    b01 = b10 = 0
    per_a = {}; per_b = {}
    for j, x, y in zip(jobs, ra, rb):
        if x is None or y is None:
            continue
        seat = j[3]
        xa, xb = (x == seat), (y == seat)
        per_a.setdefault(j[0], [0, 0]); per_b.setdefault(j[0], [0, 0])
        per_a[j[0]][0] += xa; per_a[j[0]][1] += 1
        per_b[j[0]][0] += xb; per_b[j[0]][1] += 1
        wa += xa; wb += xb
        if xa and not xb: b01 += 1
        if xb and not xa: b10 += 1
    def mcnemar(x, y):
        m = x + y
        if m == 0: return 1.0
        k = min(x, y)
        s = sum(math.comb(m, i) for i in range(k + 1)) / (2 ** m)
        return min(1.0, 2 * s)
    print(f"{n} games: A {wa} ({wa/n*100:.1f}%)  B {wb} ({wb/n*100:.1f}%)  delta {(wb-wa)/n*100:+.1f}")
    print(f"discordant A_only {b01}, B_only {b10}, McNemar p={mcnemar(b01, b10):.4f}")
    for o in opps:
        if o in per_a:
            xa, na = per_a[o]; xb, nb = per_b[o]
            print(f"  {o:8s} A {xa:3d}/{na:3d} ({xa/na*100:5.1f}%)  B {xb:3d}/{nb:3d} ({xb/nb*100:5.1f}%)")

if __name__ == "__main__":
    main()
