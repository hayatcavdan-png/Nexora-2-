"""Opt-in passive observation of the existing G12 merged market-data stream.
No exchange requests, order hooks, DB calls, or financial approval. WebSocket
health + deduplication cannot prove complete exchange trade coverage.
"""
import json, math, queue, threading, time, uuid
from types import SimpleNamespace
from collections import Counter, deque
from pathlib import Path
from nexora.indicator_bbo import ASSETS, HORIZONS, FEATURES, features, score, load
from nexora.indicator_pool_research import FrozenPool

PIN = 'f55c3ebd0ae0b5140b1e188725cef7e348e65d729784f372173beafc5a249235'
MINUTE = 60000
GRACE = 2000
POLL_GAP = 3000
MAX_TRADES = 20000  # bounded across one asset/minute; overflow rejects segment

def load_pinned():
    return load(Path(__file__).with_name('research_models')/'models_bbo.json', PIN)

def positive(x):
    if isinstance(x, bool): raise ValueError("numeric required")
    v = float(x)
    if not math.isfinite(v) or v <= 0: raise ValueError('positive finite required')
    return v

class ObservedScorer:
    """Separate from strict ResearchFeed: never sets coverage/taker_complete true."""
    def __init__(self, model):
        self.model = model
        self.buf = {a: deque(maxlen=21) for a in ASSETS}
        self.last = {}
    def reset(self, asset):
        self.buf[asset].clear(); self.last.pop(asset, None)
    def push(self, row):
        a = row['asset']; t = row['minute_start_utc_ms']; g = row['generation']
        b = self.buf[a]
        if self.last.get(a) != (t-MINUTE, t//86400000, g): b.clear()
        self.last[a] = (t, t//86400000, g)
        p, q = row['best_bid'], row['best_ask']; bs, ass = row['top_bid_qty'], row['top_ask_qty']
        mid = p+(q-p)/2
        d = dict(mid_price=mid, spread_bps=(q-p)/mid*10000,
                 top_imbalance_qty=(bs-ass)/(bs+ass), **{k: row[k] for k in ('taker_buy_qty','taker_sell_qty','taker_count')})
        if not all(math.isfinite(v) for v in d.values()): self.reset(a); return {}
        b.append(d)
        if len(b)<21: return {}
        try:
            f=features(list(b))
            if f is None or not all(math.isfinite(f[k]) for k in FEATURES): return {}
            return {str(h):score(self.model,a,h,f) for h in HORIZONS}
        except (ArithmeticError, ValueError): self.reset(a); return {}

class Observer:
    def __init__(self, model=None, emit=None):
        self.scorer = ObservedScorer(load_pinned() if model is None else model)
        self.pool = FrozenPool()
        self.emit = emit if emit is not None else lambda row: print('NEXORA_OBSERVATION '+json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
        self.session_id=uuid.uuid4().hex
        self.states = {}; self.generation = 0; self.sig = None; self.last_poll = None; self.counts=Counter()
        self.coverage={}; self.asset_generation={}; self.last_emitted={}; self.last_emitted_key={}; self.audit = deque(maxlen=30)
    def reset(self, a, why):
        self.states.pop(a,None); self.scorer.reset(a); self.pool.reset(a); self.counts[why]+=1
    def _invalidate(self,a,t,why):
        self.reset(a,why)
        # Previously emitted observations are provisional; a late trade may invalidate them.
        last=self.last_emitted.get(a)
        if last is not None and t<=last and (a,t,why) not in self.audit:
            key=self.last_emitted_key.get(a)
            self.audit.append((a,t,why))
            self.emit(dict(kind='INVALIDATION',session_id=self.session_id,asset=a,affected_minute_utc_ms=t,
                           last_emitted_minute_utc_ms=last,last_emitted_key=key,reason=why,decision='WAIT',
                           financial_approval=False,paper_enabled=False,orders_enabled=False))
    def _sample(self, manager, now, clock_ok):
        sig=tuple(sorted((name,b.nesil) for name,b in manager.b.items()))
        gap=self.last_poll is not None and not 0<=now-self.last_poll<=POLL_GAP
        changed=sig!=self.sig
        if changed or gap:self.generation+=1
        self.sig=sig;self.last_poll=now
        mono=manager.mono()
        for a in ASSETS:
            live={b.nesil for b in manager.b.values()
                  if clock_ok and b.kapsar(a,mono,manager.bbo_taze_sn)[0]
                  and b.abonelik.get(('trades',a)) is not None
                  and b.abonelik.get(('bbo',a)) is not None}
            old=self.coverage.get(a,set())
            self.coverage[a]=live
            # ETH can retain provenance when an already healthy link spans an A/B change.
            reset=gap or (changed if a!='ETH' else bool(old and live and not old & live))
            if reset and a in self.states:
                self.reset(a,'GENERATION_OR_POLL_GAP')
            if not live:
                if a in self.states:self.reset(a,'HEALTH_OR_ACK_LOST')
                continue
            if a not in self.states:
                start=(now//MINUTE+1)*MINUTE
                self.asset_generation[a]=self.asset_generation.get(a,0)+1
                self.states[a]=dict(start=start,next=start,minutes={})
    def _bucket(self,a,event,received):
        s=self.states.get(a)
        if s is None:return None
        t=event//MINUTE*MINUTE
        if t<s['start']:
            if t<=self.last_emitted.get(a,-1): self._invalidate(a,t,'LATE_AFTER_EMISSION')
            return None
        if t<s['next']:
            self._invalidate(a,t,'LATE_AFTER_EMISSION');return None
        if not 0<=received-event<=GRACE or t>s['next']+MINUTE:
            self._invalidate(a,t,'EVENT_DELAY_OR_WINDOW');return None
        return s['minutes'].setdefault(t,dict(quote=None,buy=0.,sell=0.,count=0,ids=set(),first=None,last=None,high=None,low=None))
    def _trade(self,x,received):
        if not isinstance(x,dict):
            for a in tuple(self.states):self.reset(a,'MALFORMED_TRADE_BATCH')
            return
        a=x.get('coin')
        if a not in self.states:return
        try:
            t=x['time'];tid=x['tid'];side=x['side'];p=positive(x['px']);qty=positive(x['sz'])
            if type(t) is not int or type(tid) is not int or tid<0 or side not in ('A','B'):raise ValueError()
        except (KeyError,TypeError,ValueError,OverflowError):self.reset(a,'INVALID_TRADE');return
        k=self._bucket(a,t,received)
        if k is None:return
        if tid in k['ids']:self.counts['DUPLICATE_TRADE']+=1;return
        if len(k['ids'])>=MAX_TRADES:self.reset(a,'TRADE_LIMIT');return
        k['ids'].add(tid);k['count']+=1
        side_key='buy' if side=='B' else 'sell';k[side_key]+=qty
        if not math.isfinite(k[side_key]):self.reset(a,'TRADE_OVERFLOW');return
        # Deterministic event-time and tid order for observed OHLC, not canonical exchange candles.
        x=(t,tid,p)
        if k['first'] is None or x[:2]<k['first'][:2]:k['first']=x
        if k['last'] is None or x[:2]>k['last'][:2]:k['last']=x
        k['high']=p if k['high'] is None else max(p,k['high']); k['low']=p if k['low'] is None else min(p,k['low'])
    def _quote(self,d,received):
        if not isinstance(d,dict):return
        a=d.get('coin')
        if a not in self.states:return
        try:
            t=d['time'];b,ask=d['bbo'];p,q=positive(b['px']),positive(ask['px']);bs,ass=positive(b['sz']),positive(ask['sz'])
            if type(t) is not int or p>q or not math.isfinite(bs+ass):raise ValueError()
        except (KeyError,TypeError,ValueError,OverflowError):self.reset(a,'INVALID_QUOTE');return
        k=self._bucket(a,t,received)
        if k is None:return
        if t%MINUTE>GRACE:return
        quote=(t,received,p,q,bs,ass)
        if k['quote'] is None or quote[:2]<k['quote'][:2]:k['quote']=quote
    def observe(self,manager,batch,*,now_ms,clock_ok):
        if type(now_ms) is not int:raise ValueError('integer milliseconds required')
        self._sample(manager,now_ms,clock_ok)
        for ad,m,recv,stale in batch:
            ch=m.get('channel');d=m.get('data')
            if ch not in ('bbo','trades'):continue
            if not isinstance(recv,(float,int)) or not math.isfinite(recv):
                for a in tuple(self.states):self.reset(a,'INVALID_RECEIVE_TIME')
                continue
            received=int(recv*1000+0.5)
            if stale or not 0<=now_ms-received<=GRACE:
                items=d if ch=='trades' and isinstance(d,list) else [d]
                coins={item.get('coin') for item in items if isinstance(item,dict) and isinstance(item.get('coin'),str)}
                for a in tuple(self.states):
                    if a in coins or not coins:self.reset(a,'STALE_QUEUE')
                continue
            if ch=='bbo':self._quote(d,received)
            elif isinstance(d,list):
                for x in d:self._trade(x,received)
            else:
                for a in tuple(self.states):self.reset(a,'MALFORMED_TRADE_BATCH')
        # No finalize while queued messages remain. A delayed minute is discarded, never backfilled.
        if not manager.q.empty():return
        for a,s in list(self.states.items()):
            t=s['next']
            if now_ms<t+MINUTE+GRACE:continue
            if now_ms>=t+2*MINUTE:self.reset(a,'FINALIZATION_DEADLINE');continue
            k=s['minutes'].pop(t,None);s['next']+=MINUTE
            if k is None or k['quote'] is None or not k['count']:
                self.scorer.reset(a);self.pool.reset(a);self.counts['MISSING_MINUTE']+=1;continue
            qe,qr,bid,ask,bs,ass=k['quote']
            row=dict(kind='MINUTE_OBSERVATION',session_id=self.session_id,asset=a,venue='hyperliquid',product='native_perpetual',minute_start_utc_ms=t,
                     quote_event_ms=qe,quote_receive_ms=qr,finalized_receive_ms=now_ms,generation=self.asset_generation[a] if a=='ETH' else self.generation,
                     sampled_health_ok=True,coverage_ok=False,taker_complete=False,canonical_ohlcv=False,
                     best_bid=bid,best_ask=ask,top_bid_qty=bs,top_ask_qty=ass,taker_buy_qty=k['buy'],taker_sell_qty=k['sell'],taker_count=k['count'],
                     observed_open=k['first'][2],observed_high=k['high'],observed_low=k['low'],observed_close=k['last'][2],
                     decision='WAIT',financial_approval=False,paper_enabled=False,orders_enabled=False,
                     earliest_entry_proxy_ms=t+2*MINUTE,model_sha256=PIN,provisional=True)
            row['proxy_profiles']=self.scorer.push(row)
            size=len(self.scorer.buf[a])
            row['model_history_minutes']=size
            row['model_status']={h: ('SIGNAL' if p['proxy_direction']!='HOLD' else 'HOLD')
                                 for h,p in row['proxy_profiles'].items()}
            row['model_unavailable_reason']=None if row['proxy_profiles'] else ('WARMUP' if 0<size<21 else 'DATA_ERROR')
            row['reason']='OBSERVED_ONLY_NO_SEQUENCE_PROOF';row['counters']=dict(self.counts)
            if a in ('ETH','SOL'):
                row['pool_proxy']=self.pool.push(a,t,row['observed_open'],row['observed_high'],row['observed_low'],row['observed_close'],row['taker_buy_qty']+row['taker_sell_qty'],generation=self.generation)
                row['pool_proxy']['canonical_ohlcv']=False
                row['pool_proxy']['provisional']=True
            self.last_emitted[a]=t;self.last_emitted_key[a]=(self.session_id,a,t,row['generation'])
            self.counts['EMITTED']+=1;self.emit(row)


class ObserverQueue:
    """One bounded consumer for model scoring, pool calculations and journal emission."""
    def __init__(self):
        self.observer=Observer()
        self.inbox=queue.Queue(maxsize=128)
        self.epoch=0
        self.stopped=threading.Event()
        self.thread=threading.Thread(target=self._run,name='nexora-observer',daemon=True)
        self.thread.start()

    def observe(self, manager, batch, *, now_ms, clock_ok):
        mono=manager.mono()
        links={}
        for name,link in manager.b.items():
            healthy={a for a in ASSETS if link.kapsar(a,mono,manager.bbo_taze_sn)[0]}
            links[name]=SimpleNamespace(nesil=link.nesil,abonelik=dict(link.abonelik),
                                        kapsar=lambda a, *_args, h=healthy: (a in h,None))
        empty=manager.q.empty()
        snapshot=SimpleNamespace(b=links,mono=lambda:mono,bbo_taze_sn=manager.bbo_taze_sn,
                                 q=SimpleNamespace(empty=lambda:empty))
        try:
            self.inbox.put_nowait((self.epoch,time.monotonic(),snapshot,batch,now_ms,clock_ok))
        except queue.Full:
            self.epoch+=1

    def _run(self):
        continuity=0
        while not self.stopped.is_set():
            try:
                epoch,submitted,manager,batch,now,clock_ok=self.inbox.get(timeout=0.25)
            except queue.Empty:
                continue
            if epoch!=self.epoch or time.monotonic()-submitted>GRACE/1000:
                continuity=-1
                continue
            try:
                if continuity!=epoch:
                    self.observer.observe(manager,[],now_ms=now,clock_ok=False)
                    continuity=epoch
                self.observer.observe(manager,batch,now_ms=now,clock_ok=clock_ok)
            except Exception as exc:
                continuity=-1
                print('NEXORA_OBSERVER_BATCH_ERROR '+type(exc).__name__,flush=True)

    def close(self):
        self.stopped.set()
        self.thread.join(timeout=1)
