#define main ooda_sim_library_main
#include "sim.cpp"
#undef main

struct ShadowAgent : BotAgent<ooda::Bot> {
    astra::Bot teacher;
    FILE* out;
    u64 seed;
    i64 force_t;
    int chain_len;

    ShadowAgent(FILE* out_, u64 seed_, i64 force_t_, int chain_len_) : out(out_), seed(seed_), force_t(force_t_), chain_len(chain_len_) {}

    void init(const GameInfo& gi) override {
        BotAgent<ooda::Bot>::init(gi);
        dart::current_info() = &gi;
        teacher.init(gi);
    }

    Action act(const Obs& o) override {
        Action actual = BotAgent<ooda::Bot>::act(o);
        Action suggested = teacher.decide(o);
        const int foe = 1 - o.seat;
        const bool opportunity = o.me().alive && o.me().st == dart::S_FREE && o.my_dart().st == dart::D_HAND;
        if (opportunity && (actual.act == dart::A_THROW || suggested.act == dart::A_THROW)) {
            const dart::Player& f = o.p[foe];
            const dart::Dart& fd = o.d[foe];
            std::fprintf(out,
                         "SHADOW seed=%llu t=%lld seat=%d x=%lld y=%lld st=%lld dst=%lld "
                         "fx=%lld fy=%lld fvx=%lld fvy=%lld fst=%lld ftimer=%lld fvis=%lld fdst=%lld "
                         "bx=%lld by=%lld bst=%lld bdst=%lld actual=%lld amx=%lld amy=%lld aax=%lld aay=%lld "
                         "teacher=%lld tmx=%lld tmy=%lld tax=%lld tay=%lld work=%lld\n",
                         (unsigned long long)seed, (long long)o.t, o.seat,
                         (long long)o.me().x, (long long)o.me().y, (long long)o.me().st, (long long)o.my_dart().st,
                         (long long)f.x, (long long)f.y, (long long)f.vx, (long long)f.vy,
                         (long long)f.st, (long long)f.timer, (long long)f.vis, (long long)fd.st,
                         (long long)this->b.base.p[foe].x, (long long)this->b.base.p[foe].y,
                         (long long)this->b.base.p[foe].st, (long long)this->b.base.d[foe].st,
                         (long long)actual.act, (long long)actual.mx, (long long)actual.my,
                         (long long)actual.ax, (long long)actual.ay,
                         (long long)suggested.act, (long long)suggested.mx, (long long)suggested.my,
                         (long long)suggested.ax, (long long)suggested.ay, (long long)this->b.work);
        }
        const bool in_chain = chain_len > 0 && o.t >= force_t && o.t < force_t + chain_len;
        if (in_chain) {
            actual = suggested;
            this->b.mya[o.t % ooda::Bot::HB] = actual;
            std::fprintf(out, "FORCED seed=%llu t=%lld action=%lld\n",
                         (unsigned long long)seed, (long long)o.t, (long long)actual.act);
        } else if (chain_len == 0 && o.t == force_t && suggested.act == dart::A_THROW && actual.act != dart::A_THROW) {
            actual.act = dart::A_THROW;
            actual.ax = suggested.ax;
            actual.ay = suggested.ay;
            this->b.mya[o.t % ooda::Bot::HB] = actual;
            std::fprintf(out, "FORCED seed=%llu t=%lld action=%lld\n",
                         (unsigned long long)seed, (long long)o.t, (long long)actual.act);
        }
        teacher.history[teacher.now % astra::HIST].action = actual;
        teacher.previousMove = astra::vec(actual.mx, actual.my).unit();
        return actual;
    }
};

int main(int argc, char** argv) {
    if (argc < 7) {
        std::fprintf(stderr, "usage: shadow opp map seed0 games seat out [force_t] [chain_len]\n");
        return 2;
    }
    const std::string opp = argv[1];
    auto map = load_map(argv[2]);
    const u64 seed0 = std::strtoull(argv[3], nullptr, 10);
    const int games = std::atoi(argv[4]);
    const int seat = std::atoi(argv[5]);
    FILE* out = std::fopen(argv[6], "w");
    if (!out) return 2;
    const i64 force_t = argc > 7 ? std::atoll(argv[7]) : -1;
    const int chain_len = argc > 8 ? std::atoi(argv[8]) : 0;
    Config cfg;
    for (int i = 0; i < games; ++i) {
        const u64 seed = seed0 + u64(i);
        auto me = std::make_unique<ShadowAgent>(out, seed, force_t, chain_len);
        auto op = make_agent(opp);
        Agent* a0 = seat == 0 ? static_cast<Agent*>(me.get()) : op.get();
        Agent* a1 = seat == 0 ? op.get() : static_cast<Agent*>(me.get());
        Duel d(cfg, map, seed, a0, a1);
        bool alive[2] = {true, true};
        while (!d.g.over && d.g.t <= cfg.steps + 10) {
            Action acts[MAXP];
            dart::current_info() = &d.info[0];
            acts[0] = a0->act(d.g.observe(0));
            dart::current_info() = &d.info[1];
            acts[1] = a1->act(d.g.observe(1));
            d.g.step(acts);
            for (int p = 0; p < 2; ++p) {
                if (alive[p] && !d.g.p[p].alive) {
                    std::fprintf(out, "DEATH seed=%llu t=%lld seat=%d rel=%d cause=%lld killer=%lld\n",
                                 (unsigned long long)seed, (long long)d.g.t, seat, p == seat ? 0 : 1,
                                 (long long)d.g.p[p].cause, (long long)d.g.p[p].killer);
                }
                alive[p] = d.g.p[p].alive;
            }
        }
        std::fprintf(out, "GAME seed=%llu winner=%lld steps=%lld mykill=%lld foekill=%lld\n",
                     (unsigned long long)seed, (long long)d.g.winner, (long long)d.g.t,
                     (long long)d.g.p[seat].kills, (long long)d.g.p[1 - seat].kills);
        std::fflush(out);
    }
    std::fclose(out);
    return 0;
}
