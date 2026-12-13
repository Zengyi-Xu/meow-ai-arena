# 任务：player.cpp 死代码删除 batch4（最后一批，输出 unified diff）

基于已完成的三批删除，batch4 处理遗留死字段与主干：

1. commit_kick（字段+使用点块 ~853-899）+ mel_w / mel_far（211-212 区域，与 commit_kick 同门）。
   删除后检查 safety() 的 use_counter 形参是否还有其他调用方传入 true——若无，可保留形参（保守）
   或一并简化（标【风险】由人决定）。
2. floor_d（163 区域）：batch3 删 E1 块后成为死字段，删字段+其使用点化简。
3. ffa_e1w（252 区域）：同上，死字段删除。
4. jseed 成员 + mix64() 调用：jit 删除后无引用，删成员与相关行（mix64 若还有其他调用方则保留函数）。

## 硬约束
- 每个删除：字段 + 全部使用点；删后默认路径行为逐位不变（这些均默认关，论证从简）。
- 看不清的标【跳过】。不动行 80-87、est_gate、counter_dodge_lag、ffa_push、ffa_block、
  nokick/nokick_multi、dashml_unarmed、herd、throw_model 簇。
- DS 字段若因此零引用，一并删其 dump 行。
输出：unified diff + ≤6 行论证 + 【跳过】清单。
