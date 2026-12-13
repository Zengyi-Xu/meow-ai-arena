#!/usr/bin/env python3
# REARCH Step 0 offline shadow scorer. Usage: python shadow_score.py SHADOWLOG
import sys, os, json
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
WPATH = os.path.join(HERE, "weights.json")

DEFAULT_W = {
  "weights": {
    "cov": 1.0, "hv": 0.8, "sf": -0.6, "d": -0.3,
    "fost": 0.4, "fodart": 0.2, "mecd": -0.5,
    "committed": 0.5, "cov_d": 0.3, "near": 0.6,
    "mecd_ready": 0.4, "fodart_ready": 0.3
  },
  "bias": {"0": 0.0, "1": 0.3, "2": 0.5, "3": -0.2, "4": -0.1, "5": 0.0}
}

def load_weights():
    if not os.path.exists(WPATH):
        with open(WPATH, "w") as f:
            json.dump(DEFAULT_W, f, indent=2)
        return DEFAULT_W
    with open(WPATH) as f:
        return json.load(f)

def feats(c):
    d = c["d"]
    return {
        "cov": c["cov"], "hv": c["hv"], "sf": c["sf"], "d": d,
        "fost": c["fost"], "fodart": c["fodart"], "mecd": c["mecd"],
        "committed": 1.0 if c["fost"] != 0 else 0.0,
        "cov_d": c["cov"] * d / 1000.0,
        "near": 1.0 if d <= 1500 else 0.0,
        "mecd_ready": 1.0 if c["mecd"] <= 0 else 0.0,
        "fodart_ready": 1.0 if c["fodart"] > 0 else 0.0,
    }

def score(c, W):
    f = feats(c)
    s = sum(W["weights"].get(k, 0.0) * v for k, v in f.items())
    return s + float(W["bias"].get(str(c["act"]), 0.0))

def main():
    if len(sys.argv) < 2:
        print("usage: shadow_score.py SHADOWLOG"); sys.exit(1)
    log = sys.argv[1]
    W = load_weights()
    ticks = defaultdict(dict)   # (g,t) -> (act,who,d) -> {"st":set, "c":dict}
    shd = {}                    # (g,t) -> act
    allc = []                   # 全部候选（z 归一化用）
    game = -1
    last_t = -1
    with open(log, errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("SH "):
                try: c = json.loads(line[3:])
                except Exception: continue
                if c["t"] < last_t:   # t 回绕 = 新一局（Bot 每局重建，g 成员恒 0 不可用）
                    game += 1
                last_t = c["t"]
                gt = (game, c["t"])
                key = (c["act"], c.get("who"), c.get("d"))
                e = ticks[gt].setdefault(key, {"st": set(), "c": None})
                e["st"].add(c["st"])
                # 修复：优先使用 stage 2 记录（已评估），stage 0 记录仅作为反事实候选
                # 原逻辑：stage 0 覆盖 stage 2，导致 hv=-1 的占位符覆盖有效值
                if e["c"] is None or (c["st"] == 2 and e["c"]["st"] != 2):
                    e["c"] = c
                    allc.append(c)
            elif line.startswith("SHD "):
                try: r = json.loads(line[4:])
                except Exception: continue
                shd[(game, r["t"])] = r["act"]

    # 每 tick 的 move_sv（支配比较基准）：move 记录(st==2,act==0)的 hv
    tick_msv = {}
    tick_curh = {}  # 新增：记录每 tick 的 curH（用于 hv_need = min(move_sv, curH+1)）
    for gt, cands in ticks.items():
        for e in cands.values():
            c = e["c"]
            if c["act"] == 0 and 2 in e["st"]:
                tick_msv[gt] = c["hv"]
                # 从 move 记录推断 curH：move 的 hv 就是 curH（安全值）
                tick_curh[gt] = c["hv"]

    # z 归一化（跨 act 统一量纲；常数特征 std=0 保持 0）
    def feats_m(c, gt):
        f = feats(c)
        msv = tick_msv.get(gt, 0)
        curh = tick_curh.get(gt, 0)
        # 修复：与脊柱 hv_need = min(move_sv, curH+1) 对齐
        # 当 move_sv > curH+1 时，脊柱允许 hv >= curH+1 的攻击
        # 影子应使用 hv_need = min(msv, curh+1) 作为基准
        hv_need = min(msv, curh + 1) if curh > 0 else msv
        f["margin"] = (c["hv"] - hv_need) if c["act"] != 0 else 0.0
        return f
    keys = [k for k in feats(allc[0]).keys()] if allc else []
    keys = keys + ["margin"]
    stats = {}
    for k in keys:
        vs = [feats_m(c, None)[k] for c in allc]
        mu = sum(vs) / len(vs)
        sd = (sum((v - mu) ** 2 for v in vs) / len(vs)) ** 0.5
        stats[k] = (mu, sd)

    def score_n(c, gt):
        f = feats_m(c, gt)
        s = sum(W["weights"].get(k, 0.0) * ((f[k] - stats[k][0]) / stats[k][1] if stats[k][1] > 1e-9 else 0.0)
                for k in keys)
        return s + float(W["bias"].get(str(c["act"]), 0.0))

    total = agree = 0
    best_act = {}
    by_act = defaultdict(lambda: [0, 0])
    killed_wins = killed_ticks = 0
    dis = []
    for gt, cands in ticks.items():
        if gt not in shd: continue
        total += 1
        hard = shd[gt]
        best = None  # (score, cand, killed)
        best_alive = None
        for e in cands.values():
            c = e["c"]
            killed = 2 not in e["st"]
            s = score_n(c, gt)
            if best is None or s > best[0]:
                best = (s, c, killed)
            if not killed and (best_alive is None or s > best_alive[0]):
                best_alive = (s, c)
        if best is None: continue
        best_act[gt] = best[1]["act"]
        if best[1]["act"] == hard:
            agree += 1; by_act[hard][0] += 1
        by_act[hard][1] += 1
        if best[2]:
            killed_ticks += 1
            if best_alive is None or best[0] > best_alive[0]:
                killed_wins += 1
        if best[1]["act"] != hard:
            dis.append({"gt": gt, "shadow_act": best[1]["act"], "hard_act": hard,
                        "margin": round(best[0] - (best_alive[0] if best_alive else -1e9), 4),
                        "feats": {k: round(v, 4) for k, v in feats(best[1]).items()}})

    dis.sort(key=lambda x: -x["margin"])
    out = os.path.join(os.path.dirname(os.path.abspath(log)) or ".", "shadow_disagreements.json")
    with open(out, "w") as f:
        json.dump(dis[:10], f, indent=2)

    rate = agree / total * 100 if total else 0.0
    shadow_atk = sum(1 for gt in ticks if gt in shd and best_act.get(gt, 0) != 0)
    hard_atk = sum(1 for gt, a in shd.items() if a != 0 and gt in ticks)
    print(f"ticks={total} disagreements={len(dis)}")
    print(f"initiative: shadow攻击率 {shadow_atk/total*100:.2f}% vs spine攻击率 {hard_atk/total*100:.2f}%")
    print(f"overall agreement: {rate:.1f}% ({agree}/{total})")
    parts = [f"{a}:{v[0]}/{v[1]}({v[0]/v[1]*100:.0f}%)" for a, v in sorted(by_act.items())]
    print("by SHD act: " + " ".join(parts))
    kr = killed_wins / killed_ticks * 100 if killed_ticks else 0.0
    print(f"gate-kill rate: killed>alive in {kr:.1f}% of ticks ({killed_wins}/{killed_ticks})")
    print(f"top-10 disagreements -> {out}")
    print(f"CONCLUSION: {'PASS' if rate >= 70 else 'FAIL'} (feature set {'sufficient' if rate >= 70 else 'insufficient'}, threshold 70%)")

if __name__ == "__main__":
    main()
