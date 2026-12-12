"""Bounded read of existing logs; no network, writes only independent proxy DB."""
import json,subprocess,time
from datetime import datetime,timezone
from nexora_robot import tx,process,H,get,save,pause

def tick(now=None):
    now=int(time.time()*1000) if now is None else now
    since=datetime.fromtimestamp((now-10*60000)/1000,timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    try:
        p=subprocess.run(['journalctl','-u','nexora-scalp','--since',since,'--no-pager','-o','cat','--grep=NEXORA_OBSERVATION ','-n','1000'],capture_output=True,text=True,timeout=15)
        lines=p.stdout.splitlines()
        observations=[line.split('NEXORA_OBSERVATION ',1)[1]
                      for line in lines if 'NEXORA_OBSERVATION ' in line]
        no_matches=p.returncode==1 and not p.stderr.strip() and not observations
        if (p.returncode and not no_matches) or len(lines)>=1000:
            raise ValueError('journal unavailable or truncated')
        records=[json.loads(line) for line in observations]
        if any(not isinstance(x,dict) for x in records):raise ValueError('malformed')
        with tx() as c:
            # Missed polling cannot be recovered as if the robot had been online.
            for g in H:
                s=get(c,g)
                if s['updated'] and now-s['updated']>180000 and (s['running'] or s['pending']):
                    pause(c,g,s,now,'WORKER_GAP');save(c,g,s)
            process(c,records,now)
    except (ValueError,KeyError,TypeError,OverflowError,subprocess.TimeoutExpired,OSError):
        with tx() as c:
            for g in H:
                s=get(c,g);pause(c,g,s,now,'JOURNAL_ERROR');s['updated']=now;s['worker_ok']=False;save(c,g,s)
        raise
if __name__=='__main__':tick()
