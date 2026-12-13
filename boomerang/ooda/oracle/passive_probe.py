#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fixture as F


def fields(line):
    return {k: int(v) for k, v in (item.split("=", 1) for item in line.split()[1:] if "=" in item)
            if v.lstrip("-").isdigit()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True)
    ap.add_argument("--seeds", default="11001-11005")
    ap.add_argument("--opps", default="astra,fable,opus,sol,carbon")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    seeds = F.parse_seeds(args.seeds)
    opps = args.opps.split(",")
    jobs = [(opp, map_name, seat) for opp in opps for map_name in F.MAPS for seat in (0, 1)]

    def run(job):
        opp, map_name, seat = job
        env = dict(os.environ, OODA_STATS="1", OODA_VFIX="2", OODA_PITKICK="150000", OODA_COVER="50")
        proc = subprocess.run([str(Path(args.sim).resolve()), "batch", opp, str(F.MAPS[map_name]),
                               str(seeds[0]), str(len(seeds)), str(seat)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, env=env)
        if proc.returncode:
            raise RuntimeError(f"{job}: {proc.stdout[-400:]}")
        rows = []
        latest = None
        for line in proc.stdout.splitlines():
            if line.startswith("STATS "):
                latest = fields(line)
            elif line.startswith("G "):
                parts = line.split()
                if latest is None:
                    raise RuntimeError(f"missing final stats: {job}")
                rows.append({"opponent": opp, "map": map_name, "seed": int(parts[3]),
                             "seat": seat, "winner": int(parts[5]), "stats": latest})
                latest = None
        if len(rows) != len(seeds):
            raise RuntimeError(f"missing games: {job}")
        return rows

    games = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for rows in pool.map(run, jobs):
            games.extend(rows)
    summary = {}
    for opp in ["ALL"] + opps:
        selected = games if opp == "ALL" else [g for g in games if g["opponent"] == opp]
        total = defaultdict(int)
        for game in selected:
            for key, value in game["stats"].items():
                if isinstance(value, int):
                    total[key] += value
        summary[opp] = {"games": len(selected),
                        "games_with_passive": sum(g["stats"].get("pass", 0) > 0 for g in selected),
                        "stats": dict(total)}
    Path(args.out).write_text(json.dumps({"summary": summary, "games": games}, indent=1), encoding="utf-8")
    for opp, row in summary.items():
        s = row["stats"]
        print(f"{opp:8s} games={row['games']:3d} passive_games={row['games_with_passive']:3d} "
              f"pass={s.get('pass', 0):6d} open={s.get('open', 0):6d} win={s.get('win', 0):5d} "
              f"try={s.get('try', 0):5d} accepted={s.get('acc', 0):4d}")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
