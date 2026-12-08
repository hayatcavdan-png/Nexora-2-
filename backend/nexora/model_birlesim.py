"""G12.1 ağırlıklı birleşim ve stacking — YALNIZ araştırma; terfi yok; test kümesi seçime girmez.

* Katlar kronolojiktir (ileri yürüyen): eğitim yalnız doğrulamadan ÖNCE; doğrulama başından önce `purge`, sonrasında `embargo`
  gözlem dışarıda (etiket ufku örtüşmesi sızıntısı yok).
* Birleşim ağırlıkları ve stacking meta-modeli YALNIZ out-of-fold (OOF) tahminlerle öğrenilir.
* Değerlendirme: OOF dışındaki sonraki "seçim doğrulaması" bloğunda; test bloğu yalnız en sonda, seçimden sonra, bir kez raporlanır.
* Fail closed: birleşim en iyi tekil modelden anlamlı iyi değilse (Brier farkı ≤ esik) champion değişmez.
* Çeşitlilik / maliyet: hata korelasyonu ve model maliyetiyle birlikte rapor; maliyet cezası açık."""
import math


def kronolojik_katlar(n, k=5, purge=0, embargo=0, en_az_egitim=50):
    """[(egitim_idx, dogrulama_idx)], ileri yürüyen. Eğitim: [0, dog_bas - purge); embargo bir sonraki eğitimin sonunu kısaltmaz
    çünkü eğitim hep doğrulamadan önce biter; embargo yalnız bir SONRAKİ doğrulamanın başına uygulanır (örtüşen ufuk)."""
    blok = n // (k + 1); out = []
    for i in range(1, k + 1):
        d_bas = i * blok + (embargo if i > 1 else 0); d_son = (i + 1) * blok if i < k else n
        e_son = d_bas - purge
        if e_son < en_az_egitim or d_bas >= d_son: continue
        out.append((list(range(0, e_son)), list(range(d_bas, d_son))))
    return out


def brier(p, y): return sum((a - b) ** 2 for a, b in zip(p, y)) / len(y)


def logloss(p, y, kirp=1e-6):
    return -sum(b * math.log(min(max(a, kirp), 1 - kirp)) + (1 - b) * math.log(1 - min(max(a, kirp), 1 - kirp)) for a, b in zip(p, y)) / len(y)


def lojistik_egit(X, y, lr=0.1, tur=300, l2=1e-3):
    w = [0.0] * len(X[0]); b = 0.0; n = len(y)
    for _ in range(tur):
        gw = [0.0] * len(w); gb = 0.0
        for xi, yi in zip(X, y):
            z = sum(a * c for a, c in zip(w, xi)) + b; p = 1 / (1 + math.exp(-max(-30, min(30, z))))
            e = p - yi; gb += e
            for j, a in enumerate(xi): gw[j] += e * a
        w = [wj - lr * (g / n + l2 * wj) for wj, g in zip(w, gw)]; b -= lr * gb / n
    return w, b


def lojistik_tahmin(m, X):
    w, b = m
    return [1 / (1 + math.exp(-max(-30, min(30, sum(a * c for a, c in zip(w, x)) + b)))) for x in X]


def oof(tabanlar, X, y, katlar):
    """tabanlar: {ad: egit(X, y) → tahmin_fn}. Dönüş: {ad: {idx: p}} yalnız doğrulama indekslerinde (OOF)."""
    out = {a: {} for a in tabanlar}
    for egt, dog in katlar:
        for a, egit in tabanlar.items():
            f = egit([X[i] for i in egt], [y[i] for i in egt])
            for i, p in zip(dog, f([X[i] for i in dog])): out[a][i] = p
    return out


def agirlik_bul(P, y, adim=0.05):
    """P: [[p_model1, p_model2, ...] her gözlem]. Simpleks üzerinde ızgara + koordinat iniş; negatif ağırlık yok, toplam 1."""
    m = len(P[0]); w = [1 / m] * m
    def skor(w): return brier([sum(a * b for a, b in zip(w, r)) for r in P], y)
    en = skor(w); iyilesti = True
    while iyilesti:
        iyilesti = False
        for i in range(m):
            for j in range(m):
                if i == j or w[j] < adim - 1e-12: continue
                w2 = list(w); w2[i] += adim; w2[j] -= adim
                s = skor(w2)
                if s < en - 1e-12: w, en, iyilesti = w2, s, True
    return [round(x, 6) for x in w], en


def hata_korelasyonu(p1, p2, y):
    e1 = [a - b for a, b in zip(p1, y)]; e2 = [a - b for a, b in zip(p2, y)]
    m1, m2 = sum(e1) / len(e1), sum(e2) / len(e2)
    s = sum((a - m1) * (b - m2) for a, b in zip(e1, e2)); d = math.sqrt(sum((a - m1) ** 2 for a in e1) * sum((b - m2) ** 2 for b in e2))
    return s / d if d else 0.0


def kalibrasyon(p, y, kutu=10):
    k = [[0, 0.0, 0.0] for _ in range(kutu)]
    for a, b in zip(p, y):
        i = min(kutu - 1, int(a * kutu)); k[i][0] += 1; k[i][1] += a; k[i][2] += b
    ece = sum(abs(s / n - o / n) * n for n, s, o in k if n) / len(p)
    return dict(ece=round(ece, 6), kutular=[dict(n=n, ort_p=round(s / n, 4), gozlenen=round(o / n, 4)) for n, s, o in k if n])


def birlesim_arastir(tabanlar, X, y, secim_bas, test_bas, k=4, purge=0, embargo=0, maliyet=None, ceza=0.0, esik=0.0005):
    """X/y kronolojik. [0, secim_bas): OOF katları; [secim_bas, test_bas): seçim doğrulaması; [test_bas, n): test (yalnız rapor)."""
    if not (0 < secim_bas < test_bas <= len(y)): raise ValueError("BLOK_SIRASI")
    katlar = kronolojik_katlar(secim_bas, k, purge, embargo)
    O = oof(tabanlar, X, y, katlar); adlar = sorted(tabanlar)
    ortak = sorted(set.intersection(*(set(O[a]) for a in adlar)))
    if any(i >= secim_bas for i in ortak): raise AssertionError("OOF seçim bloğuna taştı")
    Poof = [[O[a][i] for a in adlar] for i in ortak]; yoof = [y[i] for i in ortak]
    w, _ = agirlik_bul(Poof, yoof)
    meta = lojistik_egit([[math.log(max(min(p, 1 - 1e-6), 1e-6) / (1 - max(min(p, 1 - 1e-6), 1e-6))) for p in r] for r in Poof], yoof)
    # tabanlar seçim bloğundan önceki tüm veriyle (purge'lü) yeniden eğitilir; seçim bloğu yalnız değerlendirme
    egt = list(range(0, secim_bas - purge)); sec = list(range(secim_bas + embargo, test_bas))
    F = {a: tabanlar[a]([X[i] for i in egt], [y[i] for i in egt]) for a in adlar}
    Ps = {a: F[a]([X[i] for i in sec]) for a in adlar}; ys = [y[i] for i in sec]
    tek = {a: brier(Ps[a], ys) for a in adlar}
    agir = [sum(wi * Ps[a][j] for wi, a in zip(w, adlar)) for j in range(len(sec))]
    lg = lambda p: math.log(max(min(p, 1 - 1e-6), 1e-6) / (1 - max(min(p, 1 - 1e-6), 1e-6)))
    stk = lojistik_tahmin(meta, [[lg(Ps[a][j]) for a in adlar] for j in range(len(sec))])
    maliyet = maliyet or {a: 1.0 for a in adlar}
    adaylar = {f"tek:{a}": (tek[a], maliyet[a]) for a in adlar}
    adaylar["agirlikli"] = (brier(agir, ys), sum(maliyet[a] for a, wi in zip(adlar, w) if wi > 0))
    adaylar["stacking"] = (brier(stk, ys), sum(maliyet.values()))
    puan = {a: b + ceza * c for a, (b, c) in adaylar.items()}
    en_tek = min((a for a in puan if a.startswith("tek:")), key=lambda a: (puan[a], a))
    en = min(puan, key=lambda a: (puan[a], a))
    secilen = en if (en == en_tek or puan[en_tek] - puan[en] > esik) else en_tek          # fail closed: küçük fark → tekil
    korel = {f"{a}~{b}": round(hata_korelasyonu(Ps[a], Ps[b], ys), 4) for i, a in enumerate(adlar) for b in adlar[i + 1:]}
    # test: yalnız seçimden SONRA, bir kez
    tst = list(range(test_bas, len(y))); yt = [y[i] for i in tst]
    def tahmin(ad, idx):
        if ad.startswith("tek:"): return F[ad[4:]]([X[i] for i in idx])
        Pa = {a: F[a]([X[i] for i in idx]) for a in adlar}
        if ad == "agirlikli": return [sum(wi * Pa[a][j] for wi, a in zip(w, adlar)) for j in range(len(idx))]
        return lojistik_tahmin(meta, [[lg(Pa[a][j]) for a in adlar] for j in range(len(idx))])
    test_brier = brier(tahmin(secilen, tst), yt) if tst else None
    return dict(katlar=len(katlar), oof_n=len(ortak), agirliklar=dict(zip(adlar, w)), secim_brier={a: round(b, 6) for a, (b, _) in adaylar.items()},
                maliyet={a: c for a, (_, c) in adaylar.items()}, puan={a: round(v, 6) for a, v in puan.items()}, secilen=secilen,
                champion_tekil=en_tek, hata_korelasyonu=korel, kalibrasyon_secilen=kalibrasyon(tahmin(secilen, sec), ys),
                test_brier_tek_sefer=None if test_brier is None else round(test_brier, 6), terfi="YOK", karar="WAIT")
