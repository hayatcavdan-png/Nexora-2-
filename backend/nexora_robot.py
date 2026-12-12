"""NEXORA owner-controlled proxy simulation. No exchange client, no existing PAPER database.
One outstanding simulated position per engine; entry/exit use minute-opening journal proxies.
"""
import math, json, sqlite3, time, os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from nexora_claude import robot_bridge as bridge
M=60000
PIN='f55c3ebd0ae0b5140b1e188725cef7e348e65d729784f372173beafc5a249235'
ASSETS=('BTC','ETH','SOL')
H={'scalp':(1,3,5),'hl':(15,30,60,120,180,240)}
DB=Path(os.getenv('NEXORA_ROBOT_DB','/var/lib/nexora-robot/robot.sqlite3'))

def num(v,lo,hi):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('INVALID_NUMBER')
    return float(v)

def config(group,d):
    mode=d.get('mode','auto'); tf=d.get('horizons',list(H[group]))
    if mode not in ('auto','manual') or not isinstance(tf,list) or not tf or any(type(h) is not int or h not in H[group] for h in tf):raise ValueError('INVALID_HORIZONS')
    if group=='hl' and mode!='auto':raise ValueError('HL_AUTO_ONLY')
    if mode=='auto':tf=list(H[group])
    risk=d.get('risk_enabled',True)
    if type(risk) is not bool:raise ValueError('INVALID_RISK')
    cfg=dict(mode=mode,horizons=sorted(set(tf)),stake=num(d.get('stake',10 if group=='scalp' else 100),1,1000),risk_enabled=risk,loss_pct=num(d.get('loss_pct',10),0.1,100),leverage=num(d.get('leverage',1),1,3) if group=='hl' else 1)
    if group == 'hl':
        tp=num(d.get('tp_pct',5),3,20)
        if tp not in (3,5,10,20):raise ValueError('INVALID_TAKE_PROFIT')
        cfg.update(tp_pct=tp,sl_pct=10)
    else:
        if d.get('daily_profit_pct') is not None:
            cfg['daily_profit_pct']=num(d['daily_profit_pct'],0.1,100)
        if d.get('loss_streak_limit') is not None:
            value=d['loss_streak_limit']
            if type(value) is not int or not 1<=value<=100:raise ValueError('INVALID_LOSS_STREAK')
            cfg['loss_streak_limit']=value
    return cfg

@contextmanager
def tx(path=DB, *, read_only=False):
    target = Path(path).resolve().as_uri() + '?mode=ro' if read_only else path
    c=sqlite3.connect(target,uri=read_only,timeout=5,isolation_level=None);c.row_factory=sqlite3.Row
    try:
        if read_only:
            c.execute('BEGIN')
            yield c
            c.commit()
            return
        c.execute('BEGIN IMMEDIATE')
        c.execute('CREATE TABLE IF NOT EXISTS robot (g TEXT PRIMARY KEY, data TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS trades (id TEXT PRIMARY KEY, g TEXT NOT NULL, data TEXT NOT NULL)')
        c.execute('CREATE INDEX IF NOT EXISTS trades_g ON trades(g)')
        c.execute("CREATE INDEX IF NOT EXISTS trades_g_closed ON trades(g,json_extract(data,'$.closed_at'))")
        for g in H:
            c.execute('INSERT OR IGNORE INTO robot VALUES (?,?)',(g,json.dumps(dict(running=False,reason='USER_STOP',equity=1000.,baseline=1000.,started=0,cursor=0,config=config(g,{}),pending=None,updated=0))))
        yield c;c.commit()
    except BaseException:c.rollback();raise
    finally:c.close()

def get(c,g):return json.loads(c.execute('SELECT data FROM robot WHERE g=?',(g,)).fetchone()[0])
def save(c,g,s):c.execute('UPDATE robot SET data=? WHERE g=?',(json.dumps(s,allow_nan=False),g))
def record(c,g,p,status,now,pnl=None):
    p=dict(p,status=status,closed_at=p.get('closed_at',now),pnl=pnl)
    c.execute('INSERT INTO trades VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(p['id'],g,json.dumps(p,allow_nan=False)))

def command(c,g,action,d,now):
    if g not in H or action not in ('start','stop'):raise ValueError('INVALID_COMMAND')
    s=get(c,g)
    if action=='stop':
        s['running']=False;s['reason']='USER_STOP';s.pop('pause_cause',None);s.pop('paused_at',None)
        if s['pending'] and s['pending']['status']=='pending':record(c,g,s['pending'],'CANCELLED',now);s['pending']=None
    else:
        if s['running'] or s['pending']:raise ValueError('STOP_OR_SETTLE_FIRST')
        cfg=config(g,dict(s['config'],**d))
        if cfg['stake']/cfg['leverage']>s['equity']:raise ValueError('INSUFFICIENT_VIRTUAL_CAPITAL')
        s.update(running=True,reason='WAIT_SIGNAL',baseline=s['equity'],started=now,cursor=now,config=cfg)
        if not worker_fresh(s,now):pause(c,g,s,now,'FEED_STALE')
    save(c,g,s);return s

def quote(r):
    try:
        t=r['minute_start_utc_ms'];q=r['quote_event_ms'];v=r['quote_receive_ms'];f=r['finalized_receive_ms']
        if any(type(x) is not int for x in (t,q,v,f)) or t%M or not t<=q<=t+2000 or not q<=v<=q+2000 or not t+62000<=f<t+2*M:return False
        return (r['kind']=='MINUTE_OBSERVATION' and r['asset'] in ASSETS and bool(r['session_id']) and type(r['generation']) is int and r['model_sha256']==PIN and r['venue']=='hyperliquid' and r['product']=='native_perpetual' and r['sampled_health_ok'] is True and r['decision']=='WAIT' and all(r[k] is False for k in ('financial_approval','paper_enabled','orders_enabled')) and 0<num(r['best_bid'],1e-12,1e12)<=num(r['best_ask'],1e-12,1e12))
    except (KeyError,TypeError,ValueError):return False

def mid(r):return (r['best_bid']+r['best_ask'])/2

def gain(p,r):
    if p['g']=='scalp':
        x=(mid(r)-p['entry_mid'])*(1 if p['direction']=='LONG' else -1)
        return p['stake']*(.85 if x>0 else -1 if x<0 else 0)
    exitpx=r['best_bid'] if p['direction']=='LONG' else r['best_ask']
    ret=(exitpx/p['entry_price']-1)*(1 if p['direction']=='LONG' else -1)
    return p['stake']*(ret-.001)

DATA_PAUSES = frozenset(('FEED_STALE','CONTINUITY_LOST','QUOTE_GAP','WORKER_GAP','JOURNAL_ERROR','LIQUIDITY'))

def halt(s,reason):
    s.update(running=False,reason=reason)
    s.pop('pause_cause',None)
    s.pop('paused_at',None)

def worker_fresh(s,now):
    return s.get('worker_ok') is True and 0<=now-s['updated']<=180000

def pause(c,g,s,now,reason):
    if s['pending'] and s['pending']['status']=='open':
        s['pending']['monitoring_gap']=True
    s['mark_pnl']=None
    s.pop('mark_quote',None)
    if s['running'] and s['reason']!='PAUSED_DATA':
        s.update(reason='PAUSED_DATA',pause_cause=reason,paused_at=now)

def validated(rows,now):
    if len(rows)!=1:return None
    r=rows[0]
    return r if quote(r) and r['finalized_receive_ms']<=now else None

def same_stream(a,b):
    return a['session_id']==b['session_id'] and a['generation']==b['generation']

def evidence(r):
    return {k:r[k] for k in ('minute_start_utc_ms','quote_event_ms','quote_receive_ms',
                             'finalized_receive_ms','session_id','generation','best_bid','best_ask')}

def affects(b,p):
    t=b.get('affected_minute_utc_ms')
    if b.get('asset')!=p['asset']:return False
    if b.get('session_id')==p['session'] and (type(t) is not int or p['signal_t']-20*M<=t<=p['expiry']):
        return True
    return any(b.get('session_id')==q['session_id'] and (type(t) is not int or q['minute_start_utc_ms']==t)
               for q in p.get('exit_proof',[]))

def invalid(c,g,s,now,reason,*,stop=True):
    if s['pending']:
        record(c,g,dict(s['pending'],invalid_reason=reason),'INVALID',now)
        s['pending']=None
    s['mark_pnl']=None
    s.pop('mark_quote',None)
    if stop and s['running']:halt(s,reason)

def process(c,records,now):
    # Worker receives bounded recent journal rows, sorted by source minute. Never backfills pre-start signals.
    by={};bad=[]
    for r in records:
        if r.get('kind')=='INVALIDATION':bad.append(r);continue
        if r.get('kind')=='MINUTE_OBSERVATION' and type(r.get('minute_start_utc_ms')) is int:
            by.setdefault(r['minute_start_utc_ms'],{}).setdefault(r.get('asset'),[]).append(r)
    for g in H:
        s=get(c,g);cfg=s['config']
        # Earlier versions used stopped states for these recoverable data failures.
        if not s['running'] and s['reason'] in DATA_PAUSES:
            cause=s['reason']
            s['running']=True
            pause(c,g,s,now,cause)
        # A late invalidation cannot silently preserve a simulated outcome. Stop; void affected entries.
        for b in bad:
            for row in c.execute('SELECT data FROM trades WHERE g=?',(g,)).fetchall():
                p=json.loads(row[0])
                if p['status']=='CLOSED' and affects(b,p):
                    s['equity']-=p['pnl'];record(c,g,p,'VOID',now)
                    if s['running']:halt(s,'LATE_INVALIDATION')
            p=s['pending']
            if p and affects(b,p):invalid(c,g,s,now,'INVALIDATED')
        for t,assets in sorted(by.items()):
            if t<=s['cursor'] or t+62000>now:continue
            p=s['pending']
            if p:
                a=p['asset']
                r=validated(assets.get(a,[]),now)
                if not r and now<t+2*M:break
                if p['status']=='pending':
                    if t>p['entry']:
                        pause(c,g,s,now,'QUOTE_GAP')
                        invalid(c,g,s,now,'ENTRY_QUOTE_MISSING',stop=False)
                        s['cursor']=t
                        continue
                    if not r:
                        pause(c,g,s,now,'QUOTE_GAP')
                        continue
                    if t<p['entry']:
                        if r['session_id']!=p['session'] or r['generation']!=p['generation']:
                            pause(c,g,s,now,'CONTINUITY_LOST')
                        s['cursor']=t
                        continue
                    previous=validated(by.get(t-M,{}).get(a,[]),now)
                    if (not previous or not same_stream(previous,r) or r['session_id']!=p['session']
                        or r['generation']!=p['generation'] or r['quote_event_ms']<p['signal_final']
                        or not s['running'] or any(affects(b,p) for b in bad)):
                        pause(c,g,s,now,'CONTINUITY_LOST')
                        invalid(c,g,s,now,'ENTRY_CONTINUITY_UNVERIFIED',stop=False)
                        s['cursor']=t
                        continue
                    px=r['best_ask'] if p['direction']=='LONG' else r['best_bid']
                    if g=='hl':
                        qty=r.get('top_ask_qty' if p['direction']=='LONG' else 'top_bid_qty')
                        available=qty*px if type(qty) in (int,float) and math.isfinite(qty) and qty>=0 else None
                        if available is None or not math.isfinite(available) or available<p['stake']:
                            p.update(rejected_quote=evidence(r),
                                     available_nominal_usd=available if available is not None and math.isfinite(available) else None)
                            invalid(c,g,s,now,'ENTRY_LIQUIDITY',stop=False)
                            if s['reason']!='PAUSED_DATA':s['reason']='ENTRY_LIQUIDITY'
                            s['cursor']=t
                            continue
                    p.update(status='open',entry_mid=mid(r),entry_price=px,entry_quote=evidence(r),
                             mark_session=r['session_id'],mark_generation=r['generation'],last_t=t)
                    if g=='hl':p.setdefault('leverage',cfg['leverage'])
                    bridge.opened(c,p,now)
                if t>p['expiry']:
                    # Retain the exact expiry minute until its confirmation window ends.
                    if now<p['expiry']+3*M:break
                    s['cursor']=t
                    continue
                if not r:
                    pause(c,g,s,now,'QUOTE_GAP')
                    s['cursor']=t
                    continue
                continuous=(t in (p['last_t'],p['last_t']+M)
                            and r['session_id']==p.get('mark_session',p['session'])
                            and r['generation']==p.get('mark_generation',p['generation']))
                proof=[evidence(r)]
                if not continuous:
                    pause(c,g,s,now,'CONTINUITY_LOST')
                    minutes=(t-M,t+M) if t==p['expiry'] else (t-M,)
                    neighbors=[validated(by.get(n,{}).get(a,[]),now) for n in minutes]
                    matching=next((q for q in neighbors if q and same_stream(q,r)
                                   and not any(b.get('asset')==a and b.get('session_id')==q['session_id']
                                               and b.get('affected_minute_utc_ms') in (None,t,q['minute_start_utc_ms'])
                                               for b in bad)),None)
                    if not matching:
                        if t==p['expiry'] and now<t+3*M:break
                        s['cursor']=t
                        continue
                    proof.append(evidence(matching))
                if any(affects(b,dict(p,exit_proof=proof)) for b in bad):
                    invalid(c,g,s,now,'EXIT_EVIDENCE_INVALIDATED')
                    s['cursor']=t
                    continue
                p.update(last_t=t,mark_session=r['session_id'],mark_generation=r['generation'])
                previous=validated(by.get(t-M,{}).get(a,[]),now)
                if (s['reason']=='PAUSED_DATA' and previous and same_stream(previous,r)
                    and previous['finalized_receive_ms']>=s['paused_at'] and now<t+2*M):
                    s.update(reason='SIGNAL_PROXY')
                    s.pop('pause_cause',None);s.pop('paused_at',None)
                pnl=gain(p,r);s['mark_pnl']=pnl if g=='hl' else None
                s['mark_quote']=evidence(r)
                risk_hit=cfg['risk_enabled'] and g=='hl' and s['equity']+pnl<=s['baseline']*(1-cfg['loss_pct']/100)
                exit_reason=bridge.exit_reason(p,pnl,t==p['expiry'],risk_hit)
                if exit_reason!='HOLD':
                    if g=='hl':
                        qty=r.get('top_bid_qty' if p['direction']=='LONG' else 'top_ask_qty')
                        if type(qty) not in (int,float) or not math.isfinite(qty) or qty<p['stake']/p['entry_price']:
                            if risk_hit and s['running']:halt(s,'LOSS_LIMIT')
                            invalid(c,g,s,now,'EXIT_LIQUIDITY')
                            s['cursor']=t
                            continue
                    s['equity']+=pnl
                    record(c,g,dict(p,exit_proof=proof,exit_reason=exit_reason),'CLOSED',now,pnl)
                    s['pending']=None;s['mark_pnl']=None;s.pop('mark_quote',None)
                    if g=='scalp':
                        latch=bridge.scalp_risk(s,t,pnl=pnl)
                        if latch and s['running']:halt(s,latch)
                    if cfg['risk_enabled'] and g=='hl' and s['equity']<=s['baseline']*(1-cfg['loss_pct']/100) and s['running']:
                        halt(s,'LOSS_LIMIT')
                if s['pending']:
                    s['cursor']=t
                    continue
            s['cursor']=t
            if not s['running']:continue
            if s['equity']<=0 or cfg['stake']/cfg['leverage']>s['equity']:halt(s,'CAPITAL_LIMIT');continue
            # Fixed stake: avoid a new position that can breach the selected risk budget in the known worst case.
            if g=='scalp':
                latch=bridge.scalp_risk(s,t)
                if latch:halt(s,latch);continue
            if g=='hl' and cfg['risk_enabled'] and s['equity']<=s['baseline']*(1-cfg['loss_pct']/100):
                halt(s,'LOSS_LIMIT');continue
            recovering=s['reason']=='PAUSED_DATA'
            recovered=False
            options=[]
            for a,rr in assets.items():
                r=validated(rr,now)
                if not r or now>=t+2*M:continue
                if any(b.get('asset')==a and b.get('session_id')==r['session_id'] and (type(b.get('affected_minute_utc_ms')) is not int or t-20*M<=b['affected_minute_utc_ms']<=t) for b in bad):continue
                if recovering:
                    previous=validated(by.get(t-M,{}).get(a,[]),now)
                    if (not previous or previous['session_id']!=r['session_id']
                        or previous['generation']!=r['generation']
                        or previous['finalized_receive_ms']<s['paused_at']):
                        continue
                    recovered=True
                if r['finalized_receive_ms']<s['started'] or t+2*M!=r.get('earliest_entry_proxy_ms'):continue
                for h in cfg['horizons']:
                    q=r.get('proxy_profiles',{}).get(str(h),{});d=q.get('proxy_direction');prob=q.get('proxy_probability_up')
                    if type(prob) not in (int,float) or not math.isfinite(prob) or not 0<=prob<=1 or not ((d=='LONG' and prob>=.58) or (d=='SHORT' and prob<=.42)):continue
                    options.append((abs(prob-.5),a,h,d,r))
            if recovering:
                if not recovered:continue
                s.pop('pause_cause',None);s.pop('paused_at',None)
            if options:
                _,a,h,d,r=sorted(options,key=lambda x:(-x[0],x[1],x[2]))[0]
                s['pending']=dict(id=f"{g}:{r['session_id']}:{a}:{t}:{h}",g=g,asset=a,horizon=h,direction=d,session=r['session_id'],generation=r['generation'],signal_t=t,signal_final=r['finalized_receive_ms'],entry=t+2*M,expiry=t+(h+2)*M,last_t=t,stake=cfg['stake'],status='pending',score=abs(r['proxy_profiles'][str(h)]['proxy_probability_up']-.5))
                if g=='hl':s['pending'].update(leverage=cfg['leverage'],tp_pct=cfg.get('tp_pct',5),sl_pct=10)
                s['reason']='SIGNAL_PROXY'
            else:s['reason']='WAIT_SIGNAL'
        p=s['pending']
        if p and p['status']=='pending' and now>=p['entry']+2*M:
            pause(c,g,s,now,'QUOTE_GAP')
            invalid(c,g,s,now,'ENTRY_QUOTE_MISSING',stop=False)
        elif p and p['status']=='open' and now>=p['expiry']+3*M:
            pause(c,g,s,now,'QUOTE_GAP')
            invalid(c,g,s,now,'EXIT_QUOTE_UNVERIFIED',stop=False)
        p=s['pending']
        latest={}
        for t,assets in sorted(by.items()):
            if not 0<=now-t<=4*M:continue
            for asset,rows in assets.items():
                r=validated(rows,now)
                if r:
                    latest[asset]=r
        if (p and now>p['last_t']+4*M) or (s['running'] and not latest):
            pause(c,g,s,now,'FEED_STALE')
        model={}
        for asset,r in latest.items():
            profiles=r.get('proxy_profiles',{})
            slots={}
            for h in cfg['horizons']:
                q=profiles.get(str(h),{})
                direction=q.get('proxy_direction')
                probability=q.get('proxy_probability_up')
                valid=type(probability) in (int,float) and math.isfinite(probability) and 0<=probability<=1
                signal=valid and ((direction=='LONG' and probability>=.58) or (direction=='SHORT' and probability<=.42))
                slots[str(h)]={'state':'SIGNAL' if signal else 'HOLD' if valid and direction=='HOLD' else
                               r.get('model_unavailable_reason') or 'DATA_ERROR',
                               'probability_up':probability if valid else None,
                               'direction':direction if valid else None}
            model[asset]={'minute':r['minute_start_utc_ms'],'history_minutes':r.get('model_history_minutes'),
                          'horizons':slots}
        s['model']=model
        s['updated']=now;s['worker_ok']=bool(latest);save(c,g,s)

def snapshot(c,now):
    out={}
    for g in H:
        s=get(c,g);day=datetime.fromtimestamp(now/1000,timezone.utc).strftime('%Y-%m-%d');hist=[json.loads(x[0]) for x in c.execute("SELECT data FROM trades WHERE g=? AND json_extract(data,'$.closed_at')>=? ORDER BY rowid DESC",(g,(now//86400000-6)*86400000))]
        today=[p for p in hist if datetime.fromtimestamp(p['closed_at']/1000,timezone.utc).strftime('%Y-%m-%d')==day];closed=[p for p in today if p['status']=='CLOSED']
        fresh=worker_fresh(s,now)
        p=s['pending']
        q=s.pop('mark_quote',None)
        if not fresh or s['reason']=='PAUSED_DATA':
            q=None
            s['mark_pnl']=None
        if p:
            s['position']=dict(status=p['status'],nominal_usd=p['stake'],
                margin_usd=p['stake']/s['config']['leverage'],leverage=s['config']['leverage'],
                entry_price=p.get('entry_price'),expiry_ms=p['expiry'],
                remaining_ms=max(0,p['expiry']-now),mark_quote=q,
                mark_price=(q['best_bid'] if p['direction']=='LONG' else q['best_ask']) if q else None,
                mark_pnl=s.get('mark_pnl'))
        else:s['position']=None
        events=sorted((p for p in hist if p['status']=='CLOSED'),key=lambda p:p['closed_at'])
        balance=s['equity']-sum(p['pnl'] for p in events)
        curve=[]
        for event in events:
            balance+=event['pnl']
            curve.append({'ts':event['closed_at'],'equity':round(balance,4)})
        s['equity_curve']=curve[-100:]
        states={d['state'] for a in s.get('model',{}).values() for d in a['horizons'].values()} if fresh else set()
        s['model_state']=next((state for state in ('SIGNAL','HOLD','WARMUP','DATA_ERROR') if state in states),'DATA_ERROR')
        s['daily']=dict(day_utc=day,net_usd=round(sum(p['pnl'] for p in closed),4),win=sum(p['pnl']>0 for p in closed),loss=sum(p['pnl']<0 for p in closed),tie=sum(p['pnl']==0 for p in closed),invalid=sum(p['status'] in ('INVALID','VOID') for p in today));s['recent']=[json.loads(x[0]) for x in c.execute('SELECT data FROM trades WHERE g=? ORDER BY rowid DESC LIMIT 20',(g,))];s['worker_fresh']=worker_fresh(s,now);out[g]=s
    return dict(schema='nexora.robot.proxy.v1',mode='VIRTUAL_PROXY_ONLY',financial_approval=False,orders_enabled=False,legacy_paper_changed=False,holdout_owner_monitoring=True,robots=out)
