import glob, numpy as np
from pathlib import Path
DS=Path("/tmp/ds"); files=sorted(DS.glob("*.npz"))
K=8
def feats(P,D):
    T,n,_=P.shape
    x=P[:,:,1]/20000.0; y=P[:,:,2]/20000.0
    vx=P[:,:,3]/900.0; vy=P[:,:,4]/900.0
    sp=np.sqrt(vx*vx+vy*vy)
    face=P[:,:,5]/36000.0*2*np.pi
    st=P[:,:,6].astype(int); timer=P[:,:,7]/12.0; cd=P[:,:,8]/20.0
    stoh=np.zeros((T,n,11),np.float32)
    for k in range(n):
        for s in range(11): stoh[:,k,s]=(st[:,k]==s)
    d0=D[:,:,0].astype(int); dx=D[:,:,1]/20000.0; dy=D[:,:,2]/20000.0
    dvx=D[:,:,3]/900.0; dvy=D[:,:,4]/900.0; dl=D[:,:,5]/7200.0; da=D[:,:,6]/20.0
    doh=np.zeros((T,n,7),np.float32)
    for k in range(n):
        for s in range(7): doh[:,k,s]=(d0[:,k]==s)
    return np.concatenate([x[...,None],y[...,None],vx[...,None],vy[...,None],sp[...,None],
                           np.sin(face)[...,None],np.cos(face)[...,None],
                           timer[...,None],cd[...,None],stoh,doh,
                           dx[...,None],dy[...,None],dvx[...,None],dvy[...,None],dl[...,None],da[...,None]],axis=2).astype(np.float32)
def relfeat(P):
    dx=(P[:,1,1]-P[:,0,1])/20000.0; dy=(P[:,1,2]-P[:,0,2])/20000.0
    dvx=(P[:,1,3]-P[:,0,3])/900.0; dvy=(P[:,1,4]-P[:,0,4])/900.0
    R=np.stack([dx,dy,dvx,dvy],axis=1)[:,None,:]
    return np.repeat(R,2,axis=1).astype(np.float32)
H=5
Xs=[]; Yt=[]; Base=[]
for i,fp in enumerate(files):
    z=np.load(fp,allow_pickle=True); P=z["P"]; D=z["D"]
    T=P.shape[0]
    if T<K+8: continue
    X=np.concatenate([feats(P,D),relfeat(P)],axis=2)
    for t in range(K+3, T-H-1):
        obs=t-4
        w=X[obs-K+1:obs+1].reshape(-1)
        y=np.zeros(2*H,np.float32)
        for k in range(1,H+1):
            y[2*(k-1)]=(P[t+k,1,1]-P[obs,1,1])/250.0
            y[2*(k-1)+1]=(P[t+k,1,2]-P[obs,1,2])/250.0
        vx=P[obs,1,3]/250.0; vy=P[obs,1,4]/250.0
        b=np.zeros(2*H,np.float32)
        for k in range(1,H+1):
            b[2*(k-1)]=vx*k; b[2*(k-1)+1]=vy*k
        Xs.append(w); Yt.append(y); Base.append(b)
X=np.array(Xs,dtype=np.float32); Y=np.array(Yt,dtype=np.float32); B=np.array(Base,dtype=np.float32)
np.savez_compressed("/tmp/delay2.npz",X=X,Y=Y,B=B)
print("samples",X.shape,"baseline MSE",float(((B-Y)**2).mean()))
