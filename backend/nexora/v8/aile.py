"""Kapanış (ek görev 7): VERİ GÜDÜMLÜ bağımsız bilgi ailesi — 8 etiketli taksonomi ile 10 aile kabul şartı arasındaki engelin çözümü.

Sorun: gosterge_havuzu.AILELER 8 ekran kategorisidir (trend, momentum, hacim …). Bu etiketler bağımsızlık ÖLÇÜSÜ değildir: aynı
'trend' etiketi altında takvim tabanlı (gün açılışı) ile fiyat ortalaması birlikte durur; farklı etiketli iki gösterge (ör. ROC ve
CMO) neredeyse aynı oyu verir. "≥ 10 bağımsız aile" şartı bu etiketlerle ölçülemez; sayıyı tutturmak için etiket bölmek SAHTE aile
olur, şartı 8'e indirmek gerekçesiz gevşetmedir. İkisi de yapılmaz.

Çözüm (önceden kayıtlı, YALNIZ eğitim verisinde hesaplanır, artefakta dondurulur):
  1. Model üyelerinin oy dizileri arasında ikili tam gözlemli Pearson |ρ| (eksik oy hariç; en az EN_AZ_ORTAK ortak satır).
  2. v2 (2026-12-06): ORTALAMA BAĞLANTILI hiyerarşik kümeleme (UPGMA) — iki küme yalnız üyeleri arasındaki ORTALAMA |ρ| ≥ AILE_KOR
     (0,5) ise birleşir. v1'in bağlı bileşenleri (tek bağlantı) zincirlenir: A~B, B~C … gerçek veride 121 kartın hepsini tek
     aileye topladı (Meff ≈ 52 iken aile = 1; Dot Kaggle, 2026-12-06). KOPYA KISITI: farklı ailelerde |ρ| ≥ KOPYA_KOR (0,8;
     ortak varyans ≥ %64) olan bir çift kalırsa o aileler zorla birleştirilir → kopya sinyal ASLA ayrı aile sayılmaz.
     Ortak destek yetersiz çift bağımsız SAYILMAZ (|ρ| = 1 kabul edilir: kanıt yoksa birleştir). v1 sonucu raporda tutulur.
  3. Etkin bağımsız test sayısı Meff (Li & Ji 2005): korelasyon matrisinin özdeğerlerinden Σ [I(λ ≥ 1) + (λ − ⌊λ⌋)].
  Kabul: aile sayısı ≥ 10 VE Meff ≥ 10 (iki ölçü de; eşik 10 değişmedi). Canlı kapı: karar anında verisi olan aile ≥ 10.
  Kaynak: Li J., Ji L. (2005) Heredity 95:221–227 (Meff); bileşen ayrımı standart tek bağlantılı kümeleme kesimidir.
"""
import numpy as np

AILE_KOR = 0.5
EN_AZ_ORTAK = 200
KOPYA_KOR = 0.8
YONTEM = "veri-korelasyon-ortalama-baglanti-v2"


def ikili_korelasyon(V, eksik):
    """V: (n, k) int8 oy; eksik: veri yok kodu. Dönüş: (|ρ| matrisi, ortak gözlem matrisi). Tam gözlemli çiftler (pairwise)."""
    M = (V != eksik).astype(np.float64); X = np.where(V == eksik, 0, V).astype(np.float64)
    n = M.T @ M
    sx = X.T @ M; sy = sx.T; sxx = (X * X).T @ M; syy = sxx.T; sxy = X.T @ X
    with np.errstate(invalid="ignore", divide="ignore"):
        cov = sxy - sx * sy / n
        vx = sxx - sx * sx / n; vy = syy - sy * sy / n
        r = cov / np.sqrt(vx * vy)
    r = np.abs(np.nan_to_num(r, nan=0.0)); np.fill_diagonal(r, 1.0)
    return r, n


def meff_li_ji(R):
    lam = np.abs(np.linalg.eigvalsh(R))
    return float(np.sum((lam >= 1).astype(float) + (lam - np.floor(lam))))


def veri_aileleri(V, kodlar, eksik, esik=AILE_KOR, en_az_ortak=EN_AZ_ORTAK, en_cok_satir=300_000):
    """V sütunları kodlar sırasında. Dönüş: dict(yontem, esik, harita{kod: 'A01'…}, aile_sayisi, meff, capraz_en_buyuk_rho,
    belirsiz_cift). Yalnız eğitim satırlarıyla çağrılmalıdır (çağıran sorumlu)."""
    if len(V) > en_cok_satir: V = V[np.linspace(0, len(V) - 1, en_cok_satir).astype(np.int64)]
    k = len(kodlar)
    if k == 0: return dict(yontem=YONTEM, esik=esik, harita={}, aile_sayisi=0, meff=0.0, capraz_en_buyuk_rho=None, belirsiz_cift=0,
                           veri_yok=[])
    kendi = (V != eksik).sum(0)
    if (kendi < en_az_ortak).any():                           # kendi verisi yetersiz kart: kimsenin kopyası olamaz, aile de sayılmaz
        ix = np.flatnonzero(kendi >= en_az_ortak)
        alt = veri_aileleri(V[:, ix], [kodlar[i] for i in ix], eksik, esik, en_az_ortak, en_cok_satir)
        alt["veri_yok"] = [kodlar[i] for i in np.flatnonzero(kendi < en_az_ortak)]
        return alt
    R, N = ikili_korelasyon(V, eksik)
    Rb = np.where(N < en_az_ortak, 1.0, R)                    # yetersiz ortak destek: bağımsız sayılmaz → birleştir
    tek = len(_bilesenler(Rb >= esik))                        # v1 (tek bağlantı) — yalnız rapor
    kumeler = _ortalama_baglanti(1.0 - Rb, 1.0 - esik)
    lab = np.empty(k, np.int64)
    for n, g in enumerate(kumeler): lab[g] = n
    kopya = (Rb >= KOPYA_KOR) & (lab[:, None] != lab[None, :])
    if kopya.any():                                           # kopya kısıtı: aileleri birleştir (bileşen düzeyinde)
        B = np.eye(len(kumeler), dtype=bool)
        for i, j in zip(*np.nonzero(kopya)): B[lab[i], lab[j]] = B[lab[j], lab[i]] = True
        kumeler = [sum((kumeler[x] for x in grp), []) for grp in _bilesenler(B)]
    sira = sorted((sorted(g) for g in kumeler), key=lambda g: g[0])
    harita = {kodlar[i]: f"A{n + 1:02d}" for n, g in enumerate(sira) for i in g}
    lab = np.array([harita[kodlar[i]] for i in range(k)])
    capraz = R[lab[:, None] != lab[None, :]]
    Rm = np.where(N >= en_az_ortak, R, 0.0); np.fill_diagonal(Rm, 1.0)
    capraz_b = Rb[lab[:, None] != lab[None, :]]
    return dict(yontem=YONTEM, esik=esik, kopya_esik=KOPYA_KOR, en_az_ortak=en_az_ortak, harita=harita, aile_sayisi=len(sira),
                meff=round(meff_li_ji(Rm), 3), tek_baglanti_aile_sayisi=tek,
                capraz_en_buyuk_rho=None if not capraz.size else round(float(capraz.max()), 4),
                capraz_ortalama_ust=None if not capraz_b.size else round(_aileler_arasi_ortalama_en_buyuk(Rb, lab), 4),
                belirsiz_cift=int(((N < en_az_ortak) & ~np.eye(k, dtype=bool)).sum() // 2), veri_yok=[])


def _bilesenler(B):
    """Boolean komşuluk → bağlı bileşenler (indeks listeleri)."""
    k = len(B); ana = list(range(k))
    def kok(i):
        while ana[i] != i: ana[i] = ana[ana[i]]; i = ana[i]
        return i
    for i, j in zip(*np.nonzero(np.triu(B, 1))): ana[kok(i)] = kok(j)
    g = {}
    for i in range(k): g.setdefault(kok(i), []).append(i)
    return list(g.values())


def _ortalama_baglanti(D, kesim):
    """UPGMA: küme mesafesi = üyeler arası ortalama mesafe; en yakın çift kesim'e kadar birleşir (deterministik, Lance-Williams)."""
    k = len(D); Dm = np.array(D, float); np.fill_diagonal(Dm, np.inf); kume = {i: [i] for i in range(k)}
    while len(kume) > 1:
        idx = np.array(sorted(kume)); sub = Dm[np.ix_(idx, idx)]
        i, j = np.unravel_index(np.argmin(sub), sub.shape)
        if sub[i, j] > kesim + 1e-12: break
        a, b = sorted((int(idx[i]), int(idx[j]))); na, nb = len(kume[a]), len(kume[b])
        for c in kume:
            if c not in (a, b): Dm[a, c] = Dm[c, a] = (na * Dm[a, c] + nb * Dm[b, c]) / (na + nb)
        kume[a] += kume.pop(b); Dm[b, :] = np.inf; Dm[:, b] = np.inf
    return list(kume.values())


def _aileler_arasi_ortalama_en_buyuk(R, lab):
    """Aileler arası ORTALAMA |ρ|'nun en büyüğü (yapı gereği < AILE_KOR)."""
    u = np.unique(lab); en = 0.0
    for x in range(len(u)):
        for y in range(x + 1, len(u)):
            en = max(en, float(R[np.ix_(lab == u[x], lab == u[y])].mean()))
    return en


def kabul(aile, en_az=10):
    """Model düzeyi: aile sayısı ve Meff ikisi de ≥ en_az. Dönüş: (kabul, neden)."""
    if not aile or not aile.get("harita"): return False, "veri güdümlü aile haritası yok"
    if aile["aile_sayisi"] < en_az: return False, f"veri ailesi {aile['aile_sayisi']} < {en_az}"
    if aile["meff"] < en_az: return False, f"Meff {aile['meff']} < {en_az}"
    return True, None


def capraz_dogrula(V, aile, kodlar, eksik):
    """Tanı: dondurulmuş haritanın BAŞKA dönemde (ör. doğrulama) aileler arası en büyük |ρ| değeri. Seçimi değiştirmez."""
    R, N = ikili_korelasyon(V, eksik)
    lab = np.array([aile["harita"].get(k, "VY") for k in kodlar]); v = lab != "VY"
    m = (lab[:, None] != lab[None, :]) & (N >= EN_AZ_ORTAK) & v[:, None] & v[None, :]
    return None if not m.any() else round(float(R[m].max()), 4)
