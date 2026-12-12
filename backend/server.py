"""Bağımlılıksız NEXORA sunucusu (yalnızca Python stdlib).
Çalıştır: NEXORA_API_KEY=gizli123 python server.py"""
from nexora.dosya import json_oku, metin_oku, bayt_oku
import os, json, sqlite3, time, gzip, hashlib
from urllib.parse import urlsplit, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from nexora.core import Paper, CFG
from nexora.live_tracker import latency_from_db
from nexora.rapor import build_report
from nexora import model_kapisi, panel
from nexora import gizle as _gizle
_gizle.kur()
import glob, yedek, threading, time as _time
from nexora import kesif_api
from nexora.uyelik import Uyelik, UyelikHatasi
from nexora.hesap import HesapHatasi

_servis = {}
_servis_kilit = threading.Lock()

def _toplu_bilgi(mints):
    from nexora.token_bilgi import toplu
    return toplu(servis("bilgi"), mints)


def _sembollu_portfoy():
    from nexora import sembol
    p = paper.portfolio(); sembol.ekle(p["positions"], _toplu_bilgi, arkaplan=True); return p


def _sembollu_islemler():                                   # 5.26.1: son 50 kayıt + son 100 kopya; token sembolleriyle
    from nexora import sembol
    return sembol.ekle(paper.trades(50, kopya=100), _toplu_bilgi, arkaplan=True)


def servis(ad):
    """Ağa çıkan bileşenler yalnızca ilk kullanımda kurulur (anahtar yoksa ilgili uç nokta hata döner, sunucu çalışır)."""
    with _servis_kilit:
        if ad in _servis: return _servis[ad]
        from nexora.market import JupiterQuoter
        if "quoter" not in _servis: _servis["quoter"] = JupiterQuoter()
        if ad == "bilgi":
            from nexora.token_bilgi import TokenBilgi
            _servis[ad] = TokenBilgi(throttle=_servis["quoter"]._throttle)
        elif ad in ("helius", "decider", "dna"):
            from nexora.helius_client import HeliusClient
            if "helius" not in _servis: _servis["helius"] = HeliusClient(max_retries=2)
            if ad == "decider":
                from nexora.token_safety import TokenSafety
                from nexora.decision import Decider
                _servis[ad] = Decider(paper, _servis["quoter"], TokenSafety(_servis["helius"]))
            elif ad == "dna":
                import cuzdan_analiz
                from nexora.wallet_analysis import analyze, verdict
                fiyat = {"ts": 0, "v": None}
                def analiz_et(adres):
                    if fiyat["v"] is None or _time.time() - fiyat["ts"] > 600:
                        fiyat.update(v=cuzdan_analiz.sol_price(_servis["quoter"]), ts=_time.time())
                    m = analyze(cuzdan_analiz.fetch(_servis["helius"], adres), adres, fiyat["v"])
                    karar, why = verdict(m)
                    return m, karar, "; ".join(why)
                _servis[ad] = kesif_api.DnaServisi(os.getenv("DNA_DB", "nexora_dna.db"), analiz_et)
        return _servis[ad]

paper = Paper(os.getenv("NEXORA_DB", "nexora_paper.db"))
uyelik = Uyelik(os.getenv("UYELIK_DB", "nexora_uyelik.db"))
KAYIT_ONAY = os.getenv("NEXORA_KAYIT_ONAY", "0") == "1"      # varsayılan kapalı: kurulu uygulama eski kayıt akışını kullanır
_kasa = []
def kasa():
    """Borsa anahtarları için şifreleme kasası (ilk kullanımda yüklenir; anahtar dosyası KASA_ANAHTAR)."""
    if not _kasa:
        from nexora.kasa import Kasa
        _kasa.append(Kasa())
    return _kasa[0]
KOMISYON_PCT = float(os.getenv("KOMISYON_PCT", "20"))      # uygulama kâr payı (sanal gösterim)
KEY = os.getenv("NEXORA_API_KEY", "").strip()
# Telefonda yalnızca bu cihazdan erişilir. Sunucuda (N13) özel ağ adresi verilir: NEXORA_HOST=100.x.y.z
# 22.11: yenileme yavaşlığı. Tüm işlem geçmişini okuyan raporlar (her redle büyüyen tablo) her çekişte baştan hesaplanıyordu.
# Bunlar kısa süre önbellekte tutulur; portföy, işlemler, durum ve bildirimler önbelleksizdir (anlık).
ONBELLEK_SN = {"/havuz": 60, "/rapor": 60, "/kanit": 60, "/hazirlik": 60, "/defter": 30, "/tutarlilik": 60,
               "/sistem": 15, "/hl": 30, "/strateji": 30, "/yonlendirici": 30, "/ekosistemler": 60, "/gecmis": 30, "/asamalar": 60,
               }
_ONB, _ONB_KILIT = {}, __import__("threading").Lock()
HOST = os.getenv("NEXORA_HOST", "127.0.0.1")
PORT = int(os.getenv("NEXORA_PORT", "8000"))   # baştaki/sondaki boşluk anahtarı bozmasın

def _read_list(path):
    if not os.path.exists(path): return []
    return [l.strip() for l in open(path) if l.strip() and not l.lstrip().startswith("#")]

def takip_ozeti(limit=50):
    """Takip veritabanını SALT OKUNUR açar: cüzdan durumu, son sinyaller, gecikme."""
    path = os.getenv("TRACKER_DB", "nexora_tracker.db")
    if not os.path.exists(path): return dict(cuzdanlar=[], sinyaller=[], gecikme={})
    active = set(_read_list("wallets.txt")) - set(_read_list("kara_liste.txt"))
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    c.row_factory = sqlite3.Row
    try:
        cuz = [dict(r) for r in c.execute("SELECT wallet, errors, quarantined, last_error FROM tracker_wallets")
               if not active or r["wallet"] in active]
        sig = [dict(r) for r in c.execute("SELECT * FROM tracker_signals ORDER BY id DESC LIMIT ?", (limit,))]
        for r in sig:
            r.pop("token_delta", None); r.pop("quote", None)
            r.setdefault("source", "poll")
        return dict(cuzdanlar=cuz, sinyaller=sig, gecikme=latency_from_db(c))
    finally:
        c.close()

def _btc_halka():
    """Ana ekranın BTC halkası: sınamayı geçtiyse rejim v2, geçmediyse SMA100 trend motoru (ikisi de PAPER)."""
    from nexora import btc_v2, btc_trend_motor
    v2 = btc_v2.ozet()
    if v2["ana_motor"] == "v2" or not os.path.exists(os.getenv("BTC_TREND_DB", "nexora_btc_trend.db")):
        return dict(ana=v2["ana_motor"], maruziyet=v2.get("maruziyet"), kz_pct=v2.get("kz_pct"), tut_pct=v2.get("btc_tut_pct"),
                    oy=v2.get("oy"), oy_sayisi=btc_v2.OY_SAYISI, varlik=v2.get("varlik"), sonraki_karar_ts=sonraki_karar(v2.get("gun")))
    t = btc_trend_motor.ozet(Paper(os.getenv("BTC_TREND_DB", "nexora_btc_trend.db"), ekosistem="btc_trend", dagit=False))
    return dict(ana="sma100", maruziyet=1.0 if t["piyasada"] else 0.0, kz_pct=t["kz_pct"], tut_pct=t["btc_tut_pct"], varlik=t["toplam"],
                oy=v2.get("oy"), oy_sayisi=btc_v2.OY_SAYISI, sonraki_karar_ts=sonraki_karar(v2.get("gun")))


def sonraki_karar(son_gun, now=None):
    """BTC motorunun bir sonraki karar zamanı (UTC zamanlayıcı 00/06/12/18:19). Günün kararı verildiyse (son kapanmış gün = dün)
    ertesi gün 00:19; verilmediyse sıradaki deneme saati."""
    import datetime as _dt
    now = now or time.time()
    su = _dt.datetime.fromtimestamp(now, _dt.timezone.utc)
    dun = (su - _dt.timedelta(days=1)).strftime("%Y-%m-%d")
    gun0 = su.replace(hour=0, minute=19, second=0, microsecond=0)
    if son_gun == dun:
        return (gun0 + _dt.timedelta(days=1)).timestamp()
    for saat in (0, 6, 12, 18, 24):
        aday = gun0 + _dt.timedelta(hours=saat)
        if aday.timestamp() > now: return aday.timestamp()
    return (gun0 + _dt.timedelta(days=1)).timestamp()


def _ayar_risk(p=None):
    """Solana kopya motorunun geçerli risk ayarları + toplam risk sınırı (operasyon ve grup ekranı)."""
    from nexora import core as _core
    a = dict((p or paper).ayarlar()["gecerli"]); a["toplam_risk"] = _core.TOPLAM_RISK
    return a


def _btc_canli_fiyat():
    from nexora import piyasa_canli
    d = piyasa_canli.oku()
    if d.get("yas_sn") is None or d["yas_sn"] > 300: return None
    return next((x["fiyat"] for x in d["fiyatlar"] if x.get("coin") == "BTC"), None)


def _kopya_ozet_hesap():
    from nexora import uye_ekran
    return uye_ekran.kopya_ozet(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("TRACKER_DB", "nexora_tracker.db"))


def _cuzdanlar_hesap():
    return panel.cuzdanlar(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("TRACKER_DB", "nexora_tracker.db"))


def _onbellekli(anahtar, sure, fn, bekle=8.0):
    """6.0: ağır yanıt arka plan önbelleğinden; hazır değilse 'hazirlaniyor' (uygulama sıfır göstermez, sonra yeniden sorar)."""
    from nexora import arka_onbellek
    v, ts, hata = arka_onbellek.al(anahtar, sure, fn, bekle=bekle)
    if v is None:
        return dict(hazirlaniyor=True, hata=hata, _ts=None)
    return dict(v, _ts=ts, _hata=hata) if isinstance(v, dict) else v


GRUP_KODLARI = ("solana", "hl", "btc", "scalp")


def _grup_tek(kod, now, ayar=None):
    """Tek bir işlem grubunu hesaplar (bilinmeyen kod ya da veritabanı yoksa None).
    7.1.2: grup detayı yalnızca istenen grubu hesaplar. Önceden her /grup isteğinde dört grup birden hesaplanıyordu;
    yavaş sunucuda Scalping detayı uygulamanın 20 sn sınırını aşıp 'zaman aşımı' veriyordu."""
    from nexora import operasyon as O
    if kod == "solana":
        return O.grup_solana(os.getenv("NEXORA_DB", "nexora_paper.db"), now, _ayar_risk() if ayar is None else ayar,
                             baslangic=paper.start_cash, nabiz=paper.son_nabiz(), takip=len(panel._read_list("wallets.txt")))
    if kod == "hl": return O.grup_hl(os.getenv("HL_DB", "nexora_hl.db"), now)
    if kod == "btc": return O.grup_btc(os.getenv("BTC_V2_DB", "nexora_btc_v2.db"), now, fiyat=_btc_canli_fiyat())
    if kod == "scalp":                                  # 7.3: Scalping Master Robot (PAPER); 7.1 kayıtları arşiv olarak detayda
        return O.grup_scalp(os.getenv("SCALP_MASTER_DB", "nexora_scalp_master.db"), now, os.getenv("SCALP_DB", "nexora_scalp.db"))
    return None


def _gruplar(now=None):
    now = now or time.time()
    ayar = _ayar_risk()
    return [g for g in (_grup_tek(k, now, ayar) for k in GRUP_KODLARI) if g is not None], ayar


def _operasyon():
    """6.0 Yönetici Operasyon Merkezi: tek istekte özet kartları, gruplar, sermaye, risk, keşif, servisler, sistem, üyeler, aşamalar.
    Her bölüm ayrı korunur: biri okunamazsa yalnızca o bölüm None döner, ekran kilitlenmez."""
    from nexora import operasyon as O, saglik, piyasa_canli, hesap as _hs
    now = time.time(); out = dict(ts=now, hatalar={})
    def bolum(ad, fn):
        try: return fn()
        except Exception as e:
            out["hatalar"][ad] = f"{type(e).__name__}"; return None
    gr = bolum("gruplar", lambda: _gruplar(now))
    gruplar, ayar = gr if gr else ([], {})
    out["ozet"] = bolum("ozet", lambda: O.ozet_kartlari(gruplar, now))
    out["gruplar"] = [O.disa(g) for g in gruplar]
    out["sermaye"] = bolum("sermaye", lambda: O.sermaye(gruplar))
    out["risk"] = bolum("risk", lambda: O.risk_ozet(gruplar, ayar))
    def _kesif():
        c = _onbellekli("cuzdanlar", 120, _cuzdanlar_hesap, bekle=0.5)
        from nexora import komuta as Km
        h = Km._hl(os.getenv("HL_DB", "nexora_hl.db"), now - 86400)
        return O.kesif(None if c.get("hazirlaniyor") else c, (h or {}).get("lab"))
    out["kesif"] = bolum("kesif", _kesif)
    def _servisler():
        hl_s = piyasa_canli.saglik(now)
        nabiz = paper.son_nabiz()
        btc = next((g for g in gruplar if g["kod"] == "btc"), None)
        olc = [dict(ad="Veritabanı (paper defteri)", **O.db_gecikme(os.getenv("NEXORA_DB", "nexora_paper.db"))),
               dict(ad="Hyperliquid veri bağlantısı", durum="ok" if hl_s["yas_sn"] is not None and hl_s["yas_sn"] < 120 else "hata",
                    gecikme_ms=hl_s["gecikme_ms"], son_basari_ts=hl_s["son_basari_ts"], hata=hl_s["hata"]),
               dict(ad="Solana takip (Helius akışı)", durum="ok" if nabiz and now - nabiz < O.NABIZ_SN else "hata", gecikme_ms=None,
                    son_basari_ts=nabiz, hata=None if nabiz and now - nabiz < O.NABIZ_SN else "kalp atışı gecikti"),
               dict(ad="BTC rejim motoru", durum="ok" if btc and btc["durum"] in ("calisiyor", "durduruldu") else "hata", gecikme_ms=None,
                    son_basari_ts=(btc or {}).get("veri_ts"), hata=None if btc and btc["durum"] != "baglanti_yok" else "günlük karar gecikti")]
        return dict(systemd=saglik.servisler(), olcumler=olc, yavas_istekler=len(_YAVAS))
    out["servisler"] = bolum("servisler", _servisler)
    out["sistem"] = bolum("sistem", O.sistem_olcum)
    out["uyeler"] = bolum("uyeler", lambda: O.uyeler(os.getenv("UYELIK_DB", "nexora_uyelik.db"),
                                                    os.path.join(_hs.DIZIN, "hesaplar.db"), now))
    out["asamalar"] = bolum("asamalar", lambda: O.asamalar(panel.asamalar().get("rows")))
    out["piyasa"] = bolum("piyasa", lambda: piyasa_canli.oku(now))
    return out


def _komuta_onb(uye_id=None):
    """7.0: /komuta arka plan önbelleğinden (10 sn); istek hesaplamayı beklemez."""
    return _onbellekli(("komuta", uye_id, os.getenv("NEXORA_DB", "")), 10, lambda: _komuta(uye_id), bekle=1.5)


def _operasyon_onb():
    """7.0: /operasyon arka plan önbelleğinden (12 sn); istek hesaplamayı beklemez."""
    return _onbellekli(("operasyon", os.getenv("NEXORA_DB", ""), os.getenv("HL_DB", "")), 12, _operasyon, bekle=1.5)


def _onbellek_bosalt():
    """Kontrol komutlarından sonra (durdur/başlat, kopyaya al) bayat durum gösterilmesin."""
    global _TURBO_GENERATION
    with _TURBO_META_LOCK:
        _TURBO_GENERATION += 1
        _TURBO_GROUP_CACHE.clear()
    from nexora import arka_onbellek
    arka_onbellek.sil(lambda k: isinstance(k, tuple) and k[:1] in (("komuta",), ("operasyon",)))


def _durum_agir():
    """/durum'un yavaş kısmı: yapay zekâ filtresinin model dosyası (her çağrıda baştan okunup çözülüyordu) ve etiket
    veritabanı sayımı (iç içe EXISTS). Telefon bunu her 15 sn'de istediği için bellek ve süre patlıyordu."""
    return dict(model_filtre=model_kapisi.ModelKapisi().durum(), yz=_yz_ozet())


def _durum_kurucu():
    """7.0.2: hızlı alanlar (acil durdurma, takip nabzı, ayarlar) her istekte canlı; ağır kısım arka plan önbelleğinden
    (2 dk, bayatken arka planda yenilenir; ilk hesap en çok 2 sn beklenir, yetişmezse alanlar boş gelir)."""
    ek = _onbellekli(("durum_agir", os.getenv("ETIKET_DB", "")), 120, _durum_agir, bekle=1.5)
    return dict(mod="PAPER", gercek_islem="KAPALI", acil_durdurma=paper.killed(), ayarlar=paper.ayarlar()["gecerli"],
                takip_nabiz=paper.son_nabiz(), model_filtre=ek.get("model_filtre"), yz=ek.get("yz"))


def _canli(uye_id=None, cuzdansiz=None):
    """7.0 TEK HAFİF İSTEK: telefonun 15 sn'lik döngüsü yalnızca bunu ister (eskiden 7 ayrı istek). Durum, portföy, ana ekran
    özeti ve (kurucuda) operasyon özeti. Her parça ayrı korunur: biri hata verirse yalnızca o parça None döner."""
    out = dict(ts=time.time(), hatalar={})
    def parca(ad, fn):
        try: return fn()
        except Exception as e:
            out["hatalar"][ad] = type(e).__name__; return None
    if uye_id is None:
        out["durum"] = parca("durum", _durum_kurucu)
        out["portfoy"] = parca("portfoy", _sembollu_portfoy)
        out["komuta"] = parca("komuta", _komuta_onb)
        out["operasyon"] = parca("operasyon", _operasyon_onb)
    else:
        from nexora import hesap as _hs
        out["durum"] = dict(mod="PAPER", gercek_islem="KAPALI", acil_durdurma=paper.killed(), takip_nabiz=paper.son_nabiz(), rol="uye")
        out["portfoy"] = parca("portfoy", lambda: cuzdansiz(_hs.portfoy(uye_id)))
        out["komuta"] = parca("komuta", lambda: _komuta_onb(uye_id))
    return out


_TURBO_GROUP_LOCKS = {k: threading.Lock() for k in ("hl", "scalp", "scalp:ozet", "scalp:seriler")}
_TURBO_GROUP_CACHE = {}
_TURBO_GENERATION = 0
_TURBO_META_LOCK = threading.Lock()
_TURBO_HEAVY_LOCK = threading.Lock()


def _turbo_group(kod):
    if kod not in _TURBO_GROUP_LOCKS:
        return _grup_detay(kod)
    with _TURBO_GROUP_LOCKS[kod]:
        with _TURBO_META_LOCK:
            generation = _TURBO_GENERATION
            hit = _TURBO_GROUP_CACHE.get(kod)
            if hit and hit[0] == generation and time.monotonic() - hit[1] < 5:
                return hit[2]
        with _TURBO_HEAVY_LOCK:
            if kod == "scalp:ozet":
                value = _turbo_fast_summary()
            elif kod == "scalp:seriler":
                value = _turbo_fast_charts()
            else:
                value = _grup_detay(kod)
        with _TURBO_META_LOCK:
            if isinstance(value, dict) and not value.get("veri_yok") and generation == _TURBO_GENERATION:
                _TURBO_GROUP_CACHE[kod] = (generation, time.monotonic(), value)
        return value


def _turbo_fast_summary():
    from nexora import operasyon as O, scalp_ekran
    now = time.time()
    g = _grup_tek("scalp", now)
    if g is None:
        return {"kod": "scalp", "veri_yok": True}
    out = O.disa(g)
    out["maks_dusus_pct"] = O.maks_dusus(g["_egri"], now)
    out.update(scalp_ekran.turbo_ozet_detay(g, now))
    out["kontrol"] = True
    return _turbo_section(out, "ozet")


def _turbo_fast_charts():
    from nexora import operasyon as O
    now = time.time()
    g = _grup_tek("scalp", now)
    if g is None:
        return {"kod": "scalp", "veri_yok": True}
    return {"kod": "scalp", "bolum": "seriler", "veri": {
        a: O.seri(g["_egri"], now, a) for a in list(O.ARALIKLAR) + ["TUM"]}}


def _turbo_section(value, section):
    """Explicit opt-in projection. Never alter cached full response."""
    if not isinstance(value, dict) or value.get("veri_yok"):
        return value
    if section == "ozet":
        out = {k: v for k, v in value.items() if k not in (
            "seriler", "acik_liste", "kapanan_liste", "scalp",
            "arsiv", "stratejiler", "robot", "havuz")}
        scalp = value.get("scalp") or {}
        out["scalp"] = {k: scalp[k] for k in (
            "surum", "paper", "uyari", "durum_metni", "genel", "risk"
        ) if k in scalp}
        out["bolum"] = "ozet"
        return out
    scalp = value.get("scalp") or {}
    if section in ("radar", "acik", "gecmis", "golge_gecmis", "gostergeler", "stratejiler", "ogrenme", "kripton", "risk"):
        return {"kod": "scalp", "bolum": section, "veri": scalp.get(section)}
    if section in ("seriler", "arsiv", "havuz", "acik_liste", "kapanan_liste"):
        return {"kod": "scalp", "bolum": section, "veri": value.get(section)}
    raise ValueError("bilinmeyen bolum")


def _grup_detay(kod, uye_id=None):
    """6.0 grup detay ekranı: metrikler, tüm aralıklarda değer serisi, açık ve kapanan pozisyonlar, ayarlar, kontrol yeteneği.
    Üye yalnızca kendi Solana hesabını görür."""
    from nexora import operasyon as O, sembol
    now = time.time()
    if uye_id is not None:
        if kod != "solana": return None
        from nexora import hesap as _hs
        k = _hs._kayit(uye_id)
        if not k: return dict(kod="solana", hesap_yok=True)
        yol = os.path.join(_hs.DIZIN, f"uye_{int(uye_id)}.db")
        g = O.grup_solana(yol, now, _ayar_risk(_hs._hesap(uye_id)), baslangic=k["baslangic"], nabiz=paper.son_nabiz())
    else:
        g = _grup_tek(kod, now)                         # 7.1.2: yalnızca istenen grup
    if g is None: return dict(kod=kod, veri_yok=True)
    out = O.disa(g)
    out["seriler"] = {a: O.seri(g["_egri"], now, a) for a in list(O.ARALIKLAR) + ["TUM"]}
    out["maks_dusus_pct"] = O.maks_dusus(g["_egri"], now)
    acik, kapanan = g["_acik"], g["_kapanan"]
    if kod == "solana":
        adlar = sembol.bul([x["token"] for x in acik + kapanan], _toplu_bilgi, arkaplan=True) or {}
        for x in acik + kapanan: x["sembol"] = adlar.get(x["token"]) or ""
        out["ayarlar"] = _ayar_risk() if uye_id is None else None
    if uye_id is not None:
        from nexora.uye_ekran import takma_ad
        for x in acik + kapanan:
            if x.get("wallet"): x["wallet"] = takma_ad(x["wallet"])
    out["acik_liste"], out["kapanan_liste"] = acik, kapanan
    if kod == "btc": out["gunler"] = g.get("_gunler")
    if kod == "scalp":
        from nexora import scalp_ekran               # 7.3: Master sekmeleri (scalp) + 7.1 arşivi (arsiv)
        out.update(scalp_ekran.detay(g, now))
        arsiv = out.get("arsiv") or {}
        out["stratejiler"], out["robot"] = arsiv.get("stratejiler"), arsiv.get("robot")   # 7.2 uygulaması uyumluluğu
        from nexora import scalp_havuz               # 7.2: scalper gölge havuzu (yalnızca detayda; genel liste yavaşlamaz)
        out["havuz"] = scalp_havuz.ozet(os.getenv("SCALP_HAVUZ_DB", "nexora_scalp_havuz.db"), now)
    out["kontrol"] = uye_id is None                     # başlat/durdur yalnızca kurucuda
    return out


def _grup_kontrol(kod, durdur):
    """6.0: grup(ları) durdur/başlat. Durdurma YALNIZCA yeni pozisyon açılışını keser; açık pozisyonlar kapatılmaz.
    Yanıt, yazılan durumu veritabanından GERİ OKUYARAK verir (uygulama sunucu onayı olmadan başarı göstermez)."""
    from nexora import hl_paper, btc_v2, scalp
    kodlar = ("solana", "hl", "btc", "scalp") if kod == "hepsi" else (kod,)
    if any(k not in ("solana", "hl", "btc", "scalp") for k in kodlar): raise ValueError("bilinmeyen grup")
    sonuc = {}
    for k in kodlar:
        if k == "solana":
            paper.set_kill(durdur); sonuc[k] = paper.killed()
        elif k == "hl":
            yol = os.getenv("HL_DB", "nexora_hl.db")
            if not os.path.exists(yol): sonuc[k] = None; continue
            hl_paper.durdur_yaz(yol, durdur)
            c = sqlite3.connect(f"file:{yol}?mode=ro", uri=True, timeout=5)
            try: r = c.execute("SELECT v FROM hlp_durum WHERE k='durduruldu'").fetchone()
            finally: c.close()
            sonuc[k] = bool(r and r[0])
        elif k == "scalp":                              # 7.3: Master robot; 7.1 arşivi de durdurulur (zaten işlem açmaz)
            from nexora import scalp_master
            yol = os.getenv("SCALP_MASTER_DB", "nexora_scalp_master.db")
            if not os.path.exists(yol): sonuc[k] = None; continue
            scalp_master.durdur_yaz(durdur, yol)
            eski = os.getenv("SCALP_DB", "nexora_scalp.db")
            if os.path.exists(eski): scalp.durdur_yaz(durdur, eski)
            c = sqlite3.connect(f"file:{yol}?mode=ro", uri=True, timeout=5)
            try: r = c.execute("SELECT v FROM sm_durum WHERE k='durduruldu'").fetchone()
            finally: c.close()
            sonuc[k] = bool(r and r[0])
        else:
            yol = os.getenv("BTC_V2_DB", "nexora_btc_v2.db")
            btc_v2.durdur_yaz(durdur, yol)
            db = btc_v2.baglan(yol)
            try: sonuc[k] = bool(btc_v2._al(db, "durduruldu"))
            finally: db.close()
    return dict(durduruldu=sonuc, ok=all(v == durdur for v in sonuc.values() if v is not None),
                not_="Durdurma yeni pozisyon açılışını keser; açık pozisyonlar kapatılmaz, çıkış kuralları sürer.")


def _komuta(uye_id=None):
    from nexora import komuta, sembol, piyasa_canli
    bul = lambda ms: sembol.bul(ms, _toplu_bilgi, arkaplan=True)
    if uye_id is None:
        k = komuta.ozet(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("HL_DB", "nexora_hl.db"),
                        os.getenv("BTC_V2_DB", "nexora_btc_v2.db"), btc=_btc_halka(), sembol_bul=bul,
                        gunluk_limit=paper.limit("daily_loss_pct"), maks_poz=paper.limit("max_positions"))
    else:
        from nexora import hesap as _hs
        if not _hs.durum(uye_id)["var"]: k = komuta.ozet(None, uye=True)
        else:
            p = _hs._hesap(uye_id)
            k = komuta.ozet(p.path, uye=True, sembol_bul=bul, gunluk_limit=p.limit("daily_loss_pct"), maks_poz=p.limit("max_positions"))
    k["piyasa"] = piyasa_canli.oku()                         # 5.38: canlı fiyat şeridi (arka planda yenilenir, istek beklemez)
    return k


def _yz_ozet():
    """Uygulamadaki Yapay Zekâ Çekirdeği kartı için: etiketlenen sinyal sayısı ve hedef."""
    try:
        from nexora.etiket import ozet
        o = ozet(os.getenv("ETIKET_DB", "nexora_etiket.db"))
        return None if o is None else {k: o[k] for k in ("etiketli", "hedef", "ilerleme_pct", "izleniyor")}
    except Exception:
        return None


YAVAS_SN = 3.0
_YAVAS = __import__("collections").deque(maxlen=30)      # son yavaş istekler (sistem ekranı ve günlük)


class H(BaseHTTPRequestHandler):
    # 5.37.3: HTTP/1.1 ile telefon bağlantıyı yeniden kullanır (Tailscale üzerinden her istekte yeni bağlantı kurmak mobil
    # ağda kopmalara yol açıyordu). Boşta kalan bağlantı 60 sn sonra kapanır.
    protocol_version = "HTTP/1.1"
    timeout = 60

    def _sure_kaydet(self, code):
        t0 = getattr(self, "_t0", None)
        if t0 is None: return
        sn = time.time() - t0; self._t0 = None
        if sn >= YAVAS_SN:
            yol = urlsplit(self.path).path
            _YAVAS.append(dict(ts=round(time.time()), yol=yol, sn=round(sn, 2), kod=code))
            print(f"[yavaş istek] {self.command} {yol} {sn:.1f} sn ({code})", flush=True)

    def _send(self, code, obj):
        self._sure_kaydet(code)
        b = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
        k = getattr(self, "_onb", None)
        if k is not None and code == 200:
            with _ONB_KILIT: _ONB[k] = (time.time(), b)
        self._govde(code, b)

    def _govde(self, code, b, tur="application/json"):
        """7.0 bağlantı: (1) ETag — telefon aynı veriyi If-None-Match ile sorarsa 304 ve boş gövde döner (veri tekrar gönderilmez);
        (2) gzip — telefon kabul ediyorsa 1 KB üstü yanıt sıkıştırılır (JSON'da ~%75-85 küçülür). Mobil ağ + Tailscale'de
        zaman aşımlarının ana nedeni büyük, sıkıştırmasız ve her 15 sn'de tekrar gönderilen yanıtlardı."""
        etag = None
        if code == 200:
            etag = '"' + hashlib.sha1(b).hexdigest()[:20] + '"'
            if (self.headers.get("If-None-Match") or "").strip() == etag:
                try:
                    self.send_response(304); self.send_header("ETag", etag); self.send_header("Content-Length", "0"); self.end_headers()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                return
        gz = len(b) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or "").lower()
        if gz: b = gzip.compress(b, 5)
        try:
            self.send_response(code); self.send_header("Content-Type", tur + ("; charset=utf-8" if tur == "application/json" else ""))
            if etag: self.send_header("ETag", etag)
            if gz: self.send_header("Content-Encoding", "gzip"); self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError):
            pass    # telefon yanıtı beklemeden ayrıldı (ekran değişti / ağ koptu): sunucu hatası değil, kayda yazılmaz
    def _yedek_gonder(self):
        dosyalar = sorted(glob.glob(os.path.join("yedekler", "nexora_*.tar.gz")))
        if not dosyalar: self._send(404, {"hata": "yedek yok"}); return
        yol = dosyalar[-1]
        b = bayt_oku(yol)
        self.send_response(200); self.send_header("Content-Type", "application/gzip")
        self.send_header("X-Yedek-Ad", os.path.basename(yol)); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def _dna(self, adres, yenile):
        try:
            self._send(200, servis("dna").getir(adres, yenile))
        except ValueError as e: self._send(400, {"hata": str(e)})
        except PermissionError as e: self._send(429, {"hata": str(e)})
        except Exception as e: self._send(502, {"hata": f"analiz yapılamadı: {type(e).__name__}"})

    # ---- Rol ayrımı. kurucu: API anahtarı ya da rolü 'kurucu' olan üye oturumu. uye: herhangi bir geçerli üye oturumu.
    # Üye yalnızca UYE_GET listesindeki okumaları ve kendi /uye/* işlemlerini yapabilir; geri kalan her şey kurucuya aittir.
    # Yetki SUNUCUDA denetlenir: uygulama kurcalansa bile üye kurucu işlemi yapamaz.
    UYE_GET = {"/durum", "/portfoy", "/islemler", "/gecmis", "/radar", "/uye/ben", "/uye/borsa", "/uye/bakiye", "/uye/bot",
               "/kopya-ozet", "/asistan", "/uye/risk", "/komuta", "/grup", "/canli"}   # 5.26.0: yeni üye ekranları · N30 kişisel risk · 5.37 komuta
    ACIK_POST = {"/uye/kayit", "/uye/giris", "/uye/sifre-unut", "/uye/sifre-sifirla", "/uye/cikis"}

    def _yetki(self):
        # API_ANAHTARI_KAPALI=1: kurucu yalnızca e-posta + parola + iki adımlı kodla girer (anahtar yolu kapanır)
        if KEY and os.getenv("API_ANAHTARI_KAPALI") != "1" and (self.headers.get("X-API-Key") or "").strip() == KEY: return "kurucu"
        u = uyelik.uye((self.headers.get("X-Oturum") or "").strip())
        if not u: return None
        return "kurucu" if u.get("rol") == "kurucu" else "uye"

    def _izin(self, yol, post):
        """Bu isteğe izin var mı? Yoksa yanıtı gönderir ve (False, None) döner."""
        if post and yol in self.ACIK_POST: return True, self._yetki()
        y = self._yetki()
        if y is None: self._send(401, {"hata": "yetkisiz"}); return False, None
        if y == "kurucu" or (post and yol.startswith("/uye/")) or (not post and yol in self.UYE_GET): return True, y
        self._send(403, {"hata": "bu işlem yalnızca kurucu içindir"}); return False, y

    @staticmethod
    def _cuzdansiz(o):
        """Üyeye giden veride kaynak cüzdan adresleri gizlenir (takip listesi kurucunundur)."""
        if isinstance(o, list): return [H._cuzdansiz(x) for x in o]
        if isinstance(o, dict): return {k: ("gizli" if k == "wallet" and v else H._cuzdansiz(v)) for k, v in o.items()}
        return o

    def _uye(self):
        u = uyelik.uye((self.headers.get("X-Oturum") or "").strip())
        if not u: self._send(401, {"hata": "oturum yok veya süresi doldu"})
        return u

    def _uye_islem(self, yol, raw):
        try: d = json.loads(raw or b"{}")
        except ValueError: d = {}
        try:
            if yol == "/uye/kayit":
                if KAYIT_ONAY:                       # e-posta onaylı kayıt (yeni uygulama sürümü bu adımı gösterir)
                    if d.get("kod"):
                        self._send(200, {"oturum": uyelik.kayit_onayla(d.get("eposta"), d.get("kod"))}); return
                    from nexora import eposta as _ep
                    def _kayit_kodu_yolla(alici, kod):
                        _ep.gonder(alici, "NEXORA e-posta onay kodu",
                                   f"NEXORA hesabınızı onaylamak için kodunuz: {kod}\n\n30 dakika geçerlidir. Siz istemediyseniz bu e-postayı yok sayın.")
                    try:
                        self._send(200, uyelik.kayit_iste(d.get("eposta"), d.get("parola"), d.get("davet"), gonder=_kayit_kodu_yolla)); return
                    except _ep.EpostaHatasi:
                        self._send(503, {"hata": "onay kodu şu an gönderilemedi, biraz sonra tekrar deneyin"}); return
                self._send(200, {"oturum": uyelik.kayit(d.get("eposta"), d.get("parola"), d.get("davet"))}); return
            if yol == "/uye/giris": self._send(200, {"oturum": uyelik.giris(d.get("eposta"), d.get("parola"), kod=d.get("kod"))}); return
            if yol == "/uye/sifre-unut":                    # şifre sıfırlama kodu e-postayla gider; hesap var/yok aynı yanıt
                from nexora import eposta as _ep
                def _kod_yolla(alici, kod):
                    try:
                        _ep.gonder(alici, "NEXORA şifre sıfırlama kodu",
                                   f"Şifre sıfırlama kodunuz: {kod}\n\n30 dakika geçerlidir. Bu isteği siz yapmadıysanız bu e-postayı yok sayın.")
                    except (_ep.EpostaHatasi, OSError, RuntimeError) as e:
                        print(f"[nexora] sıfırlama e-postası gönderilemedi: {type(e).__name__}", flush=True)   # kod ve adres loglanmaz
                uyelik.sifre_sifirla_iste(d.get("eposta"), _kod_yolla)
                self._send(200, {"ok": True}); return
            if yol == "/uye/sifre-sifirla":
                self._send(200, {"oturum": uyelik.sifre_sifirla(d.get("eposta"), d.get("kod"), d.get("yeni"))}); return
            if yol == "/uye/cikis": uyelik.cikis((self.headers.get("X-Oturum") or "").strip()); self._send(200, {"ok": True}); return
            u = self._uye()
            if not u: return
            if yol == "/uye/parola":                         # N35: parola değiştir; tüm oturumlar kapanır, bu cihaza yeni oturum verilir
                tok = uyelik.parola_degistir(u["id"], d.get("eski"), d.get("yeni"))
                self._send(200, {"oturum": tok}); return
            if yol == "/uye/2fa/kur": self._send(200, uyelik.iki_adim_kur(u["id"])); return          # N35 iki adımlı doğrulama
            if yol == "/uye/2fa/onayla": uyelik.iki_adim_onayla(u["id"], d.get("kod")); self._send(200, {"ok": True}); return
            if yol == "/uye/2fa/kapat": uyelik.iki_adim_kapat(u["id"], d.get("parola"), d.get("kod")); self._send(200, {"ok": True}); return
            if yol == "/uye/oturumlari-kapat":               # N35: tüm oturumları kapat (kayıp cihaz için)
                uyelik.tum_oturumlari_kapat(u["id"]); self._send(200, {"ok": True}); return
            if yol == "/uye/bot":                            # 5.27: botu başlat/kapat; kapatma onay ister
                from nexora import hesap as _hs
                if d.get("ac") is True:
                    self._send(200, _hs.bot_ac(u["id"], d.get("baslangic"), oncelik=(u.get("rol") == "kurucu"))); return
                r_ = _hs.bot_kapat(u["id"], onay=d.get("onay"))
                self._send(200, r_); return
            if yol == "/uye/risk":                           # N30: kişisel risk ayarı; yalnızca sistemden sıkı ya da eşit
                from nexora import hesap as _hs
                self._send(200, _hs.risk_degistir(u["id"], d)); return
            if yol == "/uye/portfoy":                        # eski yol: kullanılmıyor (bakiye artık kendi hesabında)
                self._send(410, {"hata": "bu uç kaldırıldı; /uye/bot kullanın"}); return
            if yol == "/uye/borsa":                          # N29: borsa API anahtarı bağla/kaldır (yalnızca okuma)
                if d.get("sil"): self._send(200, dict(borsalar=uyelik.borsa_sil(u["id"], d.get("borsa")))); return
                from nexora import borsa_hesap
                self._send(200, dict(borsalar=uyelik.borsa_bagla(u["id"], d.get("borsa"), d.get("api_key"), d.get("api_secret"),
                                                                 d.get("passphrase"), kasa(), borsa_hesap.Istemci))); return
            if yol == "/uye/baglanti":
                if d.get("sil"): uyelik.baglanti_sil(u["id"], d.get("tur"))
                else: uyelik.baglanti_kaydet(u["id"], d.get("tur"), d.get("adres"))
                self._send(200, uyelik.profil(u))
        except UyelikHatasi as e: self._send(400, {"hata": str(e)})
        except HesapHatasi as e: self._send(400, {"hata": str(e)})         # 5.27: bot/hesap hatası
        except PermissionError as e: self._send(429, {"hata": str(e)})
        except ValueError: self._send(500, {"hata": "sunucu kasası okunamadı"})        # ayrıntı (anahtar vb.) yanıta yazılmaz

    def _genesis(self):
        kimlik = {"mode": "RESEARCH_ONLY", "activation": False, "financial_approval": False}
        try:
            from nexora import genesis_api
            o = genesis_api.genesis_ozet(os.getenv("NEXORA_GENESIS_ROOT") or "/opt/nexora-genesis")
            self._send(o.pop("http_durumu"), o)
        except FileNotFoundError:
            self._send(503, dict(kimlik, hata="GENESIS verisi yok", error_code="GENESIS_SOURCE_MISSING"))
        except (ValueError, KeyError, TypeError, OSError) as e:    # boyut/etkinleştirme/biçim: fail-closed, ayrıntısız
            self._send(503, dict(kimlik, hata="GENESIS verisi doğrulanamadı", error_code="GENESIS_INVALID:" + type(e).__name__))

    def _report_snapshot(self, route, compute):
        """V27 (üretim server.py): ağır kurucu raporları sınırlı anlık görüntüden (report_snapshot, TTL; TTL*3 sonrası 503).
        Yalnız RAPOR gösterimi içindir; robot kontrol/tazelik kararlarında KULLANILMAZ."""
        from nexora_claude.report_snapshot import read
        self._onb = None
        status, payload = read(route, compute)
        self._send(status, payload)

    def _robot_uretim(self, method, parts, raw):
        """V26: üretim server.py'deki robot yolları (kontrol zinciri KAPALIYKEN). Yalnız kurucu (_izin), sorgu
        parametresi reddedilir, gövde boyutu üretimdeki sınırlarla aynı. True dönerse yanıt gönderilmiştir."""
        from nexora_claude.robot_bridge import events, handles
        yol = parts.path
        if handles(method, yol):
            self._onb = None
            if method == "POST":
                if parts.query: self.close_connection = True; self._send(403, {"hata": "kurucu yetkisi gerekli"}); return True
                try:
                    if not 0 < len(raw) <= 16384: raise ValueError("length")
                    govde = json.loads(raw)
                except (ValueError, TypeError):
                    self.close_connection = True; self._send(400, {"hata": "geçersiz istek"}); return True
                self._send(*events("POST", yol, {}, govde)); return True
            self._send(*events("GET", yol, parse_qs(parts.query), None)); return True
        if yol == "/nexora-robot" and method == "GET":
            self._onb = None
            if parts.query: self._send(403, {"hata": "kurucu yetkisi gerekli"}); return True
            from nexora_robot_api import read
            self._send(*read()); return True
        if yol == "/nexora-robot/control" and method == "POST":
            self._onb = None
            if parts.query: self._send(403, {"hata": "kurucu yetkisi gerekli"}); return True
            try:
                if not 0 < len(raw) <= 4096: raise ValueError("length")
                d = json.loads(raw)
            except (ValueError, TypeError):
                self.close_connection = True; self._send(400, {"hata": "geçersiz istek"}); return True
            from nexora_robot_api import control
            self._send(*control(d)); return True
        return False

    def do_GET(self):
        self._t0 = time.time()
        parts = urlsplit(self.path)
        if parts.path == "/ping":                           # 7.0 bağlantı testi: kimlik gerektirmez, yalnızca canlılık ve zaman
            self._send(200, dict(ok=True, ts=time.time())); return
        izin, yetki = self._izin(parts.path, False)
        if not izin: return
        if parts.path.startswith("/nexora-robot") and os.getenv("NEXORA_KONTROL_ZINCIRI") == "1":
            from nexora_claude import sunucu_baglama        # V22-11: geliştirme kontrol zinciri (varsayılan KAPALI)
            self._send(*sunucu_baglama.baglama().isle("GET", parts.path, parts.query, b"", yetki)); return
        if parts.path.startswith("/nexora-robot") and self._robot_uretim("GET", parts, b""): return
        if parts.path == "/genesis":                        # V25: GENESIS araştırma özeti (salt okunur; yalnız kurucu: _izin)
            self._genesis(); return
        if parts.path == "/nexora-gozlem":                  # V27 (üretim): gözlem özeti, salt okunur dosya; yalnız kurucu (_izin)
            self._onb = None
            if parts.query:
                self._send(400, {"hata": "parametre desteklenmiyor"}); return
            from nexora_observation_api import snapshot
            self._send(*snapshot()); return
        self._onb = None
        sure = ONBELLEK_SN.get(parts.path)
        if sure and yetki == "kurucu" and not parts.query and parts.path not in ("/rapor", "/hazirlik", "/defter", "/gecmis"):   # 22.11 (+V27: report_snapshot yolları hariç)
            k = (parts.path, yetki)
            with _ONB_KILIT: v = _ONB.get(k)
            if v and time.time() - v[0] < sure:
                self._sure_kaydet(200); self._govde(200, v[1]); return
            self._onb = k
        if yetki == "uye":                                  # üye: sınırlı ve cüzdansız görünüm
            if parts.path == "/durum":
                self._send(200, dict(mod="PAPER", gercek_islem="KAPALI", acil_durdurma=paper.killed(), takip_nabiz=paper.son_nabiz(),
                                     rol="uye")); return
            # 5.27: üye ekranları yalnızca kendi ayrı paper hesabını görür; ortak motor verisi üyeye gösterilmez
            from nexora import hesap as _hs
            u_ = uyelik.uye((self.headers.get("X-Oturum") or "").strip())
            if parts.path == "/portfoy": self._send(200, self._cuzdansiz(_hs.portfoy(u_["id"]))); return
            if parts.path == "/islemler": self._send(200, self._cuzdansiz(_hs.islemler(u_["id"]))); return
            if parts.path == "/uye/bot": self._send(200, _hs.durum(u_["id"])); return
            if parts.path == "/gecmis": self._send(200, []); return      # 5.27: ortak motor geçmişi üyeye gösterilmez; hesap sıfırdan başlar
            if parts.path == "/komuta": self._send(200, _komuta_onb(u_["id"])); return   # 5.37: yalnızca kendi Solana hesabı
            if parts.path == "/canli": self._send(200, _canli(u_["id"], self._cuzdansiz)); return   # 7.0: tek hafif istek
            if parts.path == "/grup":                                                # 6.0: yalnızca kendi Solana hesabı
                d = _grup_detay((parse_qs(parts.query).get("kod") or [""])[0], u_["id"])
                self._send(200 if d else 403, d or {"hata": "bu grup yalnızca kurucuya açık"}); return
            if parts.path == "/uye/bakiye":
                self._send(200, _hs.bakiye(u_["id"], KOMISYON_PCT)); return
            if parts.path == "/asistan":
                d_ = _hs.portfoy(u_["id"])
                self._send(200, dict(ozet=dict(hesap_var=d_["var"], bot=d_["bot"], bakiye=d_["equity"], kar_zarar=d_["pnl"],
                                               acik_pozisyon=len(d_["positions"])), kisisel=True)); return
        if parts.path == "/yedek/son": self._yedek_gonder(); return
        if parts.path == "/komuta": self._send(200, _komuta_onb()); return   # 5.37 ana ekran; 7.0 arka plan önbelleği
        if parts.path == "/operasyon": self._send(200, _operasyon_onb()); return  # 6.0 Operasyon Merkezi; 7.0 arka plan önbelleği
        if parts.path == "/canli": self._send(200, _canli()); return          # 7.0: telefonun tek hafif isteği
        if parts.path == "/uyeler":                                           # 6.0: üye listesi (yalnızca kurucu; e-posta maskeli)
            from nexora import operasyon as _op, hesap as _hs
            self._send(200, dict(uyeler=_op.uye_listesi(os.getenv("UYELIK_DB", "nexora_uyelik.db"), os.path.join(_hs.DIZIN, "hesaplar.db")))); return
        if parts.path == "/grup":                                             # 6.0: işlem grubu detayı (solana | hl | btc)
            q = parse_qs(parts.query)
            kod = (q.get("kod") or [""])[0]
            section = (q.get("bolum") or [""])[0]
            allowed = ("ozet", "radar", "acik", "gecmis", "golge_gecmis", "gostergeler", "stratejiler", "ogrenme", "kripton", "risk", "seriler", "arsiv", "havuz", "acik_liste", "kapanan_liste")
            if section and (kod != "scalp" or section not in allowed):
                self._send(400, {"hata": "bilinmeyen bolum"}); return
            if kod == "scalp" and section in ("ozet", "seriler"):
                d = _turbo_group(kod + ":" + section)
            else:
                d = _turbo_group(kod)
                if section and d:
                    d = _turbo_section(d, section)
            self._send(200 if d else 404, d or {"hata": "bilinmeyen grup"}); return
        if parts.path == "/havuz":                                            # 8.0 İndikatör Havuzu (Scalping, BTC, HL; yalnız kurucu)
            from nexora import havuz_ekran
            self._send(200, havuz_ekran.ekran(time.time())); return
        if parts.path == "/kripton-arsiv":                                    # NATIVE V2: Kripton araştırma arşivi (isteğe bağlı; kurucu)
            from nexora import scalp_ekran
            g = _grup_tek("scalp", time.time())
            self._send(200 if g else 404, scalp_ekran.kripton_arsiv(g, time.time()) if g else {"hata": "veri yok"}); return
        if parts.path == "/borsa":                          # Platform 2 (borsa) paper portföyü
            from nexora import borsa_liste
            yol = os.getenv("BORSA_DB", "nexora_borsa.db")
            if not os.path.exists(yol):
                self._send(200, dict(acik=False, liste=len(borsa_liste.yukle()), mesaj="borsa platformu henüz işlem yapmadı")); return
            bp = Paper(yol); p = bp.portfolio()
            self._send(200, dict(acik=True, liste=len(borsa_liste.yukle()), nakit=p["cash"], toplam=p["equity"], kz=p["pnl"],
                                 pozisyonlar=p["positions"], islemler=bp.trades(30))); return
        if parts.path == "/ekosistemler":                  # N23: ekosistem başına özet
            from nexora import ekosistem, piyasa
            dbs = [os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("BORSA_DB", "nexora_borsa.db")] + \
                  [f"nexora_strateji_{st.ad}.db" for st in piyasa.STRATEJILER] + ["nexora_bnb.db", "nexora_base.db"]
            self._send(200, dict(ekosistemler=[e for e in ekosistem.ozet(dbs) if e["aktif"]])); return   # TON rafta
        if parts.path == "/strateji":                       # Platform 2 · piyasa stratejileri karnesi
            from nexora import piyasa
            out = []
            for st in piyasa.STRATEJILER:
                yol = f"nexora_strateji_{st.ad}.db"
                if os.path.exists(yol): out.append(piyasa.ozet(Paper(yol), st))
                else: out.append(dict(ad=st.ad, aciklama=st.aciklama, bos=True))
            try: durum = json_oku("piyasa_durum.json")
            except (OSError, ValueError): durum = None
            self._send(200, dict(stratejiler=out, durum=durum)); return
        if parts.path == "/btc":                           # BTC öngörü (PAPER): YZ tahmini, isabet karnesi, cbBTC sanal portföy
            from nexora import btc_ongoru, btc_trend_motor, btc_v2
            yol, tyol = os.getenv("BTC_DB", "nexora_btc.db"), os.getenv("BTC_TREND_DB", "nexora_btc_trend.db")
            trend = btc_trend_motor.ozet(Paper(tyol, ekosistem="btc_trend", dagit=False)) if os.path.exists(tyol) else None
            v2 = btc_v2.ozet()                              # 5.37: rejim motoru v2 (ana motor: sınama kabulüne göre v2 ya da SMA100)
            if not os.path.exists(yol):
                self._send(200, dict(acik=btc_ongoru.acik(), bos=True, mod="PAPER", trend=trend, v2=v2, ana_motor=v2["ana_motor"],
                                     mesaj="BTC öngörü henüz çalışmadı" + ("" if btc_ongoru.acik() else " (BTC_ONGORU=1 değil)"))); return
            self._send(200, dict(btc_ongoru.ozet(Paper(yol, ekosistem="btc", dagit=False)), trend=trend, v2=v2,
                                 ana_motor=v2["ana_motor"])); return
        if parts.path == "/bildirim":                      # N32: borsada listesiz token sinyalleri (yalnızca bildirim)
            from nexora.bildirim import Bildirim
            self._send(200, dict(son=Bildirim(os.getenv("BILDIRIM_DB", "nexora_bildirim.db")).son(20))); return
        if parts.path == "/kanit":                         # kanıt karnesi: hangi kaynak gerçekten kazandırıyor
            from nexora.kanit import karne as _kanit
            self._send(200, _kanit(yon_db=os.getenv("YONLENDIRICI_DB", "nexora_yonlendirici.db"))); return
        if parts.path == "/yonlendirici":                  # N28: kaynak ağırlıklı yönlendirici (paper)
            from nexora.yonlendirici import Yonlendirici, kaynaklar
            self._send(200, Yonlendirici(os.getenv("YONLENDIRICI_DB", "nexora_yonlendirici.db")).durum(kaynaklar())); return
        if parts.path == "/hazirlik":
            from nexora import hazirlik as _hz
            from nexora.etiket import ozet as _et
            self._report_snapshot("/hazirlik", lambda: _hz.hazirlik(os.getenv("NEXORA_DB", "nexora_paper.db"), _et(os.getenv("ETIKET_DB", "nexora_etiket.db")))); return
        if parts.path == "/uye/ben":
            u = self._uye()
            if u: self._send(200, uyelik.profil(u))
            return
        if parts.path == "/uye/borsa":                      # N30: bağlı borsalar; ?bakiye=1 ile gerçek bakiye (yalnızca okuma)
            u = self._uye()
            if not u: return
            if parse_qs(parts.query).get("bakiye") == ["1"]:
                from nexora import borsa_hesap, piyasa
                import requests as _rq
                s_ = _rq.Session()
                self._send(200, uyelik.borsa_bakiye(u["id"], kasa(), borsa_hesap.Istemci,
                                                    lambda b: {**(piyasa.borsa_fiyatlari(s_, borsa_hesap.BORSALAR[b]["ad"]) or {}),
                                                               **borsa_hesap.fiat_kurlari(s_, b)}))
            else:
                self._send(200, dict(borsalar=uyelik.borsalar(u["id"])))
            return
        if parts.path == "/uye/bakiye":
            u = self._uye()
            if u:
                from nexora import hesap as _hs
                self._send(200, _hs.bakiye(u["id"], KOMISYON_PCT))
            return
        if parts.path == "/uye/risk":                       # N30: kişisel risk ayarları (kendi hesabı; sistemden gevşek olamaz)
            from nexora import hesap as _hs
            u = self._uye()
            if u: self._send(200, _hs.risk(u["id"]))
            return
        if parts.path == "/uye/bot":                        # 5.27.3: kurucu ve üye hesabının kendi bot durumu
            from nexora import hesap as _hs
            u = self._uye()
            if u: self._send(200, _hs.durum(u["id"]))
            return
        if parts.path == "/radar":
            from nexora.token_bilgi import toplu
            self._send(200, kesif_api.radar(os.getenv("TRACKER_DB", "nexora_tracker.db"), lambda ms: toplu(servis("bilgi"), ms)))
            return
        if parts.path == "/cuzdan-dna":
            adres = (parse_qs(parts.query).get("adres") or [""])[0]
            self._dna(adres, False); return
        if parts.path == "/karar-izi":
            ev = (parse_qs(parts.query).get("olay") or [""])[0]
            d = paper.karar_izi(ev) if ev else None
            self._send(200 if d else 404, d or {"hata": "kayıt yok"}); return
        if parts.path == "/teshis":                         # strateji teşhisi (yalnızca kurucu; UYE_GET'te yok)
            from nexora import teshis
            try: gun = min(14.0, max(1.0, float(parse_qs(parts.query).get("gun", ["3"])[0])))
            except ValueError: gun = 3.0
            self._send(200, dict(metin=teshis.rapor(GUN=gun), gun=gun, ozet=teshis.gunluk_ozet(gun=1.0))); return
        if parts.path == "/sistem":                         # 5.22.0: servisler, sürüm, zamanlar, paper durumu (yalnızca kurucu)
            from nexora import saglik
            self._send(200, dict(saglik.durum(paper), panel=panel.saglik(os.getenv("NEXORA_DB", "nexora_paper.db"),
                                                                        os.getenv("TRACKER_DB", "nexora_tracker.db"), ayrinti=False),  # V28: üretim panel.py hafif sağlık
                                 yavas_istekler=list(_YAVAS)[-10:])); return
        if parts.path == "/tutarlilik":                     # 5.22.0: canlı defter vs deney masası (yalnızca kurucu)
            from nexora import saglik
            self._send(200, saglik.tutarlilik()); return
        if parts.path == "/hl-cuzdan":                      # trader detayı (yalnızca kurucu)
            from nexora import hl
            self._send(200, hl.cuzdan_detay(os.getenv("HL_DB", "nexora_hl.db"), (parse_qs(parts.query).get("w") or [""])[0])); return
        if parts.path == "/hl-paper":                       # 5.35.0: ana sayfa Hyperliquid paper kartı (yalnızca kurucu, hafif)
            from nexora import hl_paper
            self._send(200, hl_paper.ozet(os.getenv("HL_DB", "nexora_hl.db")) or {"bos": True}); return
        if parts.path == "/hl/aday":                        # 6.0.1: elle kopyaya alınabilecek trader'lar (yalnızca kurucu)
            from nexora import hl_kadro, komuta as _km
            c = _km._ro(os.getenv("HL_DB", "nexora_hl.db"))
            if c is None: self._send(200, dict(adaylar=[], veri_yok=True)); return
            try: self._send(200, hl_kadro.adaylar(c))
            finally: c.close()
            return
        if parts.path == "/hl":                             # N39: Hyperliquid gölge ölçümü (yalnızca kurucu)
            from nexora import hl
            self._send(200, hl.ekran(os.getenv("HL_DB", "nexora_hl.db"))); return
        if parts.path == "/kopya-ozet":                     # 5.26.0: kopyalanan cüzdanlar, takma adla (üye de görür)
            self._send(200, _onbellekli("kopya_ozet", 120, _kopya_ozet_hesap)); return   # 6.0: zaman aşımı yok, bayatken arka planda
        if parts.path == "/asistan":                        # 5.26.0: NEXO günün özeti (üye de görür; salt okunur)
            from nexora import asistan
            self._send(200, asistan.ozet(paper)); return
        if parts.path == "/yz-analiz":                      # yapay zekâ yorumu (yalnızca kurucu; salt okunur)
            from nexora import yz_yorum, hl
            q = parse_qs(parts.query); konu = (q.get("konu") or ["hl"])[0]; yenile = (q.get("yenile") or ["0"])[0] == "1"
            if konu == "hl":
                r = hl.rapor(os.getenv("HL_DB", "nexora_hl.db")); metin = "\n".join(hl.satirlar(r)); kural = yz_yorum.kural_yorumu_hl(r)
            elif konu == "teshis":
                from nexora import teshis
                metin = teshis.rapor(GUN=14.0); kural = "Kural tabanlı yorum yok; raporun kendisine bakın."
            else:
                self._send(400, {"hata": "konu: hl ya da teshis"}); return
            self._send(200, yz_yorum.analiz(konu, metin, kural, yenile)); return
        if parts.path == "/olaylar":
            try: son = float(parse_qs(parts.query).get("son", ["0"])[0])
            except ValueError: son = 0.0
            self._send(200, panel.olaylar(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("TRACKER_DB", "nexora_tracker.db"), son,
                                          kesif_path="kesif_son.json", ozet=True))
            return
        if self.path == "/durum":
            self._send(200, _durum_kurucu())
        elif self.path == "/portfoy": self._send(200, _sembollu_portfoy())
        elif self.path == "/islemler": self._send(200, _sembollu_islemler())
        elif self.path == "/takip": self._send(200, takip_ozeti())
        elif self.path == "/gecmis": self._report_snapshot("/gecmis", lambda: panel.gecmis(os.getenv("NEXORA_DB", "nexora_paper.db")))
        elif self.path == "/cuzdanlar":                    # 6.0: arka plan önbelleği (ilk hesap uzunsa 'hazirlaniyor')
            self._send(200, _onbellekli("cuzdanlar", 60, _cuzdanlar_hesap))
        elif self.path == "/asamalar": self._send(200, panel.asamalar())
        elif self.path == "/defter":
            import portfoy_denetim
            def compute():
                d = portfoy_denetim.denetle(os.getenv("NEXORA_DB", "nexora_paper.db"))
                return {k: d.get(k) for k in ("hazir", "nakit", "nakit_beklenen", "nakit_farki", "pozisyon_degeri", "toplam",
                                              "toplam_farki", "gerceklesen", "alim_ucreti", "gerceklesmemis", "en_buyuk",
                                              "supheli", "supheli_kz")}
            self._report_snapshot("/defter", compute)
        elif self.path == "/saglik":
            self._report_snapshot("/saglik", lambda: panel.saglik(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("TRACKER_DB", "nexora_tracker.db")))
        elif self.path == "/ayarlar": self._send(200, paper.ayarlar())
        elif self.path == "/model-filtre":
            self._send(200, dict(model_kapisi.ModelKapisi().durum(),
                                 golge=model_kapisi.golge_rapor(os.getenv("ETIKET_DB", "nexora_etiket.db"))))
        elif self.path == "/rapor":
            self._report_snapshot("/rapor", lambda: build_report(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("TRACKER_DB", "nexora_tracker.db")))
        else: self._send(404, {"hata": "yok"})
    def do_POST(self):
        self._t0 = time.time()
        izin, yetki = self._izin(urlsplit(self.path).path, True)
        if not izin: return
        try: n = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError: n = -1
        yol_ = urlsplit(self.path)
        if yol_.path.startswith("/nexora-robot") and os.getenv("NEXORA_KONTROL_ZINCIRI") != "1" and not 0 < n <= 16384:
            self.close_connection = True; self._send(400, {"hata": "geçersiz istek"}); return   # V26: okumadan önce boyut sınırı
        if n < 0:
            self.close_connection = True; self._send(400, {"hata": "geçersiz uzunluk"}); return
        raw = self.rfile.read(n) if n else b"{}"
        if yol_.path.startswith("/nexora-robot") and os.getenv("NEXORA_KONTROL_ZINCIRI") == "1":
            from nexora_claude import sunucu_baglama        # V22-11: geliştirme kontrol zinciri (varsayılan KAPALI)
            self._send(*sunucu_baglama.baglama().isle("POST", yol_.path, yol_.query, raw, yetki)); return
        if yol_.path.startswith("/nexora-robot") and self._robot_uretim("POST", yol_, raw if n else b""): return
        if self.path == "/uye/asistan":                      # 5.26.0: NEXO Asistan'a soru (kurucu anahtarla da sorabilir)
            from nexora import asistan
            try: d = json.loads(raw or b"{}")
            except ValueError: d = {}
            u = uyelik.uye((self.headers.get("X-Oturum") or "").strip())
            try: self._send(200, asistan.sor(paper, u["id"] if u else "kurucu", d.get("soru")))
            except ValueError as e: self._send(400, {"hata": str(e)})
            return
        if self.path.startswith("/uye/"): self._uye_islem(self.path, raw); return
        if self.path == "/hl/kadro":                        # 6.0.1: yönetici onayıyla kopyaya al / kopyadan çıkar (PAPER)
            from nexora import hl_kadro
            try: d = json.loads(raw or b"{}")
            except ValueError: self._send(400, {"hata": "geçersiz JSON"}); return
            yol = os.getenv("HL_DB", "nexora_hl.db")
            if not os.path.exists(yol): self._send(404, {"hata": "Hyperliquid veritabanı yok"}); return
            db = sqlite3.connect(yol, timeout=30); db.row_factory = sqlite3.Row
            try:
                w, kopya = str(d.get("wallet") or ""), bool(d.get("kopya", True))
                r = hl_kadro.elle_hepsi(db) if (kopya and w == "hepsi") else [hl_kadro.elle_ata(db, w, kopya)]
                durum_ = {x["wallet"]: hl_kadro.durum(db, x["wallet"]) for x in r}     # veritabanından geri oku
                _onbellek_bosalt()
                self._send(200, dict(ok=all(durum_[x["wallet"]] == x["yeni"] for x in r), sonuc=r, durum=durum_))
            except ValueError as e: self._send(400, {"hata": str(e)})
            finally: db.close()
            return
        if self.path in ("/grup/durdur", "/grup/baslat"):   # 6.0: grup başına (ya da 'hepsi') durdur/başlat, yalnızca kurucu
            try: d = json.loads(raw or b"{}")
            except ValueError: self._send(400, {"hata": "geçersiz JSON"}); return
            try: r_ = _grup_kontrol(str(d.get("kod") or ""), self.path == "/grup/durdur"); _onbellek_bosalt(); self._send(200, r_)
            except ValueError as e: self._send(400, {"hata": str(e)})
            return
        if self.path == "/acil-durdur": paper.set_kill(True); self._send(200, {"acil_durdurma": True})
        elif self.path == "/devam": paper.set_kill(False); self._send(200, {"acil_durdurma": False})
        elif self.path == "/cuzdan-dna":
            try: d = json.loads(raw or b"{}")
            except ValueError: d = {}
            self._dna(d.get("adres", ""), bool(d.get("yenile")))
        elif self.path == "/manuel":
            try:
                d = json.loads(raw or b"{}")
                self._send(200, kesif_api.manuel_islem(servis("decider"), d.get("token", ""), d.get("yon", ""), d.get("usd")))
            except ValueError as e: self._send(400, {"hata": str(e)})
            except Exception as e: self._send(502, {"hata": f"işlem yapılamadı: {type(e).__name__}"})
        elif self.path == "/yedek":
            try:
                y = yedek.yedekle()
                self._send(200, {"ad": os.path.basename(y), "boyut": os.path.getsize(y)})
            except OSError as e:
                self._send(500, {"hata": f"yedek alınamadı: {e}"})
        elif self.path == "/ayarlar":
            try:
                self._send(200, paper.ayar_degistir(json.loads(raw or b"{}")))
            except ValueError as e:
                self._send(400, {"hata": str(e)})
        elif self.path == "/model-filtre":                 # N20: uygulamadan YALNIZCA kapatılabilir (tek dokunuş geri alma)
            try: d = json.loads(raw or b"{}")
            except ValueError: d = {}
            if d.get("acik") is False:
                model_kapisi.filtre_kapat(kaynak="uygulama")
                from nexora import arka_onbellek                   # 7.0.2: /durum önbelleği bayat filtre durumu göstermesin
                arka_onbellek.sil(lambda k: isinstance(k, tuple) and k[:1] == ("durum_agir",))
                self._send(200, model_kapisi.ModelKapisi().durum())
            else:
                self._send(403, {"hata": "model filtresi yalnızca sunucuda açılır (yz_filtre.py ac)"})
        elif self.path == "/sinyal":
            try:
                s = json.loads(raw)
                r = paper.handle_signal(s["event_id"], s["wallet"], s["token"], s["side"],
                                        float(s["price"]), float(s["liquidity_usd"]), float(s.get("signal_age_s", 0)))
                self._send(200, r)
            except (KeyError, ValueError, TypeError) as e: self._send(400, {"hata": f"geçersiz: {e}"})
        else: self._send(404, {"hata": "yok"})
    def log_message(self, *a): pass

def _bind_hatasi(e: OSError, host: str, port: int) -> str:
    """V23-01: bağlanma hatasının GERÇEK nedeni. Eskiden her OSError 'port kullanımda' deniyordu; Tailscale IP'si
    henüz/artık bu makinede yokken (EADDRNOTAVAIL) bu mesaj kök nedeni gizliyordu."""
    import errno as _errno
    if e.errno == _errno.EADDRINUSE:
        return f"{port} portu kullanımda: sunucu zaten başka bir oturumda çalışıyor olabilir."
    if e.errno == _errno.EADDRNOTAVAIL:
        return (f"NEXORA_HOST={host} bu makinede atanmış bir adres değil: Tailscale bağlı değil, henüz adres almadı "
                f"ya da IP değişti (tailscale ip -4 ile karşılaştırın).")
    return f"{host}:{port} dinlenemedi (errno {e.errno}: {e.strerror})"


class Sunucu(ThreadingHTTPServer):
    """Bekleme kuyruğu 5 → 64: telefon aynı anda birkaç istek açınca bağlantılar reddedilmesin."""
    request_queue_size = 64
    daemon_threads = True


if __name__ == "__main__":
    if not KEY: raise SystemExit("NEXORA_API_KEY ayarlanmadı")
    if HOST not in ("127.0.0.1", "localhost") and len(KEY) < 16:
        raise SystemExit("Dışarıya açık adreste en az 16 karakterlik NEXORA_API_KEY gerekir.")
    from nexora import piyasa_canli
    piyasa_canli.baslat()                                    # 5.38: canlı fiyat şeridi arka planda (Hyperliquid, 30 sn)
    from nexora import arka_onbellek                         # 6.0: cüzdan ekranları ilk istekte beklemesin
    arka_onbellek.isit("kopya_ozet", _kopya_ozet_hesap); arka_onbellek.isit("cuzdanlar", _cuzdanlar_hesap)
    arka_onbellek.isit(("durum_agir", os.getenv("ETIKET_DB", "")), _durum_agir)   # 7.0.2: ilk /durum beklemesin
    if os.getenv("NEXORA_KONTROL_ZINCIRI") == "1":            # V23-04: sentetik motor üretimde açılamaz
        from nexora_claude import sunucu_baglama
        sunucu_baglama.baslangic_dogrula(HOST)
    try:
        srv = Sunucu((HOST, PORT), H)
    except OSError as e:
        raise SystemExit(_bind_hatasi(e, HOST, PORT))
    print(f"NEXORA çalışıyor: http://{HOST}:{PORT}  (PAPER modu)")
    srv.serve_forever()
