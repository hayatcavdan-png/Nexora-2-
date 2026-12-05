"""NEXORA 8 — Scalping PERP laboratuvarı: Hyperliquid mum verisi, kullanım hakkı kapısı, bağımsız test penceresi, gösterge havuzu +
otomatik parametre optimizasyonu (Optuna TPE varsa, yoksa açıkça 'rastgele') ve PAPER ile AYNI pozisyon / maliyet / muhasebe kuralı.

  - Fiyat: HL `candleSnapshot` 1 dk mumları (BTC / ETH / SOL perp). Dolum: sonraki 1 dk açılışı ± yarım-spread vekili + kayma
    varsayımı (lab'da BBO / defter yok → sonuç her zaman ARASTIRMA sınıfıdır; ekonomik kanıt sayılmaz).
  - Çıkış: scalp_urun.Pozisyon.bar_tetik (1 dk OHLC, muhafazakâr: aynı barda stop + TP → stop), trailing yalnız profil bar
    kapanışında; azami pozisyon süresi; fonlama saatlik (oran yoksa ters yönde varsayım).
  - Eğitim verisi: VeriHakki doğrulanmadıkça eğitim sonucu yalnız ARAŞTIRMA (aktivasyon kanıtı değil).
  - Bağımsız test: önceki dış test / geliştirme pencereleri (v8_tarih_defteri.json) yeni test olarak KULLANILAMAZ; yeni pencere
    tüm önceki pencerelerin bitişinden ve dondurma tarihinden sonra başlamalıdır.
Ağ çağrısı yalnız hl_mumlar / hl_fonlama'dadır (istemci enjekte edilir); diğer her şey saf hesaptır.
"""
import calendar, hashlib, json, math, os, random, time
from dataclasses import asdict, dataclass

from nexora.v8 import istatistik as IST
from nexora.v8 import scalp_urun as U

LAB_SURUM = "v8-scalp-perp-lab-1"
VERI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "veri")
HL_MUM_SAYFA = 5000                     # HL candleSnapshot yanıt başına en çok mum
GUN = 86400


# ------------------------------------------------------------------------------------------------ Hyperliquid veri
def hl_mum_coz(yanit):
    """HL candleSnapshot yanıtı → [(t_sn, o, h, l, c, v)] (zaman sıralı, tekrarsız; bozuk satır atılır)."""
    out = {}
    for m in yanit or []:
        try:
            t = int(m["t"]) // 1000; o, h, l, c, v = (float(m[k]) for k in ("o", "h", "l", "c", "v"))
        except (KeyError, TypeError, ValueError):
            continue
        if t % 60 or not all(math.isfinite(x) for x in (o, h, l, c, v)) or min(o, h, l, c) <= 0 or h < max(o, c, l) or l > min(o, c, h):
            continue
        out[t] = (t, o, h, l, c, v)
    return [out[k] for k in sorted(out)]


def hl_mumlar(istemci, coin, bas, bit, aralik="1m"):
    """[bas, bit) 1 dk mumlar; sayfalı. istemci.info(govde) (nexora.hl.Istemci)."""
    if coin not in U.COINLER: raise ValueError(f"desteklenmeyen coin: {coin}")
    out, t = [], int(bas)
    while t < bit:
        son = min(int(bit), t + HL_MUM_SAYFA * 60)
        r = hl_mum_coz(istemci.info({"type": "candleSnapshot", "req": {"coin": coin, "interval": aralik,
                                                                       "startTime": t * 1000, "endTime": son * 1000 - 1}}))
        out.extend(m for m in r if t <= m[0] < son)
        t = son
    return out


def hl_fonlama(istemci, coin, bas, bit):
    """{saat_ts: oran} — HL fundingHistory (saatlik). Boş saat = bilinmiyor (sıfır kabul edilmez)."""
    out = {}
    for x in istemci.info({"type": "fundingHistory", "coin": coin, "startTime": int(bas * 1000), "endTime": int(bit * 1000)}) or []:
        try: out[int(x["time"]) // 1000 // 3600 * 3600] = float(x["fundingRate"])
        except (KeyError, TypeError, ValueError): continue
    return out


# ------------------------------------------------------------------------------------------------ kullanım hakkı
@dataclass(frozen=True)
class VeriHakki:
    kaynak: str
    sartlar: str                    # kullanım şartı belgesi (URL / dosya)
    kullanim: str                   # izin verilen kullanım: "arastirma" / "egitim" / "ticari"
    dogrulayan: str = ""            # hukuki / sahip onayı (kim)
    tarih: str = ""
    dogrulandi: bool = False

    def egitim_izni(self):
        if not self.dogrulandi or not self.dogrulayan: return False, f"{self.kaynak}: kullanım hakkı doğrulanmadı (DATA_BLOCKED)"
        if self.kullanim not in ("egitim", "ticari"): return False, f"{self.kaynak}: yalnız '{self.kullanim}' kullanımına izin var"
        return True, None


HL_HAKKI = VeriHakki("hyperliquid_info_api", "https://hyperliquid.gitbook.io/hyperliquid-docs (API / Terms)", "arastirma",
                     dogrulandi=False)


# ------------------------------------------------------------------------------------------------ bağımsız test penceresi
def _ts(g): return calendar.timegm(time.strptime(g, "%Y-%m-%d")) if isinstance(g, str) else int(g)


def kullanilmis_pencereler(defter=None):
    """Önceki geliştirme + dış test pencereleri [(bas, bit, etiket)] (UTC)."""
    if defter is None:
        try:
            with open(os.path.join(VERI, "v8_tarih_defteri.json"), encoding="utf-8") as f: defter = json.load(f)
        except (OSError, ValueError):
            defter = {}
    out = [(_ts(p["interval"][0]), _ts(p["interval"][1]), f"{p.get('stage')}:{p.get('use')}") for p in defter.get("prior", []) if p.get("interval")]
    for k, v in (defter.get("v06") or {}).items():
        if isinstance(v, list) and len(v) == 2: out.append((_ts(v[0]), _ts(v[1]), f"V06:{k}"))
    return sorted(out)


def bagimsiz_test_penceresi(bas, bit, dondurma, defter=None):
    """Yeni bağımsız test penceresi kabul edilir mi? (izin, neden). Pencere önceki hiçbir pencereyle örtüşmemeli, tümünün bitişinden ve
    strateji/parametre dondurma anından SONRA başlamalı (dondurmadan önce görülmüş veri test olamaz)."""
    bas, bit, dondurma = _ts(bas), _ts(bit), _ts(dondurma)
    if bit <= bas: return False, "pencere boş"
    for a, b, e in kullanilmis_pencereler(defter):
        if bas < b and a < bit: return False, f"önceki pencereyle örtüşüyor ({e}) — yeniden kullanılamaz"
    son = max((b for _, b, _ in kullanilmis_pencereler(defter)), default=0)
    if bas < son: return False, "önceki pencerelerin bitişinden önce başlıyor"
    if bas < dondurma: return False, "strateji dondurulmadan önce görülen veri bağımsız test olamaz"
    return True, None


# ------------------------------------------------------------------------------------------------ stratejiler (gösterge havuzu)
def _dizi(mumlar):
    import numpy as np
    b = np.asarray(mumlar, dtype=float)
    return dict(t=b[:, 0].astype(np.int64), o=b[:, 1], h=b[:, 2], l=b[:, 3], c=b[:, 4], v=b[:, 5])


def strateji_listesi():
    """Gösterge havuzu (v8.egitim.OZELLIKLER): kod → (aile, parametre uzayı). Strateji = 'g:<kod>' (işaret) ya da 'ters:<kod>'."""
    from nexora.v8 import egitim as E
    return {k: (aile, uzay) for k, aile, uzay, *_ in E.OZELLIKLER}


def sinyal(a, strateji, param):
    """Bar kapanışında yön dizisi (+1/−1/0); yalnız o bara kadar olan veriyi kullanır (nedensel)."""
    import numpy as np
    from nexora.v8 import egitim as E
    tur, kod = strateji.split(":", 1)
    f = np.nan_to_num(E.ozellik(a, kod, param), nan=0.0)
    s = np.sign(f).astype(int)
    return -s if tur == "ters" else s


# ------------------------------------------------------------------------------------------------ backtest (PAPER ile aynı kurallar)
def backtest(mumlar_1dk, profil, coin, strateji, param, seviye, fonlama_oranlari=None, m=U.MALIYET, bas=None, bit=None):
    """Tek varlık, tek profil. Karar: profil barının kapanışı; giriş: sonraki 1 dk açılışı (LONG ask vekili = açılış × (1 + yarım spread))
    + kayma varsayımı; çıkış: Pozisyon.bar_tetik; trailing: profil bar kapanışı. Aynı anda tek pozisyon. Her işlem 1 R riskle
    normalize edilir (net_r = net / stop'taki risk). Dönüş: işlem listesi (karar_ts dahil)."""
    from nexora.v8 import egitim as E
    import numpy as np
    prof = U.PROFILLER[profil] if isinstance(profil, str) else profil
    bar = E.utc_birlestir(mumlar_1dk, prof.mum_dk)
    if len(bar) < prof.atr_n + 50: return []
    a = dict(t=bar[:, 0].astype(np.int64), o=bar[:, 1], h=bar[:, 2], l=bar[:, 3], c=bar[:, 4], v=bar[:, 5])
    s = sinyal(a, strateji, param)
    m1 = sorted(mumlar_1dk); idx = {int(x[0]): i for i, x in enumerate(m1)}
    yarim = U.SPREAD_VARSAYIM_PCT.get(coin, 0.005) / 2 / 100
    kayma = m.kayma_varsayim_pct / 100
    tf = prof.mum_dk * 60
    # Wilder ATR, nedensel
    tr = np.maximum(a["h"][1:] - a["l"][1:], np.maximum(abs(a["h"][1:] - a["c"][:-1]), abs(a["l"][1:] - a["c"][:-1])))
    atr = np.full(len(a["c"]), np.nan); n = prof.atr_n
    if len(tr) >= n:
        atr[n] = tr[:n].mean()
        for i in range(n + 1, len(a["c"])): atr[i] = (atr[i - 1] * (n - 1) + tr[i - 1]) / n
    bar_son = {int(t) + tf: j for j, t in enumerate(a["t"])}            # profil barı bitişi → bar indeksi
    islemler, poz, j_bitis = [], None, None
    for j in range(len(a["t"])):
        karar_ts = int(a["t"][j]) + tf
        if bas is not None and karar_ts < bas: continue
        if bit is not None and karar_ts >= bit: break
        if poz is not None or s[j] == 0 or not math.isfinite(atr[j]) or atr[j] <= 0: continue
        i = idx.get(karar_ts)                                           # sonraki 1 dk mum (karar anında başlayan)
        if i is None: continue
        yon = int(s[j]); o = m1[i][1]
        px = o * (1 + yon * yarim) * (1 + yon * kayma)
        sev = U.Seviyeler.sec(prof, **seviye)
        risk_birim = sev.sl_atr * atr[j] + 2 * px * (m.taker_pct + m.kayma_varsayim_pct) / 100
        q = 1.0 / risk_birim                                           # 1 R = 1 birim
        poz = U.Pozisyon(coin, yon, q, px, karar_ts, float(atr[j]), sev, prof.azami_pozisyon_dk * 60, m.ucret(q * px))
        # 1 dk mumlarla ilerle
        k = i; cikis = None
        while k < len(m1):
            t1, o1, h1, l1, c1 = m1[k][:5]
            if k > i and t1 != m1[k - 1][0] + 60:                      # veri boşluğu: açılıştan (boşluk) çık, işaretle
                cikis = ("veri_boslugu", o1, t1); break
            r = poz.bar_tetik(t1, o1, h1, l1, c1)
            if r:
                cikis = (r[0], r[1], t1 + 60 if r[0] == "azami_sure" else t1); break
            if t1 + 60 in bar_son: poz.bar_kapanisi(t1 + 60, c1)        # profil barı kapandı → trailing
            k += 1
        if cikis is None: break
        neden, seviye_px, cts = cikis
        cpx = seviye_px * (1 - yon * yarim) * (1 - yon * kayma)
        fo, bil, _ = U.fonlama(yon, q * px, karar_ts, cts, fonlama_oranlari, m)
        mu = U.muhasebe(yon, q, px, cpx, poz.giris_ucret, m.ucret(q * cpx), fo)
        sinif, kn = U.kanit_durumu(False, bil, m.ucret_dogrulandi)
        islemler.append(dict(karar_ts=int(karar_ts), cikis_ts=int(cts), yon=yon, giris=float(px), cikis=float(cpx), neden=neden,
                             net_r=float(mu["net"]), brut_r=float(mu["brut"]), ucret_r=float(mu["ucret"]), fonlama_r=float(mu["fonlama"]),
                             fonlama_bilinmeyen=bil, sinif=sinif, iz=len(poz.iz_log)))
        poz = None
    return islemler


def kanit(islemler, bagimsiz_test, en_az=U.RISK.en_az_kanit_n, B=500):
    """Karne kanıtı: net R serisi üzerinde blok bootstrap; sınıf yalnız bütün işlemler DOGRULANMIS ise DOGRULANMIS."""
    r = [x["net_r"] for x in islemler]
    ci = IST.blok_ci(r, B=B) if len(r) >= 2 else dict(n=len(r), ort=None, alt=None, ust=None, n_etkin=float(len(r)))
    ok, neden = IST.kabul(ci, en_az) if ci.get("alt") is not None else (False, "örneklem yok")
    tum = bool(islemler) and all(x["sinif"] == "DOGRULANMIS" for x in islemler)
    nedenler = sorted({"lab: 1 dk OHLC spread/kayma vekili (ölçüm değil)"} if not tum else set())
    if not U.UCRET_DOGRULANDI: nedenler.append("ücret kademesi doğrulanmadı")
    return dict(sozlesme=U.SC_LAB_PERP.hash(), n=ci.get("n"), ort=ci.get("ort"), alt=ci.get("alt"), ust=ci.get("ust"),
                n_etkin=ci.get("n_etkin"), pozitif_beklenti=ok, kabul_neden=neden, bagimsiz_test=bool(bagimsiz_test),
                sinif="DOGRULANMIS" if tum and not nedenler else "ARASTIRMA", neden=nedenler)


# ------------------------------------------------------------------------------------------------ otomatik optimizasyon
def _uzay(prof, uzay):
    u = {f"p_{k}": v for k, v in uzay.items()}
    u.update(sl=(*prof.sl_atr, False), tp=(*prof.tp_atr, False), iz_tetik=(*prof.iz_tetik_atr, False), iz_mesafe=(*prof.iz_mesafe_atr, False))
    return u


def _ayir(d):
    return {k[2:]: v for k, v in d.items() if k.startswith("p_")}, {k: d[k] for k in ("sl", "tp", "iz_tetik", "iz_mesafe")}


def optimize(mumlar_1dk, profil, coin, strateji, gelistirme, butce=20, tohum=20261205, yontem="otomatik", fonlama_oranlari=None):
    """Gösterge parametresi + SL/TP/trailing seviyeleri YALNIZ geliştirme penceresinde (3 ileri yürüyen kat, medyan ort. net R) seçilir.
    Dış / test penceresi bu fonksiyona hiç verilmez. Dönüş: dict(param, seviye, puan, yontem, deneme)."""
    from nexora.v8 import egitim as E
    prof = U.PROFILLER[profil] if isinstance(profil, str) else profil
    kod = strateji.split(":", 1)[1]
    uzay = _uzay(prof, strateji_listesi()[kod][1])
    g0, g1 = _ts(gelistirme[0]), _ts(gelistirme[1])
    veri = [x for x in mumlar_1dk if g0 <= x[0] < g1]
    katlar = [(g0 + (g1 - g0) * i // 4, g0 + (g1 - g0) * (i + 1) // 4) for i in range(1, 4)]

    def puan(d):
        p, sev = _ayir(d)
        if "yavas" in p and "hizli" in p and p["yavas"] <= p["hizli"]: return None
        if "ust" in p and "alt" in p and p["ust"] <= p["alt"]: return None
        ort = []
        for a, b in katlar:
            isl = backtest(veri, prof, coin, strateji, p, sev, fonlama_oranlari, bas=a, bit=b)
            if len(isl) < 5: return None
            ort.append(sum(x["net_r"] for x in isl) / len(isl))
        ort.sort(); return ort[len(ort) // 2]

    denemeler = []
    if yontem == "optuna" and not E._optuna_var():
        from nexora.v8.ml_adaptor import AdaptorYok
        raise AdaptorYok("optuna", "kurulu değil")
    if E._optuna_var() and yontem != "rastgele":
        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        def obj(tr):
            d = {k: (tr.suggest_int(k, int(lo), int(hi)) if tam else tr.suggest_float(k, lo, hi)) for k, (lo, hi, tam) in uzay.items()}
            s = puan(d); denemeler.append(dict(d=d, puan=s)); return -1e9 if s is None else s
        optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=tohum)).optimize(obj, n_trials=butce)
        ad = "optuna-tpe"
    else:
        g = random.Random(tohum); ad = "rastgele (optuna yok)"
        for _ in range(butce):
            d = {k: (g.randint(int(lo), int(hi)) if tam else g.uniform(lo, hi)) for k, (lo, hi, tam) in uzay.items()}
            denemeler.append(dict(d=d, puan=puan(d)))
    gec = [x for x in denemeler if x["puan"] is not None]
    if not gec: return dict(param=None, seviye=None, puan=None, yontem=ad, deneme=len(denemeler), neden="geliştirmede yeterli işlem yok")
    en = max(gec, key=lambda x: x["puan"]); p, sev = _ayir(en["d"])
    return dict(param=p, seviye=sev, puan=en["puan"], yontem=ad, deneme=len(denemeler))


def hucre(mumlar_1dk, profil, coin, strateji, gelistirme, test, dondurma, hakki=HL_HAKKI, butce=20, fonlama_oranlari=None, defter=None):
    """Bir karne hücresi: geliştirmede optimizasyon → (parametre dondurulur) → bağımsız test penceresinde TEK değerlendirme.
    Kullanım hakkı doğrulanmamışsa hücre RESEARCH (eğitim kanıtı değil); test penceresi bağımsız değilse bagimsiz_test=False."""
    hak_ok, hak_neden = hakki.egitim_izni()
    opt = optimize(mumlar_1dk, profil, coin, strateji, gelistirme, butce, fonlama_oranlari=fonlama_oranlari)
    bt_ok, bt_neden = bagimsiz_test_penceresi(test[0], test[1], dondurma, defter)
    if opt["param"] is None:
        return dict(profil=profil, coin=coin, strateji=strateji, durum="DATA_BLOCKED", neden=opt.get("neden"), optimizasyon=opt)
    isl = backtest(mumlar_1dk, profil, coin, strateji, opt["param"], opt["seviye"], fonlama_oranlari, bas=_ts(test[0]), bit=_ts(test[1]))
    k = kanit(isl, bt_ok)
    durum = "RESEARCH"
    gerekce = [n for n in (hak_neden, bt_neden) if n] + k["neden"]
    if not k["pozitif_beklenti"]: gerekce.append(f"pozitif beklenti yok: {k['kabul_neden']}")
    h = dict(profil=profil, coin=coin, strateji=strateji, param=opt["param"], seviye=opt["seviye"], optimizasyon=opt, kanit=k,
             durum=durum, gerekce=gerekce, veri_hakki=asdict(hakki), egitim_izni=hak_ok, onay=None, surum=LAB_SURUM,
             islem=len(isl), cikis_nedenleri={n: sum(1 for x in isl if x["neden"] == n) for n in {x["neden"] for x in isl}})
    h["hash"] = hashlib.sha256(json.dumps({k_: h[k_] for k_ in ("profil", "coin", "strateji", "param", "seviye")}, sort_keys=True,
                                          default=str).encode()).hexdigest()[:16]
    return h


def karne(hucreler):
    """scalp_paper.karne_yukle biçimi: {hucreler: {profil: {coin: {strateji: hücre}}}}."""
    out = {}
    for h in hucreler:
        if h.get("durum") == "DATA_BLOCKED": continue
        out.setdefault(h["profil"], {}).setdefault(h["coin"], {})[h["strateji"]] = h
    return dict(surum=LAB_SURUM, sozlesme=U.SC_LAB_PERP.hash(), hucreler=out, olusturma=time.time())
