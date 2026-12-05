"""P1-EV / P1-CLASS / P1-ARTIFACT: skor ≠ olasılık. Kalibrasyon, EV, sınıf baz oranı ve serileştirilmiş artefakt paritesi.

  - Brier, log-loss, güvenilirlik (reliability) kutuları ve ECE. Olasılık iddiası için kalibrasyon katdışı ölçülür.
  - EV ikili: p × ödeme − (1 − p); EV getiri: p × kazanç − (1 − p) × kayıp − maliyet. Yön sınıflandırma başarısı EV değildir.
  - Baz oran testi: gösterge oyunun isabetini %50 ile değil, KOŞULLU baz oranla (yukarı oyda P(y=+1), aşağıda P(y=−1))
    karşılaştırır → sabit "hep yukarı" oyu dengesiz dönemde sahte bilgi göstermez.
  - Artefakt paritesi: modeli JSON'a yazıp geri yükleyince aynı kararlar (aksi halde karne geçersiz).
"""
import hashlib, json, math


def brier(p, y):
    return sum((pi - yi) ** 2 for pi, yi in zip(p, y)) / len(p) if p else None


def log_loss(p, y, eps=1e-12):
    if not p: return None
    return -sum(yi * math.log(max(eps, pi)) + (1 - yi) * math.log(max(eps, 1 - pi)) for pi, yi in zip(p, y)) / len(p)


def guvenilirlik(p, y, kutu=10):
    """[(kutu_ort_p, gerçek_oran, n)] ve ECE."""
    K = [[0.0, 0.0, 0] for _ in range(kutu)]
    for pi, yi in zip(p, y):
        j = min(kutu - 1, int(pi * kutu)); K[j][0] += pi; K[j][1] += yi; K[j][2] += 1
    rows = [(k[0] / k[2], k[1] / k[2], k[2]) for k in K if k[2]]
    n = sum(r[2] for r in rows)
    ece = sum(r[2] * abs(r[0] - r[1]) for r in rows) / n if n else None
    return rows, ece


def ev_ikili(p, odeme):
    return p * odeme - (1 - p)


def basabas(odeme):
    return 1 / (1 + odeme)


def ev_getiri(p, kazanc_pct, kayip_pct, maliyet_pct):
    return p * kazanc_pct - (1 - p) * kayip_pct - maliyet_pct


def baz_oran_z(yon, y):
    """yon, y: −1/0/+1 dizileri. Yalnız yon≠0 ve y≠0 satırları. Beklenen isabet koşullu baz orandan (yukarı payı q):
    E[k] = Σ (q if yon=+1 else 1−q); Var = Σ q(1−q). Dönüş: dict(n, k, beklenen, z, q)."""
    s = [(a, b) for a, b in zip(yon, y) if a != 0 and b != 0]
    n = len(s)
    if n == 0: return dict(n=0, k=0, beklenen=0.0, z=0.0, q=None)
    q = sum(1 for _, b in s if b > 0) / n
    k = sum(1 for a, b in s if a == b)
    E = sum(q if a > 0 else 1 - q for a, _ in s); V = n * q * (1 - q)
    z = (k - E) / math.sqrt(V) if V > 0 else 0.0
    return dict(n=n, k=k, beklenen=E, z=z, q=q)


def nicemle(x, anlamli=6):
    """Serileştirme ile aynı yuvarlama (karne _temiz: 6 anlamlı basamak). Değerlendirme bu değerlerle yapılır."""
    return float(f"{float(x):.{anlamli}g}")


def model_hash(model):
    """Karar kuralını belirleyen alanların hash'i (kümeler, ağırlık, sabit, eşik, havuz, kural/formül sürümü)."""
    alan = json.loads(json.dumps({k: model.get(k) for k in ("kumeler", "agirlik", "sabit", "esik", "havuz", "kural", "formul_surum")}))
    alan["kumeler"] = [km["uyeler"] if isinstance(km, dict) else km for km in alan.get("kumeler") or []]   # ad gösterimdir
    return hashlib.sha256(json.dumps(alan, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def artefakt_paritesi(model, ornekler, karar_fn):
    """model (dict) → JSON → geri yükle; her örnekte karar_fn(model, ornek) aynı mı. Dönüş: dict(n, farkli, ornek)."""
    geri = json.loads(json.dumps(model))
    fark = [(i, karar_fn(model, o), karar_fn(geri, o)) for i, o in enumerate(ornekler)]
    fark = [f for f in fark if f[1] != f[2]]
    return dict(n=len(ornekler), farkli=len(fark), ornek=fark[:3])
