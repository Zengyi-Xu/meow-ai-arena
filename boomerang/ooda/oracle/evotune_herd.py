#!/usr/bin/env python3
"""evotune.py — 进化调参（坐标下降）。把调参从 token 循环里摘出来，交给 CPU。

fitness = fixture 胜率（5 对手 x 6 图 x 5 种子 x 2 座位 = 300 局/评估）。
协议：train 种子 21001-21005；每参数沿网格搜索，接受则移动；2 轮清扫。
产物：results/evotune/log.jsonl（每评估一行）；最佳参数写 best.json。
纪律：本脚本只做筛选，最终晋级须 held-out 复核（11001-11019 全量配对，由人触发）。
"""
import argparse
import itertools
import json
import math
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
EP = HERE.parent.parent
WS = EP / "workspace"
OPP = {
    "astra": EP / "bots/gpt-6.2-astra/player.exe",
    "fable": EP / "bots/claude-fable-5.2/player.exe",
    "opus": EP / "bots/claude-opus-5.5/player.exe",
    "sol": EP / "bots/gpt-6.2-sol/player.exe",
    "carbon": EP / "bots/gemini-4-carbon/player.exe",
}
MAPS = [WS / "maps/twinlakes.txt", WS / "maps/yinyang.txt", EP / "tournament/hidden/icefloes.txt",
        EP / "tournament/hidden/ruins.txt", EP / "tournament/hidden/skybridge.txt",
        EP / "tournament/hidden/stonecircle.txt"]
BASE_ENV = dict(OODA_VFIX="2", OODA_PITKICK="150000", OODA_COVER="50",
                OODA_FREE_D="5000", OODA_COVER_FREE="50", OODA_FREE_LEAD="0",
                OODA_FREE_RECOVERY="2", OODA_HERD="0")
# 可调参数网格（机制解释见 EXPERIMENT_LOG；只扫有证据敏感的）
GRID = {
    "OODA_HERD": ["1"],
}


def evaluate(sim, env, opps, seeds, workers, tag, log):
    jobs = [(o, m, s, seat) for o in opps for m in MAPS for s in seeds for seat in (0, 1)]
    e = dict(os.environ, **env)

    def one(job):
        o, m, s, seat = job
        r = subprocess.run([sim, "batch", o, str(m), str(s), "1", str(seat)],
                           capture_output=True, text=True, env=e)
        for ln in r.stdout.splitlines():
            if ln.startswith("G "):
                return int(ln.split("winner")[1].split()[0]) == seat
        return None

    w = l = bad = 0
    per = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for job, res in zip(jobs, ex.map(one, jobs)):
            o = job[0]
            d = per.setdefault(o, [0, 0, 0])
            if res is None:
                bad += 1
                d[2] += 1
            elif res:
                w += 1
                d[0] += 1
            else:
                l += 1
                d[1] += 1
    n = w + l
    wr = (w + 0.5 * (len(jobs) - n - bad)) / len(jobs)
    rec = dict(tag=tag, env={k: env[k] for k in GRID if k in env}, games=len(jobs) - bad,
               winrate=round(wr, 4), w=w, l=l, bad=bad, t=round(time.time()),
               per={k: round(v[0] / max(1, v[0] + v[1]), 3) for k, v in per.items()})
    log.write_text(log.read_text() + json.dumps(rec, ensure_ascii=False) + "\n") if log.exists() else log.write_text(json.dumps(rec, ensure_ascii=False) + "\n")
    return wr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", default="./sim.exe")
    ap.add_argument("--opps", default="astra,fable,opus,sol,carbon")
    ap.add_argument("--train-seeds", default="21001-21019")
    ap.add_argument("--sweeps", type=int, default=2)
    ap.add_argument("--workers", type=int, default=9)
    ap.add_argument("--out", default=str(HERE.parent / "results/evotune-herd"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    log = out / "log.jsonl"
    opps = args.opps.split(",")
    seeds = []
    for p in args.train_seeds.split(","):
        if "-" in p:
            a, b = p.split("-")
            seeds.extend(range(int(a), int(b) + 1))
        else:
            seeds.append(int(p))

    sim = str(Path(args.sim).resolve())
    best_env = dict(BASE_ENV)
    best = evaluate(sim, best_env, opps, seeds, args.workers, "base", log)
    print(f"[evotune] base winrate {best:.3f}", flush=True)

    for sweep in range(args.sweeps):
        improved = False
        for param, values in GRID.items():
            cur = best_env.get(param, BASE_ENV[param])
            for v in values:
                if v == cur:
                    continue
                trial = dict(best_env, **{param: v})
                wr = evaluate(sim, trial, opps, seeds, args.workers, f"s{sweep}-{param}={v}", log)
                mark = ""
                if wr > best + 0.005:
                    best, best_env, improved = wr, trial, True
                    mark = "  <-- accept"
                print(f"[evotune] {param}={v}: {wr:.3f} (best {best:.3f}){mark}", flush=True)
        if not improved:
            break
    (out / "best.json").write_text(json.dumps(dict(env=best_env, train_winrate=best), indent=2), encoding="utf-8")
    print(f"[evotune] done. best {best:.3f}, env={ {k: best_env[k] for k in GRID} }", flush=True)


if __name__ == "__main__":
    sys.exit(main())
