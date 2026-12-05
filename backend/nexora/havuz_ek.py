"""8.0.1 İndikatör Havuzu ek göstergeleri (sahip isteği 05.12.2026: "Havuzda en iyi 100 indikatör olsun").

Mevcut 47 göstergeye (7.3 + Kripton) 77 standart, YAYIMLANMIŞ FORMÜLLÜ gösterge eklenir; böylece 121 yön oyu adayı olur.
Havuza hangi 100'ünün gireceğini laboratuvar seçer (havuz_lab.py `egit`, YALNIZ eğitim verisiyle sıralama; doğrulama ve test
dönemleri seçime girmez). Kural:
  - Yalnızca KAPANMIŞ mum, artımlı (O(1) ya da küçük pencere); geleceği görmez. Fraktal / pivot gibi "sonradan teyit edilen"
    göstergeler teyit ANINDA bilinir (2 mum sonra), geriye yazılmaz. ZigZag gibi yeniden çizen göstergeler ALINMADI.
  - Yalnızca OHLCV (kapanış, yüksek, düşük, açılış, hacim). Hyperliquid mumunda da bulunur; taker hacmi gerektiren yok.
  - Her göstergenin değeri `g` sözlüğüne "x_" önekiyle yazılır; 7.3 / 7.4 değerlerine dokunulmaz.
  - Başlangıç (ısınma) tamamlanmadan değer None'dır; oy verilmez.
Kaynaklar: göstergelerin yazarlarının yayımladığı tanımlar ve TradingView yerleşik gösterge tanımları (açık; kapalı kod yok).
"""
import math
from collections import deque

from nexora.scalp_kripton import _Ema, _Rsi, _Wma, _linreg_son


def _isaret(x):
    return (x > 0) - (x < 0)


class _Sma:
    """Basit hareketli ortalama; toplam 1000 eklemede bir baştan hesaplanır (kayan nokta birikmesin)."""
    __slots__ = ("n", "d", "top", "say")

    def __init__(self, n):
        self.n, self.d, self.top, self.say = n, deque(maxlen=n), 0.0, 0

    def ekle(self, x):
        if len(self.d) == self.n: self.top -= self.d[0]
        self.d.append(x); self.top += x; self.say += 1
        if self.say % 1000 == 0: self.top = math.fsum(self.d)
        return self.top / self.n if len(self.d) == self.n else None


class _Toplam(_Sma):
    def ekle(self, x):
        super().ekle(x)
        return self.top if len(self.d) == self.n else None


class _Zincir:
    """Art arda EMA'lar (DEMA, TEMA, T3, TRIX, çift yumuşatma). ekle → her katmanın değeri (hazır değilse None)."""

    def __init__(self, n, kat):
        self.e = [_Ema(n) for _ in range(kat)]

    def ekle(self, x):
        out = []
        for e in self.e:
            x = None if x is None else e.ekle(x)
            out.append(x)
        return out


def _swma(d):
    """ta.swma: 4 değerlik simetrik ağırlıklı ortalama (1, 2, 2, 1) / 6; d eskiden yeniye."""
    return (d[0] + 2 * d[1] + 2 * d[2] + d[3]) / 6


def _egim_son(ys):
    """En küçük kareler doğrusunun eğimi (ys eskiden yeniye)."""
    n = len(ys); sx = n * (n - 1) / 2; sxx = (n - 1) * n * (2 * n - 1) / 6
    sy = sum(ys); sxy = sum(i * y for i, y in enumerate(ys))
    payda = n * sxx - sx * sx
    return (n * sxy - sx * sy) / payda if payda else 0.0


ALMA_N, ALMA_OFSET, ALMA_SIGMA = 9, 0.85, 6
_m = ALMA_OFSET * (ALMA_N - 1); _s = ALMA_N / ALMA_SIGMA
_ALMA_W = [math.exp(-((i - _m) ** 2) / (2 * _s * _s)) for i in range(ALMA_N)]       # i = 0 en ESKİ mum (Pine ta.alma)
_ALMA_TOP = sum(_ALMA_W)
T3_A = 0.7
_T3_C = (-T3_A ** 3, 3 * T3_A ** 2 + 3 * T3_A ** 3, -6 * T3_A ** 2 - 3 * T3_A - 3 * T3_A ** 3, 1 + 3 * T3_A + T3_A ** 3 + 3 * T3_A ** 2)
CORAL_SM, CORAL_CD = 21, 0.4
_di = (CORAL_SM - 1.0) / 2.0 + 1.0
CORAL_C1 = 2 / (_di + 1.0); CORAL_C2 = 1 - CORAL_C1
_cd = CORAL_CD
CORAL_C3 = 3.0 * (_cd * _cd + _cd ** 3); CORAL_C4 = -3.0 * (2.0 * _cd * _cd + _cd + _cd ** 3); CORAL_C5 = 3.0 * _cd + 1.0 + _cd ** 3 + 3.0 * _cd * _cd
_a1 = math.exp(-1.414 * math.pi / 10)
SS_C2 = 2 * _a1 * math.cos(1.414 * math.pi / 10); SS_C3 = -_a1 * _a1; SS_C1 = 1 - SS_C2 - SS_C3
IT_A = 0.07
GUPPY_KISA, GUPPY_UZUN = (3, 5, 8, 10, 12, 15), (30, 35, 40, 45, 50, 60)
GUN, HAFTA_KAYMA = 86400, 3 * 86400            # 1970-01-01 Perşembe: (t + 3 gün) // 7 gün → Pazartesi 00:00 UTC'de başlayan hafta


class EkGostergeler:
    """Tek seri (coin × zaman dilimi) için 77 ek göstergenin artımlı durumu. `ekle(mum, g)` g'ye x_… değerlerini yazar.
    g: scalp_gosterge.Gostergeler'in aynı mum için ürettiği sözlük (ema13, ema50, ema200, macd, macd_hist, atr, bb_ust/alt,
    ichi_tk değerleri buradan okunur; yeniden hesaplanmaz)."""

    def __init__(self, surum="8.0.1"):
        self.surum = surum; self.v2 = surum >= "8.0.2"            # 8.0.2: düzeltilmiş varyantlar (8.0.1 birebir korunur)
        self.tf = None; self.son_t = None                          # v2: UTC gün/hafta tamlığı için mum aralığı
        self.gun_say = 0; self.gun_bosluk = False; self.hafta_bosluk = False
        self.tr_d = deque(maxlen=15); self.kvo_trend = None; self.kvo_cm = None; self.kvo_dm = None
        self.psy2 = _Toplam(12)
        self.say = 0
        self.kap = deque(maxlen=61)                      # son 61 kapanış (c[0..60] geriye)
        self.yuk = deque(maxlen=56); self.dus = deque(maxlen=56)
        self.acl = deque(maxlen=4); self.mum4 = deque(maxlen=4)
        self.sma = {n: _Sma(n) for n in (20, 50, 100, 200)}
        self.ema20 = _Ema(20); self.wma20 = _Wma(20); self.dema = _Zincir(20, 3); self.t3 = _Zincir(5, 6)
        self.kama = None
        self.zlema = _Ema(20); self.vw_cv = _Toplam(20); self.vw_v = _Toplam(20)
        self.mg_e = _Ema(14); self.mg = None
        self.guppy = {n: _Ema(n) for n in GUPPY_KISA + GUPPY_UZUN}
        self.al = {n: _Ema(n, wilder=True) for n in (13, 8, 5)}
        self.al_gecmis = {13: deque(maxlen=9), 8: deque(maxlen=6), 5: deque(maxlen=4)}
        self.imp_once = None
        self.coral = None; self.coral_once = None
        self.ss = deque(maxlen=2); self.ss_p = None; self.it = deque(maxlen=3); self.hl2 = deque(maxlen=3)
        # trend gücü
        self.vm_p = _Toplam(14); self.vm_m = _Toplam(14); self.vtr = _Toplam(14)
        self.trix = _Zincir(15, 3); self.trix_once = None
        self.kst_sma = [_Sma(10), _Sma(10), _Sma(10), _Sma(15)]; self.kst_sig = _Sma(9)
        self.stc_e = (_Ema(23), _Ema(50)); self.stc_m = deque(maxlen=10); self.stc_pf = None; self.stc_f1 = None
        self.stc_pfd = deque(maxlen=10); self.stc_f2 = None; self.stc = None; self.stc_once = None
        self.dpo_sma = deque(maxlen=12)
        self.cop = _Wma(10); self.cop_once = None
        # momentum
        self.rsi2 = _Rsi(2); self.fs_k = deque(maxlen=3)
        self.uo = {n: (_Toplam(n), _Toplam(n)) for n in (7, 14, 28)}
        self.ao5 = _Sma(5); self.ao34 = _Sma(34); self.ac5 = _Sma(5)
        self.cmo_u = _Toplam(9); self.cmo_d = _Toplam(9)
        self.rv_num = deque(maxlen=4); self.rv_den = deque(maxlen=4); self.rv_sn = _Toplam(10); self.rv_sd = _Toplam(10)
        self.rv_rvi = deque(maxlen=4)
        self.fi_m = deque(maxlen=9); self.fi_v = 0.0; self.fi_f = 0.0; self.fi_hazir = 0
        self.smi_r = _Zincir(3, 2); self.smi_a = _Zincir(3, 2); self.smi_sig = _Ema(3)
        self.bop = _Sma(14)
        self.lag = None
        self.cog = deque(maxlen=10); self.cog_once = None
        self.tsi_m = _Zincir(25, 1); self.tsi_m2 = _Ema(13); self.tsi_a = _Zincir(25, 1); self.tsi_a2 = _Ema(13); self.tsi_sig = _Ema(13)
        self.rmi_u = _Ema(20, wilder=True); self.rmi_d = _Ema(20, wilder=True)
        self.psy = _Toplam(12); self.qs = _Sma(8)
        self.rvi_u = _Ema(14); self.rvi_d = _Ema(14); self.std10 = deque(maxlen=10)
        # volatilite
        self.dc55 = 0; self.dc10 = 0
        self.vs_atr = _Ema(20, wilder=True); self.vs = None              # (max, min, yukari, stop)
        # hacim
        self.adl = 0.0; self.adl_e = _Ema(20); self.co3 = _Ema(3); self.co10 = _Ema(10)
        self.kvo_a = _Ema(34); self.kvo_b = _Ema(55); self.kvo_s = _Ema(13); self.hlc3_once = None
        self.efi = _Ema(13); self.eom = _Sma(14)
        self.pvt = 0.0; self.pvt_e = _Ema(20); self.nvi = 1000.0; self.pvi = 1000.0; self.nvi_e = _Ema(255); self.pvi_e = _Ema(255)
        self.wv_pv = self.wv_v = 0.0
        # seviye. Gün / hafta değeri ancak o dönemin BAŞI görüldüyse geçerlidir (ör. yeniden başlayan canlı servis hafta ortasında
        # açılış fiyatını bilemez → None; laboratuvar da aynı kuralla hesaplar)
        self.gun = None; self.gun_agg = None; self.onceki_gun = None; self.gun_acilis = None; self.gun_tam = False
        self.hafta = None; self.hafta_acilis = None; self.hafta_tam = False
        # fiyat hareketi
        self.seri = 0
        self.fr = deque(maxlen=5); self.fr_ust = deque(maxlen=2); self.fr_alt = deque(maxlen=2); self.fr_durum = 0
        self.once = None                                  # önceki mum (o, h, l, c, v)

    def ekle(self, mum, g):
        t, o, h, l, c, v = mum[:6]
        self.say += 1
        on = self.once
        c1 = on[3] if on else None
        kp = self.kap; kp.append(c)
        x = {}
        v2 = self.v2
        if v2:                                                     # kayan nokta hayalet oyu yok: |x| ≤ 1e-9·max(1, c) → 0
            tol = 1e-9 * max(1.0, abs(c))
            I = lambda z: 0 if abs(z) <= tol else _isaret(z)
            if self.son_t is not None and t > self.son_t:
                d_ = t - self.son_t; self.tf = d_ if self.tf is None else min(self.tf, d_)
            ara_bosluk = self.son_t is not None and self.tf is not None and t - self.son_t != self.tf
            self.son_t = t
        else:
            I = _isaret; ara_bosluk = False
        S = lambda a, b: None if a is None or b is None else I(a - b)

        # ---------------------------------------------------------------- hareketli ortalamalar (fiyat ortalamanın üstünde mi)
        sm = {n: s.ekle(c) for n, s in self.sma.items()}
        for n in (20, 50, 100, 200): x[f"x_sma{n}"] = S(c, sm[n])
        x["x_ema20"] = S(c, self.ema20.ekle(c))
        x["x_wma20"] = S(c, self.wma20.ekle(c))
        e1, e2, e3 = self.dema.ekle(c)
        x["x_dema20"] = S(c, None if e2 is None else 2 * e1 - e2)
        x["x_tema20"] = S(c, None if e3 is None else 3 * e1 - 3 * e2 + e3)
        # KAMA (10, 2, 30): ER = |c − c[10]| / Σ|Δc| (10); sc = (ER·(2/3 − 2/31) + 2/31)²
        if len(kp) >= 11:
            son = list(kp)[-11:]; yol = sum(abs(son[i] - son[i - 1]) for i in range(1, 11))
            er = abs(son[-1] - son[0]) / yol if yol > 0 else 0.0
            sc = (er * (2 / 3 - 2 / 31) + 2 / 31) ** 2
            self.kama = c if self.kama is None else self.kama + sc * (c - self.kama)
        x["x_kama"] = S(c, self.kama) if len(kp) >= 21 else None
        if len(kp) >= ALMA_N:
            son = list(kp)[-ALMA_N:]
            x["x_alma"] = S(c, sum(w * p for w, p in zip(_ALMA_W, son)) / _ALMA_TOP)
        else:
            x["x_alma"] = None
        t3 = self.t3.ekle(c)
        x["x_t3"] = S(c, None if t3[5] is None else _T3_C[0] * t3[5] + _T3_C[1] * t3[4] + _T3_C[2] * t3[3] + _T3_C[3] * t3[2])
        x["x_zlema20"] = S(c, self.zlema.ekle(c + (c - kp[-10])) if len(kp) >= 10 else None)
        cv, vv = self.vw_cv.ekle(c * v), self.vw_v.ekle(v)
        x["x_vwma20"] = S(c, cv / vv) if vv else None
        # McGinley Dinamik (14): MD = MD + (c − MD) / (14 · (c / MD)^4); EMA 14 ile başlar
        me = self.mg_e.ekle(c)
        if self.mg is None: self.mg = me
        elif v2:                                                    # k ≥ 1: MD, MD ile c arasında kalır → sonlu ve pozitif
            if self.mg > 0 and c > 0: self.mg += (c - self.mg) / max(1.0, 14 * (c / self.mg) ** 4)
            if not (self.mg is None or (math.isfinite(self.mg) and self.mg > 0)): self.mg = None   # geçersiz → yeniden tohumla
        elif self.mg > 0 and c > 0: self.mg += (c - self.mg) / (14 * (c / self.mg) ** 4)
        x["x_mcginley"] = S(c, self.mg)
        x["x_lsma25"] = S(c, _linreg_son(list(kp)[-25:])) if len(kp) >= 25 else None
        x["x_sma20_50"] = S(sm[20], sm[50])
        x["x_sma50_200"] = S(sm[50], sm[200])
        x["x_ema50_200"] = S(g.get("ema50"), g.get("ema200"))
        gp = {n: e.ekle(c) for n, e in self.guppy.items()}
        x["x_guppy"] = None if gp[60] is None else I(sum(gp[n] for n in GUPPY_KISA) / 6 - sum(gp[n] for n in GUPPY_UZUN) / 6)
        # Williams Alligator: medyan fiyatın SMMA'ları (13, 8, 5), 8 / 5 / 3 mum ileri kaydırılmış → şimdiki değer kaydırma kadar ÖNCEKİ
        med = (h + l) / 2
        for n, d in self.al_gecmis.items(): d.append(self.al[n].ekle(med))
        ag = self.al_gecmis
        cene, dis, dudak = (ag[13][0] if len(ag[13]) == 9 else None), (ag[8][0] if len(ag[8]) == 6 else None), (ag[5][0] if len(ag[5]) == 4 else None)
        if None in (cene, dis, dudak): x["x_alligator"] = None
        else: x["x_alligator"] = 1 if dudak > dis > cene else -1 if dudak < dis < cene else 0
        # Elder Impulse: EMA 13 ve MACD histogramı birlikte artıyor (+1) / azalıyor (−1)
        e13, mh = g.get("ema13"), g.get("macd_hist")
        if e13 is None or mh is None or self.imp_once is None: x["x_elder_impulse"] = None
        else:
            a, b = I(e13 - self.imp_once[0]), I(mh - self.imp_once[1])
            x["x_elder_impulse"] = a if a == b else 0
        self.imp_once = None if e13 is None or mh is None else (e13, mh)
        # Coral Trend (LazyBear; 21, 0,4): altı katlı yumuşatma; başlangıç değeri ilk kapanış (Pine'da 0), 60 mum ısınma
        if self.coral is None: self.coral = [c] * 6
        i = self.coral; i[0] = CORAL_C1 * c + CORAL_C2 * i[0]
        for k in range(1, 6): i[k] = CORAL_C1 * i[k - 1] + CORAL_C2 * i[k]
        bfr = -_cd ** 3 * i[5] + CORAL_C3 * i[4] + CORAL_C4 * i[3] + CORAL_C5 * i[2]
        x["x_coral"] = I(bfr - self.coral_once) if self.coral_once is not None and self.say > 60 else None
        self.coral_once = bfr
        x["x_ichimoku_tk"] = g.get("ichi_tk")
        # Ehlers Süper Yumuşatıcı (10) eğimi ve Anlık Trend Çizgisi (α 0,07); fiyat: (yüksek + düşük) / 2
        self.hl2.append(med)
        if self.ss_p is None: ss = med
        elif len(self.ss) < 2: ss = (med + self.ss_p) / 2
        else: ss = SS_C1 * (med + self.ss_p) / 2 + SS_C2 * self.ss[-1] + SS_C3 * self.ss[-2]
        x["x_ehlers_ss"] = I(ss - self.ss[-1]) if len(self.ss) == 2 and self.say > 30 else None
        self.ss.append(ss); self.ss_p = med
        p = self.hl2
        if self.say < 7 or len(self.it) < 2: it = (p[-1] + 2 * p[-2] + p[-3]) / 4 if len(p) == 3 else p[-1]
        else:
            it = ((IT_A - IT_A ** 2 / 4) * p[-1] + 0.5 * IT_A ** 2 * p[-2] - (IT_A - 0.75 * IT_A ** 2) * p[-3]
                  + 2 * (1 - IT_A) * self.it[-1] - (1 - IT_A) ** 2 * self.it[-2])
        self.it.append(it)
        x["x_ehlers_it"] = I((2 * it - self.it[0]) - it) if len(self.it) == 3 and self.say > 30 else None

        # ---------------------------------------------------------------- trend gücü ve yön
        self.yuk.append(h); self.dus.append(l)
        if len(self.yuk) >= 26:
            yy, dd = list(self.yuk)[-26:], list(self.dus)[-26:]
            ust = max(range(26), key=lambda j: (yy[j], j))                      # en yüksek tepenin konumu (25 = bu mum; eşitlikte en yeni)
            alt = max(range(26), key=lambda j: (-dd[j], j))
            x["x_aroon"] = I(ust - alt)                                     # Aroon Yukarı − Aşağı = (konum farkı) · 100 / 25
        else:
            x["x_aroon"] = None
        if on:
            tr = max(h - l, abs(h - c1), abs(l - c1))
            a, b, trs = self.vm_p.ekle(abs(h - on[2])), self.vm_m.ekle(abs(l - on[1])), self.vtr.ekle(tr)
            x["x_vortex"] = I(a - b) if trs else None
        else:
            tr = h - l; x["x_vortex"] = None
        x["x_lr_egim"] = I(_egim_son(list(kp)[-20:])) if len(kp) >= 20 else None
        atr = g.get("atr")
        if v2:                                                      # Poulos RWI: max_{n=2..14} (H − L[n]) / (ATR_n·√n) vs (H[n] − L) / (ATR_n·√n)
            self.tr_d.append(tr)
            x["x_rwi"] = None
            if len(self.yuk) >= 15 and len(self.tr_d) >= 14:
                trl = list(self.tr_d); rh = rl = 0.0
                for n in range(2, 15):
                    an = sum(trl[-n:]) / n
                    if an <= 0: continue
                    k_ = an * math.sqrt(n)
                    rh = max(rh, (h - self.dus[-1 - n]) / k_); rl = max(rl, (self.yuk[-1 - n] - l) / k_)
                x["x_rwi"] = I(rh - rl)
        elif len(self.yuk) >= 15 and atr:
            x["x_rwi"] = I((h - self.dus[-15]) - (self.yuk[-15] - l))          # aynı payda (ATR·√14) sadeleşir
        else:
            x["x_rwi"] = None
        if v2:                                                      # Hutson TRIX: 100·(EMA³(c) / EMA³(c)[1] − 1)
            tx = self.trix.ekle(c)
            x["x_trix"] = I(100 * (tx[2] / self.trix_once - 1)) if tx[2] is not None and self.trix_once else None
        else:                                                       # 8.0.1 varyantı: log fiyatın üçlü EMA'sının değişim yönü
            tx = self.trix.ekle(math.log(c) if c > 0 else None)
            x["x_trix"] = I(tx[2] - self.trix_once) if tx[2] is not None and self.trix_once is not None else None
        self.trix_once = tx[2]
        if len(kp) >= 31:
            r = [100 * (c / kp[-1 - n] - 1) for n in (10, 15, 20, 30)]
            s = [self.kst_sma[i].ekle(r[i]) for i in range(4)]
            kst = None if None in s else s[0] + 2 * s[1] + 3 * s[2] + 4 * s[3]
            sig = None if kst is None else self.kst_sig.ekle(kst)
            x["x_kst"] = S(kst, sig)
        else:
            x["x_kst"] = None
        # Schaff Trend Cycle (10, 23, 50; 0,5)
        a, b = self.stc_e[0].ekle(c), self.stc_e[1].ekle(c)
        x["x_stc"] = None
        if b is not None:
            m = a - b; self.stc_m.append(m)
            if len(self.stc_m) == 10:
                v1 = min(self.stc_m); aralik_ = max(self.stc_m) - v1
                self.stc_f1 = (m - v1) / aralik_ * 100 if aralik_ > 0 else (self.stc_f1 if self.stc_f1 is not None else 50.0)
                self.stc_pf = self.stc_f1 if self.stc_pf is None else self.stc_pf + 0.5 * (self.stc_f1 - self.stc_pf)
                self.stc_pfd.append(self.stc_pf)
                if len(self.stc_pfd) == 10:
                    v3 = min(self.stc_pfd); v4 = max(self.stc_pfd) - v3
                    self.stc_f2 = (self.stc_pf - v3) / v4 * 100 if v4 > 0 else (self.stc_f2 if self.stc_f2 is not None else 50.0)
                    st = self.stc_f2 if self.stc is None else self.stc + 0.5 * (self.stc_f2 - self.stc)
                    if self.stc is not None and self.stc_once is not None: x["x_stc"] = I(st - self.stc)
                    self.stc_once, self.stc = self.stc, st
        x["x_ppo"] = None if g.get("macd") is None else I(g["macd"])
        self.dpo_sma.append(sm[20])
        x["x_dpo"] = S(c, self.dpo_sma[0]) if len(self.dpo_sma) == 12 and self.dpo_sma[0] is not None else None
        if len(kp) >= 15:
            cp = self.cop.ekle(100 * (c / kp[-15] - 1) + 100 * (c / kp[-12] - 1))
            x["x_coppock"] = I(cp - self.cop_once) if cp is not None and self.cop_once is not None else None
            self.cop_once = cp
        else:
            x["x_coppock"] = None

        # ---------------------------------------------------------------- momentum osilatörleri
        r2 = self.rsi2.ekle(c); x["x_rsi2"] = None if r2 is None else I(r2 - 50)
        if len(self.yuk) >= 5:
            hi, lo = max(list(self.yuk)[-5:]), min(list(self.dus)[-5:])
            k = 50.0 if hi == lo else 100 * (c - lo) / (hi - lo); self.fs_k.append(k)
            x["x_stoch_hizli"] = I(k - sum(self.fs_k) / 3) if len(self.fs_k) == 3 else None
        else:
            x["x_stoch_hizli"] = None
        if on:
            bp, trr = c - min(l, c1), max(h, c1) - min(l, c1)
            ort = [(self.uo[n][0].ekle(bp), self.uo[n][1].ekle(trr)) for n in (7, 14, 28)]
            if ort[2][0] is not None and all(tt for _, tt in ort):
                uo = 100 * (4 * ort[0][0] / ort[0][1] + 2 * ort[1][0] / ort[1][1] + ort[2][0] / ort[2][1]) / 7
                x["x_uo"] = I(uo - 50)
            else:
                x["x_uo"] = None
            d = c - c1; cu, cd = self.cmo_u.ekle(max(d, 0.0)), self.cmo_d.ekle(max(-d, 0.0))
            x["x_cmo"] = None if cu is None else I(cu - cd)
        else:
            x["x_uo"] = x["x_cmo"] = None
        a5, a34 = self.ao5.ekle(med), self.ao34.ekle(med)
        ao = None if a34 is None else a5 - a34
        x["x_ao"] = None if ao is None else I(ao)
        acs = None if ao is None else self.ac5.ekle(ao)
        x["x_ac"] = None if acs is None else I(ao - acs)
        # Relative Vigor Index (10): Σ swma(c − o) / Σ swma(h − l); sinyal = swma(RVI)
        self.rv_num.append(c - o); self.rv_den.append(h - l); x["x_rvgi"] = None
        if len(self.rv_num) == 4:
            sn, sd = self.rv_sn.ekle(_swma(self.rv_num)), self.rv_sd.ekle(_swma(self.rv_den))
            if sn is not None and sd:
                self.rv_rvi.append(sn / sd)
                if len(self.rv_rvi) == 4: x["x_rvgi"] = I(self.rv_rvi[-1] - _swma(self.rv_rvi))
        # Fisher Transform (9): (yüksek + düşük)/2'nin kendi 9 mumluk aralığındaki konumu (TradingView tanımı)
        x["x_fisher"] = None
        self.fi_m.append(med)
        if len(self.fi_m) == 9:
            hi, lo = max(self.fi_m), min(self.fi_m)
            oran = (med - lo) / (hi - lo) - 0.5 if hi > lo else 0.0
            self.fi_v = max(-0.999, min(0.999, 0.66 * oran + 0.67 * self.fi_v))
            f = 0.5 * math.log((1 + self.fi_v) / (1 - self.fi_v)) + 0.5 * self.fi_f
            if self.fi_hazir >= 10: x["x_fisher"] = I(f - self.fi_f)
            self.fi_f = f; self.fi_hazir += 1
        # Stochastic Momentum Index (10, 3, 3): 200 · EMA3(EMA3(c − orta)) / EMA3(EMA3(aralık)); sinyal EMA 3
        x["x_smi"] = None
        if len(self.yuk) >= 10:
            hi, lo = max(list(self.yuk)[-10:]), min(list(self.dus)[-10:])
            r_ = self.smi_r.ekle(c - (hi + lo) / 2)[1]; a_ = self.smi_a.ekle(hi - lo)[1]
            if r_ is not None and a_:
                smi = 200 * r_ / a_; sg = self.smi_sig.ekle(smi)
                if sg is not None: x["x_smi"] = I(smi - sg)
        x["x_bop"] = None if (b_ := self.bop.ekle((c - o) / (h - l) if h > l else 0.0)) is None else I(b_)
        # Laguerre RSI (γ 0,5)
        gm = 0.5
        if self.lag is None: self.lag = [c, c, c, c]
        L0p, L1p, L2p, L3p = self.lag
        L0 = (1 - gm) * c + gm * L0p; L1 = -gm * L0 + L0p + gm * L1p; L2 = -gm * L1 + L1p + gm * L2p; L3 = -gm * L2 + L2p + gm * L3p
        self.lag = [L0, L1, L2, L3]
        cu = max(L0 - L1, 0) + max(L1 - L2, 0) + max(L2 - L3, 0); cd = max(L1 - L0, 0) + max(L2 - L1, 0) + max(L3 - L2, 0)
        x["x_laguerre"] = (I(cu / (cu + cd) - 0.5) if cu + cd > 0 else 0) if self.say > 20 else None
        # Center of Gravity (Ehlers, 10): CG = −Σ (i+1)·p_i / Σ p_i (p_0 en yeni); sinyal bir önceki değer
        self.cog.append(med); x["x_cog"] = None
        if len(self.cog) == 10:
            ps = list(self.cog)[::-1]; top = sum(ps)
            cg = -sum((i + 1) * pp for i, pp in enumerate(ps)) / top if top else 0.0
            if self.cog_once is not None: x["x_cog"] = I(cg - self.cog_once)
            self.cog_once = cg
        # True Strength Index (25, 13; sinyal 13)
        x["x_tsi_blau"] = None
        if on:
            d = c - c1
            m1 = self.tsi_m.ekle(d)[0]; a1 = self.tsi_a.ekle(abs(d))[0]
            m2 = None if m1 is None else self.tsi_m2.ekle(m1); a2 = None if a1 is None else self.tsi_a2.ekle(a1)
            if m2 is not None and a2:
                ts = 100 * m2 / a2; sg = self.tsi_sig.ekle(ts)
                if sg is not None: x["x_tsi_blau"] = I(ts - sg)
        # Relative Momentum Index (20, 5)
        x["x_rmi"] = None
        if len(kp) >= 6:
            mm = c - kp[-6]; u, d = self.rmi_u.ekle(max(mm, 0.0)), self.rmi_d.ekle(max(-mm, 0.0))
            if u is not None: x["x_rmi"] = I(u - d)
        ps = None if c1 is None else self.psy.ekle(1.0 if c > c1 else 0.0)
        x["x_psy"] = None if ps is None else I(ps - 6)
        if v2:                                                      # eşit kapanış yarım sayılır: düz seri yön vermez
            p2 = None if c1 is None else self.psy2.ekle(1.0 if c > c1 else 0.5 if c == c1 else 0.0)
            x["x_psy"] = None if p2 is None else I(p2 - 6)
        x["x_qstick"] = None if (q := self.qs.ekle(c - o)) is None else I(q)
        x["x_elder_ray"] = None if e13 is None else I((h - e13) + (l - e13))
        # Göreli Oynaklık Endeksi (Dorsey; 10, 14): yükselen mumda 10 mumluk standart sapma
        self.std10.append(c); x["x_rvi_dorsey"] = None
        if len(self.std10) == 10 and c1 is not None:
            ort = sum(self.std10) / 10; sd = math.sqrt(max(0.0, sum((z - ort) ** 2 for z in self.std10) / 10))
            u, d = self.rvi_u.ekle(sd if c > c1 else 0.0), self.rvi_d.ekle(sd if c < c1 else 0.0)
            if u is not None: x["x_rvi_dorsey"] = I(u - d)

        # ---------------------------------------------------------------- volatilite / kanal
        bu, ba = g.get("bb_ust"), g.get("bb_alt")
        x["x_bb_disi"] = None if bu is None else (1 if c > bu else -1 if c < ba else 0)
        if len(self.yuk) >= 56:                                     # önceki 55 mum (şimdiki hariç)
            yy, dd = list(self.yuk)[:-1], list(self.dus)[:-1]
            if c > max(yy): self.dc55 = 1
            elif c < min(dd): self.dc55 = -1
            x["x_donchian55"] = self.dc55
        else:
            x["x_donchian55"] = None
        if len(self.yuk) >= 11:
            yy, dd = list(self.yuk)[-11:-1], list(self.dus)[-11:-1]
            if c > max(yy): self.dc10 = 1
            elif c < min(dd): self.dc10 = -1
            x["x_donchian10"] = self.dc10
        else:
            x["x_donchian10"] = None
        # Volatilite Durağı (TradingView yerleşik; kapanış, ATR 20 × 2)
        va = self.vs_atr.ekle(tr); atrm = 2 * va if va is not None else tr
        if self.vs is None: self.vs = [c, c, True, 0.0, True]
        mx, mn, yuk_, stop, _ = self.vs
        mx, mn = max(mx, c), min(mn, c)
        stop = max(stop, mx - atrm) if yuk_ else min(stop, mn + atrm)
        if self.say == 1: stop = c
        yeni = (c - stop > 0.0 if c != stop else yuk_) if v2 else c - stop >= 0.0
        if yeni != yuk_:
            mx = mn = c; stop = mx - atrm if yeni else mn + atrm
        self.vs = [mx, mn, yeni, stop, yuk_]
        x["x_vstop"] = (1 if yeni else -1) if va is not None and self.say > 25 else None

        # ---------------------------------------------------------------- hacim
        clv = ((c - l) - (h - c)) / (h - l) if h > l else 0.0
        self.adl += clv * v
        ae = self.adl_e.ekle(self.adl); x["x_adl"] = S(self.adl, ae)
        a3, a10 = self.co3.ekle(self.adl), self.co10.ekle(self.adl)
        x["x_chaikin_osc"] = S(a3, a10)
        hlc3 = (h + l + c) / 3
        if v2 and self.hlc3_once is not None:                       # Klinger hacim kuvveti (StockCharts): VF = V·2·(dm/cm − 1)·T·100
            T = 1 if hlc3 > self.hlc3_once else -1 if hlc3 < self.hlc3_once else (self.kvo_trend or 0)
            dm = h - l
            if self.kvo_cm is None or self.kvo_dm is None: cm = dm
            else: cm = self.kvo_cm + dm if T == self.kvo_trend else self.kvo_dm + dm
            vf = v * 2 * (dm / cm - 1) * T * 100 if cm > 0 else 0.0
            self.kvo_trend, self.kvo_cm, self.kvo_dm = T, cm, dm
            ka, kb = self.kvo_a.ekle(vf), self.kvo_b.ekle(vf)
            kvo = None if kb is None else ka - kb; ks = None if kvo is None else self.kvo_s.ekle(kvo)
            x["x_kvo"] = S(kvo, ks)
        elif self.hlc3_once is not None:                            # 8.0.1 varyantı: işaretli ham hacim (TradingView KVO)
            sv = v if hlc3 - self.hlc3_once >= 0 else -v
            ka, kb = self.kvo_a.ekle(sv), self.kvo_b.ekle(sv)
            kvo = None if kb is None else ka - kb; ks = None if kvo is None else self.kvo_s.ekle(kvo)
            x["x_kvo"] = S(kvo, ks)
        else:
            x["x_kvo"] = None
        self.hlc3_once = hlc3
        if on:
            ef = self.efi.ekle((c - c1) * v); x["x_efi"] = None if ef is None else I(ef)
            em = self.eom.ekle(((h + l) / 2 - (on[1] + on[2]) / 2) * (h - l) / v if v > 0 else 0.0)
            x["x_eom"] = None if em is None else I(em)
            if c1 > 0:
                oran = (c - c1) / c1
                self.pvt += oran * v
                if v < on[4]: self.nvi *= 1 + oran
                if v > on[4]: self.pvi *= 1 + oran
            pe = self.pvt_e.ekle(self.pvt); x["x_pvt"] = S(self.pvt, pe)
            ne, pe2 = self.nvi_e.ekle(self.nvi), self.pvi_e.ekle(self.pvi)
            x["x_nvi"] = S(self.nvi, ne); x["x_pvi"] = S(self.pvi, pe2)
        else:
            x["x_efi"] = x["x_eom"] = x["x_pvt"] = x["x_nvi"] = x["x_pvi"] = None
        hf = (t + HAFTA_KAYMA) // (7 * GUN)
        if hf != self.hafta:
            self.hafta_tam = self.hafta is not None or (t + HAFTA_KAYMA) % (7 * GUN) == 0
            if v2: self.hafta_tam = (t + HAFTA_KAYMA) % (7 * GUN) == 0     # v2: hafta başı mumu görülmeli (önceki hafta yetmez)
            self.hafta_bosluk = False
            self.hafta, self.hafta_acilis, self.wv_pv, self.wv_v = hf, o, 0.0, 0.0
        elif ara_bosluk: self.hafta_bosluk = True
        self.wv_pv += hlc3 * v; self.wv_v += v
        x["x_vwap_hafta"] = S(c, self.wv_pv / self.wv_v) if self.wv_v > 0 and self.hafta_tam and not self.hafta_bosluk else None

        # ---------------------------------------------------------------- seviyeler (UTC günü / haftası; yalnız kapanmış mumlar)
        gn = t // GUN
        if gn != self.gun:
            if self.gun is not None:
                tam_ = self.gun == gn - 1 and self.gun_tam
                if v2: tam_ = tam_ and not self.gun_bosluk and self.tf is not None and self.gun_say * self.tf == GUN
                self.onceki_gun = (self.gun_agg, tam_)
            self.gun_tam = self.gun is not None or t % GUN == 0
            if v2: self.gun_tam = t % GUN == 0                      # v2: gün başı mumu görülmeli
            self.gun, self.gun_agg, self.gun_acilis = gn, [h, l, c], o
            self.gun_say, self.gun_bosluk = 1, False
        else:
            ag_ = self.gun_agg; ag_[0] = max(ag_[0], h); ag_[1] = min(ag_[1], l); ag_[2] = c
            self.gun_say += 1
            if ara_bosluk: self.gun_bosluk = True
        if self.onceki_gun is not None and self.onceki_gun[1]:
            ph, pl, pc = self.onceki_gun[0]
            x["x_pivot"] = I(c - (ph + pl + pc) / 3)
            x["x_onceki_gun"] = 1 if c > ph else -1 if c < pl else 0
        else:
            x["x_pivot"] = x["x_onceki_gun"] = None
        x["x_gun_acilis"] = I(c - self.gun_acilis) if self.gun_tam and not (v2 and self.gun_bosluk) else None
        x["x_hafta_acilis"] = I(c - self.hafta_acilis) if self.hafta_tam and not (v2 and self.hafta_bosluk) else None

        # ---------------------------------------------------------------- fiyat hareketi ve formasyonlar
        x["x_mum_yonu"] = I(c - o)
        x["x_clv"] = I(clv)
        if c1 is not None:
            self.seri = (max(self.seri, 0) + 1) if c > c1 else (min(self.seri, 0) - 1) if c < c1 else 0
            x["x_seri"] = 1 if self.seri >= 3 else -1 if self.seri <= -3 else 0
            o1, cc1 = on[0], on[3]
            if cc1 < o1 and c > o and c >= o1 and o <= cc1: x["x_yutan"] = 1
            elif cc1 > o1 and c < o and c <= o1 and o >= cc1: x["x_yutan"] = -1
            else: x["x_yutan"] = 0
        else:
            x["x_seri"] = x["x_yutan"] = None
        rng = h - l; govde = abs(c - o); alt_f = min(o, c) - l; ust_f = h - max(o, c); taban = max(govde, 0.05 * rng)
        if rng <= 0: x["x_cekic"] = 0
        elif alt_f >= 2 * taban and ust_f <= 0.25 * rng: x["x_cekic"] = 1
        elif ust_f >= 2 * taban and alt_f <= 0.25 * rng: x["x_cekic"] = -1
        else: x["x_cekic"] = 0
        # Williams fraktalı (5 mum): ortadaki mum iki yanındakilerden yüksek / düşük; 2 mum SONRA teyit edilir
        self.fr.append((h, l))
        if len(self.fr) == 5:
            hh = [z[0] for z in self.fr]; ll = [z[1] for z in self.fr]
            if all(hh[2] > hh[j] for j in (0, 1, 3, 4)): self.fr_ust.append(hh[2])
            if all(ll[2] < ll[j] for j in (0, 1, 3, 4)): self.fr_alt.append(ll[2])
        if self.fr_ust and c > self.fr_ust[-1]: self.fr_durum = 1
        elif self.fr_alt and c < self.fr_alt[-1]: self.fr_durum = -1
        x["x_fraktal"] = self.fr_durum if (self.fr_ust and self.fr_alt) else None
        if len(self.fr_ust) == 2 and len(self.fr_alt) == 2:
            yt, yd = self.fr_ust[1] > self.fr_ust[0], self.fr_alt[1] > self.fr_alt[0]
            dt, dd_ = self.fr_ust[1] < self.fr_ust[0], self.fr_alt[1] < self.fr_alt[0]
            x["x_yapi"] = 1 if yt and yd else -1 if dt and dd_ else 0
        else:
            x["x_yapi"] = None
        self.once = (o, h, l, c, v)
        g.update(x)
        return x


# kod, ad, aile, gereken veri, kaynak (yayımlayan / tanım), oy kuralı. Hepsi "yön oyu" verir. g anahtarı: "x_" + kod.
EK_GOSTERGELER = (
    ("sma20", "SMA 20", "trend", "kapanış", "Basit hareketli ortalama", "Fiyat SMA 20'nin üstünde / altında"),
    ("sma50", "SMA 50", "trend", "kapanış", "Basit hareketli ortalama", "Fiyat SMA 50'nin üstünde / altında"),
    ("sma100", "SMA 100", "trend", "kapanış", "Basit hareketli ortalama", "Fiyat SMA 100'ün üstünde / altında"),
    ("sma200", "SMA 200", "trend", "kapanış", "Basit hareketli ortalama", "Fiyat SMA 200'ün üstünde / altında"),
    ("ema20", "EMA 20", "trend", "kapanış", "Üssel hareketli ortalama", "Fiyat EMA 20'nin üstünde / altında"),
    ("wma20", "WMA 20", "trend", "kapanış", "Ağırlıklı hareketli ortalama", "Fiyat WMA 20'nin üstünde / altında"),
    ("dema20", "DEMA 20", "trend", "kapanış", "Patrick Mulloy (1994)", "Fiyat DEMA 20'nin üstünde / altında"),
    ("tema20", "TEMA 20", "trend", "kapanış", "Patrick Mulloy (1994)", "Fiyat TEMA 20'nin üstünde / altında"),
    ("kama", "KAMA (10, 2, 30)", "trend", "kapanış", "Perry Kaufman", "Fiyat Kaufman uyarlamalı ortalamasının üstünde / altında"),
    ("alma", "ALMA (9, 0,85, 6)", "trend", "kapanış", "Arnaud Legoux, Dimitris Kouzis-Loukas", "Fiyat ALMA'nın üstünde / altında"),
    ("t3", "T3 (5, 0,7)", "trend", "kapanış", "Tim Tillson (1998)", "Fiyat T3'ün üstünde / altında"),
    ("zlema20", "ZLEMA 20", "trend", "kapanış", "John Ehlers, Ric Way", "Fiyat sıfır gecikmeli EMA'nın üstünde / altında"),
    ("vwma20", "VWMA 20", "trend", "kapanış + hacim", "Hacim ağırlıklı ortalama", "Fiyat VWMA 20'nin üstünde / altında"),
    ("mcginley", "McGinley Dinamik (14)", "trend", "kapanış", "John McGinley", "Fiyat McGinley Dinamik'in üstünde / altında"),
    ("lsma25", "Doğrusal Regresyon (LSMA 25)", "trend", "kapanış", "En küçük kareler ortalaması",
     "Fiyat 25 mumluk regresyon doğrusunun üstünde / altında"),
    ("sma20_50", "SMA 20 / 50", "trend", "kapanış", "Hareketli ortalama kesişimi", "SMA 20, SMA 50'nin üstünde / altında"),
    ("sma50_200", "SMA 50 / 200 (altın / ölüm kesişimi)", "trend", "kapanış", "Hareketli ortalama kesişimi",
     "SMA 50, SMA 200'ün üstünde / altında"),
    ("ema50_200", "EMA 50 / 200", "trend", "kapanış", "Hareketli ortalama kesişimi", "EMA 50, EMA 200'ün üstünde / altında"),
    ("guppy", "Guppy GMMA (3–15 / 30–60)", "trend", "kapanış", "Daryl Guppy",
     "Kısa EMA grubunun ortalaması uzun grubun üstünde / altında"),
    ("alligator", "Williams Alligator (13/8/5)", "trend", "OHLC", "Bill Williams",
     "Dudak > diş > çene (yukarı) / tersi (aşağı); karışıksa 0"),
    ("elder_impulse", "Elder Impulse (EMA 13 + MACD)", "trend", "kapanış", "Alexander Elder",
     "EMA 13 ve MACD histogramı birlikte yükseliyor / düşüyor; ayrışırsa 0"),
    ("coral", "Coral Trend (21, 0,4)", "trend", "kapanış", "LazyBear (TradingView, açık kaynak)", "Coral çizgisi yükseliyor / düşüyor"),
    ("ichimoku_tk", "Ichimoku Tenkan / Kijun", "trend", "OHLC", "Goichi Hosoda", "Tenkan-sen, Kijun-sen'in üstünde / altında"),
    ("ehlers_ss", "Ehlers Süper Yumuşatıcı (10)", "trend", "OHLC", "John Ehlers", "Süper yumuşatıcı yükseliyor / düşüyor"),
    ("ehlers_it", "Ehlers Anlık Trend Çizgisi", "trend", "OHLC", "John Ehlers (2001)", "Tetik çizgisi trend çizgisinin üstünde / altında"),
    ("aroon", "Aroon (25)", "trend_guc", "OHLC", "Tushar Chande (1995)", "Aroon Yukarı, Aroon Aşağı'nın üstünde / altında"),
    ("vortex", "Vortex (14)", "trend_guc", "OHLC", "Etienne Botes, Douglas Siepman (2010)", "VI+ , VI−'nin üstünde / altında"),
    ("rwi", "Random Walk Index (14)", "trend_guc", "OHLC", "Michael Poulos", "RWI yüksek, RWI düşüğün üstünde / altında"),
    ("lr_egim", "Doğrusal Regresyon Eğimi (20)", "momentum", "kapanış", "En küçük kareler", "20 mumluk regresyon eğimi artı / eksi"),
    ("trix", "TRIX (15)", "momentum", "kapanış", "Jack Hutson", "TRIX artı / eksi"),
    ("kst", "KST (10/15/20/30)", "momentum", "kapanış", "Martin Pring", "KST sinyal çizgisinin üstünde / altında"),
    ("stc", "Schaff Trend Cycle (10, 23, 50)", "momentum", "kapanış", "Doug Schaff", "STC yükseliyor / düşüyor"),
    ("ppo", "PPO / MACD çizgisi (12, 26)", "momentum", "kapanış", "Gerald Appel", "EMA 12, EMA 26'nın üstünde / altında"),
    ("dpo", "DPO (20)", "momentum", "kapanış", "Trendden arındırılmış fiyat osilatörü", "Fiyat 11 mum önceki SMA 20'nin üstünde / altında"),
    ("coppock", "Coppock Eğrisi (10, 14, 11)", "momentum", "kapanış", "Edwin Coppock (1962)", "Coppock eğrisi yükseliyor / düşüyor"),
    ("rsi2", "RSI (2)", "momentum", "kapanış", "Larry Connors", "RSI (2) 50'nin üstünde / altında"),
    ("stoch_hizli", "Hızlı Stokastik (5, 3)", "momentum", "OHLC", "George Lane", "%K (5), %D'nin (3) üstünde / altında"),
    ("uo", "Ultimate Oscillator (7, 14, 28)", "momentum", "OHLC", "Larry Williams (1976)", "UO 50'nin üstünde / altında"),
    ("ao", "Awesome Oscillator (5, 34)", "momentum", "OHLC", "Bill Williams", "AO artı / eksi"),
    ("ac", "Accelerator Oscillator", "momentum", "OHLC", "Bill Williams", "AO, kendi 5 mumluk ortalamasının üstünde / altında"),
    ("cmo", "Chande Momentum Oscillator (9)", "momentum", "kapanış", "Tushar Chande", "CMO artı / eksi"),
    ("rvgi", "Relative Vigor Index (10)", "momentum", "OHLC", "John Ehlers", "RVI sinyal çizgisinin üstünde / altında"),
    ("fisher", "Fisher Transform (9)", "momentum", "OHLC", "John Ehlers (2002)", "Fisher çizgisi tetiğin (önceki değer) üstünde / altında"),
    ("smi", "Stochastic Momentum Index (10, 3, 3)", "momentum", "OHLC", "William Blau", "SMI sinyal çizgisinin üstünde / altında"),
    ("bop", "Balance of Power (14)", "momentum", "OHLC", "Igor Livshin", "Güç dengesi artı / eksi"),
    ("laguerre", "Laguerre RSI (γ 0,5)", "momentum", "kapanış", "John Ehlers", "Laguerre RSI 0,5'in üstünde / altında"),
    ("cog", "Center of Gravity (10)", "momentum", "OHLC", "John Ehlers", "Ağırlık merkezi yükseliyor / düşüyor"),
    ("tsi_blau", "True Strength Index (25, 13)", "momentum", "kapanış", "William Blau", "TSI sinyal çizgisinin üstünde / altında"),
    ("rmi", "Relative Momentum Index (20, 5)", "momentum", "kapanış", "Roger Altman (1993)", "RMI 50'nin üstünde / altında"),
    ("psy", "Psikolojik Çizgi (12)", "momentum", "kapanış", "Yükselen mum oranı", "Son 12 mumun yarısından fazlası yükselişle kapandı / azı"),
    ("qstick", "Qstick (8)", "momentum", "OHLC", "Tushar Chande", "Gövde ortalaması artı / eksi"),
    ("elder_ray", "Elder Ray (13)", "momentum", "OHLC", "Alexander Elder", "Boğa + ayı gücü artı / eksi"),
    ("rvi_dorsey", "Göreli Oynaklık Endeksi (10, 14)", "momentum", "kapanış", "Donald Dorsey (1993)",
     "Yükselişteki oynaklık düşüştekinden büyük / küçük"),
    ("bb_disi", "Bollinger bant dışı kapanış (20, 2)", "volatilite", "kapanış", "John Bollinger",
     "Kapanış üst bandın üstünde / alt bandın altında; içindeyse 0"),
    ("donchian55", "Donchian 55 kırılımı (Turtle)", "volatilite", "OHLC", "Richard Dennis (Turtle kuralı)",
     "Son kırılım yönü: 55 mumluk tepe / dip aşıldı"),
    ("donchian10", "Donchian 10 kırılımı", "volatilite", "OHLC", "Richard Donchian", "Son kırılım yönü: 10 mumluk tepe / dip aşıldı"),
    ("vstop", "Volatilite Durağı (20, 2)", "volatilite", "OHLC", "J. Welles Wilder", "Volatilite durağına göre yön"),
    ("adl", "Birikim / Dağıtım (A/D) çizgisi", "hacim", "OHLC + hacim", "Marc Chaikin", "A/D çizgisi EMA 20'sinin üstünde / altında"),
    ("chaikin_osc", "Chaikin Osilatörü (3, 10)", "hacim", "OHLC + hacim", "Marc Chaikin", "Chaikin osilatörü artı / eksi"),
    ("kvo", "Klinger Hacim Osilatörü (34, 55, 13)", "hacim", "OHLC + hacim", "Stephen Klinger (TradingView tanımı)",
     "KVO sinyal çizgisinin üstünde / altında"),
    ("efi", "Elder Kuvvet Endeksi (13)", "hacim", "kapanış + hacim", "Alexander Elder", "Kuvvet endeksi artı / eksi"),
    ("eom", "Ease of Movement (14)", "hacim", "OHLC + hacim", "Richard Arms", "Hareket kolaylığı artı / eksi"),
    ("pvt", "Fiyat-Hacim Trendi (PVT)", "hacim", "kapanış + hacim", "Fiyat-hacim trendi", "PVT EMA 20'sinin üstünde / altında"),
    ("nvi", "Negatif Hacim Endeksi (255)", "hacim", "kapanış + hacim", "Paul Dysart, Norman Fosback", "NVI EMA 255'in üstünde / altında"),
    ("pvi", "Pozitif Hacim Endeksi (255)", "hacim", "kapanış + hacim", "Paul Dysart, Norman Fosback", "PVI EMA 255'in üstünde / altında"),
    ("vwap_hafta", "Haftalık VWAP (Pazartesi UTC)", "deger", "OHLC + hacim", "Sabitlenmiş VWAP", "Fiyat haftalık VWAP'ın üstünde / altında"),
    ("pivot", "Klasik Pivot (önceki UTC günü)", "deger", "OHLC", "Klasik pivot noktası", "Fiyat önceki günün pivotunun üstünde / altında"),
    ("onceki_gun", "Önceki gün tepe / dip", "deger", "OHLC", "Önceki gün seviyeleri",
     "Fiyat önceki günün tepesinin üstünde / dibinin altında; aradaysa 0"),
    ("gun_acilis", "Günlük açılış (UTC)", "deger", "OHLC", "Gün açılış fiyatı", "Fiyat günün açılışının üstünde / altında"),
    ("hafta_acilis", "Haftalık açılış (UTC)", "deger", "OHLC", "Hafta açılış fiyatı", "Fiyat haftanın açılışının üstünde / altında"),
    ("mum_yonu", "Son mum yönü", "fiyat", "OHLC", "Fiyat hareketi", "Son mum yükselişle / düşüşle kapandı"),
    ("clv", "Kapanış konumu (CLV)", "fiyat", "OHLC", "Mum içi kapanış konumu", "Kapanış mumun üst / alt yarısında"),
    ("seri", "Ardışık kapanış serisi (3)", "fiyat", "kapanış", "Fiyat hareketi", "En az 3 ardışık yükselen / düşen kapanış; değilse 0"),
    ("yutan", "Yutan mum formasyonu", "fiyat", "OHLC", "Japon mum formasyonu", "Yükseliş / düşüş yutanı; yoksa 0"),
    ("cekic", "Çekiç / Kayan yıldız", "fiyat", "OHLC", "Japon mum formasyonu", "Uzun alt fitil (çekiç) / uzun üst fitil (kayan yıldız); yoksa 0"),
    ("fraktal", "Williams fraktal kırılımı (5 mum)", "fiyat", "OHLC", "Bill Williams",
     "Son kırılım yönü: teyitli fraktal tepe / dip aşıldı (fraktal 2 mum sonra teyit edilir)"),
    ("yapi", "Piyasa yapısı (fraktal tepe / dip)", "fiyat", "OHLC", "Dow teorisi, fraktal tepe / dipler",
     "Yükselen tepe + yükselen dip / alçalan tepe + alçalan dip; karışıksa 0"),
)
EK_AILELER = dict(fiyat="Fiyat hareketi ve mum formasyonları")
assert len(EK_GOSTERGELER) == 77 and len({k for k, *_ in EK_GOSTERGELER}) == 77
