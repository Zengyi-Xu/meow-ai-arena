#include "dart.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>
using namespace dart;

struct Bot {
    static constexpr int HIST = 810;
    // 每一步允许花掉的 rollout 步数（确定性预算，不再看 CPU 时间）。
    static constexpr i64 STEP_BUDGET = 6000;
    // 盲窗里有一条可能命中的出手线就扣这么多分（最多 delay=4 条）。
    static constexpr i64 THREAT_W = 2500;
    struct Candidate {
        Action first;
        int target = -1;
        int plan = 0;
        int side = 1;
        int horizon = 0;
        i64 gx = 0, gy = 0;
    };
    std::array<Player, HIST> own_history{};
    std::array<Dart, HIST> dart_history{};
    std::array<Action, HIST> action_history{};
    std::array<int, MAXP> shown_block{};
    std::array<int, MAXP> shot_miss{};
    int shot_target = -1;
    i64 shot_kills = -1;
    i64 safe_x = 0, safe_y = 0;
    mutable int model_lead = 1;
    mutable int rollout_start = -1;
    mutable std::array<Player, 64> rollout_self{};
    std::vector<int> clearance;
    std::vector<int> exits;
    std::vector<i64> strategy_field;
    i64 goal_x = 0, goal_y = 0;
    i64 last_strategy = -100;
    int strategy_mode = 0;

    bool location_ok(const GameInfo& gi, i64 x, i64 y, i64 t) const {
        return standable(gi, x, y, t) && !circle_hits_wall(gi.M(), gi.cfg.body_r, x, y);
    }

    void init(const GameInfo& gi) {
        safe_x = gi.M().width() / 2;
        safe_y = gi.M().height() / 2;
        i64 best = -1;
        for (int y = 0; y < gi.M().ny; ++y) {
            for (int x = 0; x < gi.M().nx; ++x) {
                i64 px = cell_center(x), py = cell_center(y);
                if (!standable(gi, px, py, 0) || circle_hits_wall(gi.M(), gi.cfg.body_r, px, py)) continue;
                i64 fall = cell_fall_step(gi, x, y);
                i64 value = (fall < 0 ? 1000000 : fall) * 100000 -
                            ilen(px - safe_x, py - safe_y);
                if (value > best) {
                    best = value;
                    safe_x = px;
                    safe_y = py;
                }
            }
        }
        goal_x = safe_x;
        goal_y = safe_y;
        int cells = gi.M().nx * gi.M().ny;
        clearance.assign(cells, -1);
        exits.assign(cells, 0);
        for (int y = 0; y < gi.M().ny; ++y) {
            for (int x = 0; x < gi.M().nx; ++x) {
                int id = y * gi.M().nx + x;
                if (!location_ok(gi, cell_center(x), cell_center(y), 0)) continue;
                for (int dy = -1; dy <= 1; ++dy) {
                    for (int dx = -1; dx <= 1; ++dx) {
                        if ((!dx && !dy) || !gi.M().inside(x + dx, y + dy)) continue;
                        if (location_ok(gi, cell_center(x + dx), cell_center(y + dy), 0)) ++exits[id];
                    }
                }
                for (int r = 1; r <= 8; ++r) {
                    bool blocked = false;
                    for (int dy = -r; dy <= r && !blocked; ++dy) {
                        for (int dx = -r; dx <= r; ++dx) {
                            if (std::max(std::abs(dx), std::abs(dy)) != r) continue;
                            int xx = x + dx, yy = y + dy;
                            if (!gi.M().inside(xx, yy) ||
                                !location_ok(gi, cell_center(xx), cell_center(yy), 0)) {
                                blocked = true;
                                break;
                            }
                        }
                    }
                    if (blocked) {
                        clearance[id] = (r - 1) * CELL;
                        break;
                    }
                }
                if (clearance[id] < 0) clearance[id] = 8 * CELL;
            }
        }
    }

    int nearest_enemy(Game& g, int from) const {
        int result = -1;
        i64 best = 0;
        for (int k = 0; k < g.n; ++k) {
            if (k == from || (from != k && info().team[from] == info().team[k]) || !g.p[k].alive || g.p[k].unknown) continue;
            i64 d = ilen(g.p[k].x - g.p[from].x, g.p[k].y - g.p[from].y);
            i64 score = -d;
            if (g.n > 2) {
                if (g.d[k].st != D_HAND) score += 1600;
                if (g.p[k].st != S_FREE) score += 800;
                for (int r = 0; r < g.n; ++r) {
                    if (r == from || r == k || !g.p[r].alive || g.p[r].unknown ||
                        info().team[r] == info().team[k]) continue;
                    i64 other = ilen(g.p[r].x - g.p[k].x, g.p[r].y - g.p[k].y);
                    if (other + 400 < d) {
                        score -= 800;
                        break;
                    }
                }
            }
            if (result < 0 || score > best) {
                result = k;
                best = score;
            }
        }
        return result;
    }

    static void direction(i64 x, i64 y, Action& a) {
        if (!scale_to(x, y, UNIT, a.mx, a.my)) a.mx = a.my = 0;
    }

    void predict_player(Game& g, int k, int steps, i64& x, i64& y) const {
        const Player& p = g.p[k];
        x = p.x;
        y = p.y;
        if (p.st == S_DASH) {
            int moving = std::clamp<int>(int(p.timer) - int(info().cfg.dash_post), 0, int(info().cfg.dash_t));
            int used = std::min(steps, moving);
            x += rdiv(p.ax * info().cfg.dash_v, UNIT) * used;
            y += rdiv(p.ay * info().cfg.dash_v, UNIT) * used;
            return;
        }
        if (p.st == S_KICKED || p.st == S_STUN) {
            i64 vx = p.vx, vy = p.vy;
            for (int i = 0; i < std::min<int>(steps, p.timer); ++i) {
                move_body(g.LM(), info().cfg.body_r, x, y, vx, vy);
                vx = rdiv(vx * info().cfg.kick_keep, 1000);
                vy = rdiv(vy * info().cfg.kick_keep, 1000);
            }
            return;
        }
        if (p.st == S_SLASH || p.st == S_SLASHED || p.st == S_KICK || p.st == S_RECALL) return;
        x += p.vx * steps;
        y += p.vy * steps;
    }

    Action continuation(Game& g, int k, bool attacks) const {
        Action a;
        const Player& p = g.p[k];
        if (!p.alive || p.unknown) return a;
        if (attacks && p.st == S_FREE) {
            for (int q = 0; q < g.n; ++q) {
                if (q == k || info().team[q] == info().team[k] || !dart_flying(g.d[q].st)) continue;
                const Dart& d = g.d[q];
                if (d.st == D_OUT && d.age < info().cfg.delay + 1) continue;
                i64 step = dart_step_len(info().cfg, d);
                i64 dx = d.vx, dy = d.vy;
                if (d.st == D_OUT) {
                    i64 travel = std::min<i64>(step, d.left);
                    dx = rdiv(dx * travel, UNIT);
                    dy = rdiv(dy * travel, UNIT);
                } else {
                    if (!scale_to(g.p[q].x - d.x, g.p[q].y - d.y, step, dx, dy)) continue;
                }
                i64 rx = p.x - d.x, ry = p.y - d.y;
                i64 dist = ilen(rx, ry);
                i64 speed = std::max<i64>(1, ilen(dx, dy));
                if (rx * dx + ry * dy <= 0 || dist > 3100) continue;
                i64 cross = std::abs(rx * dy - ry * dx) / speed;
                if (cross < 1400) {
                    i64 px = -dy, py = dx;
                    if (p.vx * px + p.vy * py < 0) {
                        px = -px;
                        py = -py;
                    }
                    direction(px, py, a);
                    return a;
                }
            }
        }
        if (g.d[k].st == D_GROUND) {
            direction(g.d[k].x - p.x, g.d[k].y - p.y, a);
            return a;
        }
        int target = nearest_enemy(g, k);
        if (target < 0) return a;
        const Player& q = g.p[target];
        i64 dx = q.x - p.x, dy = q.y - p.y;
        i64 dist = std::max<i64>(1, ilen(dx, dy));
        if (attacks && p.st == S_FREE && g.d[k].st == D_HAND && dist < 1350 &&
            !wall_between(g.LM(), p.x, p.y, q.x, q.y)) {
            a.act = A_MELEE;
            a.ax = dx + q.vx * 2;
            a.ay = dy + q.vy * 2;
            return a;
        }
        if (attacks && p.st == S_FREE && g.d[k].st == D_HAND && dist > 1700 && dist < 5300 &&
            !wall_between(g.LM(), p.x, p.y, q.x, q.y)) {
            const Player* seen = &q;
            int past = int(g.t) - int(info().cfg.delay);
            if (target == info().seat && past >= rollout_start && rollout_start >= 0 &&
                past - rollout_start < int(rollout_self.size())) {
                seen = &rollout_self[past - rollout_start];
            } else if (target == info().seat && past >= 0 && past < HIST) {
                seen = &own_history[past];
            }
            i64 adx = seen->x - p.x, ady = seen->y - p.y;
            i64 left = std::max<i64>(1, ilen(adx, ady));
            int flight = 0, age = 0;
            while (left > 0 && flight < 18) {
                left -= std::max(info().cfg.dart_vmin, info().cfg.dart_v - age * info().cfg.dart_dec);
                ++age;
                ++flight;
            }
            int lead = int(info().cfg.throw_pre) + flight;
            a.act = A_THROW;
            a.ax = adx + seen->vx * lead * model_lead;
            a.ay = ady + seen->vy * lead * model_lead;
        }
        i64 vx = p.vx, vy = p.vy;
        auto safe = [&](i64 mx, i64 my) {
            for (int s = 1; s <= 3; ++s) {
                if (!standable(info(), p.x + mx * s, p.y + my * s, g.t + s)) return false;
            }
            return true;
        };
        if ((vx || vy) && safe(vx, vy)) {
            direction(vx, vy, a);
            return a;
        }
        static const i64 rotation[4][4] = {
            {707, -707, 707, 707}, {707, 707, -707, 707},
            {0, -1000, 1000, 0}, {0, 1000, -1000, 0}
        };
        for (const auto& r : rotation) {
            i64 mx = rdiv(vx * r[0] + vy * r[1], 1000);
            i64 my = rdiv(vx * r[2] + vy * r[3], 1000);
            if ((mx || my) && safe(mx, my)) {
                direction(mx, my, a);
                return a;
            }
        }
        return a;
    }

    Game align(const Obs& o, int lead, bool attacks) {
        model_lead = lead;
        Game g(info(), o);
        int delay = int(info().cfg.delay);
        if (o.t < delay || delay == 0) return g;
        int old = int(o.t) - delay;
        g.t = old;
        g.p[o.seat] = own_history[old];
        g.d[o.seat] = dart_history[old];
        g.p[o.seat].team = info().team[o.seat];
        for (int t = old; t < o.t; ++t) {
            Action acts[MAXP];
            acts[o.seat] = action_history[t];
            for (int k = 0; k < o.n; ++k) {
                if (k == o.seat || !g.p[k].alive || g.p[k].unknown) continue;
                acts[k] = continuation(g, k, attacks);
            }
            g.over = false;
            g.step(acts);
        }
        g.t = o.t;
        g.p[o.seat] = o.me();
        g.d[o.seat] = o.my_dart();
        g.p[o.seat].team = info().team[o.seat];
        g.p[o.seat].px = g.p[o.seat].x;
        g.p[o.seat].py = g.p[o.seat].y;
        g.p[o.seat].unknown = 0;
        g.over = false;
        return g;
    }

    void update_strategy(Game& g, const Obs& o) {
        if (o.t - last_strategy < 6 && location_ok(info(), goal_x, goal_y, o.t + 6)) return;
        last_strategy = o.t;
        const Player& me = g.p[o.seat];
        int target = nearest_enemy(g, o.seat);
        i64 fall = cell_fall_step(info(), cell_index(me.x), cell_index(me.y));
        bool escape = fall >= 0 && fall - o.t < 70;
        bool recover = g.d[o.seat].st == D_GROUND;
        bool press = target >= 0 && g.d[o.seat].st == D_HAND && o.d[target].st != D_HAND;
        strategy_mode = escape ? 0 : recover ? 1 : press ? 2 : target >= 0 ? 3 : 4;
        std::vector<int> route = grid_dist(info(), cell_index(me.x), cell_index(me.y), o.t + 6);
        strategy_field.assign(info().M().nx * info().M().ny, -(1LL << 60));
        i64 best = -(1LL << 60);
        i64 bx = goal_x, by = goal_y;
        for (int y = 0; y < info().M().ny; ++y) {
            for (int x = 0; x < info().M().nx; ++x) {
                int id = y * info().M().nx + x;
                i64 px = cell_center(x), py = cell_center(y);
                if (route[id] < 0 || !location_ok(info(), px, py, o.t + 12)) continue;
                i64 cell_fall = cell_fall_step(info(), x, y);
                i64 remaining = cell_fall < 0 ? 1000000 : cell_fall - o.t;
                i64 value = clearance[id] / 4 + exits[id] * 100 - route[id] * 6;
                value += std::min<i64>(240, remaining) * (escape ? 15 : 3);
                if (escape && cell_fall < 0) value += 4000;
                for (int k = 0; k < g.n; ++k) {
                    if (k == o.seat || info().team[k] == info().team[o.seat] ||
                        !g.p[k].alive || g.p[k].unknown) continue;
                    i64 dx = g.p[k].x - px, dy = g.p[k].y - py;
                    i64 dist = ilen(dx, dy);
                    if (o.d[k].st == D_HAND && dist < 6500 &&
                        !wall_between(g.LM(), px, py, g.p[k].x, g.p[k].y)) {
                        value -= (6500 - dist) / 3;
                        if (dist < 3000) value -= (3000 - dist) / 2;
                    }
                    if (dart_flying(g.d[k].st) && g.d[k].st != D_OUT) {
                        i64 vx = g.p[k].x - g.d[k].x, vy = g.p[k].y - g.d[k].y;
                        i64 wx = px - g.d[k].x, wy = py - g.d[k].y;
                        i64 len2 = vx * vx + vy * vy;
                        i64 proj = len2 ? std::clamp<i64>((wx * vx + wy * vy) * 1000 / len2, 0, 1000) : 0;
                        i64 clear = ilen(wx - vx * proj / 1000, wy - vy * proj / 1000);
                        if (clear < 1000) value -= (1000 - clear) * 2;
                    }
                }
                if (!escape && !recover && target >= 0) {
                    i64 dist = ilen(g.p[target].x - px, g.p[target].y - py);
                    i64 ideal = press ? (g.n > 2 ? 3400 : 2500) : (g.n > 2 ? 4800 : 4700);
                    if (g.n > 2 && o.t < 60) ideal += 800;
                    value -= std::abs(dist - ideal) / 4;
                }
                if (recover) value -= ilen(g.d[o.seat].x - px, g.d[o.seat].y - py) / 2;
                if (ilen(px - goal_x, py - goal_y) < CELL) value += 400;
                strategy_field[id] = value;
                if (value > best) {
                    best = value;
                    bx = px;
                    by = py;
                }
            }
        }
        goal_x = bx;
        goal_y = by;
    }

    i64 position_value(Game& g, const Candidate& c) const {
        const Player& me = g.p[info().seat];
        i64 value = 0;
        int target = nearest_enemy(g, info().seat);
        bool my_armed = g.d[info().seat].st == D_HAND;
        if (target >= 0) {
            bool their_armed = g.d[target].st == D_HAND;
            if (my_armed) {
                i64 d = ilen(g.p[target].x - me.x, g.p[target].y - me.y);
                i64 ideal = g.n == 2 ? 4600 : (their_armed ? 4300 : 3400) + (g.t < 60 ? 800 : 0);
                value -= std::abs(d - ideal);
                if (!wall_between(g.LM(), me.x, me.y, g.p[target].x, g.p[target].y)) value += 250;
            }
            if (my_armed != their_armed) value += my_armed ? 2200 : -2200;
            if (!my_armed && !their_armed && g.d[target].st == D_GROUND) {
                i64 mine = ilen(g.d[info().seat].x - me.x, g.d[info().seat].y - me.y);
                i64 theirs = ilen(g.d[target].x - g.p[target].x, g.d[target].y - g.p[target].y);
                value += std::clamp<i64>(theirs - mine, -2000, 2000);
            }
        }
        if (g.n > 2) {
            for (int k = 0; k < g.n; ++k) {
                if (k == info().seat || info().team[k] == info().team[info().seat] ||
                    !g.p[k].alive || g.p[k].unknown || g.d[k].st != D_HAND || k == target) continue;
                i64 d = ilen(g.p[k].x - me.x, g.p[k].y - me.y);
                if (d < 5600 && !wall_between(g.LM(), me.x, me.y, g.p[k].x, g.p[k].y))
                    value -= (5600 - d) / 2;
            }
        }
        if (g.d[info().seat].st == D_GROUND || g.d[info().seat].st == D_RISE) {
            value -= 3 * ilen(g.d[info().seat].x - me.x, g.d[info().seat].y - me.y);
        }
        if (c.plan == 3) value -= 2 * ilen(c.gx - me.x, c.gy - me.y);
        if (standable(info(), me.x, me.y, g.t)) {
            i64 fall = cell_fall_step(info(), cell_index(me.x), cell_index(me.y));
            value += fall < 0 ? 500 : std::min<i64>(80, fall - g.t) * 15;
            int cx = cell_index(me.x), cy = cell_index(me.y);
            if (info().M().inside(cx, cy)) {
                int id = cy * info().M().nx + cx;
                if (g.n > 2) value += strategy_field[id];
                value += clearance[id] / 8 + exits[id] * 40;
            }
            if (fall >= 0 && fall - g.t < 50) value -= (50 - (fall - g.t)) * 50;
            if (cell_of_point(info().cfg, info().M(), me.x, me.y, g.t) == C_GRASS) value += 100;
        }
        return value;
    }

    i64 coverage_value(const Game& initial, const Candidate& c) const {
        const int seat = info().seat;
        const int target = c.target;
        if (target < 0 || !initial.p[target].alive) return 0;
        bool committed = initial.p[target].st != S_FREE;
        int reactions = committed ? 1 : 6;
        int hits = 0, fast = 0, blocks = 0;
        for (int reaction = 0; reaction < reactions; ++reaction) {
            Game g = initial;
            i64 old_kills = g.p[seat].kills;
            i64 old_blocks = g.p[target].n_block;
            for (int s = 0; s < 16 && g.p[seat].alive && g.p[target].alive; ++s) {
                Action acts[MAXP];
                for (int k = 0; k < g.n; ++k) {
                    if (k != seat && k != target) acts[k] = continuation(g, k, false);
                }
                if (s == 0) {
                    acts[seat] = c.first;
                } else {
                    direction(-(g.p[target].y - g.p[seat].y) * c.side,
                              (g.p[target].x - g.p[seat].x) * c.side, acts[seat]);
                }
                const Player& p = g.p[target];
                if (p.st == S_FREE) {
                    Action& a = acts[target];
                    i64 dx = p.x - g.p[seat].x, dy = p.y - g.p[seat].y;
                    if (reaction == 0) {
                        a = continuation(g, target, true);
                    } else if (reaction == 2 || reaction == 3) {
                        direction(-dy * (reaction == 2 ? 1 : -1), dx * (reaction == 2 ? 1 : -1), a);
                    } else if (reaction == 4) {
                        direction(dx, dy, a);
                        if (s == 0 && p.cd == 0) {
                            a.act = A_DASH;
                            a.ax = dx;
                            a.ay = dy;
                        }
                    } else if (reaction == 5) {
                        Obs observed = g.observe(target);
                        const Dart& seen = observed.d[seat];
                        direction(-dy, dx, a);
                        if (dart_flying(seen.st) && ilen(seen.x - p.x, seen.y - p.y) < 2800) {
                            a.act = A_MELEE;
                            a.ax = seen.x + seen.vx * info().cfg.delay - p.x;
                            a.ay = seen.y + seen.vy * info().cfg.delay - p.y;
                        }
                    }
                }
                g.over = false;
                g.step(acts);
                if (g.p[seat].alive && !g.p[target].alive && g.p[target].cause == K_DART &&
                    g.p[target].killer == seat && g.p[seat].kills > old_kills) {
                    ++hits;
                    if (s <= 4) ++fast;
                    break;
                }
            }
            blocks += int(g.p[target].n_block - old_blocks);
        }
        i64 value = hits * 1600 / reactions + fast * 600 / reactions;
        if (hits == reactions) value += 500;
        if (committed && hits) value += 500;
        if (!committed && hits == 0) value -= 700 + std::min(300, blocks * 100);
        return value;
    }

    i64 evaluate(const Game& initial, const Candidate& c, int horizon, bool attacks, int style, int lead) const {
        if (c.horizon > 0) horizon = c.horizon;
        model_lead = lead;
        Game g = initial;
        rollout_start = int(initial.t);
        const int seat = info().seat;
        i64 old_kills = g.p[seat].kills;
        int survived = 0;
        i64 closest = 32000;
        for (int s = 0; s < horizon; ++s) {
            if (!g.p[seat].alive) break;
            Action acts[MAXP];
            for (int k = 0; k < g.n; ++k) {
                if (k == seat) continue;
                if (style == 0) {
                    bool may_attack = attacks || (c.first.act == A_DASH && !dart_flying(g.d[k].st));
                    acts[k] = continuation(g, k, may_attack);
                } else if (style == 1) {
                    acts[k].mx = rdiv(g.p[k].vx * UNIT, std::max<i64>(1, info().cfg.run_v));
                    acts[k].my = rdiv(g.p[k].vy * UNIT, std::max<i64>(1, info().cfg.run_v));
                }
            }
            if (s == 0) {
                acts[seat] = c.first;
            } else {
                Action& a = acts[seat];
                const Player& me = g.p[seat];
                if (c.plan == 1 && c.target >= 0 && g.p[c.target].alive) {
                    direction(-(g.p[c.target].y - me.y) * c.side, (g.p[c.target].x - me.x) * c.side, a);
                } else if (c.plan == 3) {
                    direction(c.gx - me.x, c.gy - me.y, a);
                } else {
                    a.mx = c.first.mx;
                    a.my = c.first.my;
                }
                int target = c.target >= 0 ? c.target : nearest_enemy(g, seat);
                if (target >= 0 && g.p[target].alive) {
                    i64 dx = g.p[target].x - me.x, dy = g.p[target].y - me.y;
                    i64 d = ilen(dx, dy);
                    bool can_dash_melee = me.st == S_DASH && g.dash_moving(me);
                    if ((me.st == S_FREE || can_dash_melee) && d < 1420 &&
                        (c.plan == 2 || g.d[seat].st != D_HAND)) {
                        a.act = A_MELEE;
                        a.ax = dx + g.p[target].vx * 2;
                        a.ay = dy + g.p[target].vy * 2;
                    }
                }
            }
            if (s >= 0 && s < int(rollout_self.size())) rollout_self[s] = g.p[seat];
            g.over = false;
            g.step(acts);
            ++survived;
            if (g.d[seat].st == D_OUT || g.d[seat].st == D_BACK || g.d[seat].st == D_CALL) {
                for (int k = 0; k < g.n; ++k) {
                    if (k == seat || info().team[k] == info().team[seat] || !g.p[k].alive) continue;
                    closest = std::min(closest, ilen(g.d[seat].x - g.p[k].x, g.d[seat].y - g.p[k].y));
                }
            }
            if (!g.p[seat].alive) break;
        }
        i64 score = 0;
        score += (g.p[seat].kills - old_kills) * 60000;
        int enemy_dead = 0, mate_dead = 0;
        for (int k = 0; k < g.n; ++k) {
            if (k == seat || g.p[k].alive) continue;
            if (info().team[seat] == info().team[k]) ++mate_dead;
            else ++enemy_dead;
        }
        score += enemy_dead * 1500 - mate_dead * 50000;
        score += g.p[seat].alive ? 70000 : -110000 - (horizon - survived) * 2500;
        score += survived * 20;
        if (g.d[seat].st == D_HAND) score += 4500;
        else if (g.d[seat].st == D_BACK || g.d[seat].st == D_CALL) score += 700;
        score += std::max<i64>(0, 2400 - closest);
        if (c.first.act == A_THROW) score += 1000;
        if (c.first.act == A_DASH) score -= 80;
        score += position_value(g, c);
        return score;
    }

    void add_move_candidates(std::vector<Candidate>& cs) const {
        static const i64 dirs[17][2] = {
            {0,0},{1000,0},{924,383},{707,707},{383,924},{0,1000},{-383,924},
            {-707,707},{-924,383},{-1000,0},{-924,-383},{-707,-707},{-383,-924},
            {0,-1000},{383,-924},{707,-707},{924,-383}
        };
        for (auto& d : dirs) {
            Candidate c;
            c.first.mx = d[0];
            c.first.my = d[1];
            cs.push_back(c);
        }
    }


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

    Action decide(const Obs& o) {
        const int seat = o.seat;
        if (o.t > 0 && o.t < HIST) {
            const Dart& previous = dart_history[o.t - 1];
            bool was_flying = previous.st == D_OUT || previous.st == D_BACK || previous.st == D_CALL;
            bool now_flying = o.my_dart().st == D_OUT || o.my_dart().st == D_BACK || o.my_dart().st == D_CALL;
            if (was_flying && !now_flying && shot_target >= 0) {
                if (o.me().kills == shot_kills) ++shot_miss[shot_target];
                shot_target = -1;
            }
            if (was_flying && o.my_dart().st == D_GROUND) {
                for (int k = 0; k < o.n; ++k) {
                    if (k == seat || info().team[k] == info().team[seat] || !o.p[k].alive || !o.p[k].vis) continue;
                    if (ilen(o.p[k].x - o.my_dart().x, o.p[k].y - o.my_dart().y) < 1900) shown_block[k] = 1;
                }
            }
        }
        if (o.t >= 0 && o.t < HIST) {
            own_history[o.t] = o.me();
            dart_history[o.t] = o.my_dart();
        }
        Action idle;
        if (!o.me().alive) return idle;
        Game direct = align(o, 0, true);
        Game g = align(o, 1, true);
        std::vector<Candidate> cs;
        cs.reserve(48);
        const Player& me = g.p[seat];
        const Dart& md = g.d[seat];
        int target = nearest_enemy(g, seat);
        update_strategy(g, o);
        bool free = me.st == S_FREE;
        bool dash_melee = me.st == S_DASH && g.dash_moving(me);
        if ((free || dash_melee) && md.st == D_HAND) {
            Game next = g;
            Action acts[MAXP];
            for (int k = 0; k < o.n; ++k) if (k != seat) acts[k] = continuation(next, k, false);
            next.over = false;
            next.step(acts);
            for (int k = 0; k < o.n; ++k) {
                if (k == seat || info().team[k] == info().team[seat] || !g.p[k].alive) continue;
                if (g.d[k].st != D_OUT && g.d[k].st != D_BACK && g.d[k].st != D_CALL) continue;
                i64 next_dist = ilen(next.d[k].x - me.x, next.d[k].y - me.y);
                if (next_dist > info().cfg.slash_reach || next_dist < 600) continue;
                Candidate block;
                block.first.act = A_MELEE;
                block.first.ax = next.d[k].x - me.x;
                block.first.ay = next.d[k].y - me.y;
                block.target = k;
                cs.push_back(block);
            }
        }

        std::vector<int> targets;
        if (free || dash_melee) {
            for (int k = 0; k < o.n; ++k) {
                if (k != seat && info().team[k] != info().team[seat] && g.p[k].alive && !g.p[k].unknown) {
                    targets.push_back(k);
                }
            }
            std::sort(targets.begin(), targets.end(), [&](int a, int b) {
                return ilen(g.p[a].x - me.x, g.p[a].y - me.y) < ilen(g.p[b].x - me.x, g.p[b].y - me.y);
            });
            if (targets.size() > 3) targets.resize(3);
        }
        for (int attack_target : targets) {
            i64 dx = g.p[attack_target].x - me.x, dy = g.p[attack_target].y - me.y;
            i64 dist = ilen(dx, dy);
            if (dist < 1600 && !wall_between(g.LM(), me.x, me.y, g.p[attack_target].x, g.p[attack_target].y)) {
                Candidate c;
                c.first.act = A_MELEE;
                c.first.ax = dx + g.p[attack_target].vx * 2;
                c.first.ay = dy + g.p[attack_target].vy * 2;
                c.target = attack_target;
                c.plan = 2;
                cs.push_back(c);
            }
            int difficulty = shown_block[attack_target] + shot_miss[attack_target];
            i64 throw_range = (difficulty >= 2 && o.n > 2) ? 2500 : (difficulty ? 4500 : 5200);
            if (o.n > 2) throw_range = std::min<i64>(throw_range, 4200);
            if (free && md.st == D_HAND && dist < throw_range &&
                !wall_between(g.LM(), me.x, me.y, g.p[attack_target].x, g.p[attack_target].y)) {
                i64 left = dist;
                int flight = int(info().cfg.throw_pre), age = 0;
                while (left > 0 && flight < 20) {
                    left -= std::max(info().cfg.dart_vmin, info().cfg.dart_v - age * info().cfg.dart_dec);
                    ++age;
                    ++flight;
                }
                std::array<int, 4> leads = {std::max(0, flight - 2), flight, flight + 2, 0};
                for (int li = 0; li < int(leads.size()); ++li) {
                    int lead = leads[li];
                    int side = (li & 1) ? 1 : -1;
                    i64 tx, ty;
                    predict_player(g, attack_target, lead, tx, ty);
                    Candidate c;
                    c.first.act = A_THROW;
                    c.first.ax = tx - me.x;
                    c.first.ay = ty - me.y;
                    c.first.mx = -(dy / 4) * side;
                    c.first.my = (dx / 4) * side;
                    c.target = attack_target;
                    c.plan = 1;
                    c.side = side;
                    c.horizon = o.n == 2 ? 22 : 12;
                    cs.push_back(c);
                }
            }
            if (free && me.cd == 0 && dist > 1300 && dist < 4800) {
                Candidate c;
                c.first.act = A_DASH;
                c.first.ax = dx + g.p[attack_target].vx * 4;
                c.first.ay = dy + g.p[attack_target].vy * 4;
                c.target = attack_target;
                c.plan = 2;
                cs.push_back(c);
            }
        }
        if (free && md.st == D_GROUND) {
            Candidate recall;
            recall.first.act = A_RECALL;
            recall.plan = 3;
            recall.gx = me.x;
            recall.gy = me.y;
            i64 enemy_dist = target < 0 ? 1000000 : ilen(g.p[target].x - me.x, g.p[target].y - me.y);
            if (target < 0 || enemy_dist > 6000 ||
                (enemy_dist > 3500 && wall_between(g.LM(), me.x, me.y, g.p[target].x, g.p[target].y))) {
                cs.push_back(recall);
            }
            Candidate pickup;
            i64 wx, wy;
            if (path_next(info(), me.x, me.y, md.x, md.y, o.t, wx, wy)) {
                direction(wx - me.x, wy - me.y, pickup.first);
            } else {
                direction(md.x - me.x, md.y - me.y, pickup.first);
            }
            pickup.plan = 3;
            pickup.gx = md.x;
            pickup.gy = md.y;
            cs.push_back(pickup);
            if (me.cd == 0 && ilen(md.x - me.x, md.y - me.y) > 1700) {
                Candidate dash = pickup;
                dash.first.act = A_DASH;
                dash.first.ax = md.x - me.x;
                dash.first.ay = md.y - me.y;
                cs.push_back(dash);
            }
        }
        {
            Candidate strategic;
            i64 wx, wy;
            if (path_next(info(), me.x, me.y, goal_x, goal_y, o.t + 6, wx, wy)) {
                direction(wx - me.x, wy - me.y, strategic.first);
            } else {
                direction(goal_x - me.x, goal_y - me.y, strategic.first);
            }
            strategic.plan = 3;
            strategic.gx = goal_x;
            strategic.gy = goal_y;
            cs.push_back(strategic);
        }
        if (o.t > info().cfg.cstart() - 45) {
            Candidate safe;
            i64 wx, wy;
            if (path_next(info(), me.x, me.y, safe_x, safe_y, o.t + 20, wx, wy)) {
                direction(wx - me.x, wy - me.y, safe.first);
            } else {
                direction(safe_x - me.x, safe_y - me.y, safe.first);
            }
            safe.plan = 3;
            safe.gx = safe_x;
            safe.gy = safe_y;
            cs.push_back(safe);
        }
        add_move_candidates(cs);
        i64 best_score = -(1LL << 60);
        Candidate best = cs.back();
        int horizon = o.n == 2 ? 18 : 12;
        bool incoming = false;
        for (int k = 0; k < o.n; ++k) {
            if (k == seat || info().team[k] == info().team[seat] || !g.p[k].alive) continue;
            if ((g.d[k].st == D_OUT || g.d[k].st == D_BACK || g.d[k].st == D_CALL) &&
                ilen(g.d[k].x - me.x, g.d[k].y - me.y) < 4800) {
                incoming = true;
            }
        }
        const bool threatened = window_threat(g);
        i64 spent = 0;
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
            auto world_score = [&](const Game& world, int lead) {
                i64 value = evaluate(world, c, horizon, !incoming, 0, lead);
                if (incoming) {
                    value = std::min(value, evaluate(world, c, horizon, false, 1, lead));
                    value = std::min(value, evaluate(world, c, horizon, false, 2, lead));
                }
                return value;
            };
            i64 score = std::min(world_score(direct, 0), world_score(g, 1));
            if (threatened) {
                i64 projx[THREAT_H + 1], projy[THREAT_H + 1];
                project_self(g, c, projx, projy);
                score -= blind_window_hits(g, projx, projy) * THREAT_W;
            }
            if (o.n == 2 && c.first.act == A_THROW) score += coverage_value(g, c);
            if (score > best_score) {
                best_score = score;
                best = c;
            }
        }
        Action result = best.first;
        if (result.act == A_THROW && free && md.st == D_HAND && best.target >= 0) {
            shot_target = best.target;
            shot_kills = o.me().kills;
        }
        if (o.t >= 0 && o.t < HIST) action_history[o.t] = result;
        return result;
    }
};
DART_MAIN(Bot)
