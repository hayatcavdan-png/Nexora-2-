"""Kapanış (ek görev 7): VERİ GÜDÜMLÜ bağımsız bilgi ailesi — 8 etiketli taksonomi ile 10 aile kabul şartı arasındaki engelin çözümü.

Sorun: gosterge_havuzu.AILELER 8 ekran kategorisidir (trend, momentum, hacim …). Bu etiketler bağımsızlık ÖLÇÜSÜ değildir: aynı
'trend' etiketi altında takvim tabanlı (gün açılışı) ile fiyat ortalaması birlikte durur; farklı etiketli iki gösterge (ör. ROC ve
CMO) neredeyse aynı oyu verir. "≥ 10 bağımsız aile" şartı bu etiketlerle ölçülemez; sayıyı tutturmak için etiket bölmek SAHTE aile
olur, şartı 8'e indirmek gerekçesiz gevşetmedir. İkisi de yapılmaz.

Çözüm (önceden kayıtlı, YALNIZ eğitim verisinde hesaplanır, artefakta dondurulur):
  1. Model üyelerinin oy dizileri arasında ikili tam gözlemli Pearson |ρ| (eksik oy hariç; en az EN_AZ_ORTAK ortak satır).
  2. |ρ| ≥ AILE_KOR (0,5) kenarlarıyla grafın BAĞLI BİLEŞENLERİ = aile. Yapı gereği iki farklı ailenin HER üye çifti için
     |ρ| < 0,5 (tek bağlantılı kesim) — bağımsızlık iddiasının ölçülebilir garantisi. Ortak destek yetersiz çift bağımsız
     SAYILMAZ (aynı aileye konur: kanıt yoksa birleştir).
  3. Etkin bağımsız test sayısı Meff (Li & Ji 2005): korelasyon matrisinin özdeğerlerinden Σ [I(λ ≥ 1) + (λ − ⌊λ⌋)].
  Kabul: aile sayısı ≥ 10 VE Meff ≥ 10 (iki ölçü de; eşik 10 değişmedi). Canlı kapı: karar anında verisi olan aile ≥ 10.
  Kaynak: Li J., Ji L. (2005) Heredity 95:221–227 (Meff); bileşen ayrımı standart tek bağlantılı kümeleme kesimidir.
"""
import numpy as np

AILE_KOR = 0.5
EN_AZ_ORTAK = 200
YONTEM = "veri-korelasyon-bilesenleri-v1"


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
    if k == 0: return dict(yontem=YONTEM, esik=esik, harita={}, aile_sayisi=0, meff=0.0, capraz_en_buyuk_rho=None, belirsiz_cift=0)
    R, N = ikili_korelasyon(V, eksik)
    bag = (R >= esik) | (N < en_az_ortak)                      # yetersiz ortak destek: bağımsız sayılmaz → birleştir
    ana = list(range(k))
    def kok(i):
        while ana[i] != i: ana[i] = ana[ana[i]]; i = ana[i]
        return i
    for i in range(k):
        for j in range(i + 1, k):
            if bag[i, j]: ana[kok(i)] = kok(j)
    gruplar = {}
    for i in range(k): gruplar.setdefault(kok(i), []).append(i)
    sira = sorted(gruplar.values(), key=lambda g: min(g))
    harita = {kodlar[i]: f"A{n + 1:02d}" for n, g in enumerate(sira) for i in g}
    lab = np.array([harita[kodlar[i]] for i in range(k)])
    capraz = R[lab[:, None] != lab[None, :]]
    Rm = np.where(N >= en_az_ortak, R, 0.0); np.fill_diagonal(Rm, 1.0)
    return dict(yontem=YONTEM, esik=esik, en_az_ortak=en_az_ortak, harita=harita, aile_sayisi=len(sira), meff=round(meff_li_ji(Rm), 3),
                capraz_en_buyuk_rho=None if not capraz.size else round(float(capraz.max()), 4),
                belirsiz_cift=int(((N < en_az_ortak) & ~np.eye(k, dtype=bool)).sum() // 2))


def kabul(aile, en_az=10):
    """Model düzeyi: aile sayısı ve Meff ikisi de ≥ en_az. Dönüş: (kabul, neden)."""
    if not aile or not aile.get("harita"): return False, "veri güdümlü aile haritası yok"
    if aile["aile_sayisi"] < en_az: return False, f"veri ailesi {aile['aile_sayisi']} < {en_az}"
    if aile["meff"] < en_az: return False, f"Meff {aile['meff']} < {en_az}"
    return True, None


def capraz_dogrula(V, aile, kodlar, eksik):
    """Tanı: dondurulmuş haritanın BAŞKA dönemde (ör. doğrulama) aileler arası en büyük |ρ| değeri. Seçimi değiştirmez."""
    R, N = ikili_korelasyon(V, eksik)
    lab = np.array([aile["harita"][k] for k in kodlar]); m = (lab[:, None] != lab[None, :]) & (N >= EN_AZ_ORTAK)
    return None if not m.any() else round(float(R[m].max()), 4)
