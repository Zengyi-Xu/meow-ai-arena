#!/usr/bin/env python3
"""Paired comparison: baseline (trigger=0) vs coach (trigger=T) on identical games.

Usage: python3 compare.py <coach_exe> <opp> <trigger> <maxcand> <threads> [--maps ...] [--seeds ...]
"""
import argparse
import json
import math
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
EP = HERE.parent.parent
WS = EP / "workspace"
MAPS = {
    "twinlakes": WS / "maps/twinlakes.txt",
    "yinyang": WS / "maps/yinyang.txt",
    "open": WS / "maps/open.txt",
    "icefloes": EP / "tournament/hidden/icefloes.txt",
    "ruins": EP / "tournament/hidden/ruins.txt",
    "skybridge": EP / "tournament/hidden/skybridge.txt",
    "stonecircle": EP / "tournament/hidden/stonecircle.txt",
}


def parse_seeds(s):
    if "-" in s:
        a, b = s.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(x) for x in s.split(",")]


def run_game(exe, opp, mp, sd, seat, trigger, maxcand, threads, env):
    r = subprocess.run([exe, opp, str(mp), str(sd), str(seat), str(trigger), str(maxcand),
                        str(threads), "999999"], capture_output=True, text=True, env=env)
    out = r.stdout.strip()
    if not out.startswith("GAME"):
        return None
    p = out.split()
    return dict(winner=int(p[p.index("winner") + 1]), steps=int(p[p.index("steps") + 1]),
                changes=int(p[p.index("changes") + 1]))


def mcnemar(b, c):
    # exact binomial two-sided on discordant pairs
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    s = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2 * s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("coach")
    ap.add_argument("opp")
    ap.add_argument("trigger")
    ap.add_argument("maxcand")
    ap.add_argument("threads")
    ap.add_argument("--maps", default="twinlakes,yinyang,icefloes,ruins,skybridge,stonecircle")
    ap.add_argument("--seeds", default="21001-21005")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--h", default="30")
    ap.add_argument("--dump", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    exe = str(Path(args.coach).resolve())
    maps = [MAPS[m] for m in args.maps.split(",")]
    seeds = parse_seeds(args.seeds)
    jobs = [(mp, sd, seat) for mp in maps for sd in seeds for seat in (0, 1)]
    env0 = dict(os.environ, COACH_H=args.h)
    env1 = dict(os.environ, COACH_H=args.h)
    if args.dump:
        env1["COACH_DUMP"] = args.dump

    def one(job):
        mp, sd, seat = job
        base = run_game(exe, args.opp, mp, sd, seat, 0, args.maxcand, args.threads, env0)
        filt = run_game(exe, args.opp, mp, sd, seat, args.trigger, args.maxcand, args.threads, env1)
        return job, base, filt

    rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for job, base, filt in ex.map(one, jobs):
            mp, sd, seat = job
            if base is None or filt is None:
                print("FAIL", job, flush=True)
                continue
            bw = base["winner"] == seat
            fw = filt["winner"] == seat
            rows.append(dict(map=mp.name, seed=sd, seat=seat, base=int(bw), filt=int(fw),
                             changes=filt["changes"]))
            print(f"  {mp.name:16s} {sd} s{seat}  base {int(bw)}  filt {int(fw)}  chg {filt['changes']}",
                  flush=True)

    n = len(rows)
    bw = sum(r["base"] for r in rows)
    fw = sum(r["filt"] for r in rows)
    b01 = sum(1 for r in rows if r["base"] and not r["filt"])
    b10 = sum(1 for r in rows if not r["base"] and r["filt"])
    p = mcnemar(b01, b10)
    wrb, wrf = bw / max(1, n), fw / max(1, n)
    print(f"\n{n} paired games  baseline {bw} ({wrb*100:.1f}%)  filter {fw} ({wrf*100:.1f}%)  "
          f"delta {(wrf-wrb)*100:+.1f}")
    print(f"discordant: base_only {b01}, filter_only {b10}, McNemar p={p:.4f}")
    print(f"changes total {sum(r['changes'] for r in rows)}")
    if args.out:
        Path(args.out).write_text(json.dumps(rows, indent=1))
        print("saved", args.out)


if __name__ == "__main__":
    main()
