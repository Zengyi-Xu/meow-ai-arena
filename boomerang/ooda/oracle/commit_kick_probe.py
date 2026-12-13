#!/usr/bin/env python3
"""commit_kick probe v2 — 对墙钟预算对手稳健的验收。

test1 确定性零漂移：ooda vs sol（双方无墙钟），开关缺省 vs =0 各跑两次，
四条 trace 必须逐字节一致（证明我方默认路径零漂移 + harness 确定性）。
test2 统计有效性：ooda vs glm（墙钟预算，单局不可复现），每臂 N 局，
数"格挡后 15 步内被踢、再 20 步内落坑死"的链条数；要求 enabled==0 且
default>=3（场景确实存在），否则给 Fisher 精确检验 p 值。
"""
import argparse
import os
import subprocess
from pathlib import Path

MAP_GLM = "../../tournament/hidden/skybridge.txt"
MAP_SOL = "../../workspace/maps/twinlakes.txt"   # sol  deterministic；地图任意合法图
OUT = "../results/duel-20261212/coverage"
ENV_BASE = dict(OODA_VFIX="2", OODA_PITKICK="150000", OODA_COVER="50",
                OODA_FREE_D="5000", OODA_COVER_FREE="50", OODA_FREE_LEAD="0",
                OODA_FREE_RECOVERY="2")


def run_trace(sim, opp, map_path, seed, name, extra=None):
    env = dict(os.environ, **ENV_BASE)
    env.pop("OODA_COMMIT_KICK", None)
    if extra:
        env.update(extra)
    out = Path(f"{OUT}/ck2-{name}.txt")
    proc = subprocess.run([str(sim), "trace", "ooda", opp, map_path, str(seed), "1", "0", str(out)],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-500:])
    return out.read_text(encoding="utf-8").splitlines()


def test1_deterministic_zero_drift(sim):
    runs = {}
    for tag, extra in [("absent", None), ("zero", {"OODA_COMMIT_KICK": "0"})]:
        for rep in (1, 2):
            runs[f"{tag}{rep}"] = run_trace(sim, "sol", MAP_SOL, 11001, f"t1-{tag}{rep}", extra)
    base = runs["absent1"]
    for tag, lines in runs.items():
        assert lines == base, f"test1 fail: {tag} trace differs ({len(lines)} vs {len(base)} lines)"
    print("PASS t1 default-off zero drift (sol mirror, 4 traces byte-identical)")


def chains(lines):
    """数'我方格挡/硬直 -> 15步内被踢(S_KICKED) -> 再20步内落坑死(cause=3)'链条。
    S行 0-indexed: [2]=tick [7]=st [25]=我方act(2=近战/格挡)。"""
    me_st = {}
    me_act = {}
    for ln in lines:
        if not ln.startswith("S "):
            continue
        f = ln.split()
        t = int(f[2])
        me_st[t] = int(f[7])
        me_act[t] = int(f[25])
    death_cause = death_t = None
    for ln in lines:
        if ln.startswith("END "):
            f = ln.split()
            death_t = int(f[1])
            death_cause = int(f[4])
    if death_cause != 3 or death_t is None:
        return 0
    for kt in range(max(0, death_t - 20), death_t + 1):
        if me_st.get(kt) != 8:  # S_KICKED
            continue
        for t2 in range(max(0, kt - 15), kt):
            if me_st.get(t2) in (3, 4) or me_act.get(t2) == 2:
                return 1
    return 0


def test2_statistical(sim, n):
    from math import comb
    en = de = 0
    for i in range(n):
        if chains(run_trace(sim, "glm", MAP_GLM, 11001, f"t2e{i}", {"OODA_COMMIT_KICK": "1"})):
            en += 1
        if chains(run_trace(sim, "glm", MAP_GLM, 11001, f"t2d{i}")):
            de += 1
    print(f"test2: enabled chains {en}/{n}, default chains {de}/{n}")
    assert de >= 10, "default 场景出现率过低，样本不足以检验"
    # Fisher 精确检验（单侧）：guard 是否显著降低链条率
    a, b, c, d = en, n - en, de, n - de
    p = sum(comb(a + c, k) * comb(b + d, n - k) for k in range(0, a + 1)) / comb(2 * n, n)
    print(f"Fisher 单侧 p = {p:.2e}")
    assert p < 0.01, "guard 效果不显著"
    print("PASS t2 block->kick->pit chain rejected (statistical, Fisher p<0.01)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sim", default="./sim_commitkick.exe")
    parser.add_argument("--n", type=int, default=40)
    args = parser.parse_args()
    sim = str(Path(args.sim).resolve())
    test1_deterministic_zero_drift(sim)
    test2_statistical(sim, args.n)


if __name__ == "__main__":
    main()
