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

#ifdef SIM_HIGHRES_TIMER
namespace dart {
inline i64 sim_highres_cpu_100ns() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(
               std::chrono::steady_clock::now().time_since_epoch()).count() / 100;
}
}
#define thread_cpu_100ns sim_highres_cpu_100ns
#endif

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
namespace hydrogen {
#include "../../bots/gemini-4-hydrogen/player.cpp"
}
namespace grok {
#include "../../bots/grok-4.7/player.cpp"
}
namespace glm {
#include "../../bots/glm-5.3/player.cpp"
}
namespace deepseek {
#include "../../bots/deepseek-v4.1-flash/player.cpp"
}
namespace kimi {
#include "../../bots/kimi-k3.1-pro/player.cpp"
}
namespace qwen {
#include "../../bots/qwen4-max/player.cpp"
}
namespace mimo {
#include "../../bots/mimo-v2.6-pro/player.cpp"
}
namespace doubao {
#include "../../bots/doubao-seed-evolving/player.cpp"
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
            b.P.dash_pen = int(envl("OODA_DASH_PEN", b.P.dash_pen));
            b.P.block_thr = int(envl("OODA_BLOCK_THR", b.P.block_thr));
            b.P.push = int(envl("OODA_PUSH", b.P.push));
            b.P.pref = int(envl("OODA_PREF", b.P.pref));
            b.P.dashml_unarmed = int(envl("OODA_DASHML_UNARMED", b.P.dashml_unarmed));
            // ---- extended knobs (added for the Astra tuning run) ----
            b.P.react0 = int(envl("OODA_REACT0", b.P.react0));
            b.P.dashdodge = int(envl("OODA_DASHDODGE", b.P.dashdodge));
            b.P.nreact = int(envl("OODA_NREACT", b.P.nreact));
            b.P.naim = int(envl("OODA_NAIM", b.P.naim));
            b.P.cover_ffa = int(envl("OODA_COVER_FFA", b.P.cover_ffa));
            b.P.pref_ffa = int(envl("OODA_PREF_FFA", b.P.pref_ffa));
            b.P.ffa_react0 = int(envl("OODA_FFA_REACT0", b.P.ffa_react0));
            b.P.ffa_dashdodge = int(envl("OODA_FFA_DASHDODGE", b.P.ffa_dashdodge));
            b.P.ffa_melee = int(envl("OODA_FFA_MELEE", b.P.ffa_melee));
            b.P.ffa_dashml = int(envl("OODA_FFA_DASHML", b.P.ffa_dashml));
            b.P.ffa_maxfoes = int(envl("OODA_FFA_MAXFOES", b.P.ffa_maxfoes));
            b.P.ffa_push = int(envl("OODA_FFA_PUSH", b.P.ffa_push));
            b.P.ffa_H = int(envl("OODA_FFA_H", b.P.ffa_H));
            b.P.ffa_block = int(envl("OODA_FFA_BLOCK", b.P.ffa_block));
            b.P.counter_dodge_lag = int(envl("OODA_DODGE_LAG", b.P.counter_dodge_lag));
            b.P.dash_threat = int(envl("OODA_DASH_THREAT", b.P.dash_threat));
            b.P.ffa_dodge_lag = int(envl("OODA_FFA_DODGE_LAG", b.P.ffa_dodge_lag));
            b.P.ffa_counter_hard = int(envl("OODA_FFA_COUNTER_HARD", b.P.ffa_counter_hard));
            b.P.ffa_hunt_stop = int(envl("OODA_FFA_HUNT_STOP", b.P.ffa_hunt_stop));
            b.P.ghost_mem = int(envl("OODA_GHOST_MEM", b.P.ghost_mem));
            b.P.blind_zig = int(envl("OODA_BLIND_ZIG", b.P.blind_zig));
            b.P.free_throw_d = int(envl("OODA_FREE_D", b.P.free_throw_d));
            b.P.cover_free = int(envl("OODA_COVER_FREE", b.P.cover_free));
            b.P.free_recovery = int(envl("OODA_FREE_RECOVERY", b.P.free_recovery));
            b.P.free_lead = int(envl("OODA_FREE_LEAD", b.P.free_lead));
            b.P.vfix = int(envl("OODA_VFIX", b.P.vfix));
            b.P.pitkick = int(envl("OODA_PITKICK", b.P.pitkick));
            b.P.pitkick_d = int(envl("OODA_PITKICK_D", b.P.pitkick_d));
            b.P.blind_zig_period = int(envl("OODA_BLIND_PERIOD", b.P.blind_zig_period));
            b.P.throw_err = int(envl("OODA_THROW_ERR", b.P.throw_err));
            b.P.throw_model = int(envl("OODA_THROW_MODEL", b.P.throw_model));
            b.P.throw_p = envd("OODA_THROW_P", b.P.throw_p);
            b.P.throw_close = int(envl("OODA_THROW_CLOSE", b.P.throw_close));
            b.P.throw_cb_max = int(envl("OODA_THROW_CB", b.P.throw_cb_max));
            b.P.herd = int(envl("OODA_HERD", b.P.herd));
            b.P.herd2 = int(envl("OODA_HERD2", b.P.herd2));
            b.P.passive_rec = int(envl("OODA_PASSIVE_REC", b.P.passive_rec));
            b.P.throw_hold = int(envl("OODA_THROW_HOLD", b.P.throw_hold));
            b.P.m1 = int(envl("OODA_M1", b.P.m1));
            b.P.m2 = int(envl("OODA_M2", b.P.m2));
            b.P.ap_fix = int(envl("OODA_AP_FIX", b.P.ap_fix));
            b.P.safemel = int(envl("OODA_SAFEMEL", b.P.safemel));
            b.P.safemel_d = int(envl("OODA_SAFEMEL_D", b.P.safemel_d));
            b.P.pitw = int(envl("OODA_PITW", b.P.pitw));
            b.P.pitmask = int(envl("OODA_PITMASK", b.P.pitmask));
            b.P.dashjump_safe = int(envl("OODA_DASHJUMP_SAFE", b.P.dashjump_safe));
            b.P.near_dart = int(envl("OODA_NEAR_DART", b.P.near_dart));
            b.P.recall_far = int(envl("OODA_RECALL_FAR", b.P.recall_far));
            b.P.use_teacher = int(envl("OODA_TEACHER", b.P.use_teacher));
            b.P.est_now = int(envl("OODA_EST_NOW", b.P.est_now));
            b.P.blkpen = int(envl("OODA_BLK_PEN", b.P.blkpen));
            b.P.blkpen2 = int(envl("OODA_BLK_PEN2", b.P.blkpen2));
            b.P.counter_far = int(envl("OODA_COUNTER_FAR", b.P.counter_far));
            b.P.ffa_pct = int(envl("OODA_FFA_PCT", b.P.ffa_pct));
            b.P.team_pct = int(envl("OODA_TEAM_PCT", b.P.team_pct));
            b.P.softw = int(envl("OODA_SOFTW", b.P.softw));
            b.P.kickstun = envl("OODA_KICKSTUN", b.P.kickstun ? 1 : 0) != 0;
            b.P.nokick = envl("OODA_NOKICK", b.P.nokick ? 1 : 0) != 0;
            b.P.lateatk = envl("OODA_LATEATK", b.P.lateatk ? 1 : 0) != 0;
            b.P.intercept = envl("OODA_INTERCEPT", b.P.intercept ? 1 : 0) != 0;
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
    FILE* truth = nullptr;
    int truth_seat = -1;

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
            if (truth) {
                const int k = 1 - truth_seat;
                const dart::Player& p = g.p[k];
                const dart::Dart& d = g.d[k];
                std::fprintf(truth, "TRUE t=%lld seat=%d who=%d x=%lld y=%lld vx=%lld vy=%lld st=%lld timer=%lld cd=%lld dst=%lld dx=%lld dy=%lld dvx=%lld dvy=%lld dage=%lld alive=%d\n",
                             (long long)g.t, truth_seat, k, (long long)p.x, (long long)p.y,
                             (long long)p.vx, (long long)p.vy, (long long)p.st, (long long)p.timer,
                             (long long)p.cd, (long long)d.st, (long long)d.x, (long long)d.y,
                             (long long)d.vx, (long long)d.vy, (long long)d.age, int(p.alive));
                std::fflush(truth);
            }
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

// ------------------------------------------------------------------ 四人局（FFA）一局
// 四人各自为战：名次按出局先后，积分 3/2/1/0（并列平分）+ 每次击杀 1 分（与 match.py 一致）
struct Round {
    Game g;
    GameInfo info[MAXP];
    Agent* ag[MAXP] = {};
    Config cfg;

    Round(const Config& c, std::shared_ptr<const dart::Map> map, u64 seed, Agent** agents, int np)
        : g(c, map, false, seed), cfg(c) {
        g.n = np;
        for (int k = 0; k < np; ++k) {
            ag[k] = agents[k];
            GameInfo& gi = info[k];
            gi.cfg = c;
            gi.map = map;
            gi.n = np;
            gi.seat = k;
            gi.step_ms = 10;
            gi.first_ms = 1000;
            for (int j = 0; j < np; ++j) {
                gi.team[j] = g.p[j].team;
                gi.spx[j] = g.spx[j];
                gi.spy[j] = g.spy[j];
            }
        }
        for (int k = 0; k < np; ++k) {
            dart::current_info() = &info[k];
            ag[k]->init(info[k]);
        }
    }

    void run() {
        while (!g.over && g.t <= cfg.steps + 10) {
            Action acts[MAXP];
            for (int k = 0; k < g.n; ++k) {
                dart::current_info() = &info[k];
                acts[k] = ag[k]->act(g.observe(k));
            }
            g.step(acts);
        }
    }
};

static std::unique_ptr<Agent> make_agent(const std::string& name);

// 四人局赛程：每行 "G <gid> <seed> <map> <a0> <a1> <a2> <a3>"
static int run_ffa(const char* sched) {
    std::ifstream f(sched);
    if (!f) {
        std::fprintf(stderr, "打不开赛程 %s\n", sched);
        return 2;
    }
    std::map<std::string, std::shared_ptr<const dart::Map>> mapcache;
    std::string line;
    while (std::getline(f, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream ss(line);
        std::string tag;
        i64 gid = 0;
        unsigned long long seed = 0;
        std::string mappath;
        std::vector<std::string> names;
        if (!(ss >> tag >> gid >> seed >> mappath)) continue;
        if (tag != "G") continue;
        std::string nm;
        while (ss >> nm) names.push_back(nm);
        if (names.size() != 4) {
            std::fprintf(stderr, "赛程行要 4 个选手：%s\n", line.c_str());
            return 2;
        }
        auto it = mapcache.find(mappath);
        if (it == mapcache.end()) {
            auto m = load_map(mappath);
            it = mapcache.emplace(mappath, m).first;
        }
        Config cfg;
        cfg.mode = 1;
        std::array<std::unique_ptr<Agent>, 4> own;
        Agent* ag[4] = {};
        for (int k = 0; k < 4; ++k) {
            own[k] = make_agent(names[size_t(k)]);
            ag[k] = own[k].get();
        }
        Round r(cfg, it->second, seed, ag, 4);
        r.run();
        int rank[MAXP] = {};
        r.g.ranks(rank);
        // 积分：按 rank 分组，并列的人平分档位
        double pts[MAXP] = {};
        for (int k = 0; k < 4; ++k) {
            int cnt = 0;
            for (int q = 0; q < 4; ++q)
                if (rank[q] == rank[k]) ++cnt;
            static const double PTS[4] = {3, 2, 1, 0};
            double s = 0;
            for (int i = rank[k] - 1; i < rank[k] - 1 + cnt && i < 4; ++i) s += PTS[i];
            pts[k] = s / cnt;
        }
        std::printf("R %lld %llu %lld %lld %s", (long long)gid, seed, (long long)r.g.t, (long long)r.g.winner,
                    r.g.digest().c_str());
        for (int k = 0; k < 4; ++k) {
            const dart::Player& P = r.g.p[k];
            std::printf(" | %d %d %.4f %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld",
                        k, rank[k], pts[k], (long long)P.kills, (long long)P.dead_t, (long long)P.cause,
                        (long long)P.killer, (long long)P.n_throw, (long long)P.n_slash, (long long)P.n_kick,
                        (long long)P.n_dash, (long long)P.n_block, (long long)P.n_recall, (long long)P.n_catch,
                        (long long)P.k_dart, (long long)P.k_slash, (long long)P.k_fall, (long long)P.k_team,
                        (long long)P.multi, (long long)P.kick_hits, (long long)P.empty_steps, (long long)P.dash_steps);
        }
        std::printf("\n");
        std::fflush(stdout);
    }
    return 0;
}

// ---- hidden-throw 数据：观察里看不到、但"现在"已经在飞的对手镖 ----
struct HiddenStat { long long steps = 0, hidden = 0; };

static std::unique_ptr<Agent> make_agent(const std::string& name) {
    if (name == "ooda") return std::make_unique<BotAgent<ooda::Bot>>();
    if (name == "astra") return std::make_unique<BotAgent<astra::Bot>>();
    if (name == "fable") return std::make_unique<BotAgent<fable::Bot>>();
    if (name == "opus") return std::make_unique<BotAgent<opus::Bot>>();
    if (name == "sol") return std::make_unique<BotAgent<sol::Bot>>();
    if (name == "carbon") return std::make_unique<BotAgent<carbon::Bot>>();
    if (name == "hydrogen") return std::make_unique<BotAgent<hydrogen::Bot>>();
    if (name == "grok") return std::make_unique<BotAgent<grok::Bot>>();
    if (name == "glm") return std::make_unique<BotAgent<glm::Bot>>();
    if (name == "deepseek") return std::make_unique<BotAgent<deepseek::Bot>>();
    if (name == "kimi") return std::make_unique<BotAgent<kimi::Bot>>();
    if (name == "qwen") return std::make_unique<BotAgent<qwen::Bot>>();
    if (name == "mimo") return std::make_unique<BotAgent<mimo::Bot>>();
    if (name == "doubao") return std::make_unique<BotAgent<doubao::Bot>>();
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
        const std::string mename = argc > 7 ? argv[7] : std::string("ooda");
        Config cfg;
        for (int gi = 0; gi < n; ++gi) {
            auto me = make_agent(mename);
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
    if (mode == "diag") {
        // diag <opp> <map> <seed0> <games> <seat>  —— 死亡/击杀上下文 + 出手机会统计
        if (argc < 7) { std::fprintf(stderr, "用法: sim diag <opp> <map> <seed0> <games> <seat>\n"); return 1; }
        const std::string opp = argv[2];
        auto map = load_map(argv[3]);
        const u64 seed0 = std::strtoull(argv[4], nullptr, 10);
        const int n = std::atoi(argv[5]);
        const int seat = std::atoi(argv[6]);
        Config cfg;
        const bool dartlog = std::getenv("DARTLOG") && std::atoi(std::getenv("DARTLOG"));
        static const bool p1log = std::getenv("P1LOG") && std::atoi(std::getenv("P1LOG"));
        struct DTrack { bool active = false; i64 t0 = 0; i64 minD[4] = {-1, -1, -1, -1}; } trk[4] = {};
        long long armed_free = 0, armed_free_far = 0, n_throw = 0, n_melee = 0, n_recall = 0, n_dash = 0, empty_steps = 0;
        long long dwindow = 0;  // steps where foe committed (would open throw window)
        for (int gi = 0; gi < n; ++gi) {
            auto me = make_agent("ooda");
            auto op = make_agent(opp);
            Agent* a0 = seat == 0 ? me.get() : op.get();
            Agent* a1 = seat == 0 ? op.get() : me.get();
            Duel d(cfg, map, seed0 + u64(gi), a0, a1);
            for (int q = 0; q < 4; ++q) {
                trk[q].active = false;
                for (int j = 0; j < 4; ++j) trk[q].minD[j] = -1;
            }
            // P1 环形缓冲（IQ3 生成，K2.8 修观察索引）：hist[0]=上一步对手快照，hist[k]=k+1 步前
            long long hist[8][5];
            for (int i = 0; i < 8; ++i) { hist[i][0] = hist[i][1] = hist[i][2] = hist[i][3] = hist[i][4] = 0; }
            int p1n = 0;
            double p1home_x = 0.0, p1home_y = 0.0;
            bool p1home_set = false;
            const int foe = 1 - seat;
            while (!d.g.over && d.g.t <= cfg.steps + 10) {
                const dart::Player pre0 = d.g.p[0], pre1 = d.g.p[1];
                const dart::Dart pred0 = d.g.d[0], pred1 = d.g.d[1];
                const dart::Player pre[2] = {pre0, pre1};
                const dart::Dart pred[2] = {pred0, pred1};
                const i64 t0 = d.g.t;
                Action acts[MAXP];
                dart::current_info() = &d.info[0];
                acts[0] = a0->act(d.g.observe(0));
                dart::current_info() = &d.info[1];
                acts[1] = a1->act(d.g.observe(1));
                d.g.step(acts);
                // DARTLOG（ADC-1）：镖事件 ground truth 日志。RELEASE=离手几何，RES=落点结局。
                // 引擎侧诊断，不碰 player.cpp，对 bot 行为零影响。放在 step 后：pred=step 前快照，d.g=step 后真值。
                if (dartlog) {
                    for (int k = 0; k < 2; ++k) {
                        const dart::Dart& D = d.g.d[k];
                        const bool flyPre = dart::dart_flying(pred[k].st);
                        const bool flyNow = dart::dart_flying(D.st);
                        if (!flyPre && flyNow) {
                            trk[k].active = true;
                            trk[k].t0 = d.g.t;
                            std::fprintf(stderr, "DG REL t=%lld thr=%d x=%lld y=%lld vx=%lld vy=%lld",
                                         (long long)d.g.t, k, (long long)D.x, (long long)D.y,
                                         (long long)D.vx, (long long)D.vy);
                            for (int j = 0; j < 2; ++j) {
                                if (j == k) continue;
                                std::fprintf(stderr, " | e%d d=%lld st=%lld sp=%lld", j,
                                             (long long)dart::ilen(D.x - d.g.p[j].x, D.y - d.g.p[j].y),
                                             (long long)d.g.p[j].st,
                                             (long long)dart::ilen(d.g.p[j].vx, d.g.p[j].vy));
                            }
                            std::fprintf(stderr, "\n");
                        }
                        if (trk[k].active && flyNow) {
                            for (int j = 0; j < 2; ++j) {
                                if (j == k || !d.g.p[j].alive) continue;
                                const i64 dd = dart::ilen(D.x - d.g.p[j].x, D.y - d.g.p[j].y);
                                if (trk[k].minD[j] < 0 || dd < trk[k].minD[j]) trk[k].minD[j] = dd;
                            }
                        }
                        if (trk[k].active && !flyNow) {
                            int hit = -1;
                            for (int j = 0; j < 2; ++j)
                                if (j != k && pre[j].alive && !d.g.p[j].alive &&
                                    d.g.p[j].killer == k && d.g.p[j].cause == dart::K_DART)
                                    hit = j;
                            std::fprintf(stderr, "DG RES t=%lld thr=%d dur=%lld hit=%d", (long long)d.g.t, k,
                                         (long long)(d.g.t - trk[k].t0), hit);
                            for (int j = 0; j < 2; ++j)
                                if (j != k)
                                    std::fprintf(stderr, " | e%d minD=%lld", j, (long long)trk[k].minD[j]);
                            std::fprintf(stderr, "\n");
                            trk[k].active = false;
                        }
                    }
                }
                // P1 每 tick 日志（ADC-2 触发器探针；IQ3 生成，K2.8 修观察索引为 hist[3]）
                if (p1log) {
                    const int os = 1 - seat;
                    const double my_x = d.g.p[seat].x, my_y = d.g.p[seat].y;
                    const long long my_cd = d.g.p[seat].cd;
                    const long long my_act = (long long)acts[seat].act;
                    const long long my_dart = d.g.d[seat].st;
                    const double op_x = d.g.p[os].x, op_y = d.g.p[os].y;
                    const double op_vx = d.g.p[os].vx, op_vy = d.g.p[os].vy;
                    const long long op_st = d.g.p[os].st;
                    const int op_dash_pre = (op_st == 7) ? 1 : 0;
                    if (!p1home_set) { p1home_x = op_x; p1home_y = op_y; p1home_set = true; }
                    // 打印时刻 hist[k]=snap_{p1n-1-k}；决策可见的对手态=snap_{p1n-4}→hist[3]
                    const bool have_obs = (p1n >= 4);
                    const double dist = std::sqrt((op_x - my_x) * (op_x - my_x) + (op_y - my_y) * (op_y - my_y));
                    const double home_d = std::sqrt((op_x - p1home_x) * (op_x - p1home_x) + (op_y - p1home_y) * (op_y - p1home_y));
                    fprintf(stderr,
                        "P1 {\"tick\":%lld,\"seed\":%lld,\"ep\":%d,"
                        "\"o_pos\":[%.6g,%.6g],\"o_vel\":[%.6g,%.6g],\"o_act\":%lld,\"o_dart\":%lld,\"o_cd\":%lld,"
                        "\"a_true_st\":%lld,\"a_true_pos\":[%.6g,%.6g],\"a_true_vel\":[%.6g,%.6g],\"a_act\":%lld,\"a_dash_pre\":%d,"
                        "\"a_obs_st\":%s,\"a_obs_pos\":[%s],\"dist\":%.6g,\"los\":1,\"home_d\":%.6g}\n",
                        (long long)t0, (long long)seed0, gi,
                        my_x, my_y,
                        d.g.p[seat].vx, d.g.p[seat].vy,
                        my_act, my_dart, my_cd,
                        op_st, op_x, op_y, op_vx, op_vy, op_st, op_dash_pre,
                        have_obs ? std::to_string(hist[3][2]).c_str() : "null",
                        have_obs ? (std::string(std::to_string(hist[3][0])) + "," + std::to_string(hist[3][1])).c_str() : "null",
                        dist, home_d);
                    for (int i = 7; i > 0; --i) {
                        hist[i][0] = hist[i-1][0]; hist[i][1] = hist[i-1][1];
                        hist[i][2] = hist[i-1][2]; hist[i][3] = hist[i-1][3];
                        hist[i][4] = hist[i-1][4];
                    }
                    hist[0][0] = (long long)op_x; hist[0][1] = (long long)op_y;
                    hist[0][2] = op_st; hist[0][3] = (long long)t0; hist[0][4] = 0;
                    ++p1n;
                }
                const Action& am = acts[seat];
                if (pre[seat].alive && pre[seat].st == dart::S_FREE) {
                    if (pred[seat].st == dart::D_HAND) {
                        ++armed_free;
                        const i64 ddx = pre[foe].x - pre[seat].x, ddy = pre[foe].y - pre[seat].y;
                        if (dart::ilen(ddx, ddy) > 5000) ++armed_free_far;
                    }
                    if (am.act == dart::A_THROW) ++n_throw;
                    else if (am.act == dart::A_MELEE) ++n_melee;
                    else if (am.act == dart::A_DASH) ++n_dash;
                    else if (am.act == dart::A_RECALL) ++n_recall;
                }
                // foe committed at decision time => punish window open
                if (pre[foe].alive && pre[foe].st != dart::S_FREE && pre[foe].st != dart::S_DEAD && pre[foe].st != dart::S_RECALL) ++dwindow;
                for (int p = 0; p < 2; ++p) {
                    if (pre[p].alive && !d.g.p[p].alive) {
                        const int other = 1 - p;
                        const i64 ddx = pre[other].x - pre[p].x, ddy = pre[other].y - pre[p].y;
                        const i64 dist = dart::ilen(ddx, ddy);
                        const int killer = int(d.g.p[p].killer);
                        const i64 kd_st = (killer >= 0 && killer < 2) ? d.g.d[killer].st : -1;
                        const i64 kd_age = (killer >= 0 && killer < 2) ? d.g.d[killer].age : -1;
                        std::printf("DEATH t %lld rel %d cause %lld killer %lld dist %lld "
                                    "deadSt %lld deadTimer %lld deadDart %lld deadCd %lld "
                                    "othSt %lld othTimer %lld othDart %lld othCd %lld "
                                    "deadV %lld othV %lld kdSt %lld kdAge %lld\n",
                                    (long long)t0, p == seat ? 0 : 1, (long long)d.g.p[p].cause,
                                    (long long)d.g.p[p].killer, (long long)dist,
                                    (long long)pre[p].st, (long long)pre[p].timer, (long long)pred[p].st, (long long)pre[p].cd,
                                    (long long)pre[other].st, (long long)pre[other].timer, (long long)pred[other].st,
                                    (long long)pre[other].cd,
                                    (long long)(dart::ilen(pre[p].vx, pre[p].vy)),
                                    (long long)(dart::ilen(pre[other].vx, pre[other].vy)),
                                    (long long)kd_st, (long long)kd_age);
                    }
                }
            }
            empty_steps += d.g.p[seat].empty_steps;
            std::printf("GAME %d seed %llu winner %lld steps %lld\n", gi, (unsigned long long)(seed0 + u64(gi)),
                        (long long)d.g.winner, (long long)d.g.t);
        }
        std::printf("AGG armed_free %lld armed_free_far %lld throw %lld melee %lld recall %lld dash %lld foeCommit %lld empty %lld\n",
                    armed_free, armed_free_far, n_throw, n_melee, n_recall, n_dash, dwindow, empty_steps);
        return 0;
    }
    if (mode == "trace") {
        // trace <me> <opp> <map> <seed0> <games> <seat> <out>
        if (argc < 9) { std::fprintf(stderr, "用法: sim trace <me> <opp> <map> <seed0> <games> <seat> <out>\n"); return 1; }
        const std::string mename = argv[2];
        const std::string opp = argv[3];
        auto map = load_map(argv[4]);
        const u64 seed0 = std::strtoull(argv[5], nullptr, 10);
        const int n = std::atoi(argv[6]);
        const int seat = std::atoi(argv[7]);
        FILE* out = std::fopen(argv[8], "w");
        if (!out) return 2;
        Config cfg;
        for (int gi = 0; gi < n; ++gi) {
            auto me = make_agent(mename);
            auto op = make_agent(opp);
            Agent* a0 = seat == 0 ? me.get() : op.get();
            Agent* a1 = seat == 0 ? op.get() : me.get();
            Duel d(cfg, map, seed0 + u64(gi), a0, a1);
            const int foe = 1 - seat;
            std::fprintf(out, "GAME %d %llu %d\n", gi, (unsigned long long)(seed0 + u64(gi)), seat);
            while (!d.g.over && d.g.t <= cfg.steps + 10) {
                const i64 t0 = d.g.t;
                Action acts[MAXP];
                dart::current_info() = &d.info[0];
                acts[0] = a0->act(d.g.observe(0));
                dart::current_info() = &d.info[1];
                acts[1] = a1->act(d.g.observe(1));
                std::vector<long long> vv;
                vv.push_back((long long)t0);
                const dart::Player& MP = d.g.p[seat];
                const dart::Dart& MD = d.g.d[seat];
                const dart::Player& FP = d.g.p[foe];
                const dart::Dart& FD = d.g.d[foe];
                vv.insert(vv.end(), {(long long)MP.x, (long long)MP.y, (long long)MP.vx, (long long)MP.vy,
                                     (long long)MP.st, (long long)MP.timer, (long long)MP.cd,
                                     (long long)MD.st, (long long)MD.x, (long long)MD.y, (long long)MD.age});
                vv.insert(vv.end(), {(long long)FP.x, (long long)FP.y, (long long)FP.vx, (long long)FP.vy,
                                     (long long)FP.st, (long long)FP.timer, (long long)FP.cd,
                                     (long long)FD.st, (long long)FD.x, (long long)FD.y, (long long)FD.age});
                vv.insert(vv.end(), {(long long)acts[seat].act, (long long)acts[seat].mx, (long long)acts[seat].my,
                                     (long long)acts[seat].ax, (long long)acts[seat].ay});
                vv.insert(vv.end(), {(long long)acts[foe].act, (long long)acts[foe].mx, (long long)acts[foe].my,
                                     (long long)acts[foe].ax, (long long)acts[foe].ay});
                std::fprintf(out, "S %zu", vv.size());
                for (size_t q = 0; q < vv.size(); ++q) std::fprintf(out, " %lld", vv[q]);
                std::fprintf(out, "\n");
                d.g.step(acts);
            }
            std::fprintf(out, "END %lld %d %lld %lld %lld %lld %lld\n", (long long)d.g.t, (int)d.g.over,
                         (long long)d.g.winner,
                         (long long)d.g.p[seat].cause, (long long)d.g.p[seat].killer,
                         (long long)d.g.p[foe].cause, (long long)d.g.p[foe].killer);
            std::fflush(out);
        }
        std::fclose(out);
        return 0;
    }
    if (mode == "belief") {
        if (argc < 8) { std::fprintf(stderr, "用法: sim belief <opp> <map> <seed0> <games> <seat> <out>\n"); return 1; }
        const std::string opp = argv[2];
        auto map = load_map(argv[3]);
        const u64 seed0 = std::strtoull(argv[4], nullptr, 10);
        const int n = std::atoi(argv[5]);
        const int seat = std::atoi(argv[6]);
        FILE* out = stderr;
        if (!std::freopen(argv[7], "w", stderr)) return 2;
        Config cfg;
        for (int gi = 0; gi < n; ++gi) {
            auto me = make_agent("ooda");
            auto op = make_agent(opp);
            Agent* a0 = seat == 0 ? me.get() : op.get();
            Agent* a1 = seat == 0 ? op.get() : me.get();
            Duel d(cfg, map, seed0 + u64(gi), a0, a1);
            d.truth = out;
            d.truth_seat = seat;
            std::fprintf(out, "BEGIN seed=%llu seat=%d\n", (unsigned long long)(seed0 + u64(gi)), seat);
            const int winner = d.run();
            std::fprintf(out, "END winner=%d steps=%lld\n", winner, (long long)d.g.t);
        }
        std::fclose(out);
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
    if (mode == "ffa") {
        // ffa <赛程文件>
        if (argc < 3) { std::fprintf(stderr, "用法: sim ffa <赛程文件>\n"); return 1; }
        return run_ffa(argv[2]);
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
