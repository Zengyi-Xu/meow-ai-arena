"""从 v7/player.cpp 生成 v8 的两个文件。

control.cpp = v7 去掉不确定的 CPU 截断，换成确定性 rollout 步数预算（对照组）
player.cpp  = control.cpp 再加上"盲窗威胁"（实验组）
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
V8 = HERE.parent
SRC = V8.parent / "v7" / "player.cpp"

src = SRC.read_text(encoding="utf-8")

# ---- 1. 常量：确定性预算 ----
old = "struct Bot {\n    static constexpr int HIST = 810;\n"
new = (
    "struct Bot {\n"
    "    static constexpr int HIST = 810;\n"
    "    // 每一步允许花掉的 rollout 步数（确定性预算，不再看 CPU 时间）。\n"
    "    static constexpr i64 STEP_BUDGET = 6000;\n"
)
assert src.count(old) == 1, "anchor 1"
src = src.replace(old, new)

# ---- 2. 去掉 cpu0 ----
old = "        const auto cpu0 = thread_cpu_100ns();\n"
assert src.count(old) == 1, "anchor 2"
src = src.replace(old, "")

# ---- 3. CPU 截断 -> 步数预算 ----
old = """        for (const Candidate& c : cs) {
            if (cpu0 >= 0) {
                auto now = thread_cpu_100ns();
                if (now >= 0 && now - cpu0 > 52000 && best_score > -(1LL << 60)) break;
            }
"""
new = """        i64 spent = 0;
        for (const Candidate& c : cs) {
            // 确定性预算：按"要跑多少个仿真步"预扣，而不是看墙钟 CPU 时间
            // （Windows 上 thread_cpu_100ns() 只有 0 / 15.6ms 两种读数，会让同一份
            //  二进制在不同次运行里做出不同决策）。
            {
                int h = c.horizon > 0 ? c.horizon : horizon;
                i64 cost = i64(h) * (incoming ? 3 : 1) * 2 +
                           ((o.n == 2 && c.first.act == A_THROW) ? 96 : 0);
                if (spent + cost > STEP_BUDGET) continue;
                spent += cost;
            }
"""
assert src.count(old) == 1, "anchor 3"
src = src.replace(old, new)

(V8 / "control.cpp").write_text(src, encoding="utf-8")

# ---- 4. 实验组：盲窗威胁 ----
THREAT = '''
    // ===== 盲窗威胁（v8 实验机制）=====
    // 对手和对手的镖都晚 DELAY(=4) 步才可见。他手里有镖、能动、在射程内且没有墙时，
    // 接下来 4 步里他随时可以出手，而这 4 步里我们看不到镖 —— 只能靠"让他那份 4 步前
    // 的旧情报不准"来躲。这里对每个可能的出手步，按他自己的信息算出他会瞄哪儿，
    // 再把那条弹道和我们这条候选走位做扫掠判定，数出有几步出手会命中。
    static constexpr int THREAT_H = 20;

    void project_self(const Game& g, const Candidate& c, i64* px, i64* py) const {
        const Config& cf = info().cfg;
        const Player& me = g.p[info().seat];
        i64 vx = me.vx, vy = me.vy;
        i64 rvx = 0, rvy = 0, dvx = 0, dvy = 0;
        int lock = 0;
        if (c.first.act == A_THROW) {
            lock = int(cf.throw_pre + cf.throw_post);
        } else if (c.first.act == A_MELEE) {
            lock = int(cf.slash_pre + cf.slash_post);
        } else if (c.first.act == A_RECALL) {
            lock = int(cf.recall_pre);
        } else if (c.first.act == A_DASH) {
            scale_to(c.first.ax, c.first.ay, cf.dash_v, dvx, dvy);
        }
        if (c.first.act == A_NONE) {
            if (c.plan == 3) scale_to(c.gx - me.x, c.gy - me.y, cf.run_v, rvx, rvy);
            else scale_to(c.first.mx, c.first.my, cf.run_v, rvx, rvy);
        } else if (c.first.act == A_THROW || c.first.act == A_MELEE) {
            // 出镖/挥砍之后的走向由 plan 决定，用候选自带的横移方向近似
            scale_to(c.first.mx, c.first.my, cf.run_v, rvx, rvy);
            if (!rvx && !rvy && c.plan == 3) scale_to(c.gx - me.x, c.gy - me.y, cf.run_v, rvx, rvy);
        }
        px[0] = me.x;
        py[0] = me.y;
        for (int s = 0; s < THREAT_H; ++s) {
            i64 wx = 0, wy = 0;
            if (c.first.act == A_DASH) {
                if (s >= cf.dash_pre && s < cf.dash_pre + cf.dash_t) {
                    wx = dvx;
                    wy = dvy;
                }
            } else if (s >= lock) {
                wx = rvx;
                wy = rvy;
            }
            i64 ax = std::clamp<i64>(wx - vx, -cf.acc, cf.acc);
            i64 ay = std::clamp<i64>(wy - vy, -cf.acc, cf.acc);
            vx += ax;
            vy += ay;
            px[s + 1] = px[s] + vx;
            py[s + 1] = py[s] + vy;
        }
    }

    bool window_threat(Game& g) const {
        const Config& cf = info().cfg;
        const Player& me = g.p[info().seat];
        for (int k = 0; k < g.n; ++k) {
            if (k == info().seat || info().team[k] == info().team[info().seat]) continue;
            const Player& e = g.p[k];
            if (!e.alive || e.unknown || e.st != S_FREE || g.d[k].st != D_HAND) continue;
            if (ilen(e.x - me.x, e.y - me.y) > cf.range) continue;
            if (wall_between(g.LM(), e.x, e.y, me.x, me.y)) continue;
            return true;
        }
        return false;
    }

    int blind_window_hits(Game& g, const i64* px, const i64* py) const {
        const Config& cf = info().cfg;
        const i64 R = cf.body_r + cf.dart_r;
        int worst = 0;
        for (int k = 0; k < g.n; ++k) {
            if (k == info().seat || info().team[k] == info().team[info().seat]) continue;
            const Player& e = g.p[k];
            if (!e.alive || e.unknown || e.st != S_FREE || g.d[k].st != D_HAND) continue;
            if (ilen(e.x - px[0], e.y - py[0]) > cf.range) continue;
            if (wall_between(g.LM(), e.x, e.y, px[0], py[0])) continue;
            int hits = 0;
            for (int r = 0; r < int(cf.delay); ++r) {
                int obs = int(g.t) - int(cf.delay) + r;  // 他这一步出手时看到的是这一帧的我们
                if (obs < 0 || obs >= HIST) continue;
                const Player& seen = own_history[obs];
                if (!seen.alive || !seen.vis) continue;
                // 他出手时已经站在：接受动作后再走 throw_pre 步
                int shift = r + int(cf.throw_pre);
                i64 ex = e.x + e.vx * shift, ey = e.y + e.vy * shift;
                i64 adx = seen.x - ex, ady = seen.y - ey;
                i64 left = ilen(adx, ady);
                int flight = 0, age = 0;
                while (left > 0 && flight < 18) {
                    left -= std::max(cf.dart_vmin, cf.dart_v - age * cf.dart_dec);
                    ++age;
                    ++flight;
                }
                int lead = int(cf.throw_pre) + flight;
                i64 ax = adx + seen.vx * lead, ay = ady + seen.vy * lead;
                i64 an = ilen(ax, ay);
                if (an < 1) continue;
                if (wall_between(g.LM(), ex, ey, ex + ax, ey + ay)) continue;
                i64 dvx = rdiv(ax * UNIT, an), dvy = rdiv(ay * UNIT, an);
                i64 dx0 = ex, dy0 = ey, remain = cf.range;
                for (int j = 0; j < 14; ++j) {
                    i64 spd = std::max(cf.dart_vmin, cf.dart_v - j * cf.dart_dec);
                    i64 m1 = std::min(spd, remain);
                    remain -= m1;
                    i64 dx1 = dx0 + rdiv(dvx * m1, UNIT);
                    i64 dy1 = dy0 + rdiv(dvy * m1, UNIT);
                    int s0 = r + int(cf.throw_pre) + j;
                    int i0 = std::min(s0, THREAT_H);
                    int i1 = std::min(s0 + 1, THREAT_H);
                    if (seg_near_origin(dx0 - px[i0], dy0 - py[i0], dx1 - px[i1], dy1 - py[i1], R)) {
                        ++hits;
                        break;
                    }
                    dx0 = dx1;
                    dy0 = dy1;
                    if (remain <= 0) break;
                }
            }
            worst = std::max(worst, hits);
        }
        return worst;
    }

'''

old = "    Action decide(const Obs& o) {\n        const int seat = o.seat;\n"
assert src.count(old) == 1, "anchor 4"
src = src.replace(old, THREAT + old)

old = """        i64 spent = 0;
        for (const Candidate& c : cs) {
"""
new = """        const bool threatened = window_threat(g);
        i64 spent = 0;
        for (const Candidate& c : cs) {
"""
assert src.count(old) == 1, "anchor 5"
src = src.replace(old, new)

old = """            i64 score = std::min(world_score(direct, 0), world_score(g, 1));
"""
new = """            i64 score = std::min(world_score(direct, 0), world_score(g, 1));
            if (threatened) {
                i64 projx[THREAT_H + 1], projy[THREAT_H + 1];
                project_self(g, c, projx, projy);
                score -= blind_window_hits(g, projx, projy) * THREAT_W;
            }
"""
assert src.count(old) == 1, "anchor 6"
src = src.replace(old, new)

old = "    static constexpr i64 STEP_BUDGET = 6000;\n"
new = ("    static constexpr i64 STEP_BUDGET = 6000;\n"
       "    // 盲窗里有一条可能命中的出手线就扣这么多分（最多 delay=4 条）。\n"
       "    static constexpr i64 THREAT_W = 2500;\n")
assert src.count(old) == 1, "anchor 7"
src = src.replace(old, new)

(V8 / "x1_blind_window.cpp").write_text(src, encoding="utf-8")
(V8 / "player.cpp").write_text((V8 / "control.cpp").read_text(encoding="utf-8"), encoding="utf-8")
print("ok", len(src.splitlines()))
