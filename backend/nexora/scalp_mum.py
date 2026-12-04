"""7.3 Mum oluşturucu: işlem akışından 1 dakikalık mum, 1 dakikalık mumlardan 3 ve 5 dakikalık mum (UTC epoch sınırlarına hizalı).

Mum: (t, o, h, l, c, v, vb). t = mumun başlangıcı (sn). 3 dk mum t % 180 == 0, 5 dk mum t % 300 == 0 anında başlar.
Bir zaman dilimi penceresinde 1 dakikalık mum eksikse o mum EKSİK işaretlenir ve karar verilmez (veri kalitesi)."""
GECIKME_PAYI_SN = 2.0          # dakika bittikten sonra geç gelen işlemler için bekleme


class Birlestirici:
    """1 dk mumları dk dakikalık mumlara birleştirir. ekle(m) → (mum, tam_mi) ya da None (pencere henüz bitmedi)."""

    def __init__(self, dk):
        self.sn = dk * 60; self.bas = None; self.cur = None; self.beklenen = None; self.eksik = False

    def ekle(self, m):
        t = m[0]
        if self.sn == 60: return tuple(m), True
        bas = t - t % self.sn
        if self.cur is None or bas != self.bas:
            self.bas, self.cur, self.eksik = bas, [bas, m[1], m[2], m[3], m[4], m[5], m[6]], t != bas
        else:
            if t != self.beklenen: self.eksik = True
            c = self.cur
            c[2] = max(c[2], m[2]); c[3] = min(c[3], m[3]); c[4] = m[4]; c[5] += m[5]
            c[6] = None if (c[6] is None or m[6] is None) else c[6] + m[6]
        self.beklenen = t + 60
        if t + 60 == bas + self.sn:
            out, tam = tuple(self.cur), not self.eksik
            self.cur = None
            return out, tam
        return None


class DakikaMum:
    """Canlı işlem akışından 1 dakikalık mum. islem() ve kapat() tamamlanan mumların listesini döner.
    İşlemsiz geçen dakika (bağlantı sağlamken) düz mum olur: o=h=l=c=önceki kapanış, hacim 0 (gerçek: o dakikada işlem yok).
    Kapanmış bir dakikaya sonradan gelen işlem yok sayılır ve `gec` sayacı artar (veri kalitesi).
    baslangic: bu zamandan önceki işlemler alınmaz (bağlantı yeni kurulduysa yarım dakika mum olmasın)."""

    def __init__(self, son_kapanis=None, son_t=None, baslangic=None):
        self.m = None; self.son_c = son_kapanis; self.son_t = son_t; self.gec = 0; self.baslangic = baslangic

    def _duz(self, t):
        return (t, self.son_c, self.son_c, self.son_c, self.son_c, 0.0, 0.0)

    def _kapat_m(self):
        m = self.m; self.m = None; self.son_c, self.son_t = m[4], m[0]
        return (m[0], m[1], m[2], m[3], m[4], m[5], m[6])

    def _duzler(self, kadar_bas):
        """son_t'den sonra kadar_bas'a (hariç) kadar işlemsiz dakikalar."""
        out = []
        if self.son_t is None or self.son_c is None: return out
        t = self.son_t + 60
        while t < kadar_bas:
            out.append(self._duz(t)); self.son_t = t; t += 60
        return out

    def islem(self, ts, px, sz, alis):
        """ts saniye (ondalıklı), alis: taker alıcı mı."""
        if self.baslangic is not None and ts < self.baslangic: return []
        dk = int(ts // 60) * 60
        if self.son_t is not None and dk <= self.son_t:
            self.gec += 1; return []
        out = []
        if self.m is not None and dk > self.m[0]: out.append(self._kapat_m())
        if self.m is None:
            out += self._duzler(dk)
            self.m = [dk, px, px, px, px, 0.0, 0.0]
        m = self.m
        if px > m[2]: m[2] = px
        if px < m[3]: m[3] = px
        m[4] = px; m[5] += sz
        if alis: m[6] += sz
        return out

    def kapat(self, simdi):
        """Saat ilerledikçe (işlem gelmese de) biten dakikaları kapatır; GECIKME_PAYI_SN kadar geç gelen işlemi bekler."""
        kadar = simdi - GECIKME_PAYI_SN
        out = []
        if self.m is not None and self.m[0] + 60 <= kadar: out.append(self._kapat_m())
        if self.m is None: out += self._duzler(int(kadar // 60) * 60)
        return out
