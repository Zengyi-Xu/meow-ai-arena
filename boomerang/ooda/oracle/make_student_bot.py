#!/usr/bin/env python3
"""Build player_student.cpp = player.cpp + student reranker (features + MLP weights).

Usage: python3 make_student_bot.py <student.npz> [out.cpp]
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "player_recon.cpp"


def main():
    npz = sys.argv[1]
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE.parent / "player_student.cpp"
    block = subprocess.run([sys.executable, str(HERE / "export_student.py"), npz],
                           capture_output=True, text=True, check=True).stdout
    src = SRC.read_text()

    code = """
// ================= student reranker (auto-generated) =================
// 输入是 Obs（部署时只有延迟观察），输出候选动作分数；只在"对手镖在天上"时接管。
// 训练标签来自 oracle/coach.cpp 的真实对手 120 步前瞻。
namespace stu {
using namespace dart;
""" + block + """
inline void srot(i64 x, i64 y, int deg, i64& ox, i64& oy) {
    const double a = deg * 3.14159265358979323846 / 180.0;
    const double c = std::cos(a), s = std::sin(a);
    ox = i64(std::llround(double(x) * c - double(y) * s));
    oy = i64(std::llround(double(x) * s + double(y) * c));
}
inline bool ssame(const Action& a, const Action& b) {
    return a.act == b.act && a.mx == b.mx && a.my == b.my && a.ax == b.ax && a.ay == b.ay;
}
inline void sadd(std::vector<Action>& v, const Action& a) {
    if (a.mx == 0 && a.my == 0 && a.act == 0) return;
    for (const Action& b : v) if (ssame(a, b)) return;
    v.push_back(a);
}
inline std::vector<Action> scands(const Obs& o, int seat, const Action& base) {
    std::vector<Action> v;
    v.reserve(16);
    sadd(v, base);
    const Player& P = o.p[seat];
    if (P.st == S_FREE) {
        for (int deg : {30, -30, 60, -60, 100, -100, 150, -150}) {
            Action a = base;
            if (a.mx || a.my) { srot(base.mx, base.my, deg, a.mx, a.my); sadd(v, a); }
        }
        if (P.cd == 0 && (base.mx || base.my)) {
            Action d = base; d.act = A_DASH; d.ax = base.mx; d.ay = base.my; sadd(v, d);
            for (int deg : {70, -70}) {
                Action e = base; srot(base.mx, base.my, deg, e.mx, e.my);
                e.act = A_DASH; e.ax = e.mx; e.ay = e.my; sadd(v, e);
            }
        }
        { Action s; sadd(v, s); }
    }
    if (base.act == A_THROW) {
        for (int deg : {4, -4, 9, -9, 16, -16}) {
            Action a = base;
            if (a.ax || a.ay) { srot(base.ax, base.ay, deg, a.ax, a.ay); sadd(v, a); }
        }
        Action no = base; no.act = 0; no.ax = no.ay = 0; sadd(v, no);
    }
    if (base.act == A_MELEE || base.act == A_DASH) {
        Action no = base; no.act = 0; no.ax = no.ay = 0; sadd(v, no);
    }
    return v;
}
inline float sscore(const GameInfo& gi, const Obs& o, int seat, const Action& a, const Game& gn) {
    float f[feat::NF];
    feat::make_from_game(gi, gn, seat, a, f);
    float h0[64], h1[64];
    const int D0 = S_DIMS[0], D1 = S_DIMS[1], D2 = S_DIMS[2];
    for (int j = 0; j < D1; ++j) {
        float s = S_b0[j];
        for (int i = 0; i < D0; ++i) s += (f[i] - S_MU[i]) / S_SD[i] * S_W0[i * D1 + j];
        h0[j] = std::tanh(s);
    }
    for (int j = 0; j < D2; ++j) {
        float s = S_b1[j];
        for (int i = 0; i < D1; ++i) s += h0[i] * S_W1[i * D2 + j];
        h1[j] = std::tanh(s);
    }
    float s = S_b2[0];
    for (int i = 0; i < D2; ++i) s += h1[i] * S_W2[i];
    return s;
}
inline Action rerank(const GameInfo& gi, const Obs& o, int seat, const Action& base, const Game& gn) {
    if (int(gi.cfg.mode) != 0 || o.n != 2) return base;
    const Dart& FD = o.d[1 - seat];
    if (!dart_flying(FD.st)) return base;
    if (ilen(FD.x - o.p[seat].x, FD.y - o.p[seat].y) > 5500) return base;
    std::vector<Action> cs = scands(o, seat, base);
    if (cs.size() < 2) return base;
    const float s0 = sscore(gi, o, seat, base, gn);
    int best = -1;
    float bs = s0 + 0.20f;  // 保守：只有明显更好才改
    for (size_t i = 1; i < cs.size(); ++i) {
        const float s = sscore(gi, o, seat, cs[i], gn);
        if (s > bs) { bs = s; best = int(i); }
    }
    return best < 0 ? base : cs[size_t(best)];
}
}  // namespace stu
// =====================================================================
"""
    marker = "namespace pro {"
    assert marker in src
    src = src.replace(marker, code + "\n" + marker, 1)
    old = "        Action out = think(o);"
    assert old in src
    src = src.replace(old, "        Action out = think(o);\n        if (P.student) out = stu::rerank(*gi, o, me, out, gnow);")
    # 加开关 + 让 student 包能 include 到 feat.h
    src = src.replace("    int dash_pen = 25000;", "    int student = 1;      // 1 = 学生重排候选（只否定向以外）\n    int dash_pen = 25000;", 1)
    src = src.replace('#include <cmath>', '#include <cmath>\n#include "oracle/feat.h"', 1)
    out.write_text(src)
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
