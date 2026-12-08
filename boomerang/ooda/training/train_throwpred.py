import numpy as np, time
d=np.load("/tmp/throwpred.npz"); X=d["X"]; Y=d["Y"]
N=len(X); rng=np.random.default_rng(4); idx=rng.permutation(N)
tr=idx[:int(N*0.85)]; te=idx[int(N*0.85):]
mu=X[tr].mean(0); sd=X[tr].std(0)+1e-6
Xs=((X-mu)/sd).astype(np.float32)
def init(a,b): return (rng.standard_normal((a,b))*np.sqrt(2.0/a)).astype(np.float32), np.zeros(b,np.float32)
W1,b1=init(592,128); W2,b2=init(128,64); W3,b3=init(64,1)
P=[W1,b1,W2,b2,W3,b3]; M=[np.zeros_like(p) for p in P]; V=[np.zeros_like(p) for p in P]
def fwd(x):
    h1=np.maximum(0,x@W1+b1); h2=np.maximum(0,h1@W2+b2); return h1,h2,h2@W3+b3
def auc(s,y):
    pos=[a for a,b in zip(s,y) if b==1]; neg=[a for a,b in zip(s,y) if b==0]
    if not pos or not neg: return float('nan')
    return sum((p>n)+0.5*(p==n) for p in pos for n in neg)/(len(pos)*len(neg))
for ep in range(30):
    perm=rng.permutation(len(tr))
    for i in range(0,len(tr),1024):
        bi=tr[perm[i:i+1024]]; x=Xs[bi]; y=Y[bi][:,None]
        h1,h2,o=fwd(x)
        p=1/(1+np.exp(-o)); g=(p-y)/len(bi)
        gW3=h2.T@g; gb3=g.sum(0); g2=(g@W3.T)*(h2>0); gW2=h1.T@g2; gb2=g2.sum(0)
        g1=(g2@W2.T)*(h1>0); gW1=x.T@g1; gb1=g1.sum(0)
        for j,(pp,gg) in enumerate(zip(P,[gW1,gb1,gW2,gb2,gW3,gb3])):
            M[j]=0.9*M[j]+0.1*gg; V[j]=0.999*V[j]+0.001*gg*gg
            pp-=1e-3*(M[j]/(1-0.9**(ep+1)))/(np.sqrt(V[j]/(1-0.999**(ep+1)))+1e-8)
    if ep%5==0 or ep==29:
        h1,h2,o=fwd(Xs[te]); p=1/(1+np.exp(-o))[:,0]; y=Y[te]
        print(f"ep {ep} auc {auc(p.tolist(),y.tolist()):.3f} base {y.mean():.3f}",flush=True)
        for th in (0.1,0.2,0.3):
            pred=p>th
            print(f"   th {th}: precision {y[pred].mean() if pred.sum() else 0:.2f} recall {pred[y==1].mean():.2f} coverage {pred.mean():.2f}")
np.savez("/tmp/throwpred_w.npz",W1=W1,b1=b1,W2=W2,b2=b2,W3=W3,b3=b3,mu=mu,sd=sd)
