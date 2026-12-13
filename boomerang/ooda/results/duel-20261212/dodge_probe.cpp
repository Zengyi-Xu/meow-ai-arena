#define DART_NO_MAIN
#include "dart.hpp"
#include <chrono>
#include <algorithm>
#include <vector>
#include <cstdlib>
#include <cstdio>
#include <cmath>
#include <fstream>
#include <memory>
#include <string>
#include <iterator>
namespace ooda {
#include "../../player.cpp"
}
#include <cassert>
#include <cstdio>

int main() {
    ooda::pro::Core core{ooda::pro::Params{}};
    core.N = 4;
    ooda::pro::Core::Plan plan;
    plan.hold = 8;
    plan.dodge_at = 10;
    plan.dodge = 9000;
    plan.real_dodge = true;
    const auto before = core.my_act(plan, 14, 15);
    assert(before.mx == 0 && before.my == 0);
    const auto visible = core.my_act(plan, 15, 15);
    assert(visible.mx == 0 && visible.my == 1000);
    plan.real_dodge = false;
    const auto legacy = core.my_act(plan, 14);
    assert(legacy.mx == 0 && legacy.my == 1000);
    std::ifstream file("../../workspace/maps/twinlakes.txt");
    auto map = std::make_shared<dart::Map>();
    const std::string text((std::istreambuf_iterator<char>(file)), std::istreambuf_iterator<char>());
    assert(dart::parse_map(text, *map).empty());
    dart::Config config;
    dart::Game game(config, map, false, 11001);
    dart::GameInfo info;
    info.cfg = config;
    info.map = map;
    info.n = 2;
    info.seat = 0;
    core.gi = &info;
    core.base = game;
    core.N = 0;
    core.me = 0;
    ooda::pro::Core::Plan plan2;
    ooda::pro::Core::Opp opp;
    opp.who = 1;
    opp.react = 0;
    opp.run = 8;
    opp.atk = 1;
    opp.dash = true;
    dart::i64 best = -(1LL << 60);
    for (int i = 0; i < 16; ++i) {
        const dart::i64 x = ooda::pro::Core::cosd(i * 2250), y = ooda::pro::Core::sind(i * 2250);
        const dart::i64 dx = game.p[1].x + x * config.dash_v * config.dash_t / 1000;
        const dart::i64 dy = game.p[1].y + y * config.dash_v * config.dash_t / 1000;
        if (!dart::standable(info, dx, dy, 6)) continue;
        if (dart::wall_between(*map, game.p[1].x, game.p[1].y, dx, dy)) continue;
        const dart::i64 score = (game.M().width() / 2 - game.p[1].x) * x +
                          (game.M().height() / 2 - game.p[1].y) * y;
        if (score > best) { best = score; opp.ex = x; opp.ey = y; }
    }
    assert(best > -(1LL << 60));
    core.roll(plan2, opp, 12);
    std::puts("actual-fire dodge gate and legacy behavior: PASS");
}
