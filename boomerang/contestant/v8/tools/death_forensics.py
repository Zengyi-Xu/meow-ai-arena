"""Death forensics for DART-REPLAY 2 files.

When our seat dies to a dart, how many steps of *warning* did the
observation actually give us?

The observation at step t shows the world at step t-DELAY, and the
decision made at step t takes effect at step t+1.  A dart released at
step r first appears in the observation at step r+DELAY.  So
warning = death - (r + DELAY) is negative when the dart killed us before
we could ever see it.

Usage:
    python death_forensics.py <replay-dir-or-file> [...] [--seat N]
"""
import argparse
import collections
import glob
import math
import os
import sys

DELAY = 4
# player fields, 0-based
ALIVE, X, Y, VX, VY, FACE, ST, TIMER, AX, AY, CD, EXPOSE, KILLS, MSG, VIS, DEAD_T, CAUSE, KILLER = range(18)


def parse(path):
    cfg, frames = {}, []
    with open(path, encoding="utf-8") as fh:
        for ln in fh:
            ln = ln.rstrip("\n")
            if ln.startswith("CFG "):
                for kv in ln[4:].split():
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        try:
                            cfg[k] = int(v)
                        except ValueError:
                            pass
            elif ln.startswith("S "):
                parts = ln.split("|")
                t = int(parts[0].split()[1])
                people, darts = [], []
                for blk in parts[1:]:
                    v = [int(x) for x in blk.split()]
                    if len(v) == 18:
                        people.append(v)
                    elif len(v) == 7:
                        darts.append(v)
                frames.append((t, people, darts))
    return cfg, frames


def replay_files(target):
    if os.path.isdir(target):
        return sorted(glob.glob(os.path.join(target, "g*.txt")),
                      key=lambda p: int("".join(c for c in os.path.basename(p) if c.isdigit()) or 0))
    return [target]


def release_step(frames, owner, death_t):
    """Last step before death_t at which the owner's dart left the hand."""
    last, prev = None, None
    for t, people, darts in frames:
        if t > death_t:
            break
        st = darts[owner][0]
        if prev is not None and st in (1, 6) and prev not in (1, 6):
            last = t - 1
        prev = st
    return last


def analyse(path, seat=None, mine=None):
    cfg, frames = parse(path)
    delay = cfg.get("DELAY", DELAY)
    me = 0 if seat is None else seat
    if mine:
        found = []
        with open(path, encoding="utf-8") as fh:
            for ln in fh:
                if ln.startswith("PLAYER "):
                    toks = ln.split()
                    if toks[3].startswith(mine):
                        found.append(int(toks[1]))
        if not found:
            return None
        me = found[0]
    warnings, ages, dists, states, armed = [], [], [], [], []
    prev = None
    for t, people, darts in frames:
        if t == 0 or len(people) <= me:
            prev = (people, darts)
            continue
        if people[me][ALIVE] or people[me][CAUSE] != 1 or people[me][KILLER] < 0:
            prev = (people, darts)
            continue
        killer = people[me][KILLER]
        if killer >= len(people):
            prev = (people, darts)
            continue
        r = release_step(frames, killer, t)
        if r is None:
            prev = (people, darts)
            continue
        warnings.append(t - 1 - (r + delay))
        ages.append(t - 1 - r)
        # 死的那一帧已经是 dead，看 t-1 帧才是"最后一个决策时的状态"
        pp, dd = prev if prev else (people, darts)
        states.append(pp[me][ST])
        armed.append(1 if dd[me][0] == 0 else 0)
        prev = (people, darts)
        # distance between the two players at release
        fx = fy = None
        for tt, pp, dd in frames:
            if tt == r and len(pp) > max(me, killer):
                fx = math.hypot(pp[me][X] - pp[killer][X], pp[me][Y] - pp[killer][Y])
                break
        if fx is not None:
            dists.append(int(fx))
    return dict(path=path, warnings=warnings, ages=ages, states=states,
                armed=armed, dists=dists)


def bucket(w):
    if w < 0:
        return "never seen"
    if w == 0:
        return "0 (no time to act)"
    if w == 1:
        return "1 step"
    if w <= 3:
        return "2-3 steps"
    return "4+ steps"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="+")
    ap.add_argument("--seat", type=int, default=None)
    ap.add_argument("--name", default=None, help="按回放里的 PLAYER 名前缀找自己的座位")
    args = ap.parse_args()
    rows = []
    for target in args.targets:
        for p in replay_files(target):
            try:
                r = analyse(p, args.seat, args.name)
            except Exception as exc:  # noqa: BLE001
                print("skip", p, exc, file=sys.stderr)
                continue
            if r and r["warnings"]:
                rows.append(r)
    warnings = [x for r in rows for x in r["warnings"]]
    ages = [x for r in rows for x in r["ages"]]
    dists = [x for r in rows for x in r["dists"]]
    states = collections.Counter(x for r in rows for x in r["states"])
    armed = collections.Counter(x for r in rows for x in r["armed"])
    if not warnings:
        print("no dart deaths found")
        return
    n = len(warnings)
    print(f"dart deaths: {n}   games with such deaths: {len(rows)}")
    print(f"warning steps : median {sorted(warnings)[n // 2]}   mean {sum(warnings) / n:.2f}   "
          f"min {min(warnings)}   max {max(warnings)}")
    print(f"dart flight age at death: median {sorted(ages)[len(ages) // 2]}   "
          f"mean {sum(ages) / len(ages):.2f}")
    if dists:
        print(f"range at release (m)   : median {sorted(dists)[len(dists) // 2] / 1000:.2f}   "
              f"mean {sum(dists) / len(dists) / 1000:.2f}")
    hist = collections.Counter(bucket(w) for w in warnings)
    print("warning available to react:")
    for key in ("never seen", "0 (no time to act)", "1 step", "2-3 steps", "4+ steps"):
        if hist.get(key):
            print(f"  {key:<20} {hist[key] * 100.0 / n:5.1f}%  ({hist[key]})")
    print(f"we held our dart at death: {armed.get(1, 0) * 100.0 / n:.1f}%")
    print("our state at the last decision "
          "(0 free,1 throw,2 thrown,3 slash,4 slashed,5 kick,6 kicked,7 dash,8 stun,9 recall):")
    for key in sorted(states):
        print(f"  st {key}: {states[key] * 100.0 / n:5.1f}%")


if __name__ == "__main__":
    main()
