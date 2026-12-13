#!/usr/bin/env python3
# P1 DASH trigger analysis - stdlib only, streaming
import sys, json, math, random
from collections import deque, defaultdict

CAP = 2000
BANDS = ("<1500", "1500-3000", ">3000")
ACTS = ("MOVE", "THROW", "DASH", "OTHER")


def num(v, d=0.0):
    try:
        return float(v)
    except Exception:
        return d


def asbool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "yes", "y")
    return False


def act_cat(a):
    s = str(a).upper()
    if "DASH" in s:
        return "DASH"
    if any(k in s for k in ("THROW", "DART", "FIRE", "SHOOT", "ATTACK")):
        return "THROW"
    if any(k in s for k in ("MOVE", "RUN", "WALK", "CHASE", "FLEE", "SEEK")):
        return "MOVE"
    return "OTHER"


def band(r):
    if r < 1500.0:
        return "<1500"
    if r <= 3000.0:
        return "1500-3000"
    return ">3000"


def cov(rec):
    ov = rec.get("o_vel") or [0.0, 0.0]
    av = rec.get("a_true_vel") or [0.0, 0.0]
    sp = math.hypot(num(ov[0]), num(ov[1]))
    asp = math.hypot(num(av[0]), num(av[1]))
    cos = 1.0
    if sp > 1e-6 and asp > 1e-6:
        cos = (num(ov[0]) * num(av[0]) + num(ov[1]) * num(av[1])) / (sp * asp)
        cos = max(-1.0, min(1.0, cos))
    st = rec.get("a_obs_st")
    return {
        "dist": num(rec.get("dist")),
        "sp": sp,
        "act": act_cat(rec.get("o_act")),
        "cos": cos,
        "dart": asbool(rec.get("o_dart")),
        "home": num(rec.get("home_d")),
        "free": (num(st, -1.0) == 0.0),
        "los": asbool(rec.get("los")),
        "dash": asbool(rec.get("a_dash_pre")),
    }


def events(cur, prev):
    """discriminable antecedent events between prev(t-1) and cur(t)"""
    if cur is None or prev is None:
        return []
    ev = []
    if cur["free"] != prev["free"]:
        ev.append("astra_free")
    if cur["act"] != prev["act"]:
        ev.append("o_act")
    if prev["sp"] > 1e-6 and cur["sp"] > 1.5 * prev["sp"]:
        ev.append("speed_up")
    if cur["los"] and not prev["los"]:
        ev.append("los_on")
    if cur["dart"] != prev["dart"]:
        ev.append("o_dart")
    if band(cur["dist"]) != band(prev["dist"]):
        ev.append("dist_band")
    return ev


def first_latency(h):
    """h: list oldest..newest of cov dicts, len>=2 ; returns k in 1..6 or 0"""
    n = len(h)
    for k in range(1, 7):
        i = n - 1 - k
        if i - 1 < 0:
            break
        if events(h[i], h[i - 1]):
            return k
    return 0


def main():
    if len(sys.argv) < 2:
        print("usage: p1_trigger.py <p1_log.jsonl>")
        return 1
    rnd = random.Random(20240517)
    hist = deque(maxlen=8)
    ticks = 0
    dash_n = 0
    lat = [0] * 8                      # lat[k] = first event at k ticks before
    strat_dash = defaultdict(list)     # key -> [has_antecedent(0/1)]
    res = defaultdict(list)            # key -> reservoir of control flags
    seen = defaultdict(int)

    def add_ctrl(key, flag):
        seen[key] += 1
        L = res[key]
        if len(L) < CAP:
            L.append(flag)
        else:
            j = rnd.randrange(seen[key])
            if j < CAP:
                L[j] = flag

    with open(sys.argv[1], "r", errors="replace") as f:
        for line in f:
            if not line.startswith("P1"):
                continue
            parts = line.split(" ", 1)
            if len(parts) < 2:
                continue
            try:
                rec = json.loads(parts[1])
            except Exception:
                continue
            if not isinstance(rec, dict):
                continue
            ticks += 1
            c = cov(rec)
            prev = hist[-1] if hist else None
            if prev is not None and c["dash"] and not prev["dash"]:
                dash_n += 1
                base = prev if prev is not None else c
                key = (band(base["dist"]), base["act"], "FREE" if base["free"] else "BUSY")
                k = first_latency(list(hist) + [c])
                lat[k] += 1
                strat_dash[key].append(1 if k > 0 else 0)
            elif prev is not None and not c["dash"]:
                base = prev
                key = (band(base["dist"]), base["act"], "FREE" if base["free"] else "BUSY")
                add_ctrl(key, 1 if first_latency(list(hist) + [c]) > 0 else 0)
            hist.append(c)

    rows = []
    for key in sorted(strat_dash, key=lambda k: (BANDS.index(k[0]), ACTS.index(k[1]), k[2])):
        d = strat_dash[key]
        n = len(d)
        p1 = sum(d) / n
        ctl = res.get(key, [])
        p0 = (sum(ctl) / len(ctl)) if ctl else 0.0
        lift = p1 - p0
        rr = float("inf") if p0 <= 0.0 else p1 / p0
        rows.append((key, n, p1, p0, lift, rr))

    print("P1 DASH TRIGGER ANALYSIS  ticks=%d  dash_starts=%d" % (ticks, dash_n))
    print("stratum = dist_band | o_act_cat | astra(a_obs_st==0 -> FREE)")
    print("p1 = P(discriminable antecedent within 6 ticks | dash_start)")
    print("p0 = same for 1 matched non-dash control per dash_start (reservoir)")
    print("%-10s %-6s %-5s %5s %6s %6s %7s %7s" % ("band", "act", "free", "n", "p1", "p0", "lift", "RR"))
    for key, n, p1, p0, lift, rr in rows:
        print("%-10s %-6s %-5s %5d %6.3f %6.3f %7.3f %7s"
              % (key[0], key[1], key[2], n, p1, p0, lift,
                 "inf" if rr == float("inf") else "%.2f" % rr))
    tot = sum(lat[1:7])
    print("latency (first discriminable event k ticks before dash_start): "
          + " ".join("k%d=%d" % (k, lat[k]) for k in range(1, 7))
          + " none=%d" % lat[0])
    if dash_n:
        print("antecedent<=6t: %d/%d = %.1f%%  (k1=%.1f%% k2=%.1f%% k3=%.1f%%)"
              % (tot, dash_n, 100.0 * tot / dash_n,
                 100.0 * lat[1] / dash_n, 100.0 * lat[2] / dash_n, 100.0 * lat[3] / dash_n))
    else:
        print("antecedent<=6t: n/a (no dash_start)")
    passed = sum(1 for r in rows if r[2] - r[3] >= 0.15 and (r[5] == float("inf") or r[5] >= 2.5))
    tot_str = len(rows)
    frac = (100.0 * tot / dash_n) if dash_n else 0.0
    print("VERDICT: strata lift>=0.15 & RR>=2.5 : %d/%d (%.0f%%) | antecedent coverage %.0f%% (need>=70%%) => %s"
          % (passed, tot_str, (100.0 * passed / tot_str) if tot_str else 0.0, frac,
             "PASS" if (tot_str and passed / tot_str >= 0.70 and frac >= 70.0) else "FAIL"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
