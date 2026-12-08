#!/usr/bin/env python3
"""Run a set of games through coach.cpp in parallel and aggregate.

Usage: python3 coach_run.py <coach_exe> <opp> <trigger> <maxcand> <threads> [--maps ...] [--seeds ...]
"""
import argparse
import math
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("coach")
    ap.add_argument("opp")
    ap.add_argument("trigger")
    ap.add_argument("maxcand")
    ap.add_argument("threads")
    ap.add_argument("--maps", default="twinlakes,yinyang,icefloes")
    ap.add_argument("--seeds", default="21001-21005")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--maxsearches", default="999999")
    args = ap.parse_args()

    exe = str(Path(args.coach).resolve())
    maps = [MAPS[m] for m in args.maps.split(",")]
    seeds = parse_seeds(args.seeds)
    jobs = [(mp, sd, seat) for mp in maps for sd in seeds for seat in (0, 1)]

    def one(job):
        mp, sd, seat = job
        r = subprocess.run([exe, args.opp, str(mp), str(sd), str(seat), args.trigger,
                            args.maxcand, args.threads, args.maxsearches],
                           capture_output=True, text=True)
        return job, r.stdout.strip(), r.stderr.strip()

    w = l = d = 0
    tot_changes = tot_searches = 0
    ok = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for job, out, err in ex.map(one, jobs):
            mp, sd, seat = job
            if not out.startswith("GAME"):
                print("FAIL", job, err[:200], flush=True)
                continue
            print(f"  {mp.name}:{sd}:s{seat} {out.split('winner')[1].split()[0]} "
                  f"chg {out.split('changes')[1].split()[0]}", flush=True)
            ok += 1
            parts = out.split()
            winner = int(parts[parts.index("winner") + 1])
            changes = int(parts[parts.index("changes") + 1])
            searches = int(parts[parts.index("searches") + 1])
            tot_changes += changes
            tot_searches += searches
            if winner == seat:
                w += 1
            elif winner == 1 - seat:
                l += 1
            else:
                d += 1
    n = w + l + d
    wr = (w + 0.5 * d) / max(1, n)
    ci = 1.96 * math.sqrt(max(1e-12, wr * (1 - wr) / max(1, n)))
    print(f"{n} games ({ok} ok)  W{w}-L{l}-D{d}  winrate {wr*100:.1f}% ±{ci*100:.1f}  "
          f"searches {tot_searches} changes {tot_changes}")


if __name__ == "__main__":
    main()
