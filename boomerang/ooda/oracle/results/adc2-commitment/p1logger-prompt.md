# 任务：写 P1 探针的每 tick 日志代码（C++，将被插入现有引擎）

背景：`sim.cpp` 的 diag 模式已有 DARTLOG（镖事件日志，env 门控 `DARTLOG=1`）。现在要加**每 tick 一行 JSON** 的 P1 日志（env 门控 `P1LOG=1`），用于推断对手 DASH 触发器。

## 插入位置
diag 模式的 while 循环内、`d.g.step(acts)` **之后**（与现有 DARTLOG 块同区域）。循环内已有每步快照：`pre[2]`（step 前的 Player）、`pred[2]`（step 前的 Dart）、`t0`（step 前的 t）、`acts[2]`、seat。

## 需要输出的行（一条 fprintf 到 stderr）
`P1 {"tick":T,"seed":S,"ep":E,"o_pos":[x,y],"o_vel":[x,y],"o_act":A,"o_dart":D,"o_cd":C,`
`"a_true_st":N,"a_true_pos":[x,y],"a_true_vel":[x,y],"a_act":A2,"a_dash_pre":B,`
`"a_obs_st":N2,"a_obs_pos":[x,y],"dist":R,"los":L,"home_d":H}`

字段定义：
- T=t0（决策时刻 tick），S=seed0，E=局号 gi
- o_* = 我方（seat）：pos/vel（step 后的 d.g.p[seat]）、o_act=acts[seat].act（整数）、o_dart=d.g.d[seat].st、o_cd=d.g.p[seat].cd
- a_true_* = 对手真值（1-seat，step 后 d.g.p）：st/pos/vel、act（无法直接拿到对手动作——用 st 变化推断：若 st 与上一步不同则记 st 值，否则 -1；简化：直接记 st）、a_dash_pre = (st==7)（是否 DASH 中）
- a_obs_* = 对手观察值（**模拟 DELAY=4**：用本局内的历史环形缓冲，取 4 步前的 a_true 快照；开局不足 4 步则记 null）
- dist = 双方距离、los = 1（简化恒 1）、home_d = 对手到其出生点距离（出生点用本局第一步的 a_true_pos 作为 home 近似）

## 要求
- 纯标准 C++（cstdio），不加新头文件依赖之外的依赖；i64 用 long long。
- 环形缓冲：在 diag 函数的 gi 循环内声明 `long long hist[8][5]` 存最近 8 步的对手 x/y/st（每步末尾右移写入）。
- P1LOG 开关：`static const bool p1log = std::getenv("P1LOG") && std::atoi(std::getenv("P1LOG"));` 放 diag 函数开头（与 dartlog 并列）。
- 只输出完整代码块（一个 if(p1log){...} 语句块 + 环形缓冲声明 + 开关行），不要解释。
