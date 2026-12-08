#!/usr/bin/env python3
"""Train the hidden-throw detector + dart locator from sim dump data."""
import glob
import numpy as np

NF = 20

rows = []
for p in glob.glob('/tmp/hid_*.txt'):
    for ln in open(p):
        w = ln.split()
        if len(w) != NF + 5:
            continue
        rows.append([float(x) for x in w])
A = np.array(rows, dtype=np.float32)
X, y = A[:, :NF], A[:, NF].astype(np.int64)
dx, dy, vx, vy = A[:, NF+1], A[:, NF+2], A[:, NF+3], A[:, NF+4]
print('samples', len(X), 'positive', y.sum(), f'{y.mean()*100:.2f}%')

# 按局划分：用行的顺序近似（文件是按局写入的），按 80/20 切
n = len(X)
split = int(n * 0.8)
rng = np.random.default_rng(0)
idx = rng.permutation(n)
tr, va = idx[:split], idx[split:]
mu = X[tr].mean(0); sd = X[tr].std(0) + 1e-6
Xtr = (X[tr] - mu) / sd; Xva = (X[va] - mu) / sd


def train_mlp(Xtr, ytr, hidden=32, epochs=60, lr=3e-3, pos_w=8.0):
    rng = np.random.default_rng(1)
    W1 = rng.normal(0, np.sqrt(2/NF), (NF, hidden)).astype(np.float32)
    b1 = np.zeros(hidden, np.float32)
    W2 = rng.normal(0, np.sqrt(2/hidden), (hidden, 1)).astype(np.float32)
    b2 = np.zeros(1, np.float32)
    sw = np.where(ytr > 0, pos_w, 1.0).astype(np.float32)
    for ep in range(epochs):
        h = np.tanh(Xtr @ W1 + b1)
        z = (h @ W2 + b2)[:, 0]
        p = 1 / (1 + np.exp(-z))
        g = (p - ytr) * sw / len(z)
        gW2 = h.T @ g[:, None]
        gb2 = g.sum()[None]
        gh = (g[:, None] @ W2.T) * (1 - h * h)
        gW1 = Xtr.T @ gh
        gb1 = gh.sum(0)
        for W, G in ((W1, gW1), (W2, gW2)):
            W -= lr * G
        b1 -= lr * gb1; b2 -= lr * gb2
    return W1, b1, W2, b2


W1, b1, W2, b2 = train_mlp(Xtr, y[tr])
def pred(Xb):
    h = np.tanh(Xb @ W1 + b1)
    return 1 / (1 + np.exp(-(h @ W2 + b2)[:, 0]))

pv = pred(Xva)
yv = y[va]
order = np.argsort(-pv)
# AUC
pos = pv[yv == 1]; neg = pv[yv == 0]
auc = (pos[:, None] > neg[None, :]).mean()
print(f'holdout AUC {auc:.3f}')
for thr in (0.30, 0.40, 0.50, 0.60):
    sel = pv >= thr
    if sel.sum() == 0: continue
    prec = (yv[sel] == 1).mean()
    rec = (yv[sel] == 1).sum() / max(1, (yv == 1).sum())
    print(f'  thr {thr}: precision {prec:.3f} recall {rec:.3f} coverage {sel.mean()*100:.1f}%')

# 位置回归（只对正样本）
pos_idx = np.where(y == 1)[0]
tridx = np.intersect1d(pos_idx, tr)
vaidx = np.intersect1d(pos_idx, va)
def train_reg(Xb, Yb, hidden=32, epochs=200, lr=3e-3):
    rng = np.random.default_rng(2)
    W1 = rng.normal(0, np.sqrt(2/NF), (NF, hidden)).astype(np.float32)
    b1 = np.zeros(hidden, np.float32)
    W2 = rng.normal(0, np.sqrt(2/hidden), (hidden, 2)).astype(np.float32)
    b2 = np.zeros(2, np.float32)
    for ep in range(epochs):
        h = np.tanh(Xb @ W1 + b1)
        z = h @ W2 + b2
        g = (z - Yb) * 2 / len(z)
        gW2 = h.T @ g; gb2 = g.sum(0)
        gh = (g @ W2.T) * (1 - h * h)
        gW1 = Xb.T @ gh; gb1 = gh.sum(0)
        W1 -= lr * gW1; W2 -= lr * gW2; b1 -= lr * gb1; b2 -= lr * gb2
    return W1, b1, W2, b2

Y = np.stack([dx, dy], 1) / 7200.0
R1, rb1, R2, rb2 = train_reg(Xtr[tridx] if False else (X[tridx]-mu)/sd, Y[tridx])
hv = np.tanh((X[vaidx]-mu)/sd @ R1 + rb1)
pv2 = hv @ R2 + rb2
err = np.linalg.norm((pv2 - Y[vaidx]) * 7200.0, axis=1)
print(f'locator median err {np.median(err):.0f} mm, mean {err.mean():.0f} mm')

np.savez('/tmp/hidden_model.npz', mu=mu, sd=sd, W1=W1, b1=b1, W2=W2, b2=b2,
         R1=R1, rb1=rb1, R2=R2, rb2=rb2)
print('saved /tmp/hidden_model.npz')
