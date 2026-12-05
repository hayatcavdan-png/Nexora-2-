"""Madde 1 ölçümü (backend klasöründen): python3 araclar/v8_yakinsama_olc.py MUM TOHUMLAR → gösterge başına restart çelişki yakınsaması (mum)."""
import random, sys, json, time
sys.path.insert(0, ".")
from nexora import gosterge_havuzu as P
from nexora.scalp_gosterge import Gostergeler
def seri(seed, n, tf=60, bas=1795996800):
    r = random.Random(seed); c = 100.0; out = []
    for i in range(n):
        o = c; c = o * (1 + r.gauss(0, .004) + (0.002 if (i // 400) % 2 else -0.002) * r.random())
        v = r.uniform(0, 15) if r.random() > .05 else 0.0
        out.append((bas + i * tf, o, max(o, c) * (1 + r.random() * .002), min(o, c) * (1 - r.random() * .002), c, v, v * r.random()))
    return out
def oy(rows):
    g = Gostergeler("8.0.2"); return [P.oylar(g.ekle(x)) for x in rows]

if __name__ == "__main__":
  N = int(sys.argv[1]); seeds = [int(s) for s in sys.argv[2].split(",")]
  gerek = {}
  t0 = time.time()
  for s in seeds:
      rows = seri(s, N); tam = oy(rows)
      for bas in range(37, N - 600, max(1, (N - 600) // 6)):
          par = oy(rows[bas:])
          for j, v in enumerate(par):
              u = tam[bas + j]
              for k, x in v.items():
                  if x is not None and x != u[k]:
                      gerek[k] = max(gerek.get(k, 0), j + 1)
  print(json.dumps(dict(sorted(gerek.items(), key=lambda z: -z[1])), ensure_ascii=False), round(time.time() - t0, 1), file=sys.stderr)
  print(json.dumps(gerek))
  