# 任务：player.cpp 死开关/死代码盘点（Phase 0b，只读分析，输出报告）

你是 C++ 代码审计员。审计 boomerang/ooda/player.cpp（~2235 行，一个游戏 bot）。
目标：找出"默认关闭、且没有任何已规划实验要打开"的开关与死代码，为删除做准备。

## 背景
- 参数系统：文件中有 P.xxx 形式的运行参数（通过环境变量 OODA_XXX=值 覆盖，见参数加载代码，约 150-260 行附近）。
- 已知活组件（**不要建议删除**）：T_W1/T2/W3 烘焙教师网络（行80-87，use_teacher 默认1，决斗瞄准在用）。
- 已知已否决机制：commit_kick（默认关，A/B 否决，永久关闭）。

## 要输出的盘点表（每行一项）
| 开关/代码块 | 行号 | 默认值 | 读取点 | 使用点 | 默认路径是否可达 | 处置建议(删/留/待实验) | 理由 |

## 审计规则
1. 列出所有 P.xxx 参数（默认值 != 生产 env 配置中使用的值时特别标注）。生产 env 配置：OODA_VFIX=2 OODA_PITKICK=150000 OODA_COVER=50 OODA_FREE_D=5000 OODA_COVER_FREE=50 OODA_FREE_LEAD=0 OODA_FREE_RECOVERY=2，其余默认。
2. "使用点"必须给出确切行号；只在统计/调试代码（DS.xxx、stats_on()、why_on()）里出现的参数标"仅观测"。
3. 默认关闭且使用点为空 → 死开关，建议删除。
4. 默认关闭但有使用点 → 判断是否有 EXPERIMENT_LOG.md 或 docs/PHASE1_REFACTOR.md 里规划的实验要打开它；没有则标"待实验确认"并列出。
5. 顺带检查：#ifdef 包起来但从未定义的宏（除 OODA_TRACE 外）→ 死代码。
6. 不读行 80-87（巨型权重表，跳过即可，行号区间传参时已排除）。

## 参考文件（已提供上下文）
- player.cpp 参数加载段、P 结构定义段
- docs/PHASE1_REFACTOR.md
- results/duel-20261212/EXPERIMENT_LOG.md（最近的实验记录）

输出：markdown 表 + 不超过 10 行的总结（最值得删的 top3 及预计收益：代码行数/编译时间/认知负担）。
