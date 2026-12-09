#!/usr/bin/env python3
"""Multi-config paired screen over the fixed fixture schedule.

Runs K configurations (env-var overrides on the same sim binary) over identical
(opponent, map, seed, seat) jobs and reports per-opponent win rates + paired
McNemar comparisons against config 0.

Usage:
  python3 abx.py --sim ./sim6 --seeds 21001-21005 \
      --cfg base= --cfg cover45=OODA_COVER=45 --cfg r0=OODA_REACT0=0 \
      [--opps astra,fable,opus,sol,carbon] [--field-only] [--json out.json]

Notes:
  * win rate counts a draw as 0.5 (same convention as fixture.py).
  * "field" = all opponents except astra (used by default in the summary line).
  * a config string is comma-separated KEY=VAL, e.g. "OODA_COVER=45,OODA_REACT0=0".
"""
import argparse
import json
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixture as F  # noqa: E402

MAPS = [F.MAPS[m] for m in ["twinlakes", "yinyang", "icefloes", "ruins", "skybridge", "stonecircle"]]


def parse_cfg(s):
    cfg = {}
    if not s:
        return cfg
    for part in s.split(","):
        part = part.strip()
        if not part:
            continue
        k, v = part.split("=", 1)
        cfg[k.strip()] = v.strip()
    return cfg


def run_one(sim, env, opp, mp, sd, seat):
    e = dict(os.environ)
    e.update(env)
    r = subprocess.run([str(sim), "batch", opp, str(mp), str(sd), "1", str(seat)],
                       capture_output=True, text=True, env=e)
    if r.returncode != 0:
        return None
    for ln in r.stdout.splitlines():
        if ln.startswith("G "):
            return int(ln.split("winner")[1].split()[0])
    return None


def mcnemar(x, y):
    m = x + y
    if m == 0:
        return 1.0
    k = min(x, y)
    s = sum(math.comb(m, i) for i in range(k + 1)) / (2 ** m)
    return min(1.0, 2 * s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", default="./sim6")
    ap.add_argument("--seeds", default="21001-21005")
    ap.add_argument("--opps", default="astra,fable,opus,sol,carbon")
    ap.add_argument("--maps", default="twinlakes,yinyang,icefloes,ruins,skybridge,stonecircle")
    ap.add_argument("--cfg", action="append", default=[], help="name[=ENV=VAL,...]")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    sim = Path(args.sim).resolve()
    seeds = F.parse_seeds(args.seeds)
    opps = args.opps.split(",")
    maps = [F.MAPS[m] for m in args.maps.split(",")]
    cfgs = [("base", {})] if not args.cfg else []
    for c in args.cfg:
        if "=" in c:
            name, env = c.split("=", 1)
            cfgs.append((name, parse_cfg(env)))
        else:
            cfgs.append((c, {}))
    if not cfgs:
        cfgs = [("base", {})]

    jobs = [(opp, mp, sd, seat) for opp in opps for mp in maps for sd in seeds for seat in (0, 1)]
    print(f"# {len(jobs)} games/config x {len(cfgs)} configs = {len(jobs)*len(cfgs)} runs", flush=True)

    def one(args4):
        ci, jobspec = args4
        name, env = cfgs[ci]
        opp, mp, sd, seat = jobspec
        return ci, jobspec, run_one(sim, env, opp, mp, sd, seat)

    tasks = [(ci, j) for ci in range(len(cfgs)) for j in jobs]
    res = {}  # (ci, jobidx) -> winner
    order = {}
    for idx, j in enumerate(jobs):
        order[j] = idx
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for ci, j, winner in ex.map(one, tasks):
            res[(ci, order[j])] = winner

    # score helper: 1 win, 0.5 draw, 0 loss
    def score(w, seat):
        if w is None:
            return None
        if w == seat:
            return 1.0
        if w < 0 or w > 1:
            return 0.5
        return 0.0

    summary = {}
    for ci, (name, env) in enumerate(cfgs):
        per = {}
        for oi, opp in enumerate(opps):
            per[opp] = {"w": 0, "d": 0, "l": 0, "s": 0.0, "n": 0}
        for jidx, j in enumerate(jobs):
            opp, mp, sd, seat = j
            sc = score(res.get((ci, jidx)), seat)
            if sc is None:
                continue
            t = per[opp]
            t["n"] += 1
            t["s"] += sc
            if sc == 1.0:
                t["w"] += 1
            elif sc == 0.5:
                t["d"] += 1
            else:
                t["l"] += 1
        summary[name] = per

    base = cfgs[0][0]
    print(f"\n{'config':12s} {'field':>7s} {'astra':>7s} | " + " ".join(f"{o[:7]:>7s}" for o in opps if o != "astra"))
    for name, per in summary.items():
        field = [per[o] for o in opps if o != "astra" and per[o]["n"]]
        fs = sum(t["s"] for t in field) / max(1, sum(t["n"] for t in field))
        ast = per.get("astra", {"s": 0, "n": 0})
        awr = ast["s"] / ast["n"] if ast["n"] else float("nan")
        cells = " ".join(f"{per[o]['s']/max(1,per[o]['n'])*100:6.1f} " for o in opps if o != "astra")
        print(f"{name:12s} {fs*100:6.1f}% {awr*100:6.1f}% | {cells}")

    # paired comparisons vs base
    print("\n# paired vs base (McNemar on wins; draws folded toward loss):")
    for ci, (name, env) in enumerate(cfgs):
        if ci == 0:
            continue
        b01 = b10 = 0
        for jidx, j in enumerate(jobs):
            opp, mp, sd, seat = j
            a = res.get((0, jidx))
            b = res.get((ci, jidx))
            if a is None or b is None:
                continue
            xa = (a == seat)
            xb = (b == seat)
            if xa and not xb:
                b01 += 1
            if xb and not xa:
                b10 += 1
        p = mcnemar(b01, b10)
        n = len(jobs)
        print(f"  {name:12s} delta {(b10-b01)/n*100:+5.1f}pt  base_only {b01:3d} cfg_only {b10:3d}  p={p:.4f}")

    if args.json:
        out = {
            "jobs": len(jobs),
            "seeds": args.seeds,
            "opps": opps,
            "configs": [{"name": n, "env": e} for n, e in cfgs],
            "summary": summary,
        }
        Path(args.json).write_text(json.dumps(out, indent=1))
        print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main()
