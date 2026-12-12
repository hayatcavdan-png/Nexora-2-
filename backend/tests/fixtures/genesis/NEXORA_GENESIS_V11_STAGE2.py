#!/usr/bin/env python3
"""Read-only live research diagnostic. Never routes orders or writes a DB."""
import math, statistics as st, sqlite3, time, json, hashlib, importlib.util, pathlib, resource, sys
FEATURES='r1 r5 r20 vol10 vol30 volume_z atr14 adx14 trend20 rsi14 cmf20 obv20 mfi14 vwap20'.split()
COINS=('BTC','ETH','SOL'); TFS=(1,3,5,15)
def require(x,msg):
    if not x: raise ValueError(msg)
def div(a,b): return a/b if b else math.nan
def ema(a):
    out=[]; prev=None; count=0
    for x in a:
        if math.isfinite(x):
            prev=x if prev is None else prev*13/14+x/14; count+=1
        out.append(prev if count>=14 and prev is not None else math.nan)
    return out

def bars(rows,tf,now):
    groups={}; step=tf*60
    for r in rows:
        t=r[0]//step*step
        if t+step<=now: groups.setdefault(t,[]).append(r)
    out=[]
    for t,g in sorted(groups.items()):
        if [r[0] for r in g]!=list(range(t,t+step,60)): continue
        out.append((t,g[0][1],max(r[2] for r in g),min(r[3] for r in g),g[-1][4],sum(r[5] for r in g)))
    # Only latest contiguous segment; no gap bridging.
    i=len(out)-1
    while i>0 and out[i][0]-out[i-1][0]==step: i-=1
    return out[i:] if out else []
def features(b):
    require(len(b)>=60,'warmup <60 bars')
    _,o,h,l,c,v=zip(*b); n=len(c)
    r=[c[i]/c[i-1]-1 for i in range(1,n)]
    delta=[c[i]-c[i-1] for i in range(1,n)]
    tr=[h[0]-l[0]]+[max(h[i]-l[i],abs(h[i]-c[i-1]),abs(l[i]-c[i-1])) for i in range(1,n)]
    up=[0]+[h[i]-h[i-1] for i in range(1,n)]; dn=[0]+[l[i-1]-l[i] for i in range(1,n)]
    atr=ema(tr); dp=ema([a if a>b and a>0 else 0 for a,b in zip(up,dn)]); dm=ema([b if b>a and b>0 else 0 for a,b in zip(up,dn)])
    # Training computes each directional average / ATR before DX.
    dx=[]
    for a,b,z in zip(dp,dm,atr):
        p=div(a,z); q=div(b,z); dx.append(div(abs(p-q),p+q))
    # pandas ewm ignore_na=False: fail closed on internal undefined DX rather than approximate it.
    valid=[i for i,x in enumerate(dx) if math.isfinite(x)]
    require(bool(valid) and all(math.isfinite(x) for x in dx[valid[0]:]),'undefined internal DX')
    adx=100*ema(dx)[-1]
    gain=ema([max(x,0) for x in delta])[-1]; loss=ema([max(-x,0) for x in delta])[-1]
    lv=[math.log1p(x) for x in v[-30:]]; tp=[(a+b+d)/3 for a,b,d in zip(h,l,c)]
    mf=[(2*c[i]-h[i]-l[i])/(h[i]-l[i])*v[i] if h[i]!=l[i] else 0 for i in range(n-20,n)]
    ob=[(1 if delta[i-1]>0 else -1 if delta[i-1]<0 else 0)*v[i] for i in range(n-20,n)]
    pos=sum(tp[i]*v[i] for i in range(n-14,n) if tp[i]>tp[i-1]); neg=sum(tp[i]*v[i] for i in range(n-14,n) if tp[i]<tp[i-1]); den=sum(v[-20:])
    vals=[r[-1],c[-1]/c[-6]-1,c[-1]/c[-21]-1,st.stdev(r[-10:]),st.stdev(r[-30:]),div(lv[-1]-st.mean(lv),st.stdev(lv)),atr[-1]/c[-1],adx,div(c[-1]-c[-21],sum(abs(x) for x in delta[-20:])),100*div(gain,gain+loss),div(sum(mf),den),div(sum(ob),den),100*div(pos,pos+neg),div(c[-1],div(sum(a*b for a,b in zip(tp[-20:],v[-20:])),den))-1]
    require(all(math.isfinite(x) for x in vals),'nonfinite features')
    return dict(zip(FEATURES,vals))
def main():
    p=pathlib.Path.home()/'NEXORA_GENESIS_V11_STAGE1.py' if len(sys.argv)<2 else pathlib.Path(sys.argv[1]); require(hashlib.sha256(p.read_bytes()).hexdigest()=='d23f162d615c3db383b4a524f9f69a1560eefa539de0366aa84a567b3538b1c6','stage1 hash')
    spec=importlib.util.spec_from_file_location('stage1',p); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); models=mod.load()
    now=int(time.time()); start=time.monotonic(); db=sqlite3.connect('file:/opt/nexora/backend/nexora_scalp_master.db?mode=ro',uri=True,timeout=5); db.execute('PRAGMA query_only=ON'); db.execute('BEGIN'); checks=0; blocked=0
    for coin in COINS:
        rows=db.execute('SELECT t,o,h,l,c,v FROM sm_mum WHERE coin=? AND t+60<=? ORDER BY t DESC LIMIT 1200',(coin,now)).fetchall()[::-1]
        for tf in TFS:
            try:
                require(rows and all(r[0]%60==0 and all(math.isfinite(x) for x in r) and 0<r[3]<=min(r[1],r[4])<=max(r[1],r[4])<=r[2] and r[5]>=0 for r in rows),'OHLCV contract'); checks+=1
                b=bars(rows,tf,now); require(b and 0<=now-b[-1][0]-tf*60<tf*60+90,'stale closed candle'); checks+=1
                f=features(b); checks+=1
                m,h=models[coin,tf]; require(m['feature_names']==FEATURES,'feature order'); prob=mod.probability(m,f); require(0<=prob<=1,'probability'); checks+=1
                print(json.dumps(dict(coin=coin,tf=tf,bars=len(b),close_utc=b[-1][0]+tf*60,probability_diagnostic=prob,decision='WAIT',reason='WAIT_INDEPENDENT',warmup='ROLLING_SEGMENT_APPROXIMATION',model_sha256=h,data_sha256=hashlib.sha256(json.dumps(b).encode()).hexdigest())),flush=True)
            except Exception as e:
                blocked+=1; print(json.dumps(dict(coin=coin,tf=tf,decision='WAIT',reason='WAIT_DATA_OR_MODEL',detail=str(e))))
    print('ACCOUNT_STATES',db.execute("SELECT hesap,durum,COUNT(*) FROM sm_islem WHERE karar_ts>? GROUP BY hesap,durum",(now-900,)).fetchall()); db.close()
    print(json.dumps(dict(checks_passed=checks,profiles_blocked=blocked,elapsed_ms=round((time.monotonic()-start)*1000,2),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,orders_submitted=False,database_written=False,services_restarted=False)))
if __name__=='__main__':main()
