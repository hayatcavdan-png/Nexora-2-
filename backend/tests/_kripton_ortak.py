"""NATIVE V2 Kripton testleri için ortak yardımcılar (test değil)."""
import contextlib, os, sqlite3

from nexora import gosterge_havuzu as GH, kripton_kapi
from nexora.scalp_master import Master, karne_kombolari, karne_yukle
from nexora.scalp_motor import CoinMotor
from test_scalp_master import seri

HAVUZ_KARNE_SHA256 = "c3ef96d04108cd392f33586d558297504ed8cc08736212642322bf8cae487999"   # 8.0.1 havuz karnesi (eğitilmiş modeller)


@contextlib.contextmanager
def mod(m, hesap=None):
    """NEXORA_KRIPTON ve NEXORA_KRIPTON_HESAP'ı geçici ayarlar; araştırma bayrağını kapalı tutar ve eski hâle döndürür."""
    yeni = {"NEXORA_KRIPTON": m, kripton_kapi.HESAP_ANAHTARI: hesap}
    eski, eski_a = {k: os.environ.get(k) for k in yeni}, kripton_kapi._arastirma
    kripton_kapi._arastirma = False
    for k, v in yeni.items():
        if v is None: os.environ.pop(k, None)
        else: os.environ[k] = v
    try: yield
    finally:
        kripton_kapi._arastirma = eski_a
        for k, v in eski.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v


def motor_kos(m, n=1500, hesap=None):
    with mod(m, hesap):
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
