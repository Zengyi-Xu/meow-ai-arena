# STATE.md —— 交接状态（另机继续开发用）

更新时间：2026-12-10（本机）。
本文件是**接手入口**：当前代码在哪、哪些结论可信、哪些实验被污染、下一步做什么、怎么复现。
配套：`oracle/AUDIT.md`（机制审计清单 + 分析纪律，**开工前先读**）。

---

## 0. 三十秒速览

- 仓库/分支：`Zengyi-Xu/meow-ai-arena`，本工作分支 `ooda-v7-defense`（基于 `ooda-v4-astra` tip `003d14e`）。
- 本分支 `boomerang/ooda/player.cpp` = v6 + 一批**默认关闭**的实验开关（`vfix/pitkick/natw/free_throw_d/free_lead/jit/cover_close`）。
  **默认行为与 v6 逐局一致**（所有开关默认 0；已在官方种子集上核对：五对手均值 62.3%，与 v6 相同）。
- 已验证有效的组合（官方种子 1140 局配对，p=0.0002）：
  ```bash
  export OODA_VFIX=2 OODA_PITKICK=150000 OODA_COVER=50
  ```
  **五对手均值 62.3% → 67.7%，Astra 52.9% → 56.8%（不退化）**。
- **但离目标（Astra 的 ~82%）还差 14 点。** 下一步不是调参，见第 7 节。

---

## 1. 项目与目标

- 游戏：meow-ai-arena 第 11 集「回旋镖」1v1（800 步 / 40 秒 / 每步 10ms / 观察延迟 4 步）。
- 交付物：单文件 C++17 `boomerang/ooda/player.cpp`（`#include "dart.hpp"` + `DART_MAIN`）。
- 当前目标（用户 2026-12-09 下达）：**把我们打其它四个模型（Fable/Opus/Sol/Carbon）的胜率拉到 Astra 打它们的水平（~80%）**，
  同时不能对 Astra 退化。

## 2. 验收口径（**这一条之前出过大错，务必遵守**）

- **主口径：官方种子集 `11001-11019`**（19 种子 × 6 图 × 2 座 = 228 局/对手，共 1140 局）。
  这是官方海选 1v1 数据（`results/games.jsonl.gz`，17,784 局）用的种子。
- 旧的 `21001-21005` 五种子 fixture（300 局）**偏乐观 ~6 点**，只能用于快速筛查，不能作为晋级依据：
  同一版本 fixture 68.3% vs 官方种子 62.3%。
- 平局按 0.5 计（`fixture.py` 口径）；`abx.py` 配对比较用 McNemar。
- 晋级前还要跑：官方 `arena.exe` 300+300（标准+镜像）、`match.py check`、以及 **FFA 回归**（见第 7 节）。

## 3. 当前数字（官方种子 11001–11019，228 局/对手，平局 0.5）

| 版本 | Fable | Opus | Sol | Carbon | **五对手均值** | Astra |
|---|---:|---:|---:|---:|---:|---:|
| v6（默认参数 = 本分支 player.cpp 默认） | 58.1 | 75.4 | 59.9 | 55.7 | **62.3** | 52.9 |
| v2pk150（`VFIX=2,PITKICK=150000`） | 57.2 | 75.7 | 63.6 | 61.8 | 64.6 | 56.8 |
| **v2pk150c50（再加 `COVER=50`）** | 58.3 | 80.0 | 65.4 | 67.1 | **67.7** | **56.8** |
| Astra（同一 sim，同种子，参照） | 79.8 | 83.3 | 78.1 | 87.7 | 82.2 | — |
| Astra（官方数据 games.jsonl.gz，参照） | 78.1 | 83.3 | 77.2 | 79.8 | 79.6 | — |

结论：sim 对 Astra 的复现与官方数据吻合（±2 点内），说明**对局台本身可信**。
我们和 Astra 的真实差距 ≈ 14 点（官方种子），不是旧 fixture 上看到的 9.6 点。

## 4. 本轮发现（两条真正有效的）

### 4.1 机制 bug：推演里对手只按 1/4 速度移动（最值钱）

- 引擎的移动输入是**方向**（`|M|>=1000` 才全速，速度 = `run_v × min(|M|,1000)/1000`）。
- v6 在三处把**观察到的速度 vx（mm/步，≤250）当方向**喂进推演：
  1. `base` 回放到"现在"（`nowX/nowY`，出手窗口的 `dNow` 用它）；
  2. `roll()` 里对手"保持速度"的相；
  3. `safety()` 里"保持速度"那条假设；另外格挡帧推演也有同样写法。
- 结果：bot 内部世界里对手以 62.5mm/步（=1/4 速度）移动 → 覆盖率高估、危险低估。
- 修法：`vel_in(vx,vy)` 把速度换算成方向（`×1000/run_v`），由 `OODA_VFIX` 控制：0=旧、1=只修回放、2=全修。
- 效果（官方种子）：**+2.6~3.4 点**，Astra 不退化。

### 4.2 缺口机制：被踢进坑/塌陷区完全没建模

- 我们 17/18 次落坑死亡是**被空手对手踢中 → 眩晕滑行 12 步（约 2.8 米）→ 落点不可站**。
- v6 的 `mel_w=0`，等于完全不考虑对手踢击。
- 修法：走位候选里算"2 步后位置若被空手、能动的对手朝'他→我'方向踢，落点是否可站"
  （`standable(map, 落点, t+14)`），不可站则重罚。`OODA_PITKICK=150000`、`OODA_PITKICK_D=2600`。
- 效果：官方种子约 **+2 点**（fable/carbon 的落坑死亡明显减少）。

### 4.3 覆盖率门槛 60 → 50

- 修好 4.1 后对手躲闪模型更真实（覆盖率更严），`cover` 从 60 降到 50 让出手量回到合理水平：约 **+2~3 点**。

## 5. 死亡尸检结论（为下一步定位用；**相关性级别，未做因果验证**）

数据：官方种子 228 局/对手，用 `sim trace` + `autopsy.py`。
当前最好版本下死亡数/228 局：Fable 103、Sol 81、Carbon 77、Opus 45（Astra 同条件 46/50/—/—）。

**对手每次出镖时我们的状态 → 这一镖打死我们的概率**（分母是"对手出手次数"，不是死亡占比）：

| 出手时我的状态 | 对手出手 | 打死我 | 每次出手杀伤率 | 该状态占我时间 |
|---|---:|---:|---:|---:|
| 自由移动 | 1424 | 129 | **9.1%** | 90.2% |
| 扔镖蓄势/硬直 | 10 | 3 | 20–40% | 1.2% |
| 挥砍硬直 | 16 | 10 | **62.5%** | 4.8% |
| 冲刺中 | 73 | 49 | **67.1%** | **1.0%** |
| 被踢晕 | 30 | 29 | **96.7%** | 1.0% |

解读（三条都还需要干预实验确认）：
1. **被抓承诺**：冲刺只占 1% 时间，对手却在其间出手 4.9% 的镖（5 倍过采样）；冲刺/挥砍硬直/眩晕中被打中率 62–97%。
   → 假说：对手在等我们"动不了"的窗口出手；修法是给冲刺/挥砍加"对手当前能否出手"的门。
2. **拿镖不扔**：82% 的镖亡发生时我们手里握着镖（Astra 只有 19%）。不是要乱扔，而是"持镖干走"给对手免费瞄准时间。
3. **Fable 的塌陷阶段**：Fable 78% 的镖亡发生在 t≥240（塌陷开始后），走位被压缩 → 被预测。
   Sol 则相反：30% 的镖亡发生在被踢晕后（Sol 爱踢）。

## 6. 已建工具（本分支新增）

| 工具 | 用途 |
|---|---|
| `oracle/sim.cpp` 新增 `diag` / `trace` 模式 | 死亡上下文统计 / 逐帧全状态+双方动作导出（`sim trace <me> <opp> <map> <seed0> <games> <seat> <out>`） |
| `sim ledger ... [mename]` | 账本模式可以指定"我是谁"（可用 astra 当参照） |
| `oracle/abx.py` | 多配置配对筛查：同一批对局跑 K 个 env 配置，输出每对手胜率 + McNemar（**新 workhorse**） |
| `oracle/detail.py` | 按地图/座位拆分的胜率 |
| `oracle/autopsy.py` | 尸检：把每次死亡回溯到"致死镖出手那一步"，输出状态/意图/直线度/时间阶段等 |

## 7. 下一步（按优先级，**先机制后统计**）

1. **读 `oracle/AUDIT.md`**，按清单先做机制审计（单位/语义/接线/延迟/解析器/数据源），再谈行为。
2. **信念 vs 真值探针**：给 bot 加调试钩子，导出它的内部估计（对手"现在"位置、镖落点、安全度），
   与引擎真值逐帧对比。上一个 +6pt 就是这类偏差挖出来的，**很可能还有**。
3. **被抓承诺的干预实验**（当前最强假说）：
   - 冲刺/挥砍候选在"对手有镖+自由+在射程内+视线通畅"时禁用或重罚；
   - 可证伪预测：冲刺次数↓、dash/挥砍相关死亡↓、总死亡↓；若冲刺次数降了而死亡没降 → 假说不成立。
4. **重测被污染的实验**：所有在 `vfix` 修好之前跑过的参数结论都要在新基线上重跑（清单见 `AUDIT.md` 第 5 节）：
   pref / cover / react0 / dashdodge / mel_w / floor_* / aim_lead / 走位随机化 / 自由出手窗口 / 近距出手门槛 / naim / nreact。
5. **晋级前验证**：官方 arena 300+300、`match.py check`、**FFA 回归**（`OODA_VFIX` 等开关目前只影响 1v1 行为，
   但若改成默认值，FFA 也会变；v6 的四人局成绩必须复测）。

## 8. 复现命令

```bash
# 编译对局台（需要 ../../workspace/dart.hpp、../../bots/、../../workspace/maps/、../../tournament/hidden/）
cd boomerang/ooda/oracle
g++ -std=c++17 -O2 -I ../../workspace -o sim sim.cpp     # 本机用的是 tools/dsh-gxx

# 官方种子基线（1140 局 ≈ 4 分钟，9 并发）
python3 fixture.py ./sim --seeds 11001-11019 --opps astra,fable,opus,sol,carbon --workers 9

# 配对 A/B（推荐；--cfg 里是 env）
python3 abx.py --sim ./sim --seeds 11001-11019 --opps astra,fable,opus,sol,carbon --workers 9 \
  --cfg base= --cfg v2pk150c50=OODA_VFIX=2,OODA_PITKICK=150000,OODA_COVER=50

# 行为账本 / 每图拆分
python3 ledger.py ./sim --me ooda --opps fable,opus,sol,carbon --seeds 11001-11019
python3 detail.py ./sim --seeds 11001-11019

# 尸检
./sim trace ooda fable ../../workspace/maps/twinlakes.txt 11001 19 0 /tmp/tr/tr_ooda_fable/twinlakes_s0.txt
python3 autopsy.py /tmp tr_ooda
```

环境开关（`sim.cpp` 的 `BotAgent::init` 里接线）：`OODA_VFIX` `OODA_PITKICK` `OODA_PITKICK_D` `OODA_COVER`
`OODA_COVER_CLOSE` `OODA_COVER_CLOSE_D` `OODA_NATW` `OODA_FREE_D` `OODA_FREE_LEAD` `OODA_JIT`
（后四个是未晋级实验开关，默认关）。

## 9. 文件索引

- 交付/工作 bot：`ooda/player.cpp`（本分支已含 v7 实验开关，**默认行为 = v6**）。
- 对局台与工具：`ooda/oracle/`（sim.cpp + abx/detail/autopsy/ledger/fixture/paired/compare.py + coach/shooter/feat.h + README.md）。
- 机制审计清单：`ooda/oracle/AUDIT.md`（**开工先读**）。
- 历史：`ooda/开发日志.md`（v4/v5/v6 全部实验记录；本节 12.10 的条目是本轮）。
- 分支：`ooda-v4-astra`（上一台机器的 v6 FFA 成果）、`ooda-oracle-lab`（更早的 v3 基线）。

## 10. 历史版本速记（细节见开发日志）

- v3：教师瞄点 + 教师位置估计，600 局 55.25%，Astra 33%。
- v4：`react0=2` + `throw_cb_max=3500` + `blind_zig=20000`，Astra 29.2%→41.7%。
- v5：`dashdodge=3` + `dashml_unarmed=1`，Astra 1200 局 51.8%；300 局 fixture 68.3%。
- v6（四人局专项，当前分支基线）：FFA 官方刻度 +110，第 3/14；1v1 行为与 v5 一致。
  **注意：v4/v5 的 1v1 调参是在 21001–05 五种子 fixture 上做的，官种子口径下偏乐观，可能过拟合。**
