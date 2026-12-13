# 任务：player.cpp BLOCK 早退 → 决策阶梯改造（输出 unified diff，不要直接改文件）

你是 C++ 重构工程师。项目 boomerang/ooda/player.cpp（~2235 行，游戏 bot）。
设计 docs/PHASE1_REFACTOR.md：把早退 return 改造成"候选池/决策阶梯"。RECALL 改造可能也在进行中，
**你的 patch 基于以下已知中间状态**（以提供的 player.cpp 上下文为准，若与描述不符以代码为准）：

已知中间状态：
- think() 尾部（约2217-2235行）有统一出口：`return fin(cand, candWhy);`，`cand/candWhy`
  在 `if (free || dashm)` 块之前声明，初值 = 移动最优 pick。
- THROW（bestc>=0）仍是在尾部之前的一个早退 return。
- 尾部结构当前为（缩进示意）：
      if (bestc >= 0) { ...; return fin(bestA, whyAccepted); }
      int cand_sv = move_sv;  // 或已提升到块外
      ... INTERCEPT 块 ...
      return fin(cand, candWhy);   // 以及 free||dashm 块外可能还有第二个最终 return

## 你负责：BLOCK 早退（player.cpp 约 1502-1584 行）

现状（摘要）：`if (free && P.block && cf.block && ihave && ffa_blk != 0) { ...推演... 
for each flying dart { ...定价 V... if (V > block_best) {...block_ok=true;} }
if (block_ok && (sv_stand <= curH || block_best >= P.block_thr)) { ...; return fin(block_act, "BLOCK"); } }`

BLOCK 是当前 think() 里最早的一个早退：触发时跳过 RECALL、移动候选、THROW、INTERCEPT 全部。

## 改造要求（零行为漂移硬指标）

1. BLOCK 不再 `return`。原位置只计算并记录到外层作用域变量：
   `bool block_ok2=false; Action block_act2; double block_best2; int sv_stand2;`（命名自定，避免与现有冲突）。
2. 决策阶梯：在 think() 尾部、RECALL 比较点之前（若 RECALL 改造已合入）或最终 return 之前插入：
   `if (block_ok2 && (sv_stand2 <= curH || block_best2 >= P.block_thr)) return fin(block_act2, "BLOCK");`
   保持旧优先级 BLOCK > RECALL > THROW > INTERCEPT > MOVE 不变。
3. 注意 block 的 eligible 门 `free && P.block && cf.block && ihave && ffa_blk != 0` 保持在原位置
   （它依赖的 g/推演局部变量都在那里），只把"通过后的 return"挪到尾部。
4. 若 RECALL 改造把尾部重排了，以代码实际为准，把 BLOCK 阶梯放在 RECALL 之前即可。
5. 不改评分语义、不加开关、不动行80-87权重表。所有新增外层变量的初始化必须保证
   各条旧路径（block 未触发时）行为完全不变。

## 交付格式
unified diff（```diff 代码块）+ ≤10 行零漂移论证 + 不确定处标【风险】。
只输出 diff + 论证，不要完整文件。
