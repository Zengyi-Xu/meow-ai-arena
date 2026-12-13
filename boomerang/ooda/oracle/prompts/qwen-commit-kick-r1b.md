你的上一轮输出因长度截断，但分析已完成且方向正确（imax 聚合缺陷：任一躲闪分支存活即把 bestd 顶到 H+1，死亡风险被丢弃，worst 不更新，格挡候选因此通过否决）。

现在不要重复推理。**直接输出最终答案**，两部分，不要别的：

1. 根因：≤5 行。
2. unified diff：针对 player.cpp 的最小补丁（≤40 行新/改行），要点：
   - 当 `kick_only && P.commit_kick==1` 且被评估的候选本身是格挡（pl.blk 或 dd==3 语义）时，必须把"该承诺方案自身的死亡"计入 worst：即对原始 pl（不做躲闪替代）跑 roll，若 my_death>=0 则 `worst = imin(worst, my_death)`，不能被其他躲闪分支的存活结果掩盖；
   - 所有新逻辑包在 `P.commit_kick==1` 内，默认路径零改动；
   - 用你看到的代码片段中的标识符（safety、Plan、Opp、roll、imin、imax、free_at、have_now、cf.block、P.mel_far、P.commit_kick），上下文行从旧方案代码中取；
   - diff 格式 `--- a/player.cpp` / `+++ b/player.cpp`，带 @@ 块。

如果你的补丁需要 safety() 之外的调用点配合，一并给出。输出总长度控制在 3000 字内。
