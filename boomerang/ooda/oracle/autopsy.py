#!/usr/bin/env python3
"""Loss autopsy over `sim trace` files: classify every death by context.

Trace format (produced by `sim trace <me> <opp> <map> <seed0> <games> <seat> <out>`):
  GAME <gi> <seed> <seat>
  S <t> me(x y vx vy st timer cd dst dx dy dage) foe(...) act_me(act mx my ax ay) act_foe(...) me_alive
  END <t> <over> <winner> <me_cause> <me_killer> <foe_cause> <foe_killer>

State codes: 0 free,1 throw windup,2 thrown recovery,3 slash windup,4 slashed recovery,
  5 kick windup,6 kicked recovery,7 dash,8 stun,9 recall,10 dead
Dart codes: 0 hand,1 out,2 back,3 ground,4 rise,5 gone,6 call
Causes: 1 dart,2 slash,3 fall
"""
import collections
import glob
import math
import sys
from pathlib import Path

ST = {0: "free", 1: "throwwind", 2: "thrownrec", 3: "slashwind", 4: "slashrec",
      5: "kickwind", 6: "kickrec", 7: "dash", 8: "stun", 9: "recall", 10: "dead"}
DST = {0: "hand", 1: "out", 2: "back", 3: "ground", 4: "rise", 5: "gone", 6: "call"}
CAUSE = {0: "none", 1: "dart", 2: "slash", 3: "fall"}
ACT = {0: "none", 1: "throw", 2: "melee", 3: "dash", 4: "recall"}


def parse(path):
    games = []
    cur = None
    for ln in open(path):
        p = ln.split()
        if not p:
            continue
        if p[0] == "GAME":
            cur = {"gi": int(p[1]), "seed": int(p[2]), "seat": int(p[3]), "steps": [], "end": None}
            games.append(cur)
        elif p[0] == "S":
            n = int(p[1])
            v = [int(x) for x in p[2:2 + n]]
            cur["steps"].append(v)
        elif p[0] == "END":
            cur["end"] = [int(x) for x in p[1:]]
    return games


def idx_step(v):
    # v: t, me 12 fields (x y vx vy st timer cd dst dx dy dage), foe 12, act_me 5, act_foe 5, alive
    d = {}
    d["t"] = v[0]
    d["mx"], d["my"], d["mvx"], d["mvy"] = v[1], v[2], v[3], v[4]
    d["mst"], d["mtimer"], d["mcd"] = v[5], v[6], v[7]
    d["mdst"], d["mdx"], d["mdy"], d["mdage"] = v[8], v[9], v[10], v[11]
    d["fx"], d["fy"], d["fvx"], d["fvy"] = v[12], v[13], v[14], v[15]
    d["fst"], d["ftimer"], d["fcd"] = v[16], v[17], v[18]
    d["fdst"], d["fdx"], d["fdy"], d["fdage"] = v[19], v[20], v[21], v[22]
    d["mact"], d["mmx"], d["mmy"], d["max"], d["may"] = v[23], v[24], v[25], v[26], v[27]
    d["fact"], d["fmx"], d["fmy"], d["fax"], d["fay"] = v[28], v[29], v[30], v[31], v[32]
    return d


def heading(vx, vy):
    return math.atan2(vy, vx)


def angdiff(a, b):
    d = abs(a - b) % (2 * math.pi)
    return min(d, 2 * math.pi - d)


def classify(game, rec):
    steps = [idx_step(v) for v in game["steps"]]
    end = game["end"]  # t, over, winner, me_cause, me_killer, foe_cause, foe_killer
    t_end, over, winner, mcause, mkiller, fcause, fkiller = end
    last = steps[-1]
    rec["t_death"] = last["t"]
    rec["cause"] = mcause
    rec["phase"] = "collapse" if last["t"] >= 240 else "early"
    rec["foe_cause"] = fcause
    rec["draw"] = (winner < 0)

    if mcause == 0:
        return rec  # we survived

    # distance / geometry at moment before the killing step
    dx, dy = last["fx"] - last["mx"], last["fy"] - last["my"]
    dist = math.hypot(dx, dy)
    rec["dist"] = dist
    rec["st_death"] = last["mst"]
    rec["dst_death"] = last["mdst"]
    rec["foe_st_death"] = last["fst"]
    rec["foe_dst_death"] = last["fdst"]

    # locate the killer's dart release: first step where foe dart becomes OUT
    rel = None
    prev = steps[0]["fdst"]
    for i, s in enumerate(steps):
        if s["fdst"] == 1 and prev != 1:
            rel = i
        prev = s["fdst"]
    if rel is not None and mcause == 1:
        # `rel` is the index of the first pre-step snapshot where dart is OUT.
        # The release resolved at the end of step rel-1; use state at t of snapshot rel-1.
        ri = max(0, rel - 1)
        r = steps[ri]
        rec["flight"] = last["t"] - r["t"]
        rec["rel_t"] = r["t"]
        rec["st_rel"] = r["mst"]
        rec["dst_rel"] = r["mdst"]
        rec["foe_st_rel"] = r["fst"]
        rec["dist_rel"] = math.hypot(r["fx"] - r["mx"], r["fy"] - r["my"])
        # our movement intent at release (velocity vs direction to foe)
        vx, vy = r["mvx"], r["mvy"]
        sp = math.hypot(vx, vy)
        ux, uy = (r["fx"] - r["mx"]) / max(1e-9, rec["dist_rel"]), (r["fy"] - r["my"]) / max(1e-9, rec["dist_rel"])
        c = (vx * ux + vy * uy) / sp if sp > 30 else 0.0
        rec["speed_rel"] = sp
        rec["intent"] = "approach" if c > 0.5 else ("retreat" if c < -0.5 else ("lateral" if sp > 30 else "still"))
        # heading stability over the previous 4 steps
        ch = 0
        for j in range(max(0, ri - 4), ri):
            a, b = steps[j], steps[j + 1]
            va = (a["mx"] - steps[j - 1]["mx"], a["my"] - steps[j - 1]["my"]) if j > 0 else (0, 0)
            vb = (b["mx"] - a["mx"], b["my"] - a["my"])
            if abs(va[0]) + abs(va[1]) > 20 and abs(vb[0]) + abs(vb[1]) > 20:
                if angdiff(heading(*va), heading(*vb)) > 0.5:
                    ch += 1
        rec["turns_4"] = ch
        # foe readiness before the throw: consecutive steps foe dart in hand
        k = 0
        j = ri - 1
        while j >= 0 and steps[j]["fdst"] == 0:
            k += 1
            j -= 1
        rec["foe_hand_steps"] = k
        # our own action at/just before release
        rec["mact_rel"] = r["mact"]
        rec["mact_hist"] = [steps[max(0, ri - k2)]["mact"] for k2 in range(6, -1, -1)]
        # how long since we last threw
        lt = None
        for j in range(ri, -1, -1):
            if steps[j]["mact"] == 1:
                lt = ri - j
                break
        rec["since_my_throw"] = lt
        # was the killing dart still outbound or already returning at death?
        rec["kill_dart_phase"] = DST.get(last["fdst"], "?")
    # action history last 6 steps for all deaths
    rec["act_hist"] = [s["mact"] for s in steps[-6:]]
    rec["foe_act_hist"] = [s["fact"] for s in steps[-6:]]
    # for slash deaths: what were we doing
    if mcause == 2:
        rec["st_death"] = last["mst"]
        rec["dist"] = dist
        rec["foe_st_death"] = last["fst"]
    # fall deaths: were we stunned (kicked) and was collapse active
    if mcause == 3:
        rec["st_death"] = last["mst"]
        rec["collapse_active"] = last["t"] >= 240
    return rec


def summarize(rows, label):
    if not rows:
        return
    n = len(rows)
    print(f"\n### {label}: {n} deaths ({n/228*100:.0f}% of 228 games)")
    by = collections.Counter(r["cause"] for r in rows)
    print("  cause:", {CAUSE[k]: v for k, v in by.most_common()})
    # dart deaths detail
    dr = [r for r in rows if r["cause"] == 1 and "st_rel" in r]
    if dr:
        print(f"  --- dart deaths n={len(dr)}")
        c1 = collections.Counter(ST.get(r["st_rel"], "?") for r in dr)
        print("    our state at release:", dict(c1.most_common()))
        armed = sum(1 for r in dr if r["dst_rel"] == 0)
        print(f"    armed at release: {armed}/{len(dr)} ({armed/len(dr)*100:.0f}%)")
        c2 = collections.Counter(r["intent"] for r in dr)
        print("    our movement intent:", dict(c2.most_common()))
        c3 = collections.Counter(f"{r['dist_rel']/1000:.1f}m" for r in dr)
        print("    release distance:", dict(c3.most_common()))
        c4 = collections.Counter(r["turns_4"] for r in dr)
        print("    heading turns in last 4 steps:", dict(c4.most_common()))
        print("    foe hand-ready steps before throw: med",
              sorted(r["foe_hand_steps"] for r in dr)[len(dr)//2])
        c5 = collections.Counter(DST.get(r["foe_st_rel"], "?") for r in dr)
        print("    foe state at release:", dict(c5.most_common()))
        c6 = collections.Counter(r["kill_dart_phase"] for r in dr)
        print("    killing dart phase at death:", dict(c6.most_common()))
        c7 = collections.Counter(r["phase"] for r in dr)
        print("    phase:", dict(c7.most_common()))
        # action pattern right before release
        pat = collections.Counter(tuple(r["mact_hist"][-3:]) for r in dr)
        print("    our last-3 actions before release (top):",
              {tuple(ACT[a] for a in k): v for k, v in pat.most_common(6)})
        med = sorted(r["flight"] for r in dr)[len(dr)//2]
        print("    median flight steps:", med)
    # slash deaths
    sr = [r for r in rows if r["cause"] == 2]
    if sr:
        print(f"  --- slash deaths n={len(sr)}")
        print("    our state:", dict(collections.Counter(ST.get(r["st_death"], "?") for r in sr).most_common()))
        print("    foe state:", dict(collections.Counter(ST.get(r["foe_st_death"], "?") for r in sr).most_common()))
        print("    dist med:", sorted(r["dist"] for r in sr)[len(sr)//2])
        print("    our last-6 actions:", dict(collections.Counter(tuple(ACT[a] for a in r["act_hist"]) for r in sr).most_common(4)))
    # fall deaths
    fr = [r for r in rows if r["cause"] == 3]
    if fr:
        print(f"  --- fall deaths n={len(fr)}")
        print("    our state:", dict(collections.Counter(ST.get(r["st_death"], "?") for r in fr).most_common()))
        print("    collapse active:", dict(collections.Counter(r.get("collapse_active") for r in fr)))
        print("    dist med:", sorted(r["dist"] for r in fr)[len(fr)//2])


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "/tmp"
    prefix = sys.argv[2] if len(sys.argv) > 2 else "tr_ooda"
    for d in sorted(glob.glob(f"{root}/{prefix}_*")):
        opp = Path(d).name.split("_")[-1]
        rows = []
        games = 0
        for f in sorted(glob.glob(f"{d}/*.txt")):
            for g in parse(f):
                games += 1
                r = classify(g, {"map": Path(f).name.rsplit("_", 1)[0]})
                if r["cause"] != 0:
                    rows.append(r)
        summarize(rows, f"{prefix} vs {opp} ({games} games)")
        # per map breakdown of death causes
        mm = collections.defaultdict(collections.Counter)
        for r in rows:
            mm[r["map"]][CAUSE[r["cause"]]] += 1
        if mm:
            print("    by map:", {k: dict(v) for k, v in mm.items()})


if __name__ == "__main__":
    main()
