"""7.4 Kripton Laboratuvarı (ÇEVRİMDIŞI; numpy gerekir, üretim sunucusunda çalışmaz).

  python3 scalp_lab_kripton.py <karar_klasoru> <mum_klasoru> <karne.json> <katalog.json> [rapor_klasoru]

scalp_lab_uret.py çıktısındaki gösterge ATOMLARI (her karar anında her göstergenin tek başına sinyali) ve 1 dk mumlarla:

  1. Tek başına göstergeler: her OLAY atomu (kesişim / yön değişimi) tek başına 1 / 3 / 5 dk sabit vadede. Eğitim döneminde
     kazanma oranı %50'yi geçmeyen olay ELENİR (yön bilgisi yok) ve kombinasyon aramasına alınmaz.
  2. Kombinasyon geliştirme (yalnızca EĞİTİM verisiyle): elenmeyen olay + 1 süzgeç; en iyi 40 ikili + 1 süzgeç daha (ışın araması).
     Her vade için eğitimde Wilson alt sınırı en yüksek 10 aday (n ≥ 1000) finale kalır.
  3. Finalistler: doğrulama (kesin binom, H0 ≤ başa baş, Holm: 3 vade × 10 aday) → dokunulmamış test (Wilson alt sınırı > başa baş,
     n ≥ 200) → örneklem dışı aylık kararlılık. Onay = üçü birden. Doğrulamada oranı %50'nin üstünde kalan finalistler canlıda
     GÖLGEDE ölçülür (karne `golge`); diğerleri elenir.
  4. Kanal iddialarının bağımsız sınaması: (a) kâr al / zarar kes (ATR katları ızgarası) — videodaki sonuç biçimi; (b) ters sinyale
     kadar tut (stop-and-reverse) 1 / 3 / 5 dk ve 1 saatlik mumlarda; (c) sabit vade sonuçları ana karnede.
  5. Yeniden çizim / sahte sinyal denetimi: pivot (dip-tepe) sinyalinin geleceği görerek çizilen hâli ile teyitli hâli; Heikin Ashi
     fiyatıyla dolumun şişirdiği sonuç; 5 dk mum oluşurken görünüp kapanışta kaybolan sinyaller; Sine-Weighted MA örnek kodu.
Sonuç karne["kripton"] alanına yazılır (ana karne scalp_lab_analiz.py ile üretilmiş olmalıdır)."""
import json, math, os, sys, time

import numpy as np

from nexora import kripton_kapi
from nexora import scalp_kripton as KR
from nexora import scalp_lab as L
from nexora.scalp_gosterge import Gostergeler
from nexora.scalp_master import ODEME, basabas
from nexora.scalp_strateji import KRIPTON, STRATEJI_AD, TF_SN, UZMANLAR
from scalp_lab_analiz import AMBARGO, COINLER, DOG, SON, TEST, _temiz, _ts, bolum_maskeleri, nkarne

UZ = tuple(UZMANLAR)
OLAY = [a for a in KR.ATOM_SIRA if a.startswith("o:")]
SUZGEC = [a for a in KR.ATOM_SIRA if not a.startswith("o:")]
FINAL_K, ISIN, EN_AZ_EGITIM, OLAY_BASINA = 10, 40, 1000, 3      # olay başına en fazla 3 finalist (çeşitlilik)
OOS_AYLAR = [(2026, m) for m in range(7, 12)]


def _gosterge_kumesi(a):
    return set(KR.atom_gostergeler(a))


def yukle(klasor, tf):
    parca = []
    for i, c in enumerate(COINLER):
        d = np.load(os.path.join(klasor, f"{c}_{tf}.npz"))
        p = {k: d[k] for k in ("t", "y", "rj", "tam", "atom", "yon")}
        p["coin"] = np.full(len(p["t"]), i, np.int16); parca.append(p)
    a = {k: np.concatenate([p[k] for p in parca]) for k in parca[0]}
    sira = np.lexsort((a["coin"], a["t"]))
    return {k: v[sira] for k, v in a.items()}


def _oran(s):
    k = int((s > 0).sum()); n = k + int((s < 0).sum())
    return k, n


def kombo_dizi(atom, olay, suz, idx=None):
    """Numpy kombinasyon kuralı (scalp_kripton.kombo_yon ile aynı). idx verilirse yalnız o satırlar."""
    A = atom if idx is None else atom[idx]
    y = A[:, KR.ATOM_I["o:" + olay[2:]]].astype(np.int8)
    y = -y if olay.startswith("t:") else y.copy()
    for s in suz:
        x = A[:, KR.ATOM_I[s]]
        y[(x == 0) if s.startswith("k:") else (x != y)] = 0
    return y


def kombinasyonlar(A, tf, be, out):
    """Tek göstergeler, eleme ve kombinasyon geliştirme (eğitim) + finalistlerin doğrulama/test değerlendirmesi."""
    t, y = A["t"], A["y"]
    gecerli = A["tam"] & (A["rj"] >= 0)
    E, D, T = bolum_maskeleri(t); E &= gecerli; D &= gecerli; T &= gecerli
    odeme = ODEME[tf]
    tekler = []
    olay_idx = {}
    for o in OLAY:
        col = A["atom"][:, KR.ATOM_I[o]]
        idx = np.flatnonzero(col != 0); olay_idx[o] = idx
        s = (col[idx] * y[idx]).astype(np.int8)
        ke, ne = _oran(s[E[idx]]); kd, nd = _oran(s[D[idx]]); kt, nt = _oran(s[T[idx]])
        oran_e = ke / ne if ne else None
        elendi = ne < EN_AZ_EGITIM or oran_e is None or oran_e <= 0.5
        ters = ne >= EN_AZ_EGITIM and oran_e is not None and oran_e < 0.5
        tekler.append(dict(atom=o, ad=KR.atom_ad(o), tf=tf, egitim=nkarne(s[E[idx]], odeme), dogrulama=nkarne(s[D[idx]], odeme),
                           test=nkarne(s[T[idx]], odeme), elendi=bool(elendi), ters_aday=bool(ters),
                           neden=("eğitimde yetersiz sinyal" if ne < EN_AZ_EGITIM else
                                  f"eğitimde oran %{100 * oran_e:.2f} ≤ %50: sinyal yönünde bilgi yok; tersi (%{100 - 100 * oran_e:.2f}) "
                                  f"kombinasyon aramasına alındı" if ters else
                                  f"eğitimde oran %{100 * oran_e:.2f}: yön bilgisi yok" if elendi else
                                  f"eğitimde oran %{100 * oran_e:.2f} > %50: kombinasyon aramasına alındı")))
    out["tekler"] += tekler
    # süzgeçlerin tek başına "yön isabeti" (her mumda; süzgeç yönü ile vade sonucu) — betimleyici
    for s_ in SUZGEC:
        if s_.startswith("k:"): continue
        col = A["atom"][:, KR.ATOM_I[s_]]
        m = E & (col != 0)
        k, n = _oran((col[m] * y[m]).astype(np.int8))
        out["suzgecler"].append(dict(atom=s_, ad=KR.atom_ad(s_), tf=tf, egitim_n=n, egitim_oran_pct=round(100 * k / n, 2) if n else None))
    hayatta = [x["atom"] for x in tekler if not x["elendi"]] + ["t:" + x["atom"][2:] for x in tekler if x["ters_aday"]]
    for x in hayatta: olay_idx.setdefault(x, olay_idx["o:" + x[2:]])
    alt = {}                                                     # olay satırlarının atom alt dizisi (her olay için bir kez)

    def egitim_skor(o, suz):
        idx = olay_idx[o]; taban = o[2:]
        if taban not in alt: alt.clear(); alt[taban] = (A["atom"][idx], E[idx], y[idx])
        X, Ei, yi = alt[taban]
        yon = kombo_dizi(X, o, suz)
        m = Ei & (yon != 0)
        k, n = _oran((yon[m] * yi[m]).astype(np.int8))
        return (L.wilson(k, n)[0] if n >= EN_AZ_EGITIM else -1.0), k, n

    adaylar = []
    ikili = []
    for o in hayatta:
        w, k, n = egitim_skor(o, []); adaylar.append((w, o, (), k, n))
        go = _gosterge_kumesi(o)
        for s_ in SUZGEC:
            if _gosterge_kumesi(s_) & go: continue
            w, k, n = egitim_skor(o, [s_]); ikili.append((w, o, (s_,), k, n))
    ikili.sort(key=lambda x: -x[0]); adaylar += ikili
    uclu = []; gorulen3 = set()
    for _, o, (s1,), _, _ in sorted(ikili[:ISIN], key=lambda x: x[1][2:]):
        g1 = _gosterge_kumesi(o) | _gosterge_kumesi(s1)
        for s2 in SUZGEC:
            anahtar = (o, frozenset((s1, s2)))
            if s2 == s1 or anahtar in gorulen3 or _gosterge_kumesi(s2) & g1: continue
            gorulen3.add(anahtar)
            w, k, n = egitim_skor(o, sorted([s1, s2], key=KR.ATOM_I.get)); uclu.append((w, o, tuple(sorted([s1, s2], key=KR.ATOM_I.get)), k, n))
    adaylar += uclu
    alt.clear()
    out["denenen"][str(tf)] = dict(tek=len(OLAY), hayatta=sum(1 for x in hayatta if x.startswith("o:")),
                                   ters=sum(1 for x in hayatta if x.startswith("t:")), ikili=len(ikili), uclu=len(uclu))
    gorulen = set(); final = []; olay_say = {}
    for w, o, suz, k, n in sorted(adaylar, key=lambda x: -x[0]):
        if w < 0 or k / n <= 0.5: continue
        kod = KR.kombo_kod(o, list(suz))
        if kod in gorulen or olay_say.get(o[2:], 0) >= OLAY_BASINA: continue
        gorulen.add(kod); final.append((o, list(suz), kod)); olay_say[o[2:]] = olay_say.get(o[2:], 0) + 1
        if len(final) == FINAL_K: break
    sonuc = []
    for o, suz, kod in final:
        idx = olay_idx[o]; yon = kombo_dizi(A["atom"], o, suz, idx)
        s = (yon * y[idx]).astype(np.int8); m = yon != 0
        h = dict(strateji=kod, ad=KR.kombo_ad(kod), tf=tf, coin=None, olay=o, suzgec=suz,
                 gostergeler=sorted({g for a in [o] + suz for g in KR.atom_gostergeler(a)}),
                 egitim=nkarne(s[m & E[idx]], odeme), dogrulama=nkarne(s[m & D[idx]], odeme), test=nkarne(s[m & T[idx]], odeme))
        h["dogrulama"]["p"] = L.binom_p(h["dogrulama"]["kazanan"], h["dogrulama"]["n"], be)
        aylik = []
        for yy, mm in OOS_AYLAR:
            a_, b_ = _ts(yy, mm, 1), _ts(yy + (mm == 12), mm % 12 + 1, 1)
            mt = m & gecerli[idx] & (t[idx] >= a_) & (t[idx] < b_)
            k_, n_ = _oran(s[mt]); aylik.append(dict(ay=f"{yy}-{mm:02d}", n=n_, oran_pct=round(100 * k_ / n_, 2) if n_ else None))
        h["aylik_oos"] = aylik
        sonuc.append(h)
    return sonuc


def _atr14(h, l, c):
    tr = np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1)))); tr[0] = h[0] - l[0]
    atr = np.full(len(c), np.nan); atr[13] = tr[:14].mean(); x = atr[13]; trl = tr.tolist(); out = atr.tolist()
    for i in range(14, len(c)): x += (trl[i] - x) / 14; out[i] = x
    return out


def iddia_tp_sl(mum_klasoru, A60, coin="BTC", strateji="k_ema50_srsi"):
    """b4p2xeZ93ZI: BTC 1 dk, EMA 50 + Stokastik RSI + ATR; iddia 100 işlemde 83 başarı (kâr al / zarar kes ile). Giriş sinyalden sonraki
    1 dk açılışı; zarar kes = giriş ∓ m·ATR(14); kâr al = giriş ± R·m·ATR. Aynı dakikada ikisi de değerse KAYIP sayılır (temkinli; iyimser
    sayım ayrıca verilir). Aynı anda tek işlem. En fazla 1 gün beklenir. Komisyon ve kayma DAHİL DEĞİL (iddiayı lehine sınar)."""
    d = np.load(os.path.join(mum_klasoru, f"{coin}USDT.npz"))
    t0 = int(d["t"][0]); o, h, l, c = (d[k].astype(np.float64) for k in ("o", "h", "l", "c"))
    atr = _atr14(h, l, c); o, h, l = o.tolist(), h.tolist(), l.tolist(); N = len(o)
    ci = COINLER.index(coin); m = (A60["coin"] == ci) & A60["tam"]
    yon = A60["yon"][m, UZ.index(strateji)]; t = A60["t"][m]
    sig = [(int(tt), int(yy)) for tt, yy in zip(t[yon != 0], yon[yon != 0])]
    out = []
    for msl in (1.0, 1.5, 2.0):
        for rr in (0.5, 1.0, 1.5, 2.0):
            serbest = -1; sonuc = []; belirsiz = 0
            for tt, yy in sig:
                ei = (tt - t0) // 60
                if ei <= serbest or ei >= N - 2: continue
                a = atr[ei - 1]
                if not (a == a) or a <= 0: continue
                giris = o[ei]; sl = giris - yy * msl * a; tp = giris + yy * rr * msl * a
                s = 0; j = ei
                for j in range(ei, min(N, ei + 1440)):
                    if yy > 0: tp_ok, sl_ok = h[j] >= tp, l[j] <= sl
                    else: tp_ok, sl_ok = l[j] <= tp, h[j] >= sl
                    if tp_ok and sl_ok: s = -1; belirsiz += 1; break
                    if sl_ok: s = -1; break
                    if tp_ok: s = 1; break
                serbest = j
                if s: sonuc.append(s)
            k = sum(1 for s in sonuc if s > 0); n = len(sonuc)
            pencere = None
            if n >= 100:
                arr = np.array(sonuc) > 0; cs = np.concatenate([[0], np.cumsum(arr)]); w = cs[100:] - cs[:-100]
                pencere = dict(en_iyi=int(w.max()), medyan=int(np.median(w)), en_kotu=int(w.min()),
                               oran_83_ustu_pct=round(100 * float((w >= 83).mean()), 2))
            a_, u_ = L.wilson(k, n)
            out.append(dict(zarar_kes_atr=msl, kar_zarar_orani=rr, n=n, kazanan=k, oran_pct=round(100 * k / n, 2) if n else None,
                            ci_alt=round(100 * a_, 2), ci_ust=round(100 * u_, 2), basabas_pct=round(100 / (1 + rr), 2),
                            beklenti_R=round((k * rr - (n - k)) / n, 4) if n else None, ayni_mum_belirsiz=belirsiz,
                            iyimser_oran_pct=round(100 * (k + belirsiz) / n, 2) if n else None, pencere_100=pencere))
    return dict(video="b4p2xeZ93ZI", coin=coin, tf="1 dk", strateji=strateji, sinyal=len(sig), izgara=out,
                not_="Videodaki 100 işlem elle seçilmiş bir dönemden; burada 365 günün bütün sinyalleri aynı kuralla sayıldı.")


KOMISYON = 0.001      # gidiş-dönüş %0,1 (vadeli piyasa alıcı komisyonu ~%0,05 × 2); kayma dahil değil


def _sar(yon, giris_px):
    """Ters sinyale kadar tut: her ters sinyalde açık pozisyon kapanır ve yeni yönde açılır. Dönüş: işlem getirileri (oran)."""
    out = []; acik = None
    for yy, px in zip(yon, giris_px):
        if acik is not None and yy != acik[0]:
            out.append(acik[0] * (px / acik[1] - 1)); acik = None
        if acik is None: acik = (yy, px)
    return out


def _ozet(r):
    r = np.asarray(r, np.float64); k = int((r > 0).sum()); z = int((r < 0).sum()); n = k + z
    a, u = L.wilson(k, n)
    kar, zarar = float(r[r > 0].sum()), float(-r[r < 0].sum())
    net_k = r - KOMISYON
    return dict(islem=n, kazanan=k, hatali=z, oran_pct=round(100 * k / n, 2) if n else None, ci_alt=round(100 * a, 2),
                ci_ust=round(100 * u, 2), toplam_getiri_pct=round(100 * float(r.sum()), 2), pf=round(kar / zarar, 3) if zarar else None,
                komisyonlu_getiri_pct=round(100 * float(net_k.sum()), 2),
                komisyonlu_oran_pct=round(100 * float((net_k > 0).mean()), 2) if len(r) else None)


def iddia_sar(mum_klasoru, A_tf):
    """Ters sinyale kadar tut (videoların çoğunun anlattığı al-sat biçimi): 19 coin × 1 / 3 / 5 dk (karar dizilerinden) ve 1 saatlik mumlar
    (aynı göstergeler + atomlar + kombinasyon kuralı, 1 dk arşivden birleştirilmiş). Komisyon ve kayma DAHİL DEĞİL."""
    toplam = {s: {str(tf): [] for tf in list(TF_SN) + [3600]} for s in KRIPTON}
    for ci, c in enumerate(COINLER):
        d = np.load(os.path.join(mum_klasoru, f"{c}USDT.npz"))
        t, o, h, l, cc, v = (d[k] for k in ("t", "o", "h", "l", "c", "v"))
        vb = d["vb"] if "vb" in d.files else None
        t0 = int(t[0])
        for tf, A in A_tf.items():
            mc = A["coin"] == ci; tt = A["t"][mc]; ei = (tt - t0) // 60; ok = ei < len(o)
            Y = A["yon"][mc][ok]; px = o[ei[ok]].astype(np.float64)
            for s in KRIPTON:
                yy = Y[:, UZ.index(s)]; m = yy != 0
                toplam[s][str(tf)] += _sar(yy[m].tolist(), px[m].tolist())
        bas = int(np.ceil(t[0] / 3600) * 3600); i0 = int((bas - t[0]) // 60); n = (len(t) - i0) // 60
        gs = Gostergeler(); kayit = {s: ([], []) for s in KRIPTON}
        for j in range(n):
            a, b = i0 + 60 * j, i0 + 60 * (j + 1)
            m = (int(t[a]), float(o[a]), float(h[a:b].max()), float(l[a:b].min()), float(cc[b - 1]), float(v[a:b].sum()),
                 None if vb is None else float(vb[a:b].sum()))
            g = gs.ekle(m); av = KR.atomlar(g, gs.once)
            if b < len(o):
                for s in KRIPTON:
                    dd = KR.KRIPTON_STRATEJILER[s]; yy = KR.kombo_yon(av, dd["olay"], dd["suzgec"])
                    if yy: kayit[s][0].append(yy); kayit[s][1].append(float(o[b]))
        for s in KRIPTON: toplam[s]["3600"] += _sar(*kayit[s])
        print(f"  SAR {c}", flush=True)
    out = []
    for s in KRIPTON:
        d = KR.KRIPTON_STRATEJILER[s]
        out.append(dict(strateji=s, ad=STRATEJI_AD[s], videolar=d["videolar"], iddia=d.get("iddia"), video_tf=d.get("video_tf"),
                        ters_sinyale_kadar={k: _ozet(v) for k, v in toplam[s].items()}))
    return out


SWMA_NOTU = ("Sine-Weighted MA ATR [InvestorUnknown]: sayfa açıklamasındaki Pine örneği ham metinden okundu. SWMA ağırlıkları "
             "sin(π·(i+1)/uzunluk), toplamı 1'e normalleştirilir ve close[i] ile toplanır; NEXORA aynı formülü kullanır (klasik SWMA'da "
             "payda uzunluk+1'dir). Örnek fonksiyon `src` girdisini kullanmayıp her zaman kapanışı alır; varsayılan kaynak kapanış olduğundan "
             "sonuç değişmez. ATR için normal ATR ya da sinüs ağırlıklı ATR seçilebiliyor; varsayılan seçim ve periyotlar sayfada yok, "
             "NEXORA normal (Wilder) ATR 14 ve SWMA 20 kullanır. 'Özel zaman dilimi' seçeneği request.security kullanır (canlıda yeniden "
             "çizer); NEXORA kullanmaz. Düzeltme: 7.4'ün ilk raporundaki 'örnek kod SWMA'yı kapanışa eşitliyor' tespiti yanlıştı; sayfanın "
             "biçimlendirilmiş metninde [i] italik etiketi sayılıp silindiği için öyle görünüyordu.")


def repaint_denetimi(mum_klasoru):
    """Yeniden çizim ve sahte sinyal: 19 coin, 5 dk mumlar (1 dk arşivden birleştirilmiş)."""
    from numpy.lib.stride_tricks import sliding_window_view as kayan
    pivot = dict(ciz=[0, 0], teyit=[0, 0]); ha = dict(ha_fiyat=[0, 0], gercek=[0, 0]); kaybolan = {k: [0, 0] for k in ("ha", "sma_h", "ema50")}

    def say(hedef, r):
        hedef[0] += int((r > 0).sum()); hedef[1] += int((r != 0).sum())

    for c in COINLER:
        d = np.load(os.path.join(mum_klasoru, f"{c}USDT.npz"))
        t, o, h, l, cc = (d[k] for k in ("t", "o", "h", "l", "c"))
        bas = int(np.ceil(t[0] / 300) * 300); i0 = int((bas - t[0]) // 60); n = (len(t) - i0) // 5
        sl = slice(i0, i0 + 5 * n)
        O_, H_, L_, C_ = (x[sl].astype(np.float64).reshape(n, 5) for x in (o, h, l, cc))
        o5, h5, l5, c5 = O_[:, 0], H_.max(1), L_.min(1), C_[:, -1]
        r_sonraki = np.sign(c5[1:] - o5[1:])                     # r_sonraki[i] = i+1. mumun yönü
        # (1) pivot dip/tepe (5 sol, 5 sağ): grafikte pivot mumuna çizilir (5 mum geleceği görür); canlıda 5 mum sonra teyit edilir
        w = 5; WL = kayan(l5, 2 * w + 1); WH = kayan(h5, 2 * w + 1); mid = np.arange(w, n - w)
        dip = (l5[mid] == WL.min(1)) & ((WL == l5[mid][:, None]).sum(1) == 1)
        tepe = (h5[mid] == WH.max(1)) & ((WH == h5[mid][:, None]).sum(1) == 1)
        yy = np.where(dip & ~tepe, 1, np.where(tepe & ~dip, -1, 0)); i = mid[yy != 0]; yy = yy[yy != 0]
        for anahtar, j in (("ciz", i), ("teyit", i + w)):
            ok = j + 1 < n
            say(pivot[anahtar], yy[ok] * r_sonraki[j[ok]])
        # (2) Heikin Ashi renk dönüşü: sonraki mumun HA açılış→kapanışı (HA grafiğinde çalışan stratejinin dolumu) ile gerçek fiyat
        hc = (o5 + h5 + l5 + c5) / 4; hcl = hc.tolist(); hol = [0.0] * n; hol[0] = (o5[0] + c5[0]) / 2
        for k in range(1, n): hol[k] = (hol[k - 1] + hcl[k - 1]) / 2
        ho = np.array(hol); renk = np.sign(hc - ho)
        don = np.flatnonzero((renk[1:-1] != 0) & (renk[1:-1] != renk[:-2])) + 1
        say(ha["ha_fiyat"], renk[don] * np.sign(hc[don + 1] - ho[don + 1]))
        say(ha["gercek"], renk[don] * r_sonraki[don])
        # (3) 5 dk mum oluşurken (1.–4. dakika sonunda) görünen yeni sinyal kapanışta kayboluyor mu?
        sma_h = np.full(n, np.nan); sma_h[9:] = kayan(h5, 10).mean(1)
        e = [np.nan] * n; e[49] = float(c5[:50].mean()); kk = 2 / 51; c5l = c5.tolist()
        for k in range(50, n): e[k] = e[k - 1] + kk * (c5l[k] - e[k - 1])
        ema = np.array(e)
        I = np.arange(60, n)
        son = dict(ha=(renk[I] != renk[I - 1]) & (renk[I] != 0),
                   sma_h=(c5[I] > sma_h[I]) & ~(c5[I - 1] > sma_h[I - 1]),
                   ema50=(c5[I] > ema[I]) & (c5[I - 1] <= ema[I - 1]))
        gor = {k: np.zeros(len(I), bool) for k in son}
        for m_ in range(4):
            hp, lp, cp = H_[I, :m_ + 1].max(1), L_[I, :m_ + 1].min(1), C_[I, m_]
            rp = np.sign((o5[I] + hp + lp + cp) / 4 - ho[I])
            gor["ha"] |= (rp != renk[I - 1]) & (rp != 0)
            gor["sma_h"] |= (cp > sma_h[I] + (hp - h5[I]) / 10) & ~(c5[I - 1] > sma_h[I - 1])
            gor["ema50"] |= (cp > ema[I - 1]) & (c5[I - 1] <= ema[I - 1])
        for k in son:
            kaybolan[k][1] += int(gor[k].sum()); kaybolan[k][0] += int((gor[k] & ~son[k]).sum())
    oz = lambda kn: dict(kazanan=kn[0], n=kn[1], oran_pct=round(100 * kn[0] / kn[1], 2) if kn[1] else None)
    return dict(
        pivot=dict(aciklama="Dip-tepe (pivot 5/5) sinyali, 5 dk, 19 coin: grafikte pivot mumuna çizilen sinyal (5 mum geleceği görür) ile "
                            "canlıda ancak 5 mum sonra teyit edilebilen aynı sinyalin bir sonraki 5 dk mumdaki yön isabeti",
                   cizim=oz(pivot["ciz"]), teyitli=oz(pivot["teyit"])),
        heikin_ashi=dict(aciklama="HA renk dönüşü, 5 dk, 19 coin: sonraki mumun HA açılış→kapanışı (HA grafiğinde çalışan stratejinin "
                                  "gösterdiği dolum) ile gerçek açılış→kapanış", ha_fiyati=oz(ha["ha_fiyat"]), gercek_fiyat=oz(ha["gercek"])),
        mum_ici=dict(aciklama="5 dk mum oluşurken 1.–4. dakikada görünen yeni sinyallerden kapanışta kaybolanlar. NEXORA yalnızca "
                              "kapanmış mum kullandığı için bu sinyaller onda hiç oluşmaz.",
                     **{k: dict(ad=dict(ha="Heikin Ashi renk dönüşü", sma_h="SMA(yüksek, 10) yukarı kesişimi (SSL yön koşulu)",
                                        ema50="EMA 50 yukarı kesişimi")[k],
                                gorunen=v[1], kaybolan=v[0], kaybolan_pct=round(100 * v[0] / v[1], 2) if v[1] else None)
                        for k, v in kaybolan.items()}),
        swma_ornek=dict(aciklama=SWMA_NOTU, kaynak="TradingView sayfa açıklamasındaki Pine örneği (ham metin)"),
        guvenlik_notu="request.security(...) ile üst zaman dilimi değeri, o mum kapanana kadar canlıda değişir (gerçek zamanlı yeniden "
                      "çizim); lookahead açıkken geçmişte geleceği görür. NEXORA üst zaman dilimi verisi kullanmaz, yalnızca kapanmış "
                      "1 / 3 / 5 dk mumlarla karar verir.")


def calistir(karar_klasoru, mum_klasoru, karne_yol, katalog_yol):
    bas = time.time()
    with open(karne_yol, encoding="utf-8") as f: karne = json.load(f)
    out = dict(uretim_ts=round(time.time()), tekler=[], suzgecler=[], kombo_hucreleri=[], denenen={}, iddialar=[],
               kurallar=dict(final_k=FINAL_K, isin=ISIN, en_az_egitim=EN_AZ_EGITIM, olay_basina=OLAY_BASINA, holm="3 vade × finalist", test="Wilson %95 alt sınırı",
                             golge="doğrulamada oranı %50'nin üstünde kalan finalist"))
    A_tf = {}
    for tf in TF_SN:
        A = yukle(karar_klasoru, tf); A_tf[tf] = A
        out["kombo_hucreleri"] += kombinasyonlar(A, tf, basabas(tf), out)
        print(f"kombinasyon {tf} sn · {time.time() - bas:.0f} sn", flush=True)
    pler = [h["dogrulama"]["p"] for h in out["kombo_hucreleri"]]
    for h, ph in zip(out["kombo_hucreleri"], L.holm(pler)):
        be = 100 * basabas(h["tf"]); d = h["dogrulama"]; ts = h["test"]
        d["p_holm"] = ph; d["gecti"] = ph < 0.05
        oos = [a for a in h["aylik_oos"] if a["n"]]
        kararli = bool(oos) and sum(1 for a in oos if a["oran_pct"] > be) > len(oos) / 2
        ned = []
        if not d["gecti"]: ned.append(f"doğrulamada başa baş üstü kanıtlanamadı (Holm p={ph:.3g})")
        if ts["n"] < 200: ned.append(f"testte yetersiz örnek ({ts['n']})")
        elif ts["ci_alt"] <= be: ned.append(f"test Wilson alt sınırı %{ts['ci_alt']} ≤ başa baş %{be:.2f}")
        if not kararli: ned.append("örneklem dışı ayların çoğunda başa başın altında")
        h["onay"] = not ned
        h["golge"] = bool(d["n"] and d["oran_pct"] > 50)
        h["neden"] = "; ".join(ned) if ned else "onaylı: doğrulama (Holm) + test Wilson alt sınırı + aylık kararlılık"
        h["durum"] = "onayli" if h["onay"] else "golgede" if h["golge"] else "elendi"
    out["iddialar"].append(dict(tur="kar_al_zarar_kes", **iddia_tp_sl(mum_klasoru, A_tf[60])))
    print(f"iddia TP/SL · {time.time() - bas:.0f} sn", flush=True)
    out["ters_sinyal"] = iddia_sar(mum_klasoru, A_tf)
    print(f"iddia SAR · {time.time() - bas:.0f} sn", flush=True)
    del A_tf
    out["repaint"] = repaint_denetimi(mum_klasoru)
    print(f"repaint · {time.time() - bas:.0f} sn", flush=True)
    if katalog_yol and os.path.exists(katalog_yol):
        with open(katalog_yol, encoding="utf-8") as f: kat = json.load(f)
        out["katalog"] = kat.get("ozet")
    out["sure_sn"] = round(time.time() - bas)
    karne["kripton"] = _temiz(out)
    with open(karne_yol, "w", encoding="utf-8") as f: json.dump(karne, f, ensure_ascii=False, separators=(",", ":"))
    return out


def _y(x, o=2):
    return "—" if x is None else f"%{x:.{o}f}".replace(".", ",")


def rapor(karne, klasor):
    """docs/v74/kripton_raporu.md: karnedeki sonuçlardan (sayılar karne dosyasıyla aynı)."""
    k = karne["kripton"]; kat = k.get("katalog") or {}
    hucre = {(h["strateji"], h["tf"]): h for h in karne.get("hucreler", [])}
    r = ["# 7.4 Kripton Gezegeni İndikatör Zekâsı — laboratuvar raporu", "",
         "Kaynak: yalnızca herkese açık YouTube kanal/video sayfaları (@kriptongezegeni) ve TradingView'ın herkese açık gösterge sayfaları. "
         "Altyazılar oturum gerektirdiği için okunamadı; ücretli/VIP içerik ve kapalı kod kullanılmadı. Veri: Binance USDT-M 1 dk mumları, "
         f"19 coin, {karne.get('donem', {}).get('baslangic', '—')} → {karne.get('donem', {}).get('bitis', '—')}. Eğitim / doğrulama / "
         "dokunulmamış test ayrımı ve ödeme (%85, başa baş %54,05) ana karneyle aynıdır. Kâr garantisi yoktur.", ""]
    if kat:
        r += ["## Katalog", "", f"Kanalda {kat.get('kanal_video')} video; herkese açık sayfalardan {kat.get('kataloglanan')} video kataloglandı, "
              f"{kat.get('ilgili')} video strateji/indikatör/sinyal içerikli olarak etiketlendi, {kat.get('aciklamasi_okunan')} videonun açıklaması "
              f"okundu. {kat.get('gosterge_gecen')} açıklamada gösterge adı, {kat.get('indikator_ismi_satiri')} açıklamada \"İndikatör İsmi\" "
              f"satırı, {kat.get('iddia_iceren')} açıklamada başarı iddiası var. {kat.get('stratejiye_donusen')} video "
              f"{kat.get('strateji')} sınanabilir stratejiye dönüştürüldü. {kat.get('cikar_catismasi', '')}", ""]
    kyol = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nexora", "veri", "kripton_katalog.json")
    if os.path.exists(kyol):
        with open(kyol, encoding="utf-8") as f: gl = json.load(f).get("gostergeler") or []
        r += ["## Videolardaki göstergeler · kaynak erişimi ve karar", "",
              "| Gösterge | Karar | Kaynak (TradingView herkese açık sayfa) | Neden |", "|---|---|---|---|"]
        for g in gl:
            tv = g.get("tv") or {}
            kay = f"{tv.get('erisim') or '—'} · {tv.get('yazar') or '—'} · {tv.get('tarih') or '—'}" if tv else "—"
            r.append(f"| {g['ad']} | {g['durum']} | {kay} | {g['neden']} |")
        r += ["", "OPEN-SOURCE: kod herkese açık. TradingView kod servisi oturum açmamış kullanıcıya kaynak vermediği için kod oradan okunmadı (aşılmadı); "
              "HalfTrend, Chandelier Exit ve Connors RSI yazarın herkese açık GitHub deposundaki Pine koduyla, Sine-Weighted MA ATR sayfadaki Pine "
              "örneğiyle doğrulandı. Diğerleri yayımlanmış tanımlardan yazıldı. Kapalı/ücretli kod kullanılmadı.", ""]
    r += ["## Videolardaki stratejiler · sabit vade (dokunulmamış test, 01.09–30.11.2026)", "",
          "| Strateji | Video | Kanalın iddiası | 1 dk | 3 dk | 5 dk | Onay |", "|---|---|---|---|---|---|---|"]
    for s in KRIPTON:
        d = KR.KRIPTON_STRATEJILER[s]; hc = []
        for tf in TF_SN:
            t = (hucre.get((s, tf)) or {}).get("test") or {}
            hc.append(f"{_y(t.get('oran_pct'))} ({t.get('n', '—')})")
        onay = sum(1 for tf in TF_SN if (hucre.get((s, tf)) or {}).get("onay"))
        r.append(f"| {d['ad']} | {', '.join(d['videolar'][:2])} | {d.get('iddia') or '—'} | {' | '.join(hc)} | {onay}/3 |")
    r += ["", "Hücre: test kazanma oranı (işlem sayısı). Başa baş %54,05.", "",
          "## Videolardaki biçim · ters sinyale kadar tut (19 coin, 365 gün, kaldıraçsız)", "",
          "| Strateji | 1 dk isabet · net | 5 dk isabet · net | 1 saat isabet · net | 1 saat %0,1 komisyonla |", "|---|---|---|---|---|"]
    for x in k.get("ters_sinyal") or []:
        v = x["ters_sinyale_kadar"]
        f = lambda a: f"{_y((v.get(a) or {}).get('oran_pct'), 1)} · {_y((v.get(a) or {}).get('toplam_getiri_pct'), 0)} ({(v.get(a) or {}).get('islem', '—')})"
        r.append(f"| {x['ad'].replace('Kripton · ', '')} | {f('60')} | {f('300')} | {f('3600')} | {_y((v.get('3600') or {}).get('komisyonlu_getiri_pct'), 0)} |")
    r += ["", "Net: işlem başı yüzde getirilerin toplamı (komisyonsuz, kayma yok). Trend izleyen kurallarda isabetin %30–40 olması tek başına "
          "kötü değildir; belirleyici olan nettir.", ""]
    for idd in k.get("iddialar") or []:
        r += [f"## İddia sınaması · {idd['video']} ({idd['coin']} {idd['tf']}, {idd['sinyal']} sinyal)", "",
              "Videoda: \"100 işlemde 83 başarılı / 17 başarısız\" (kâr al / zarar kes ile). Burada aynı kural 365 günün bütün sinyallerine "
              "uygulandı; aynı dakikada ikisi de değerse kayıp sayıldı; komisyon yok.", "",
              "| Zarar kes | Kâr/zarar oranı | İşlem | İsabet | Başa baş | Beklenti (R) | En iyi 100'lük pencere | ≥ 83/100 pencere |",
              "|---|---|---|---|---|---|---|---|"]
        for g in idd["izgara"]:
            p = g.get("pencere_100") or {}
            r.append(f"| {g['zarar_kes_atr']} ATR | {g['kar_zarar_orani']} | {g['n']} | {_y(g['oran_pct'])} | {_y(g['basabas_pct'])} | "
                     f"{g['beklenti_R']:+.4f} | {p.get('en_iyi', '—')}/100 | {_y(p.get('oran_83_ustu_pct'))} |")
        r.append("")
    for tf in TF_SN:
        l = [t for t in k.get("tekler") or [] if t["tf"] == tf]
        if not l: continue
        r += [f"## Tek başına göstergeler · {tf // 60} dk", "", "| Olay | Eğitim | Doğrulama | Test | Karar |", "|---|---|---|---|---|"]
        for t in sorted(l, key=lambda t: -(t["egitim"]["oran_pct"] or 0)):
            r.append(f"| {t['ad']} | {_y(t['egitim']['oran_pct'])} ({t['egitim']['n']}) | {_y(t['dogrulama']['oran_pct'])} | "
                     f"{_y(t['test']['oran_pct'])} ({t['test']['n']}) | {'tersi aday' if t.get('ters_aday') else 'elendi' if t['elendi'] else 'aday'} |")
        r.append("")
    r += ["## Robotun geliştirdiği kombinasyonlar (finalistler)", "",
          "| Vade | Kombinasyon | Eğitim | Doğrulama | Holm p | Test | Test %95 alt | Durum |", "|---|---|---|---|---|---|---|---|"]
    for h in k.get("kombo_hucreleri") or []:
        d = h["dogrulama"]; t = h["test"]
        r.append(f"| {h['tf'] // 60} dk | {h['ad'].replace('Kombinasyon: ', '')} | {_y(h['egitim']['oran_pct'])} ({h['egitim']['n']}) | "
                 f"{_y(d['oran_pct'])} ({d['n']}) | {d['p_holm']:.3g} | {_y(t['oran_pct'])} ({t['n']}) | {_y(t['ci_alt'])} | {h['durum']} |")
    rp = k.get("repaint") or {}
    if rp:
        pv, ha, mi = rp["pivot"], rp["heikin_ashi"], rp["mum_ici"]
        r += ["", "## Yeniden çizim · geleceği görme · sahte sinyal", "",
              f"- Dip-tepe (pivot 5/5), 5 dk: grafikte pivot mumuna çizilen sinyal sonraki mumda {_y(pv['cizim']['oran_pct'])} "
              f"({pv['cizim']['n']}), canlıda ancak 5 mum sonra görülebilen aynı sinyal {_y(pv['teyitli']['oran_pct'])} ({pv['teyitli']['n']}).",
              f"- Heikin Ashi renk dönüşü, 5 dk: HA fiyatıyla dolum {_y(ha['ha_fiyati']['oran_pct'])}, gerçek fiyatla {_y(ha['gercek_fiyat']['oran_pct'])} "
              f"({ha['gercek_fiyat']['n']} sinyal).",
              "- Mum kapanmadan görünüp kapanışta kaybolan sinyaller: " + "; ".join(
                  f"{v['ad']} {_y(v['kaybolan_pct'], 1)} ({v['kaybolan']} / {v['gorunen']})" for kk, v in mi.items() if isinstance(v, dict)) + ".",
              "- " + rp["swma_ornek"]["aciklama"], "- " + rp["guvenlik_notu"],
              "- Open Close Cross Strategy R5 (3owzcIuylu4 videosundaki göstergelerden): yazarı herkese açık sayfasında ayrı bir \"NoRepaint\" "
              "sürümü yayımlayıp geriye dönük sonucun o kadar iyi olmayacağını belirtiyor. NEXORA bu göstergeyi kullanmaz.", ""]
    os.makedirs(klasor, exist_ok=True)
    with open(os.path.join(klasor, "kripton_raporu.md"), "w", encoding="utf-8") as f: f.write("\n".join(r) + "\n")


if __name__ == "__main__":
    sys.argv = kripton_kapi.lab_kapisi(sys.argv)          # NATIVE V2: Kripton yalnız --kripton-arastirma ile (açık araştırma modu)
    calistir(*sys.argv[1:5])
    if len(sys.argv) > 5:
        with open(sys.argv[3], encoding="utf-8") as f: rapor(json.load(f), sys.argv[5])
