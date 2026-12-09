"""NATIVE V2 Kripton testleri için ortak yardımcılar (test değil)."""
import contextlib, os, sqlite3

from nexora import gosterge_havuzu as GH, kripton_kapi
from nexora.scalp_master import Master, karne_kombolari, karne_yukle
from nexora.scalp_motor import CoinMotor
from test_scalp_master import seri

HAVUZ_KARNE_SHA256 = "c3ef96d04108cd392f33586d558297504ed8cc08736212642322bf8cae487999"   # 8.0.1 havuz karnesi (eğitilmiş modeller)


@contextlib.contextmanager
def mod(m):
    """NEXORA_KRIPTON'u geçici ayarlar; araştırma bayrağını kapalı tutar ve eski hâle döndürür."""
    eski, eski_a = os.environ.get("NEXORA_KRIPTON"), kripton_kapi._arastirma
    kripton_kapi._arastirma = False
    if m is None: os.environ.pop("NEXORA_KRIPTON", None)
    else: os.environ["NEXORA_KRIPTON"] = m
    try: yield
    finally:
        kripton_kapi._arastirma = eski_a
        if eski is None: os.environ.pop("NEXORA_KRIPTON", None)
        else: os.environ["NEXORA_KRIPTON"] = eski


def motor_kos(m, n=1500):
    with mod(m):
        cm = CoinMotor("BTC", None, karne_kombolari(karne_yukle()), GH.modeller(GH.karne_yukle(), "scalping"))
        out = []
        for x in seri(n): out.extend(cm.mum(x))
        return out


def master_db(yol, m, n=900):
    """Geçici master DB: gölge satırları (yalnız test; aktif hesapta işlem yok çünkü karnede onay yok)."""
    with mod(m):
        db = sqlite3.connect(yol)
        ms = Master(db, saat=lambda: 0, karne=karne_yukle(), havuz_karne=GH.karne_yukle())
        cm = CoinMotor("BTC", ms.modeller, ms.kombolar, ms.havuz)
        now = None
        for x in seri(n):
            ks = cm.mum(x); ms.fiyat("BTC", x[0] + 60, x[4])
            if ks: now = ks[0].t; ms.karar(ks, {"BTC": dict(ok=True)}, now)
        aktif_n = db.execute("SELECT COUNT(*) FROM sm_islem WHERE hesap='aktif'").fetchone()[0]
        db.commit(); db.close()
        return now, aktif_n
