#!/usr/bin/env python3
"""Action ledger: aggregate per-action stats over the fixed fixture.

Usage: python3 ledger.py [sim_exe] [--me astra] [--opps a,b,c] [--seeds 21001-21005] [--workers 7]
"""
import argparse
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixture as F  # noqa: E402

FIELDS = ["throw", "slash", "kick", "dash", "recall", "block", "catch", "k_dart", "k_slash", "k_fall", "cause", "killer"]


def one(sim, me, job):
    opp, mp, sd, seat = job
    r = subprocess.run([str(sim), "ledger", opp, str(mp), str(sd), "1", str(seat), me],
                       capture_output=True, text=True)
    for ln in r.stdout.splitlines():
        if ln.startswith("L "):
            p = ln.split()
            return job, [int(x) for x in p[2:]]
    return job, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sim", nargs="?", default="./sim6")
    ap.add_argument("--me", default="ooda")
    ap.add_argument("--opps", default="astra,fable,opus,sol,carbon")
    ap.add_argument("--seeds", default="21001-21005")
    ap.add_argument("--maps", default="twinlakes,yinyang,icefloes,ruins,skybridge,stonecircle")
    ap.add_argument("--workers", type=int, default=7)
    args = ap.parse_args()

    sim = Path(args.sim).resolve()
    opps = args.opps.split(",")
    maps = [F.MAPS[m] for m in args.maps.split(",")]
    seeds = F.parse_seeds(args.seeds)
    jobs = [(o, mp, sd, s) for o in opps for mp in maps for sd in seeds for s in (0, 1)]
    agg = {o: dict(g=0, w=0, me={k: 0 for k in FIELDS}, foe={k: 0 for k in FIELDS},
                   dead={0: 0, 1: 0, 2: 0, 3: 0}, foe_dead={0: 0, 1: 0, 2: 0, 3: 0}) for o in opps}
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for (opp, mp, sd, seat), v in ex.map(lambda j: one(sim, args.me, j), jobs):
            if v is None:
                print("FAIL", opp, mp, sd, seat, file=sys.stderr)
                continue
            a = agg[opp]
            a["g"] += 1
            a["w"] += 1 if v[1] == seat else 0
            med = dict(zip(FIELDS, v[4:16]))
            foed = dict(zip(FIELDS, v[16:28]))
            for k in FIELDS:
                a["me"][k] += med[k]
                a["foe"][k] += foed[k]
            a["dead"][med["cause"]] += 1
            a["foe_dead"][foed["cause"]] += 1

    print(f"me={args.me}  seeds={args.seeds}")
    print(f"{'opp':8s} {'games':>5s} {'win%':>6s} | {'throw/g':>7s} {'hit%':>5s} {'k/g':>5s} {'d/g':>5s} "
          f"| {'hisThrow':>8s} {'hisHit%':>7s} | {'myDeaths d/s/f':>15s} {'hisDeaths d/s/f':>15s}")
    for o in opps:
        a = agg[o]
        g = max(1, a["g"])
        mt = a["me"]["throw"]; mk = a["me"]["k_dart"]; ft = a["foe"]["throw"]; fk = a["foe"]["k_dart"]
        kills = a["foe_dead"][1] + a["foe_dead"][2] + a["foe_dead"][3]
        deaths = a["dead"][1] + a["dead"][2] + a["dead"][3]
        print(f"{o:8s} {a['g']:5d} {a['w']/g*100:6.1f} | {mt/g:7.2f} {mk/max(1,mt)*100:5.1f} {kills/g:5.2f} {deaths/g:5.2f} "
              f"| {ft/g:8.2f} {fk/max(1,ft)*100:7.1f} "
              f"| {a['dead'][1]:5d}/{a['dead'][2]:4d}/{a['dead'][3]:5d} {a['foe_dead'][1]:8d}/{a['foe_dead'][2]:3d}/{a['foe_dead'][3]:4d}")
    print("\n动作构成（每局次数）:")
    print(f"{'opp':8s} | {'me throw/slash/kick/dash/recall/block':>38s} | {'foe throw/slash/kick/dash/recall/block':>38s}")
    for o in opps:
        a = agg[o]
        g = max(1, a["g"])
        m = a["me"]; f = a["foe"]
        print(f"{o:8s} | {m['throw']/g:5.2f}/{m['slash']/g:5.2f}/{m['kick']/g:5.2f}/{m['dash']/g:5.2f}/{m['recall']/g:5.2f}/{m['block']/g:5.2f} "
              f"| {f['throw']/g:5.2f}/{f['slash']/g:5.2f}/{f['kick']/g:5.2f}/{f['dash']/g:5.2f}/{f['recall']/g:5.2f}/{f['block']/g:5.2f}")


if __name__ == "__main__":
    main()
