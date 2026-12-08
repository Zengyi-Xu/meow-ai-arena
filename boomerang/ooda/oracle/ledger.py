#!/usr/bin/env python3
"""Action ledger: aggregate per-action stats over the fixed fixture.

Usage: python3 ledger.py [sim_exe] [--seeds 21001-21005] [--workers 7]
"""
import subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import fixture as F

SIM = sys.argv[1] if len(sys.argv) > 1 else "./sim4"
seeds = F.parse_seeds(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[2] == "--seeds" else list(range(21001, 21006))
OPPS = ["astra", "fable", "opus", "sol", "carbon"]
MAPS = [F.MAPS[m] for m in ["twinlakes", "yinyang", "icefloes", "ruins", "skybridge", "stonecircle"]]
FIELDS = ["throw", "slash", "kick", "dash", "recall", "block", "catch", "k_dart", "k_slash", "k_fall", "cause", "killer"]


def one(job):
    opp, mp, sd, seat = job
    r = subprocess.run([SIM, "ledger", opp, str(mp), str(sd), "1", str(seat)],
                       capture_output=True, text=True)
    for ln in r.stdout.splitlines():
        if ln.startswith("L "):
            p = ln.split()
            vals = [int(x) for x in p[2:]]
            return job, vals
    return job, None


def main():
    jobs = [(o, mp, sd, s) for o in OPPS for mp in MAPS for sd in seeds for s in (0, 1)]
    agg = {o: dict(g=0, w=0, me={k: 0 for k in FIELDS}, foe={k: 0 for k in FIELDS},
                   dead={0: 0, 1: 0, 2: 0, 3: 0}, foe_dead={0: 0, 1: 0, 2: 0, 3: 0}) for o in OPPS}
    with ThreadPoolExecutor(max_workers=7) as ex:
        for (opp, mp, sd, seat), v in ex.map(one, jobs):
            if v is None:
                continue
            a = agg[opp]
            a["g"] += 1
            a["w"] += 1 if v[1] == seat else 0
            me = dict(zip(FIELDS, v[4:16]))
            foe = dict(zip(FIELDS, v[16:28]))
            for k in FIELDS:
                a["me"][k] += me[k]
                a["foe"][k] += foe[k]
            a["dead"][me["cause"]] += 1
            a["foe_dead"][foe["cause"]] += 1

    print(f"{'opp':8s} {'games':>5s} {'win%':>6s} | {'myThrow':>7s} {'dartK':>5s} {'hit%':>5s} {'blocked':>7s} "
          f"| {'hisThrow':>8s} {'hisK':>5s} {'hisHit%':>7s} {'Iblock':>6s} "
          f"| {'myDeaths d/s/f':>15s} {'hisDeaths d/s/f':>15s}")
    for o in OPPS:
        a = agg[o]
        g = max(1, a["g"])
        mt = a["me"]["throw"]; mk = a["me"]["k_dart"]; mb = a["foe"]["block"]
        ft = a["foe"]["throw"]; fk = a["foe"]["k_dart"]; fb = a["me"]["block"]
        print(f"{o:8s} {a['g']:5d} {a['w']/g*100:6.1f} | {mt:7d} {mk:5d} {mk/max(1,mt)*100:5.1f} "
              f"{mb/max(1,mt)*100:6.1f}% | {ft:8d} {fk:5d} {fk/max(1,ft)*100:7.1f} {fb/max(1,ft)*100:5.1f}% "
              f"| {a['dead'][1]:5d}/{a['dead'][2]:4d}/{a['dead'][3]:5d} {a['foe_dead'][1]:8d}/{a['foe_dead'][2]:3d}/{a['foe_dead'][3]:4d}")
    print("\n动作构成（每局次数）:")
    print(f"{'opp':8s} | {'我方 throw/slash/kick/dash/recall/block':>42s} | {'对手 throw/slash/kick/dash/recall/block':>42s}")
    for o in OPPS:
        a = agg[o]
        g = max(1, a["g"])
        m = a["me"]; f = a["foe"]
        print(f"{o:8s} | {m['throw']/g:6.2f}/{m['slash']/g:5.2f}/{m['kick']/g:5.2f}/{m['dash']/g:5.2f}/{m['recall']/g:6.2f}/{m['block']/g:6.2f} "
              f"| {f['throw']/g:6.2f}/{f['slash']/g:5.2f}/{f['kick']/g:5.2f}/{f['dash']/g:5.2f}/{f['recall']/g:6.2f}/{f['block']/g:6.2f}")
    # totals
    tot = dict(g=sum(a["g"] for a in agg.values()), w=sum(a["w"] for a in agg.values()))
    for k in FIELDS:
        tot.setdefault("me", {})[k] = sum(a["me"][k] for a in agg.values())
        tot.setdefault("foe", {})[k] = sum(a["foe"][k] for a in agg.values())
    mt = tot["me"]["throw"]; mk = tot["me"]["k_dart"]; ft = tot["foe"]["throw"]; fk = tot["foe"]["k_dart"]
    print(f"{'TOTAL':8s} {tot['g']:5d} {tot['w']/max(1,tot['g'])*100:6.1f} | {mt:7d} {mk:5d} {mk/max(1,mt)*100:5.1f} "
          f"{tot['foe']['block']/max(1,mt)*100:6.1f}% | {ft:8d} {fk:5d} {fk/max(1,ft)*100:7.1f} "
          f"{tot['me']['block']/max(1,ft)*100:5.1f}%")
    print("\nlegend: d=被镖 s=被砍 f=落坑 (cause 1/2/3); blocked = 对手格挡数/我方扔镖数; Iblock = 我方格挡数/对方扔镖数")


if __name__ == "__main__":
    main()
