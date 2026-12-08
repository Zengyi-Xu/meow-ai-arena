// feat.h — 学生网络的特征（候选动作评分）。必须在 Obs 上算（部署时只有延迟观察）。
// 这个文件同时被 coach.cpp（产标签）和 player.cpp（推理）使用，保证线上线下一致。
#pragma once
#include "dart.hpp"

namespace feat {

using dart::i64;

constexpr int NF = 42;  // 实际写入 42 个；学生网络只用前 40 个（与训练 dump 对齐）

inline i64 cell_type(const dart::GameInfo& gi, i64 x, i64 y, i64 t) {
    const int c = dart::cell_of_point(gi.cfg, gi.M(), x, y, t);
    if (c == dart::C_PIT) return 1;
    if (c == dart::C_WALL) return -1;
    return 0;
}

inline void geom(const dart::Obs& o, int seat, const dart::Action& a, float* f, int& k);

inline void make(const dart::GameInfo& gi, const dart::Obs& o, int seat, const dart::Action& a,
                 float* f) {
    using namespace dart;
    const Player& M = o.p[seat];
    const Player& F = o.p[1 - seat];
    const Dart& MD = o.d[seat];
    const Dart& FD = o.d[1 - seat];
    const i64 dx = F.x - M.x, dy = F.y - M.y;
    const i64 dist = ilen(dx, dy);
    const double inv = dist > 1 ? 1.0 / double(dist) : 0.0;
    const double ux = double(dx) * inv, uy = double(dy) * inv;
    const double ml = double(ilen(a.mx, a.my));
    const double mx = ml > 1 ? double(a.mx) / ml : 0.0;
    const double my = ml > 1 ? double(a.my) / ml : 0.0;
    const i64 step_land = a.act == A_DASH ? 3000 : 750;
    const i64 lt = o.t + (a.act == A_DASH ? 5 : 3);
    int k = 0;
    f[k++] = float(o.t) / 800.0f;
    f[k++] = float(dist) / 7200.0f;
    f[k++] = float(ux);
    f[k++] = float(uy);
    f[k++] = float(M.st) / 8.0f;
    f[k++] = float(M.timer) / 20.0f;
    f[k++] = float(M.cd) / 20.0f;
    f[k++] = float(MD.st) / 5.0f;
    f[k++] = float(MD.left) / 7200.0f;
    f[k++] = float(ilen(MD.x - M.x, MD.y - M.y)) / 7200.0f;
    f[k++] = float(F.st) / 8.0f;
    f[k++] = float(F.timer) / 20.0f;
    f[k++] = float(F.cd) / 20.0f;
    f[k++] = float(FD.st) / 5.0f;
    f[k++] = float(FD.left) / 7200.0f;
    f[k++] = float(ilen(FD.x - M.x, FD.y - M.y)) / 3600.0f;
    // 对手镖是不是朝我来（速度点积）
    {
        const i64 rx = M.x - FD.x, ry = M.y - FD.y;
        const i64 rl = ilen(rx, ry);
        const double cv = rl > 1 ? double(FD.vx * rx + FD.vy * ry) / double(rl) : 0.0;
        f[k++] = float(cv) / 900.0f;
    }
    f[k++] = a.act == A_NONE ? 1.0f : 0.0f;
    f[k++] = a.act == A_THROW ? 1.0f : 0.0f;
    f[k++] = a.act == A_MELEE ? 1.0f : 0.0f;
    f[k++] = a.act == A_DASH ? 1.0f : 0.0f;
    f[k++] = a.act == A_RECALL ? 1.0f : 0.0f;
    f[k++] = float(mx * ux + my * uy);
    f[k++] = float(-mx * uy + my * ux);
    f[k++] = float(ml) / 1000.0f;
    {
        const double al = double(ilen(a.ax, a.ay));
        const double ax = al > 1 ? double(a.ax) / al : 0.0;
        const double ay = al > 1 ? double(a.ay) / al : 0.0;
        f[k++] = float(ax * ux + ay * uy);
        f[k++] = float(-ax * uy + ay * ux);
    }
    // 落点地形：坑 / 墙
    const i64 lx = M.x + (a.mx * step_land) / 1000, ly = M.y + (a.my * step_land) / 1000;
    const i64 c1 = cell_type(gi, lx, ly, lt);
    f[k++] = c1 == 1 ? 1.0f : 0.0f;
    f[k++] = c1 == -1 ? 1.0f : 0.0f;
    // 身边 1.2 米内有没有坑（被踢下坑的风险）
    {
        int pits = 0;
        for (int d = 0; d < 8; ++d) {
            static const int ddx[8] = {1, 1, 0, -1, -1, -1, 0, 1};
            static const int ddy[8] = {0, 1, 1, 1, 0, -1, -1, -1};
            if (cell_type(gi, M.x + ddx[d] * 1200, M.y + ddy[d] * 1200, o.t) == 1) ++pits;
        }
        f[k++] = float(pits) / 8.0f;
    }
    f[k++] = float(M.expose > 0 ? 1 : 0);
    f[k++] = float(F.vis ? 1 : 0);
    f[k++] = float((M.st == S_FREE) ? 1 : 0);
    f[k++] = float((F.st == S_FREE && FD.st == D_HAND) ? 1 : 0);
    f[k++] = float(M.st == S_RECALL ? 1 : 0);
    f[k++] = float(ilen(FD.x - F.x, FD.y - F.y)) / 7200.0f;
    f[k++] = float(o.n == 2 ? 1 : 0);
    geom(o, seat, a, f, k);
    while (k < NF) f[k++] = 0.0f;
}

// —— 几何特征：候选走位与"对手飞镖预测轨迹"的最近距离
inline i64 dart_speed_at(const dart::Dart& d, int k) {
    using namespace dart;
    i64 s = ilen(d.vx, d.vy);
    if (s < 1) s = 1;
    if (d.st == D_OUT) {
        s -= 50 * k;
        if (s < 200) s = 200;
    } else {
        s += 80 * k;
        if (s > 900) s = 900;
    }
    return s;
}
inline void dart_pos_at(const dart::Dart& d, int k, i64& x, i64& y) {
    using namespace dart;
    x = d.x;
    y = d.y;
    i64 vx = d.vx, vy = d.vy;
    for (int i = 0; i < k; ++i) {
        const i64 s = dart_speed_at(d, i);
        const i64 l = ilen(vx, vy);
        if (l < 1) break;
        x += vx * s / l;
        y += vy * s / l;
    }
}

inline void geom(const dart::Obs& o, int seat, const dart::Action& a, float* f, int& k) {
    using namespace dart;
    const Player& M = o.p[seat];
    const Dart& FD = o.d[1 - seat];
    i64 mv = 250;
    if (a.act == A_DASH) mv = 750;
    else if (a.act != A_NONE) mv = 125;
    const i64 ml = ilen(a.mx, a.my);
    const i64 ux = ml ? a.mx * 1000 / ml : 0, uy = ml ? a.my * 1000 / ml : 0;
    i64 best = 1LL << 60;
    int bestk = 0;
    for (int kk = 1; kk <= 14; ++kk) {
        i64 dx, dy;
        dart_pos_at(FD, kk, dx, dy);
        const i64 px = M.x + ux * mv * kk / 1000, py = M.y + uy * mv * kk / 1000;
        const i64 dd = ilen(px - dx, py - dy);
        if (dd < best) { best = dd; bestk = kk; }
    }
    f[k++] = float(best) / 1000.0f;
    f[k++] = float(bestk) / 12.0f;
    f[k++] = float(dart_speed_at(FD, 0)) / 900.0f;
    f[k++] = FD.st == D_OUT ? 1.0f : 0.0f;
    {
        const i64 rx = M.x - FD.x, ry = M.y - FD.y;
        const i64 rl = ilen(rx, ry);
        f[k++] = rl > 1 ? float((FD.vx * rx + FD.vy * ry) / rl) / 900.0f : 0.0f;
    }
}

// 从"重建世界"（bot 把 4 步前推到现在）直接取特征：比延迟观察更接近真值
inline void make_from_game(const dart::GameInfo& gi, const dart::Game& g, int seat,
                           const dart::Action& a, float* f) {
    dart::Obs o;
    o.t = g.t;
    o.n = g.n;
    o.seat = seat;
    for (int k = 0; k < g.n; ++k) {
        o.p[k] = g.p[k];
        o.d[k] = g.d[k];
    }
    make(gi, o, seat, a, f);
}

}  // namespace feat
