#!/usr/bin/env python3
import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tournament"))
import bt
import rating
import score


def fit_duel(observations, names, maps=None, start=None, tol=1e-9):
    rows, _ = rating.pair_rows(observations)
    by_map = bt.tally(rows)
    maps = sorted(by_map, key=str) if maps is None else maps
    return rating._fit(by_map, maps, names, start=start, tol=tol), by_map


def interval(samples, point):
    values = sorted(samples)
    if len(values) < 20:
        return None
    return [min(values[int(0.025 * (len(values) - 1))], point),
            max(values[int(0.975 * len(values))], point)]


def candidate_game(job, winner, candidate, names):
    opp, map_name, seat = job["opponent"], job["map"], job["seat"]
    ranks = [1, 1] if winner < 0 else [1 if winner == seat else 2, 1 if winner == (1 - seat) else 2]
    names_in_game = [candidate, opp]
    values = {name: -ranks[side] for side, name in enumerate(names_in_game)}
    return ({"mode": 0, "map": Path(map_name).stem,
             "names": sorted(names_in_game, key=names.index)}, values)


def main():
    parser = argparse.ArgumentParser(description="Add ABX candidate games to the official duel BT ladder.")
    parser.add_argument("--abx", action="append", default=[])
    parser.add_argument("--config")
    parser.add_argument("--candidate", default="ooda")
    parser.add_argument("--boot", type=int, default=2000)
    parser.add_argument("--out")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    official_names = score.NAMES.copy()
    official_obs = score.observations(score.load_games(), official_names)
    if args.self_test:
        values, _ = fit_duel(official_obs, official_names)
        assert abs(values["astra"] - 345.2) < 0.05
        assert abs(values["fable"] - 140.0) < 0.05
        assert abs(values["kimi"] + 84.1) < 0.05
        names = official_names + ["ooda"]
        additions = []
        for row in score.load_games():
            if row["mode"] != 0 or "kimi" not in row["names"]:
                continue
            seat = row["names"].index("kimi")
            ranks = [p["rank"] for p in row["players"]]
            winner = -1 if len(set(ranks)) == 1 else next(row["names"].index(p["name"]) for p in row["players"] if p["rank"] == 1)
            job = {"opponent": row["names"][1 - seat], "map": row["map"] + ".txt", "seed": row["seed"], "seat": seat}
            additions.append(candidate_game(job, winner, "ooda", names))
        clone_values, _ = fit_duel(official_obs + additions, names)
        assert abs(clone_values["ooda"] - clone_values["kimi"]) < 0.05, (clone_values["ooda"], clone_values["kimi"])
        print("official duel-only scoring and seat-mapping checks: PASS")
        return
    if not args.config:
        parser.error("--config is required unless --self-test is used")
    if not args.abx:
        parser.error("at least one --abx is required")
    names = official_names + [args.candidate]
    additions = []
    seen = set()
    sources = []
    for filename in args.abx:
        data = json.loads(Path(filename).read_text(encoding="utf-8"))
        config = next(c for c in data["configs"] if c["name"] == args.config)
        results = data["results"][args.config]
        sources.append({"path": filename, "sim_sha256": data.get("sim_sha256"), "env": config["env"]})
        for job, winner in zip(data["schedule"], results):
            opp, map_name, seed, seat = job["opponent"], job["map"], job["seed"], job["seat"]
            if opp not in official_names or winner is None:
                raise ValueError(f"invalid result: {job}, {winner}")
            key = (opp, map_name, seed, seat)
            if key in seen:
                raise ValueError(f"duplicate schedule: {key}")
            seen.add(key)
            additions.append(candidate_game(job, winner, args.candidate, names))
    observations = official_obs + additions
    point, by_map = fit_duel(observations, names)
    maps = sorted(by_map, key=str)
    samples = {name: [] for name in names}
    ranks = {name: [] for name in names}
    rng = random.Random(score.DRAW_SEED + ":candidate-duel")
    start = {name: value / bt.SCALE for name, value in point.items()}
    for _ in range(args.boot):
        pick = rng.choices(maps, k=len(maps))
        try:
            fit = rating._fit(by_map, pick, names, start=start, tol=1e-7)
        except ValueError:
            continue
        for name, value in fit.items():
            samples[name].append(value)
        for rank, name in enumerate(sorted(names, key=lambda n: -fit[n]), 1):
            ranks[name].append(rank)
    ordered = sorted(names, key=lambda name: -point[name])
    result = {
        "candidate": args.candidate,
        "config": args.config,
        "games_added": len(additions),
        "official_games": 17784,
        "sources": sources,
        "bootstraps": len(samples[args.candidate]),
        "ranking": ordered,
        "players": {name: {"duel_rating": point[name],
                           "duel_ci95": interval(samples[name], point[name]),
                           "rank": ordered.index(name) + 1,
                           "rank_ci95": interval(ranks[name], ordered.index(name) + 1)}
                    for name in names},
    }
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    for name in ordered:
        player = result["players"][name]
        print(f"{player['rank']:2d} {name:10s} {player['duel_rating']:+7.1f} {player['duel_ci95']}")


if __name__ == "__main__":
    main()
