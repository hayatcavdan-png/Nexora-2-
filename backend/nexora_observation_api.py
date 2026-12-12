"""Bounded snapshot reader for authenticated API; no journal or DB access."""
import json,time
from pathlib import Path
PATH=Path('/run/nexora-observation/summary.json')
MAX_BYTES=128*1024

def snapshot(path=PATH,now=None):
    now=time.time() if now is None else now
    try:
        with Path(path).open('rb') as f:b=f.read(MAX_BYTES+1)
        if len(b)>MAX_BYTES:raise ValueError('oversized')
        d=json.loads(b)
        if d.get('schema')!='nexora.observation.v1' or d.get('scope')!='DEVELOPMENT_PROXY_ONLY' or any(d.get(k) is not False for k in ('financial_approval','paper_enabled','orders_enabled')):raise ValueError('contract')
        ts=d['generated_at_utc_ms']
        if type(ts) is not int or not -5<=now-ts/1000<=180:raise ValueError('stale')
        return 200,d
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return 503,dict(hata='Gözlem özeti hazır değil veya güncel değil',financial_approval=False,paper_enabled=False,orders_enabled=False)
