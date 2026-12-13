#!/usr/bin/env python3
import argparse
import json
import math
import sys

HORIZONS = (1, 3, 5, 8)
METHODS = ("old", "plus", "now")


def stats(values):
    if not values:
        return {"n": 0, "mean": None, "median": None, "p95": None}
    s = sorted(values)
    n = len(s)
    return {
        "n": n,
        "mean": sum(s) / n,
        "median": s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2,
        "p95": s[math.ceil(0.95 * n) - 1],
    }


def record(line):
    parts = line.split()
    if not parts or "=" not in parts[-1]:
        return parts[0] if parts else "", {}
    return parts[0], {part.split("=", 1)[0]: int(part.split("=", 1)[1]) for part in parts[1:]}


def read_rows(paths):
    truth = {}
    forecasts = []
    for path in paths:
        seed = 0
        stream = sys.stdin if path == "-" else open(path, encoding="utf-8")
        with stream:
            for line in stream:
                kind, row = record(line)
                if kind == "BEGIN":
                    seed = row["seed"]
                elif kind == "TRUE":
                    truth[(path, seed, row["t"], row["seat"], row["who"])] = row
                elif kind == "FORECAST":
                    forecasts.append((path, seed, row))
    for path, seed, fc in forecasts:
        if not fc["vis"] or fc["t"] < 4:
            continue
        for k in HORIZONS:
            key = (path, seed, fc["t"] + fc["pre"] + 1 + k, fc["seat"], fc["who"])
            if key in truth and truth[key]["alive"]:
                yield fc, truth[key], k


def summarize(rows):
    buckets = {}
    for k in (*HORIZONS, "all"):
        for group in ("all", "free"):
            buckets[(k, group)] = {method: [] for method in METHODS}
    for fc, tr, k in rows:
        pre = fc["pre"]
        predictions = {
            "old": (fc["ex"] + fc["evx"] * (pre + k), fc["ey"] + fc["evy"] * (pre + k)),
            "plus": (fc["ex"] + fc["evx"] * (pre + 1 + k), fc["ey"] + fc["evy"] * (pre + 1 + k)),
            "now": (fc["nx"] + fc["nvx"] * (pre + 1 + k), fc["ny"] + fc["nvy"] * (pre + 1 + k)),
        }
        groups = ("all", "free") if tr["st"] == 0 else ("all",)
        for group in groups:
            for method, (x, y) in predictions.items():
                error = math.hypot(x - tr["x"], y - tr["y"])
                buckets[(k, group)][method].append(error)
                buckets[("all", group)][method].append(error)
    return {
        str(k): {
            group: {method: stats(values) for method, values in buckets[(k, group)].items()}
            for group in ("all", "free")
        }
        for k in (*HORIZONS, "all")
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", help="belief logs with FORECAST rows, or - for stdin")
    parser.add_argument("--out")
    args = parser.parse_args()
    result = summarize(read_rows(args.paths))
    if not result["all"]["all"]["old"]["n"]:
        raise ValueError("no matched FORECAST records")
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as stream:
            stream.write(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
