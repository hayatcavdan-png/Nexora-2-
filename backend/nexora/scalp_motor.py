"""7.3 Coin motoru: 1 dakikalık mumlardan 1 / 3 / 5 dakikalık mumlar, göstergeler ve uzman kararları. Canlı servis ve backtest
laboratuvarı AYNI sınıfı kullanır (backtest ile canlı arasında hesap farkı olmasın)."""
from collections import namedtuple

from nexora.scalp_gosterge import Gostergeler, rejim
from nexora.scalp_mum import Birlestirici
from nexora.scalp_strateji import TF_SN, degerlendir

Karar = namedtuple("Karar", "coin tf t g oylar b x rejim tam av", defaults=(None,))


class _AyriFormul:
    """8.0.2 formüllü havuz modeli: kendi gösterge durumunu (v2) kullanır; diğer uzmanların 8.0.1 göstergelerine dokunmaz."""

    def __init__(self, model):
        self.model = model; self.kumeler = model.kumeler; self.g2 = None

    def karar(self, _g):
        return None if self.g2 is None else self.model.karar(self.g2)


class CoinMotor:
    def __init__(self, coin, modeller=None, kombolar=None, havuz=None):
        self.coin = coin
        self.havuz = {tf: (_AyriFormul(m) if getattr(m, "formul_surum", "8.0.1") >= "8.0.2" else m)
                      for tf, m in (havuz or {}).items()}   # {tf: gosterge_havuzu.HavuzModeli} 8.0 İndikatör Havuzu (karnede gölge/onay)
        self.bir = {tf: Birlestirici(tf // 60) for tf in TF_SN}
        self.gos = {tf: Gostergeler() for tf in TF_SN}
        self.gos2 = {tf: Gostergeler(m.model.formul_surum) for tf, m in self.havuz.items() if isinstance(m, _AyriFormul)}
        self.son_tf_t = {}                      # P0-1: zaman dilimi düzeyinde boşluk (pencerenin tamamı eksikse de yakalanır)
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
            onceki_t = self.son_tf_t.get(tf); self.son_tf_t[tf] = m[0]
            if onceki_t is not None and m[0] != onceki_t + tf: tam = False   # önceki tf mumu eksik: durum boşluğun ötesine taşındı
            gs = self.gos[tf]
            g = gs.ekle(m, obi=obi)
            if tf in self.gos2: self.havuz[tf].g2 = self.gos2[tf].ekle(m, obi=obi)
            oylar, b, x, av = degerlendir(g, gs.once, self.modeller.get(tf), self.kombolar.get(tf, ()), havuz=self.havuz.get(tf))
            out.append(Karar(self.coin, tf, m[0] + tf, g, oylar, b, x, rejim(g), tam and not (tf == 60 and bosluk), av))
        return out
