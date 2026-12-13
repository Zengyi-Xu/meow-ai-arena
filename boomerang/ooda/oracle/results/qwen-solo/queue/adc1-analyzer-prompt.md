# 任务：写 ADC-1 分析脚本

写 `tools_ffi/analyze_darts.py`：分析 DARTLOG 输出，回答"astra 实证闪避率 vs 我们模型覆盖是否系统性悲观"。

输入：argv[1] = DARTLOG 文件（行格式）：
```
DG REL t=93 thr=1 x=.. y=.. vx=.. vy=.. | e0 d=4254 st=0 sp=250
DG RES t=99 thr=1 dur=6 hit=-1 | e0 minD=954
```
REL=离手（thr=投掷者，e<k> 段是敌人 k 的：d=距离 st=状态 sp=速度），RES=结局（hit=被杀者或-1，minD=全程镖与该敌最小距离）。thr 0/1 互为目标，成对用 t 序匹配（同一 thr 的最近前一条 REL）。

分析：
1. 按投掷者分两组（thr=1 是 astra 的镖，thr=0 是我们的镖）。
2. 距离分桶：<2500 / 2500-3500 / 3500-4500 / 4500-5500 / ≥5500。
3. 每桶输出：镖数、kill 数、kill 率、minD 中位数（minD<300 算"擦身"）。
4. 目标速度分桶：sp=0（静止） vs sp>0（移动）的 kill 率对比表。
5. 最后输出一行判据对照：dist<4500 桶 kill 率是否 ≥25%（DESIGN.md 确诊线）。

输出 stdout 纯文本表。纯标准库，容忍缺失/畸形行。只输出代码块。
