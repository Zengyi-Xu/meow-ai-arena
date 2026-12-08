// coach.cpp — 进程内"全信息教练"：在真实对局里，关键步用真对手做一步前瞻，
// 其余时间用现役 bot 的策略；用来：(1) 量化"真对手在回路里"能强多少，
// (2) 生成蒸馏标签（原动作 vs 教练动作）。
//
// 用法：
//   coach <opp> <map> <seed> <seat> [trigger] [maxcand]
//   trigger: 0=不搜（基线） 1=危险步 2=每步
#include "dart.hpp"
#include "feat.h"
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <iostream>
#include <limits>
#include <map>
#include <memory>
#include <mutex>
#include <queue>
#include <set>
#include <string>
#include <thread>
#include <unistd.h>
#include <unordered_map>
#include <utility>
#include <vector>

#define DART_NO_MAIN
namespace ooda {
#include "../player_recon.cpp"
}
namespace astra {
#include "../../bots/gpt-6.2-astra/player.cpp"
}
namespace fable {
#include "../../bots/claude-fable-5.2/player.cpp"
}

using dart::Action;
using dart::Config;
using dart::Game;
using dart::GameInfo;
using dart::Obs;
using dart::i64;
using dart::u64;
constexpr int MAXP_ = dart::MAXP;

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
        std::fprintf(stderr, "地图错误: %s\n", err.c_str());
        std::exit(2);
    }
    return m;
}

struct Agent {
    virtual ~Agent() = default;
    virtual void init(const GameInfo& gi) = 0;
    virtual Action act(const Obs& o) = 0;
};

template <class B>
struct BotAgent : Agent {
    B b;
    void init(const GameInfo& gi) override {
        dart::current_info() = &gi;
        dart::call_init(b, gi, 0);
    }
    Action act(const Obs& o) override { return b.decide(o); }
};

static std::unique_ptr<Agent> make_agent(const std::string& n) {
    if (n == "astra") return std::make_unique<BotAgent<astra::Bot>>();
    if (n == "fable") return std::make_unique<BotAgent<fable::Bot>>();
    std::fprintf(stderr, "未知对手 %s\n", n.c_str());
    std::exit(2);
}

// ------------------------------------------------------------------ 可复制的世界
struct World {
    Game g;
    ooda::Bot me;
    astra::Bot opp_a;
    fable::Bot opp_f;
    bool use_astra = true;
    GameInfo i0, i1;
    int self = 0;

    World() = default;
    World(const World& o) { copy_from(o); }
    World& operator=(const World& o) {
        if (this != &o) copy_from(o);
        return *this;
    }

    void copy_from(const World& o) {
        g = o.g;
        // Game::hist 是 shared_ptr，必须深拷贝，否则分支会互相污染
        if (g.hist) g.hist = std::make_shared<std::vector<Game::Snap>>(*o.g.hist);
        me = o.me;
        opp_a = o.opp_a;
        opp_f = o.opp_f;
        use_astra = o.use_astra;
        i0 = o.i0;
        i1 = o.i1;
        self = o.self;
        rebind();
    }
    void rebind() {
        me.gi = &i0;
        if (use_astra) {
            opp_a.gi = &i1;
            opp_a.c = &i1.cfg;
            opp_a.obs = nullptr;
        }
    }
};

struct Setup {
    Config cfg;
    std::shared_ptr<const dart::Map> map;
};

static void init_world(World& w, const Setup& s, u64 seed, int self) {
    w.g = Game(s.cfg, s.map, false, seed);
    w.self = self;
    for (int k = 0; k < 2; ++k) {
        GameInfo& gi = w.i0;  // 先占位，下面分别填
        (void)gi;
    }
    for (int k = 0; k < 2; ++k) {
        GameInfo& gi = k == 0 ? w.i0 : w.i1;
        gi.cfg = s.cfg;
        gi.map = s.map;
        gi.n = 2;
        gi.seat = k;
        for (int j = 0; j < 2; ++j) {
            gi.team[j] = w.g.p[j].team;
            gi.spx[j] = w.g.spx[j];
            gi.spy[j] = w.g.spy[j];
        }
    }
    dart::current_info() = &w.i0;
    dart::call_init(w.me, w.i0, 0);
    dart::current_info() = &w.i1;
    if (w.use_astra) w.opp_a.init(w.i1);
    else w.opp_f.init(w.i1);
    w.rebind();
}

static void step_both(World& w, const Action* my_action) {
    Action acts[MAXP_];
    acts[0] = Action();
    acts[1] = Action();
    const int other = 1 - w.self;
    if (my_action) {
        acts[w.self] = *my_action;
        w.me.mya[w.g.t % ooda::Bot::HB] = *my_action;
    } else {
        dart::current_info() = w.self == 0 ? &w.i0 : &w.i1;
        acts[w.self] = w.me.decide(w.g.observe(w.self));
    }
    dart::current_info() = other == 0 ? &w.i0 : &w.i1;
    acts[other] = w.use_astra ? w.opp_a.decide(w.g.observe(other))
                              : w.opp_f.decide(w.g.observe(other));
    w.g.step(acts);
}

// 跑到终局，返回 winner
static int rollout(World& w) {
    const i64 limit = w.g.cf.steps + 10;
    while (!w.g.over && w.g.t <= limit) step_both(w, nullptr);
    return int(w.g.winner);
}

// 跑到 t_end 或终局
static void rollout_until(World& w, i64 t_end) {
    while (!w.g.over && w.g.t < t_end) step_both(w, nullptr);
}

// ------------------------------------------------------------------ 候选
static void rot(i64 x, i64 y, int deg, i64& ox, i64& oy) {
    const double a = deg * 3.14159265358979323846 / 180.0;
    const double c = std::cos(a), s = std::sin(a);
    ox = i64(std::llround(double(x) * c - double(y) * s));
    oy = i64(std::llround(double(x) * s + double(y) * c));
}

static bool same_action(const Action& a, const Action& b) {
    return a.act == b.act && a.mx == b.mx && a.my == b.my && a.ax == b.ax && a.ay == b.ay;
}

static void add_cand(std::vector<Action>& v, const Action& a) {
    if (a.mx == 0 && a.my == 0 && a.act == 0) return;
    for (const Action& b : v)
        if (same_action(a, b)) return;
    v.push_back(a);
}

// 以现役 bot 的首拍为基准，生成"附近"的备选。
// 只在方向/动作类型上做局部扰动：全局重排由 bot 自己的搜索负责，教练只修首拍。
static std::vector<Action> candidates(const Game& g, int self, const Action& base,
                                      const ooda::Bot& me, const astra::Bot* /*opp*/, int maxcand) {
    std::vector<Action> v;
    v.reserve(16);
    add_cand(v, base);
    const dart::Player& P = g.p[self];
    const bool has_dart = g.d[self].st == dart::D_HAND;
    const bool free = P.st == dart::S_FREE;

    if (free) {
        for (int deg : {30, -30, 60, -60, 100, -100, 150, -150}) {
            Action a = base;
            if (a.mx || a.my) {
                rot(base.mx, base.my, deg, a.mx, a.my);
                add_cand(v, a);
            }
        }
        if (P.cd == 0 && (base.mx || base.my)) {
            Action d = base;
            d.act = dart::A_DASH;
            d.ax = base.mx;
            d.ay = base.my;
            add_cand(v, d);
            for (int deg : {70, -70}) {
                Action e = base;
                rot(base.mx, base.my, deg, e.mx, e.my);
                e.act = dart::A_DASH;
                e.ax = e.mx;
                e.ay = e.my;
                add_cand(v, e);
            }
        }
        // 站着不动（有时最优就是别动）
        {
            Action s;
            add_cand(v, s);
        }
    }
    if (base.act == dart::A_THROW) {
        for (int deg : {4, -4, 9, -9, 16, -16}) {
            Action a = base;
            if (a.ax || a.ay) {
                rot(base.ax, base.ay, deg, a.ax, a.ay);
                add_cand(v, a);
            }
        }
        Action no = base;
        no.act = 0;
        no.ax = no.ay = 0;
        add_cand(v, no);
    }
    if (base.act == dart::A_MELEE) {
        Action no = base;
        no.act = 0;
        no.ax = no.ay = 0;
        add_cand(v, no);
    }
    if (base.act == dart::A_DASH) {
        Action no = base;
        no.act = 0;
        no.ax = no.ay = 0;
        add_cand(v, no);
    }
    if ((int)v.size() > maxcand) v.resize(size_t(maxcand));
    (void)has_dart;
    return v;
}

// ------------------------------------------------------------------ 并行评估
struct Eval {
    int status = -1;   // +2 = 对手死（胜） 0 = 双方都活着（到视野上限） -2 = 我被杀
    int steps = 0;
    i64 tie = 0;       // 同分时的小分：手里有镖 / 对手没镖 / 距离
};

static int g_horizon = 150;   // 评估视野（步）
static long long g_budget = 500;  // 续走时现役 bot 的推演预算（降低 = 快）
static int g_use_tie = 0;     // 1 = 同分时按小分改动作；0 = 同分保持原动作
static FILE* g_dump = nullptr;  // 蒸馏标签输出
static int g_feat_src = 0;      // 0 = bot 重建世界(gnow)；1 = 裁判真值(w.g)，仅用于诊断可学性

static Eval eval_first(const World& root, const Action& a, int threads) {
    auto w = std::make_unique<World>(root);  // World 很大（Astra 带 4096 项缓存），不能放线程栈
    w->me.P.budget = g_budget;
    step_both(*w, &a);
    rollout_until(*w, root.g.t + g_horizon);
    Eval e;
    e.steps = int(w->g.t);
    if (w->g.over) {
        if (w->g.winner == root.self) e.status = 2;
        else if (w->g.winner == -1) e.status = 0;
        else e.status = -2;
    } else if (!w->g.p[root.self].alive) {
        e.status = -2;
    } else if (!w->g.p[1 - root.self].alive) {
        e.status = 2;
    } else {
        e.status = 0;
        const int me = root.self, foe = 1 - me;
        const i64 dist = dart::ilen(w->g.p[foe].x - w->g.p[me].x, w->g.p[foe].y - w->g.p[me].y);
        e.tie = (w->g.d[me].st == dart::D_HAND ? 1200 : 0) +
                (w->g.d[foe].st == dart::D_HAND ? 0 : 900) +
                std::min<i64>(dist, 6000) / 40;
    }
    (void)threads;
    return e;
}

static bool better(const Eval& a, const Eval& b) {
    if (a.status != b.status) return a.status > b.status;
    if (a.status > 0) return a.steps < b.steps;   // 赢得越快越好
    if (a.status < 0) return a.steps > b.steps;   // 死得越晚越好
    return g_use_tie && a.tie > b.tie;
}

// ------------------------------------------------------------------ 主循环
int main(int argc, char** argv) {
    if (argc < 6) {
        std::fprintf(stderr,
                     "用法: coach <opp> <map> <seed> <seat> [trigger=1] [maxcand=9] [threads=8] "
                     "[maxsearches=999]\n");
        return 1;
    }
    const std::string opp_name = argv[1];
    auto map = load_map(argv[2]);
    const u64 seed = std::strtoull(argv[3], nullptr, 10);
    const int seat = std::atoi(argv[4]);
    const int trigger = argc > 5 ? std::atoi(argv[5]) : 1;
    const int maxcand = argc > 6 ? std::atoi(argv[6]) : 9;
    const int threads = argc > 7 ? std::atoi(argv[7]) : 8;
    const int max_searches = argc > 8 ? std::atoi(argv[8]) : 999999;
    if (const char* h = std::getenv("COACH_H")) g_horizon = std::atoi(h);
    if (const char* b = std::getenv("COACH_BUDGET")) g_budget = std::atoll(b);
    if (const char* q = std::getenv("COACH_TIE")) g_use_tie = std::atoi(q);
    if (const char* v = std::getenv("COACH_FEAT_TRUE")) g_feat_src = std::atoi(v);
    if (const char* d = std::getenv("COACH_DUMP")) {
        // 多进程并行时共享文件会交错（stdio 缓冲），每个进程写自己的文件
        char path[1024];
        std::snprintf(path, sizeof path, "%s.%d.txt", d, int(getpid()));
        g_dump = std::fopen(path, "a");
        if (!g_dump) std::fprintf(stderr, "打不开 dump 文件 %s\n", path);
    }

    Config cfg;
    Setup s{cfg, map};
    World w;
    w.use_astra = opp_name == "astra";

    // 初始化世界（注意：world 里 self 决定信息表座位）
    w.g = Game(cfg, map, false, seed);
    w.self = seat;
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
    dart::current_info() = &w.i0;
    dart::call_init(w.me, w.i0, 0);
    dart::current_info() = &w.i1;
    if (w.use_astra) w.opp_a.init(w.i1);
    else w.opp_f.init(w.i1);
    w.rebind();

    if (g_dump) std::fprintf(g_dump, "G %llu %d\n", (unsigned long long)seed, seat);
    int searches = 0, changes = 0, steps = 0, ch_imp = 0, ch_tie = 0;
    std::vector<std::thread> pool;
    while (!w.g.over && w.g.t <= cfg.steps + 10) {
        const i64 t = w.g.t;
        // 现役策略的首拍
        dart::current_info() = seat == 0 ? &w.i0 : &w.i1;
        Action base = w.me.decide(w.g.observe(seat));
        Action chosen = base;

        const dart::Player& Me = w.g.p[seat];
        const dart::Player& Foe = w.g.p[1 - seat];
        const bool foe_dart_flying = false;
        (void)foe_dart_flying;
        const i64 dist = dart::ilen(Foe.x - Me.x, Foe.y - Me.y);
        bool do_search = false;
        const dart::Dart& ED = w.g.d[1 - seat];
        const bool ed_flying = dart::dart_flying(ED.st);
        const i64 ed_dist = dart::ilen(ED.x - Me.x, ED.y - Me.y);
        if (trigger == 2) do_search = Me.alive && Foe.alive && t >= 8;
        else if (trigger == 1)
            do_search = Me.alive && Foe.alive && t >= 8 &&
                        (ed_flying || (ED.st == dart::D_HAND && dist < 6000));
        // trigger=3：只在"对手的镖已经在飞、且朝我这边"时搜（最便宜的保命过滤）
        else if (trigger == 3)
            do_search = Me.alive && Foe.alive && ed_flying && ed_dist < 5500;
        if (do_search && searches < max_searches) {
            ++searches;
            auto cs = candidates(w.g, seat, base, w.me, nullptr, maxcand);
            if (cs.size() > 1) {
                std::vector<Eval> es(cs.size());
                // 线程池：每个候选一个线程（最多 threads 个并发）
                std::atomic<size_t> next(0);
                auto worker = [&]() {
                    for (;;) {
                        size_t i = next.fetch_add(1);
                        if (i >= cs.size()) break;
                        es[i] = eval_first(w, cs[i], threads);
                    }
                };
                pool.clear();
                const int nt = std::min<int>(threads, int(cs.size()));
                for (int k = 0; k < nt; ++k) pool.emplace_back(worker);
                for (auto& th : pool) th.join();
                int best = 0;
                for (int i = 1; i < int(cs.size()); ++i)
                    if (better(es[i], es[best])) best = i;
                // 与基线同分时保持原动作（不折腾）
                if (!same_action(cs[best], base)) {
                    chosen = cs[best];
                    ++changes;
                    if (es[best].status > es[0].status) ++ch_imp;
                    else ++ch_tie;
                }
                if (g_dump) {
                    const Obs ob = w.g.observe(seat);  // 记录用（特征取自重建世界）
                    const GameInfo& fgi = seat == 0 ? w.i0 : w.i1;
                    std::fprintf(g_dump, "D %d %d", int(cs.size()), best);
                    float fv[feat::NF];
                    for (size_t i = 0; i < cs.size(); ++i) {
                        if (g_feat_src == 1) feat::make_from_game(fgi, w.g, seat, cs[i], fv);
                        else feat::make_from_game(fgi, w.me.gnow, seat, cs[i], fv);
                        for (int q = 0; q < feat::NF; ++q) std::fprintf(g_dump, " %.4f", fv[q]);
                        std::fprintf(g_dump, " %d %d", es[i].status, es[i].steps);
                    }
                    std::fprintf(g_dump, "\n");
                }
            }
        }
        step_both(w, &chosen);
        ++steps;
    }
    std::printf("GAME seed %llu seat %d winner %lld steps %d searches %d changes %d imp %d tie %d\n",
                (unsigned long long)seed, seat, (long long)w.g.winner, steps, searches, changes,
                ch_imp, ch_tie);
    return 0;
}
