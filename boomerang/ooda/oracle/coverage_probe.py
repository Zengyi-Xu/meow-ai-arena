#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fixture as F

KINDS = ("path", "dir", "stand", "dash", "melee", "dashml", "throw")


def parse_group(text, expected_seeds):
    games = []
    latest = {}
    for line in text.splitlines():
        if line.startswith("COV "):
            fields = dict(item.split("=", 1) for item in line.split()[1:])
            latest[fields["kind"]] = {k: int(v) for k, v in fields.items()
                                      if k in ("gen", "eval", "bud", "bad", "other")}
        elif line.startswith("G "):
            fields = line.split()
            games.append({"seed": int(fields[3]), "winner": int(fields[5]),
                          "steps": int(fields[7]), "coverage": latest})
            latest = {}
    if {g["seed"] for g in games} != set(expected_seeds) or len(games) != len(expected_seeds):
        raise ValueError("missing or duplicate game results")
    if any(set(g["coverage"]) != set(KINDS) for g in games):
        raise ValueError("incomplete final coverage snapshot")
    return games


def totals(games):
    out = {k: defaultdict(int) for k in KINDS}
    for game in games:
        for kind, counts in game["coverage"].items():
            for field, value in counts.items():
                out[kind][field] += value
    return {kind: dict(counts) for kind, counts in out.items()}


def self_test():
    lines = []
    for seed, path_counts, dash_counts in ((11001, (2, 1, 1), (3, 1, 2)),
                                           (11002, (4, 3, 1), (5, 4, 1))):
        for kind in KINDS:
            gen, evaluated, skipped = path_counts if kind == "path" else dash_counts if kind == "dash" else (0, 0, 0)
            suffix = "bad=0" if kind in KINDS[:4] else "other=0"
            lines.append(f"COV t=0 seat=0 md=0 kind={kind} gen={gen} eval={evaluated} bud={skipped} {suffix}")
        lines.append(f"G 0 seed {seed} winner 0 steps 1 ooda_ms 1 opp_ms 1")
    games = parse_group("\n".join(lines), [11001, 11002])
    total = totals(games)
    assert total["path"]["gen"] == 6 and total["path"]["bud"] == 2
    assert total["dash"]["eval"] == 5 and total["dash"]["bud"] == 3
    print("coverage parser synthetic known-answer check: PASS")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", default="./sim_cover.exe")
    ap.add_argument("--seeds", default="11001-11005")
    ap.add_argument("--opps", default="astra,fable,opus,sol,carbon")
    ap.add_argument("--maps", default="twinlakes,yinyang,icefloes,ruins,skybridge,stonecircle")
    ap.add_argument("--budgets", default="7000,14000")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return
    if not args.out:
        ap.error("--out is required unless --self-test is used")
    sim = Path(args.sim).resolve()
    seeds = F.parse_seeds(args.seeds)
    opps = args.opps.split(",")
    maps = [F.MAPS[m] for m in args.maps.split(",")]
    budgets = [int(x) for x in args.budgets.split(",")]
    jobs = [(budget, opp, mp, seat) for budget in budgets for opp in opps for mp in maps for seat in (0, 1)]

    def run(job):
        budget, opp, mp, seat = job
        env = dict(os.environ, OODA_STATS="1", OODA_VFIX="2", OODA_PITKICK="150000",
                   OODA_COVER="50", OODA_BUDGET=str(budget))
        proc = subprocess.run([str(sim), "batch", opp, str(mp), str(seeds[0]), str(len(seeds)), str(seat)],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
        if proc.returncode:
            raise RuntimeError(f"failed {job}: {proc.stdout[-500:]}")
        games = parse_group(proc.stdout, seeds)
        return job, games

    result = {"sim": str(sim), "sim_sha256": hashlib.sha256(sim.read_bytes()).hexdigest(),
              "seeds": seeds, "opponents": opps, "maps": [m.name for m in maps],
              "environment": {"OODA_VFIX": 2, "OODA_PITKICK": 150000, "OODA_COVER": 50},
              "budgets": {}, "games": []}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for (budget, opp, mp, seat), games in pool.map(run, jobs):
            for game in games:
                game.update({"opponent": opp, "map": mp.name, "seat": seat, "budget": budget})
            result["games"].extend(games)
    for budget in budgets:
        games = [g for g in result["games"] if g["budget"] == budget]
        per = {opp: totals([g for g in games if g["opponent"] == opp]) for opp in opps}
        result["budgets"][str(budget)] = {"games": len(games), "total": totals(games), "by_opponent": per}
    for budget in budgets:
        print(f"\nBUDGET {budget}, games={result['budgets'][str(budget)]['games']}")
        for kind in KINDS:
            t = result["budgets"][str(budget)]["total"][kind]
            gen = t.get("gen", 0)
            evaluated = t.get("eval", 0)
            skipped = t.get("bud", 0)
            print(f"{kind:7s} generated={gen:8d} evaluated={evaluated:8d} budget_skip={skipped:8d} "
                  f"skip_rate={(100.0 * skipped / gen if gen else 0):6.2f}%")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
