from pathlib import Path
WS=Path("/Users/xutony99/Documents/deepseek-harness/default-workspace/boomerang/workspace")
src=(WS/"ooda_player.cpp").read_text()
w=open("/tmp/throwpred_data.h").read()
src=src.replace("namespace pro {", w+"\nnamespace pro {",1)
anchor="    bool teacher_predict(const Obs& o, double out[10]) const {"
assert anchor in src
fn='''    double throw_prob(const Obs& o) const {
        const int u = int(o.t) - 4;
        if (u < 7) return 0.0;
        float x[592];
        for (int fr = 0; fr < 8; ++fr) {
            const int s = u - 7 + fr, sl = s & 63;
            if (tfeat_t[sl] != s) return 0.0;
            for (int i = 0; i < 74; ++i) x[fr * 74 + i] = tfeat_hist[sl][i];
        }
        for (int i = 0; i < 592; ++i) x[i] = (x[i] - P_MU[i]) / P_SD[i];
        float h1[128];
        for (int j = 0; j < 128; ++j) {
            float z = P_B1[j];
            for (int i = 0; i < 592; ++i) z += x[i] * P_W1[i * 128 + j];
            h1[j] = z > 0 ? z : 0;
        }
        float h2[64];
        for (int j = 0; j < 64; ++j) {
            float z = P_B2[j];
            for (int i = 0; i < 128; ++i) z += h1[i] * P_W2[i * 64 + j];
            h2[j] = z > 0 ? z : 0;
        }
        float z = P_B3[0];
        for (int i = 0; i < 64; ++i) z += h2[i] * P_W3[i];
        return 1.0 / (1.0 + std::exp(-double(z)));
    }
'''
src=src.replace(anchor, fn+anchor, 1)
src=src.replace("    int use_teacher = 1;","    int use_teacher = 1;\n    int dodge_w = 0;   // 预测到对手要扔镖时，横移的权重（0=关）\n    int dodge_th_x100 = 20;  // 概率阈值（百分比）",1)
anchor2="""            sc += far ? align * 3 : align;"""
assert anchor2 in src
dodge='''            sc += far ? align * 3 : align;
            if (P.dodge_w && tgt >= 0 && o.n == 2) {
                const double pth = throw_prob(o);
                if (pth * 100.0 >= P.dodge_th_x100) {
                    const i64 rx = nowX[tgt] - Me.x, ry = nowY[tgt] - Me.y, rl = imax(i64(1), ilen(rx, ry));
                    const i64 tang = (c.mx * ry - c.my * rx) / rl;
                    sc += i64(P.dodge_w * pth * iabs(tang) / 1000);
                }
            }'''
src=src.replace(anchor2, dodge, 1)
src=src.replace("int dodge_w = 0;","int dodge_w = 5000;",1)
Path(WS/"var_dodge.cpp").write_text(src)
print("generated",len(src))
