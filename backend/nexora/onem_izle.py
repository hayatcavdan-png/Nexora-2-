"""N17 · Özellik önemlerinin haftalık izlenmesi.

Gece sınaması (otomatik_kesif → yz_model.calistir) her çalıştığında modelin standart etkileri (lojistik regresyon
ağırlıkları, eksiklik göstergeleri hariç) yz_onem_gecmis.jsonl dosyasına bir satır olarak eklenir. Haftalık
karşılaştırma her ISO haftasının (UTC) SON kaydını bir önceki haftanınkiyle kıyaslar:
  - en etkili UST_N özelliğin kaçı aynı kaldı,
  - her iki haftada da güçlü (|etki| ≥ GUCLU) olup işareti değişen özellik var mı,
  - ortak özelliklerde sıra uyumu (Spearman) ve en büyük değişimler.
Kayma: güçlü bir özelliğin işareti döndüyse ya da en etkili UST_N'in yarıdan azı aynı kaldıysa.

Bu yalnızca ölçümdür: modelin kabulünü (N18), gölge kararı (N19) ya da işlem kuralını DEĞİŞTİRMEZ. Kayma, modele
güvenmeden önce bakılması gereken bir işarettir (veri değişiyor olabilir)."""
import json, os, time
from datetime import datetime, timezone

GECMIS = "yz_onem_gecmis.jsonl"
UST_N = 5
GUCLU = 0.05             # |etki| bunun altındaki özelliklerin işaret değişimi gürültü sayılır
EN_FAZLA_KAYIT = 400     # gecelik kayıtla ~1 yıl; dosya sınırsız büyümez
TABLO_HAFTA = 8


def hafta(ts):
    y, w, _ = datetime.fromtimestamp(float(ts), timezone.utc).isocalendar()
    return f"{y}-H{w:02d}"


def oku(yol=GECMIS):
    """Geçmiş kayıtları (zamana göre). Bozuk satırlar atlanır; dosya yoksa boş liste."""
    out = []
    try:
        with open(yol, encoding="utf-8") as f:
            for s in f:
                try:
                    k = json.loads(s)
                    if isinstance(k.get("agirliklar"), dict) and k.get("ts") is not None:
                        k["ts"] = float(k["ts"]); out.append(k)
                except (ValueError, TypeError, AttributeError):
                    continue
    except OSError:
        return []
    return sorted(out, key=lambda k: k["ts"])


def kaydet(sonuc, yol=GECMIS, now=None):
    """model.degerlendir() sonucundan bir kayıt ekler ve kaydı döner. Ağırlık yoksa (yetersiz veri) hiçbir şey yazmaz."""
    agirlik = sonuc.get("tum_agirliklar") or sonuc.get("agirliklar")
    if not agirlik: return None
    k = dict(ts=float(time.time() if now is None else now), n=sonuc.get("n"), karar=sonuc.get("karar"),
             agirliklar={str(a): round(float(w), 4) for a, w in agirlik})
    kayitlar = (oku(yol) + [k])[-EN_FAZLA_KAYIT:]
    gecici = yol + ".tmp"
    with open(gecici, "w", encoding="utf-8") as f:
        for x in kayitlar: f.write(json.dumps(x, ensure_ascii=False) + "\n")
    os.replace(gecici, yol)
    return k


def _ust(a, n=UST_N):
    return [k for k, _ in sorted(a.items(), key=lambda x: (-abs(x[1]), x[0]))[:n]]


def _sira(v):
    """Ortalama sıra (eşitler aynı sırayı paylaşır)."""
    s = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and v[s[j + 1]] == v[s[i]]: j += 1
        for t in range(i, j + 1): r[s[t]] = (i + j) / 2 + 1
        i = j + 1
    return r


def sira_uyumu(a, b):
    """Ortak özelliklerin etkilerinde Spearman sıra korelasyonu; 3'ten az ortak özellik ya da sabit değerlerde None."""
    ortak = sorted(set(a) & set(b))
    if len(ortak) < 3: return None
    ra, rb = _sira([a[k] for k in ortak]), _sira([b[k] for k in ortak])
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    pay = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    payda = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return None if payda == 0 else round(pay / payda, 3)


def karsilastir(once, son, n=UST_N, guclu=GUCLU):
    """İki ağırlık sözlüğünü (özellik -> etki) kıyaslar."""
    uo, us = _ust(once, n), _ust(son, n)
    isaret = sorted(k for k in set(once) & set(son)
                    if abs(once[k]) >= guclu and abs(son[k]) >= guclu and (once[k] > 0) != (son[k] > 0))
    ortak = len(set(uo) & set(us))
    degisim = sorted(((k, round(son.get(k, 0.0) - once.get(k, 0.0), 4)) for k in set(once) | set(son)),
                     key=lambda x: (-abs(x[1]), x[0]))
    degisim = [x for x in degisim if abs(x[1]) >= 0.005][:5]          # yuvarlama düzeyindeki farklar gösterilmez
    neden = []
    if isaret: neden.append("işareti dönen güçlü özellik: " + ", ".join(isaret))
    m = min(n, len(us), len(uo))
    if m and ortak * 2 < m: neden.append(f"en etkili {m} özellikten yalnızca {ortak}'i aynı")
    return dict(ust_ortak=ortak, ust_n=n, yeni_ust=[k for k in us if k not in uo], cikan_ust=[k for k in uo if k not in us],
                isaret_degisen=isaret, sira_uyumu=sira_uyumu(once, son), en_buyuk_degisim=degisim,
                kayma=bool(neden), neden="; ".join(neden))


def haftalik(yol=GECMIS):
    """Haftalık özet: her haftanın son kaydı (en fazla TABLO_HAFTA hafta) ve son iki haftanın karşılaştırması."""
    son_kayit = {}
    for k in oku(yol): son_kayit[hafta(k["ts"])] = k
    haftalar = sorted(son_kayit)
    tablo = [dict(hafta=h, ts=son_kayit[h]["ts"], n=son_kayit[h].get("n"), karar=son_kayit[h].get("karar"),
                  ust=[(a, son_kayit[h]["agirliklar"][a]) for a in _ust(son_kayit[h]["agirliklar"], 3)])
             for h in haftalar[-TABLO_HAFTA:]]
    if len(haftalar) < 2:
        return dict(hafta_sayisi=len(haftalar), son_hafta=haftalar[-1] if haftalar else None, onceki_hafta=None,
                    tablo=tablo, karsilastirma=None, kayma=None)
    o, s = haftalar[-2], haftalar[-1]
    k = karsilastir(son_kayit[o]["agirliklar"], son_kayit[s]["agirliklar"])
    return dict(hafta_sayisi=len(haftalar), son_hafta=s, onceki_hafta=o, tablo=tablo, karsilastirma=k, kayma=k["kayma"])


def _sayi(x):
    return f"{x:+.2f}".replace(".", ",").replace("-", "−")


def satirlar(r):
    """Türkçe rapor satırları (yz_model.py onem ve gece raporu)."""
    L = ["Özellik önemi · haftalık izleme (N17)"]
    if not r["tablo"]:
        return L + ["Henüz kayıt yok: gece sınaması (≥500 etiketli örnek) çalıştıkça her gece bir kayıt eklenir."]
    for t in r["tablo"]:
        L.append(f"  {t['hafta']}  n={t['n'] if t['n'] is not None else '—':<5} {str(t['karar'] or '—'):<19} "
                 + ", ".join(f"{a} {_sayi(w)}" for a, w in t["ust"]))
    k = r["karsilastirma"]
    if k is None:
        return L + ["Karşılaştırma için en az iki haftalık kayıt gerekir."]
    su = "—" if k["sira_uyumu"] is None else f"{k['sira_uyumu']:.2f}".replace(".", ",")
    L.append(f"Son iki hafta ({r['onceki_hafta']} → {r['son_hafta']}): en etkili {k['ust_n']} özellikten {k['ust_ortak']}'i aynı · "
             f"sıra uyumu {su}")
    if k["yeni_ust"]: L.append("  en etkililere giren: " + ", ".join(k["yeni_ust"]) + " · çıkan: " + (", ".join(k["cikan_ust"]) or "—"))
    if k["en_buyuk_degisim"]:
        L.append("  en büyük değişim: " + ", ".join(f"{a} {_sayi(d)}" for a, d in k["en_buyuk_degisim"][:3]))
    L.append("Durum: KAYMA VAR — " + k["neden"] + ". Modele güvenmeden önce veriye bakın (işlem kuralı değişmedi)."
             if k["kayma"] else "Durum: kararlı (işareti dönen güçlü özellik yok).")
    return L
