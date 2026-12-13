# 单挑实验记录（2026-12-12）

状态：阶段实验完成，**未达到单挑第一，未晋级任何新候选**。工作分支 `kimi/duel-ladder-20261212`，独立工作树 `_worktrees/ooda-duel`；没有修改主工作树，没有提交或推送。现役默认模型尚未被任何实验候选替换。

## 目标与主口径

目标是单挑天梯第一，而不是只赢某个对手或只提高四名对手的均值。正式比较必须覆盖完整对手池、同图同种子同座位，并通过官方 arena 与 `match.py check`。筛查用五个代表对手；晋级后扩大完整池，不能用本目录的早期数字宣称第一。

主赛程：官方 `11001–11019`，6 图、2 座位，228 局/对手；五对手共 1140 局/配置，平局计 0.5。筛查与独立种子确认分开。完整日志与 JSON 均在本目录。

## 已确认的基线

| 配置 | Fable | Opus | Sol | Carbon | 四对手均值 | Astra |
|---|---:|---:|---:|---:|---:|---:|
| 默认，高精度计时 | 58.1 | 75.0 | 59.9 | 55.7 | 62.2 | 52.9 |
| v7，高精度计时 | 57.9 | 80.0 | 64.9 | 66.2 | 67.3 | 55.0 |

文件：`reproduce-hires.log/.json`。上游报告为默认 62.3、v7 67.7；主基线已复现。v7 配对默认版：总样本差 +5.4pt，`p=0.0011`，但它仍只是原报告的实验组合，不是本轮新晋级版。

组合参数：
```text
OODA_VFIX=2 OODA_PITKICK=150000 OODA_COVER=50
```

## 计时污染（M）

- 未修改的上游 v7 在 Windows 粗粒度计时下只得到 66.0，合并代码曾得到不同的 67.9，不能据此推断合并带来收益。
- Opus `cpuOver(65000)` 使用 `thread_cpu_100ns()`；Windows `GetThreadTimes` 的步进约 15.6ms，会随机提前停止搜索。
- `sim.cpp` 新增 `SIM_HIGHRES_TIMER`，只在对局台编译时替换计时来源，不改对手或物理规则。
- 高精度编译后，同一 Opus 对局两次 trace 完全一致。默认 62.2、v7 67.3 的主复现使用该开关。
- Astra 仍有自己的高精度墙钟兜底路径，因此不把“所有对局永远逐位确定”作为已知事实；正式验收仍走官方 arena。

## 世界模型真值探针

`sim belief` 在一条 stderr 时间轴中写 `TRUE`、`BELIEF`、`FORECAST`。Windows 下不得让两个独立文件句柄覆盖同一路径。探针不改变动作，默认不打印。

`analyze_belief.py` 由本地 Qwen4 生成初稿，主代理审查修正了飞镖/人物字段接错、位置偏差符号和分母。人工样例通过。

144 局跨三对手、六地图、两种子、两座位校准：`truth-cohort/`。每配置约 1.5 万个有效可见时刻：

- 自身回放位置误差中位数为 0；自身历史动作的时间轴基本正确。
- 对手当前位置误差中位数：v0 659.4mm，v7 391.4mm；v7 p95 1323.7mm。
- v7 对手状态一致率 87.1%，镖状态一致率 91.1%。速度修复有效，但隐藏四步中的动作变化仍未解决。
- 这是机制证据，不是这些 144 局的胜率证明。

## 瞄准与未来位置

真实引擎顺序：当前步 `A_THROW` 并立即进入前摇，同一步计时器已递减 → `t+1` 出镖且当步不动 → 第 k 个飞行步对应 `t+1+k`（M，逐帧校验见 `mechanics-check.json`）。因此旧索引 `throw_pre-1+k` 与引擎一致；先前“少一步”的源码假设已被实际动作链推翻。`OODA_PRE_FIX=1` 只能视为“额外提前一拍”的试验，**不是修复**，不得因该错误假设晋级。

`analyze_forecast.py` 初稿由本地 Qwen4 生成；主代理补充文件身份，避免不同地图的同 seed 真值覆盖，并过滤死亡目标。匀速运动、跨文件同 seed 人工样例均通过。

72 局 `forecast-cohort/` 显示：简单把旧速度多乘一步，未来位置误差反而更大（58364 个“状态×未来步”样本，old 平均 1663.6mm、plus 1790.1mm）。这否定的是“无脑多加一拍匀速外推”，不否定引擎前摇语义，也不等于正式配对已经否决 `PRE_FIX`。

## 候选筛查（不得提前晋级）

### EST_NOW=1：选目标和瞄准都用回溯位置

文件：`estnow-official.log/.json`，两配置 2280 局。

| 配置 | Fable | Opus | Sol | Carbon | 四对手均值 | Astra |
|---|---:|---:|---:|---:|---:|---:|
| v7 | 57.9 | 80.0 | 64.9 | 66.2 | 67.3 | 54.2 |
| EST_NOW=1 | 63.8 | 78.5 | 73.0 | 73.2 | 72.1 | 51.3 |

总体配对差 +2.5pt，`p=0.1883`，未达确认线；且有 Astra 退化。不能宣称净提升已确定，需要拆分选目标与瞄准。

### 走位与瞄准拆分（`split-prefix-official.log/.json`）

| 配置 | 四对手均值 | Astra | 总体配对检验 |
|---|---:|---:|---:|
| v7 | 67.3 | 55.0 | — |
| `EST_NOW=2`：回溯走位，教师瞄准 | 72.1 | 52.2 | +2.5pt，p=0.2100 |
| `EST_NOW=3`：回溯瞄准，旧走位 | 64.9 | 57.2 | −1.5pt，p=0.1957 |
| `PRE_FIX=1`：额外提前一拍 | 66.0 | 54.2 | −1.3pt，p=0.3591 |

解释：走位估计和瞄准不能简单统一替换。前者在四对手上获益但对 Astra 退化；后者方向相反。没有达到确认线的候选，不能把局部涨幅写成晋级。`PRE_FIX` 是已被推翻的时间轴假设，不作为修复。

### 固定 3:1 混合（待结果）

在同一真值队列中比较“回溯位置:教师位置”的凸组合。0.75 回溯 + 0.25 教师时，当前位置平均误差为 462.0mm，优于纯教师 728.3mm 和纯回溯 491.4mm；三个对手分组也同向改善，Astra 分组为 484.0mm，优于纯回溯 557.1mm。

固定 `EST_NOW=4` 为走位 3:1 混合、保留教师瞄准，不扫比例。`blend-official.log/.json` 已完成 2280 局：四对手均值 67.3→70.7，Astra 54.6→52.9，整体配对差 +1.9pt、p=0.3146。混合降低了点估计的权衡，但没有达到确认线，且仍未消除 Astra 点估计退化，未晋级。

### 反扔时钟：统一延迟否决，实际事件绑定待验证

`counter-lag5.log/.json`：统一把躲闪延迟改成 5，四对手均值 61.7、Astra 31.4，配对差 −9.6pt、p<0.0001，明确否决。更保守或更晚躲不等于更强。

Qwen4 的定向审计指出了 `q.dodge_at` 依赖计划出手，而 `lateatk` 会推迟实际出手。其回答中的 `throw_pre+clag` 公式与已知引擎语义不符，未采用；这里使用已验证的 `actual_fire_step + 1 + DELAY`。也没有采用“先 roll 完再回去改动作”的建议，因为动作必须在同一次推演中生效。

`OODA_ACTUAL_DODGE=1` 在同一次 `roll()` 内记录真实出手时刻，并把移动躲闪与格挡启动绑定到该时刻 + 1 + 观察延迟。`dodge_probe.cpp` 先失败后通过，确认新门控和旧逻辑都符合预期。Qwen4 实现审查发现非零值也启用的边界问题，已修正为严格 `==1`；实验只用 0/1，不受影响。

`actual-dodge-official.log/.json` 已完成 4560 局：

| 配置 | 四对手均值 | Astra | 总体配对检验 |
|---|---:|---:|---:|
| v7 | 67.2 | 55.0 | — |
| 实际绑定 | 66.0 | 51.3 | −2.2pt，p=0.1521 |
| 混合走位 | 70.7 | 51.5 | +1.7pt，p=0.3914 |
| 二者结合 | 70.5 | 53.1 | +1.8pt，p=0.3274 |

没有候选达到确认线。实际绑定对 Opus 的配对差为 −8.11pt、p=0.0203，存在明确退化信号。不能将“实际时序更细”直接等同于“策略更强”：提前躲闪也可能是对未知威胁的必要预防。首轮机制补丁至此停止，不在同一估值结构上继续扫参。

`v7-full-roster.json/.log` 已完成：v7 对全部 13 个官方对手，除 Astra 外的 12 人平均得分率 75.1%，含 Astra 的总得分率 73.53%。`v7-full-rank.json/.log` 用原始官方对局 + 这 2964 局计算：v7 单挑 BT **+189.3，第 2/14**；Astra **+304.1，第 1/14**。尚未达到第一，不能用局部五对手或不完整池的高名次代替目标。

**计分纠错：** 初版 `rank_duel.py` 曾把候选固定在名字数组第一位，却在候选坐 1 号座位时仍按 0 号座位判断胜负，导致一半对局反转，误报第 9 名。原始对局、胜率汇总和 arena 交叉验证不受此影响。已按真实座位修正，并加入“旧 Kimi 改名克隆必须精确还原原强度”的回归测试；`rank_duel.py --self-test` 已通过。旧第 9 名结论及其区间全部作废。

真实 arena 也已交叉验证：`build_profile.py` 从同一 `player.cpp` 生成单文件 v7，避免官方禁止本地 include 的限制。对 Astra/Fable 各打 twinlakes、icefloes、stonecircle，19 种子 × 2 座位，共 228 局。六组的胜负与平局计数、得分率均与 sim 一致：Astra 60.9649%、Fable 56.1404%，见 `arena-crosscheck.json` 和 `arena-v7-*.log`。默认及 v7 官方检查均无本方故障，单步峰值低于 10ms。

### 盲区冲刺接投镖（待配对）

源码确认：反扔安全评估的 `Opp.dash` 默认关闭，未覆盖“盲区内横向冲刺、恢复自由、再投镖”。Qwen4 对 coverage 的部分描述和冷却公式不准确，未采用；只接受与完整源码一致的反事实缺口。

`dash-sequence-green.log/.json` 已验证合法动作链：第 0 步冲刺，第 8 步恢复自由并出镖，中间无非法出手。探针先因没有动作日志而不能验收，随后修正测试场景中的落坑问题并调用真实地形函数选择可站立落点。

`OODA_DASH_THREAT=1` 将两个横向冲刺接投镖的反事实加入 **soft** 风险，不直接判硬死亡；默认关闭且只在单挑启用。`dash-threat-official.log/.json` 已完成 3420 局：

| 配置 | 四对手均值 | Astra | 总体配对检验 |
|---|---:|---:|---:|
| v7 | 67.3 | 54.6 | — |
| 新反事实 | 68.8 | 55.3 | +1.0pt，p=0.5780 |
| 混合走位+新反事实 | 70.3 | 47.6 | +0.4pt，p=0.8866 |

没有统计上确认的净提升；与混合走位结合时对 Astra 的点估计退化。初版在 `soft == nullptr` 时也计算新反事实，后续源码已补上 `soft` 非空限制，避免通过预算截断间接改变动作；这个实现修正没有重新验收，不能拿来为初版结果辩护。

**本轮最终判断：修正计分座位映射后，v7 的完整池基线为第 2/14，目标是第一，尚未实现。** 所有实验开关默认关闭，不能把任何候选写成现役版本。下一轮若继续，应在多个合法世界的完整攻防动作链上改变候选生成与进攻收益，不再对同一估值结构叠加阈值或孤立的生存惩罚。

### 并行审计

本地 Qwen4 正以 high reasoning、6144 输出 token 预算审计盲区攻防模型；`qwen-world-review.json` 只提供待证假设。Astra 的 v7/回溯走位动作与死亡账本在 `ledger-astra-*.log`，用于定位退化动作。

## 本地 Qwen4 协作

本地 `Qwen4-35B-A3B-UD-IQ4_XS` 通过 `127.0.0.1:8086` 调用。两次机械统计器任务分别产出约 1299 tokens/43.5s、1135 tokens/22.6s；主代理审查、修正并实测。第一次开放式源码审计达到输出上限，没有可采信的最终诊断，未用于改代码。

小模型只负责独立代码初稿和辅助假设；真实标签、根因、晋级和交卷由源码、真实引擎及主代理验收决定。

## 工程验证

- 默认程序已通过官方 `match.py check`：无本方超时、非法输出或崩溃；最高单步 3.935ms。日志中 weak 陪练有一次超时，不是本方。
- `abx.py --grouped` 已用同图同座位连续种子做逐局身份校验；JSON 保留每局胜负、配置、赛程和 sim SHA-256。
- `rank_duel.py --self-test` 已通过官方单挑旧榜单自检。候选必须加入完整官方池后才讨论排名。

## 收尾验证

- 当前源码默认 trace 与合并基线逐帧一致；`final-probe.log` 的旧/新躲闪门控和“冲刺→恢复→出镖”检查通过。
- `official-check-v7-final.log`：自包含 v7 通过官方三模式检查，无本方超时、非法输出或崩溃，最高单步 4.317ms。
- `rank_duel.py --self-test` 通过官方单挑旧榜单自检。
- `arena-crosscheck.json`：真实 arena 与 sim 的六组 Astra/Fable 计数完全一致。
- 本地 Qwen4 服务已停止，显存已释放。没有提交或推送；主工作树未修改。

## 持续 Qwen4 审查

本地 Qwen4 已作为常驻第二审查者启动，入口为 `oracle/qwen_delegate.py`，检查清单为 `oracle/qwen_review_checklist.md`。范围包括单位、时序、座位、字段和默认值，也包括“观察→状态重建→候选生成→评价→排序→实际动作”中的功能缺失、无效接线、后续覆盖和多步动作不一致。审查只提供可证伪的问题，不自动改代码或晋级。首轮功能审查输出为 `qwen-review/functional-audit-20261212.json`，输出因长度限制截断，不能当完整报告。

主代理核对后的有效线索（B 类，待测量）：走位候选按路径方向、普通方向、站立、冲刺排列，`work > bud*0.6` 后停止，冲刺位于最后；进攻候选又在走位后评估。因此冲刺/进攻可能在预算紧张时被跳过，这是实际代码结构，不是已测出的胜负根因。下一步若要立项，先按候选类型统计评估覆盖率，再决定是否改顺序或预算分配。

已排除的审查猜测：`D_OUT` 的方向单位与 `D_BACK/D_CALL` 的每步位移单位不同，现有换算是语义所需，不是统一除 1000 的错误；`s<N` 时死亡与“当前仍活着”矛盾，将该反事实作废不是把它当成真实安全结果。其余未附证据的猜测不进入开发。

## 下一步停止/晋级线

官方 `tournament/score.py --quick` 已逐项重算原始 13 人榜单并通过；单挑 `rating._fit(bt.tally(...))` 也复现 Astra +345.2、Fable +140.0、旧 Kimi −84.1。最终会将候选加入官方原始对局数据，在同一 Bradley–Terry 模型中计算完整池排名。

1. 读完拆分与前摇配对结果；无显著收益或出现不可接受退化，就写否决原因，不叠新补丁。
2. 候选必须有机制剂量变化，随后在独立种子上复验，不能按多配置中最高点直接选版。
3. 晋级候选再跑完整对手池、官方 arena 标准/镜像、`match.py check` 和四人局回归。
4. 只有这些验收全部完成，才可把候选设为默认并讨论“天梯第一”。


## 六小时窗口：完整池 +10 个百分点目标（23:27 起）

验收基线固定为 v7：完整 13 对手总得分率 73.53%（除 Astra 的 12 人 75.1%），主目标为 83.53%；同时报告两种口径，不能用五对手筛查代替完整池。候选筛选至少 200 局，阶段验收至少 500 局。

### 候选类型预算覆盖探针

新增 `coverage_probe.py` 与默认关闭输出的 `COV` 统计；`--self-test` 已知答案通过。Astra/Fable、双座位、twinlakes 三种子共 12 局的旧新逐帧 trace 完全一致。首次 batch 文件差异仅为耗时字段，未误报为行为差异。

`coverage/budget-dose-600.json/.log`：五对手、六图、11001–11005、双座位，两预算共 600 局。默认预算下 path/dir/stand/dash 的候选预算跳过率为 0/4.65/46.37/73.03%，进攻 melee/dashml/throw 为 0/0/0.06%。预算加倍后 dash 跳过率降至 0.21%，证明剂量接线有效。

但双倍预算总得分仅 65.67→65.83（+0.17pt；300 对配对局）：Astra −3.33、Fable −2.50、Opus +0.83、Sol −9.17、Carbon +15.00pt。候选截断是真实的，但“全部多算”没有通用收益，否决把加倍预算或单纯保证冲刺候选全部评估作为本轮晋级方案；Carbon 的局部正信号不能抵消其他对手退化。

Qwen4 两次审查原文在 `qwen-review/candidate-coverage-20261212.json` 与 `coverage-processor-20261212.json`。第一次输出截断，只作线索；第二次完成。主代理驳回其三条错误：self-test 的 path 合计确为 2+4=6 且实际通过；每次 `DS.dump` 无条件输出全部七种类型，即使计数为零；dashml 的外层预算计数与内层计数由互斥的初始 `work<=bud` 条件分开，不会双计。Qwen 的结论不代替运行证据。


### 强手同局影子与单步反事实

`sim_shadow` 让 Astra 观察 v7 实际局面但不控制比赛，并用实际执行动作校准教师历史。两局 Fable 冒烟的胜负/步数与 v7 相同。五对手、六图、双座位、11001–11002 共 120 局：100 个实际投镖帧、2536 个“教师建议投而学生未投”帧，合并为 463 条链；每局最多取两个切点，共 193 卡（同局卡有聚类，不能当独立胜率样本）。

`shadow-forced.json/.log`：193 卡中 191 卡在强制前精确重放教师建议，强制时保留学生走位，只把动作改为教师瞄准的投镖，对手随后自由回应。总体 30 步局部差 −0.0262、最终得分差 −0.0314，明确否决普遍放宽出手窗口。free_armed_far 156 卡最终得分 −0.0353；Opus 43 卡 −0.1744。少数正子类只用于继续定位，不视为战力证据。

召回九卡暴露两个不同门：Carbon icefloes t286 的窗口/视线/瞄准均过，但 coverage=23<35；GLM skybridge t280 实际动作是 BLOCK，攻击阶段尚未到达就提前返回。`OODA_PUNISH_RECALL=1` 默认关闭且关闭时 12 局逐帧回归一致，但九个目标切点全都不在目标拍改变动作，仅两局在更早的其他召回时刻分叉。因此没有进行 1140 局“验收”，先否决“只开窗口”方案，扩大样本研究 BLOCK 与攻击的优先级冲突。

Qwen 的 recall-window 审查中，`free_lead` 和 `cover_close` 不在本候选启用路径，未采纳为本次修改；`safe_farm` 猜测也未用于单挑。shadow-force 审查所述强制文件名不能被 natural 分析器解析的问题不影响当前分离目录；forced 标记在返回动作前写入，且强制前提为自由持镖，仍需保持这一约束。


### 召回 / 格挡支线否决（未进入配对）

额外 480 局独立种子只找到 4 个 BLOCK vs 教师投镖切点，连同原 GLM 卡共 5 个。强制投镖在这 5 例中 3 例改善最终赛果，但 `ATTACK_BLOCK=1`（合格攻击优先、否则保留原格挡）在五张原卡上全部仍选 BLOCK，零目标剂量，因此未跑配对。原因并不统一：GLM 召回 cover=23；Fable 窗口已关；GLM ruins cover=61/best=88 但被安全门拒；另一例自由远距无窗口；Sol 有墙。

对 GLM 召回卡逐反应输出 `CVR`：13 个世界中仅 3 个直接击杀，许多其他世界对手取消召回并冲刺；旧估值不记缴械。新增独立 `foe_recall_cancel` 测量后，临时将取消召回按击杀的 50% 计，t63 提前出手并把赢局变输；25% 时 t63/t280 有效覆盖 28/34 都低于 35；30% 时 t279 出手，原局仍输，未复现强制教师投镖的正结果。三种实现都未过已知卡，按连续失败纪律停止该支线，不继续调权重，不进入 1140 局配对。默认参数始终保持关闭；默认逐帧回归通过。

Qwen 审查发现 coverage 新增 else 的缩进不一致，编译逻辑未坏，但本支线代码将在清理失败实验时移除，避免留下降噪。其余截断报告中的自我更正及未验证猜测不作为证据。


### 多步链与移动中投镖

`shadow-chain9.json/.log`：193 个切点全部通过强制区间检查，让教师控制 t−6..t+2。总体局部差 +0.0259、最终得分 +0.0130，远好于单镖的 −0.0314，但仍不是通用正收益：GLM +0.1875、Sol +0.2321，Carbon −0.1087、Fable −0.0682、Opus −0.0465。它支持“准备动作重要”，不支持直接模仿完整教师链。单镖模式修改后复跑 4 卡，结果逐项相同。Qwen 指出链起点对齐需证明；后续精选案例必须核对真值，不能仅凭强制标记。

源码与真实动作链确认引擎 `throw_move=50`，投镖及硬直允许半速移动；v7 原 Plan 在攻击时当前和后续 mx/my 都为零。新增默认关闭的 `OODA_THROW_WALK=1`：投镖 Plan 与返回动作保留已选移动，覆盖和安全推演使用同一条移动链。GLM skybridge 11001 的 t288 首次分叉为 A_THROW mx/my (0,0)→(500,-866)，t289 真值坐标 (7442,6480)→(7505,6372)，证明不是无效接线。默认 12 局逐帧回归通过，Qwen 对本改动未发现硬错误。其 then_at/cs_who “死字段”猜测经全文件核对均在 roll() 消费，驳回。

`throwwalk-official.json/.log` 正在跑五对手 11001–11019、六图双座位，两配置共 2280 局。未出结果前不晋级。


### THROW_WALK 首轮配对：未晋级

`throwwalk-official.json/.log` 完成 2280 局。四对手均值 67.3→66.0，Astra 54.6→55.5；逐项 Fable 57.9→55.0、Opus 80.0→77.4、Sol 64.9→64.5、Carbon 66.2→67.1。总配对差 −1.1pt，base_only=90、cfg_only=77、p=0.3531，不是可确认的通用收益，暂不晋级。

按地图：Twinlakes +1.58、Skybridge +0.26、Stonecircle 0；Icefloes −2.11、Ruins −2.63、Yinyang −2.11。先跑同 300 局动作账本区分命中、出手量与死亡原因，不添加地图特化开关。


### THROW_WALK 退化账本与最后一项变体

同 300 局账本显示命中不是同向变化：Fable 50.0→53.6、GLM 65.0→71.4，Opus 55.0→48.6、Sol 68.1→65.2、Carbon 50.0→46.0。Opus 击杀 0.87→0.72、死亡 0.13→0.28，Sol 0.65→0.57、死亡 0.35→0.43，因此不能归因于统一出手点偏差。

已有单镖/9步链按师生走位夹角拆分：aligned 99 卡两种都负；cross 53 卡单镖 −0.0566、链 +0.0189；opposed 39 卡单镖 +0.0641、链 +0.0897。 opposed 跨对手仍有 Opus 负例，因此只做最后一次 `THROW_WALK=2`（最佳走位远离目标才保留移动）配对；若仍无通用收益，停止该支线并检查估值/局内学习架构。


### 撤退投镖与保守锁：均关闭

`retreatthrow-official.json/.log` 完成 2280 局：四对手均值 67.1→67.2，Astra 54.2→52.4，总配对差 −0.3pt、p=0.7493，只有 21/18 个方向不同的赛果。没有通用收益且 Astra 退化，停止 THROW_WALK 全部变体，相关生产代码与开关已撤除。

`passive-300.json/.log`：300 局 passive_games=0、pass=0。局内 adaptPassive 不是低出手量的原因，不做修改。解析器初版把 blk=acc/try 当整数失败，修正为只接收纯数值字段后完整跑通。

新的直接证据：ALL open=44439、inWindow=2874。Fable open=14544、win=79（0.54%）；Carbon open=7715、win=1123。大量账本投镖来自 INTERCEPT 而非主动进攻。下一项保持 cover=50、THROW_WALK 关闭，仅测试现有 FREE_D=5000 是否能让高质量中距离候选通过；强制自由远投已证负，因此只有主动安全/覆盖筛选后的配对才能裁决。


### FREE_D=5000 与在线自然延续校准

`free5000-official.json/.log` 完成 2280 局：四对手均值 67.5→67.2，Astra 53.7→51.1，总配对差 −0.4pt、p=0.7638。Fable −2.0、Opus −5.0、Sol +4.4、Carbon +1.3，未晋级。剂量文件 `free5000-dose-300.json`：win=2874→11815、try=10794→51282、主动 accepted=69→108，Fable 2→17；窗口确实有效，但新增出手没有带来通用胜益。

下一项不复用窗口结果，分别评估 `NATW=-1` 单独和与 FREE_D 组合。初版动态校准要求恰好四步前可见，置信度长期固定 0.322；改为最近一次至少四步前的可见观察后，Fable 三局置信度范围 0.212–0.782、81 个不同值。动态与固定 35% 在该三局尚无动作分叉，说明剂量存在但决策影响仍需大样本检验。Qwen 首次指出的权重公式未使用局部 natw 已修正；固定权重行为不变，默认逐帧回归通过。


### 自然延续校准否决，转武器经济

`natdyn-official.json/.log` 完成 3420 局：natdyn 四对手均值 67.3→67.3，但 Astra 53.7→48.5、Opus 80.0→68.4；总配对 −1.2pt、p=0.4545。natfree 四对手均值 56.0、Astra 21.5，总配对 −14.8pt、p<0.0001，明确否决。相关生产代码已撤除，保留实验日志。

`economy-ruins-100.json`：Ruins base/free 各 50 局，空手时间 18.7→36.1 步/局，死亡 0.42→0.46；Fable 空手 9.6→40.2、得分 80→50，Opus 死亡 0.1→0.3。Astra 组空手也上升但得分上升，故不能只用空手时间判好坏，需真实配对验证恢复成本。

新候选 FREE_RECOVERY=2 只作用于 free_case，在各反应世界统计出手后非 D_HAND 步数并扣覆盖分，旧候选不变。默认 12 局逐帧回归通过，Qwen 对本候选未发现硬错误。先跑 Ruins base/free/recover 三配置机制对照。


### FREE_RECOVERY=2：Ruins 机制通过，等待全赛程

`economy-recovery-150.json/.log` 三配置各 50 局：base/free/recover 得分 58/54/60，空手 18.7/36.1/20.3，死亡 0.42/0.46/0.40。recover 相对 free 明显降低空手与死亡，且相对 base 得分 +2pt；Fable 恢复 80，Carbon 由 40→50，Astra 保持 30。该结果只支持进入全赛程，不是晋级。

`recovery-official.json/.log` 正在跑 base/free/recover 三配置、共 3420 局。候选源码 SHA-256 `1fbc1b8c98a7ea62838312ac774b421e7c0c28099f44786862331b283897e41c`，sim SHA-256 `626c82ee93c49b21e496b3026b123b57dd01e3333d00e40e89055547391af0b4`。


### 恢复成本跨地图机制复核

`economy-twinlakes-150.json/.log`：base/free/recover 得分 64/69/70，空手 14.5/25.0/16.6，死亡 0.36/0.32/0.30。recover 不仅保留收益，还比 base 高 6pt；Astra 40→50、Carbon 70→90，Fable 保持 60。与 Ruins 的 58/54/60 合并看，恢复成本不是只把策略拉回旧版。

全赛程结果仍未出，不能提前晋级。Skybridge 同口径对照正在运行。


`economy-skybridge-150.json/.log`：base/free/recover 得分 58/60/60，空手 10.5/15.0/10.6，死亡 0.42/0.40/0.40。第三个机制地图仍未退化且略正。三张地图的机制结果支持全赛程测试，但不改变验收标准。


### 恢复成本全赛程初筛

`recovery-official.json/.log`：recover 四对手均值 67.3→68.4，Astra 55.0→54.2；Fable +3.1、Opus +0.7、Sol +1.8、Carbon −0.9。总配对 +1.0pt，base_only=21、cfg_only=32、p=0.1690。只改变了少数对局，方向为正但未确认。地图 delta：Icefloes +1.05、Ruins 0、Skybridge +2.11、Stonecircle −0.26、Twinlakes +2.63、Yinyang −1.05，非单地图驱动。

`recovery-independent.json/.log` 正在用 12001–12019 复验 base/recover 两配置 2280 局。未达到 +10pt，也尚不能称为稳定晋级版。


`recover-flip-base/on.txt` 提供一个真实翻转案例：Fable、Twinlakes、seed 11003、seat0，recover 在 t272 选择投镖并于 t278 获胜，基线同拍无出手并于 t303 落败。该案例只说明机制能落到动作链，不代替统计验收。

独立复验当前已有 80/120 个任务组完成。`RECOVERY_ALL=1` 已作为后续独立候选接好，默认关闭，只覆盖主动 consider 投镖，不修改 INTERCEPT；Qwen 正在审查，尚未编译或用于对局。


### 恢复成本独立复验通过（首个保留候选）

`recovery-independent.json/.log`：12001–12019 上 recover 总配对 +1.3pt，base_only=21、cfg_only=36、p=0.0627；四对手均值 69.5→70.3，Astra 44.7→47.4。与 11001–11019 的 +1.0pt 合并：base_only=42、recover_better=68，**+1.14pt，p=0.0167**。两轮同向且合并过线，恢复成本成为本轮首个保留候选；目标 +10pt 仍未达到。

后续 `recovery-all-official` 比较 v7、仅 FREE_CASE 恢复、全部主动投镖恢复三配置，先选版再进完整池。默认关闭时逐帧回归通过，Qwen 未发现扩展的硬错误。


`player-recover.cpp` 为自包含编译配置；`sim_profiletest` 使用相同宏编译，Fable/Twinlakes/11003 翻转局与环境版逐帧一致（`RECOVER_PROFILE_FRAME_MATCH`）。Qwen 对恢复 profile 未发现硬错误。`recovery-all-official` 当前完成 140/180 任务组，尚未选版。


### 全主动扩展否决与完整池验收

`recovery-all-official.json/.log`：recover 四对手均值 68.4、Astra 54.6；allthrow 四对手均值 65.2、Astra 58.1。allthrow 总配对 −1.0pt、p=0.4807，且多数对手退化，否决，不跑独立种子。相关 RECOVERY_ALL 参数、环境接线和 profile 项已移除，最终候选仍为 FREE_CASE 恢复成本。

`recover-full-roster.json/.log` 正在跑 13 对手、两配置共 5928 局。后续只测量召回静态禁用：DS 增加 recall_opp/static/commit，默认无行为变化。高负载下 Astra t298 出现一次回归差异，Fable 双座位六局逐帧一致；Astra 将在低负载复查，不能据此判统计代码有误。


### 恢复版完整池里程碑

`recover-full-roster.json/.log` 完成 5928 局：除 Astra 的 12 对手均值 75.1→76.4，Astra 54.2→54.6；总配对 **+1.3pt，base_only=35、recover_better=75、p=0.0002**。Fable +3.1、Sol +1.8、Hydrogen +3.3、Grok +1.3、Qwen +5.5；多数其它对手基本持平，Carbon −0.9、Deepseek −0.2。当前完整池总得分率约 74.8%，离 +10pt 目标仍差约 8.7pt。

`recall-opportunities-300.json`：336 次地面镖召回意图中 265 次被静态 6.5m 规则阻止，40 次附近对手全部处于非 FREE/DASH 的承诺状态。`recall-mode-official` 正比较 recover、RECALL_MODE=1（硬直解除静态阻止）、=2（全由安全推演决定）三配置。默认低负载逐帧回归通过，Qwen 未发现实现错误。


`official-check-recover.log`：自包含恢复版通过官方 duel/ffa/team 三模式检查，无本方超时、非法输出或崩溃；单步峰值 5.770ms（预算 10ms）。首次启动仅因未找到编译器失败，显式设置 CXX 后通过。四人局战力回归仍需另行评估，不能用 weak 检查代替。


`recover-full-rank.json/.log`：恢复版 BT **+200.5，2/14**，高于 v7 的 +189.3；Astra +305.3 仍第一。当前既未达到 +10pt，也未达到天梯第一。官方 `match.py check` 已通过，但四人局战力回归和后续召回候选不能与该结果混写。


### 召回模式否决，恢复版四人局保护

`recall-mode-official.json/.log`：recallcommit/recallsafe 总配对均 +0.1pt、p=1.0000，未晋级；相关代码已清理。强手确实有落镖区控制估值，下一项只统计其机会，不添加偷镖（引擎只允许原主人捡回）。

`ffa-v7/recover.log` 小样本 24 局：2.000 vs 1.875，击杀均 1.125，不能判断退化。为避免单挑机制影响四人局，FREE_CASE 已明确限定 `M_DUEL`。`ffa-deterministic.txt` 四个确定性四人局在 v7/recover 下逐局完全相同（`RECOVER_FFA_DETERMINISTIC_MATCH`）。官方 weak 三模式检查仍只作合法性检查，不作战力证明。


### 落镖区控制候选

`guard-opportunities-300.json`：140/300 局出现可控制局面，合计 3547 步；Astra 1321、Opus 679、Carbon 1398，Fable/Sol 较少。引擎拾取只归还 `d[k]` 原主人，因此实现目标为接近并压制对手落镖区域，而非偷镖。

新增默认关闭的 `GUARD_DART=1`：单挑、持镖、对手不能马上回收，且自己比对手更接近其落镖时，把移动目标改为该区域，仍由原安全/攻击推演选动作。默认回归正在运行，Qwen 正在审查，未跑胜率前不晋级。


### 中断后复核

Qwen guard 审查首次为 HTTP timeout，模型列表接口随后恢复；已重新发起审查。默认 guard=0 回归中 Fable 双座位六局逐帧一致。Astra 跨二进制/负载曾出现差异，但同一 sim_guard 顺序重复 trace 完全一致，不能把墙钟敏感性当成 guard 默认行为漂移。另一个 for-loop 曾在第二文件生成前比较，已作废并用严格顺序重跑。

恢复版仍保持：完整池 +1.3pt、BT +200.5、官方检查通过。实际训练窗口尚未结束，继续 GUARD_DART 候选。


`guard-carbon-base/on.txt`：GUARD_DART=1 在 t33 首次改变移动方向，证明开关进入真实动作路径。默认 Fable 与顺序重复 Astra trace 均通过，Qwen 复审未发现硬错误；`guard-official` 正在跑 recover/guard 两配置 2280 局。

## 2026-12-13 Qwen4 独立修复 commit-kick + 引擎 nondeterminism 定性

### Qwen4 solo 实验结论
- 任务：修复 commit_kick 守卫（格挡硬直期被冲刺踢击落坑）。验收探针 commit_kick_probe.py。
- R1(high,8k)：找到根因但输出被思考吃光（finish=length）。R1b(low)：23s 干净交 diff。
- 标定：low 推理独立诊断三问全对（15s, 807 tok）。结论：机制诊断 low 足够；
  服务端 thinking_budget（请求级）可解耦思考/输出，已加入 qwen_delegate.py。
- 两个独立正确修复设计：R1=修 imax 聚合（死分支被存活分支掩盖）；R2=调用点对照否决。采用 R1。

### 引擎 nondeterminism 定性（重要方法论修正）
- 症状：同二进制同参数 trace 连跑差异 481 行；曾误判为 ooda UB（-ftrivial-auto-var-init=zero
  减少差异是红鲱鱼——该构建改变时序，间接改变 glm 截断点）。
- 根因：13 对手中 9 个（glm/astra/fable/opus/carbon/hydrogen/grok/kimi-k3.1-pro/qwen4-max）
  用 thread_cpu_100ns() 墙钟预算自限搜索；sim 让所有 bot 共享一线程，
  GetThreadTimes 累计全部 bot 的 CPU → glm 的预算窗口被 ooda 的 CPU 时间污染 → 截断点随机。
- ooda 自身无墙钟：vs sol（确定性对手）四条 trace 逐字节一致。
- 影响：所有单 trace 取证（autopsy/探针 byte 比较）固有不可靠；配对胜率统计（两臂同分布）仍有效。
- probe v2：t1 用 sol 镜像验证默认零漂移；t2 统计+Fisher（本次 3/60 vs 45/60, p=2.1e-16 PASS）。

### commit_kick 补丁（已落地 player.cpp，待 A/B 决定默认开关）
- safety() 近身威胁分支：gate 加 `|| P.commit_kick==1`；at 循环内对原始 pl 跑 roll(op.run=at, op.mel=at)，
  my_death>=0 则 worst=imin(worst, my_death)。默认关零漂移（t1 PASS）。

### commit_kick 补丁否决（两级实验，2026-12-13）
- 机制验证 PASS：守卫把"格挡→被踢→落坑"链从 45/60 降到 3/60（Fisher p=2.1e-16）。
- 胜率验证 FAIL：全候选版 -8.1pt（5对手x19种子 1140局配对, p≈0, fable 54.6→32.5）；
  手术版（只对近战承诺候选）-7.7pt，同样否决。
- 根因：roll() 的冲刺踢对手模型（op.mel=at 直charge）对 6m 内任何对手过度悲观，
  格挡/近战候选被大量误判死刑 → bot 过度保守。阻止的链条死亡（少数局）远不值这个代价。
- 结论：commit_kick 永久默认关（=0）。探针 probe v2 保留为该概念的回归测试。
- 元教训：机制对（探针过）≠ 该修（胜率过）。两级验收缺一不可——本次恰好是完整示范。

## 2026-12-13 第一层：近距快投窗口（习惯卡→机制实验 #1）
- 依据：Fable 卡#1（镖龄<3 无躲避）+ Astra 卡（反应起点 delay+1）→ 飞行≤3步的近投覆盖率要求应从50%降到25。
- 实验：OODA_COVER_CLOSE=25/40, d=2500，5对手x19种子 1140局x3配置。已有参数，零代码。
- 结果：cc25 +1.1pt p=0.39；cc40 +0.2pt p=0.93；剂量非单调(25>40)。
- 否决。根因假设：近投已被 THROW_PUNISH(35)/free_case 窗口覆盖，新增窗口改变量太小；
  sol +8pt 提示该机制对"反应快但确定性"的对手有效——留档，待按对手行为档研究（需局内识别）。

## 2026-12-13 PLAN_RANGED 步骤1 结果：多提前量瞄准验证
- 数据：27 条 trace（astra/fable/opus × 3 图 × 3 种子），2922 个 4-6m 采样点。
- 方法：反事实几何（瞄准点 vs trace 真实到达位置）。脚本 analyze_leads.py（Qwen 起草，
  修正一处循环论证：原实现 L=0 恒 100%）。
- 结果：L=0 全体 17.2%（匀速样本 83.9%——中距敌人多为径向移动，横向少；机动样本 13.7%）；
  best-L(0/+2/+4 oracle) 23.7%，+6.5pp ≥ 5pp 多样性门槛 ✓；绝对命中率 23.7% < 25% 门槛 ✗（差 1.3pp）。
- 预注册决策：步骤1 未过线，按 PLAN_RANGED §4.1 停止实现，记录负结果。
- 保留意见：采样含大量无压力局面（随机采样≠选择性出手）；真实出手经覆盖率门筛选后
  基础命中率会更高。若未来重开，先测"覆盖门筛选后样本"的命中率。

## 2026-12-13 evotune 第一轮结果：训练集增益未复现，否决
- 坐标下降（4参数网格，train=21001-21019，1140局/评估）：train 最优 0.675 vs base 0.658
  （FREE_RECOVERY 2→1, FREE_D 5000→4000）。
- held-out 验收（11001-11019 配对 1140局）：-0.7pt, p=0.43。不复现 → 否决，保持 recover 参数。
- 结论：两种子族行为差异真实存在（STATE 早已警告 21001 口径乐观）；evotune  harness 本身有效——
  它用一个 CPU 小时就抓到了过拟合，没有烧一分 token。下轮：train/held-out 用交叉种子族，或缩小网格。

## 2026-12-13 发现：player.cpp 内嵌了一个烘焙神经网络（T_W1/W2/W3, 行80-84）
- 1.57MB 权重表（128维输入 MLP），教师/学生时代的蒸馏产物，接 OODA_THROW_MODEL 开关。
- 盘点时必须排除这些行（否则 prompt 1.9M token 超 ctx 报 400）。
- 状态待查：throw_model 默认是否启用、该网络对当前胜率的贡献——列入 Phase 0 盘点项。

## 2026-12-13 修正：烘焙教师网络是活组件，非死重（撤回移除计划）
- 详查：T_W1/W2/W3（行80-87）+ teacher_predict（~322）+ model_hit_prob（1088-1141）。
- 接线：use_teacher 默认 **1（开）**；est_now 默认 0 → 投掷提前量路径（2119）默认激活；
  est()（1290）在 pred_err>est_gate 时用教师预测修正敌人位置（决斗）。
- 结论：蒸馏教师在交付版决斗瞄准中是承重组件，移除=行为改变，须 A/B（OODA_TEACHER=0 vs 1）。
  列入实验队列（可回答"教师网络还挣不挣它那份胜率"）。
- 同时修正之前"教师路线已封存"的说法：训练数据生产线封存，但蒸馏产物一直在生产环境服役。

## 2026-12-13 CU 自动化边界实测（操作 Kimi Code 客户端自身）
- 目标：向本会话输入框提交 /compact。
- 成功：窗口枚举、截图定位、点击输入框、type_text 输入（斜杠菜单正常弹出并选中 compact）。
- 失败：回合执行期间 Enter 和发送按钮都不触发提交（客户端忽略）；回合间消息到达后已暂存的
  输入框内容会被清空。结论：**自我输入不可可靠自动化**，/compact 需用户手动或等自动压缩。
- 备注：此测试期间暂存的 /compact 文本在回合切换时丢失，未执行。

## 2026-12-13 Phase 1 第一步进行中（IMPORTANT，压缩后继续）
- INTERCEPT 早退→候选的编辑已写入 player.cpp 但**括号未闭合**（末尾少一个 }，编译会报错）。
- 修法：文件尾 `return fin(cand, candWhy);` 之后需要补回一个 `}`（它原来关闭 think() 的外层块），
  且 return 必须移出该外层块（非 free 情况也要能 return）。
- 验收：编译 + sol 镜像逐字节零漂移（vs results/qwen-solo/zero-drift/pre1.txt）。

## 2026-12-13 Phase 1 第1步完成：INTERCEPT→候选（c5b4c359c）
- 改动：拦镖从独占早退出口改为与移动候选同池比较（cand/candWhy 提升到 think 尾部作用域，
  尾部统一 `return fin(cand, candWhy)`）。
- 验收：编译通过 + sol 镜像逐字节零漂移（pre1.txt）；另生成 4图×6种子=24 局基线轨迹
  （zero-drift/base_*.txt，旧二进制 sim_commitkick.exe）供后续每步对照。
- 注意：24 局基线中 RECALL 一次未触发——RECALL/BLOCK 改造的零漂移验收必须靠
  代码级优先级论证 + 全轨迹等价，单靠 11001 单局不够。
- 排队中：Qwen4 并行执行 (a) RECALL→候选 patch 生成（high 推理档）(b) Phase 0b 死开关盘点（low 档）。
- 关键审核点（RECALL）：旧优先级 BLOCK>RECALL>THROW>INTERCEPT>MOVE，RECALL 变尾部候选后
  不得让 THROW(bestc 早退) 反超，否则非零漂移。

## 2026-12-13 Phase 1 第2、3步完成：RECALL→阶梯（cf7ed1799）、BLOCK→阶梯（0e9e28d05）
- 决策阶梯现状（旧优先级完整保留）：BLOCK(0) > RECALL(1) > THROW(2) > INTERCEPT(3) > MOVE(4)。
- RECALL 关键论证（Qwen4 发现，已核实）：safety() 值域 [0,curH+1]，eligible⟺rv=curH+1，
  故 >= 比较复刻旧的无条件抢占；THROW 早退用 !recall_win 门防反超。
- 验收：各步 24 局 sol 镜像逐字节零漂移。THROW/INTERCEPT/MOVE 三个出口已全部在同一条脊柱上。
- Phase 0b 死开关盘点（Qwen4 两轮）：~35 项默认关开关确认，死代码块约 230 行
  （top：commit_kick+mel_w 47 行、ffa_busy 29、dash_floor_w 24、floor_w 20）。
  throw_model 簇（54 行）暂缓——与教师网络活组件身份待最终确认。est_gate/counter_dodge_lag/ffa_push 保留。
- MoE 架构路线备忘：docs/MOE_ARCHITECTURE.md（三层稀疏 MoE：路由/专家/统一仲裁；Phase 4=多假设世界+在线校准）。

## 2026-12-13 方法学发现：A/B harness 受机器负载污染（重要）
- 背景：player.cpp 行1-7 宏默认早已烘焙为生产值（VFIX=2 等），故 base= 默认配置 == 生产 env。
- 观测：OODA_VFIX=2 vs base（本应逐位等价）测出 +1.8pt p=0.0086，opus 单格 74.3→82.5。
- 归因：9/13 对手用墙钟预算（thread_cpu_100ns），同种子不等于同行为；评测期间并行跑
  Qwen4 GPU 推理 + 9 workers → 对手每 tick 可用时间抖动 → 决策改变 → 配对失效。
- 规则（写入纪律）：配对 A/B 必须在 GPU/大负载空闲时跑；±2pt 以内的结论一律存疑，
  需重复验证。此前 evotune/commit_kick 的否决结论幅度 -7~-8pt 远大于污染量级，维持有效。
- 另：Phase 2 ROI 计数器已加入 DStats+fin()+dump（RUNG 行），24 局零漂移验证通过。

## 2026-12-13 Phase 2 首次 ROI 画像（RUNG 计数器产出确认）
- vs astra twinlakes t≈300：blk=3 thr=0 mv=298 —— 对 astra 几乎不出手，全程移动+偶尔格挡。
- vs opus：thr=1；vs fable/sol/carbon：thr=0（t≤300 窗口内）。后续正式画像用 batch 模式全局长。
- 排除的假象：hourglass 11001 seat1 = 双方出生即双坠坑平局（steps=1, winner -1），
  与我方决策无关；该图部分种子天然高平局率，评测分母要注意。

## 2026-12-13 OODA_COVER 扫描：否决（阈值不敏感，模型结构性失准）
- evotune-cover（train 21001-21010，600局/评估，空载）：50→0.668 / 45→0.650 / 55→0.658 / 35→0.652。
- 全部低于基线，差值 1~1.8pt 在 run 噪声（±1.8pt@1140局实测）内，但无一方向性收益。
- 结论：覆盖率门不是"太严"，而是**模型对 astra 类对手的估值形状错了**——继续调全局阈值死路。
- 下一步对应 Phase 4：对手机型校准（假设世界+在线校准），不是参数问题。
- 注：evotune 单次评估仅 26s，后续扫参成本极低；但每次须空载+理想复测防噪声结论。

## 2026-12-13 Astra 破绽清单（Qwen4 代码剖析，queue/astra-habits3.out，1v1 适用筛选）
- #8 格挡盲区：拦截要求 dartRadius-260 < dist ≤ slash_reach+120，极近距（<1500）出镖格挡候选被
  整批拒绝 → 探针：OODA_THROW_CLOSE 扫描（进行中）。
- #1 方向量化 16 罗盘格点：沿 22.5° 之间切向走，它候选集追不上横向分量。候选机制：走位加
  "格点间角度"偏置项。
- #2 方向连续性 +0.08/转向 -0.14：诱导跟随后瞬时反向。候选机制：假动作状态机。
- #4 跟进延迟 {2,4,6}+2200 硬阈值：停在圆外 100 单位白嫖窗口。机制：距离保持微调。
- #6 推测镖风险按我方 S_FREE/RECALL 帧分档（freeTicks>=4 → 0.31）：召回抖动压低它的闪避。
  注意与我们的 recall 正常使用冲突，须 A/B。
- #10 预算截断：制造多镖高负载迫其退化。主动化成本高，暂缓。
- 验证纪律：全部为"推测可利用"，须逐条探针验证，禁止直接进交付。

## 2026-12-13 决定性诊断：对 astra 全面被动（CBAND 分布）
- vs astra 300 步：833 次投掷被拒，分布 b0(0-9%)=718 / b1=82 / b2=25 / b3=8 / b4(40-49)=0。
- 86% 被判"几何上 hopeless"，不是 close call → **不是覆盖率校准问题，是单镖对自由对手
  几何上限**：nreact 逃逸方向扇已经覆盖一切。
- 同模式适用于所有对手（fable b0=155/186）——模型认为单镖就该靠 punish 窗口（committed
  目标 need=35），这与游戏设计（踢晕/格挡/硬直创造窗口）一致。
- 真正的问题：**vs astra 零主动性**——298 MOVE + 3 BLOCK + 0 出手/0 近战/0 冲刺。
  从不接近 → 从不在近战范围 → 从不踢 → 从不创造窗口 → astra 全程主导交锋。
- Phase 4 重新定义：不是"修模型"，是"创造窗口 + 反 Initiative"：
  1) 接近/踢击专家 vs astra 的使用率（为什么 melee 候选为零？距离门 + nokick？）
  2) block=3 次后有没有 punish 转换（挡完 astra 缴械 ~8 步窗口利用率）
  3) 破绽 #1/#2（罗盘量化 + 方向连续性诱导）作为接近手段

## 2026-12-13 OODA_THROW_CLOSE 扫描：否决（破绽#8 全局化不成立）
- 1800→0.688 / 1500→0.675 / 2200→0.677（train 21001-21010，600局）。双向更差，维持 1800。
- 注：不排除"对 astra 有效但被其他对手抵消"，但天梯看池化，维持否决。

## 2026-12-13 新机制：逼位绕行 OODA_HERD（Phase 4 第一个窗口创造专家）
- 机制：双方持镖对峙选绕行侧时，改选"对手背后更封闭"的一侧（5 点 standable 开放度探针），
  把对手往墙/坑边赶。物理依据：coverage 的逃逸扇在 roll() 里走真实引擎，墙方向逃逸被实际削掉。
- 探针（twinlakes 11001 vs astra，300 步）：inWindow 121→154，投掷 acc 0→2，thr 0→6。
  机制生效：逼位确实创造出了出手窗口。
- 默认 0（零漂移已验），池化 A/B（evotune-herd）进行中；过了再做 held-out 全量。

## 2026-12-13 OODA_HERD 逼位：否决（机制生效但净收益为负）
- 分项（120局/对手）：astra .55→.525 / fable .608→.600 / opus .767→.725 / sol .683→.700 /
  carbon .808→.767。4/5 对手为负，池化 -2pt。
- 教训：逼位确实创造出手窗口（vs astra inWindow +33%，acc 0→2），但绕行点牺牲了我方
  自身位置安全，窗口收益抵不过走位代价。
- 推论：窗口创造类机制必须同时约束"我方站位不退化"——下一代设计要把 openness 探针
  双向化（对手封闭 + 我方开放），或并入 move 候选评分而非替换目标点。
- HERD 保持默认 0（代码留档，kill-switch 已内置）。

## 2026-12-13 Phase 0b batch3 完成
- 删 11 簇默认关开关（evade_zig/natw/jit/floor_w/dash_floor/ffa_safe_farm/ffa_busy/ffa_keepkick/
  ffa_floors/ffa_endgame/passive），sim.cpp env 加载表同步清理。24 局零漂移 + FFA 冒烟过。
- 遗留死字段入 batch4：floor_d、ffa_e1w、commit_kick+mel_w 主干（47行）、jseed/mix64。

## 2026-12-13 HERD2 逼位梯度：否决（剂量依赖的单调恶化）
- 2000→0.653 / 6000→0.620 / base 0.677。单调负相关，无 120 局噪声可解释。
- HERD（目标替换）与 HERD2（打分梯度）两种实现都净负 → "把对手往地形赶"整体路线否决，
  不是实现问题，是方向问题：对手会重新选位，粗糙开放度探针≠roll() 的 26 步真实逃逸。
- Phase 4 窗口创造转向其他候选：接近/踢击主动性、block→punish 转换率、假动作诱导
  （astra 破绽 #2 方向连续性）。

## 2026-12-13 Phase 0b 全部完成（batch1-4）
- 四批共删除 ~35 项死开关/死代码块（Qwen4 出 patch ×4，我审核+24局零漂移验收 ×4）。
- 死亡主干 commit_kick+mel_w（47行）已拔。player.cpp 净减约 350 行。

## 2026-12-13 DEATHTRACE 工具链勘误 + FFA 死亡回放首例
- 勘误：DEATHTRACE 只在 FFA 生效（duel 一方死亡即 game.over，死后不再调用 decide），
  duel 死因分析目前只能人工读 trace 尾部。如需 duel 自动化死因分类，要改引擎或改用 bench 逐局 G 行。
- FFA 回放（twinlakes 11001，t=27 坠坑死）：死前 24 步 sv=15 恒定（搜索一直认为安全），
  最后一步 sv=0 且 work=74（全候选死亡时的短路）。直接死因是踏上进塌区——与对手无关。
- 附带发现：t=15 我们对 committed 的 astra（st=7）在 1.27m 出手（THROW_CLOSE）——
  punish 窗口的利用是存在的，问题依旧是无窗口时的零主动性。

## 2026-12-13 Token 对比（K3.1 阶段 vs K2.8 阶段，02:44 分界，wire.jsonl usage.record 口径）
- K3.1 阶段（11-25~12-13 02:44）：2454M total（k3.1-pro 2016M/7636 turns；kimi-for-coding 438M/1464 turns）。
- K2.8 阶段（02:44~05:41，约 3 小时）：71M total（490 turns，全部 kimi-for-coding）。
- 单轮均值：K3.1 ≈264K/turn；K2.8 ≈145K/turn（-45%）。
- 注：两阶段任务密度不同（K3.1 阶段含大量历史探索），口径仅供相对参考。

# ============ 2026-12-13 六小时窗口终版总结（K2.8 02:44~08:44）============

## 1. 本窗口完成事项与验收
- **Phase 1 决策脊柱**（4 提交，全部 24 局 sol 镜像逐字节零漂移）：
  c5b4c359c INTERCEPT→候选 / cf7ed1799 RECALL→阶梯 / 0e9e28d05 BLOCK→阶梯 / 16a62b8e9 冲刺斩并入 consider()。
  旧优先级 BLOCK>RECALL>THROW>INTERCEPT>MOVE 完整保留；RECALL 关键论证：safety 值域 [0,curH+1]，
  eligible⟺rv=curH+1，>= 比较复刻无条件抢占（Qwen4 发现，已核实）。
- **Phase 0b 死代码清除**（4 提交，Qwen4 patch ×4，零漂移 ×4）：~35 项开关、净 -350 行，
  commit_kick+mel_w 主干已拔。player.cpp 从 2235 行降至 ~2050 行。
- **Phase 2 观测**：ROI per-rung 计数器 + CBAND 覆盖率拒绝分布带 + A/B 负载污染方法学记录。
- **Phase 4 探针 ×2**（均默认关、零漂移、kill-switch 内置）：
  HERD（目标替换，.55→.525 vs astra，池化-2pt，否决）/ HERD2（打分梯度，剂量依赖单调负，否决）。
- **诊断**：vs astra 零主动性（86% hopeless 档）；DEATHTRACE 仅 FFA 生效的勘误 + 首例回放分析。
- **扫描 ×2**：COVER 35/45/55（全负，阈值非杠杆）、TCLose 1500/2200（全负，破绽#8 全局化否决）。

## 2. Token 效率（wire.jsonl usage.record，02:44 切分）
- K3.1 阶段（11-25~12-13 02:44）：2454M total = k3.1-pro 2016M（7636 turns）+ kimi-for-coding 438M（1464 turns）。
- K2.8 阶段（02:44~05:41 约 3h）：71M total（490 turns），单轮均值 145K vs K3.1 的 264K（-45%）。
- Qwen4-35B 本地（GPU 侧，本窗口 7 任务）：~363K tokens（prompt 273K + completion 90K）；
  会话累计 13 任务 465K。CPU 侧 evotune 5 轮扫描 ≈ 6000 局对战，零 token。

## 3. 交接清单
- OODA 主线：Phase 1 剩"步4 veto→扣分"（首个行为改变步，须 A/B）；Phase 2 路由层未开始；
  Phase 4 方向已修正为"窗口创造"——HERD 路线整体否决，转向假动作诱导（astra 破绽 #2）/
  接近踢击主动性/block→punish 转换率。
- A/B 纪律：配对须空载（GPU 空闲）；±2pt 结论存疑；evotune 单参数扫描 26s/评估，protocol 已固化
  （evotune_cover/tclose/herd/herd2.py 模板 + 分项 per-opponent patch 在 evotune_herd.py）。
- 探针状态：HERD/HERD2 留档默认 0；astra 12 条破绽清单在 queue/astra-habits3.out（#8/#10 已否，
  #1/#2/#4/#6 未验）。
- 后台任务：无运行中。Strata 服务（127.0.0.1:8086）待命。
- 工具：oracle/_fixhunks.py（Qwen diff hunk 计数修复）、_tokreport.py（token 统计）。
- 基线：24 局 zero-drift 基线轨迹（zero-drift/base_*.txt，旧二进制 sim_commitkick.exe）勿删。

## 2026-12-13 人机对辩记录（K2.8 × Qwen4-35B，2 回合，题：逼位双否后下一步）
- 原始记录：oracle/results/qwen-solo/queue/discuss-r1/r2.json。
- 反方一击命中：用模型自己的分数证"几何上限"是循环论证；平坦阈值响应 ⇒ 排序无信息 ⇒
  形状错；punish 窗口内准+窗口外不准 = 条件化失败，不是"自由对手不可命中"。
- 我部分接受的修正：形状部分错（对 astra 躲闪模式条件性失准），非全真非全假。
- 反方抓我的错误：commit_kick 否决的是"冲刺踢"不是踢击本身，但同意"先修接近再叠动作"。
- 终审三点（采纳）：
  1. 按对手分桶须同报各对手基础躲闪率（否则"条件化失准"与"对手先验不同"不可分）；
  2. "迫使格挡/躲闪"指标有循环风险，校准与策略价值拆成两个实验；
  3. **预承诺判据**：0-9% 桶实测 ≥15% 且 AUC≥0.65 → 改练校准（尾部 isotonic+逃逸几何特征）；
     AUC<0.60 或该桶 ≥25% → 弃打分门改 rollout 几何门；中间带 → 只练尾部特征。
- 下一步实现：OODA_FORCE_THROW 影子回放（强制投出+记录预测分桶+实测结果，按对手分桶+基础躲闪率）。

## 2026-12-13 Qwen4 整体代码评审（6.5/10）+ 逐项核实
- 评分：6.5/10，"被统计脚手架救活的高耦合搜索器"。认可三强：引擎接地推演、观察延迟显式化、
  work/bud 预算+观测闭环。
- R1 adaptPassive 单向锁：属实。nThrow≥3&&nPunish≥2&&零击杀→整局锁出手；nPunish 含镖撞墙
  和第三方踢。进攻上限的静默钳制候选。→ A/B（加衰减退出）。
- R2 BLOCK 绑 ihave：规则约束（RULES.md 5.4：手里有镖→挥砍，没镖→踢），非 bug。
  但其 FFA 定价观察（V  rarely 过阈值）成立，留作 FFA 调参项。
- R3 recall_win 吞 INTERCEPT：属实，零漂移化石（旧"RECALL 无条件抢占"语义的副产品）。
  INTERCEPT 在 recall 路径成死代码；战略上"站桩召回时该能反打"→ 行为改变，须 A/B。
- 新 bug：pred_err 未初始化（245 声明/997 只初始化 pred_t）→ 修复。
- 高价值机会：counter_dodge_lag=1 与自家 DEATHTRACE 证据（≈6）矛盾 → 立即扫描。
- 预算饿死（Qwen）：coverage 单次 ~340 step，21 次 consider 先到先得，后段 rej_bud；
  → 攻击段预留 50% + 按 foe 轮转为候选改进。
- 架构五缺：Belief 层、统一价值函数、对手策略接口、预算调度器、参数序列化。

## 2026-12-13 counter_dodge_lag 扫描：否决（模型校准≠胜率，重要认知）
- base(1)→0.678 / 4→0.590 / 6→0.555 / 8→0.548；astra .55→.30。剂量依赖崩溃。
- DEATHTRACE 证据说"6 才现实"（镖飞 1-5 步 < 观察延迟），但把模型改"现实"后表现雪崩——
  lag 调大=模型假设我们更晚才能开始躲=更悲观=打法更缩。**安全乐观是激进水平的承重墙**：
  那 16/25 例"搜索以为安全"的死亡是校准错误的真实代价，但修掉它付出的胜率代价更大。
- 推论：估值器的"错误"可能是策略的一部分；改校准前必须先问"这个错误在替什么决策兜底"。
- 维持 counter_dodge_lag=1（注释已有历史 A/B 痕迹，本轮复核确认）。

## 2026-12-13 adaptPassive 衰减（OODA_PASSIVE_REC）：held-out 否决
- train(21001-21010)：0→0.683 / 200→0.677 / 500→0.690；held-out(11001-11019 配对 1140局)：
  500 vs 0 = -0.4pt p=0.66。训练族增益不复现 → 否决，保持默认 0。
- 附注：我们投掷极少，nThrow≥3 的局本身就少，锁的触发率低——这解释了双向都接近零效应。
  该机制的真实价值要在"出手量提高之后"才会显现，留档待用。

## 2026-12-13 四模型评审盲评对比（Qwen4-35B 本地 vs K3.1P/Codex/DeepSeek 云端）
- 方法：同题同材料（code-review-k31p-brief.md），互不参考，对照已验证事实清单记分。
- 已验证事实归属：
  - 全员命中：adaptPassive 单向锁（G1）、预算先到先得饿死（G6）。
  - Qwen 独家命中：pred_err 未初始化（G2，真 bug 已修）、recall_win 吞 INTERCEPT（G4）。
  - Codex 独家命中（经裁判微测试复现）：safety() 缺对手近战建模→召回被判满安全后被踢进坑（G7）；
    **观测协议无 killer/cause→nThrowKill 恒 0→adaptPassive 锁的击杀出口是死代码（G8，我已读 observe() 证实）**。
  - DeepSeek 独家命中：roll() invalid 当安全+回放无自一致性校验（G9）、攻击候选 hold=0 对移动基线
    hold=8 的不对称门+free_recovery 使 THROW_FREE 实际需 ~74% 原始覆盖（G10）。
  - K3.1P 与 DeepSeek 共同命中：教师瞄准覆盖物理提前量（G11）。
  - Qwen 半误报：BLOCK 绑 ihave（实为规则约束）。
- 结论：云端整体更强（Codex 实证方法独有——会跑裁判微测试；DeepSeek 量化深度独有——
  预算/滑行/阈值算术全部核对 dart.hpp 常量）。但 Qwen 非碾压差：核心命中集与 K3.1P 几乎一致
  + 2 个有效独家，成本为零（本地 4 分钟 vs 云端额度）。
- 分工定论：Qwen 做初筛/对辩/日常审查；重大机制实现前的终审用云端；评审发现一律经引擎或
  源码核实后才进队列（G7/G8 这类"读代码看不出的"只能靠运行验证）。
- 新增队列：G7（safety 补近战假设→召回推演）、G8（锁出口修复+stun 计数改事件制）、
  G9（invalid 改"未知"+回放自校验计数）、G10（攻击候选加出手后逃跑尾巴，600局配对）。

## 2026-12-13 THROW_HOLD（G10 探针）：held-out 否决
- train(21001-21010)：0→0.675 / 4→0.688(+1.3) / 6→0.650 / 8→0.657。hold=4 受 opus +6.7 驱动。
- held-out(11001-11019 配对 1140局)：4 vs 0 = -1.8pt p=0.16（astra/opus/sol 全降）。
- 训练族增益不复现 → 否决，默认 0 留档。附注：Codex 微测试显示尾巴在塌陷带逃生有真实价值，
  但天梯常态下蓄势期横移对弹道的扰动代价 ≈ 逃生收益；可能需要"仅当站立会死时才带尾巴"的条件门，
  列为 V2 候选。

## 2026-12-13 AP_FIX（G8 修复探针）：train 否决
- base 0.695 / ap_fix=1 0.677（-1.8pt，opus .825→.742；噪声带内但方向为负，且事件计数=更少触发锁=
  更激进，与全天模式一致）。保持默认 0。G8 修复代码留档——锁触发率极低的阶段它的收益无法体现。
- 元模式（今日 8 连否）：COVER/TCLose/HERD/HERD2/dodge_lag↑/passive_rec/THROW_HOLD/AP_FIX 全部
  否决。共同特征：都是"在现有估值结构内提高激进度/改参数"。断言：参数级与单机制级空间已挖透，
  下一波增量必须来自估值结构的改变（G7 近战建模/G9 invalid 语义）或对手针对性训练。

## 2026-12-13 G9 量化：invalid 率 0.000%（86,425 rolls，6 局 vs astra/fable）
- DeepSeek R1 担忧在 1v1 实测可忽略（我方历史回放确定性自洽）。语义修改降级，计数器保留（免费）。
- 下一个估值结构修复：G7（safety 补对手近战假设——Codex 复现过召回送死局）。

## 2026-12-13 G7 SAFEMEL 双门扫描：否决归档
- 3500 门：0.672 vs 0.678（vs astra -5/opus +5 对冲）；2200 门：0.670 vs 0.670（完全洗平）。
- Codex 复现的召回送死场景真实但稀有；两种门都"省的和赔的相抵"。G7 估值修复未产生天梯增量，
  与 G8/G10 一并归档。"八连否"meta-pattern 更新为"十连否"：估值修复类探针同样洗平——
  当前性能处于局部均衡，单点修复的得失在对手间对冲。
- 剩余大方向：对手针对性训练（对 astra 的 0.55 是最大单项失分）+ 深度 2 招式（then_at 已验证可行）。

## 2026-12-13 小黑（远端 7945HX）作业系统建立
- temp_transit/jobs/ 投递协议 + START_HERE_xiaohei.md（前台手册：云端模型编排、本地小模型执行）
  + JOBS_PROTOCOL.md（执行器协议）。打包器 oracle/remote_make_job.py（镜像仓库布局保路径自洽）。
- 首作业 JOB-20261213-bt-baseline：全池 13 对手 × 80 种子 × 6 图 × 2 座位 ×2 遍 = 49,920 局，
  产出 BT 基线 + 小黑噪声底（两遍差）。注意：BT 绝对值不可跨机比较，只采同机配对差。

## 2026-12-13 PITAIM 对辩击毙（预实现制度首次成功拦截）
- 反方三点：几何对称陷阱（接近段先送窗口）/基率义务/payoff 链第二环（踢中后手里无镖）。
- 基率核查（KBAND 计数器新装）：vs astra 300 步 melee gen=280、覆盖率拒绝≈0、nokick=0，
  但 RUNG mel=0 → 全部死于安全门（hv 门对 A_MELEE 不计数，原不可见）。
- 结论：踢击 vs 持械对手被安全门理性地杀掉；对无镖/硬直对手的踢击窗口出现时我们已在捡镖/投掷。
  地形加分不改变安全门判决 → PITAIM 不修，对辩省下一整套实现+A/B。
- 附带制度收获：对辩义务条款有效；KBAND 计数器保留（踢击漏斗今后可见）。
- 踢击链真瓶颈排序：①接近（dist 门）②vs 持械的安全门（可能理性正确）③payoff 需己方镖在手边。

## 2026-12-13 小黑首轮值班记录
- 前台正确执行协议：自检失败 → 定位根因到打包缺陷（oracle 嵌套层被压 + 漏 workspace/match.py）
  → PYTHONPATH 验证修复可行 → ESCALATION 请示，未动输入文件、未越权。
- 批复选 B（授权本地修，范围限定两项），DIRECTIVE 已落盘 xiaohei/。
- 本地 make_job.py 已修（repo/ 嵌套 + match.py）。mimo 已关停，Qwen4-3B 下载中（~42min）。

## 2026-12-13 FFA 死因批量分析（Qwen4，20 局 6 死）
- 6/6 环境死（坠坑/塌陷，killer=-1）；未见被对手击杀死亡——FFA 生存端死因单一。
- 机制（Qwen 回放分析）：①sv=15 饱和但坑不在 15 步代价内（"认为安全地走向坑"）②sv 递减 9 步无消费
  ③预算耗尽兜底（work=74 签名）3/6 ④动作锁定（投掷/格挡/DASH）落点无地形校验——
  "隔着坑冲刺 +30000"被滥用为死亡向量。
- H1 假设：坑/塌陷硬掩码 + 落点校验器 + 兜底路径校验。验证探针：sv_sat_steps/pit_reject_cnt/
  death_after_nosrch；判据：cause=0/百局降 ≥70% 且被杀率不显著升。
- 状态：待反方对辩 → 实现 → A/B。

# ============ 压缩交接点（2026-12-13 ~14:00，上下文将压缩，此后从本条目恢复）============

## 此刻状态（全部已提交，工作树干净时可信任 git log）
- 代码：player.cpp ~2070 行。决策脊柱 BLOCK>RECALL>THROW>INTERCEPT>MOVE 完成；探针全部参数门默认关。
- 正式目标：**BT +50（200.5→250.5）**，月度复核；<+15 触发换赛道评估。破零目标=held-out +1.5pt。
- H1 三臂实验**正在后台跑**（bash-ijlrlmc4）：base / PITMASK=1 / PITW=30000+DASHJUMP_SAFE=1，
  train 族 600 局×3，结果在 results/h1-screen.json。出来后：①看胜率 ②跑 FFA 死因探针
  （20局/臂数 DTH 行数，判别判据=对辩预注册：C 单独消 ≥80% 坑死且 B 无增量→量纲错配确诊）。
- 等小黑：DIRECTIVE（选B授权修包：补 workspace/match.py + 加 repo/ 嵌套层）已投 mail/to_xiaohei/；
  修完自检后跑 BT 基线（49,920局×2）。我的 make_job.py 已修同样缺陷。
- 信箱/通知架构：mail/ 双向协议 + watch_mailbox.py 后台循环（bash-m5qht43b，零token看守，
  写 ATTENTION_K28.md）+ 我每2小时安全网 cron（01M9QDT9TMN5M9028JGBW2KZWD，只读 ATTENTION）。
  人类已退出中转。看守循环随本会话死亡——提权后可用 schtasks 永久化。

## 今日十连否（全部留档默认关，勿重试）
COVER扫/TCLose扫/HERD/HERD2/dodge_lag↑/passive_rec/THROW_HOLD/AP_FIX/SAFEMEL×2/PITAIM(对辩击毙)。
Meta-pattern：参数级+单机制级+估值修复级探针在当前均衡全部洗平/为负。
**剩余两条主线**：①死因驱动修复（H1 在跑）②对 astra 针对性训练（.55 是最大单项失分）。

## 关键工具位置
- evotune 变体模板：oracle/evotune_*.py（克隆 sed 改 GRID/BASE_ENV/results 目录）；abx.py 多 cfg 配对。
- Qwen 委托：oracle/qwen_delegate.py（--context 格式 path:first:last，相对 oracle/，今天两次笔误）。
- GPU 队列：oracle/results/qwen-solo/queue/GPU_STANDING_QUEUE.md；对辩协议=每个新机制先反方对辩。
- 压缩自动化：docs/COMPACT_AUTOMATION.md（同一 js 单元格：点(760,762)→type /compact→等900ms→点发送箭头(1050,810)）。
- 蒸馏文档：docs/LESSONS.md（Qwen 资料员维护，新会话先读它）。
- 24局零漂移基线：results/qwen-solo/zero-drift/base_*.txt（旧二进制 sim_commitkick.exe 生成，勿删）。
- 编译："D:/kimi_workspace/AI-games/arena006/tools/w64devkit/bin/g++.exe" -std=c++17 -O2 -I ../../workspace -o sim.exe sim.cpp（在 oracle/ 下；sim.cpp #include ../player.cpp）。

## 恢复后立即做
1. 读 TaskOutput bash-ijlrlmc4 → H1 三臂结果 → FFA 死因探针（OODA_DEATHTRACE=1，20局/臂数DTH）。
2. 读 ATTENTION_K28.md（小黑可能已回 BT 基线/RECEIPT）→ 终审 → 记入 BT 基线。
3. 按 H1 判据裁决；若 C 臂确诊量纲错配，做 held-out 复核后晋级为交付默认值（首个正收益）。

## 2026-12-13 H1 三臂：双判据否决（11连否）
- 胜率（train 600×3）：maskB -0.7pt p=0.76 / priceC +0.8pt p=0.68 — 噪声内。
- 死因（20局FFA×3臂 DTH 计数）：base 7 / maskB 8 / priceC 8 — 远不达"消 ≥70-80%"判据。
- 结论：坑死不由 1500-vs-30000 量纲错配驱动。剩余机制（死亡分析原文）：预算耗尽兜底无地形校验
  （3/6 work=74 签名）+ 15 步视野外的慢塌陷 + 动作锁定。这些在"单点修复"范式下继续试的期望收益已很低。
- 方向定论：死因线和对 astra 线都需要结构性方案（预算调度/对手识别），单机制探针范式暂停。
  下一优先：小黑 BT 基线（测量设施）→ 对手针对性训练设计（对辩先行）。

## 2026-12-13 下午：G9 协议修 + H1 前提被证伪 + 基建（canary/双机同步/显存修）
- **G9**：observe() 原本不传 cause/killer/dead_t（dart.hpp:1156 只拷 alive/kills/team/可视态），
  DTH 的 "cause=0 killer=-1" 全是结构体默认值占位 → 此前所有"环境死"分类都是行为推测、
  无法从协议验证。修法：k==seat 时拷贝三字段（自知，零泄露）。
- 零漂移验证：ffa_g9.sched（20局，held-out 11001-11020，ooda+astra+fable+sola，6图轮换）
  新旧二进制（sim_commitkick vs G9 新编）9 条死亡逐条 t/坐标一致，仅归因不同。
- **H1 前提证伪**：held-out 族 9/9 死因为对手击杀（8 镖 1 砍，killer 真实座位号），0 坠坑。
  "FFA 死因单一=环境死"是旧 sched 的局部现象。FFA 生存端真问题=被镖杀（多对手 Dodge 压力）。
  H1 已在此前探针否决（7/8/8 每20局），死因线整体关闭，不再追加。
- **Strata 修复**：原 262k ctx 把 expert cache 饿到 22 tok/s；改 ctx 65536 + 不传 vram-margin
  （传 margin 会让槽位吃满到 floor，运行时 2MiB 分配触发 OOM 自杀——两次实测）→ 35-41 tok/s。
- **canary_quality.py**：3 金考题（埋 3 bug 代码审查/对辩反对理由/实验记录抽取），IQ4 基线已留档；
  IQ3_XXS 切换后跑 check（结构/重复率/长度/任务分四层报警）。
- **双机**：流水线同步 MSG 已投 temp_transit/mail/to_xiaohei/（含请求：BT 状态回报 + astra held-out 配对补数）。
- 待办：IQ3 分片2（另一对话下载中）→ 切换 + canary check；astra 针对性训练（.55 最大失分，需对辩先行）。

## 2026-12-13 14:25 小黑 BT 基线验收（采信）
- base 在小黑机（7945HX）BT = 196.6（r1=197.32 / r2=195.96，差 1.36 = 噪声底，CI95 ±30）。
- astra 对 base 胜率 76.1%（小黑机口径）。BT 绝对值不可跨机比较（本机口径 ≠ 官方天梯 200.5）。
- **功率结论**：12.5k 局/遍只能检出 ±30 效应；所有后续晋级验证升级规格为 25k 局/遍 × 2（CI≈±15）。
- 事故记录：12:52-14:15 小黑零产出 = 小白侧 BaiduNetdisk 同步挂起（已重启客户端恢复），非小黑故障。
- Qwen4 常驻模型切换到 UD-Q3_K_XL（kv q4 + MTP2/ngram-suffix，1.8.2）：生产 55-63 tok/s
  （IQ4 时代 22-41）。canary：T1 grade3/T2 grade1/T3 截断（IQ4 基线同样截断过，题目方差大）。
  对辩质量实测通过（astra 破绽审查：定量反驳 #1 cos=0.981、纠正我把 5+ 人 stride 当 1v1、
  "没想过的问题"=86% hopeless 可能是门禁前置判定非投丢——值得跟）。代码生成实测通过
  （summarize_deaths.py 直接跑通 ffa_g9 数据）。
- astra 对辩要点（待裁决）：1v1 是 16 向不是 8 向（#1 量级 2%）；优先级 #2 转向连续性 > #1 > #4 > #6；
  破绽 #6 confidence 公式对象存疑（pressure 用目标 confidence）。

## 2026-12-13 15:00 ADC-1 进行中
- DARTLOG（diag 模式，引擎 ground truth，零行为风险）+ analyze_darts.py（fixture 验证，修 1 解析 bug）。
- 数据采集：twinlakes 21001-21300 双座位 600 局，后台运行中。
- 常驻模型终定 Q3_K_XL（用户测速：IQ3/Q3KXL decode 均 180-190 tok/s bench，生产 55-63）。

## 2026-12-13 15:15 ADC-1 裁决落地 + 25k 基线下达
- 裁决：**模型诚实**（双侧对移动目标 kill 0.0%，静止 3.2-3.6%，minD 全桶 ~930-1150）。
  门不误杀 → "多出手"路线封顶；新主线 = 制造敌方 commitment × 惩罚窗口。
- 决斗死因（base env，150局 vs astra）：我方 52 死 = 33 镖 / 17 坠坑 / 2 砍（生产七参数下待重测）。
- 新 sim.exe（G9+DARTLOG）24 局逐字节零漂移复核 PASS → 空投小黑。
- JOB-20261213-bt25k 已下达（25k×2，噪声底目标 ±15；sha256[:16]=8695fa19e6b9a790）。

## 2026-12-13 17:50 bt25k 终审采信（同步重置后回传到位）
- base 锚定 ~198（r1=197.82 / r2=198.56，噪声底 0.75，√2 收敛符合预期）。+50 = 同口径 ~248。
- **方法级发现：BT bootstrap CI95 ±30 不随局数缩（12.5k→25k 恒 ±30）——对手聚类方差主导，加局数无效。**
  晋级验证主判据改为**逐对手配对胜率 + McNemar**（尤其对 astra），BT 降为参考。
- 小黑执行器实录：10 次失败全为包缺陷/驱动层，模型翻译零误 → 包自检硬门保留。
- packager 修复：workspace/build.py 补传（第二轮同病）。
- 同步僵尸队列经用户"重置同步"清除，双向恢复。

## 2026-12-13 18:30 P1 裁决：D′/P2 双杀 + 换框 commitment 卫生学
- D′ bait 按预承诺判据不立项（lift 0.076/RR 2.27 双不达标）；P2 反应式运动学封顶 5.2%（仿真 928 dash）。
- **诊断金矿：我方 52/52 死亡全在 S_THROW**。投掷=自杀窗口是 vs astra 失分的统一解释。
- 换框：投掷全程暴露定价；G10 throw_hold 升格候选。对辩后实现。

## 2026-12-13 19:00 M1/M2 实现并空投（af3a50f）
- M1 惩罚能力门（m1a committed_until≥t+flight+1 / m1b 拾取账 / m1c dist>free_d）+ M2 地形门（[t,t+flight] 站立格）。
- 默认关，24 局零漂移过，M2 冒烟 rej=15、M1 冒烟 rej=0（覆盖过关的投掷本就多在安全窗——与 27.1% 死亡率不矛盾：
  那 27.1% 是" accepted 投掷"的死亡，含安全门放行后的；A/B 见真章）。
- A/B 交小黑 JOB-20261213-m1m2-ab（McNemar 主判据首单：升线 +2.0pt p<0.10 或 vs astra +4pt；否决 -1.0pt）。
- 本机 GPU/CPU 被用户 IQ3(8087,12线程) 占用，配对赛不能在本地跑（空载铁律）。

## 2026-12-13 20:45 M1/M2 A/B 回传：按预承诺判据双否决
- held-out 11,856 局配对（19种子×13对手×2座位×4臂，bad=0，小黑 VERIFIED）：
  **m2 = -12.1pt（触否决线≤-1.0）**；m1m2 = -12.8pt（触线）；**m1 = -3.7pt（负向无收益）**；无臂触及升线。
- M2 否决解读：地形门过杀——[t,t+flight] 全窗口查塌把大量良性出手滤掉（或为 cell_at_step 未来时刻语义过悲观）。
- M1 否决解读：m1a/b/c 条件未选中更有价值的出手，纯约束。
- 两机制默认 0 留档。commitment 卫生学的"门"层级挖透；锁本身改革不可行（throw_pre/post 是引擎配置，非 bot 可选择）。
- 元模式更新：13 连否。M1/M2 走后本日所有"改门/改参数"路线全部封死。

## 2026-12-13 21:10 编译链静默失败根因（教训）
- **g++ 2>&1 | grep -A2 error | head -6 会 SIGPIPE 杀掉 g++**（warnings 洪量→head 提前关闭管道→
  编译中断但 BUILD_DONE 照打、旧二进制留下、零漂移"通过"是旧行为）。两轮 SHADOW 采集用了旧二进制，
  导致 move 候选缺失/g 字段缺失的假象。修复：编译输出只 tail 不 head，且必须检查 EXIT。
- 已重编译并验证：SH g 字段 + move 候选(207/局) + 零漂移全过。shadow4.log 采集中。
- night_shift.py：Qwen4 权重标定夜班车（阶段A标定≤25轮→B全图采集→C巡逻），硬边界控制器模式。
