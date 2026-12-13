你是 C++ 游戏 AI 调试专家。只输出结论，不寒暄。

# 现象
真实引擎回放（ooda vs glm, skybridge, seed 11001）：我方 bot 在 t280 选择格挡，t281-287 格挡硬直恢复，t288 恢复自由，t289 被对手冲刺踢中（击飞），t290-300 向坑滑行，t301 落坑死亡。

# 决策代码（节选）
候选评估函数 safety() 对每个候选方案 pl 调用。近身威胁检查分支：

```cpp
for (int at = 0; at <= N; at += imax(1, N)) {   // at=0 和 at=N 两个时机
    int bestd = -1;
    const int ndd = (cf.block && have_now) ? 4 : 3;
    for (int dd = 0; dd < ndd; ++dd) {
        Plan q = pl;
        q.dodge = la + (dd == 0 ? 0 : dd == 1 ? 6000 : -6000);
        q.dodge_at = imax(free_at, at + 1);
        q.cs_who = dd == 3 ? who : -1;
        q.blk = dd == 3;              // dd==3 = 站着格挡等他进挥砍范围
        Opp op;
        op.who = who; op.react = 0;
        op.ex = E.vx; op.ey = E.vy;
        op.run = at; op.mel = at;     // 对手 at 步后冲刺近战/踢
        const Res r = roll(q, op, H); // 真实引擎前推 H 步
        if (r.invalid) { bestd = H + 1; break; }
        const int v = r.my_death < 0 ? H + 1 : r.my_death;
        bestd = imax(bestd, v);       // ← 聚合方式
        if (bestd > H) break;
    }
    if (bestd <= H && soft) *soft += P.mel_w;   // 风险只记进 soft，不进否决
}
```

推演层调试日志（同一局面）：
```
dd=0: my_death=9    （不侧移 → 第 9 步死）
dd=1: my_death=-1   （侧移+6000 → 存活）
dd=4: my_death=-1   （格挡分支 → 存活）？？但真实引擎里格挡者死了
```

已知：格挡候选最终被选中了，尽管推演层"看见"了死亡风险。

# 问题（各 ≤3 行）
1. 推演看见了风险，为什么决策层仍然选格挡？指出代码中具体的机制（哪一行、什么逻辑后果）。
2. 日志里 dd=4（格挡分支）显示存活，但真实引擎格挡者死亡——这说明 roll() 的格挡模拟和真实引擎之间可能有什么差异？（只提一个最可能的假设）
3. 若只改一行就能让"推演看见的风险改变决策"，改哪一行？

直接作答，总 ≤250 字。
