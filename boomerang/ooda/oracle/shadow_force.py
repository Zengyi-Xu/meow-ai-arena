#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fixture as F


def parse_log(path, seed):
    deaths = []
    game = None
    shadow = {}
    forced = set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.startswith(("DEATH ", "GAME ", "SHADOW ", "FORCED ")):
            continue
        row = {k: int(v) for k, v in (item.split("=", 1) for item in line.split()[1:])}
        if row.get("seed") != seed:
            continue
        if line.startswith("DEATH "):
            deaths.append(row)
        elif line.startswith("GAME "):
            game = row
        elif line.startswith("SHADOW "):
            shadow[row["t"]] = row
        else:
            forced.add(row["t"])
    return {"deaths": deaths, "game": game, "shadow": shadow, "forced": forced}


def local(record, t, seat, end=None):
    if end is None:
        end = t + 30
    deaths = [d for d in record["deaths"] if t < d["t"] <= end]
    me = sum(d["rel"] == 0 for d in deaths)
    foe = sum(d["rel"] == 1 for d in deaths)
    game = record["game"]
    score = 0.5 if game["winner"] not in (0, 1) else float(game["winner"] == seat)
    return {"my_death": me, "foe_death": foe, "score": score}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--sim", default="./sim_shadow.exe")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--chain", type=int, default=0)
    ap.add_argument("--pre", type=int, default=6)
    ap.add_argument("--log-dir")
    args = ap.parse_args()
    data = json.loads(Path(args.cards).read_text(encoding="utf-8"))
    out_dir = Path(args.log_dir) if args.log_dir else Path(args.out).parent / "shadow-forced-logs"
    out_dir.mkdir(parents=True, exist_ok=True)
    natural = {(card["source"], card["seed"]): parse_log(Path(args.input) / card["source"], card["seed"])
               for card in data["cards"]}
    env = dict(os.environ, OODA_VFIX="2", OODA_PITKICK="150000", OODA_COVER="50")

    def run(item):
        index, card = item
        seed, t = card["seed"], card["t"]
        base = natural[card["source"], seed]
        start = max(0, t - args.pre) if args.chain else t
        log = out_dir / f"{index:04d}-{card['opponent']}-{card['map']}-{seed}-{card['seat']}-{t}.txt"
        command = [str(Path(args.sim).resolve()), card["opponent"], str(F.MAPS[card["map"]]),
                   str(seed), "1", str(card["seat"]), str(log), str(start)]
        if args.chain:
            command.append(str(args.chain))
        proc = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if proc.returncode:
            return {"card": card, "valid": False, "reason": f"exit {proc.returncode}"}
        forced = parse_log(log, seed)
        if args.chain:
            stable = (start in forced["forced"] and forced["game"] is not None and
                      (forced["game"]["steps"] <= t or t in forced["forced"]))
        else:
            original = base["shadow"].get(t)
            replay = forced["shadow"].get(t)
            stable = (t in forced["forced"] and forced["game"] is not None and original and replay and
                      replay["teacher"] == 1 and all(replay[k] == original[k] for k in ("tax", "tay", "tmx", "tmy")))
        if not stable:
            return {"card": card, "valid": False, "reason": "forced replay failed its identity check", "log": str(log)}
        b = local(base, start, card["seat"], t + 30)
        f = local(forced, start, card["seat"], t + 30)
        return {"card": card, "valid": True, "base": b, "forced": f,
                "local_delta": (f["foe_death"] - f["my_death"]) - (b["foe_death"] - b["my_death"]),
                "score_delta": f["score"] - b["score"], "log": str(log)}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(run, enumerate(data["cards"])))
    groups = defaultdict(list)
    for row in rows:
        if row["valid"]:
            groups["ALL"].append(row)
            groups[f"opponent:{row['card']['opponent']}"].append(row)
            groups[f"window:{row['card']['window']}"].append(row)
    summary = {}
    for name, items in groups.items():
        summary[name] = {"n": len(items),
                         "local_delta": sum(r["local_delta"] for r in items) / len(items),
                         "score_delta": sum(r["score_delta"] for r in items) / len(items),
                         "base_local_kills": sum(r["base"]["foe_death"] for r in items),
                         "forced_local_kills": sum(r["forced"]["foe_death"] for r in items),
                         "base_local_deaths": sum(r["base"]["my_death"] for r in items),
                         "forced_local_deaths": sum(r["forced"]["my_death"] for r in items)}
    result = {"cards": len(rows), "valid": sum(r["valid"] for r in rows), "chain": args.chain,
              "pre": args.pre, "summary": summary, "results": rows}
    Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"cards={len(rows)} valid={result['valid']}")
    for name, s in summary.items():
        print(f"{name:24s} n={s['n']:3d} local={s['local_delta']:+.4f} score={s['score_delta']:+.4f} "
              f"kills {s['base_local_kills']}->{s['forced_local_kills']} deaths {s['base_local_deaths']}->{s['forced_local_deaths']}")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
