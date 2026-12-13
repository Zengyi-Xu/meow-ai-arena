# 任务：写 P1 触发器分析脚本

输入：argv[1] = P1 每 tick 日志（JSONL，行格式见下）。也可能混有 DG 行（镖事件）——跳过非 P1 行。

`P1 {"tick":T,"seed":S,"ep":E,"o_pos":[x,y],"o_vel":[x,y],"o_act":A,"o_dart":D,"o_cd":C,"a_true_st":N,"a_true_pos":[x,y],"a_true_vel":[x,y],"a_act":A2,"a_dash_pre":B,"a_obs_st":N2,"a_obs_pos":[x,y],"dist":R,"los":L,"home_d":H}`

分析（DASH 触发器 = a_dash_pre 从 false→true 的那个 tick 叫 dash_start）：
1. 对每个 dash_start，回溯前 1-6 tick 的协变量：dist、我方速度 |o_vel|、我方 o_act、双方朝向（用 o_vel 与 a_true_vel 的夹角余弦近似）、o_dart（我方镖状态）、home_d。
2. 分层（R3 规格）：距离带 <1500 / 1500-3000 / >3000 × 我方动作类别（o_act 分组：移动/投掷/冲刺/其他）× astra 前态（a_obs_st 是否 0=FREE）。
3. 每层统计：dash_start 次数；对照组 = 同层同协变量但无 dash 的 tick（每 dash_start 配 1 个同层随机非 dash tick）。
4. 输出每层：n、p1(dash率)、lift、RR；以及潜伏期分布（dash_start 前 1/2/3/4/5/6 tick 内可判别事件的比例）。
5. 总判定行（对照 DESIGN 判据）：lift≥0.15 且 RR≥2.5 的层数 / 总层数；≥70% dash_start 有可判别前因的占比。

纯标准库（json/math/statistics 可用）；大文件流式读；输出 stdout 文本表 ≤40 行。只输出代码块。
