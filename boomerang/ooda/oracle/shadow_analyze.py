#!/usr/bin/env python3
import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

COMMITTED = {1, 2, 3, 4, 5, 6, 8, 9, 10}


def record(line):
    return {k: int(v) for k, v in (item.split("=", 1) for item in line.split()[1:])}


def window(row):
    distance = math.hypot(row["fx"] - row["x"], row["fy"] - row["y"])
    if row["fst"] in COMMITTED:
        return "committed"
    if distance <= 1800:
        return "close"
    if row["fdst"] != 0 and distance <= 3500:
        return "unarmed"
    return "free_armed_far"


def chains(rows):
    result = []
    for row in sorted(rows, key=lambda r: r["t"]):
        if not result or row["t"] - result[-1][-1]["t"] > 4:
            result.append([row])
        else:
            result[-1].append(row)
    return result


def distance_bin(row):
    distance = math.hypot(row["fx"] - row["x"], row["fy"] - row["y"])
    return ("0-1.8", "1.8-3.5", "3.5-5", "5-7", "7+")[int(distance >= 1800) + int(distance >= 3500) + int(distance >= 5000) + int(distance >= 7000)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    files = sorted(Path(args.input).glob("*.txt"))
    if not files:
        raise SystemExit("no shadow logs")
    games = 0
    actual_throws = 0
    missed = []
    cards = []
    counts = defaultdict(Counter)
    for path in files:
        opponent, map_name, seat_text = path.stem.rsplit("-", 2)
        rows = defaultdict(list)
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("GAME "):
                games += 1
                continue
            if not line.startswith("SHADOW "):
                continue
            row = record(line)
            if row["actual"] == 1:
                actual_throws += 1
                continue
            if row["teacher"] != 1:
                continue
            row.update({"opponent": opponent, "map": map_name, "seat": int(seat_text), "source": path.name})
            rows[row["seed"]].append(row)
        for seed, seed_rows in rows.items():
            selected = []
            for chain in chains(seed_rows):
                counts[opponent]["chains"] += 1
                counts[opponent][f"window:{window(chain[0])}"] += 1
                counts[opponent][f"distance:{distance_bin(chain[0])}"] += 1
                counts[opponent][f"foe_state:{chain[0]['fst']}"] += 1
                missed.extend(chain)
            for chain in (chains(seed_rows)[:1] + chains(seed_rows)[-1:]):
                row = chain[0]
                if any(abs(row["t"] - old["t"]) < 20 for old in selected):
                    continue
                selected.append(row)
                card = dict(row)
                card["window"] = window(row)
                card["distance"] = round(math.hypot(row["fx"] - row["x"], row["fy"] - row["y"]), 2)
                card["chain_length"] = len(chain)
                cards.append(card)
    summary = {"games": games, "actual_throw_frames": actual_throws,
               "missed_teacher_throw_frames": len(missed), "missed_chains": sum(c["chains"] for c in counts.values()),
               "cards": len(cards), "by_opponent": {k: dict(v) for k, v in counts.items()}}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"summary": summary, "cards": cards}, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
