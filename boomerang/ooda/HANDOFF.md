
## 追加（2026-12-13 晚）：ADC-2/3 全链路结论 → M1/M2 实现中
- ADC-2 D′ 不立项（P1 触发器 lift 0.076/RR 2.27 不达标）；P2 反应式运动学封顶 5.2%。
- ADC-3 归因：per-throw 暴露死亡率 27.1%（峰值 t+4/5 = commit 结束重叠反杀）；地形死 25/350 在锁内。
- **实现中：M1 惩罚能力门**（m1a=它 committed_until≥t+flight+1；m1b=镖不在手且拾取账≥flight+1；m1c=dist>free_d；
  对辩终审规格在 results/adc3-throwhygiene/round2.json）+ **M2 地形门**（[t,t+flight] 站立格不塌）。
- 判据（先写后跑）：train 500 调参 / held-out 500（~300 出手）；升线 Δkill≥+3pp 或 Δ暴露死≤-5pp 且 kill 不降>2pp；
  否决线反向；M1/M2 分别消融。全部 env 门默认关。
- 数据采集工具：P1LOG/DARTLOG（sim.cpp diag），分析器 analyze_throw_v2.py。
- 小黑：bt25k 已采信（锚 198，噪声底 0.75，CI 聚类受限 → McNemar 逐对手配对是主判据）；下一份作业 = M1M2 晋级的配对局。
