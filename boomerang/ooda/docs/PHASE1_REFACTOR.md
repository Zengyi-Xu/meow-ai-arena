# Phase 1 设计草案：候选池 + 统一价值函数（v0.1，待盘点结果 reconcile）

## 现状决策脊柱（5 个出口）
1. BLOCK 早退（~1582）：格挡定价循环选中则 return，跳过全部移动/出手评估
2. RECALL 早退（~1711）：safety 安全且 soft 低 → return
3. THROW（~2172）：consider() 覆盖门通过 → return
4. INTERCEPT（~2212）：拦截捡镖 → return
5. fallback：移动候选 argmax（~2215）

## 目标结构
```
candidates = []
# 每个生成器只负责"提出方案 + 初评"，不 return
gen_move(candidates)        # 现有健康域，原样
gen_block(candidates)       # 原早退1：把 block_ok/V 转成候选(Block, V')
gen_recall(candidates)      # 原早退2：Recall 候选，safety 软分
gen_throw(candidates)       # 现有 consider() 池，原样
gen_intercept(candidates)   # 原出口4
best = argmax(统一评分(c) for c in candidates)
```

## 统一评分 = 分层字典序（复用现有 sc 语义）
- L0 安全：sv*100000（死亡步数主导，沿用）
- L1 动作价值：各生成器贡献的 bonus（block 的 V、throw 的命中价值、intercept 的抢夺价值）
- L2 软风险：-sf*soft_w 沿用
- 关键不变量：**任何生成器不得 veto 别人的候选**（现存 consider() 里的 mate_near_line continue 等也逐步改扣分）

## 转换顺序（按风险升序，每次转换后立即 A/B + sol 镜像零漂移对默认路径）
1. INTERCEPT → 候选（最小最独立）
2. RECALL → 候选
3. BLOCK → 候选（最复杂，格挡与投掷/移动的交互是历史否决高发区）
4. consider() 内部 veto 改扣分（mate_near_line、nokick）
5. 死开关清理：throw_model/T_W 表（默认关，1.57MB 死重）、其余盘点确认的死开关

## 验收
- 每步：sol 镜像逐字节零漂移（默认路径）+ 5对手×19种子配对 A/B（行为可改，胜率不得显著降）
- 全部完成后：机制读数对照（blk_acc、RECALL 频率、投掷分布）+ 全池 BT 复核
- 失败回退：git 分支隔离，逐步提交，每步可单独 revert
