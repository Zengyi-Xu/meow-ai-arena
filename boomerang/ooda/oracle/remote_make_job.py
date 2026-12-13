#!/usr/bin/env python3
"""make_job.py — 组装可空投到"小黑"的自包含评测作业包。

用法： py -3 make_job.py <作业名> <sim二进制>
产物： temp_transit/jobs/<作业名>/  下的完整包 + JOB.md（给小黑上的执行代理）。

包布局刻意镜像仓库相对结构（oracle/、tournament/、workspace/maps、results/），
因为 rank_duel.py 用 parents[2] 定位 tournament，fixture.py 用 EP/workspace 定位地图。
"""
import hashlib
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent            # oracle/
OODA = HERE.parent                                 # boomerang/ooda/
EP = OODA.parent                                     # boomerang/
TRANSIT = Path("D:/BaiduSyncdisk/temp_transit/jobs")

def cp(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

def main():
    name = sys.argv[1]
    sim = Path(sys.argv[2]).resolve()
    pkg = TRANSIT / name
    if pkg.exists():
        shutil.rmtree(pkg)
    # --- 目录嵌套约定：oracle/ 的 parents[2] 与 fixture 的 EP 必须解析到含
    #     tournament/workspace/results 的同一目录（小黑首轮值班发现的缺陷，2026-12-13 修）。
    #     真仓库里 oracle 之上有 boomerang/ooda 两层，包内用 repo/ 复刻这一层。
    REPO = pkg / "repo"
    # --- 评测器 ---
    cp(sim, REPO / "ooda/oracle" / "sim_head.exe")
    for f in ["abx.py", "fixture.py", "rank_duel.py"]:
        cp(HERE / f, REPO / "ooda/oracle" / f)
    # --- 地图 ---
    for m in ["twinlakes.txt", "yinyang.txt"]:
        cp(EP / "workspace/maps" / m, REPO / "workspace/maps" / m)
    # --- score.py 依赖（小黑首轮值班发现漏传，self-test 需要）---
    cp(EP / "workspace/match.py", REPO / "workspace/match.py")
    for m in ["icefloes.txt", "ruins.txt", "skybridge.txt", "stonecircle.txt"]:
        cp(EP / "tournament/hidden" / m, REPO / "tournament/hidden" / m)
    # --- 榜单框架 + 官方档案 ---
    for f in ["bt.py", "rating.py", "score.py"]:
        cp(EP / "tournament" / f, REPO / "tournament" / f)
    cp(EP / "results/games.jsonl.gz", REPO / "results/games.jsonl.gz")
    cp(EP / "results/海选成绩.json", REPO / "results/海选成绩.json")
    # --- 校验和 ---
    sha = hashlib.sha256(sim.read_bytes()).hexdigest()[:16]
    # --- JOB.md ---
    job = JOB_MD.format(name=name, sim_sha=sha, sim_size=sim.stat().st_size)
    (pkg / "JOB.md").write_text(job, encoding="utf-8")
    print(f"package: {pkg}")
    print(f"sim sha256[:16] = {sha}")

JOB_MD = """# {name} — 评测作业（在小黑上执行）

执行者：小黑上的本地代理（MIMO 2.6 / Qwen4-3B）。逐条执行，每条先做"预期检查"，不通过就停止并把错误写进 RESULT/ERROR.txt。

## 环境假设
- Windows + Python 3（`py -3` 或 `python` 都可以，下文用 `py -3`，失败换 `python`）。
- 全部工作在包目录内进行，路径含中文没问题。

## 第 0 步：框架自检（约 20 秒）
```
cd <包目录>
py -3 repo/ooda/oracle/rank_duel.py --self-test
```
预期输出最后一行含 `PASS`。不通过 → 停止，ERROR.txt 记录完整输出。

## 第 1 步：引擎冒烟（约 5 秒）
```
oracle\\sim_head.exe batch sol workspace/maps/twinlakes.txt 11001 1 1
```
预期：stdout 有一行 `G 0 seed 11001 winner ...` 且 `steps` 为整数。 winner 可能是 -1/0/1 都行。

## 第 2 步：基线对战 ×2 遍（噪声底 + BT 数据）
每遍约 12,480 局，16 核全开约 10-15 分钟：
```
cd repo/ooda/oracle
py -3 abx.py --sim ./sim_head.exe --seeds 11001-11080 --opps astra,sol,fable,opus,carbon,hydrogen,grok,deepseek,kimi,qwen,glm,mimo,doubao --workers 14 --cfg base= --json ../RESULT/r1.json
py -3 abx.py --sim ./sim_head.exe --seeds 11001-11080 --opps astra,sol,fable,opus,carbon,hydrogen,grok,deepseek,kimi,qwen,glm,mimo,doubao --workers 14 --cfg base= --json ../RESULT/r2.json
```
预期：每遍结束 stdout 有 `TOTAL ...` 汇总且 `bad=0`。bad>0 → ERROR.txt。
（先 `mkdir ..\\RESULT`）

## 第 3 步：BT 拟合（每遍约 1-3 分钟）
```
cd repo/ooda/oracle
py -3 rank_duel.py --abx ../RESULT/r1.json --config base --boot 2000 --out ../RESULT/bt_r1.txt
py -3 rank_duel.py --abx ../RESULT/r2.json --config base --boot 2000 --out ../RESULT/bt_r2.txt
```
预期：bt_r1.txt / bt_r2.txt 里都有 `ooda` 的分数（数值，越大越强；astra 参考值 ~345）。

## 第 4 步：结果清单
RESULT/ 目录里必须有：r1.json、r2.json、bt_r1.txt、bt_r2.txt、machine.txt、DONE.txt。
machine.txt 内容：CPU 型号、核数、Python 版本（`py -3 -V`）。
DONE.txt 内容：完成时间 + 一句话总结（两遍 BT 值 + 两遍的差 = 该机噪声底）。

## 禁止事项
- 不要改任何输入文件；不要跑第 2 步以外的其他种子/对手。
- 如果某步超过预期时间 3 倍，停止并写 ERROR.txt（附已完成的文件）。
- 同步盘可能有延迟：包目录完整（含本文件 + oracle/sim_head.exe {sim_size} 字节）再开工。

（sim_head.exe sha256[:16] = {sim_sha}，可用 certutil -hashfile oracle\\sim_head.exe SHA256 核对前 16 位）
"""

if __name__ == "__main__":
    main()
