你是 C++ 游戏 AI 调试专家。只分析、只输出补丁，不寒暄。

# 任务
`player.cpp` 有一个开关 `Params.commit_kick`（默认 0=关）。开关打开时，必须让 AI 在"格挡硬直期间/刚结束"预见到对手冲刺踢击+落坑的死亡链并改选其他动作。验收由真实引擎探针判定（不可修改探针）：

- 测试1（默认关）：trace 与基线逐字节一致（保证默认行为零漂移）。
- 测试2（开关开）：同局面下不得出现"格挡(t280) → 硬直结束 → 被踢(S_KICKED) → 滑行落坑死亡"的链条。

# 真实失败 trace（skybridge, seed 11001, ooda vs glm）
我方=33 号，字段：tick, x, y, vx, vy, st, timer, ..., 第26列=格挡标志
```
t280  7442 6480  0    0   0 0  ... blk=2   ← 开始格挡
t281  7442 6480  0    0   3 1  ...         ← 硬直/格挡恢复倒数
t287  7442 6480  0    0   4 1
t288  7442 6480  0    0   0 0  ... blk=1   ← 恢复自由
t289  7442 6480  -592 96  8 12 ...         ← 被踢中(st=8 S_KICKED)，向坑方向击飞
t290..t300  滑行减速 (vx -592→-50)
t301  落坑死亡（END tick>=300, 死法=3）
```
对手在 t281-t288 期间接近，在我方格挡恢复结束的瞬间（t289）出踢，踢飞方向正对坑。

# 旧方案（已否决，供你参考其思路与失败点）
在 `safety()` 里加 `kick_only` 分支（开关开时近身威胁检查生效），核心代码：

```cpp
// safety() 内，对近身敌人：
if (use_counter && (P.mel_w > 0 || (kick_only && P.commit_kick == 1)) && E.alive && E.st != S_STUN && ilen(E.x-Me.x, E.y-Me.y) < P.mel_far) {
    const i64 la = iatan2(Me.y - E.y, Me.x - E.x);
    for (int at = 0; at <= N; at += imax(1, N)) {   // 只查 at=0 和 at=N 两个时刻
        int bestd = -1;
        const int ndd = (cf.block && have_now) ? 4 : 3;
        for (int dd = 0; dd < ndd; ++dd) {
            Plan q = pl;
            q.dodge = la + (dd==0?0:dd==1?6000:-6000);
            q.dodge_at = imax(free_at, at + 1);
            q.cs_who = dd == 3 ? who : -1;
            q.blk = dd == 3;              // dd==3: 站着等他进挥砍范围
            Opp op; op.who = who; op.react = 0;
            op.ex = E.vx; op.ey = E.vy;
            op.run = at; op.mel = at;     // 对手 at 步后冲刺近战
            const Res r = roll(q, op, H);
            if (r.invalid) { bestd = H+1; break; }
            bestd = imax(bestd, r.my_death < 0 ? H+1 : r.my_death);
            if (bestd > H) break;
        }
        if (bestd <= H) {
            if (soft) *soft += P.mel_w;
            if (kick_only && P.commit_kick == 1) worst = imin(worst, bestd);  // 把踢击风险计入 worst
        }
    }
}
```
调用点：`if (safety(pl, foes, P.commit_kick==1, nullptr, nullptr, P.commit_kick==1) <= curH) continue;`（候选否决逻辑）。

旧方案的调试日志（推演内部，real_dodge 等其余参数同默认）：
```
KICK who=1 at=4 dd=0 free=8 est=9 timer=5 death= 9 invalid=0 best=-1
KICK who=1 at=4 dd=1 free=8 est=9 timer=5 death=-1 invalid=0 best= 9
KICK who=1 at=4 dd=4 free=8 est=9 timer=5 death=-1 invalid=0 best=-1
```
含义：推演已算出"不躲（dd=0）→ 第9步死亡；侧躲（dd=1/4）→ 存活"，但引擎真实对局里我方仍然选了格挡并死亡——即推演层看到了风险，决策层没有改变选择。

# 你要输出的
1. **根因**（≤200字）：为什么推演看见了死亡风险，决策仍选格挡？检查旧方案的接线：风险值(worst)流向了哪里？格挡候选是在哪个评分/否决环节被选中的？safety 的返回值如何影响 block 候选的保留？
2. **最小补丁**：针对 player.cpp 的 unified diff。要求：
   - commit_kick=0 时行为逐位不变（所有新逻辑必须包在 `P.commit_kick == 1` 内）；
   - 不新增环境变量、不改探针、不动其他开关语义；
   - 补丁必须改变决策而不只是"看见"风险（例如：让格挡候选在存在 kick 死亡链时被否决或降分，使侧移/后撤候选胜出）；
   - ≤40 行改动。
3. 若你认为信息不足以定位，列出你需要的 player.cpp 具体行段（函数名+大致行号），不要瞎猜。

背景：safety() 签名 `int safety(const Plan& pl, const std::vector<int>& foes, bool use_counter, bool* mate_hit, int* soft, int kick_only=false)`，返回该计划下"我方最早死亡步数"（>H 表示 H 步内安全）。Plan 含 dodge/dodge_at/blk/cs_who 字段。roll(q, op, H) 用真实引擎前推 H 步，Res.my_death 为我方死亡步数（-1=未死）。
