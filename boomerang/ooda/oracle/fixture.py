#!/usr/bin/env python3
"""Run the fixed 300-game fixture through the in-process sim (fast iteration).

Same schedule as tools/ab.py: 5 opponents x 6 maps x 5 seeds x 2 seats.
Usage:
  python3 fixture.py <sim_exe> [--opps astra,fable] [--games 60] [--workers 6]
                     [--maps twinlakes,yinyang,icefloes,ruins,skybridge,stonecircle]
                     [--seeds 21001-21005]
"""
import argparse
import math
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
EP = HERE.parent.parent
WS = EP / "workspace"
OPP = {
    "astra": EP / "bots/gpt-6.2-astra/player.exe",
    "fable": EP / "bots/claude-fable-5.2/player.exe",
    "opus": EP / "bots/claude-opus-5.5/player.exe",
    "sol": EP / "bots/gpt-6.2-sol/player.exe",
    "carbon": EP / "bots/gemini-4-carbon/player.exe",
}
MAPS = {
    "twinlakes": WS / "maps/twinlakes.txt",
    "yinyang": WS / "maps/yinyang.txt",
    "icefloes": EP / "tournament/hidden/icefloes.txt",
    "ruins": EP / "tournament/hidden/ruins.txt",
    "skybridge": EP / "tournament/hidden/skybridge.txt",
    "stonecircle": EP / "tournament/hidden/stonecircle.txt",
}


def parse_seeds(s):
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sim")
    ap.add_argument("--opps", default="astra,fable,opus,sol,carbon")
    ap.add_argument("--maps", default="twinlakes,yinyang,icefloes,ruins,skybridge,stonecircle")
    ap.add_argument("--seeds", default="21001-21005")
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    sim = str(Path(args.sim).resolve())
    opps = args.opps.split(",")
    maps = [MAPS[m] for m in args.maps.split(",")]
    seeds = parse_seeds(args.seeds)

    jobs = []
    for opp in opps:
        for mp in maps:
            for sd in seeds:
                for seat in (0, 1):
                    jobs.append((opp, mp, sd, seat))

    def one(job):
        opp, mp, sd, seat = job
        r = subprocess.run([sim, "batch", opp, str(mp), str(sd), "1", str(seat)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            return job, None, r.stderr
        for ln in r.stdout.splitlines():
            if ln.startswith("G "):
                w = int(ln.split("winner")[1].split()[0])
                steps = int(ln.split("steps")[1].split()[0])
                return job, (w, steps), ""
        return job, None, r.stdout + r.stderr

    res = {o: dict(w=0, l=0, d=0, steps=0) for o in opps}
    bad = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for job, out, err in ex.map(one, jobs):
            opp, mp, sd, seat = job
            if out is None:
                bad += 1
                print("FAIL", job, err[:300])
                continue
            w, steps = out
            t = res[opp]
            if w == seat:
                t["w"] += 1
            elif w == 1 - seat:
                t["l"] += 1
            else:
                t["d"] += 1
            t["steps"] += steps

    tw = sum(v["w"] for v in res.values())
    tl = sum(v["l"] for v in res.values())
    td = sum(v["d"] for v in res.values())
    n = tw + tl + td
    wr = (tw + 0.5 * td) / max(1, n)
    ci = 1.96 * math.sqrt(max(1e-12, wr * (1 - wr) / max(1, n)))
    print(f"total {n} games  W{tw}-L{tl}-D{td}  winrate {wr*100:.1f}% ±{ci*100:.1f}  "
          f"avg_steps {sum(v['steps'] for v in res.values())/max(1,n):.0f}  fails {bad}")
    for o in opps:
        v = res[o]
        g = v["w"] + v["l"] + v["d"]
        if g == 0:
            continue
        wro = (v["w"] + 0.5 * v["d"]) / g
        se = 1.96 * math.sqrt(max(1e-12, wro * (1 - wro) / g))
        print(f"  {o:9s} {v['w']:3d}-{v['l']:3d}-{v['d']:2d}  {wro*100:5.1f}% ±{se*100:4.1f}")


if __name__ == "__main__":
    sys.exit(main())
