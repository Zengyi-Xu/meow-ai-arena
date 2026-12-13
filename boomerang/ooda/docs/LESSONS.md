```markdown
# OODA 训练蒸馏（更新于 2026-12-13）
## 当前基线
- 交付版本/胜率/排名：恢复版（v7+FREE_RECOVERY=2，限 M_DUEL）完整池 13 对手总得分率 ~74.8%，BT +200.5 排 2/14；Astra +305.3 仍第一；目标 +10pt（83.53%）与天梯第一均未达成。
- 当前最大失分点：vs Astra 零主动性——300 步内 833 次投掷被拒（86% 落 0-9% "hopeless" 档），298 MOVE+3 BLOCK+0 出手/近战/冲刺，从不创造窗口。
## 正教训（做什么有效）
1. 武器恢复成本只罚 free_case 出手后非 D_HAND 步 ← FREE_RECOVERY=2：两轮种子族合并 +1.14pt p=0.0167，完整池 +1.3pt p=0.0002，BT +189.3→+200.5（12-12）。
2. 机制探针过线后必须再跑配对胜率，两级缺一不可 ← commit_kick（12-13）：探针 45/60→3/60 p=2.1e-16 但胜率 -8.1pt，证明"机制对≠该修"。
3. 高精度计时开关让同配置 trace 可复现 ← SIM_HIGHRES_TIMER（12-12）：Opus 两次 trace 完全一致，主基线 62.2/67.3 由此复现。
4. 候选先在单图机制对照（base/free/recover）验证剂量，再进全赛程 ← Ruins 58/54/60、Twinlakes 64/69/70、Skybridge 58/60/60（12-12）。
5. evotune 单参数扫描 26s/评估、零 token，能廉价抓过拟合 ← 12-13 第一轮：train 0.675 vs 0.658，held-out -0.7pt 即否决。
6. 重构类改动用 24 局 sol 镜像逐字节零漂移验收 ← Phase 1 四提交（c5b4c359c 等，12-13）全部零漂移。
7. 本地 Qwen4 做初稿/初筛/对辩，云端模型做重大机制终审 ← 四模型盲评（12-13）：Qwen 命中 pred_err 未初始化、recall_win 吞 INTERCEPT，成本为零。
8. 多步准备链比单镖强制更接近正收益 ← shadow-chain9（12-12）：9 步链最终 +0.0130 vs 单镖 -0.0314，支持"准备动作重要"。
## 反教训（做什么被证伪，别再试）
1. 不要统一加大躲闪延迟 ← counter-lag5（12-12）：-9.6pt p<0.0001，Astra 31.4；更晚躲≠更强。
2. 不要把躲闪绑定实际出手时刻 ← ACTUAL_DODGE（12-12）：-2.2pt p=0.1521，Opus -8.11pt p=0.0203；提前躲是对未知威胁的必要预防。
3. 不要给投掷提前量无脑多加一拍 ← PRE_FIX/forecast（12-12）：误差 1663.6→1790.1mm；旧索引 throw_pre-1+k 已与引擎一致。
4. 不要统一替换走位或瞄准估计 ← EST_NOW 拆分（12-12）：走位 +2.5pt 但 Astra 52.2，瞄准 -1.5pt，方向相反。
5. 不要加倍候选预算或保证冲刺全评估 ← budget-dose-600（12-12）：dash 跳过率 73%→0.21% 但总分仅 +0.17pt，Sol -9.17。
6. 不要强制教师投镖/放宽出手窗口 ← shadow-forced（12-12）：193 卡最终 -0.0314，Opus -0.1744。
7. 不要 THROW_WALK 任何变体（含撤退投镖） ← 12-12：-1.1pt p=0.3531；retreatthrow -0.3pt p=0.7493，代码已撤。
8. 不要放大 FREE_D 窗口 ← free5000（12-12）：win 2874→11815 剂量有效但 -0.4pt p=0.7638，新增出手无胜益。
9. 不要做自然延续校准（NATW） ← natdyn/natfree（12-12）：natfree -14.8pt p<0.0001。
10. 不要把恢复成本扩展到全部主动投镖 ← RECOVERY_ALL（12-12）：-1.0pt p=0.4807，多数对手退化。
11. 不要开召回模式/只开召回窗口/调召回取消权重 ← 12-12：recall-mode +0.1pt p=1.0；PUNISH_RECALL 九卡零剂量；三种权重实现全败已知卡。
12. 不要启用 commit_kick 守卫 ← 12-13：roll() 冲刺踢模型对 6m 内对手过度悲观，-8.1pt/-7.7pt，永久默认 0。
13. 不要调全局 COVER/THROW_CLOSE/COVER_CLOSE 阈值 ← 12-13：COVER 35/45/55 全负、TCLose 双向更差、cc25 +1.1pt p=0.39 非单调；问题是估值形状不是阈值。
14. 不要把对手往地形赶（HERD/HERD2） ← 12-13：HERD 池化 -2pt（4/5 对手负），HERD2 剂量单调负（6000→0.620 vs 0.677）；窗口创造须同时保我方站位。
15. 不要调大 counter_dodge_lag ← 12-13：1→0.678/6→0.555，astra .55→.30；安全乐观是激进打法的承重墙，改校准前先问错误在替什么兜底。
16. 不要在单一种子族上调参后直接验收 ← evotune/PASSIVE_REC（12-13）：train 增益 held-out 均不复现（-0.7pt/-0.4pt）。
17. 不要移除烘焙教师网络 ← 12-13 修正：T_W1/W2/W3（player.cpp 行 80-87）use_teacher 默认开，是决斗瞄准承重组件。
18. 不要实现 PLAN_RANGED 多提前量瞄准 ← 12-13 步骤1：best-L 命中率 23.7%<25% 门槛，按预注册停止。
## 运行中假设（未裁决，按优先级）
1. GUARD_DART 落镖区控制有收益 ← 140/300 局可控、3547 步（guard-opportunities-300）；guard-official 2280 局配对在跑。
2. 打分门 vs rollout 几何门裁决 ← 预承诺判据（12-13 对辩）：0-9% 桶实测 ≥15% 且 AUC≥0.65→练校准；AUC<0.60 或桶 ≥25%→弃打分门；OODA_FORCE_THROW 影子回放按对手分桶验证。
3. safety() 缺对手近战建模致召回被踢进坑（G7） ← Codex 独家命中；补近战假设进召回推演后 A/B。
4. ~~adaptPassive 锁的击杀出口是死代码（G8）~~ 已实现（OODA_AP_FIX，007d79c72）：stun 事件计数+对手死亡事件解锁；A/B 进行中。
5. ~~攻击候选 hold=0 vs 移动 hold=8 不对称（G10）~~ 尾巴探针 OODA_THROW_HOLD 已否决：train +1.3 但 held-out -1.8pt p=0.16；V2 候选="仅站立会死时才带尾巴"的条件门。
6. Astra 破绽 #1 罗盘量化/#2 方向连续性/#4 跟进延迟/#6 召回抖动可利用 ← queue/astra-habits3.out 代码剖析；逐条探针验证，禁直接进交付。
7. 教师网络仍挣其胜率 ← use_teacher 默认 1 未 A/B；OODA_TEACHER=0 vs 1 配对。
8. 预算先到先得饿死攻击段 ← coverage 单次 ~340 步、21 次 consider；攻击段预留 50%+按 foe 轮转。
9. recall_win 吞 INTERCEPT 是零漂移化石 ← 12-13 评审 R3；"站桩召回时可反打"须 A/B。
10. Phase 1 步4 veto→扣分（首个行为改变步） ← 12-13 交接；须 A/B。
## 方法与纪律（已固化的工作流程）
- 配对 A/B 必须在 GPU/大负载空闲时跑；±2pt 以内结论一律存疑需重复（12-13：VFIX=2 vs base 等价却测出 +1.8pt p=0.0086）。
- 候选须有机制剂量变化→独立种子复验→完整池+官方 arena+match.py check+四人局回归，全过才可设默认。
- 筛查 ≥200 局、阶段验收 ≥500 局；不能用五对手或局部名次宣称第一。
- 不在同一估值结构上叠加阈值或孤立生存惩罚；连续失败即停支线不调权重。
- 所有实验开关默认关，默认逐帧回归通过才算零漂移；kill-switch 内置。
- 评审发现一律经引擎/源码核实后才进队列；截断的 Qwen 报告只作线索。
- 预承诺判据先写后跑；禁止按多配置最高点选版。
- 单 trace 取证不可靠（9/13 对手墙钟污染），胜率用配对统计、零漂移用 sol 镜像。
## 陷阱清单（代码/工具/协议层面的已知坑）
- player.cpp 行 80-87 内嵌 1.57MB 烘焙网络（T_W1/W2/W3）：盘点须排除，否则 prompt 1.9M token 报 400。
- rank_duel.py 曾按 0 号座位判候选胜负致一半对局反转、误报第 9 名；已修，--self-test 必跑。
- Windows GetThreadTimes 步进 ~15.6ms；9/13 对手用 thread_cpu_100ns 墙钟→同种子≠同行为，单 trace 比较有固有噪声。
- sim belief 探针：Windows 下两个文件句柄不得覆盖同一路径；探针不改动作、默认不打印。
- Qwen4 初稿脚本（analyze_belief/forecast/leads）曾接错字段、符号、分母、循环论证；人工样例+主代理审查后才用。
- DEATHTRACE 只在 FFA 生效；duel 死因只能人工读 trace 尾部。
- hourglass 11001 seat1 双方出生即双坠坑平局（steps=1, winner=-1），评测分母注意。
- match.py check 首次失败因找不到编译器，显式设 CXX。
- Qwen4 输出达上限即截断（finish=length）；服务端 thinking_budget 可解耦思考/输出（qwen_delegate.py）。
- 自我输入不可自动化：回合执行期 Enter/发送被忽略，回合间暂存内容被清空（12-13 实测）。
- 24 局零漂移基线轨迹 zero-drift/base_*.txt（旧二进制 sim_commitkick.exe）勿删；RECALL 在其中未触发，其零漂移须代码级优先级论证。
- 旧优先级 BLOCK>RECALL>THROW>INTERCEPT>MOVE 已完整保留为决策阶梯；RECALL eligible⟺safety 值域 rv=curH+1。
```