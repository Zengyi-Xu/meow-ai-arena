# 任务：player.cpp RECALL 早退 → 候选池改造（输出 unified diff，不要直接改文件）

你是 C++ 重构工程师。项目是一个游戏 bot（boomerang/ooda/player.cpp，~2235 行）。
设计文档 docs/PHASE1_REFACTOR.md 规定把 5 个"早退 return"逐步改造成"候选池比较"。
INTERCEPT（出口4）已完成，参考模式见 intercept-pattern.diff（已提供）。

## 你现在负责：出口2 RECALL（player.cpp 约 1705-1712 行）

现状：
```cpp
if (cf.recall && (Me.st == S_RECALL || (free && md.st == D_GROUND && want_recall && !recall_danger)))
    Plan pl;
    pl.first.act = A_RECALL;
    bool mh = false;
    int sf = 0;
    if (safety(pl, foes, true, &mh, &sf) > curH && sf <= 1 && !(mh && P.team)) return fin(pl.first, "RECALL");
}
```

问题：它独占一个早退出口，后面的移动候选（第4节）和出手候选（第5节）完全没机会比较。

## 改造要求（零行为漂移是硬指标）

1. RECALL 不再 `return`。把"eligible 且 safety 通过"的召回记录为一个候选：动作 pl.first、价值 rv = safety(...)（>curH 时才 eligible）、软分 sf。
2. 候选比较点在 think() 尾部、最终 `return fin(cand, candWhy);`（cand/candWhy 已在第1929-1932行附近于 `if (free || dashm)` 之前声明，cand 初值 = 移动最优 pick）。
3. **零漂移等价条件**：旧代码里 recall eligible 时无条件抢占（后面所有候选不再考虑）。因此新代码里 recall 必须在 eligible 时无条件胜出：eligible 判定沿用 `safety > curH && sf <= 1 && !(mh && P.team)`（含外层 `cf.recall && (S_RECALL 状态 或 free&&D_GROUND&&want_recall&&!recall_danger)` 门），胜出条件用 `rv > cand_sv` 时若可能平局则不满足零漂移——你必须先分析 safety() 的返回值域（相对 curH 的上界），在 diff 里说明：要么证明 move_sv 不可能 ≥ recall eligible 时的 rv（严格 > 安全），要么用 >= 并论证平局时选 recall 与旧行为一致（旧行为 recall 抢占 = 平局也选 recall）。
4. 注意 cand_sv 当前只在 `if (free || dashm)` 块内声明（INTERCEPT 改造引入）。RECALL 的比较发生在块外尾部时，需要把 cand_sv 提升到与 cand 同作用域（free||dashm 块之前），初值 = ? 需要想清楚：非 free 情况旧代码 recall 仍然可能抢占（`Me.st == S_RECALL` 分支不要求 free）。所以比较逻辑必须在 free||dashm 块之外、最终 return 之前，且对两条旧路径（S_RECALL 续召回、free 主动召回）都成立。
5. 结构建议：
   - 在 recall 原位置（1706 附近）只计算并记录：`bool recall_ok; Action recall_act; int recall_sv, recall_sf;`（外层作用域变量，默认 recall_ok=false）。
   - 尾部比较：`if (recall_ok && recall_sv > cand_sv) { cand = recall_act; candWhy = "RECALL"; cand_sv = recall_sv; }`（或你论证过的等价形式），放在 free||dashm 块结束后、最终 return 之前。
   - cand_sv 提升声明时初值取 move_sv（move_sv 在移动候选循环里赋值，也在 free||dashm 之前？请核实 move_sv 的声明位置与作用域，若 move_sv 也在块外则直接初值 move_sv；若在块内则初值需另想，并在 diff 说明中论证非 free 路径的等价性）。
6. INTERCEPT 块内的 `int cand_sv = move_sv;` 要相应改为使用提升后的外层 cand_sv（不要再重新声明）。
7. 不改任何评分语义、不加新行为开关、不动 80-87 行的权重表。

## 交付格式

输出一个 unified diff（```diff 代码块），可应用于 player.cpp。diff 之后附：
- 零漂移论证（≤15 行）：safety 值域分析 + 各路径（S_RECALL / free 主动召回 / 非 free）新旧行为对照。
- 你改动中任何一处判断不确定的地方，明确标出【风险】而不是含糊带过。

不要输出完整文件，只输出 diff + 论证。
