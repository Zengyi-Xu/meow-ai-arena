# 训练脚本（离线，不进比赛包）

这些脚本用来从回放训练"教师模型"，再把权重嵌进 `player.cpp`（当前正式版就是教师瞄点版）。

## 流程

1. `build_dataset.py`：把 `workspace/replays/duel-*` 的回放解析成 `/tmp/ds/*.npz`
   （每局：双方 10 维玩家状态、7 维镖状态、5 维动作，逐步）。
2. `build2.py`：把每局展开成"观察窗口 → 对手未来 1..5 步位移"的训练张量（153,766 条）。
3. `train_mlp2.py`：训练位置教师（592→256→128→10，numpy，约 4 分钟）→ `/tmp/mlp_weights2.npz`。
4. `make_teacher.py`：把权重和特征代码生成进 `workspace/var_teacher.cpp`（比赛用单文件）。
5. `build_throwpred.py` / `train_throwpred.py`：对手"5 步内会不会扔镖"的分类器（AUC 0.93）。
6. `build_value.py` / `train_value.py`：局面价值模型（单帧 74 维，AUC 0.78）。
7. `make_dodge_bot.py`：把扔镖预测接到横移上（实验用，已否决）。

## 关键结论（详见 `../开发日志.md` 6.12–6.15）

- 位置教师：3 步预测中位误差 292mm（按速度外推 664mm），接进瞄点后 600 局 +2.65。
- 扔镖预测：AUC 0.926（阈值 0.2 时精确率 51%、召回 67%），但直接拿来做横移会伤害原本的走位。
- 价值模型：AUC 0.78，作为"走位加项"试过两档权重（15 万 / 3 万），都低于不加。

## 环境

numpy（本机自带）；不需要 GPU。torch 在这台 macOS 上因嵌入 Python 的签名限制装不上，
所以教师/学生/价值/预测器全部是 numpy 手写的 MLP。
