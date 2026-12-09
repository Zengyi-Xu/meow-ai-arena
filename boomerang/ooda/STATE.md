# STATE.md —— 当前状态 / 下一步（给压缩上下文后继续用）

更新时间：2026-12-09。所有数字都来自本仓库实测，复现命令见文末。

## 1. 项目与目标

- 游戏：meow-ai-arena 第 11 集「回旋镖」1v1（800 步 / 40 秒 / 每步 10ms CPU / 观察延迟 4 步）。
- 交付物：单个 C++17 文件 `boomerang/ooda/player.cpp`（`#include "dart.hpp"` + `DART_MAIN`）。
- 晋级口径：固定赛程 300 局（标准种子 21001–05）+ 镜像 300 局（22001–05），5 个对手 × 6 图 × 2 座位。

## 2.00 最新（v5，2026-12-09，Astra 均势达成，勿回退）

在 v4 基础上再加两处"对手模型修正"（相对 v6 约 +7pt）：

- **`dashdodge = 3`（主收益，约 +3~4pt）**：扔镖覆盖率里加上"对手看到镖后横向冲刺闪避"的反应
  （2 个垂直方向、比正常躲避提前 3 步起冲）。三组独立 600 局 +3.17/+4.17/+2.00pt。
- **`dashml_unarmed = 1`（+2~3pt）**：对手空手且能动（S_FREE/S_DASH）时不"冲刺近战"——冲刺锁死 8 步正撞它踢
  （Astra 空手时 0.58 次/局起脚，28% 发生在我们 S_DASH 期间）。两组 600 局 +2.00/+3.33pt。

**实测（2026-12-09 最终）**：

| 口径 | 结果 |
|---|---|
| Astra 300 局 × 4 套（6 图 × 25 种子 × 2 座位） | 51.67% / 54.33% / 52.33% / 49.00%，**合计 1200 局 51.83%** |
| Astra 官方标准 60 局（21001–05） | **55.0%**（v6 是 41.7%） |
| 300 局 fixture 总胜率（标准种子） | **约 68.3%**（Astra 55.0 / Fable 65.8 / Opus 78.3 / Sol 68.3 / Carbon 74.2） |

- 官方 `match.py check` 通过：无超时/非法输出/崩溃；CPU 平均 0.724ms/步、单步最多 1.82ms（预算 10ms）。
- 四人局/4v4：dashdodge 只在 1v1（M_DUEL）生效；dashml_unarmed 也只对 1v1 生效，非 1v1 行为不变。

## 2.0 v4（2026-12-09，历史，已被 v5 取代）

`player.cpp` 在 v3 基础上只改 3 个默认值 + 1 个保险（共 17 行）：

- **`react0 = 2`（主收益）**：扔镖覆盖率评分里，假设对手在"看到之前"就开始躲——旧模型等他看到（N+1+N≈9 步后），
  新版取**一半延迟**（≈4 步）。对应强队的提前闪避。1200 局交错配对对 Astra +8.8/+9.0pt（p=0.0008/0.0005）。
- **`throw_cb_max 2500→3500`（+2pt，与 react0 强绑定）**：对手没镖（不能格挡）时允许扔的距离上限。单独用是 -5.3pt。
- **`blind_zig 0→20000`（+3.5pt）**：看不见对手时横移换向的加分（打乱对手按旧速度外推的提前量）；两组独立种子同向，yinyang 图收益最大。
- **非 1v1 模式回退旧 react 模型**：四人局/4v4 本机 sim 无法验证，保持旧行为零风险。

实测（2026-12-09）：

| 口径 | 旧版 | v4 |
|---|---:|---:|
| Astra 标准 60 局（21001–05，连跑 3 次一致） | 29.2% | **41.7%** |
| Astra 留出种子组（27001/28001/29001–05） | — | **41.7% / 43.3% / 55.8%** |
| Astra 1200 局交错配对（两组独立种子） | 31.3% / 31.2% | **47.3% / 42.7%**（p<1e-4） |
| 300 局标准种子总胜率（5 对手） | 52.3% | **62.0%**（p=0.0087） |

300 局逐对手：Astra 28.3→41.7、Fable 48.3→58.3、Opus 53.3→71.7、Sol 60.0→61.7、Carbon 71.7→76.7（全部上升）。
权威记录见 `开发日志.md` 6.21；完整报告与补丁在 `E:\XuZY\lab\final\`。

## 2. 当前正式版（v3 历史，已被 v4 取代）

`boomerang/ooda/player.cpp`（= `player_est2.cpp`，md5 `a879bbfb5d66fe55b53c6591fadd180f`）
= v3 + 教师瞄点（592-256-128-10 位置预测）+ **教师位置估计**（把"对手现在在哪"从直线外推换成模型预测）。

| 版本 | 标准 300 | 镜像 300 | 600 局 | Astra（120 局） |
|---|---:|---:|---:|---:|
| 上一版（教师瞄点） | 55.3% | 50.5% | 52.9% | 29.2% |
| **当前版** | **54.8%** | **55.7%** | **55.25%** | **33.3%** |

- 1200 局（再加 21501–05、23001–05 两套独立种子）：**52.0% → 55.0%**，Astra **25.0% → 33.3%**。
- CPU：0.049 ms/步（最坏 0.335 ms，预算 10 ms）；`match.py check` 通过。
- 五对手里只有 Astra 还赢我们（29%/34%），Fable 54/59、Opus 57/67、Sol 61/48、Carbon 73/70。

## 3. 已建成的基础设施（最保值的资产）

`boomerang/ooda/oracle/`：

- `sim.cpp`：**进程内对局台**，现役 bot + 5 个对手编进同一二进制，同一份 `dart.hpp`。
  与 `arena.exe` **逐位一致**（4 局步数 342/221/70/353 相同；300 局复现 55.3%/30.8/47.5/66.7/62.5/69.2）；300 局 **35 秒**。
  支持任意一步强制动作、复制世界、环境变量覆盖参数。
- `coach.cpp`：真对手教练（枚举首拍候选，用真 Astra 续走 120 步）。对 Astra 合并 120 局 33.3% vs 基线 24.2%（+9.1，p≈0.09）。
- `fixture.py` / `paired.py` / `compare.py`：跑固定赛程、配对比较、McNemar。
- `feat.h`：候选动作 40/42 维特征（含几何躲镖量）。
- `train_student.py` / `train_hidden.py` / `export_student.py` / `make_student_bot.py`：蒸馏流水线（结论见下）。

## 4. 关键负结果（不要再重复）

1. **学生蒸馏不可行**：120 步存亡标签在 4 种特征下（延迟观察 11.4% / 重建世界 8.8% / 短视野 7.9% / **裁判真值 12.6%**）都≈随机（9 候选随机 11.1%）。
   → 瓶颈是标签（后续对局主导），不是特征/网络/数据。**别再训"动作重排器"。**
2. **隐藏投掷检测器**：标签"对手最近 4 步是否扔了看不见的镖"，逻辑回归 AUC **0.905**，阈值 0.4 精确率 0.70/召回 0.28。
   但该信息是现役搜索"最坏情况 counter 假设"的子集，接进去不改变决策。**学得会 ≠ 有用。**
3. **无效/噪声级**：`aim_lead` 0–3（13–25%）、预算 3 万（34.2%）、H=24（21.7%）、混合 ndir（20.8%）、
   召回门控（29.2%）、几何躲镖加分（23–25%）、ndir=20（Astra +4 但总分持平）、动态混合位置估计（不如现版）。
4. **`mel_w`（对手踢击威胁）历史结论**：47.0%（−1.2）→ 曾判"暂缓"。注意：那是把**行为**当**惩罚系数**调，
   没有先测"他什么时候踢、踢中多少"。

## 5. 当前正在做的事（本轮方向）

**行为账本（action ledger）**：先测，不建模。

统计 300 局里双方的六类动作（无/扔/砍/踢/冲/召回）使用次数、命中/被挡/落空、
死亡原因与致死动作、我们扔镖时对手是否在格挡状态。目标：找出漏分最大的交互（格挡？踢？冲刺？落坑？），
再决定改什么。已有线索：Astra 会主动格挡；引擎自带 `n_throw/n_block/n_kick/n_slash` 与 `cause/killer` 计数器，
但从未被系统读过。

后续候选（按数据再选）：
- 对手格挡的时机预测（我们多少镖被挡、他格挡的 2 步前摇 + 6 步收势是空档）；
- 踢击威胁建模（`mel_w` 是错误做法，应换成"时机预测"）；
- 把最坏情况搜索换成"按预测概率加权"（大改，风险高）。

## 6. 文件索引

- 正式版：`ooda/player.cpp`、`ooda/player.exe`、`workspace/ooda_player.cpp/.exe`（同内容）。
- 变体（记录用）：`ooda/player_est{,2,3,4}.cpp`、`player_recon.cpp`、`player_geo.cpp`、`player_hybrid.cpp`、
  `player_recall.cpp`、`player_student.cpp`；`workspace/var_est*.cpp`、`var_ndir20.cpp`。
- 跑分：`ooda/results/ab/*.json`（标准）、`ooda/results/ab2/*.json`（镜像）。
- 文档：`ooda/开发日志.md`（6.17 oracle / 6.18 晋级 / 6.19 全信息上界 / 6.20 隐藏投掷）、`ooda/README.md`、`ooda/oracle/README.md`。

## 7. 复现命令

```bash
cd boomerang/ooda/oracle
CXX=/Users/xutony99/Documents/deepseek-harness/default-workspace/tools/dsh-gxx
$CXX -std=c++17 -O2 -I ../../workspace -o sim2 sim.cpp          # 5 对手对局台
python3 fixture.py ./sim2 --seeds 21001-21005 --workers 7        # 300 局 ≈35s
python3 paired.py ./sim2 ./sim_e2 22001-22005                    # 配对比较
$CXX -std=c++17 -O2 -I ../../workspace -DEST2_BOT -o sim_e2 sim.cpp

# 官方验收（arena）
cd ../../workspace
CXX=.../dsh-gxx python3 build.py ooda_player.cpp && chmod +x ooda_player.exe
cd .. && python3 /Users/xutony99/Documents/deepseek-harness/default-workspace/tools/ab.py compare workspace/ooda_player.exe
python3 /Users/xutony99/Documents/deepseek-harness/default-workspace/tools/ab2.py compare workspace/ooda_player.exe
```

- Python（带 numpy）：`/Users/xutony99/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3`
- 注意：`build.py` 产出的 exe 默认没有执行位，需 `chmod +x`。

## 8. 工作纪律（本轮教训，继续遵守）

1. 先给行为表，再看胜率；看不到行为不改代码。
2. 先测量、再建模（不要把行为当系数调）。
3. 学习类方案先做"全信息上界"，学不会立即停。
4. 每个改动先说机制和可证伪预测，再跑；说不清就是调参。
5. 读对手源码/notes（Astra 的 `notes.md` + `player.cpp` 在 `boomerang/bots/gpt-6.2-astra/`），找固定习惯。
