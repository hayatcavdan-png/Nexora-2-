"""Read-only BBO + taker-flow candidate. No connection, DB, or execution hooks."""
import hashlib,json,math,statistics
from pathlib import Path
from collections import deque
from datetime import datetime,timezone
FEATURES=('momentum','reversal','efficiency','volatility','flow1','flow5','flow12','book_top','spread','activity')
HORIZONS=(1,3,5,15,30,60,120,180,240)
ASSETS=('BTC','ETH','SOL')

def load(path,sha):
    raw=Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('MODEL_HASH')
    m=json.loads(raw)
    if m['scope']!='BBO_DELAYED_DEVELOPMENT_ONLY' or tuple(m['feature_order'])!=FEATURES or m['entry_offset_minutes']!=2 or m['max_snapshot_offset_ms']!=2000 or set(m['profiles'])!={f'{a}:{h}' for a in ASSETS for h in HORIZONS}:raise ValueError('CONTRACT')
    for r in m['profiles'].values():
        for k in ('center','scale','weight'):
            if len(r[k])!=len(FEATURES) or not all(math.isfinite(v) for v in r[k]):raise ValueError('VECTOR')
        if min(r['scale'])<=0 or not all(math.isfinite(r[k]) for k in ('bias','cal_weight','cal_bias')):raise ValueError('SCALAR')
    return m

def features(rows):
    p=[math.log(r['mid_price']) for r in rows];ret=[y-x for x,y in zip(p,p[1:])];sd=statistics.pstdev(ret);denom=math.fsum(abs(r) for r in ret[-12:]);dr=p[-1]-p[-13]
    if sd<=1e-12 or not denom:return None
    eff=abs(dr)/denom;d=rows[-1]
    def flow(n):
        b=math.fsum(r['taker_buy_qty'] for r in rows[-n:]);s=math.fsum(r['taker_sell_qty'] for r in rows[-n:]);return (b-s)/(b+s)
    return dict(momentum=math.tanh((p[-1]-p[-6])/(sd*math.sqrt(5)))*eff,reversal=-math.tanh((p[-1]-statistics.median(p[-20:]))/(sd*math.sqrt(20))),efficiency=eff*(1 if dr>0 else -1 if dr<0 else 0),volatility=math.log1p(sd*10000),flow1=flow(1),flow5=flow(5),flow12=flow(12),book_top=d['top_imbalance_qty'],spread=math.log1p(d['spread_bps']),activity=math.log((1+d['taker_count'])/(1+statistics.median(r['taker_count'] for r in rows[-20:]))))

def score(model,a,h,f):
    r=model['profiles'][f'{a}:{h}'];z=math.fsum((f[k]-c)/s*w for k,c,s,w in zip(FEATURES,r['center'],r['scale'],r['weight']))+r['bias'];z=max(-700,min(700,z*r['cal_weight']+r['cal_bias']));p=1/(1+math.exp(-z));return dict(proxy_probability_up=p,proxy_direction='LONG' if p>=.58 else 'SHORT' if p<=.42 else 'HOLD')

class ResearchFeed:
    """Accepts completed minute summaries, not raw websocket events. Coverage supplied by a future verified collector."""
    def __init__(self,model):self.model=model;self.buffers={a:deque(maxlen=21) for a in ASSETS};self.last={}
    def push(self,row,*,now_ms):
        base=dict(decision='WAIT',paper_enabled=False,orders_enabled=False,financial_approval=False,features=None,profiles={});a=row.get('asset')
        if a not in ASSETS:return dict(base,reason='ASSET_UNSUPPORTED')
        b=self.buffers[a]
        def fail(reason):b.clear();return dict(base,reason=reason)
        try:
            t=row['minute_start_utc_ms'];q=row['quote_event_ms'];receive=row['quote_receive_ms'];final=row['finalized_receive_ms'];gen=row['generation']
            if not all(type(v) is int for v in (t,q,receive,final,now_ms,gen)) or t%60000 or not t<=q<=t+2000 or not q<=receive<=q+2000 or not t+62000<=final<=now_ms<t+120000 or not receive<=final:return fail('TIME_CONTRACT')
            if row.get('coverage_ok') is not True or row.get('taker_complete') is not True or row.get('venue')!='hyperliquid' or row.get('product')!='native_perpetual':return fail('COVERAGE_CONTRACT')
            old=self.last.get(a);day=t//86400000
            if old is not None and (t<=old[0] or gen<old[2]):return fail('NON_MONOTONIC')
            if old!=(t-60000,day,gen):b.clear()
            self.last[a]=(t,day,gen)
            d={k:float(row[k]) for k in ('best_bid','best_ask','top_bid_qty','top_ask_qty','taker_buy_qty','taker_sell_qty','taker_count')}
            if not all(math.isfinite(v) for v in d.values()) or not 0<d['best_bid']<=d['best_ask'] or not min(d['top_bid_qty'],d['top_ask_qty'])>0 or min(d['taker_buy_qty'],d['taker_sell_qty'])<0 or d['taker_buy_qty']+d['taker_sell_qty']<=0 or not d['taker_count']>0 or not d['taker_count'].is_integer():return fail('FEATURE_INVALID')
            d['mid_price']=(d['best_bid']+d['best_ask'])/2;d['spread_bps']=(d['best_ask']-d['best_bid'])/d['mid_price']*10000;d['top_imbalance_qty']=(d['top_bid_qty']-d['top_ask_qty'])/(d['top_bid_qty']+d['top_ask_qty'])
            b.append(d)
            if len(b)<21:return dict(base,reason='WARMUP')
            f=features(list(b))
            if not f or not all(math.isfinite(v) for v in f.values()):return fail('FEATURE_INVALID')
            return dict(base,reason='RESEARCH_ONLY_NO_LIVE_COLLECTOR_OR_FINANCIAL_APPROVAL',features=f,profiles={h:score(self.model,a,h,f) for h in HORIZONS},earliest_entry_proxy_ms=t+120000)
        except (TypeError,ValueError,KeyError,OverflowError,ZeroDivisionError):return fail('FEATURE_INVALID')
