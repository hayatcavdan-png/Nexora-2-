"""Madde 1 dış sınama: python3 araclar/v8_yakinsama_dogrula.py TF MUM TOHUMLAR → hazır sayılan oylarda restart ↔ kesintisiz çelişki sayısı."""
import sys, json; sys.path.insert(0,'.'); sys.path.insert(0, __import__('os').path.dirname(__file__))
from v8_yakinsama_olc import seri
from nexora import gosterge_havuzu as P
from nexora.scalp_gosterge import Gostergeler
from nexora.v8 import durum as DUR
def oy(rows):
    g=Gostergeler("8.0.2"); out=[]
    for x in rows: s=g.ekle(x); out.append((P.oylar(s), s["n"], s["sn"]))
    return out
tf=int(sys.argv[1]); N=int(sys.argv[2]); cel=kars=0; kotu={}
for sd in [int(x) for x in sys.argv[3].split(',')]:
    rows=seri(sd,N,tf=tf,bas=1795996800+sd*1234*60); tam=oy(rows)
    for bas in range(53, N-300, (N-300)//5):
        for j,(v,n,sn) in enumerate(oy(rows[bas:])):
            u=tam[bas+j][0]
            for k,x in v.items():
                if DUR.yakinsamamis([k], n, sn): continue
                kars+=1
                if x!=u[k]: cel+=1; kotu[k]=max(kotu.get(k,0),n)
print(json.dumps(dict(tf=tf, mum=N, tohum=sys.argv[3], karsilastirilan=kars, celiski=cel, kotu=kotu)))
