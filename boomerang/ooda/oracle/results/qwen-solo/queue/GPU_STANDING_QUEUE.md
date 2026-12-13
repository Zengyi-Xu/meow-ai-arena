# 本地 GPU（Qwen4-35B @ Strata 127.0.0.1:8086）常驻任务队列

> 纪律：GPU 闲置 >15 分钟就从此队列取任务。委托器：`oracle/qwen_delegate.py`。
> 上下文分块传（排除 player.cpp 行 80-87 权重表）；诊断类 --reasoning low，
> patch 生成/对辩类 --reasoning high。产物一律落盘 queue/，主代理负责验收。

## 排队中（按优先级）
1. [对辩] **进行中**：astra 单挑破绽 #1/#2/#4/#6 反方审查（astra-duel-dialectic）。
2. [分析] ~~FFA 死亡回放批量分类~~ **已完成并升级**：G9 协议修后重跑 ffa_g9.sched
   （held-out 11001-11020）→ 9/9 死因为对手击杀（8镖1砍），0 坠坑；"环境死"是旧 sched 局部现象。
3. [对辩] 影子回放（OODA_FORCE_THROW）实验设计终审：按 opponent 分桶 + 基础躲闪率对照 +
   双指标（命中/位移收益）拆两个实验 + 预承诺判据复核。
4. [审查] 每个新 commit 的 diff 对抗性审查（抓等价性论证漏洞、手滑、未初始化）。
5. [资料员] EXPERIMENT_LOG 每增长 ~100 行，增量更新 docs/LESSONS.md（蒸馏协议=librarian-prompt.md）。

## 进行中
（执行时把任务移到这里，完成验收后移入"已完成"并记一行产出路径）

## 已完成（摘要）
- 2026-12-13：死开关盘点×2 + 删除 patch×3（batch1+2/3/4）+ RECALL/BLOCK patch + astra 破绽清单
  + 代码整体评审 6.5/10 + 对辩×2（几何上限判据）+ LESSONS.md 初版

## 常驻项 6：小黑收件初检（RECEIPT 协议）
触发：temp_transit/jobs/*/RESULT/ 出现 VERIFIED.txt 或 ERROR.txt 或 ESCALATION.txt 有新内容。
动作：读该作业 RESULT/ 全部产物，写 RESULT/RECEIPT.md（≤15 行）：
  文件清单与大小、bt 两遍数值与差（噪声底）、machine.txt 要点、异常标记。
红线：只报告不判断——"数值是否合理/是否采信"是主代理（K2.8）的终审，禁止 Qwen 下结论。
