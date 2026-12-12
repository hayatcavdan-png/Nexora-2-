"""Frozen ETH/SOL 3-min research candidates. No trading authority.
Input: finalized one-minute OHLCV, timestamp denotes minute OPEN.
Streaming state resets on UTC day or gap, exactly like development replay.
"""
import math
from collections import deque
from nexora.ortak_matematik import _Ema, _Rsi
MINUTE=60000
PROFILES={'ETH':('psy20','vstop20_3','rvi_dorsey10_14'),'SOL':('efi8','rsi10','qstick12')}

def sign(x):return int(x>0)-int(x<0)

class Segment:
    def __init__(self,asset):
        self.asset=asset; self.n=0; self.prev=None
        self.ups=deque(maxlen=20); self.closes=deque(maxlen=10)
        self.rvup=_Ema(14); self.rvdn=_Ema(14); self.atr=_Ema(20,wilder=True)
        self.mx=self.mn=self.stop=None; self.up=True
        self.efi=_Ema(8); self.rsi=_Rsi(10); self.qstick=deque(maxlen=12)
    def push(self,o,h,l,c,v):
        prev=self.prev; self.prev=c; self.n+=1
        if self.asset=='ETH':
            if prev is not None:self.ups.append(int(c>prev))
            psy=sign(sum(self.ups)-10) if len(self.ups)==20 else None
            self.closes.append(c);rvi=None
            if len(self.closes)==10 and prev is not None:
                avg=sum(self.closes)/10; sd=math.sqrt(max(0.,sum((z-avg)**2 for z in self.closes)/10))
                u=self.rvup.ekle(sd if c>prev else 0.);d=self.rvdn.ekle(sd if c<prev else 0.)
                if u is not None:rvi=sign(u-d)
            tr=h-l if prev is None else max(h-l,abs(h-prev),abs(l-prev)); atr=self.atr.ekle(tr);am=tr if atr is None else 3*atr
            if self.mx is None:self.mx=self.mn=self.stop=c
            self.mx=max(self.mx,c);self.mn=min(self.mn,c)
            self.stop=max(self.stop,self.mx-am) if self.up else min(self.stop,self.mn+am)
            if self.n==1:self.stop=c
            up=c>=self.stop
            if up!=self.up:self.mx=self.mn=c;self.stop=c-am if up else c+am
            self.up=up;vs=(1 if up else -1) if atr is not None and self.n>25 else None
            values=(psy,vs,rvi)
        else:
            e=None if prev is None else self.efi.ekle((c-prev)*v)
            r=self.rsi.ekle(c); self.qstick.append(c-o)
            values=(None if e is None else sign(e),None if r is None else sign(r-50),sign(math.fsum(self.qstick)) if len(self.qstick)==12 else None)
        return tuple(None if x is None else -x for x in values)

class FrozenPool:
    def __init__(self):self.state={};self.last={}
    def reset(self,asset):self.state.pop(asset,None);self.last.pop(asset,None)
    def push(self,asset,t,o,h,l,c,v,*,generation=0):
        out=dict(research_direction='HOLD',direction_code=None,available_clusters=0,reason='INVALID_INPUT',decision='WAIT',financial_approval=False,paper_enabled=False,orders_enabled=False)
        if asset not in PROFILES:return dict(out,reason='NO_PROFILE')
        try:
            if type(t) is not int or t<0 or t%MINUTE or type(generation) is not int or generation<0:raise ValueError()
            if any(isinstance(x,bool) for x in (o,h,l,c,v)):raise ValueError()
            o,h,l,c,v=map(float,(o,h,l,c,v))
            if not all(math.isfinite(x) for x in (o,h,l,c,v)) or min(o,h,l,c,v)<=0 or h<max(o,c) or l>min(o,c):raise ValueError()
            old=self.last.get(asset)
            if old and (t<=old[0] or generation<old[2]):raise ValueError()
            if old!=(t-MINUTE,t//86400000,generation):self.reset(asset);self.state[asset]=Segment(asset)
            self.last[asset]=(t,t//86400000,generation)
            votes=self.state[asset].push(o,h,l,c,v);avail=[x for x in votes if x is not None];out['available_clusters']=len(avail)
            if (t//MINUTE)%3:return dict(out,reason='OFF_GRID')
            if len(avail)<2:return dict(out,reason='WARMUP')
            s=sum(avail);d=sign(s) if abs(s)>=.5*len(avail) else 0
            return dict(out,direction_code=d,research_direction={1:'LONG',-1:'SHORT',0:'HOLD'}[d],reason='RESEARCH_ONLY',earliest_entry_proxy_ms=t+2*MINUTE,votes=dict(zip(PROFILES[asset],votes)))
        except (TypeError,ValueError,OverflowError,ArithmeticError):self.reset(asset);return out
