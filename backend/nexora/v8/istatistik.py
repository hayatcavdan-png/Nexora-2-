"""P0-4: bağımlılığa dayanıklı istatistik. Satır düzeyi IID varsayımı YOK.

  1. Eşzamanlı coin / cüzdan satırları önce aynı zaman damgasında tek gözleme indirgenir (kesit ortalaması) → çapraz bağımlılık
     örneklem sayısını şişirmez.
  2. İşlemsiz dönemler 0 getiri olarak ızgarada kalır (yalnız işlem yapılan dönemleri saymak yanlı).
  3. Zaman bağımlılığı: dairesel blok bootstrap (Politis–Romano) güven aralığı + Geyer kesmeli etkin örneklem.
  4. Politikalar EŞLEŞTİRİLMİŞ karşılaştırılır (aynı zaman ızgarasında fark serisi): model vs işlem-yapmama / basit politika.
  5. Deneme bütçesi ÖNCEDEN kayıtlıdır: aile başına en çok deneme; Holm düzeltmesi kayıtlı aile boyu (m) üzerinden yapılır,
     yalnız harcanan deneme üzerinden değil. Holm tek başına yeterli sayılmaz; blok CI + etkin örneklem de gerekir.
"""
import json, math, os, random

VARSAYILAN_B = 2000
EN_AZ_ETKIN = 100


def izgara_seri(izgara, t, r):
    """izgara: bütün karar anları (sıralı). (t, r): işlem satırları (aynı t'de birden çok coin/cüzdan olabilir).
    Dönüş: her ızgara anı için kesit ortalaması; işlem yoksa 0.0."""
    top, say = {}, {}
    for ti, ri in zip(t, r):
        ti = int(ti); top[ti] = top.get(ti, 0.0) + float(ri); say[ti] = say.get(ti, 0) + 1
    return [top[int(g)] / say[int(g)] if int(g) in say else 0.0 for g in izgara]


def kesit_ortalamasi(t, r):
    """Yalnız gözlem olan anlar: (sıralı anlar, ortalama)."""
    ts = sorted({int(x) for x in t})
    return ts, izgara_seri(ts, t, r)


def _ort(x):
    return sum(x) / len(x) if x else 0.0


def otokorelasyon(x, k):
    n = len(x); m = _ort(x)
    pay = sum((x[i] - m) * (x[i + k] - m) for i in range(n - k)); payda = sum((v - m) ** 2 for v in x)
    return pay / payda if payda > 0 else 0.0


def etkin_orneklem(x, en_cok_gecikme=None):
    """n / (1 + 2 Σ ρ_k), Geyer başlangıç pozitif dizisi kesmesi (ρ_{2j} + ρ_{2j+1} ≤ 0 olunca durur). Sabit seri → n."""
    n = len(x)
    if n < 3: return float(n)
    L = min(n - 2, en_cok_gecikme or max(1, int(10 * math.log10(n)) * 2))
    s = 0.0; k = 1
    while k + 1 <= L:
        cift = otokorelasyon(x, k) + otokorelasyon(x, k + 1)
        if cift <= 0: break
        s += cift; k += 2
    return max(1.0, min(float(n), n / (1 + 2 * s)))


def blok_boyu(n):
    return max(1, int(round(n ** (1 / 3))))


def dairesel_blok_bootstrap(x, blok, B=VARSAYILAN_B, tohum=20261205):
    """Ortalamaların bootstrap dağılımı (dairesel blok)."""
    n = len(x)
    if n == 0: return []
    rnd = random.Random(tohum); bloklar = max(1, math.ceil(n / blok)); out = []
    for _ in range(B):
        s = 0.0; adet = 0
        for _ in range(bloklar):
            b = rnd.randrange(n)
            for j in range(blok):
                if adet == n: break
                s += x[(b + j) % n]; adet += 1
        out.append(s / n)
    return out


def blok_ci(x, blok=None, B=VARSAYILAN_B, alfa=0.05, tohum=20261205):
    """Ortalama için dairesel blok bootstrap yüzdelik CI + etkin örneklem."""
    x = [float(v) for v in x]; n = len(x)
    if n < 2: return dict(n=n, ort=_ort(x) if x else None, alt=None, ust=None, n_etkin=float(n), blok=None, B=0)
    blok = blok or blok_boyu(n)
    d = sorted(dairesel_blok_bootstrap(x, blok, B, tohum))
    a = d[int(math.floor(alfa / 2 * (B - 1)))]; u = d[int(math.ceil((1 - alfa / 2) * (B - 1)))]
    return dict(n=n, ort=_ort(x), alt=a, ust=u, n_etkin=round(etkin_orneklem(x), 2), blok=blok, B=B,
                p_tek=sum(1 for v in d if v <= 0) / B)


def eslestirilmis(izgara, t_a, r_a, t_b, r_b, **k):
    """A − B fark serisi aynı ızgarada (işlemsiz dönem 0). Örn. model politikası − işlem yapmama (B boş) ya da − her zaman uzun."""
    a = izgara_seri(izgara, t_a, r_a); b = izgara_seri(izgara, t_b, r_b)
    fark = [x - y for x, y in zip(a, b)]
    out = blok_ci(fark, **k); out["sifir_donem"] = sum(1 for x, y in zip(a, b) if x == 0 and y == 0)
    return out


def kabul(ci, en_az_etkin=EN_AZ_ETKIN):
    """Bağımlılık düzeltmeli kabul: alt sınır > 0 ve etkin örneklem yeterli."""
    if ci.get("alt") is None: return False, "örneklem yok"
    if ci["n_etkin"] < en_az_etkin: return False, f"etkin örneklem yetersiz ({ci['n_etkin']} < {en_az_etkin})"
    if ci["alt"] <= 0: return False, "blok bootstrap alt sınırı ≤ 0"
    return True, None


def holm(ps, m=None):
    """Holm düzeltmesi; m verilirse (önceden kayıtlı aile boyu) en az m test varsayılır."""
    k = len(ps); m = max(k, m or k)
    sira = sorted(range(k), key=lambda i: ps[i]); out = [1.0] * k; en = 0.0
    for r, i in enumerate(sira):
        en = max(en, min(1.0, (m - r) * ps[i])); out[i] = en
    return out


class DenemeButcesi:
    """Önceden kayıtlı deneme ailesi. Kayıt dosyası değişmez (yalnız 'harcanan' artar); bütçe aşılırsa ValueError."""

    def __init__(self, yol):
        self.yol = yol
        self.d = json.load(open(yol, encoding="utf-8")) if os.path.exists(yol) else dict(aileler={})

    def kaydet(self, aile, en_cok, aciklama):
        a = self.d["aileler"].get(aile)
        if a is not None:
            if a["en_cok"] != en_cok: raise ValueError(f"{aile}: kayıtlı bütçe değiştirilemez ({a['en_cok']})")
            return a
        self.d["aileler"][aile] = dict(en_cok=int(en_cok), harcanan=0, aciklama=aciklama); self._yaz()
        return self.d["aileler"][aile]

    def harca(self, aile, n=1):
        a = self.d["aileler"].get(aile)
        if a is None: raise ValueError(f"{aile}: önceden kayıtlı değil")
        if a["harcanan"] + n > a["en_cok"]: raise ValueError(f"{aile}: deneme bütçesi aşıldı ({a['harcanan']}+{n} > {a['en_cok']})")
        a["harcanan"] += n; self._yaz(); return a["en_cok"] - a["harcanan"]

    def m(self, aile):
        return self.d["aileler"][aile]["en_cok"]

    def _yaz(self):
        g = self.yol + ".tmp"
        with open(g, "w", encoding="utf-8") as f: json.dump(self.d, f, ensure_ascii=False, sort_keys=True, indent=1)
        os.replace(g, self.yol)
