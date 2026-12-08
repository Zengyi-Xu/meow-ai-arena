import numpy as np, time
d=np.load("/tmp/value_data.npz"); X=d["X"]; Y=d["Y"]
N=len(X); rng=np.random.default_rng(2); idx=rng.permutation(N)
tr=idx[:int(N*0.85)]; te=idx[int(N*0.85):]
mu=X[tr].mean(0); sd=X[tr].std(0)+1e-6
Xs=((X-mu)/sd).astype(np.float32)
def init(a,b): return (rng.standard_normal((a,b))*np.sqrt(2.0/a)).astype(np.float32), np.zeros(b,np.float32)
W1,b1=init(74,128); W2,b2=init(128,64); W3,b3=init(64,1)
P=[W1,b1,W2,b2,W3,b3]; M=[np.zeros_like(p) for p in P]; V=[np.zeros_like(p) for p in P]
def fwd(x):
    h1=np.maximum(0,x@W1+b1); h2=np.maximum(0,h1@W2+b2); o=h2@W3+b3
    return h1,h2,o
def auc(s,y):
    pos=[a for a,b in zip(s,y) if b==1]; neg=[a for a,b in zip(s,y) if b==0]
    if not pos or not neg: return float('nan')
    return sum((p>n)+0.5*(p==n) for p in pos for n in neg)/(len(pos)*len(neg))
for ep in range(30):
    perm=rng.permutation(len(tr))
    for i in range(0,len(tr),512):
        bi=tr[perm[i:i+512]]; x=Xs[bi]; y=Y[bi][:,None]
        h1,h2,o=fwd(x)
        p=1/(1+np.exp(-o)); g=(p-y)/len(bi)
        gW3=h2.T@g; gb3=g.sum(0); g2=(g@W3.T)*(h2>0); gW2=h1.T@g2; gb2=g2.sum(0)
        g1=(g2@W2.T)*(h1>0); gW1=x.T@g1; gb1=g1.sum(0)
        for j,(pp,gg) in enumerate(zip(P,[gW1,gb1,gW2,gb2,gW3,gb3])):
            M[j]=0.9*M[j]+0.1*gg; V[j]=0.999*V[j]+0.001*gg*gg
            pp-=1e-3*(M[j]/(1-0.9**(ep+1)))/(np.sqrt(V[j]/(1-0.999**(ep+1)))+1e-8)
    if ep%5==0 or ep==29:
        h1,h2,o=fwd(Xs[te]); p=1/(1+np.exp(-o)); s=p[:,0]
        print(f"ep {ep} auc {auc(s.tolist(),Y[te].tolist()):.3f} acc {((s>0.5)==Y[te]).mean():.3f} brier {((s-Y[te])**2).mean():.3f}",flush=True)
np.savez("/tmp/value_w.npz",W1=W1,b1=b1,W2=W2,b2=b2,W3=W3,b3=b3,mu=mu,sd=sd)
