import glob, json, os, sys
import numpy as np
from pathlib import Path
WS=Path("/Users/xutony99/Documents/deepseek-harness/default-workspace/boomerang/workspace")
OUT=Path("/tmp/ds"); OUT.mkdir(exist_ok=True)

def parse(rp):
    names={}; seats=[]; S={}; A={}
    for ln in open(rp,encoding='utf-8',errors='replace'):
        if ln.startswith("PLAYER "):
            w=ln.split(); names[int(w[1])]=w[3]
        elif ln.startswith("S "):
            b=ln.rstrip("\n").split(" | "); t=int(b[0].split()[1])
            ps=[]; ds=[]
            for g in b[1:]:
                f=g.split()
                if len(f)>=18: ps.append([int(v) for v in f[:18]])
                elif len(f)>=7: ds.append([int(v) for v in f[:7]])
            S[t]=(ps,ds)
        elif ln.startswith("A "):
            b=ln.rstrip("\n").split(" | "); t=int(b[0].split()[1])
            acts=[]
            for g in b[1:]:
                f=g.split()
                if len(f)>=6: acts.append([int(v) for v in f[:6]])
            A[t]=acts
    return names,S,A

def build(rp, out):
    names,S,A=parse(rp)
    if len(names)!=2: return None
    ts=sorted(S)
    if len(ts)<10: return None
    P=[];D=[];AC=[]
    for t in ts:
        ps,ds=S[t]
        if len(ps)<2 or len(ds)<2: return None
        P.append([[p[0],p[1],p[2],p[3],p[4],p[5],p[6],p[7],p[10],p[11]] for p in ps[:2]])
        D.append([[d[0],d[1],d[2],d[3],d[4],d[5],d[6]] for d in ds[:2]])
        a=A.get(t)
        if a and len(a)>=2: AC.append([[x[0],x[1],x[2],x[3],x[4]] for x in a[:2]])
        else: AC.append([[0,0,0,0,0],[0,0,0,0,0]])
    P=np.array(P,dtype=np.int32); D=np.array(D,dtype=np.int32); AC=np.array(AC,dtype=np.int32)
    np.savez_compressed(out, P=P, D=D, A=AC,
                        names=np.array([names[0],names[1]],dtype=object), meta=np.array([rp],dtype=object))
    return P.shape[0]

def main():
    games=[]
    for dr in sorted(glob.glob(str(WS/"replays/duel-*"))):
        for rp in sorted(glob.glob(dr+"/g*.txt")):
            games.append(rp)
    print("games",len(games),flush=True)
    n=0; steps=0
    for i,rp in enumerate(games):
        out=OUT/f"g{i:05d}.npz"
        try:
            r=build(rp,out)
        except Exception as e:
            r=None
        if r: n+=1; steps+=r
        if (i+1)%500==0: print(i+1,"done, kept",n,flush=True)
    print("kept",n,"games, steps",steps)

main()
