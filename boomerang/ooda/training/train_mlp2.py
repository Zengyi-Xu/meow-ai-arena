import numpy as np, time
d=np.load("/tmp/delay2.npz")
X=d["X"]; Y=d["Y"]; B=d["B"]
N=len(X)
rng=np.random.default_rng(0)
idx=rng.permutation(N)
tr=idx[:int(N*0.9)]; te=idx[int(N*0.9):]
mu=X[tr].mean(0); sd=X[tr].std(0)+1e-6
Xs=(X-mu)/sd
def init(a,b,rng):
    return (rng.standard_normal((a,b))*np.sqrt(2.0/a)).astype(np.float32), np.zeros(b,np.float32)
W1,b1=init(592,256,rng); W2,b2=init(256,128,rng); W3,b3=init(128,10,rng)
params=[W1,b1,W2,b2,W3,b3]
m=[np.zeros_like(p) for p in params]; v=[np.zeros_like(p) for p in params]
lr=1e-3; bs=1024; t0=time.time()
def forward(x):
    h1=np.maximum(0,x@W1+b1); h2=np.maximum(0,h1@W2+b2); out=h2@W3+b3
    return h1,h2,out
for ep in range(30):
    perm=rng.permutation(len(tr)); tot=0
    for i in range(0,len(tr),bs):
        bi=tr[perm[i:i+bs]]
        x=Xs[bi]; y=Y[bi]
        h1,h2,out=forward(x)
        g_out=2*(out-y)/len(bi)
        gW3=h2.T@g_out; gb3=g_out.sum(0)
        g2=(g_out@W3.T)*(h2>0); gW2=h1.T@g2; gb2=g2.sum(0)
        g1=(g2@W2.T)*(h1>0); gW1=x.T@g1; gb1=g1.sum(0)
        grads=[gW1,gb1,gW2,gb2,gW3,gb3]
        for j,(p,g) in enumerate(zip(params,grads)):
            m[j]=0.9*m[j]+0.1*g; v[j]=0.999*v[j]+0.001*g*g
            p-=lr*(m[j]/(1-0.9**(ep+1)))/(np.sqrt(v[j]/(1-0.999**(ep+1)))+1e-8)
        tot+=float(((out-y)**2).sum())
    if ep%5==0 or ep==29:
        h1,h2,out=forward(Xs[te]); mse=float(((out-Y[te])**2).mean())
        base=float(((B[te]-Y[te])**2).mean())
        print(f"ep {ep} train {tot/len(tr):.3f} test {mse:.3f} base {base:.3f} ({time.time()-t0:.0f}s)",flush=True)
np.savez("/tmp/mlp_weights2.npz",W1=W1,b1=b1,W2=W2,b2=b2,W3=W3,b3=b3,mu=mu,sd=sd)
