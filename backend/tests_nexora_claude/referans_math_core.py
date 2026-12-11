"""Offline reference only; no broker or production imports."""
from decimal import Decimal as D
from math import sqrt

def dec(x):
    v=D(str(x))
    if not v.is_finite(): raise ValueError('nonfinite')
    return v

def positive(x):
    x=dec(x)
    if x<=0: raise ValueError('nonpositive')
    return x

def pct(x):
    x=dec(x)
    if not 0<x<=100: raise ValueError('percent')
    return x/100

def scalp_pnl(stake, status):
    s=positive(stake)
    if status=='WIN': return s*D('.85')
    if status=='LOSS': return -s
    if status=='TIE': return D(0)
    if status in ('INVALID','PENDING','VOID'): return None
    raise ValueError('status')

def scalp_ev(stake,w,l,t=0):
    w,l,t=map(dec,(w,l,t))
    if min(w,l,t)<0 or w+l+t!=1: raise ValueError('probabilities')
    return positive(stake)*(D('.85')*w-l)

def targets(nominal,tp=5,sl=10,leverage=1):
    n=positive(nominal); l=dec(leverage)
    if l not in (1,2,3): raise ValueError('leverage')
    return {'margin':n/l,'tp':None if tp is None else n*pct(tp),'sl':-n*pct(sl)}

def hl_pnl(nominal,side,entry,exit,fee_in,fee_out,funding_cash):
    # entry, exit are already side-specific executable-price proxies with slippage.
    n,e,x=map(positive,(nominal,entry,exit)); fi,fo=map(dec,(fee_in,fee_out))
    if min(fi,fo)<0 or max(fi,fo)>=1: raise ValueError('fee rates')
    if side not in ('LONG','SHORT'): raise ValueError('direction')
    q=n/e; gross=(1 if side=='LONG' else -1)*q*(x-e); fees=q*(fi*e+fo*x)
    return {'qty':q,'gross':gross,'fees':fees,'net':None if funding_cash is None else gross-fees+dec(funding_cash),'proxy_excluding_funding':gross-fees}

def funding_cash(side,qty,oracle,rate):
    if side not in ('LONG','SHORT'): raise ValueError('direction')
    return (-1 if side=='LONG' else 1)*positive(qty)*positive(oracle)*dec(rate)

def exit_reason(net,tp,sl,*,valid,expired):
    # Only evaluate a verified, policy-eligible price sample; time ordering handled upstream.
    if not valid or net is None: return 'WAIT_EVIDENCE'
    n=dec(net); s=dec(sl)
    if s>=0 or (tp is not None and dec(tp)<=0): raise ValueError('targets')
    if n<=s: return 'STOP_LOSS'
    if expired: return 'EXPIRY'
    if tp is not None and n>=dec(tp): return 'TAKE_PROFIT'
    return 'HOLD'

def loss_budget(day_start,loss_pct,realized,reserved):
    r=dec(reserved)
    if r<0: raise ValueError('reserve')
    return max(D(0),positive(day_start)*pct(loss_pct)+dec(realized)-r)

def scalp_entry_ok(stake,free_cash,remaining_budget,*,latched):
    return not latched and positive(stake)<=min(dec(free_cash),dec(remaining_budget))

def streak_after(streak,status):
    if type(streak) is not int or streak<0: raise ValueError('streak')
    if status=='WIN': return 0
    if status=='LOSS': return streak+1
    if status in ('TIE','INVALID','VOID','PENDING'): return streak
    raise ValueError('status')

def wilson(w,l,z=1.959963984540054):
    if type(w) is not int or type(l) is not int or min(w,l)<0: raise ValueError('counts')
    n=w+l
    if not n: return None
    p=w/n; den=1+z*z/n; center=(p+z*z/(2*n))/den; radius=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return max(0.,center-radius),min(1.,center+radius)

def max_drawdown(equities):
    peak=None; dd=D(0)
    for e in equities:
        e=dec(e)
        if e<0: raise ValueError('equity')
        peak=e if peak is None else max(peak,e)
        if peak>0: dd=max(dd,(peak-e)/peak)
    return None if peak is None else dd
