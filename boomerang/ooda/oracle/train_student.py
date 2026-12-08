#!/usr/bin/env python3
"""Train the candidate-reranking student from coach dumps (listwise ranking loss).

Dump format (coach.cpp, COACH_DUMP=path.<pid>.txt):
  G <seed> <seat>
  D <n> <chosen> [<NF floats> <status> <steps>] * n

Usage:
  python3 train_student.py --dumps "/tmp/lab4.txt.*.txt" --out /tmp/student.npz
"""
import argparse
import glob
import numpy as np

NF = 42


def parse(pattern):
    games = []
    for path in sorted(glob.glob(pattern)):
        seed = seat = None
        for ln in open(path):
            w = ln.split()
            if not w:
                continue
            if w[0] == 'G':
                seed, seat = int(w[1]), int(w[2])
            elif w[0] == 'D':
                try:
                    n, chosen = int(w[1]), int(w[2])
                    v = np.array([float(x) for x in w[3:]], dtype=np.float32)
                except ValueError:
                    continue
                if v.size != n * (NF + 2):
                    continue
                v = v.reshape(n, NF + 2)
                games.append(dict(key=(seed, seat), X=v[:, :NF], y=v[:, NF], chosen=chosen))
    return games


class MLP:
    def __init__(self, dims, rng):
        self.W = [rng.normal(0, np.sqrt(2.0 / dims[i]), (dims[i], dims[i + 1]))
                  for i in range(len(dims) - 1)]
        self.b = [np.zeros(dims[i + 1]) for i in range(len(dims) - 1)]

    def forward(self, X):
        acts = [X]
        for i in range(len(self.W)):
            z = acts[-1] @ self.W[i] + self.b[i]
            acts.append(np.tanh(z) if i < len(self.W) - 1 else z)
        return acts


def train(games, hidden, epochs, lr, seed=0, temp=1.0):
    rng = np.random.default_rng(seed)
    mu = np.concatenate([g['X'] for g in games]).mean(0)
    sd = np.concatenate([g['X'] for g in games]).std(0) + 1e-6
    nmax = max(len(g['y']) for g in games)
    m = MLP([NF] + hidden + [1], rng)
    # Adam 状态
    mW = [np.zeros_like(w) for w in m.W]
    vW = [np.zeros_like(w) for w in m.W]
    mb = [np.zeros_like(b) for b in m.b]
    vb = [np.zeros_like(b) for b in m.b]
    b1, b2, eps = 0.9, 0.999, 1e-8
    best = None
    for ep in range(1, epochs + 1):
        order = rng.permutation(len(games))
        tot = 0.0
        for s in range(0, len(order), 32):
            batch = [games[i] for i in order[s:s + 32]]
            B = len(batch)
            X = np.zeros((B, nmax, NF), np.float32)
            mask = np.zeros((B, nmax), np.float32)
            tgt = np.zeros((B, nmax), np.float32)
            for k, g in enumerate(batch):
                n = len(g['y'])
                X[k, :n] = (g['X'] - mu) / sd
                mask[k, :n] = 1
                y = g['y'] / 2.0
                w = np.exp((y - y.max()) / temp)
                tgt[k, :n] = w / w.sum()
            acts = m.forward(X.reshape(B * nmax, NF))
            sc = acts[-1].reshape(B, nmax)
            sc = np.where(mask > 0, sc, -1e9)
            sc = sc - sc.max(1, keepdims=True)
            p = np.exp(sc) * mask
            p = p / np.maximum(p.sum(1, keepdims=True), 1e-9)
            loss = -np.sum(tgt * np.log(np.maximum(p, 1e-9))) / B
            tot += loss
            ds = (p - tgt) / B
            ds = ds.reshape(B * nmax, 1)
            gW = [None] * len(m.W)
            gb = [None] * len(m.b)
            gg = ds
            for i in range(len(m.W) - 1, -1, -1):
                gW[i] = acts[i].T @ gg + 1e-4 * m.W[i]
                gb[i] = gg.sum(0)
                if i > 0:
                    gg = (gg @ m.W[i].T) * (1 - acts[i] ** 2)
            for i in range(len(m.W)):
                mW[i] = b1 * mW[i] + (1 - b1) * gW[i]
                vW[i] = b2 * vW[i] + (1 - b2) * gW[i] ** 2
                mb[i] = b1 * mb[i] + (1 - b1) * gb[i]
                vb[i] = b2 * vb[i] + (1 - b2) * gb[i] ** 2
                m.W[i] -= lr * (mW[i] / (1 - b1 ** ep)) / (np.sqrt(vW[i] / (1 - b2 ** ep)) + eps)
                m.b[i] -= lr * (mb[i] / (1 - b1 ** ep)) / (np.sqrt(vb[i] / (1 - b2 ** ep)) + eps)
        if ep % 20 == 0:
            print(f'  ep {ep} loss {tot / max(1, (len(order) + 31) // 32):.4f}', flush=True)
    return m, mu, sd


def evaluate(m, mu, sd, games):
    agree = tot = 0
    ch_tot = ch_agree = 0
    die_tot = die_surv = 0
    base_surv_pick_die = base_surv = 0
    for g in games:
        X = (g['X'] - mu) / sd
        sc = m.forward(X)[-1][:, 0]
        pick = int(np.argmax(sc))
        tot += 1
        agree += int(pick == g['chosen'])
        if g['chosen'] != 0:
            ch_tot += 1
            ch_agree += int(pick == g['chosen'])
        y = g['y']
        if y[0] == -2:
            die_tot += 1
            if y[pick] > -2:
                die_surv += 1
        else:
            base_surv += 1
            if y[pick] == -2:
                base_surv_pick_die += 1
    return dict(agree=agree / max(1, tot), ch=(ch_agree, ch_tot),
                die_tot=die_tot, die_surv=die_surv,
                base_surv=base_surv, base_surv_pick_die=base_surv_pick_die)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dumps', required=True)
    ap.add_argument('--out', default='/tmp/student.npz')
    ap.add_argument('--hidden', default='48,24')
    ap.add_argument('--epochs', type=int, default=200)
    ap.add_argument('--lr', type=float, default=3e-3)
    ap.add_argument('--temp', type=float, default=1.0)
    ap.add_argument('--holdout', type=float, default=0.25)
    args = ap.parse_args()

    games = parse(args.dumps)
    keys = sorted(set(g['key'] for g in games))
    print(f'{len(games)} decisions / {len(keys)} games')
    rng = np.random.default_rng(7)
    rng.shuffle(keys)
    nhold = max(1, int(len(keys) * args.holdout))
    hold = set(keys[:nhold])
    tr = [g for g in games if g['key'] not in hold]
    va = [g for g in games if g['key'] in hold]
    hidden = [int(x) for x in args.hidden.split(',')]
    m, mu, sd = train(tr, hidden, args.epochs, args.lr, temp=args.temp)
    def show(tag, r):
        print(f'{tag}: agree {r["agree"]:.3f}  changed {r["ch"][0]}/{r["ch"][1]}  '
              f'base-dies {r["die_tot"]} -> student survives {r["die_surv"]} '
              f'({r["die_surv"]/max(1,r["die_tot"]):.2f})  '
              f'base-survives {r["base_surv"]} -> student dies {r["base_surv_pick_die"]}')
    show('holdout', evaluate(m, mu, sd, va))
    show('train  ', evaluate(m, mu, sd, tr))
    np.savez(args.out, mu=mu, sd=sd,
             **{f'W{i}': m.W[i] for i in range(len(m.W))},
             **{f'b{i}': m.b[i] for i in range(len(m.b))})
    print('saved', args.out)


if __name__ == '__main__':
    main()
