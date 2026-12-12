import time,sqlite3

def failure(exc,operation):
    code=getattr(exc,"sqlite_errorname",None) if isinstance(exc,sqlite3.Error) else None
    if not isinstance(code,str) or not code.startswith("SQLITE_") or not code.replace("_", "").isalnum():code=type(exc).__name__
    print("NEXORA_ROBOT_API_ERROR",operation,code,flush=True)
    return 503,{"hata":"Simülasyon verisi kullanılamıyor","error_code":code,"orders_enabled":False}
from nexora_robot import tx, snapshot, command

def read():
    try:
        with tx(read_only=True) as c:return 200,snapshot(c,int(time.time()*1000))
    except Exception as exc:return failure(exc,'read')

def control(d):
    if not isinstance(d,dict) or d.get('mode')=='real' or d.get('orders_enabled') not in (None,False):return 400,{'hata':'Yalnız sanal simülasyon'}
    try:
        now=int(time.time()*1000)
        with tx() as c:
            g=d.get('group');a=d.get('action')
            command(c,g,a,d,now);return 200,snapshot(c,now)
    except ValueError as e:return 400,{'hata':str(e)}
    except Exception as exc:return failure(exc,'control')
