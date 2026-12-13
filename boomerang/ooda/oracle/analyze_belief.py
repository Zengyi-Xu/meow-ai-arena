#!/usr/bin/env python3
import argparse
import json
import math
import sys


def stats(values):
    if not values:
        return {"n": 0, "mean": None, "median": None, "p95": None, "max": None}
    s = sorted(values)
    n = len(s)
    mid = n // 2
    return {
        "n": n,
        "mean": sum(s) / n,
        "median": s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2,
        "p95": s[math.ceil(0.95 * n) - 1],
        "max": s[-1],
    }


def distance(x1, y1, x2, y2):
    return math.hypot(x1 - x2, y1 - y2)


def record(line):
    parts = line.split()
    if not parts or "=" not in parts[-1]:
        return parts[0] if parts else "", {}
    return parts[0], {part.split("=", 1)[0]: int(part.split("=", 1)[1]) for part in parts[1:]}


def read_rows(paths):
    seed = None
    truth = {}
    for path in paths:
        stream = sys.stdin if path == "-" else open(path, encoding="utf-8")
        with stream:
            for line in stream:
                kind, row = record(line)
                if kind == "BEGIN":
                    seed = row["seed"]
                elif kind == "TRUE":
                    truth[(seed, row["t"], row["seat"], row["who"])] = row
                elif kind == "BELIEF":
                    key = (seed, row["t"], row["seat"], row["who"])
                    if key not in truth:
                        raise ValueError(f"missing TRUE: {key}")
                    yield row, truth[key]


def summarize(rows):
    groups = {"all": [], "teacher_0": [], "teacher_1": [], "early": [], "late": []}
    for row in rows:
        b, tr = row
        groups["all"].append(row)
        groups["teacher_1" if b["teacher"] else "teacher_0"].append(row)
        groups["early" if b["t"] < 240 else "late"].append(row)
    output = {}
    for name, items in groups.items():
        errors = {key: [] for key in ("self", "now", "est", "dart")}
        bias = {key: [] for key in ("now_x", "now_y", "est_x", "est_y")}
        vis0 = st_ok = dst_ok = state_n = 0
        for b, tr in items:
            if not b["vis"]:
                vis0 += 1
                continue
            if b["t"] < 4:
                continue
            errors["self"].append(distance(b["self_x"], b["self_y"], b["true_self_x"], b["true_self_y"]))
            for key in ("now", "est"):
                dx = b[key + "_x"] - tr["x"]
                dy = b[key + "_y"] - tr["y"]
                errors[key].append(math.hypot(dx, dy))
                bias[key + "_x"].append(dx)
                bias[key + "_y"].append(dy)
            state_n += 1
            st_ok += b["now_st"] == tr["st"]
            dst_ok += b["now_dst"] == tr["dst"]
            if b["now_dst"] == tr["dst"] and tr["dst"] in (1, 2, 6):
                errors["dart"].append(distance(b["now_dx"], b["now_dy"], tr["dx"], tr["dy"]))
        times = [b["t"] for b, _ in items]
        output[name] = {
            "samples": len(items),
            "time_range": [min(times), max(times)] if times else None,
            "self_error": stats(errors["self"]),
            "opponent_now_error": stats(errors["now"]),
            "opponent_est_error": stats(errors["est"]),
            "signed_bias": {key: stats(value) for key, value in bias.items()},
            "invisible_samples": vis0,
            "state_accuracy": {"n": state_n, "player": st_ok / state_n if state_n else None, "dart": dst_ok / state_n if state_n else None},
            "dart_error": stats(errors["dart"]),
        }
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", help="belief logs, or - for stdin")
    parser.add_argument("--out")
    args = parser.parse_args()
    result = summarize(read_rows(args.paths))
    if not result["all"]["samples"]:
        raise ValueError("no BELIEF records")
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as stream:
            stream.write(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
