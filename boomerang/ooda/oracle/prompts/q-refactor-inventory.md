# 任务：player.cpp 决策路径全量盘点（只读，输出结构化清单）

你是代码审计员。通读 player.cpp（2197 行，一个竞技游戏 bot 的决策代码），产出三份清单。所有条目必须有行号。**不要建议修改，只盘点现状。**

## 清单 1：环境开关登记表
sim.cpp 用 env 给 Params 接线。对每个 `OODA_*` 开关：名称、Params 默认值、player.cpp 里实际被读取的位置（行号）、是否影响决策路径（ alive ）还是从未被读取/永远走默认（ dead ）。特别注意：OODA_TEACHER、OODA_EST_NOW、OODA_THROW_MODEL、OODA_NEAR_DART、OODA_RECALL_FAR、OODA_BLK_PEN、OODA_GEO、OODA_EST_BLEND、OODA_EST_ERR0、OODA_NATW、OODA_JIT、OODA_REACT0、OODA_ACTUAL_DODGE、OODA_COMMIT_KICK、OODA_MEL_W、OODA_DASH_THREAT、OODA_LATEATK、OODA_COUNTER、OODA_SELFBLK、OODA_FFA_*——逐项给状态。

## 清单 2：绕过 argmax 的决策点（"抢方向盘"专家）
找出所有"提前 return / 强制选中 / 状态机覆盖"的决策点。对每个：行号、触发条件（原文）、它强制选什么动作、以及它跳过了哪些后续评估（如跳过移动候选循环）。已知候选：BLOCK 早退（~1562）、RECALL 早退（~1695）、以及任何 `return fin(`、`goto`、状态机标志（如 terrain-kick、chase、fake-slash 状态机）的强制动作。按代码执行顺序排列。

## 清单 3：统一评分域的健康度
移动候选循环（~1746-1900）是"评分项叠加+argmax"的健康模式；投掷候选（~2100-2160）也是。确认这两个域里评分项的完整列表（E1/E3/E4/E5/zig/pitkick/align/steering 等，行号），并指出有没有哪个评分项内部藏了"强制跳过"（continue/veto 整个候选而非扣分）。

输出为三个 markdown 表。总 ≤1800 字。

## 输入
