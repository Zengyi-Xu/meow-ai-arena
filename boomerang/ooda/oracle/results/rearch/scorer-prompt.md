# 任务：写 REARCH Step 0 离线影子打分器（Python）

输入：argv[1] = SHADOWLOG 文件（SH 候选行 + SHD 裁决行，SH 已按 (t,act,who,d) 配对 stage0/stage2）。
SH 行：`SH {"t":..,"st":0|2,"act":0-4,"who":..,"d":..,"cov":..(-1=被门灭),"hv":..,"sf":..,"fost":..,"fodart":..,"mecd":..}`
SHD 行：`SHD {"t":..,"act":..}`=硬优先级本 tick 最终选择。act: 0=移动 1=投掷 2=近战 3=冲刺 4=召回（5=格挡若出现）。

## 结构
1. `weights.json`（同目录，独立文件，我不改代码只调权重）：12 个特征权重 + 各 act 偏置，初值你按物理直觉给（如 cov 正、hv 正、sf 负、d 按 act 分段）。
2. 特征从 SH 行直接得：cov(覆盖率), hv(安全值), sf(软风险), d(距离), fost(对手状态), fodart(对手镖态), mecd(我冷却)；
   派生：fost!=0 为"对手 committed"指示、覆盖/距离交互等可在 weights 里配。
3. 打分：score = Σ w_i·feat_i + bias[act]。被门灭的候选（st 只有 0 无 2）也参与打分——这就是全分布。

## 输出（≤25 行）
1. 总体一致率：影子最高分候选的 act == SHD 裁决 act 的比例（全部 tick）。
2. 分层一致率：按 SHD 裁决 act 分组（尤其 SHD=1 投掷 与 SHD=2 近战——我们最稀少的决策）。
3. 被门灭候选里影子分数 > 存活最高分的比例（门槛误杀率估计）。
4. 分歧 top-10 样本（t、影子选、硬优先级选、关键特征值）落盘 shadow_disagreements.json。
5. 一行结论：特征集是否够格（一致率≥70% 为及格线）。

纯标准库。只输出代码块。
