#!/usr/bin/env python3
# ADC-3 v2 投掷死亡归因（K2.8 直写）：分母/相位/多发/自伤 四问
# 输入：argv[1]=P1+DARTLOG stderr 流；argv[2]=stdout 流（DEATH/GAME 行）
import sys, json, re
from collections import defaultdict

WIN = 4  # S_THROW 2 + S_THROWN 2
REL_RE = re.compile(r"DG REL t=(\d+) thr=(\d+) x=(-?\d+) y=(-?\d+) vx=(-?\d+) vy=(-?\d+)")
RES_RE = re.compile(r"DG RES t=(\d+) thr=(\d+) dur=(-?\d+) hit=(-?\d+)")

def load_stderr(path):
    p1 = defaultdict(list)          # (seg,ep) -> [dict按tick序]
    darts = defaultdict(list)
    cur = None
    seg = 0
    last_ep = -1
    for line in open(path, encoding='utf-8', errors='replace'):
        if line.startswith('P1 '):
            try: j = json.loads(line[3:])
            except Exception: continue
            if j['ep'] < last_ep:      # ep 回绕 = 新一段（seat 切换）
                seg += 1
            last_ep = j['ep']
            k = (seg, j['ep'])
            p1[k].append(j)
            cur = k
        elif line.startswith('DG REL'):
            m = REL_RE.search(line)
            if m and cur: darts[cur].append((int(m[1]), int(m[2]), None,
                                              int(m[3]), int(m[4]), int(m[5]), int(m[6])))
        elif line.startswith('DG RES'):
            m = RES_RE.search(line)
            if m and cur: darts[cur].append((int(m[1]), int(m[2]), int(m[4]), 0,0,0,0))
    return p1, darts

def load_stdout(path):
    # 返回按序的 (winner, [death_rel...])；DEATH 行: "DEATH t 206 rel 0 cause 1 killer 1 ..."
    games = []
    deaths = []
    for line in open(path, encoding='utf-8', errors='replace'):
        if line.startswith('DEATH'):
            p = line.split()
            deaths.append({'t': int(p[2]), 'rel': int(p[4]), 'cause': int(p[6]), 'killer': int(p[8])})
        elif line.startswith('GAME'):
            p = line.split()
            games.append({'winner': int(p[5]), 'deaths': deaths})
            deaths = []
    return games

def main():
    p1, darts = load_stderr(sys.argv[1])
    games = load_stdout(sys.argv[2])
    # 局对齐：stderr 的 (seed,ep) 按序 = stdout 的 GAME 按序
    order = sorted(p1.keys(), key=lambda k: (k[0], k[1]))   # (seg, ep)
    tot_throw = deaths_in = astra_kill = selfharm = 0
    phase = defaultdict(int)
    multi = defaultdict(int)
    seg_report = []
    for idx, k in enumerate(order):
        if idx >= len(games): break
        g = games[idx]
        rows = p1[k]
        seat = 0 if k[0] == 0 else 1   # 段0=seat0, 段1=seat1
        foe = 1 - seat
        # 我方死亡 tick：rel==seat 的 DEATH
        my_death_t = [d['t'] for d in g['deaths'] if d['rel'] == seat]
        dd = darts.get(k, [])
        throws = []
        for i, r in enumerate(rows):
            if r['o_act'] != 1: continue
            fut = [q['o_dart'] for q in rows[i:i+4]]
            if 1 not in fut: continue
            throws.append(r['tick'])
        seg_death = 0
        for t in throws:
            tot_throw += 1
            win = set(range(t, t+WIN))
            in_win_death = any(dt in win for dt in my_death_t)
            # astra 镖杀：RES thr=foe hit=seat 且 tick 在窗口；窗口之后的 hit 属于惩罚到达晚
            kills = [x for x in dd if x[2] is not None and x[1] == foe and x[2] == seat]
            kill_in = any(x[0] in win for x in kills)
            if in_win_death or kill_in:
                deaths_in += 1
                seg_death += 1
                if kill_in and in_win_death: astra_kill += 1
                elif kill_in: astra_kill += 1   # RES 命中即算 astra（引擎判定权威）
                else: selfharm += 1
                # 相位：死亡 tick（或首个命中 tick）相对 t
                dt = next((x for x in my_death_t if x in win), kills[0][0] if kills else t)
                ph = dt - t
                phase[ph if 0 <= ph < 5 else 99] += 1
                nflying = sum(1 for x in dd if x[2] is None and x[1] == foe and x[0] in win)
                multi[min(nflying, 2)] += 1
        seg_report.append((k, len(throws), seg_death, g['winner'] == seat))
    print(f'局数={len(seg_report)} 总出手={tot_throw} 出手即死(窗口内)={deaths_in} ({deaths_in/max(tot_throw,1)*100:.1f}%)')
    print(f'  其中 astra 镖杀={astra_kill} 自伤(坑/砍)={selfharm}')
    print(f'相位分布: ' + ' '.join(f'{k}tick:{v}' for k, v in sorted(phase.items())))
    print(f'窗口内 astra 在飞镖数: ' + ' '.join(f'{k}支:{v}' for k, v in sorted(multi.items())))
    w = sum(1 for s in seg_report if s[3]); print(f'我方胜率={w}/{len(seg_report)} = {w/max(len(seg_report),1)*100:.1f}%')
    nz = [s for s in seg_report if s[1] > 0]
    print(f'有出手的局: {len(nz)}，其中窗口内死: {sum(1 for s in nz if s[2]>0)}，胜率 {sum(1 for s in nz if s[3])*100/max(len(nz),1):.0f}%')

if __name__ == '__main__':
    main()
