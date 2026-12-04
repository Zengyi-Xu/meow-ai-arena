#include "dart.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>
using namespace dart;

enum class TacticPhase { NONE, RETURN_TETHER, PICKUP_INTERCEPT, BAIT };
struct TacticalState {
    TacticPhase phase = TacticPhase::NONE;
    int target = -1;
    i64 started = -100;
};

struct Bot {
    static constexpr int HIST = 810;
    // 每一步允许花掉的 rollout 步数（确定性预算，不再看 CPU 时间）。
    static constexpr i64 STEP_BUDGET = 6000;
    struct Candidate {
        Action first;
        int target = -1;
        int plan = 0;
        int side = 1;
        int horizon = 0;
        i64 gx = 0, gy = 0;
        int shot_kind = 0;
        int trap_delay = 0;
        bool trap_dash = false;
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
    int tactic_target = -1;
    i64 tactic_started = -100;
    i64 tactic_hx = 0, tactic_hy = 0;
    bool tactic_kicked = false;
    TacticalState tactical;
    Action held_move;
    i64 hold_until = -100;
    bool bait_dashed = false;
    int chase_target = -1;
    i64 chase_started = -100;
    bool chase_dashed = false;
    bool chase_attacked = false;
    bool dash_recovery_seen = false;
    bool reaction_map_ok = true;

    int active_tactic_plan() const {
        if (tactical.phase == TacticPhase::RETURN_TETHER) return 6;
        if (tactical.phase == TacticPhase::PICKUP_INTERCEPT) return -2;
        if (tactical.phase == TacticPhase::BAIT) return 7;
        return 0;
    }

    int tether_target() const {
        return tactical.phase == TacticPhase::RETURN_TETHER ? tactical.target : -1;
    }

    int intercept_target() const {
        return tactical.phase == TacticPhase::PICKUP_INTERCEPT ? tactical.target : -1;
    }

    int bait_target() const {
        return tactical.phase == TacticPhase::BAIT ? tactical.target : -1;
    }

    void clear_tactic() {
        tactical = TacticalState{};
    }

    void activate_tactic(TacticPhase phase, int target, i64 started) {
        if (tactical.phase == TacticPhase::NONE) tactical = {phase, target, started};
    }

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
        int wall_count = std::count(gi.M().c.begin(), gi.M().c.end(), C_WALL);
        reaction_map_ok = wall_count * 10 < cells;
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

    bool hazard_near(i64 x, i64 y, i64 t) const {
        int cx = cell_index(x), cy = cell_index(y);
        for (int dy = -6; dy <= 6; ++dy) {
            for (int dx = -6; dx <= 6; ++dx) {
                i64 px = cell_center(cx + dx), py = cell_center(cy + dy);
                if (ilen(px - x, py - y) <= 3000 &&
                    cell_of_point(info().cfg, info().M(), px, py, t + 16) == C_PIT) return true;
            }
        }
        return false;
    }

    void update_strategy(Game& g, const Obs& o) {
        if (o.t - last_strategy < 6 && location_ok(info(), goal_x, goal_y, o.t + 6)) return;
        last_strategy = o.t;
        const Player& me = g.p[o.seat];
        int target = nearest_enemy(g, o.seat);
        i64 fall = cell_fall_step(info(), cell_index(me.x), cell_index(me.y));
        bool escape = fall >= 0 && fall - o.t < 70;
        bool recover = g.d[o.seat].st == D_GROUND;
        bool terrain_press = target >= 0 && g.n == 2 && g.d[o.seat].st != D_HAND &&
                             hazard_near(g.p[target].x, g.p[target].y, o.t);
        bool weapon_race = target >= 0 && g.n == 2 && g.d[o.seat].st == D_GROUND &&
                           o.d[target].st == D_GROUND && (me.cd == 0 || me.st == S_DASH) &&
                           ilen(g.p[target].x - me.x, g.p[target].y - me.y) < 5000;
        bool press = target >= 0 && g.d[o.seat].st == D_HAND && o.d[target].st != D_HAND;
        strategy_mode = escape ? 0 : terrain_press ? 2 : weapon_race ? 2 : recover ? 1 : press ? 2 : target >= 0 ? 3 : 4;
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
        bool committed = initial.p[target].st != S_FREE && initial.p[target].st != S_THROWN;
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
                        if (p.cd == 0) {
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

    bool select_hazard(Game& g, int target, i64& hx, i64& hy) const {
        const Player& me = g.p[info().seat];
        const Player& q = g.p[target];
        int cx = cell_index(q.x), cy = cell_index(q.y);
        i64 best = 1LL << 60;
        bool found = false;
        for (int dy = -6; dy <= 6; ++dy) {
            for (int dx = -6; dx <= 6; ++dx) {
                i64 px = cell_center(cx + dx), py = cell_center(cy + dy);
                if (cell_of_point(info().cfg, info().M(), px, py, g.t + 16) != C_PIT) continue;
                i64 vx = px - q.x, vy = py - q.y;
                i64 len = ilen(vx, vy);
                if (len < 400 || len > 3000) continue;
                i64 gx = q.x - rdiv(vx * 1000, len);
                i64 gy = q.y - rdiv(vy * 1000, len);
                if (!location_ok(info(), gx, gy, g.t + 4) ||
                    wall_between(g.LM(), gx, gy, q.x, q.y)) continue;
                i64 approach = ilen(gx - me.x, gy - me.y);
                if (approach > 2200) continue;
                i64 cost = approach + len / 4;
                if (cost < best) {
                    best = cost;
                    hx = px;
                    hy = py;
                    found = true;
                }
            }
        }
        return found;
    }

    Action terrain_kick_action(Game& g, int target, i64 hx, i64 hy, bool already_kicked) const {
        Action a;
        const int seat = info().seat;
        const Player& me = g.p[seat];
        if (target < 0 || !g.p[target].alive) {
            direction(goal_x - me.x, goal_y - me.y, a);
            return a;
        }
        if (already_kicked || me.st == S_KICK || me.st == S_KICKED || g.p[target].st == S_STUN) return a;
        if (g.d[seat].st == D_HAND) {
            direction(goal_x - me.x, goal_y - me.y, a);
            return a;
        }
        const Player& q = g.p[target];
        i64 vx = hx - q.x, vy = hy - q.y;
        i64 len = ilen(vx, vy);
        if (len == 0) return a;
        i64 gx = q.x - rdiv(vx * 1000, len);
        i64 gy = q.y - rdiv(vy * 1000, len);
        bool free = me.st == S_FREE;
        bool dash_melee = me.st == S_DASH && g.dash_moving(me);
        bool protected_target = q.st == S_STUN || (q.st == S_FREE && q.timer > 0);
        i64 tx, ty;
        predict_player(g, target, info().cfg.kick_pre, tx, ty);
        if ((free || dash_melee) && !protected_target && ilen(tx - me.x, ty - me.y) <= info().cfg.kick_reach &&
            ilen(gx - me.x, gy - me.y) <= CELL &&
            !wall_between(g.LM(), me.x, me.y, q.x, q.y)) {
            a.act = A_MELEE;
            a.ax = tx - me.x;
            a.ay = ty - me.y;
        } else {
            direction(gx - me.x, gy - me.y, a);
        }
        return a;
    }

    Action pickup_reaction(Game& g, int k, int delay, bool dash, int s) const {
        Action a;
        const Player& p = g.p[k];
        const Dart& d = g.d[k];
        if (d.st != D_GROUND) return continuation(g, k, false);
        if (s < delay) {
            direction(p.vx, p.vy, a);
            return a;
        }
        if (dash && p.st == S_FREE && p.cd == 0 && ilen(d.x - p.x, d.y - p.y) > 1600) {
            a.act = A_DASH;
            a.ax = d.x - p.x;
            a.ay = d.y - p.y;
            return a;
        }
        direction(d.x - p.x, d.y - p.y, a);
        return a;
    }

    bool pickup_trial(Game g, const Candidate& c) const {
        const int seat = info().seat;
        for (int s = 0; s < 18 && g.p[seat].alive && g.p[c.target].alive; ++s) {
            Action acts[MAXP];
            for (int k = 0; k < g.n; ++k) if (k != seat) acts[k] = continuation(g, k, false);
            acts[c.target] = pickup_reaction(g, c.target, c.trap_delay, c.trap_dash, s);
            if (s == 0) {
                acts[seat] = c.first;
            } else {
                i64 dx = g.p[c.target].x - g.p[seat].x, dy = g.p[c.target].y - g.p[seat].y;
                direction(-dy * c.side, dx * c.side, acts[seat]);
            }
            g.over = false;
            g.step(acts);
            if (!g.p[c.target].alive && g.p[c.target].cause == K_DART && g.p[c.target].killer == seat) return true;
        }
        return false;
    }

    bool return_tether_needs_move(Game& g, int target) const {
        const int seat = info().seat;
        if (target < 0 || !g.p[target].alive || (g.d[seat].st != D_BACK && g.d[seat].st != D_CALL)) return false;
        const Player& me = g.p[seat];
        const Player& q = g.p[target];
        const Dart& d = g.d[seat];
        i64 dx = q.x - d.x, dy = q.y - d.y;
        i64 mx = me.x - d.x, my = me.y - d.y;
        return dx * mx + dy * my <= 0 || std::abs(dx * my - dy * mx) > 650 * std::max<i64>(1, ilen(mx, my));
    }

    Action return_tether_action(Game& g, int target) const {
        Action a;
        const int seat = info().seat;
        const Player& me = g.p[seat];
        if (target < 0 || !g.p[target].alive || me.st != S_FREE) return a;
        const Dart& d = g.d[seat];
        if (d.st != D_BACK && d.st != D_CALL) return a;
        const Player& q = g.p[target];
        i64 dx = q.x - d.x, dy = q.y - d.y;
        i64 mx = me.x - d.x, my = me.y - d.y;
        if (dx * mx + dy * my > 0 && std::abs(dx * my - dy * mx) <= 650 * std::max<i64>(1, ilen(mx, my))) return a;
        i64 len = std::max<i64>(1, ilen(dx, dy));
        i64 gx = q.x + rdiv(dx * 900, len), gy = q.y + rdiv(dy * 900, len);
        i64 wx, wy;
        if (path_next(info(), me.x, me.y, gx, gy, g.t + 8, wx, wy)) {
            direction(wx - me.x, wy - me.y, a);
        } else {
            direction(gx - me.x, gy - me.y, a);
        }
        return a;
    }

    bool return_tether_works(Game g, int target) const {
        const int seat = info().seat;
        for (int s = 0; s < 18 && g.p[seat].alive && g.p[target].alive; ++s) {
            Action acts[MAXP];
            acts[seat] = return_tether_action(g, target);
            for (int k = 0; k < g.n; ++k) if (k != seat) acts[k] = continuation(g, k, false);
            g.over = false;
            g.step(acts);
            if (!g.p[target].alive && g.p[target].cause == K_DART && g.p[target].killer == seat) return true;
        }
        return false;
    }

    Action bait_action(Game& g, int target) const {
        Action a;
        const int seat = info().seat;
        const Player& me = g.p[seat];
        const Player& q = g.p[target];
        i64 dx = q.x - me.x, dy = q.y - me.y;
        i64 dist = ilen(dx, dy);
        if ((me.st == S_FREE || (me.st == S_DASH && g.dash_moving(me))) &&
            q.st == S_SLASHED && dist <= info().cfg.slash_reach) {
            a.act = A_MELEE;
            a.ax = dx;
            a.ay = dy;
            return a;
        }
        if (me.st != S_FREE) return a;
        if (q.st == S_SLASHED) {
            direction(dx, dy, a);
            return a;
        }
        if (q.st == S_SLASH) {
            direction(-dy, dx, a);
            return a;
        }
        if (q.st == S_DASH && g.d[seat].st == D_HAND && dist > 1600) {
            a.act = A_THROW;
            a.ax = dx;
            a.ay = dy;
            return a;
        }
        if (!bait_dashed && me.cd == 0 && dist < 3400) {
            i64 px = -dy, py = dx;
            if (!location_ok(info(), me.x + px * 2, me.y + py * 2, g.t + 8)) { px = -px; py = -py; }
            if (location_ok(info(), me.x + px * 2, me.y + py * 2, g.t + 8)) {
                a.act = A_DASH;
                a.ax = px;
                a.ay = py;
            }
            return a;
        }
        if (dist > 3200) direction(dx, dy, a);
        else direction(-dy, dx, a);
        return a;
    }

    Action bait_enemy_action(Game& g, int target) const {
        Action a;
        const int seat = info().seat;
        const Player& p = g.p[target];
        if ((p.st == S_FREE || (p.st == S_DASH && g.dash_moving(p))) && g.d[target].st == D_HAND) {
            i64 dx = g.p[seat].x - p.x, dy = g.p[seat].y - p.y;
            i64 dist = ilen(dx, dy);
            if (dist <= info().cfg.slash_reach) {
                a.act = A_MELEE;
                a.ax = dx;
                a.ay = dy;
            } else if (p.st == S_FREE && p.cd == 0 && dist < 4500) {
                a.act = A_DASH;
                a.ax = dx;
                a.ay = dy;
            } else if (p.st == S_FREE) {
                direction(dx, dy, a);
            }
        }
        return a;
    }

    bool bait_works(Game g, int target) const {
        const int seat = info().seat;
        for (int s = 0; s < 22 && g.p[seat].alive && g.p[target].alive; ++s) {
            Action acts[MAXP];
            acts[seat] = bait_action(g, target);
            for (int k = 0; k < g.n; ++k) if (k != seat) acts[k] = continuation(g, k, false);
            acts[target] = bait_enemy_action(g, target);
            g.over = false;
            g.step(acts);
            if (!g.p[target].alive && (g.p[target].cause == K_SLASH || g.p[target].cause == K_DART) &&
                g.p[target].killer == seat && g.p[seat].alive) return true;
        }
        return false;
    }

    Action clash_chase_action(Game& g, int target, bool already_attacked) const {
        Action a;
        const int seat = info().seat;
        const Player& me = g.p[seat];
        if (target < 0 || !g.p[target].alive) {
            direction(goal_x - me.x, goal_y - me.y, a);
            return a;
        }
        if (already_attacked || me.st == S_SLASH || me.st == S_SLASHED) return a;
        const Player& q = g.p[target];
        i64 dx = q.x - me.x, dy = q.y - me.y;
        bool free = me.st == S_FREE;
        bool dash_melee = me.st == S_DASH && g.dash_moving(me);
        i64 tx, ty;
        predict_player(g, target, info().cfg.slash_pre, tx, ty);
        if ((free || dash_melee) && g.d[seat].st == D_HAND && ilen(dx, dy) <= info().cfg.slash_reach &&
            !wall_between(g.LM(), me.x, me.y, q.x, q.y)) {
            a.act = A_MELEE;
            a.ax = tx - me.x;
            a.ay = ty - me.y;
            return a;
        }
        if (free && me.cd == 0) {
            i64 dist = ilen(dx, dy);
            if (dist > 1300 && dist < 4800) {
                a.act = A_DASH;
                a.ax = dx + q.vx * 4;
                a.ay = dy + q.vy * 4;
                return a;
            }
        }
        direction(dx + q.vx * 2, dy + q.vy * 2, a);
        return a;
    }

    i64 evaluate(const Game& initial, const Candidate& c, int horizon, bool attacks, int style, int lead) const {
        if (c.horizon > 0) horizon = c.horizon;
        model_lead = lead;
        Game g = initial;
        rollout_start = int(initial.t);
        const int seat = info().seat;
        i64 old_kills = g.p[seat].kills;
        bool pin_kicked = c.target >= 0 && (initial.p[c.target].st == S_STUN ||
                          initial.p[seat].st == S_KICK || initial.p[seat].st == S_KICKED);
        bool race_attacked = c.plan == 5 && (initial.p[seat].st == S_SLASH || initial.p[seat].st == S_SLASHED);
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
                if (c.plan == 7) {
                    a = bait_action(g, c.target);
                } else if (c.plan == 6) {
                    a = return_tether_action(g, c.target);
                } else if (c.plan == 5) {
                    a = clash_chase_action(g, c.target, race_attacked);
                } else if (c.plan == 4) {
                    a = terrain_kick_action(g, c.target, c.gx, c.gy, pin_kicked);
                } else if (c.plan == 1 && c.target >= 0 && g.p[c.target].alive) {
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
                    if (c.plan != 4 && c.plan != 5 && (me.st == S_FREE || can_dash_melee) && d < 1420 &&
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
            if (c.plan == 4) {
                pin_kicked = pin_kicked || g.p[seat].st == S_KICK || g.p[seat].st == S_KICKED ||
                             (c.target >= 0 && g.p[c.target].st == S_STUN);
            }
            if (c.plan == 5) {
                race_attacked = race_attacked || g.p[seat].st == S_SLASH || g.p[seat].st == S_SLASHED;
            }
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
        for (int k = 0; k < o.n; ++k) {
            if (k == seat || info().team[k] == info().team[seat] || !o.p[k].vis || o.p[k].st != S_DASH) continue;
            if (o.d[k].st == D_GROUND || o.my_dart().st == D_GROUND) dash_recovery_seen = true;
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
        bool incoming = false;
        bool tactic_danger = false;
        for (int k = 0; k < o.n; ++k) {
            if (k == seat || info().team[k] == info().team[seat] || !g.p[k].alive) continue;
            const Dart& d = g.d[k];
            if (d.st != D_OUT && d.st != D_BACK && d.st != D_CALL) continue;
            i64 rx = me.x - d.x, ry = me.y - d.y;
            i64 dist = ilen(rx, ry);
            if (dist < 4800) incoming = true;
            i64 vx = d.st == D_OUT ? d.vx : g.p[k].x - d.x;
            i64 vy = d.st == D_OUT ? d.vy : g.p[k].y - d.y;
            i64 speed = ilen(vx, vy);
            if (speed > 0 && dist < 4800 && rx * vx + ry * vy > 0 &&
                std::abs(rx * vy - ry * vx) / speed < 1400) tactic_danger = true;
        }
        i64 tether_fall = cell_fall_step(info(), cell_index(me.x), cell_index(me.y));
        if (tactic_danger || (tether_fall >= 0 && tether_fall - o.t < 40) ||
            (tether_target() >= 0 && ((md.st != D_BACK && md.st != D_CALL) || !g.p[tether_target()].alive ||
                                    g.p[tether_target()].st != S_STUN || o.t - tactical.started >= 18))) {
            clear_tactic();
        }
        if (tether_target() < 0 && (me.st == S_KICK || me.st == S_KICKED) && (md.st == D_BACK || md.st == D_CALL)) {
            for (int k = 0; k < o.n; ++k) {
                if (k == seat || info().team[k] == info().team[seat] || !g.p[k].alive || g.p[k].st != S_STUN) continue;
                activate_tactic(TacticPhase::RETURN_TETHER, k, o.t);
                break;
            }
        }
        if (free && md.st == D_HAND) {
            for (int k = 0; k < o.n; ++k) {
                if (k == seat || info().team[k] == info().team[seat] || !g.p[k].alive || g.p[k].unknown ||
                    g.d[k].st != D_GROUND || o.d[k].st != D_GROUND ||
                    ilen(g.p[k].x - me.x, g.p[k].y - me.y) > 6500 ||
                    ilen(o.d[k].x - o.p[k].x, o.d[k].y - o.p[k].y) > (o.n > 2 ? 3000 : 6500)) continue;
                for (int delay = 0; delay <= 6; delay += 3) for (int dash = 0; dash <= 1; ++dash) {
                    Game prediction = g;
                    for (int s = 1; s <= info().cfg.throw_pre + 9; ++s) {
                        Action acts[MAXP];
                        acts[k] = pickup_reaction(prediction, k, delay, dash, s - 1);
                        prediction.over = false;
                        prediction.step(acts);
                        if (s < info().cfg.throw_pre + 1 || !prediction.p[k].alive) continue;
                        const Player& q = prediction.p[k];
                        i64 dist = ilen(q.x - me.x, q.y - me.y);
                        int flight = int(std::max<i64>(1, (dist - 720 + 899) / 900));
                        if (s != info().cfg.throw_pre + flight && s != info().cfg.throw_pre + 9) continue;
                        if (wall_between(g.LM(), me.x, me.y, q.x, q.y)) break;
                        Candidate trap;
                        trap.first.act = A_THROW;
                        trap.first.ax = q.x - me.x;
                        trap.first.ay = q.y - me.y;
                        trap.target = k;
                        trap.plan = 1;
                        trap.side = (s & 1) ? 1 : -1;
                        trap.horizon = 22;
                        trap.shot_kind = 2;
                        trap.trap_delay = delay;
                        trap.trap_dash = dash;
                        cs.push_back(trap);
                        break;
                    }
                }
            }
        }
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
            i64 closing = -(dx * g.p[attack_target].vx + dy * g.p[attack_target].vy) / std::max<i64>(1, dist);
            i64 melee_range = info().cfg.slash_reach + (closing > 0 ? 2 * info().cfg.run_v : 0);
            if ((dist < 1600 || (closing > 0 && dist < melee_range)) &&
                !wall_between(g.LM(), me.x, me.y, g.p[attack_target].x, g.p[attack_target].y)) {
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
                if (o.n == 2 && reaction_map_ok &&
                    (g.p[attack_target].st == S_FREE || g.p[attack_target].st == S_THROWN)) {
                    for (int ri = 0; ri < 3; ++ri) {
                        if (ri == 0 && (g.p[attack_target].cd > flight ||
                                        (g.p[attack_target].st == S_THROWN && g.p[attack_target].timer > flight))) continue;
                        i64 tx, ty;
                        if (ri == 0) {
                            i64 offset = std::clamp<i64>((flight - info().cfg.dash_pre) * info().cfg.dash_v,
                                                         0, info().cfg.dash_t * info().cfg.dash_v);
                            tx = g.p[attack_target].x + rdiv((me.x - g.p[attack_target].x) * offset, std::max<i64>(1, dist));
                            ty = g.p[attack_target].y + rdiv((me.y - g.p[attack_target].y) * offset, std::max<i64>(1, dist));
                        } else {
                            i64 offset = flight * info().cfg.run_v;
                            int sign = ri == 1 ? -1 : 1;
                            tx = g.p[attack_target].x - sign * rdiv(dy * offset, std::max<i64>(1, dist));
                            ty = g.p[attack_target].y + sign * rdiv(dx * offset, std::max<i64>(1, dist));
                        }
                        Candidate c;
                        c.first.act = A_THROW;
                        c.first.ax = tx - me.x;
                        c.first.ay = ty - me.y;
                        c.first.mx = -(dy / 4) * (ri == 1 ? -1 : 1);
                        c.first.my = (dx / 4) * (ri == 1 ? -1 : 1);
                        c.target = attack_target;
                        c.plan = 1;
                        c.side = ri == 1 ? -1 : 1;
                        c.shot_kind = 1;
                        c.horizon = 22;
                        cs.push_back(c);
                    }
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
        auto tactic_valid = [&](int k, bool starting) {
            if (o.n != 2 || strategy_mode != 2 || k < 0 || (!starting && tactic_kicked && tactic_danger) ||
                (!starting && o.t - tactic_started >= 24)) return false;
            if (!g.p[k].alive || g.p[k].unknown) return false;
            if (starting && !(free || dash_melee) && !tactic_kicked) return false;
            if (md.st == D_HAND && (starting || !tactic_kicked)) return false;
            i64 dist = ilen(g.p[k].x - me.x, g.p[k].y - me.y);
            if (dist >= (starting ? 3600 : 4800) ||
                wall_between(g.LM(), me.x, me.y, g.p[k].x, g.p[k].y)) return false;
            if (starting) {
                i64 hx, hy;
                if (!select_hazard(g, k, hx, hy)) return false;
                tactic_hx = hx;
                tactic_hy = hy;
            }
            return cell_of_point(info().cfg, info().M(), tactic_hx, tactic_hy, o.t + 16) == C_PIT &&
                   ilen(tactic_hx - g.p[k].x, tactic_hy - g.p[k].y) <= 3600;
        };
        if (!tactic_valid(tactic_target, false)) tactic_target = -1;
        if (tactic_target < 0 && tactic_valid(target, true)) {
            tactic_target = target;
            tactic_started = o.t;
            tactic_kicked = false;
        }
        if (tactic_target >= 0) {
            tactic_kicked = tactic_kicked || me.st == S_KICK || me.st == S_KICKED ||
                            g.p[tactic_target].st == S_STUN;
            Candidate c;
            c.first = terrain_kick_action(g, tactic_target, tactic_hx, tactic_hy, tactic_kicked);
            c.target = tactic_target;
            c.plan = 4;
            c.gx = tactic_hx;
            c.gy = tactic_hy;
            c.horizon = int(std::clamp<i64>(24 - (o.t - tactic_started), 14, 24));
            cs.push_back(c);
        }
        auto race_valid = [&](int k, bool starting) {
            if (o.n != 2 || strategy_mode != 2 || k < 0 || chase_attacked || (!starting && o.t - chase_started >= 24)) return false;
            if (!g.p[k].alive || g.p[k].unknown) return false;
            if (starting) {
                if (tactic_target >= 0 || !(free || dash_melee) || (free && me.cd != 0)) return false;
                if (md.st != D_GROUND || g.d[k].st != D_GROUND) return false;
                if (ilen(g.p[k].x - me.x, g.p[k].y - me.y) >= 5000 ||
                    wall_between(g.LM(), me.x, me.y, g.p[k].x, g.p[k].y)) return false;
            } else if (chase_dashed && tactic_danger) {
                return false;
            }
            return true;
        };
        if (!race_valid(chase_target, false)) chase_target = -1;
        if (chase_target < 0 && race_valid(target, true)) {
            chase_target = target;
            chase_started = o.t;
            chase_dashed = me.st == S_DASH;
            chase_attacked = false;
        }
        if (chase_target >= 0) {
            chase_attacked = chase_attacked || me.st == S_SLASH || me.st == S_SLASHED;
            Candidate c;
            c.first = clash_chase_action(g, chase_target, chase_attacked);
            c.target = chase_target;
            c.plan = 5;
            c.horizon = int(std::clamp<i64>(24 - (o.t - chase_started), 14, 24));
            cs.push_back(c);
        }
        if (bait_target() >= 0 && (o.t - tactical.started > 22 || md.st != D_HAND || !g.p[bait_target()].alive ||
                                  o.d[bait_target()].st != D_HAND || (tether_fall >= 0 && tether_fall - o.t < 60))) {
            clear_tactic();
        }
        if (bait_target() < 0 && o.n == 2 && free && me.cd == 0 && md.st == D_HAND) {
            for (int k = 0; k < o.n; ++k) {
                if (k == seat || !g.p[k].alive || g.p[k].unknown || g.p[k].st != S_FREE || o.d[k].st != D_HAND) continue;
                i64 dist = ilen(g.p[k].x - me.x, g.p[k].y - me.y);
                if (dist < 1800 || dist > 4000 || wall_between(g.LM(), me.x, me.y, g.p[k].x, g.p[k].y)) continue;
                int cx = cell_index(me.x), cy = cell_index(me.y);
                if (!info().M().inside(cx, cy) || exits[cy * info().M().nx + cx] < 6) continue;
                activate_tactic(TacticPhase::BAIT, k, o.t);
                bait_dashed = false;
                break;
            }
        }
        Game bait_pressure = g;
        if (bait_target() >= 0) bait_pressure.d[bait_target()].st = D_HAND;
        bool bait_offer = bait_target() >= 0 && bait_works(bait_pressure, bait_target());
        if (bait_offer) {
            Candidate bait;
            bait.first = bait_action(g, bait_target());
            bait.target = bait_target();
            bait.plan = 7;
            bait.horizon = 22;
            cs.push_back(bait);
        }
        bool tether_adjust = return_tether_needs_move(g, tether_target());
        bool tether_offer = tether_target() >= 0 && tether_adjust && return_tether_works(g, tether_target());
        if (tether_offer) {
            Candidate tether;
            tether.first = return_tether_action(g, tether_target());
            tether.target = tether_target();
            tether.plan = 6;
            tether.horizon = int(std::clamp<i64>(18 - (o.t - tactical.started), 8, 18));
            cs.push_back(tether);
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
        bool enemy_dash_visible = false;
        for (int k = 0; k < o.n; ++k) {
            if (k != seat && o.p[k].vis && o.p[k].st == S_DASH &&
                ilen(g.p[k].x - me.x, g.p[k].y - me.y) < 5000) enemy_dash_visible = true;
        }
        add_move_candidates(cs);
        if (o.n > 2) for (Candidate& c : cs) {
            if (c.horizon == 0 && c.first.act != A_NONE && c.first.act != A_MELEE &&
                !(enemy_dash_visible && c.first.act == A_DASH)) c.horizon = 24;
        }
        if (free && o.t < hold_until && (held_move.mx || held_move.my)) {
            Candidate held;
            held.first = held_move;
            held.plan = 8;
            cs.push_back(held);
        }
        i64 best_score = -(1LL << 60);
        Candidate best = cs.back();
        i64 plain_best_score = -(1LL << 60);
        i64 plain_throw_score = -(1LL << 60);
        Candidate plain_best = best;
        int horizon = o.n == 2 ? 14 : 12;
        i64 own_fall = cell_fall_step(info(), cell_index(me.x), cell_index(me.y));
        i64 spent = 0;
        bool tactic_reviewed = false;
        bool race_reviewed = false;
        bool tether_reviewed = false;
        bool bait_reviewed = false;
        i64 held_score = -(1LL << 60);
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
            if (c.plan == 4) tactic_reviewed = true;
            if (c.plan == 5) race_reviewed = true;
            if (c.plan == 6) tether_reviewed = true;
            if (c.plan == 7) bait_reviewed = true;
            if (c.shot_kind == 2) score = pickup_trial(g, c) ? 100000 : -100000;
            else if (o.n == 2 && c.first.act == A_THROW) score += coverage_value(g, c);
            if (c.shot_kind == 0) {
                if (score > plain_best_score) {
                    plain_best_score = score;
                    plain_best = c;
                }
                if (c.first.act == A_THROW) plain_throw_score = std::max(plain_throw_score, score);
            }
            if (c.plan == 8) held_score = score;
            if (score > best_score) {
                best_score = score;
                best = c;
            }
        }
        if (tactic_target >= 0 && tactic_kicked && tactic_reviewed) {
            for (const Candidate& c : cs) if (c.plan == 4) {
                best = c;
                break;
            }
        }
        if (chase_target >= 0 && chase_dashed && !chase_attacked && race_reviewed) {
            for (const Candidate& c : cs) if (c.plan == 5) {
                best = c;
                break;
            }
        }
        if (active_tactic_plan() == 6 && tether_offer && tether_reviewed) {
            for (const Candidate& c : cs) if (c.plan == 6) {
                best = c;
                break;
            }
        }
        if (active_tactic_plan() == 7 && bait_offer && bait_reviewed && best.first.act != A_THROW) {
            for (const Candidate& c : cs) if (c.plan == 7) {
                best = c;
                break;
            }
        } else if (active_tactic_plan() == 7) {
            clear_tactic();
        }
        if (best.shot_kind == 1 && plain_throw_score < plain_best_score) best = plain_best;
        Action result = best.first;
        if (best.plan == 7 && result.act == A_DASH) bait_dashed = true;
        if (tactic_target >= 0 && result.act == A_MELEE && md.st != D_HAND) tactic_kicked = true;
        if (chase_target >= 0 && best.plan == 5) {
            if (result.act == A_DASH) chase_dashed = true;
            if (result.act == A_MELEE) chase_attacked = true;
        }
        if (result.act == A_THROW && free && md.st == D_HAND && best.target >= 0) {
            shot_target = best.target;
            shot_kills = o.me().kills;
        }
        if (incoming || tactic_danger) clear_tactic();
        if (intercept_target() >= 0 && (o.t - tactical.started > 14 || md.st != D_HAND || !g.p[intercept_target()].alive)) {
            clear_tactic();
        }
        if (intercept_target() >= 0) {
            const Player& q = g.p[intercept_target()];
            const Dart& d = g.d[intercept_target()];
            if (g.d[intercept_target()].st == D_HAND ||
                (d.st == D_GROUND && ilen(d.x - q.x, d.y - q.y) > 3000)) clear_tactic();
        }
        if (intercept_target() < 0 && o.n == 2 && md.st == D_HAND && me.st != S_DASH) {
            for (int k = 0; k < o.n; ++k) {
                if (k == seat || g.d[k].st != D_GROUND || !g.p[k].alive || g.p[k].unknown ||
                    g.d[k].st == D_RISE || g.d[k].st == D_CALL) continue;
                i64 dx = g.p[k].x - me.x, dy = g.p[k].y - me.y;
                i64 dist = ilen(dx, dy);
                i64 gx = g.d[k].x - g.p[k].x, gy = g.d[k].y - g.p[k].y;
                if (ilen(gx, gy) > 3000) continue;
                if (dist < 1300 || dist > 5200 || wall_between(g.LM(), me.x, me.y, g.p[k].x, g.p[k].y)) continue;
                activate_tactic(TacticPhase::PICKUP_INTERCEPT, k, o.t);
                break;
            }
        }
        if (active_tactic_plan() == -2) {
            int k = intercept_target();
            const Player& q = g.p[k];
            i64 dx = q.x - me.x, dy = q.y - me.y;
            i64 dist = ilen(dx, dy);
            bool recovery = o.p[k].st == S_DASH && o.p[k].timer > info().cfg.delay &&
                            o.p[k].timer - info().cfg.delay <= 3;
            if ((free || dash_melee) && dist <= info().cfg.slash_reach &&
                (recovery || g.d[k].st == D_GROUND)) {
                result.act = A_MELEE;
                result.ax = dx;
                result.ay = dy;
            } else if (free && recovery && dist < 3200) {
                if (me.cd == 0) {
                    result.act = A_DASH;
                    result.ax = dx + q.vx * 2;
                    result.ay = dy + q.vy * 2;
                } else {
                    direction(dx, dy, result);
                }
            } else if (free) {
                result.act = A_NONE;
                result.mx = result.my = 0;
            }
        }
        if (o.n == 2 && free && me.cd == 0 && md.st == D_HAND && me.vx == 0 && me.vy == 0 && result.act == A_DASH &&
            target >= 0 && g.p[target].st == S_FREE && o.d[target].st == D_HAND) {
            i64 dist = ilen(g.p[target].x - me.x, g.p[target].y - me.y);
            if (dist >= 2400 && dist <= 5200 && !wall_between(g.LM(), me.x, me.y, g.p[target].x, g.p[target].y)) {
                result.act = A_THROW;
                result.ax = g.p[target].x - me.x + g.p[target].vx * 2;
                result.ay = g.p[target].y - me.y + g.p[target].vy * 2;
            }
        }
        if (free && md.st == D_GROUND && result.act == A_NONE && ilen(md.x - me.x, md.y - me.y) <= 900) {
            direction(md.x - me.x, md.y - me.y, result);
        }
        if (free) {
            for (int k = 0; k < o.n; ++k) {
                if (k == seat || info().team[k] == info().team[seat] || !g.p[k].alive) continue;
                const Dart& d = g.d[k];
                if (d.st != D_BACK && d.st != D_CALL) continue;
                i64 rx = me.x - d.x, ry = me.y - d.y;
                i64 vx = g.p[k].x - d.x, vy = g.p[k].y - d.y;
                i64 dist = ilen(rx, ry), speed = ilen(vx, vy);
                if (dist > 1900 || speed == 0 || rx * vx + ry * vy <= 0) continue;
                if (std::abs(rx * vy - ry * vx) >= 1200 * speed) continue;
                i64 px = -vy, py = vx;
                if ((g.p[k].x - me.x) * px + (g.p[k].y - me.y) * py > 0) { px = -px; py = -py; }
                direction(px, py, result);
                break;
            }
        }
        bool can_hold = free && result.act == A_NONE && !incoming && !tactic_danger && !enemy_dash_visible &&
                        tactic_target < 0 && chase_target < 0 && tether_target() < 0 && intercept_target() < 0 && bait_target() < 0 &&
                        target >= 0 && g.d[target].st == D_HAND && ilen(g.p[target].x - me.x, g.p[target].y - me.y) < 7500 &&
                        (own_fall < 0 || own_fall - o.t >= 70);
        bool oscillating = o.t >= 2 && action_history[o.t - 1].act == A_NONE && action_history[o.t - 2].act == A_NONE &&
                           action_history[o.t - 1].mx * action_history[o.t - 2].mx +
                           action_history[o.t - 1].my * action_history[o.t - 2].my < 0;
        if (can_hold && oscillating && o.t < hold_until && best_score - held_score < 1000 &&
            result.mx * held_move.mx + result.my * held_move.my < 0) {
            result.mx = held_move.mx;
            result.my = held_move.my;
        }
        if (can_hold && o.t >= hold_until && (result.mx || result.my)) {
            held_move = result;
            hold_until = o.t + 6;
        }
        if (!can_hold) hold_until = -100;
        if (o.n == 2 && free && md.st == D_HAND && target >= 0 &&
            g.p[target].st == S_DASH && g.p[target].timer <= 1 &&
            ilen(g.p[target].x - me.x, g.p[target].y - me.y) <= 5200 &&
            !wall_between(g.LM(), me.x, me.y, g.p[target].x, g.p[target].y)) {
            result = Action();
            result.act = A_THROW;
            result.ax = g.p[target].x - me.x;
            result.ay = g.p[target].y - me.y;
        }
        if (own_fall >= 0 && own_fall - o.t < 40) {
            i64 wx, wy;
            if (path_next(info(), me.x, me.y, safe_x, safe_y, o.t + 6, wx, wy)) {
                direction(wx - me.x, wy - me.y, result);
            } else {
                direction(safe_x - me.x, safe_y - me.y, result);
            }
            result.act = A_NONE;
        }
        if (o.t >= 0 && o.t < HIST) action_history[o.t] = result;
        return result;
    }
};
DART_MAIN(Bot)
