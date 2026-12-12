"""V29: GERÇEK motor uçtan uca (mock motor YOK).

Zincir: üretim scalp_takip.Servis → Coin → CoinMotor(canli=True) → Gostergeler(canli=True) → scalp_strateji → üretim Master
(karne sözleşmesi + telemetri şeması) → geçici SQLite. Yalnız BORSA sentetiktir: REST `info` (likidite + 1 dk mum geçmişi) ve
WebSocket mesajları (trades, bbo) deterministik üretilir. Ağ yok, emir yok, PAPER aktif işlem yok, üretim DB yok.
Doğrulananlar: coin bazlı hazırlık, canlı mum üretimi, pasif Kripton'da canlı hesabın kapalı olması, yalnız gölge kayıt, BBO
tazelik politikası (15 sn), yeniden başlatmada açık işlemlerin aynen geri yüklenmesi ve çift kayıt olmaması."""
import math
import os
import random
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import scalp_takip as T  # noqa: E402
from nexora import kripton_kapi  # noqa: E402
from nexora import scalp_master as M  # noqa: E402

T0 = 1_796_126_400.0                 # dakika başı (sentetik UTC)
COINLER = ("BTC", "ETH")
TABAN = {"BTC": 100.0, "ETH": 10.0}


_BAS = int(T0) - 1200 * 60
_YURUYUS = {}


def _px(coin, t):
    """Deterministik SENTETİK orta fiyat: tohumlu rastgele yürüyüş (saniye çözünürlüklü). Gerçek piyasa verisi değildir."""
    w = _YURUYUS.get(coin)
    if w is None:
        r = random.Random(29 + len(coin)); w = [1.0]
        for _ in range(1200 * 60 + 3600): w.append(w[-1] * math.exp(r.gauss(0, 0.0009)))
        _YURUYUS[coin] = w
    return TABAN[coin] * w[max(0, min(len(w) - 1, int(t) - _BAS))]


class SentetikBorsa:
    """Hyperliquid `info` uç noktasının biçimini taklit eden SENTETİK kaynak (finansal veri değildir)."""

    def __init__(self):
        self.istek = []

    def info(self, req):
        self.istek.append(req["type"])
        if req["type"] == "metaAndAssetCtxs":
            return {"universe": [{"name": c} for c in COINLER]}, [{"dayNtlVlm": "9e7"} for _ in COINLER]
        if req["type"] == "candleSnapshot":
            q = req["req"]; coin = q["coin"]; out = []
            for t in range(q["startTime"] // 1000, q["endTime"] // 1000 - 58, 60):
                o, c = _px(coin, t), _px(coin, t + 59)
                out.append(dict(t=t * 1000, o=str(o), h=str(max(o, c) * 1.0005), l=str(min(o, c) * 0.9995), c=str(c), v="12.5"))
            return out
        raise AssertionError(f"beklenmeyen istek {req['type']}")


def _bbo(coin, ts):
    p = _px(coin, ts)
    return {"channel": "bbo", "data": {"coin": coin, "time": int(ts * 1000),
                                       "bbo": [{"px": str(p * 0.9999), "sz": "3"}, {"px": str(p * 1.0001), "sz": "2"}]}}


def _trade(coin, ts, i):
    return {"channel": "trades", "data": [{"coin": coin, "time": int(ts * 1000), "px": str(_px(coin, ts)), "sz": "0.5",
                                           "side": "B" if i % 3 else "A"}]}


class Saat:
    def __init__(self, t): self.t = t
    def __call__(self): return self.t


def _kos(s, saat, bas, son, kes=()):
    """[bas, son) saniyeleri: her saniye BBO (kes'teki coinler hariç), 2 sn'de bir işlem, her saniye tik."""
    for i in range(int(bas), int(son)):
        now = T0 + i + 0.5; saat.t = now
        for c in COINLER:
            if c in kes: continue
            s.mesaj(_bbo(c, now - 0.2), now)
            if i % 2 == 0: s.mesaj(_trade(c, now - 0.3, i), now)
        s.tik(now)


_ACIK_DB = []


@pytest.fixture
def ortam(monkeypatch, tmp_path):
    monkeypatch.delenv("NEXORA_KRIPTON", raising=False); monkeypatch.delenv("NEXORA_KRIPTON_HESAP", raising=False)
    yield str(tmp_path / "scalp_master.db")                                   # pytest geçici dizini (otomatik temizlenir)
    while _ACIK_DB: _ACIK_DB.pop().close()                                    # açık SQLite bağlantısı bırakılmaz


def _servis(yol, saat, borsa):
    db = sqlite3.connect(yol); _ACIK_DB.append(db)
    s = T.Servis(db, borsa, saat=saat)
    s.db.row_factory = sqlite3.Row
    return s


def test_gercek_motor_canli_zincir_golge_ve_tazelik(ortam):
    saat, borsa = Saat(T0), SentetikBorsa()
    s = _servis(ortam, saat, borsa)
    assert s.likidite_guncelle(T0) == list(COINLER)                         # yalnız likit coinler
    s.baglandi(T0 + 0.5)
    _kos(s, saat, 1, 600)
    for c in COINLER:
        co = s.coin[c]
        assert co.hazir, c                                                    # REST dolgu + canlı mum
        assert all(g.kr is None for g in co.motor.gos.values())              # canlı + Kripton pasif: Kripton hesabı yok
        assert not kripton_kapi.aktif()
    assert all(not s.coin[c].hazir for c in s.coin if c not in COINLER)      # likit olmayan coin hazırlanmaz
    assert s.mum_kaynak["canli"] >= 8 and s.mum_kaynak["rest"] > 0
    assert "candleSnapshot" in borsa.istek
    v = s.veri(saat.t)
    assert v["BTC"]["ok"] and v["ETH"]["ok"]
    hesaplar = {r[0] for r in s.db.execute("SELECT DISTINCT hesap FROM sm_islem")}
    assert hesaplar <= {"golge"}                                              # PAPER aktif işlem açılmadı
    assert s.db.execute("SELECT COUNT(*) FROM sm_islem").fetchone()[0] > 0      # gerçek motor karar üretti
    # Gerçek Scalping ekranı (üretim scalp_ekran) aynı DB'den salt okunur: grup + detay JSON'a dökülür, aktif işlem yok
    import json
    from nexora import scalp_ekran
    s.db.commit()
    g = scalp_ekran.grup(ortam, saat.t)
    assert g is not None and g["kod"] == "scalp"
    d = scalp_ekran.detay(g, saat.t)["scalp"]; json.dumps(d)
    assert d["paper"] is True and d["genel"]["golge_toplam"] > 0
    assert d["kripton"]["durum"] == "PASIF_ARSIV"                              # karar ekranında yalnız Kripton özeti
    assert isinstance(d["genel"]["islem_engelleri"], (list, dict))
    # Tazelik: BTC BBO'su kesilir → 15 sn sonra BTC "bayat fiyat", ETH sağlıklı (coin bazlı)
    _kos(s, saat, 600, 600 + T.BBO_BAYAT_SN + 2, kes=("BTC",))
    v = s.veri(saat.t)
    assert v["BTC"] == dict(ok=False, neden="bayat fiyat") and v["ETH"]["ok"]


def test_yeniden_baslatma_acik_islemleri_aynen_yukler_cift_kayit_yok(ortam):
    saat, borsa = Saat(T0), SentetikBorsa()
    s = _servis(ortam, saat, borsa); s.likidite_guncelle(T0); s.baglandi(T0 + 0.5)
    i = 1
    while True:                                                               # açık/bekleyen gölge işlem varken yeniden başlat
        _kos(s, saat, i, i + 1); i += 1
        if s.db.execute("SELECT COUNT(*) FROM sm_islem WHERE durum IN ('bekliyor','acik')").fetchone()[0] or i > 1500: break
    assert i <= 1500, "sentetik akışta açık işlem oluşmadı"
    acik = {r["id"] for r in s.db.execute("SELECT id FROM sm_islem WHERE durum IN ('bekliyor','acik')")}
    toplam = s.db.execute("SELECT COUNT(*) FROM sm_islem").fetchone()[0]
    s.db.close()
    s2 = _servis(ortam, saat, borsa)                                          # yeniden başlatma (aynı DB)
    yuklu = {r["id"] for L in s2.m.bellek.values() for r in L}
    assert acik and yuklu == acik                                             # boş küme ile geçmez
    assert s2.db.execute("SELECT COUNT(*) FROM sm_islem").fetchone()[0] == toplam   # açılışta kayıt eklenmez
    s2.likidite_guncelle(saat.t); s2.baglandi(saat.t)                       # yeni bağlantı = kesinti; açık işlemler geçerli sayılmaz
    _kos(s2, saat, i, i + 400)
    kalan = {r["id"] for r in s2.db.execute("SELECT id FROM sm_islem WHERE durum IN ('bekliyor','acik')")}
    assert not (kalan & acik)                                                 # eski açık işlemler sonuçlandı
    for islem_id in acik:
        r = s2.db.execute("SELECT durum FROM sm_islem WHERE id=?", (islem_id,)).fetchone()
        assert r["durum"] in ("gecersiz", "kazandi", "kaybetti", "berabere")
    cift = s2.db.execute("""SELECT COUNT(*) FROM (SELECT hesap, strateji, tf, coin, karar_ts, COUNT(*) n FROM sm_islem
                            GROUP BY hesap, strateji, tf, coin, karar_ts HAVING n > 1)""").fetchone()[0]
    assert cift == 0                                                          # idempotent: aynı karar iki kez yazılmaz
    assert {r[0] for r in s2.db.execute("SELECT DISTINCT hesap FROM sm_islem")} <= {"golge"}


def test_karne_sozlesmesi_kimligi_ve_risk_sabitleri(ortam):
    saat = Saat(T0)
    s = _servis(ortam, saat, SentetikBorsa())
    k = s.m.karne_kimligi
    assert set(k) == {"master", "havuz"} and all("status" in x for x in k.values())
    assert s.m.karne_degisti is False
    assert M.RISK["islem_pct"] == 0.005 and M.RISK["maks_acik"] == 3 and M.RISK["gunluk_zarar_pct"] == 0.03   # risk kilidi aynı
    assert M.izin_kodu(None) == "IZINLI" and M.izin_kodu("karne dosyası değişti") == "VETO_KARNE_KIMLIK"


def test_gostergeler_canli_false_ve_true_ayrimi(monkeypatch):
    """canli=False (laboratuvar/geçmiş) Kripton hesabını pasifte de sürdürür (V1 davranışı, karara girmez);
    canli=True (servis) pasifte Kripton'u hiç hesaplamaz. Aktifte ikisi de hesaplar."""
    from nexora.scalp_gosterge import Gostergeler
    monkeypatch.delenv("NEXORA_KRIPTON", raising=False); monkeypatch.delenv("NEXORA_KRIPTON_HESAP", raising=False)
    assert Gostergeler().kr is not None and Gostergeler(canli=False).kr is not None
    assert Gostergeler(canli=True).kr is None
    monkeypatch.setenv("NEXORA_KRIPTON", "aktif")
    assert Gostergeler(canli=True).kr is not None
