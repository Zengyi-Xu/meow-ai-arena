#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fixture as F
from abx import parse_cfg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True)
    ap.add_argument("--map", default="ruins")
    ap.add_argument("--seeds", default="11001-11005")
    ap.add_argument("--opps", default="astra,fable,opus,sol,carbon")
    ap.add_argument("--cfg", action="append", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    seeds = F.parse_seeds(args.seeds)
    configs = []
    for text in args.cfg:
        name, values = text.split("=", 1)
        configs.append((name, parse_cfg(values)))
    jobs = [(ci, opp, seat) for ci in range(len(configs)) for opp in args.opps.split(",") for seat in (0, 1)]

    def run(job):
        ci, opp, seat = job
        name, overrides = configs[ci]
        env = dict(os.environ)
        env.update(overrides)
        proc = subprocess.run([str(Path(args.sim).resolve()), "diag", opp, str(F.MAPS[args.map]), str(seeds[0]),
                               str(len(seeds)), str(seat)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, env=env)
        if proc.returncode:
            raise RuntimeError(f"{job}: {proc.stdout[-400:]}")
        agg = None
        deaths = 0
        games = []
        for line in proc.stdout.splitlines():
            if line.startswith("DEATH "):
                deaths += int(line.split()[4] == "0")
            elif line.startswith("GAME "):
                parts = line.split()
                games.append(int(parts[5]))
            elif line.startswith("AGG "):
                parts = line.split()[1:]
                agg = {parts[i]: int(parts[i + 1]) for i in range(0, len(parts), 2)}
        if agg is None or len(games) != len(seeds):
            raise RuntimeError(f"incomplete diag: {job}")
        return job, {"opponent": opp, "seat": seat, "games": games, "deaths": deaths, "agg": agg}

    rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for job, row in pool.map(run, jobs):
            rows.append((configs[job[0]][0], row))
    result = {}
    for name, _ in configs:
        for opp in ["ALL"] + args.opps.split(","):
            selected = [r for c, r in rows if c == name and (opp == "ALL" or r["opponent"] == opp)]
            games = [winner for r in selected for winner in r["games"]]
            seats = [r["seat"] for r in selected for _ in r["games"]]
            score = sum(0.5 if w not in (0, 1) else float(w == seat) for w, seat in zip(games, seats)) / len(games)
            sums = defaultdict(int)
            for r in selected:
                for key, value in r["agg"].items():
                    sums[key] += value
            key = f"{name}:{opp}"
            result[key] = {"games": len(games), "score": score, "deaths": sum(r["deaths"] for r in selected),
                           "agg": dict(sums)}
    Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")
    for name, _ in configs:
        for opp in ["ALL"] + args.opps.split(","):
            row = result[f"{name}:{opp}"]
            n = row["games"]
            a = row["agg"]
            print(f"{name:10s} {opp:7s} n={n:3d} score={row['score']*100:5.1f} deaths={row['deaths']/n:.2f} "
                  f"empty={a['empty']/n:6.1f} throw={a['throw']/n:.2f} recall={a['recall']/n:.2f}")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
