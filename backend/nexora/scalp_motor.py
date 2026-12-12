"""7.3 Coin motoru: 1 dakikalık mumlardan 1 / 3 / 5 dakikalık mumlar, göstergeler ve uzman kararları. Canlı servis ve backtest
laboratuvarı AYNI sınıfı kullanır (backtest ile canlı arasında hesap farkı olmasın)."""
from collections import namedtuple

from nexora.scalp_gosterge import Gostergeler, rejim
from nexora.scalp_mum import Birlestirici
from nexora.scalp_strateji import TF_SN, degerlendir

Karar = namedtuple("Karar", "coin tf t g oylar b x rejim tam av", defaults=(None,))


class CoinMotor:
    def __init__(self, coin, modeller=None, kombolar=None, havuz=None, *, canli=False):
        self.coin = coin
        self.havuz = havuz or {}                # {tf: gosterge_havuzu.HavuzModeli} 8.0 İndikatör Havuzu (karnede gölge/onay)
        self.bir = {tf: Birlestirici(tf // 60) for tf in TF_SN}
        self.gos = {tf: Gostergeler(canli=canli) for tf in TF_SN}
        self.modeller = modeller or {}
        self.kombolar = kombolar or {}          # {tf: ["kk:...", ...]} laboratuvarda seçilmiş kombinasyonlar (gölge ölçümü)
        self.son_t = None

    def mum(self, m1, obi=None):
        """Kapanmış 1 dk mum ekler. Dönüş: bu mumla kapanan her zaman dilimi için Karar (t = karar anı = mumun bitişi)."""
        out = []
        bosluk = self.son_t is not None and m1[0] != self.son_t + 60
        self.son_t = m1[0]
        for tf in TF_SN:
            r = self.bir[tf].ekle(m1)
            if r is None: continue
            m, tam = r
            gs = self.gos[tf]
            g = gs.ekle(m, obi=obi)
            oylar, b, x, av = degerlendir(g, gs.once, self.modeller.get(tf), self.kombolar.get(tf, ()), havuz=self.havuz.get(tf))
            out.append(Karar(self.coin, tf, m[0] + tf, g, oylar, b, x, rejim(g), tam and not (tf == 60 and bosluk), av))
        return out
