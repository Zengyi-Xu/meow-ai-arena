# -*- coding: utf-8 -*-
"""只读分析脚本：验证中远距离(4-6m)多提前量(0/+2/+4步)命中假设。
用法: python analyze_leads.py <trace文件...>  （只读，不写任何文件）"""
import sys, math

DART_SPEED = 460.0   # 镖速 mm/步
HIT_R = 250.0        # 命中半径 mm
LEADS = (0, 2, 4)    # 提前量档（步）
BANDS = ((4000, 4500), (4500, 5000), (5000, 5500), (5500, 6000))
# 行内字段索引（v = tick 之后的字段）
IX = dict(mx=1, my=2, ex=12, ey=13, evx=14, evy=15, est=16)


def parse(path):
    """逐行解析 trace，返回字段列表；非法行跳过。"""
    rows = []
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            tk = line.split()
            if len(tk) < 35 or tk[0] != 'S':
                continue
            try:
                rows.append([float(x) for x in tk[2:]])
            except ValueError:
                continue
    return rows


def seg_dist(px, py, ax, ay, bx, by):
    """点 (px,py) 到线段 ab 的距离。"""
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def collect(rows):
    """枚举出手采样点，返回样本列表。"""
    samples, prev = [], None
    for i, v in enumerate(rows):
        tick = int(v[0])
        est = int(v[IX['est']])
        cont = prev is not None and prev[0] == tick - 1 and prev[1] == 0  # 上一 tick 也自由，速度可信
        prev = (tick, est)
        if est != 0 or not cont:
            continue
        mx, my = v[IX['mx']], v[IX['my']]
        ex, ey = v[IX['ex']], v[IX['ey']]
        evx, evy = v[IX['evx']], v[IX['evy']]
        dx, dy = ex - mx, ey - my
        dist = math.hypot(dx, dy)
        if not (4000 <= dist <= 6000):
            continue
        maneuver = False  # 之后 10 步内敌速度大幅改变 => 机动样本
        for j in range(i + 1, min(i + 11, len(rows))):
            if math.hypot(rows[j][IX['evx']] - evx, rows[j][IX['evy']] - evy) > 150:
                maneuver = True
                break
        F = math.ceil(dist / DART_SPEED)          # 飞行步数
        if i + F >= len(rows):                    # 看不到到达时刻的真实位置则弃样
            prev = (tick, est)
            continue
        aex, aey = rows[i + F][IX['ex']], rows[i + F][IX['ey']]  # 敌在 t+F 的真实位置
        hits = {}
        for L in LEADS:
            px, py = ex + evx * L, ey + evy * L  # 提前量 L 的瞄准点
            hits[L] = math.hypot(px - aex, py - aey) <= HIT_R
        band = next(k for k, (a, b) in enumerate(BANDS) if dist < b or k == len(BANDS) - 1)
        samples.append(dict(n=int(rows[0][0] - 0) if False else 0, dist=dist,
                            band=band, maneuver=maneuver, hits=hits))
    return samples


def rate(h, t):
    return '%.1f%%' % (100.0 * h / t) if t else '-'


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    all_s = []
    for path in sys.argv[1:]:
        rows = parse(path)
        ss = collect(rows)
        for s in ss:
            s['n'] = int(rows[0][0]) if rows else 0  # 占位，下面按文件重填
        # 按 trace 行首的 n 归属敌人（取该文件第一行的 n）
        for s in ss:
            s['n'] = int(rows[0][0]) if rows else -1
        all_s.extend(ss)
    N = len(all_s)
    print('# PLAN_RANGED 步骤1 瞄准验证\n')
    print('总采样数: %d\n' % N)
    if N == 0:
        print('无采样点，无法验证假设。')
        return
    # 按敌手 / 距离带分布
    print('## 按敌手分布\n')
    print('| 敌手 n | 采样数 |')
    print('|---|---|')
    for n in sorted(set(s['n'] for s in all_s)):
        print('| %d | %d |' % (n, sum(1 for s in all_s if s['n'] == n)))
    print('\n## 按距离带分布\n')
    print('| 距离带(mm) | 采样数 |')
    print('|---|---|')
    for k, (a, b) in enumerate(BANDS):
        print('| %d-%d | %d |' % (a, b, sum(1 for s in all_s if s['band'] == k)))
    # 各 L 命中率：全体 / 匀速 / 机动
    uni = [s for s in all_s if not s['maneuver']]
    man = [s for s in all_s if s['maneuver']]
    print('\n## 各提前量命中率\n')
    print('| L(步) | 全体 | 仅匀速 | 仅机动 |')
    print('|---|---|---|---|')
    for L in LEADS:
        print('| +%d | %s | %s | %s |' % (
            L,
            rate(sum(1 for s in all_s if s['hits'][L]), N),
            rate(sum(1 for s in uni if s['hits'][L]), len(uni)),
            rate(sum(1 for s in man if s['hits'][L]), len(man))))
    # best-L vs L=0
    best = sum(1 for s in all_s if any(s['hits'][L] for L in LEADS))
    l0 = sum(1 for s in all_s if s['hits'][0])
    gain = 100.0 * (best - l0) / N
    print('\n## best-L 对比\n')
    print('| 指标 | 命中率 |')
    print('|---|---|')
    print('| best-L（任一 L 命中） | %s (%d/%d) |' % (rate(best, N), best, N))
    print('| L=0 | %s (%d/%d) |' % (rate(l0, N), l0, N))
    print('\n结论: best-L 相比 L=0 提升 %.1f 个百分点，%s 5 个百分点门槛。'
          % (gain, '>=' if gain >= 5 else '<'))


if __name__ == '__main__':
    main()
