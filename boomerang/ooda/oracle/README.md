# oracle/ —— 进程内对局台 + 全信息教练 + 蒸馏流水线

这个目录是"先训练一个不受 10ms 限制的强 oracle，再压缩回脚本"的实验台。
所有程序都不走管道、不起进程：选手程序和对手程序被编进同一个二进制，
对局规则与 `arena.exe` 是同一份 `dart.hpp`，所以**同种子同动作的结果逐位一致**。

## 组件

| 文件 | 作用 |
|---|---|
| `sim.cpp` | 进程内 1v1 对局台。`sim batch <opp> <map> <seed0> <n> <seat>`；`sim bench ...` 打印每步耗时。支持用环境变量覆盖现役 bot 的参数（见下）。**2026-12-09 加了四人局：`sim ffa <赛程文件>`**（每行 `G <gid> <seed> <map> <a0> <a1> <a2> <a3>`，输出名次/积分/击杀/死因/死时/动作统计/指纹；14 个官方 bot 全编进去时 1000 局官方方法天梯约 23 秒）。 |
| `coach.cpp` | 全信息教练：在真实对局里，关键步枚举"我的首拍"候选，用**真对手**续走到 120 步（或终局），按存亡选最好的一步；其余步用现役策略。`COACH_DUMP` 可把每次搜索的（观察特征 + 候选动作 + 结果）写盘，供蒸馏。 |
| `feat.h` | 学生网络/教练共用的 40 维特征（全部只看 `Obs`，部署时也是延迟观察）。含"候选走位与对手飞镖预测轨迹的最近距离"等几何量。 |
| `fixture.py` | 用 `sim` 跑与 `tools/ab.py` 相同的固定赛程（5 对手 × 6 图 × 5 种子 × 2 座位）。 |
| `compare.py` | 同一批对局的配对比较（基线 vs 教练），带 McNemar 检验。 |
| `train_student.py` | 从 dump 训练候选重排学生（listwise ranking，npz 权重）。 |
| `export_student.py` / `make_student_bot.py` | 把 npz 权重导出成 C 数组，生成 `player_student.cpp`（原 bot + 学生重排）。 |

## 快速复现

```bash
cd boomerang/ooda/oracle
CXX=/Users/xutony99/Documents/deepseek-harness/default-workspace/tools/dsh-gxx
$CXX -std=c++17 -O2 -I ../../workspace -o sim sim.cpp
$CXX -std=c++17 -O2 -I ../../workspace -pthread -o coach coach.cpp

# 1) 基线 vs Astra（60 局，固定赛程的 astra 切片）
python3 fixture.py ./sim --opps astra --workers 7

# 2) 教练（真对手 120 步前瞻，只在对手镖在飞时接管）配对比较
python3 compare.py ./coach astra 3 9 4 --h 120 --workers 5

# 3) 产标签 + 训练学生
COACH_H=120 COACH_DUMP=/tmp/lab.txt python3 coach_run.py ./coach2 astra 3 9 4 --workers 5
PY=.../python3   # 需要 numpy
$PY train_student.py --dumps "/tmp/lab.txt.*.txt" --out /tmp/student.npz
$PY make_student_bot.py /tmp/student.npz ../player_student.cpp
$CXX -std=c++17 -O2 -I ../../workspace -DSTUDENT_BOT -o sim_stu sim.cpp
python3 fixture.py ./sim_stu --opps astra --workers 7
```

## 结果（2026-12-07）

### 1. 进程内对局台与 arena 逐位一致

twinlakes 21001/21002 × 两个座位共 4 局：胜负、步数（342/221/70/353）与 `arena.exe` 完全相同。

### 2. 真对手在回路里的收益（vs Astra，60 局/组）

| 做法 | 种子 21001–05 | 种子 21501–05（验证） |
|---|---:|---:|
| 现役 bot（基线） | 30.8% (18–41–1) | 18.3% (11–49) |
| 教练 H=30（只对手镖在飞时搜） | 38.3% (+7.5) | — |
| 教练 H=120 | **45.0% (+14.2)** | 21.7% (+3.3) |
| 教练 H=120 合并 120 局 | **33.3% vs 24.2%（+9.1）**，配对不一致 23:12，McNemar p≈0.09 | |

结论：**真对手 + 120 步前瞻确实能多赢，但幅度只有 ~+9 点（Astra 仍然赢多输少）**，
且 H=30 与 H=120 在两组种子上差别很大——说明随机性/种子敏感性强，不能只看一组。

### 3. 从 oracle 学到的第一件事：方向分辨率

教练的改法里 64% 是"保持动作类型、只改方向"，角度集中在 ±15°~±45°。
把现役 bot 的 `ndir` 从 12 提到 20（更细的方向网格），官方 300+300 固定赛程：

| 版本 | 标准 300 | 镜像 300 | 合并 600 | Astra（120 局） |
|---|---:|---:|---:|---:|
| 现役（ndir=12） | 55.3% | 50.5% | 52.9% | 29.2% |
| ndir=20 | 53.2% | 53.0% | 53.1% | **33.3%** |

结论：**对 Astra 从 29.2% 提到 33.3%，但总胜率持平（53.1 vs 52.9）**，
其他对手的涨落在两套种子上方向相反（fable 镜像 64.2%→44.2%，opus 镜像 46.7%→69.2%），
判定为噪声级，不替换正式版。

### 4. 学生蒸馏：失败（可复现的负结果，含全信息上界对照）

- 60 局 × ~20 次搜索 = 1217 个决策、~1 万个（状态, 候选）样本；40 维特征；48–24 MLP；listwise 排序损失。
- 留出局上：学生 argmax 与教练一致率 **11.4%（随机 11.1%）**；
  "基线会死"的状态里学生能挑到存活候选的比例 **28%**（训练集 63%，严重过拟合）。
- 接进 bot 实测（vs Astra，两组种子各 60 局）：学生 **26/120 = 21.7%**，基线 **29/120 = 24.2%**——
  会改动作，但改得略亏（21001–05：30.0% vs 30.8%；21501–05：13.3% vs 18.3%）。
- 诊断：特征与 120 步存亡的相关性最大只有 |r|=0.18；120 步的结果主要由后续对局（对手行为）决定，
  小网络无法从延迟观察里分辨"这一拍好不好"。
- 踩过的坑：`feat.h` 曾开 40 个 float 却写 42 个（越界 2 个），导致 -O2 下随机段错误；
  修好后学生才真正生效。
- **上界对照（关键）**：把特征换成裁判真值状态（全信息）再做一遍，留出局一致率 12.6%（随机 11.1%），
  "基线会死"时挑到存活候选 27%（训练集 66%）。→ **瓶颈是标签本身**（120 步存亡由后续对局主导），
  不是特征、网络或数据量。复现：`COACH_FEAT_TRUE=1` 产标签后照常训练。

### 5. 其他被否掉的廉价变体（vs Astra，60 局）

| 变体 | 胜率 | 对照 30.8% |
|---|---:|---:|
| `aim_lead`=0/1/2/3 | 25.0 / 13.3 / 20.0 / 18.3% | 全部更差 |
| 预算 7000→30000（H=18） | 34.2% | 噪声级 |
| H=24 + 预算 30000 | 21.7% | 更差 |
| 混合 ndir（近距离 20、远距离 12） | 20.8% | 更差 |
| 召回时"对手镖在飞就不召回" | 29.2%（fable 47.5% vs 38.3%） | 镜像种子 21501 与基线逐位相同 → 噪声 |
| 几何躲镖加分（miss 距离，w=20k/60k） | 25.0 / 23.3% | 更差 |

## 环境变量（sim 用）

`OODA_NDIR`、`OODA_H`、`OODA_BUDGET`、`OODA_AIM_LEAD`、`OODA_EVADE_ZIG`、
`OODA_DASH_PEN`、`OODA_FLOOR_D`、`OODA_MEL_W`、`OODA_BLOCK_THR`、`OODA_PUSH`、
`OODA_PREF`、`OODA_DASHML`、`OODA_GEO`、`OODA_STUDENT`。

四人局专项（v6，只在 MODE=1 生效）：`OODA_COVER_FFA`、`OODA_PREF_FFA`、`OODA_FFA_PCT`、`OODA_FFA_REACT0`、
`OODA_FFA_DASHDODGE`、`OODA_FFA_THROW_SAFE`、`OODA_FFA_SOFT_TOL`、`OODA_FFA_THROW_FAR`、`OODA_FFA_MELEE`、
`OODA_FFA_DASHML`、`OODA_FFA_DASHML_UNARMED`、`OODA_FFA_MAXFOES`、`OODA_FFA_PUSH`、`OODA_FFA_FLOORS`、
`OODA_FFA_FLOOR_W`、`OODA_FFA_BUSY`、`OODA_FFA_H`。2026-12-09 的四人局训练结论与负结果见
`E:\XuZY\lab\ffa\REPORT_FFA.md` 和 `开发日志.md` 第 8 节。

### 6. oracle 给现役 bot 带来的实际晋级

教练分析指出"信息差在看得旧，不在算得少"。据此把**教师模型**（原本只用来瞄点）改成
"估计对手此刻在哪"（4 步前的观察 + 模型预测的 4 步位移），替换原来的直线外推：

| 种子（300 局） | 原版 | 新版 |
|---|---:|---:|
| 21001–05 | 55.3% | 54.8% |
| 21501–05 | 49.3% | 58.2% |
| 22001–05（镜像） | 50.5% | 55.7% |
| 23001–05 | 52.7% | 51.2% |
| 合计 1200 局 | 52.0% | **55.0%**（Astra 25.0%→33.3%） |

正式 600 局口径 52.9% → **55.25%**，已晋级进 `player.cpp`（实现见 `player_est2.cpp`）。

### 7. 隐藏投掷检测器：第一个学得会的学生（AUC 0.905）

标签换成"信息缺口"本身：**对手在最近 4 步里是否扔了一支我们还没看见的镖**。
300 局 / 9 万个决策点，20 个部署时可得的特征，逻辑回归：

| 阈值 | 报警率 | 精确率 | 召回率 |
|---|---:|---:|---:|
| 0.40 | 1.7% | 0.70 | 0.28 |

AUC 0.905（`/tmp/hidden_detector.npz`，数据脚本 `sim3 dump ...`、训练 `train_hidden.py`）。
**但用不上**：bot 的搜索本来就有"他可能在我看不见的步里扔镖"的最坏情况假设，
检测器的信息是它的子集，接进去不改变决策（除非削减保守性，风险更大）。

## 下一步（如果继续）

1. **学生的标签换成"30 步内的即时存亡"**，并只在"基线会死"的少数状态上训练/部署（现在是全状态平均，信号被稀释）。
2. **候选生成补全**：原地站定时也要有 8 个方向的候选（现在会退化成 1 个）。
3. **不要学动作，学"对手的镖会落在哪"**：这是延迟 4 步下真正的信息缺口，也是教练与现役 bot 差距的主要来源。
4. 用 `COACH_DUMP` 的数据做**逐状态反事实**分析（每次死亡倒推 20 步，找唯一能活的走法），
   比全状态蒸馏更省样本。

---

# 2026-12-10 新增：1v1 场次分析工具（v7 轮）

本轮的四个工具都在这里，配合 `AUDIT.md` 使用（**开工先读 AUDIT.md**）。

## 新增 sim 模式

```bash
# 死亡上下文统计（每局一行 DEATH：双方状态/镖态/距离/致死镖龄）
./sim diag <opp> <map> <seed0> <games> <seat>

# 逐帧全状态导出（双方位置/速度/状态/计时/镖态 + 双方实际动作）→ autopsy.py 的输入
./sim trace <me> <opp> <map> <seed0> <games> <seat> <out>

# ledger 模式可指定"我是谁"（用 Astra 当参照：--me astra）
./sim ledger <opp> <map> <seed0> <games> <seat> [mename]
```

## 新增 python 工具

| 文件 | 用途 |
|---|---|
| `abx.py` | **多配置配对筛查**：同一批对局跑 K 个 env 配置（同一个 sim 二进制），输出每对手胜率 + 对 base 的 McNemar。例：`python3 abx.py --sim ./sim --seeds 11001-11019 --opps astra,fable,opus,sol,carbon --cfg base= --cfg v7=OODA_VFIX=2,OODA_PITKICK=150000,OODA_COVER=50` |
| `detail.py` | 按 (对手, 地图) 拆分的胜率表 |
| `autopsy.py` | 尸检：解析 `sim trace` 文件，把每次死亡回溯到"致死镖出手那一步"，统计当时我们的状态/意图/直线度/时间阶段、对手出手次数与"每次出手杀伤率" |

尸检的标准用法：

```bash
# 1) 生成 trace（每个 (图, 座位) 一次调用，一局一条/或批量 19 局）
./sim trace ooda fable ../../workspace/maps/twinlakes.txt 11001 19 0 /tmp/tr/tr_ooda_fable/twinlakes_s0.txt
# 2) 汇总
python3 autopsy.py /tmp tr_ooda
```

注意：
- `trace` 的 `S` 行格式为 `S <n> <n 个整数>`，字段顺序见 `autopsy.py` 的 `idx_step`。
- 尸检统计是**相关级**证据（R 级）；用之前先按 `AUDIT.md` 第 3 节做干预实验确认因果。

## 本机计时与信念真值探针（2026-12-12）

Windows 的 `GetThreadTimes` 粒度可能让对手的毫秒预算随机截断。筛查可编译独立对局台：

```bash
g++ -std=c++17 -O2 -DSIM_HIGHRES_TIMER -I ../../workspace -o sim_hires.exe sim.cpp
py -3 abx.py --sim ./sim_hires.exe --seeds 11001-11019 --workers 4 \
  --cfg base= --cfg v7=OODA_VFIX=2,OODA_PITKICK=150000,OODA_COVER=50
```

这只替换对局台里的计时来源，不修改对手源码、引擎物理或交付程序。先对同一局跑两次 `trace` 检查重复性，再比较结果。

```bash
OODA_BELIEF=1 OODA_VFIX=2 OODA_PITKICK=150000 OODA_COVER=50 \
  ./sim_hires.exe belief fable ../../workspace/maps/twinlakes.txt 11001 1 0 belief.log
py -3 analyze_belief.py belief.log --out belief.json
py -3 analyze_forecast.py belief.log --out forecast.json
```

`belief` 把真值与内部估计写入同一个 stderr 流。分析器按**文件、seed、时刻、座位、对手**对齐；不得跨地图只按 seed 合并。当前误差结论和实验状态见 `../results/duel-20261212/EXPERIMENT_LOG.md`。
