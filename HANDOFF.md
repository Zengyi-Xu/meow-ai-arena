# HANDOFF — 2026-12-13 傍晚（432K 上下文，compact 失败后的强制交接）

> 新会话启动指令：读本文件 + `boomerang/ooda/results/duel-20261212/EXPERIMENT_LOG.md` 末尾 100 行 + `docs/LESSONS.md`。

## 终目标（不可动摇）
天梯 BT +50（基线带 197-200，单机内配对衡量，月度复核）；最大单项失分 = vs astra（胜率 ~0.45，astra BT +305.3 第 1，我们 +200.5 第 2）。

## 当前在制（按优先级）
1. **小黑 bt25k**：`D:\BaiduSyncdisk\temp_transit\jobs\JOB-20261213-bt25k\`（8.1MB，JOB.md 五步）——百度云同步堵塞，**用户正手动复制到小黑**。小黑收到后跑 25k×2（种子 11001-11160，新二进制 sha[:16]=8695fa19e6b9a790，约 40-60 分钟）。回传后：make_receipt.py 出骨架 → K2.8 终审（噪声底目标 ±15）。信箱协议：temp_transit/mail/（ATTENTION_K28.md 由看守循环写，bash-0z807jzi）。
2. **ADC-2 D′（commitment 制造）设计已定稿**（`results/adc2-commitment/DESIGN.md`，三轮 IQ3 对辩产物，已提交）：
   - 实证链：1822 镖 → 唯一杀伤窗口 = 目标 S_DASH 6.4%（11/172）；FREE 0.1%；S_SLASH 0%（反镖）。
   - 运动学：DELAY=4；DASH 8 步 committed（2 锁+4×750+2 锁）；镖 ~1000/步 → 看见再反应来不及，必须我方触发+开环预瞄。
   - **下一步 = P1 触发器探针**：DARTLOG 扩展为每 tick JSON（astra 真值轨 a_true_* + 观察轨 a_obs_* 双轨，验证期禁用真值轨）；5 层×150 bait+对照；判定=Fisher lift≥0.15 & RR≥2.5 & 潜伏期 70%∈[1,6] & 剂量反应 ρ≥0.4。然后按决策树裁决（无触发器→转 P2 只打自发 committed 态）。
3. **GPU 状态**：用户的 IQ3 实例占着 8087（全部显存）。Q3_K_XL 常驻服务（8086）已停，**用户用完 8087 后**以 ctx 131072（kv q4，KV 仅 +360MB）重启，对辩队列恢复。

## 今日已完成（勿重做）
- G9：observe() 传自己死因（7ddbed5，24 局零漂移验证；H1 前提证伪：held-out FFA 9/9 死于对手击杀，死因线关闭）。
- ADC-1：DARTLOG + analyze_darts.py（1822 镖，裁决=模型诚实）。
- 工具链：canary_quality.py（IQ4 基线留档）、make_receipt.py、analyze_darts.py、summarize_deaths.py。
- 小黑 BT 12.5k 基线采信：196.6±0.7，噪声底 1.36，CI ±30 → 验证规格升级 25k×2。
- 同步盘疏通：arena006-r2（26,604 文件）移到 D:\arena006-r2-archive；temp_transit 现 263 文件。
- 对辩三轮（IQ3@8087）：D→D′ 修订，安全门全局阈值问题确认（阈值层面杀伤，非双重过滤）。

## 铁律（延续）
每步编译 + 24 局零漂移（base_* 4图×6种子）；行为改变 evotune(21001-21010)+held-out(11001-11019) McNemar 双过；±2pt 结论存疑；BT 绝对值不跨机，只信同机两遍差；单机制探针 5 连否换框（今日已 11 连否，探针范式暂停中，D′ 是结构性方案）。

## 环境备忘
- 编译：`g++ -std=c++17 -O2 -I ../../workspace -o sim.exe sim.cpp`（oracle/ 下）。
- 评测：abx.py --sim ./sim.exe --seeds ... --opps 13人 --workers 9 --cfg base= --cfg x=KEY=VAL。
- 生产 env 七参数已烘焙为 player.cpp 宏默认（--cfg base= 即生产）。
- 本地 Qwen4：Strata 1.8.2，模型文件 G:\strata\q3kxl\（Q3_K_XL 常驻选型）/ iq3xxs\（用户 8087 自用）。
- 小黑：7945HX，执行器 Qwen4-3B（8085），前台=云端模型，心跳 temp_transit/xiaohei/HEARTBEAT.json。
