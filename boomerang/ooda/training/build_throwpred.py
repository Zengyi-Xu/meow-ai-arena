import glob, numpy as np
from pathlib import Path
DS=Path("/tmp/ds"); files=sorted(DS.glob("*.npz"))[:400]
K=8
def feats(P,D):
    T,n,_=P.shape
    F=np.zeros((T,n,37),np.float32)
    F[:,:,0]=P[:,:,1]/20000.; F[:,:,1]=P[:,:,2]/20000.
    F[:,:,2]=P[:,:,3]/900.; F[:,:,3]=P[:,:,4]/900.
    F[:,:,4]=np.hypot(P[:,:,3],P[:,:,4])/900.
    ang=P[:,:,5]/36000.*2*np.pi
    F[:,:,5]=np.sin(ang); F[:,:,6]=np.cos(ang)
    F[:,:,7]=P[:,:,7]/12.; F[:,:,8]=P[:,:,8]/20.
    st=P[:,:,6].astype(int)
    for s in range(11): F[:,:,9+s]=(st==s)
    ds=D[:,:,0].astype(int)
    for s in range(7): F[:,:,20+s]=(ds==s)
    F[:,:,27]=D[:,:,1]/20000.; F[:,:,28]=D[:,:,2]/20000.
    F[:,:,29]=D[:,:,3]/900.; F[:,:,30]=D[:,:,4]/900.
    F[:,:,31]=D[:,:,5]/7200.; F[:,:,32]=D[:,:,6]/20.
    return F
Xs=[]; Ys=[]
for i,fp in enumerate(files):
    z=np.load(fp,allow_pickle=True); P=z["P"]; D=z["D"]; A=z["A"]
    T=P.shape[0]
    if T<K+8: continue
    F=feats(P,D)
    for me in (0,1):
        opp=1-me
        G=F.copy()
        G[:,:,33]=((P[:,opp,1]-P[:,me,1])/20000.)[:,None]; G[:,:,34]=((P[:,opp,2]-P[:,me,2])/20000.)[:,None]
        G[:,:,35]=((P[:,opp,3]-P[:,me,3])/900.)[:,None]; G[:,:,36]=((P[:,opp,4]-P[:,me,4])/900.)[:,None]
        for t in range(K+3, T-6, 2):
            obs=t-4
            w=np.concatenate([np.concatenate([G[u,me],G[u,opp]]) for u in range(obs-K+1,obs+1)])
            y=1.0 if np.any(A[t+1:t+6,opp,2]==1) else 0.0
            Xs.append(w); Ys.append(y)
    if (i+1)%100==0: print("load",i+1,flush=True)
X=np.array(Xs,np.float32); Y=np.array(Ys,np.float32)
print("samples",X.shape,"positive rate %.3f"%Y.mean())
np.savez_compressed("/tmp/throwpred.npz",X=X,Y=Y)
