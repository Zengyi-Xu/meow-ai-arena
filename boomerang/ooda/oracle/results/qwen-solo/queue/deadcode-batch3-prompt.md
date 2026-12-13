# 任务：player.cpp 死开关删除 batch3（成簇默认关块，输出 unified diff）

依据死开关盘点终版执行 batch3（batch1+2 已完成合入）。只动下列项，batch4（commit_kick+mel_w 主干）
和 throw_model 簇仍不要动。

## Batch 3 清单（字段 + 使用点块）
1. evade_zig / evade_zig_period / evade_zig_far（190-192 区域；使用点 ~1827-1834）
2. natw（135；使用点 ~992-999）
3. jit（140；使用点 ~1200-1205, ~1911-1914；注意 jit=0 时 h%(2*0+1)=0 恒等）
4. floor_w / floor_abs（168-169；使用点 ~1395-1408, ~1842-1848）
5. dash_floor_d / dash_floor_w（172-173；使用点 ~1410-1421, ~1850-1861；dash_floor_d 若被
   默认关块外的活代码使用则保留字段只删死块——先确认）
6. ffa_safe_farm 簇 4 参数（244-247；使用点 ~2078-2089, 2091, 2153）
7. ffa_busy（270；使用点 ~937-965，coverage() 内独立块）
8. ffa_keepkick（278；使用点 ~1388-1391, ~1873-1881）
9. ffa_floors / ffa_floor_w（268-269；使用点 ~1863-1871 + floor_w 相关）
10. ffa_endgame（279；使用点 ~1384-1387, ~1503, ~2010；ffa_eg 变量若因此恒假，可一并简化其纯
    表达式使用点，但不要动 ffa_eg 的声明与其他活用途）
11. passive（207；使用点 ~1936, ~2090, ~2096；删除字段+条件，注意 adaptPassive 是另一个变量不要动）

## 硬约束
- 每个簇：删字段 + 删/化简使用点；被删块若含 DS 计数器引用，一并删该 DS 字段及其 dump 行。
- 使用点上下文看不清的整簇标【跳过】，不要猜。
- 不动行 80-87；不动 est_gate/counter_dodge_lag/ffa_push/ffa_block/nokick/nokick_multi/dashml_unarmed。
- diff 后附 ≤8 行零漂移论证（默认路径逐位不变）。本批含 DUEL 可达路径（evade_zig/jit/natw/
  floor_w），论证须逐点说明恒等性。
输出：unified diff + 论证 + 【跳过】清单。
