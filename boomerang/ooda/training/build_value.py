import glob, numpy as np
from pathlib import Path
DS=Path("/tmp/ds"); files=sorted(DS.glob("*.npz"))[:300]
Xs=[]; Ys=[]
for fp in files:
    z=np.load(fp,allow_pickle=True); P=z["P"]; D=z["D"]
    T=P.shape[0]
    if T<20: continue
    # 赢家：最后还活着的那个（都活/都死 = 0.5）
    a0,a1=P[-1,0,0],P[-1,1,0]
    w = 1.0 if (a0 and not a1) else 0.0 if (a1 and not a0) else 0.5
    for me in (0,1):
        opp=1-me
        win = w if me==0 else 1.0-w
        for t in range(0,T,3):
            f=np.zeros(74,np.float32)
            # 自己在前、对手在后
            def blk(k,off):
                p=P[t,k]; d=D[t,k]
                f[off]=p[1]/20000.; f[off+1]=p[2]/20000.; f[off+2]=p[3]/900.; f[off+3]=p[4]/900.
                f[off+4]=np.hypot(p[3],p[4])/900.
                ang=p[5]/36000.*2*np.pi; f[off+5]=np.sin(ang); f[off+6]=np.cos(ang)
                f[off+7]=p[7]/12.; f[off+8]=p[8]/20.
                st=int(p[6])
                if 0<=st<11: f[off+9+st]=1
                ds=int(d[0])
                if 0<=ds<7: f[off+20+ds]=1
                f[off+27]=d[1]/20000.; f[off+28]=d[2]/20000.; f[off+29]=d[3]/900.; f[off+30]=d[4]/900.
                f[off+31]=d[5]/7200.; f[off+32]=d[6]/20.
            blk(me,0); blk(opp,37)
            f[33]=(P[t,opp,1]-P[t,me,1])/20000.; f[34]=(P[t,opp,2]-P[t,me,2])/20000.
            f[35]=(P[t,opp,3]-P[t,me,3])/900.; f[36]=(P[t,opp,4]-P[t,me,4])/900.
            f[70]=(P[t,opp,1]-P[t,me,1])/20000.; f[71]=(P[t,opp,2]-P[t,me,2])/20000.
            f[72]=(P[t,opp,3]-P[t,me,3])/900.; f[73]=(P[t,opp,4]-P[t,me,4])/900.
            Xs.append(f); Ys.append(win)
X=np.array(Xs,np.float32); Y=np.array(Ys,np.float32)
print("samples",X.shape,"win rate",Y.mean())
np.savez_compressed("/tmp/value_data.npz",X=X,Y=Y)
