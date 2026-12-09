#!/usr/bin/env python3
"""Per-map / per-seat win-rate breakdown over the fixed fixture schedule.

Usage: python3 detail.py <sim> [--me ooda] [--seeds 11001-11019] [--opps fable,opus,sol,carbon]
"""
import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixture as F  # noqa: E402

MARKS = ["twinlakes", "yinyang", "icefloes", "ruins", "skybridge", "stonecircle"]


def one(sim, me, opp, mp, sd, seat):
    r = subprocess.run([sim, "batch", opp, str(F.MAPS[mp]), str(sd), "1", str(seat)],
                       capture_output=True, text=True)
    for ln in r.stdout.splitlines():
        if ln.startswith("G "):
            return (opp, mp, sd, seat), int(ln.split("winner")[1].split()[0])
    return (opp, mp, sd, seat), None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sim")
    ap.add_argument("--seeds", default="11001-11019")
    ap.add_argument("--opps", default="fable,opus,sol,carbon")
    ap.add_argument("--maps", default=",".join(MARKS))
    ap.add_argument("--workers", type=int, default=9)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    sim = str(Path(args.sim).resolve())
    seeds = F.parse_seeds(args.seeds)
    opps = args.opps.split(",")
    maps = args.maps.split(",")
    jobs = [(o, m, s, seat) for o in opps for m in maps for s in seeds for seat in (0, 1)]
    res = {}
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for key, w in ex.map(lambda j: one(sim, None, *j), jobs):
            res[key] = w
    per = {}
    for (o, m, s, seat), w in res.items():
        t = per.setdefault((o, m), [0.0, 0])
        t[0] += 1.0 if w == seat else (0.5 if w is not None and w < 0 else 0.0)
        t[1] += 1
    print(f"{'opp':9s} {'map':12s} {'win%':>6s} {'n':>4s}")
    for o in opps:
        tot = [0.0, 0]
        for m in maps:
            s, n = per.get((o, m), [0.0, 0])
            tot[0] += s; tot[1] += n
            print(f"{o:9s} {m:12s} {s/max(1,n)*100:6.1f} {n:4d}")
        print(f"{o:9s} {'ALL':12s} {tot[0]/max(1,tot[1])*100:6.1f} {tot[1]:4d}")
        print()
    if args.json:
        Path(args.json).write_text(json.dumps({f"{k[0]}|{k[1]}": v for k, v in per.items()}, indent=1))


if __name__ == "__main__":
    main()
