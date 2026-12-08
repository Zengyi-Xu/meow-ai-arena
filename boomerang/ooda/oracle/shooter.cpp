// shooter.cpp — 专用"射击训练场"：我是原地不动、不死的射手，只扔镖；对手是真 Astra。
// 目的：把"打中 Astra"这件事从走位/生存里剥出来，单独研究他的躲镖习惯。
//
// 用法：
//   shooter <map> <seed> <throws> <mode> [out.txt]
//   mode 0 = 瞄他观察里的当前位置
//   mode 1 = 按速度直线外推到"镖到达时"
//   mode 2 = 逐镖暴力试角度（oracle 上界），并把每次的最佳角度写盘
//
//  immortality：双方死亡/终局都当场复活，位置复位；镖落地就放回手里，保证能连续扔。
#include "dart.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <memory>
#include <queue>
#include <set>
#include <string>
#include <utility>
#include <vector>

#define DART_NO_MAIN
namespace astra {
#include "../../bots/gpt-6.2-astra/player.cpp"
}

using dart::Action;
using dart::Config;
using dart::Dart;
using dart::Game;
using dart::GameInfo;
using dart::Player;
using dart::u64;
using dart::i64;

static std::shared_ptr<const dart::Map> load_map(const std::string& path) {
    std::ifstream f(path);
    if (!f) { std::fprintf(stderr, "打不开地图 %s\n", path.c_str()); std::exit(2); }
    std::string s((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    auto m = std::make_shared<dart::Map>();
    const std::string err = dart::parse_map(s, *m);
    if (!err.empty()) { std::fprintf(stderr, "地图错误: %s\n", err.c_str()); std::exit(2); }
    return m;
}

struct World {
    Game g;
    astra::Bot op;
    GameInfo i0, i1;
    i64 sx = 0, sy = 0;  // 我的固定位置

    World() = default;
    World(const World& o) { copy_from(o); }
    World& operator=(const World& o) { if (this != &o) copy_from(o); return *this; }
    void copy_from(const World& o) {
        g = o.g;
        if (g.hist) g.hist = std::make_shared<std::vector<Game::Snap>>(*o.g.hist);
        op = o.op;
        i0 = o.i0;
        i1 = o.i1;
        sx = o.sx; sy = o.sy;
        op.gi = &i1;
        op.c = &i1.cfg;
        op.obs = nullptr;
    }
    void revive() {
        g.over = false;
        g.winner = -2;
        for (int k = 0; k < 2; ++k) {
            if (!g.p[k].alive) {
                g.p[k].alive = 1;
                g.p[k].st = dart::S_FREE;
                g.p[k].timer = 0;
                g.p[k].vx = g.p[k].vy = 0;
            }
        }
        g.p[0].x = g.p[0].px = sx;
        g.p[0].y = g.p[0].py = sy;
        // 镖回到手里，保证可以连续扔
        if (!dart::dart_flying(g.d[0].st) && g.d[0].st != dart::D_RISE) {
            g.d[0].st = dart::D_HAND;
            g.d[0].x = g.p[0].x;
            g.d[0].y = g.p[0].y;
            g.d[0].vx = g.d[0].vy = 0;
            g.d[0].left = 0;
            g.d[0].age = 0;
        }
    }
};

static void init_world(World& w, const Config& cfg, std::shared_ptr<const dart::Map> map, u64 seed) {
    w.g = Game(cfg, map, false, seed);
    for (int k = 0; k < 2; ++k) {
        GameInfo& gi = k == 0 ? w.i0 : w.i1;
        gi.cfg = cfg;
        gi.map = map;
        gi.n = 2;
        gi.seat = k;
        for (int j = 0; j < 2; ++j) {
            gi.team[j] = w.g.p[j].team;
            gi.spx[j] = w.g.spx[j];
            gi.spy[j] = w.g.spy[j];
        }
    }
    {
        const char* off = std::getenv("SHOOT_OFFSET");
        const i64 d = off ? std::atoll(off) : 0;
        if (d > 0) {
            w.g.p[0].x = w.g.p[0].px = w.g.p[1].x - d;
            w.g.p[0].y = w.g.p[0].py = w.g.p[1].y;
            w.g.d[0].x = w.g.p[0].x;
            w.g.d[0].y = w.g.p[0].y;
        }
    }
    w.sx = w.g.p[0].x;
    w.sy = w.g.p[0].y;
    dart::current_info() = &w.i1;
    w.op.init(w.i1);
    w.op.gi = &w.i1;
    w.op.c = &w.i1.cfg;
    w.op.obs = nullptr;
}

// 一步：我按给的 aim 决定扔/站，Astra 正常决策
static bool step_world(World& w, i64 ax, i64 ay, bool do_throw) {
    Action acts[dart::MAXP];
    acts[0] = Action();
    if (do_throw && w.g.p[0].st == dart::S_FREE && w.g.d[0].st == dart::D_HAND) {
        acts[0].act = dart::A_THROW;
        acts[0].ax = ax;
        acts[0].ay = ay;
    }
    dart::current_info() = &w.i1;
    acts[1] = w.op.decide(w.g.observe(1));
    if (std::getenv("SHOOT_DBG")) {
        std::fprintf(stderr, "t=%lld me(%lld,%lld)st%lld dart%lld foe(%lld,%lld)st%lld alive%lld act%lld ax%lld ay%lld\n",
                     (long long)w.g.t, (long long)w.g.p[0].x, (long long)w.g.p[0].y,
                     (long long)w.g.p[0].st, (long long)w.g.d[0].st,
                     (long long)w.g.p[1].x, (long long)w.g.p[1].y, (long long)w.g.p[1].st,
                     (long long)w.g.p[1].alive, (long long)acts[0].act, (long long)acts[0].ax, (long long)acts[0].ay);
    }
    w.g.step(acts);
    const bool foe_dead = !w.g.p[1].alive;
    w.revive();
    return foe_dead;
}

static void run_rollout(World& w, i64 ax, i64 ay, int max_steps, bool& hit) {
    hit = false;
    const i64 t0 = w.g.t;
    bool thrown = false, was_flying = false;
    for (int i = 0; i < max_steps && w.g.t - t0 < max_steps; ++i) {
        const bool can = w.g.p[0].st == dart::S_FREE && w.g.d[0].st == dart::D_HAND;
        const bool dead = (!thrown && can) ? step_world(w, ax, ay, true) : step_world(w, 0, 0, false);
        if (!thrown && can) thrown = true;
        if (dead) { hit = true; break; }
        if (dart::dart_flying(w.g.d[0].st)) was_flying = true;
        else if (was_flying) break;
    }
}

int main(int argc, char** argv) {
    if (argc < 5) {
        std::fprintf(stderr, "用法: shooter <map> <seed> <throws> <mode> [out]\n");
        return 1;
    }
    auto map = load_map(argv[1]);
    const u64 seed = std::strtoull(argv[2], nullptr, 10);
    const int nthrow = std::atoi(argv[3]);
    const int mode = std::atoi(argv[4]);
    const i64 maxd = argc > 6 ? std::atoll(argv[6]) : 7200;
    FILE* out = argc > 5 ? std::fopen(argv[5], "w") : nullptr;
    Config cfg;
    World w;
    init_world(w, cfg, map, seed);

    int thrown = 0, hits = 0;
    long long st_count[10] = {0};
    std::vector<double> errs;
    while (thrown < nthrow && w.g.t < 8000) {
        if (!(w.g.p[0].st == dart::S_FREE && w.g.d[0].st == dart::D_HAND)) {
            step_world(w, 0, 0, false);
            continue;
        }
        const dart::Obs o = w.g.observe(0);
        ++st_count[int(o.p[1].st) % 10];
        const Player& M = o.p[0];
        const Player& F = o.p[1];
        const i64 dx = F.x - M.x, dy = F.y - M.y;
        const i64 dist = dart::ilen(dx, dy);
        if (dist > maxd) {  // 超出本次允许的射程：站着等
            step_world(w, 0, 0, false);
            continue;
        }
        // 预计飞行步数（粗估）
        // 触发条件：mode 3 = 只在"观察里他在硬直/出手"时扔；mode 4 = 只在"他在召回"时扔
        if (mode == 3) {
            const i64 st = o.p[1].st;
            const bool commit = st == dart::S_THROW || st == dart::S_SLASH || st == dart::S_KICK ||
                                st == dart::S_SLASHED || st == dart::S_KICKED || st == dart::S_STUN ||
                                st == dart::S_RECALL;
            if (!commit) { step_world(w, 0, 0, false); continue; }
        } else if (mode == 4) {
            if (o.p[1].st != dart::S_RECALL) { step_world(w, 0, 0, false); continue; }
        }
        const int flight = int(std::max<i64>(3, dist / 550 + 2));
        i64 px = F.x + F.vx * flight, py = F.y + F.vy * flight;
        if (mode == 0) { px = F.x; py = F.y; }
        i64 ax = px - M.x, ay = py - M.y;

        if (mode == 2) {
            // 暴力试角度：以直线外推为中心，试 13 个方向
            i64 bestx = px - M.x, besty = py - M.y;
            bool best_hit = false;
            static const int offs[13] = {0, 600, -600, 1200, -1200, 1800, -1800,
                                         2400, -2400, 3000, -3000, 3600, -3600};
            for (int i = 0; i < 13; ++i) {
                World c(w);
                const i64 base = dart::iatan2(py - M.y, px - M.x) + offs[i];
                const i64 tx = dart::Game::icos_face(base), ty = dart::Game::isin_face(base);
                bool h = false;
                run_rollout(c, tx, ty, 40, h);
                if (h) { best_hit = true; bestx = tx; besty = ty; break; }
            }
            if (!best_hit) { /* 都不中，保持直线外推 */ }
            ax = bestx; ay = besty;
        }

        // 记录这一镖的状态
        bool hit = false;
        World c(w);
        run_rollout(c, ax, ay, 40, hit);
        if (hit) ++hits;
        ++thrown;
        if (out) {
            std::fprintf(out,
                         "%lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %d\n",
                         (long long)w.g.t, (long long)dist, (long long)F.x, (long long)F.y,
                         (long long)F.vx, (long long)F.vy, (long long)F.st, (long long)F.timer,
                         (long long)o.d[1].st, (long long)o.d[1].x, (long long)o.d[1].y,
                         (long long)ax, (long long)ay, (long long)flight, (long long)F.vis,
                         (long long)M.face, hit ? 1 : 0);
        }
        // 真正执行这一镖
        run_rollout(w, ax, ay, 40, hit);
    }
    std::fprintf(stderr, "throws %d hits %d (%.1f%%) t=%lld\n", thrown, hits,
                 100.0 * hits / std::max(1, thrown), (long long)w.g.t);
    if (out) std::fclose(out);
    std::fprintf(stderr, "states:");
    for (int i = 0; i < 10; ++i) if (st_count[i]) std::fprintf(stderr, " %d:%lld", i, st_count[i]);
    std::fprintf(stderr, "\n");
    return 0;
}
