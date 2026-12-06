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
  v3 (2026-12-06, master komut §7 / §20-6,7):
    - SABİT sütun (gözlenen satırlarda varyans 0: hep nötr ya da hep aynı yön) bilgi taşımaz → aile/Meff'e GİRMEZ, `bilgisiz`
      listesinde raporlanır. v2'de ρ = NaN → 0 sayılıyordu: sabit kart sahte BAĞIMSIZ aile ve +1 Meff üretiyordu.
    - Ortak satırlarda tanımsız ρ (bir taraf o satırlarda sabit) bağımsızlık kanıtı değildir → birleştirme tarafında |ρ| = 1.
    - Meff İŞARETLİ korelasyon matrisinden (Li & Ji) hesaplanır. İkili-tam-gözlem matrisi PSD olmayabilir: negatif özdeğerler
      0'a kırpılır, köşegen 1'e ölçeklenir (en yakın geçerli korelasyon yaklaşımı); en küçük özdeğer raporlanır. v2 |λ| kullanıyordu
      → negatif özdeğer Meff'i ŞİŞİRİYORDU.
    - Aile içi YÖN: |ρ| kümeleme negatif korelasyonlu iki kartı da birleştirir; ortalama oy bunları birbirine SİLDİRİRDİ. `yon`
      {kod: ±1} her üyenin ailenin çapa üyesine göre işaretidir; aile özelliği yön düzeltilmiş ortalamadır.
    - Yığılma: en büyük ailenin kart sayısı ve payı raporlanır (tek aileye aşırı yığılma görünür olur; eşik gevşetilmez).
  Kaynak: Li J., Ji L. (2005) Heredity 95:221–227 (Meff); bileşen ayrımı standart tek bağlantılı kümeleme kesimidir.
"""
import numpy as np

AILE_KOR = 0.5
EN_AZ_ORTAK = 200
KOPYA_KOR = 0.8
YONTEM = "veri-korelasyon-ortalama-baglanti-v3"


def ikili_korelasyon(V, eksik, isaretli=False):
    """V: (n, k) int8 oy; eksik: veri yok kodu. Dönüş: (|ρ| matrisi, ortak gözlem matrisi). Tam gözlemli çiftler (pairwise).
    isaretli=True: (ρ, N, tanimsiz) — ρ işaretli; tanimsiz: ortak satırlarda varyans 0 (ρ hesaplanamaz) olan çiftler."""
    M = (V != eksik).astype(np.float64); X = np.where(V == eksik, 0, V).astype(np.float64)
    n = M.T @ M
    sx = X.T @ M; sy = sx.T; sxx = (X * X).T @ M; syy = sxx.T; sxy = X.T @ X
    with np.errstate(invalid="ignore", divide="ignore"):
        cov = sxy - sx * sy / n
        vx = sxx - sx * sx / n; vy = syy - sy * sy / n
        r = cov / np.sqrt(vx * vy)
    tanimsiz = ~np.isfinite(r) | (vx <= 1e-12) | (vy <= 1e-12)
    r = np.clip(np.where(tanimsiz, 0.0, r), -1.0, 1.0); np.fill_diagonal(r, 1.0); np.fill_diagonal(tanimsiz, False)
    if isaretli: return r, n, tanimsiz
    return np.abs(r), n


def gecerli_korelasyon(R):
    """Simetrik R → (PSD korelasyon matrisi, en küçük ham özdeğer, düzeltildi mi). Negatif özdeğerler 0'a kırpılır, köşegen 1."""
    R = (np.asarray(R, float) + np.asarray(R, float).T) / 2; np.fill_diagonal(R, 1.0)
    lam, U = np.linalg.eigh(R); en_kucuk = float(lam.min()) if len(lam) else 1.0
    if en_kucuk >= -1e-10: return R, en_kucuk, False
    P = (U * np.clip(lam, 0.0, None)) @ U.T; d = np.sqrt(np.clip(np.diag(P), 1e-12, None))
    P = P / d[:, None] / d[None, :]; np.fill_diagonal(P, 1.0)
    return P, en_kucuk, True


def meff_li_ji(R):
    """Li & Ji (2005) Meff — GEÇERLİ (PSD) korelasyon matrisinin özdeğerleri; kırpma sonrası λ ≥ 0."""
    lam = np.clip(np.linalg.eigvalsh(gecerli_korelasyon(R)[0]), 0.0, None)
    return float(np.sum((lam >= 1).astype(float) + (lam - np.floor(lam))))


def bilgisiz_sutunlar(V, eksik, tol=1e-12):
    """Gözlenen satırlarında varyansı 0 olan sütunlar (hep nötr / hep aynı yön): bilgi taşımaz, bağımsız aile sayılmaz."""
    M = V != eksik; X = np.where(M, V, 0).astype(float); n = M.sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        ort = X.sum(0) / n; var = (X * X).sum(0) / n - ort * ort
    return np.flatnonzero((n > 0) & ~(var > tol))


def veri_aileleri(V, kodlar, eksik, esik=AILE_KOR, en_az_ortak=EN_AZ_ORTAK, en_cok_satir=300_000):
    """V sütunları kodlar sırasında. Dönüş: dict(yontem, esik, harita{kod: 'A01'…}, aile_sayisi, meff, capraz_en_buyuk_rho,
    belirsiz_cift). Yalnız eğitim satırlarıyla çağrılmalıdır (çağıran sorumlu)."""
    if len(V) > en_cok_satir: V = V[np.linspace(0, len(V) - 1, en_cok_satir).astype(np.int64)]
    k = len(kodlar)
    if k == 0: return dict(yontem=YONTEM, esik=esik, harita={}, yon={}, aile_sayisi=0, meff=0.0, capraz_en_buyuk_rho=None,
                           belirsiz_cift=0, veri_yok=[], bilgisiz=[])
    kendi = (V != eksik).sum(0)
    if (kendi < en_az_ortak).any():                           # kendi verisi yetersiz kart: kimsenin kopyası olamaz, aile de sayılmaz
        ix = np.flatnonzero(kendi >= en_az_ortak)
        alt = veri_aileleri(V[:, ix], [kodlar[i] for i in ix], eksik, esik, en_az_ortak, en_cok_satir)
        alt["veri_yok"] = [kodlar[i] for i in np.flatnonzero(kendi < en_az_ortak)] + alt.get("veri_yok", [])
        return alt
    sabit = bilgisiz_sutunlar(V, eksik)
    if len(sabit):                                            # bilgi taşımayan (sabit) kart: aile değil, Meff'e girmez
        ix = np.setdiff1d(np.arange(k), sabit)
        alt = veri_aileleri(V[:, ix], [kodlar[i] for i in ix], eksik, esik, en_az_ortak, en_cok_satir)
        alt["bilgisiz"] = [kodlar[i] for i in sabit] + alt.get("bilgisiz", [])
        return alt
    Rs, N, tanimsiz = ikili_korelasyon(V, eksik, isaretli=True); R = np.abs(Rs)
    Rb = np.where((N < en_az_ortak) | tanimsiz, 1.0, R)       # yetersiz destek / tanımsız ρ: bağımsız sayılmaz → birleştir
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
    Rm = np.where((N >= en_az_ortak) & ~tanimsiz, Rs, 0.0); np.fill_diagonal(Rm, 1.0)
    _, en_kucuk, duzeltildi = gecerli_korelasyon(Rm)
    capraz_b = Rb[lab[:, None] != lab[None, :]]
    yon = {}
    for g in sira:                                            # çapa = aile içi ortalama |ρ|'su en yüksek üye; yön = sign(ρ(üye, çapa))
        capa = g[int(np.argmax(R[np.ix_(g, g)].mean(1)))]
        for i in g: yon[kodlar[i]] = 1 if (i == capa or Rs[i, capa] >= 0) else -1
    boy = [len(g) for g in sira]
    return dict(yontem=YONTEM, esik=esik, kopya_esik=KOPYA_KOR, en_az_ortak=en_az_ortak, harita=harita, yon=yon,
                aile_sayisi=len(sira), meff=round(meff_li_ji(Rm), 3), tek_baglanti_aile_sayisi=tek,
                korelasyon_en_kucuk_ozdeger=round(en_kucuk, 6), psd_duzeltildi=bool(duzeltildi),
                en_buyuk_aile=max(boy), en_buyuk_aile_payi=round(max(boy) / k, 4), negatif_uye=sum(v < 0 for v in yon.values()),
                capraz_en_buyuk_rho=None if not capraz.size else round(float(capraz.max()), 4),
                capraz_ortalama_ust=None if not capraz_b.size else round(_aileler_arasi_ortalama_en_buyuk(Rb, lab), 4),
                belirsiz_cift=int((((N < en_az_ortak) | tanimsiz) & ~np.eye(k, dtype=bool)).sum() // 2), veri_yok=[], bilgisiz=[])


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


def rejim_kararliligi(V, kodlar, eksik, rejim_maskeleri, en_az_ortak=EN_AZ_ORTAK):
    """Tanı (seçimi değiştirmez): her rejim alt kümesinde aileler YENİDEN kurulur; referans (tüm satırlar) ile çift-düzeyi uyum
    (Rand indeksi: iki kartın 'aynı aile' kararının örtüşme oranı) ve aile sayısı / Meff raporlanır. rejim_maskeleri {ad: bool dizi}."""
    ref = veri_aileleri(V, kodlar, eksik, en_az_ortak=en_az_ortak); out = dict(referans=dict(aile=ref["aile_sayisi"], meff=ref["meff"]))
    for ad, m in rejim_maskeleri.items():
        if int(np.sum(m)) < en_az_ortak: out[ad] = dict(durum="YETERSIZ", satir=int(np.sum(m))); continue
        r = veri_aileleri(V[m], kodlar, eksik, en_az_ortak=en_az_ortak)
        ortak = [k for k in kodlar if k in ref["harita"] and k in r["harita"]]
        a = np.array([ref["harita"][k] for k in ortak]); b = np.array([r["harita"][k] for k in ortak])
        iu = np.triu_indices(len(ortak), 1)
        uyum = float(np.mean((a[:, None] == a[None, :])[iu] == (b[:, None] == b[None, :])[iu])) if len(ortak) > 1 else None
        out[ad] = dict(satir=int(np.sum(m)), aile=r["aile_sayisi"], meff=r["meff"], rand_uyum=None if uyum is None else round(uyum, 4))
    return out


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
