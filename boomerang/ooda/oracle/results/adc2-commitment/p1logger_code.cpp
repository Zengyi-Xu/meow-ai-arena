// ---- 开关（放在 diag 函数开头，与 dartlog 并列）----
static const bool p1log = std::getenv("P1LOG") && std::atoi(std::getenv("P1LOG"));

// ---- 环形缓冲（放在 diag 函数的 gi 循环内，与 pre/pred/t0 同区域）----
long long hist[8][5];
for (int i = 0; i < 8; ++i) { hist[i][0] = hist[i][1] = hist[i][2] = 0; hist[i][3] = hist[i][4] = 0; }
int p1n = 0;                 // 本局已 step 次数
double p1home_x = 0.0, p1home_y = 0.0;
bool p1home_set = false;
```

```cpp
// ---- P1 每 tick 日志（放在 d.g.step(acts) 之后，与 DARTLOG 块同区域）----
if (p1log) {
    const int os = 1 - seat;

    // 我方（seat）step 后真值
    const double my_x = d.g.p[seat].x, my_y = d.g.p[seat].y;
    const long long my_st = d.g.p[seat].st;
    const long long my_cd = d.g.p[seat].cd;
    const long long my_act = (long long)acts[seat].act;
    const long long my_dart = d.g.d[seat].st;

    // 对手 step 后真值
    const double op_x = d.g.p[os].x, op_y = d.g.p[os].y;
    const double op_vx = d.g.p[os].vx, op_vy = d.g.p[os].vy;
    const long long op_st = d.g.p[os].st;
    const int op_dash_pre = (op_st == 7) ? 1 : 0;

    // 对手出生点近似：本局第一步的 a_true_pos
    if (!p1home_set) { p1home_x = op_x; p1home_y = op_y; p1home_set = true; }

    // 对手观察值：模拟 DELAY=4，取 4 步前的快照
    const int oi = (p1n >= 4) ? ((p1n - 4) & 7) : -1;
    const bool have_obs = (oi >= 0);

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
        have_obs ? std::to_string(hist[oi][2]).c_str() : "null",
        have_obs ? (std::string(std::to_string(hist[oi][0])) + "," + std::to_string(hist[oi][1])).c_str() : "null",
        dist, home_d);

    // 本步末尾：右移写入当前对手快照
    for (int i = 7; i > 0; --i) {
        hist[i][0] = hist[i-1][0];
        hist[i][1] = hist[i-1][1];
        hist[i][2] = hist[i-1][2];
        hist[i][3] = hist[i-1][3];
        hist[i][4] = hist[i-1][4];
    }
    hist[0][0] = (long long)op_x;
    hist[0][1] = (long long)op_y;
    hist[0][2] = op_st;
    hist[0][3] = (long long)t0;
    hist[0][4] = 0;

    ++p1n;
}
