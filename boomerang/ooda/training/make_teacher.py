from pathlib import Path
WS=Path("/Users/xutony99/Documents/deepseek-harness/default-workspace/boomerang/ooda")
src=(WS/"player.cpp").read_text()
w=open("/tmp/teacher_data.h").read()
# 1. insert weights before namespace pro
anchor="namespace pro {"
assert anchor in src
src=src.replace(anchor, w+"\n"+anchor, 1)
# 2. feature builder (namespace pro, before struct Params)
anchor2="struct Params {"
assert anchor2 in src
fb='''// 教师模型的特征帧（必须和训练时完全一致）
inline void tframe(float* f, const dart::Player& P, const dart::Dart& D,
                   const dart::Player& Me, const dart::Player& Foe) {
    f[0] = float(P.x) / 20000.0f; f[1] = float(P.y) / 20000.0f;
    f[2] = float(P.vx) / 900.0f;  f[3] = float(P.vy) / 900.0f;
    f[4] = float(std::hypot(double(P.vx), double(P.vy))) / 900.0f;
    const double face = double(P.face) / 36000.0 * 6.283185307179586;
    f[5] = float(std::sin(face)); f[6] = float(std::cos(face));
    f[7] = float(P.timer) / 12.0f; f[8] = float(P.cd) / 20.0f;
    for (int i = 0; i < 11; ++i) f[9 + i] = (P.st == i) ? 1.0f : 0.0f;
    for (int i = 0; i < 7; ++i) f[20 + i] = (D.st == i) ? 1.0f : 0.0f;
    f[27] = float(D.x) / 20000.0f; f[28] = float(D.y) / 20000.0f;
    f[29] = float(D.vx) / 900.0f;  f[30] = float(D.vy) / 900.0f;
    f[31] = float(D.left) / 7200.0f; f[32] = float(D.age) / 20.0f;
    f[33] = float(Foe.x - Me.x) / 20000.0f; f[34] = float(Foe.y - Me.y) / 20000.0f;
    f[35] = float(Foe.vx - Me.vx) / 900.0f; f[36] = float(Foe.vy - Me.vy) / 900.0f;
}
'''
src=src.replace(anchor2, fb+anchor2, 1)
# 3. Core members + predict
anchor3="    i64 obs_vx[MAXP][64], obs_vy[MAXP][64], obs_t[MAXP][64];  // 观察到的对手速度历史（环形）"
assert anchor3 in src
mem='''    i64 obs_vx[MAXP][64], obs_vy[MAXP][64], obs_t[MAXP][64];  // 观察到的对手速度历史（环形）
    float tfeat_hist[64][74];
    i64 tfeat_t[64];
    bool teacher_predict(const Obs& o, double out[10]) const {
        const int u = int(o.t) - 4;
        if (u < 7) return false;
        float x[592];
        for (int fr = 0; fr < 8; ++fr) {
            const int s = u - 7 + fr, sl = s & 63;
            if (tfeat_t[sl] != s) return false;
            for (int i = 0; i < 74; ++i) x[fr * 74 + i] = tfeat_hist[sl][i];
        }
        for (int i = 0; i < 592; ++i) x[i] = (x[i] - T_MU[i]) / T_SD[i];
        float h1[256];
        for (int j = 0; j < 256; ++j) {
            float z = T_B1[j];
            for (int i = 0; i < 592; ++i) z += x[i] * T_W1[i * 256 + j];
            h1[j] = z > 0 ? z : 0;
        }
        float h2[128];
        for (int j = 0; j < 128; ++j) {
            float z = T_B2[j];
            for (int i = 0; i < 256; ++i) z += h1[i] * T_W2[i * 128 + j];
            h2[j] = z > 0 ? z : 0;
        }
        for (int j = 0; j < 10; ++j) {
            float z = T_B3[j];
            for (int i = 0; i < 128; ++i) z += h2[i] * T_W3[i * 10 + j];
            out[j] = z;
        }
        return true;
    }'''
src=src.replace(anchor3, mem, 1)
# 4. params
anchor4="    int throw_err = 0;"
assert anchor4 in src
src=src.replace(anchor4, "    int use_teacher = 0;  // 1 = 用教师模型预测对手 5 步后的位置来瞄\n"+anchor4, 1)
# 5. decide hook
anchor5="""        myp[o.t % HB] = Me;
        myd[o.t % HB] = o.my_dart();"""
assert anchor5 in src
hook='''        myp[o.t % HB] = Me;
        myd[o.t % HB] = o.my_dart();
        if (P.use_teacher && int(cf.mode) == 0 && o.n == 2 && o.t >= 4) {
            const int u = int(o.t) - 4, foe = 1 - me;
            if (foe >= 0 && foe < o.n) {
                const Player& M = myp[u % HB];
                const Dart& MD = myd[u % HB];
                float* f = tfeat_hist[u & 63];
                tframe(f, M, MD, M, o.p[foe]);
                tframe(f + 37, o.p[foe], o.d[foe], M, o.p[foe]);
                tfeat_t[u & 63] = u;
            }
        }'''
src=src.replace(anchor5, hook, 1)
# 6. aim override
anchor6="""                    const i64 ba = iatan2(ly - Me.y, lx - Me.x);"""
assert anchor6 in src
aim='''                    if (P.use_teacher && int(cf.mode) == 0 && o.n == 2 && who == 1 - me && o.p[who].vis) {
                        double out[10];
                        if (teacher_predict(o, out)) {
                            const int kk = dNow > 3000 ? 5 : 4;
                            lx = o.p[who].x + i64(out[2 * (kk - 1)] * 250.0);
                            ly = o.p[who].y + i64(out[2 * (kk - 1) + 1] * 250.0);
                        }
                    }
'''+anchor6
src=src.replace(anchor6, aim, 1)
# default on for the variant
src=src.replace("int use_teacher = 0;","int use_teacher = 1;",1)
# tfeat_t init
src=src.replace("            for (int k = 0; k < MAXP; ++k) pred_t[k] = -1000;",
                "            for (int k = 0; k < MAXP; ++k) pred_t[k] = -1000;\n            for (int k = 0; k < 64; ++k) tfeat_t[k] = -1;",1)
Path("/Users/xutony99/Documents/deepseek-harness/default-workspace/boomerang/workspace/var_teacher.cpp").write_text(src)
print("generated", len(src))
