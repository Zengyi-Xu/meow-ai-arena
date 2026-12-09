// sim.cpp — 进程内确定性 1v1 对局台（把选手程序和对手程序一起编进来，不走管道、不起进程）。
// 目的：给 oracle/教练当底座。对局规则与 arena.exe 完全相同（同一个 dart.hpp），
// 因此同种子同动作的结果与 arena 逐位一致；一次对局只有函数调用开销。
//
// 用法：
//   sim batch <opp> <map> <seed0> <games> <my_seat> [forced_t] [act mx my ax ay]
//   sim bench <opp> <map> <seed> <my_seat>
#include "dart.hpp"
#include <algorithm>
#include <array>
#include <bitset>
#include <cassert>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <functional>
#include <iostream>
#include <limits>
#include <list>
#include <map>
#include <memory>
#include <numeric>
#include <queue>
#include <random>
#include <set>
#include <sstream>
#include <string>
#include <tuple>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>
#include <type_traits>

#define DART_NO_MAIN
namespace ooda {
#if defined(STUDENT_BOT)
#include "../player_student.cpp"
#elif defined(GEO_BOT)
#include "../player_geo.cpp"
#elif defined(TC3000_BOT)
#include "../player_tc3000.cpp"
#elif defined(TC3500_BOT)
#include "../player_tc3500.cpp"
#elif defined(EST4_BOT)
#include "../player_est4.cpp"
#elif defined(EST3_BOT)
#include "../player_est3.cpp"
#elif defined(EST2_BOT)
#include "../player_est2.cpp"
#elif defined(EST_BOT)
#include "../player_est.cpp"
#elif defined(RECALL_BOT)
#include "../player_recall.cpp"
#elif defined(HYBRID_BOT)
#include "../player_hybrid.cpp"
#else
#include "../player.cpp"
#endif
}
namespace astra {
#include "../../bots/gpt-6.2-astra/player.cpp"
}
namespace fable {
#include "../../bots/claude-fable-5.2/player.cpp"
}
namespace opus {
#include "../../bots/claude-opus-5.5/player.cpp"
}
namespace sol {
#include "../../bots/gpt-6.2-sol/player.cpp"
}
namespace carbon {
#include "../../bots/gemini-4-carbon/player.cpp"
}

using dart::Action;
using dart::Config;
using dart::MAXP;
using dart::i64;
using dart::u64;
using dart::Game;
using dart::GameInfo;
using dart::Obs;

// ------------------------------------------------------------------ 通用选手包装
struct Agent {
    virtual ~Agent() = default;
    virtual void init(const GameInfo& gi) = 0;
    virtual Action act(const Obs& o) = 0;
    virtual long long ns() const { return 0; }
};

template <class T, class = void>
struct has_geo : std::false_type {};
template <class T>
struct has_geo<T, std::void_t<decltype(std::declval<T&>().P.geo_w)>> : std::true_type {};

template <class T, class = void>
struct has_err0 : std::false_type {};
template <class T>
struct has_err0<T, std::void_t<decltype(std::declval<T&>().P.est_err0)>> : std::true_type {};

template <class T, class = void>
struct has_blend : std::false_type {};
template <class T>
struct has_blend<T, std::void_t<decltype(std::declval<T&>().P.est_blend)>> : std::true_type {};

template <class T, class = void>
struct has_est : std::false_type {};
template <class T>
struct has_est<T, std::void_t<decltype(std::declval<T&>().P.est_gate)>> : std::true_type {};

template <class B>
struct BotAgent : Agent {
    B b;
    long long total_ns = 0;
    static long envl(const char* n, long d) {
        const char* v = std::getenv(n);
        return v ? std::atol(v) : d;
    }
    static double envd(const char* n, double d) {
        const char* v = std::getenv(n);
        return v ? std::atof(v) : d;
    }
    void init(const GameInfo& gi) override {
        dart::current_info() = &gi;
        dart::call_init(b, gi, 0);
        if constexpr (std::is_same_v<B, ooda::Bot>) {
            b.P.aim_lead = int(envl("OODA_AIM_LEAD", b.P.aim_lead));
            b.P.ndir = int(envl("OODA_NDIR", b.P.ndir));
            b.P.cover = int(envl("OODA_COVER", b.P.cover));
            b.P.punish = envl("OODA_PUNISH", b.P.punish ? 1 : 0) != 0;
            b.P.throw_close = int(envl("OODA_TCLOSE", b.P.throw_close));
            b.P.throw_cb_max = int(envl("OODA_TCB", b.P.throw_cb_max));
            if constexpr (has_geo<B>::value) b.P.geo_w = int(envl("OODA_GEO", b.P.geo_w));
            if constexpr (has_est<B>::value) b.P.est_gate = int(envl("OODA_EST_GATE", b.P.est_gate));
            if constexpr (has_blend<B>::value) b.P.est_blend = int(envl("OODA_EST_BLEND", b.P.est_blend));
            if constexpr (has_err0<B>::value) b.P.est_err0 = int(envl("OODA_EST_ERR0", b.P.est_err0));
            b.P.H = int(envl("OODA_H", b.P.H));
            b.P.budget = envl("OODA_BUDGET", b.P.budget);
            b.P.evade_zig = int(envl("OODA_EVADE_ZIG", b.P.evade_zig));
            b.P.evade_zig_period = int(envl("OODA_EVADE_PERIOD", b.P.evade_zig_period));
            b.P.dash_pen = int(envl("OODA_DASH_PEN", b.P.dash_pen));
            b.P.floor_d = int(envl("OODA_FLOOR_D", b.P.floor_d));
            b.P.mel_w = int(envl("OODA_MEL_W", b.P.mel_w));
            b.P.block_thr = int(envl("OODA_BLOCK_THR", b.P.block_thr));
            b.P.push = int(envl("OODA_PUSH", b.P.push));
            b.P.pref = int(envl("OODA_PREF", b.P.pref));
            b.P.dashml_armed = int(envl("OODA_DASHML", b.P.dashml_armed));
            b.P.dashml_unarmed = int(envl("OODA_DASHML_UNARMED", b.P.dashml_unarmed));
            // ---- extended knobs (added for the Astra tuning run) ----
            b.P.react0 = int(envl("OODA_REACT0", b.P.react0));
            b.P.dashdodge = int(envl("OODA_DASHDODGE", b.P.dashdodge));
            b.P.nreact = int(envl("OODA_NREACT", b.P.nreact));
            b.P.naim = int(envl("OODA_NAIM", b.P.naim));
            b.P.cover_ffa = int(envl("OODA_COVER_FFA", b.P.cover_ffa));
            b.P.pref_ffa = int(envl("OODA_PREF_FFA", b.P.pref_ffa));
            b.P.floor_w = int(envl("OODA_FLOOR_W", b.P.floor_w));
            b.P.floor_abs = envl("OODA_FLOOR_ABS", b.P.floor_abs ? 1 : 0) != 0;
            b.P.dash_floor_d = int(envl("OODA_DFLOOR_D", b.P.dash_floor_d));
            b.P.dash_floor_w = int(envl("OODA_DFLOOR_W", b.P.dash_floor_w));
            b.P.ghost_mem = int(envl("OODA_GHOST_MEM", b.P.ghost_mem));
            b.P.blind_zig = int(envl("OODA_BLIND_ZIG", b.P.blind_zig));
            b.P.blind_zig_period = int(envl("OODA_BLIND_PERIOD", b.P.blind_zig_period));
            b.P.ghost_no_throw = envl("OODA_GHOST_NO_THROW", b.P.ghost_no_throw ? 1 : 0) != 0;
            b.P.evade_zig_far = int(envl("OODA_EVADE_FAR", b.P.evade_zig_far));
            b.P.throw_err = int(envl("OODA_THROW_ERR", b.P.throw_err));
            b.P.throw_model = int(envl("OODA_THROW_MODEL", b.P.throw_model));
            b.P.throw_p = envd("OODA_THROW_P", b.P.throw_p);
            b.P.throw_close = int(envl("OODA_THROW_CLOSE", b.P.throw_close));
            b.P.throw_cb_max = int(envl("OODA_THROW_CB", b.P.throw_cb_max));
            b.P.close_d = int(envl("OODA_CLOSE_D", b.P.close_d));
            b.P.close_c = int(envl("OODA_CLOSE_C", b.P.close_c));
            b.P.mel_far = int(envl("OODA_MEL_FAR", b.P.mel_far));
            b.P.near_dart = int(envl("OODA_NEAR_DART", b.P.near_dart));
            b.P.recall_far = int(envl("OODA_RECALL_FAR", b.P.recall_far));
            b.P.use_teacher = int(envl("OODA_TEACHER", b.P.use_teacher));
            b.P.blkpen = int(envl("OODA_BLK_PEN", b.P.blkpen));
            b.P.blkpen2 = int(envl("OODA_BLK_PEN2", b.P.blkpen2));
            b.P.counter_far = int(envl("OODA_COUNTER_FAR", b.P.counter_far));
            b.P.ffa_pct = int(envl("OODA_FFA_PCT", b.P.ffa_pct));
            b.P.team_pct = int(envl("OODA_TEAM_PCT", b.P.team_pct));
            b.P.softw = int(envl("OODA_SOFTW", b.P.softw));
            b.P.kickstun = envl("OODA_KICKSTUN", b.P.kickstun ? 1 : 0) != 0;
            b.P.kickstun_any = envl("OODA_KICKSTUN_ANY", b.P.kickstun_any ? 1 : 0) != 0;
            b.P.nokick = envl("OODA_NOKICK", b.P.nokick ? 1 : 0) != 0;
            b.P.lateatk = envl("OODA_LATEATK", b.P.lateatk ? 1 : 0) != 0;
            b.P.intercept = envl("OODA_INTERCEPT", b.P.intercept ? 1 : 0) != 0;
            b.P.passive = envl("OODA_PASSIVE", b.P.passive ? 1 : 0) != 0;
            b.P.selfblk = envl("OODA_SELFBLK", b.P.selfblk ? 1 : 0) != 0;
            b.P.predict = envl("OODA_PREDICT", b.P.predict ? 1 : 0) != 0;
            b.P.counter = envl("OODA_COUNTER", b.P.counter ? 1 : 0) != 0;
            b.P.dash = envl("OODA_DASH", b.P.dash ? 1 : 0) != 0;
        }
    }
    Action act(const Obs& o) override {
        const auto t0 = std::chrono::steady_clock::now();
        Action a = b.decide(o);
        total_ns += std::chrono::duration_cast<std::chrono::nanoseconds>(
                        std::chrono::steady_clock::now() - t0)
                        .count();
        return a;
    }
    long long ns() const override { return total_ns; }
};

// 在指定步强制换成另一个动作（教练用）。OODA 倒推要看自己的历史，所以必须写回 mya。
template <class B>
struct ForcedAgent : BotAgent<B> {
    i64 force_t = -1;
    Action forced;
    Action act(const Obs& o) override {
        Action a = BotAgent<B>::act(o);
        if (force_t >= 0 && o.t == force_t) {
            a = forced;
            this->b.mya[o.t % B::HB] = a;
        }
        return a;
    }
    void set_force(i64 t, const Action& a) {
        force_t = t;
        forced = a;
    }
    void clear_force() { force_t = -1; }
};

// ------------------------------------------------------------------ 地图
static std::shared_ptr<const dart::Map> load_map(const std::string& path) {
    std::ifstream f(path);
    if (!f) {
        std::fprintf(stderr, "打不开地图 %s\n", path.c_str());
        std::exit(2);
    }
    std::string s((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    auto m = std::make_shared<dart::Map>();
    const std::string err = dart::parse_map(s, *m);
    if (!err.empty()) {
        std::fprintf(stderr, "地图错误 %s: %s\n", path.c_str(), err.c_str());
        std::exit(2);
    }
    return m;
}

// ------------------------------------------------------------------ 一局
struct Duel {
    Game g;
    GameInfo info[2];
    Agent* ag[2] = {nullptr, nullptr};
    Config cfg;

    Duel(const Config& c, std::shared_ptr<const dart::Map> map, u64 seed, Agent* a0, Agent* a1)
        : g(c, map, false, seed), cfg(c) {
        ag[0] = a0;
        ag[1] = a1;
        for (int k = 0; k < 2; ++k) {
            GameInfo& gi = info[k];
            gi.cfg = c;
            gi.map = map;
            gi.n = 2;
            gi.seat = k;
            for (int j = 0; j < 2; ++j) {
                gi.team[j] = g.p[j].team;
                gi.spx[j] = g.spx[j];
                gi.spy[j] = g.spy[j];
            }
        }
        dart::current_info() = &info[0];
        ag[0]->init(info[0]);
        dart::current_info() = &info[1];
        ag[1]->init(info[1]);
    }

    int run() {
        while (!g.over && g.t <= cfg.steps + 10) {
            Action acts[MAXP];
            dart::current_info() = &info[0];
            acts[0] = ag[0]->act(g.observe(0));
            dart::current_info() = &info[1];
            acts[1] = ag[1]->act(g.observe(1));
            g.step(acts);
        }
        return int(g.winner);
    }
};

// ---- hidden-throw 数据：观察里看不到、但"现在"已经在飞的对手镖 ----
struct HiddenStat { long long steps = 0, hidden = 0; };

static std::unique_ptr<Agent> make_agent(const std::string& name) {
    if (name == "ooda") return std::make_unique<BotAgent<ooda::Bot>>();
    if (name == "astra") return std::make_unique<BotAgent<astra::Bot>>();
    if (name == "fable") return std::make_unique<BotAgent<fable::Bot>>();
    if (name == "opus") return std::make_unique<BotAgent<opus::Bot>>();
    if (name == "sol") return std::make_unique<BotAgent<sol::Bot>>();
    if (name == "carbon") return std::make_unique<BotAgent<carbon::Bot>>();
    std::fprintf(stderr, "未知选手 %s\n", name.c_str());
    std::exit(2);
}

int main(int argc, char** argv) {
    if (argc < 2) {
        std::fprintf(stderr, "用法: sim batch|bench ...\n");
        return 1;
    }
    const std::string mode = argv[1];
    if (mode == "ledger") {
        // ledger <opp> <map> <seed0> <games> <seat>
        if (argc < 7) { std::fprintf(stderr, "用法: sim ledger <opp> <map> <seed0> <games> <seat>\n"); return 1; }
        const std::string opp = argv[2];
        auto map = load_map(argv[3]);
        const u64 seed0 = std::strtoull(argv[4], nullptr, 10);
        const int n = std::atoi(argv[5]);
        const int seat = std::atoi(argv[6]);
        Config cfg;
        for (int gi = 0; gi < n; ++gi) {
            auto me = make_agent("ooda");
            auto op = make_agent(opp);
            Agent* a0 = seat == 0 ? me.get() : op.get();
            Agent* a1 = seat == 0 ? op.get() : me.get();
            Duel d(cfg, map, seed0 + u64(gi), a0, a1);
            d.run();
            const dart::Player& M = d.g.p[seat];
            const dart::Player& F = d.g.p[1 - seat];
            std::printf("L %llu %d %lld %lld %d "
                        "%lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld "
                        "%lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\n",
                        (unsigned long long)(seed0 + u64(gi)), seat, (long long)d.g.winner,
                        (long long)d.g.t, 0,
                        (long long)M.n_throw, (long long)M.n_slash, (long long)M.n_kick,
                        (long long)M.n_dash, (long long)M.n_recall, (long long)M.n_block,
                        (long long)M.n_catch, (long long)M.k_dart, (long long)M.k_slash,
                        (long long)M.k_fall, (long long)M.cause, (long long)M.killer,
                        (long long)F.n_throw, (long long)F.n_slash, (long long)F.n_kick,
                        (long long)F.n_dash, (long long)F.n_recall, (long long)F.n_block,
                        (long long)F.n_catch, (long long)F.k_dart, (long long)F.k_slash,
                        (long long)F.k_fall, (long long)F.cause, (long long)F.killer);
            std::fflush(stdout);
        }
        return 0;
    }
    if (mode == "dump") {
        // dump <opp> <map> <seed0> <games> <seat> <out>
        if (argc < 8) { std::fprintf(stderr, "用法: sim dump <opp> <map> <seed0> <games> <seat> <out>\n"); return 1; }
        const std::string opp = argv[2];
        auto map = load_map(argv[3]);
        const u64 seed0 = std::strtoull(argv[4], nullptr, 10);
        const int n = std::atoi(argv[5]);
        const int seat = std::atoi(argv[6]);
        FILE* out = std::fopen(argv[7], "a");
        if (!out) return 2;
        Config cfg;
        long long total_steps = 0, hidden_steps = 0;
        for (int gi = 0; gi < n; ++gi) {
            auto me = make_agent("ooda");
            auto op = make_agent(opp);
            Agent* a0 = seat == 0 ? me.get() : op.get();
            Agent* a1 = seat == 0 ? op.get() : me.get();
            Duel d(cfg, map, seed0 + u64(gi), a0, a1);
            const int foe = 1 - seat;
            i64 last_throw_t = -1000;
            int prev_fd = -1;
            while (!d.g.over && d.g.t <= cfg.steps + 10) {
                const dart::Obs ob = d.g.observe(seat);
                const int fd_obs = int(ob.d[foe].st);
                const int fd_true = int(d.g.d[foe].st);
                const bool fly_obs = dart::dart_flying(fd_obs);
                const bool fly_true = dart::dart_flying(fd_true);
                if (prev_fd >= 0 && !dart::dart_flying(prev_fd) && fly_obs) last_throw_t = d.g.t;
                prev_fd = fd_obs;
                // features
                const auto& M = ob.p[seat];
                const auto& F = ob.p[foe];
                const i64 dx = F.x - M.x, dy = F.y - M.y;
                const i64 dist = dart::ilen(dx, dy);
                float f[20];
                f[0] = float(d.g.t) / 800.0f;
                f[1] = float(F.st) / 8.0f;
                f[2] = float(F.timer) / 20.0f;
                f[3] = float(F.cd) / 20.0f;
                f[4] = float(ob.d[foe].st) / 5.0f;
                f[5] = float(dart::ilen(ob.d[foe].x - F.x, ob.d[foe].y - F.y)) / 1000.0f;
                f[6] = float(dist) / 7200.0f;
                f[7] = dist > 1 ? float(dx) / float(dist) : 0.0f;
                f[8] = dist > 1 ? float(dy) / float(dist) : 0.0f;
                f[9] = float(dart::ilen(F.vx, F.vy)) / 250.0f;
                f[10] = float(M.st) / 8.0f;
                f[11] = float(M.cd) / 20.0f;
                f[12] = float(ob.d[seat].st) / 5.0f;
                f[13] = float(d.g.t - last_throw_t) / 40.0f;
                f[14] = float(F.vis ? 1 : 0);
                f[15] = float(dart::ilen(M.vx, M.vy)) / 250.0f;
                f[16] = float(ob.d[foe].left) / 7200.0f;
                f[17] = float(F.expose > 0 ? 1 : 0);
                f[18] = float((F.st == dart::S_FREE && ob.d[foe].st == dart::D_HAND) ? 1 : 0);
                f[19] = float(d.g.d[foe].age) / 20.0f;
                const bool hidden = fly_true && !fly_obs;
                const i64 rdx = d.g.d[foe].x - d.g.p[seat].x;
                const i64 rdy = d.g.d[foe].y - d.g.p[seat].y;
                std::fprintf(out, "%.4f", f[0]);
                for (int q = 1; q < 20; ++q) std::fprintf(out, " %.4f", f[q]);
                std::fprintf(out, " %d %lld %lld %lld %lld\n", hidden ? 1 : 0, (long long)rdx,
                             (long long)rdy, (long long)d.g.d[foe].vx, (long long)d.g.d[foe].vy);
                ++total_steps;
                if (hidden) ++hidden_steps;
                Action acts[MAXP];
                dart::current_info() = &d.info[0];
                acts[0] = a0->act(d.g.observe(0));
                dart::current_info() = &d.info[1];
                acts[1] = a1->act(d.g.observe(1));
                d.g.step(acts);
            }
        }
        std::fclose(out);
        std::fprintf(stderr, "steps %lld hidden %lld (%.2f%%)\n", total_steps, hidden_steps,
                     100.0 * double(hidden_steps) / double(total_steps));
        return 0;
    }
    if (mode != "batch" && mode != "bench") {
        std::fprintf(stderr, "未知模式 %s\n", mode.c_str());
        return 1;
    }
    const int need = mode == "bench" ? 6 : 7;  // argc 含程序名
    if (argc < need) {
        std::fprintf(stderr, "用法: sim bench <opp> <map> <seed> <seat>  |  sim batch <opp> <map> <seed0> <games> <seat>\n");
        return 1;
    }
    const std::string opp = argv[2];
    auto map = load_map(argv[3]);
    const u64 seed0 = std::strtoull(argv[4], nullptr, 10);
    const int n = mode == "bench" ? 1 : std::atoi(argv[5]);
    const int seat = std::atoi(mode == "bench" ? argv[5] : argv[6]);  // ooda 坐哪边
    if (seat != 0 && seat != 1) {
        std::fprintf(stderr, "seat 必须是 0 或 1\n");
        return 1;
    }
    Config cfg;
    if (mode == "bench") {
        auto me = make_agent("ooda");
        auto op = make_agent(opp);
        Agent* a0 = seat == 0 ? me.get() : op.get();
        Agent* a1 = seat == 0 ? op.get() : me.get();
        Duel d(cfg, map, seed0, a0, a1);
        const auto t0 = std::chrono::steady_clock::now();
        const int win = d.run();
        const auto t1 = std::chrono::steady_clock::now();
        const double ms = std::chrono::duration_cast<std::chrono::microseconds>(t1 - t0).count() / 1e3;
        std::printf("winner %d steps %lld wall_ms %.1f ooda_ms %.1f opp_ms %.1f us_per_step %.1f\n",
                    win, (long long)d.g.t, ms, me->ns() / 1e6, op->ns() / 1e6,
                    d.g.t > 0 ? (ms * 1000.0 / double(d.g.t)) : 0.0);
        return 0;
    }
    int w = 0, l = 0, dr = 0;
    for (int i = 0; i < n; ++i) {
        auto me = make_agent("ooda");
        auto op = make_agent(opp);
        Agent* a0 = seat == 0 ? me.get() : op.get();
        Agent* a1 = seat == 0 ? op.get() : me.get();
        Duel d(cfg, map, seed0 + u64(i), a0, a1);
        const int win = d.run();
        if (win == seat) ++w;
        else if (win == 1 - seat) ++l;
        else ++dr;
        std::printf("G %d seed %llu winner %d steps %lld ooda_ms %.1f opp_ms %.1f\n", i,
                    (unsigned long long)(seed0 + u64(i)), win, (long long)d.g.t, me->ns() / 1e6,
                    op->ns() / 1e6);
        std::fflush(stdout);
    }
    std::printf("TOTAL %d W %d L %d D %d\n", n, w, l, dr);
    return 0;
}
