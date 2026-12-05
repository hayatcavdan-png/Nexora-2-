"""Madde 1 ölçümü: python3 araclar/v8_isinma_olc.py TF MUM → restart tarafında None (kesintisizde değer) kalan en uzun süre (sn)."""
import sys, json; sys.path.insert(0,'.'); sys.path.insert(0, __import__('os').path.dirname(__file__))
from v8_yakinsama_olc import seri
from nexora import gosterge_havuzu as P
from nexora.scalp_gosterge import Gostergeler
G=json.load(open('nexora/veri/v8_yakinsama.json'))['gerek']
def oy(rows):
    g=Gostergeler("8.0.2"); return [P.oylar(g.ekle(x)) for x in rows]
tf=int(sys.argv[1]); N=int(sys.argv[2]); out={}
for s in (1,2):
    rows=seri(s,N,tf=tf, bas=1795996800+s*7*3600); tam=oy(rows)
    for bas in range(17, N//2, N//9):
        par=oy(rows[bas:]); t0=rows[bas][0]
        for j,v in enumerate(par):
            u=tam[bas+j]; dt=rows[bas+j][0]-t0
            for k,x in v.items():
                if (x is None) != (u[k] is None) and j+1 > G.get(k,0):
                    out[k]=max(out.get(k,0),dt+tf)
print(tf, json.dumps(out))
