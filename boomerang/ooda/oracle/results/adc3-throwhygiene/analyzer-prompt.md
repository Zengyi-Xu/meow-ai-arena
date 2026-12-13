# 任务：写投掷死亡归因分析脚本（ADC-3）

输入：argv[1] = 混合日志（P1 每 tick JSON 行 + DG 镖事件行，同一次 diag 运行输出，tick 同域可对齐）。

P1 行：我方 o_act/o_pos/o_dart/o_cd，对手 a_true_st/a_dash_pre/a_true_pos，dist/home_d（tick 字段=决策时刻）。
DG 行：`DG REL t=T thr=K ...`（thr=1 是 astra 的镖）/ `DG RES t=T thr=K dur=D hit=H | e0 minD=..`。

## 我方状态机推断（从 o_act 重建）
A_THROW(o_act==1) 被接受的那一步进入 S_THROW 持续 2 步（throw_pre），随后 S_THROWN 2 步（throw_post），然后回 FREE。
即：throw_accepted_tick=t → committed 窗口 [t, t+4)（S_THROW 2 步 + S_THROWN 2 步）。
注意 o_act 只告诉我们"这一步尝试的动作"；用相邻 tick 位置是否实际出手+o_dart 变化（0=在手→飞）交叉验证。

## 分析输出（≤30 行文本）
1. **分母**：总投掷次数（accepted A_THROW 数）、总局数、每局出手数。
2. **per-throw 死亡率**：committed 窗口内我方死亡（日志里没有我方死亡行——用 P1 行流中断/局结束推断：
   同一 (seed,ep) 的 P1 行若 tick 不连续且后续无行=该局结束；用 o_pos 在窗口内突变为下局出生点检测死亡重开）
   ——简化：统计 committed 窗口 [t,t+4) 内是否有 DG RES hit=我方 seat 判定（hit 字段=被杀者 seat；thr=1 且 hit==我方seat）。
   我方 seat = 0（seed 21001 300 0 段）或 1（段 2，seat 参数不同——用每段第一条 P1 行 o_pos 与 DG REL e0/e1 对照推断，或简化按段切换）。
3. **相位分布**：astra 镖命中（或最近接近 minD<720=body_r+dart_r）发生在窗口相位 蓄势1/蓄势2/出镖/后摇1/后摇2/窗口外 的分布。
4. **多发判定**：每次我方 committed 窗口内 astra 有几支镖在飞（0/1/≥2）。
5. **自伤死**：committed 窗口内我方死亡但非 astra 镖（hit!=我方或 thr=1 无 RES）→ 归为自伤，输出次数。

纯标准库，流式读。只输出代码块。
