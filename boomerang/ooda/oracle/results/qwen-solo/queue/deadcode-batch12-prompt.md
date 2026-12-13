# 任务：player.cpp 死开关删除 batch1+2（输出 unified diff，不要直接改文件）

依据已完成的死开关盘点（phase0b-audit-prev.md + phase0b-final 结论，已提供），执行删除前两批。
**只删这两批，batch3/4（成簇块、commit_kick 主干）和 throw_model 簇不要动。**

## Batch 1：零引用叶子
- ghost_no_throw（字段，零使用点）：删除声明。

## Batch 2：仅表达式恒等类（删除字段 + 恒等使用点，保持其余代码编译）
- pre_fix（197；使用点 673,678,2112,2131；恒 +0）
- aim_lead（196；使用点 807,839；op.lead 恒 -1）
- actual_dodge（226；使用点 801,831）
- recall_mode（215；使用点 1705）
- kickstun_any（218；使用点 2020,2052）
- cover_close / cover_close_d（153–154；使用点 2150，三元恒取 cover_now → 把该三元简化为 cover_now）
- close_d / close_c（209–210；使用点 1995，close 恒 false → 简化 1995 行表达式）
- nokick（216；使用点 1948；DUEL 分支。注意保留 nokick_multi 相关逻辑——若 1948 处只用 P.nokick，把条件整体删除；若与 nokick_multi 耦合，保守处理：保留表达式但标【风险】不动）
- ffa_commit_lag（239；使用点 915）
- ffa_commit_aim（241；使用点 2110）
- ffa_cover_unarmed（235；使用点 2154）
- dashml_armed（177；使用点 2023–2024）
- ffa_dashml_unarmed（265；使用点 1950）
- ffa_throw_safe（258；使用点 1998）、ffa_soft_tol（259；1999）、ffa_throw_far（260；2069）

## 硬约束
1. 每个删除给出 unified diff hunk；被删使用点处的表达式必须化简为编译等价形式。
2. 若某使用点上下文你无法从行号区间完全看清，该开关标【跳过】不动，不要猜。
3. 不动行 80-87 权重表；不动 DS 统计结构（字段删了会导致 DS.xxx 引用编译错，遇到时一并删该 DS 计数行并在 diff 注明）。
4. 零行为漂移：这些都是默认关/恒等路径，化简后默认路径行为必须逐位不变——diff 后附 ≤8 行论证。

输出：diff + 论证 + 【跳过】清单。
