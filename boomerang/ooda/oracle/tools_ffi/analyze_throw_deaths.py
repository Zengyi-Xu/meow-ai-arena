#!/usr/bin/env python3
# ADC-3 投掷死亡归因分析（纯标准库，流式读；argv[1]=混合日志）
import sys, json, re

PHASES = ["蓄势1", "蓄势2", "出镖", "后摇1", "后摇2"]
WIN    = 4          # committed 窗口 [t, t+4) = S_THROW 2 步 + S_THROWN 2 步
NEAR   = 720.0      # body_r + dart_r
SCAN   = (-1, 8)    # 相位扫描范围（含后摇2 外沿，超出记"窗口外"）

REL_RE = re.compile(r"DG REL t=(\d+) thr=(\d+)")
RES_RE = re.compile(r"DG RES t=(\d+) thr=(\d+) dur=(\d+) hit=(\d+)")
MIND_RE = re.compile(r"minD=([-+0-9.eE]+)")
E_RE = re.compile(r"e([01])=([^ ]+(?: [^ =]+)?)")


def nums(s):
    out = []
    for tok in str(s).replace(",", " ").split():
        try:
            out.append(float(tok))
        except ValueError:
            pass
    return out


def pos(r):
    p = r.get("o_pos")
    if isinstance(p, dict):
        p = list(p.values())
    return nums(p) if isinstance(p, (list, tuple)) else nums(p)


def gi(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def main():
    if len(sys.argv) < 2:
        print("usage: adc3.py <mixed.log>")
        return
    segs, order, rels, ress = {}, [], [], []
    with open(sys.argv[1], "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:                                   # 流式
            ln = raw.strip()
            if not ln:
                continue
            if ln.startswith("P1 "):
                ln = ln[3:]
            if ln[0] == "{":
                try:
                    j = json.loads(ln)
                except Exception:
                    continue
                k = (j.get("seed"), j.get("ep"))
                if k not in segs:
                    segs[k] = []
                    order.append(k)
                segs[k].append(j)
            elif "DG REL" in ln:
                m = REL_RE.search(ln)
                if m:
                    e = {}
                    for mm in E_RE.finditer(ln):
                        v = nums(mm.group(2))
                        if v:
                            e[int(mm.group(1))] = v
                    rels.append((int(m.group(1)), int(m.group(2)), e))
            elif "DG RES" in ln:
                m = RES_RE.search(ln)
                if m:
                    d = MIND_RE.search(ln)
                    ress.append((int(m.group(1)), int(m.group(2)),
                                 gi(m.group(4)), float(d.group(1)) if d else None))

    ref = next((r[2] for r in rels if 0 in r[2] and 1 in r[2]), None)
    tot_throw = tot_seg = deaths = astra_d = selfharm = 0
    phase = {p: 0 for p in PHASES}
    phase["窗口外"] = 0
    multi = {0: 0, 1: 0, 2: 0}
    per_seg = []

    for k in order:
        rows = sorted(segs[k], key=lambda r: gi(r.get("tick")) or 0)
        tk = [gi(r.get("tick")) for r in rows]
        tset = set(tk)
        idx = {t: i for i, t in enumerate(tk)}
        spawn = pos(rows[0]) if rows else []
        seat = 0
        if ref and spawn:
            d0 = sum((a - b) ** 2 for a, b in zip(spawn, ref[0]))
            d1 = sum((a - b) ** 2 for a, b in zip(spawn, ref[1]))
            seat = 0 if d0 <= d1 else 1
        throws = []
        for i, r in enumerate(rows):
            if gi(r.get("o_act")) != 1:
                continue
            # 交叉验证：出手后 3 步内 o_dart 变为 1(D_OUT) 才算 accepted
            fut = [rows[q].get("o_dart") for q in range(i, min(len(rows), i + 4))]
            if 1 not in fut:
                continue
            throws.append(tk[i])
        st = 0
        for t in throws:
            st += 1
            tot_throw += 1
            win = set(range(t, t + WIN))
            ar = [x for x in rels if x[1] == 1 and x[0] in win]
            ares = [x for x in ress if x[1] == 1]
            hit = [x for x in ares if x[0] in win and x[2] == seat]
            for x in ares:
                off = x[0] - t
                if not (SCAN[0] <= off <= SCAN[1]):
                    continue
                if x[2] == seat or (x[3] is not None and x[3] < NEAR):
                    phase[PHASES[off] if 0 <= off < len(PHASES) else "窗口外"] += 1
            multi[min(len(ar), 2)] += 1
            died = bool(hit)
            if not died:                                # 流中断 / 出生点重开
                for w in win:
                    if w not in tset:
                        died = True
                        break
                if not died and spawn:
                    for w in win:
                        i = idx.get(w)
                        if i is not None and pos(rows[i]) == spawn:
                            died = True
                            break
            if died:
                deaths += 1
                if hit:
                    astra_d += 1
                else:
                    selfharm += 1
        per_seg.append((k, len(throws), st))

    print("=== ADC-3 投掷死亡归因 ===")
    print("分母: 局数=%d 总投掷(accepted A_THROW)=%d 每局出手=%.2f (min=%d max=%d)" % (
        tot_seg, tot_throw, (tot_throw / tot_seg) if tot_seg else 0.0,
        min([p[1] for p in per_seg] or [0]), max([p[1] for p in per_seg] or [0])))
    print("per-throw 死亡率: %d/%d = %.2f%% (astra命中 %d, 自伤 %d)" % (
        deaths, tot_throw, 100.0 * deaths / tot_throw if tot_throw else 0.0, astra_d, selfharm))
    print("相位分布: " + " ".join("%s=%d" % (p, phase[p]) for p in PHASES + ["窗口外"]))
    print("多发判定(窗口内 astra 在飞): 0支=%d 1支=%d ≥2支=%d" % (multi[0], multi[1], multi[2]))
    print("自伤死: %d 次" % selfharm)
    for k, n, s in per_seg[:8]:
        print("  seg seed=%s ep=%s 出手=%d 死亡=%d" % (k[0], k[1], n, s))
    if len(per_seg) > 8:
        print("  ... 其余 %d 局省略" % (len(per_seg) - 8))


if __name__ == "__main__":
    main()
