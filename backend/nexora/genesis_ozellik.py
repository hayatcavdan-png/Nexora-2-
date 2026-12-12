"""G12.1 GENESIS V11 — 14 özellik ve 12 hafif model: doğrulanmış Stage1/Stage2 kaynaklarıyla BİREBİR (araştırma; karar her zaman WAIT).

Referans (üretim kanıtıyla aynı SHA256):
  STAGE1 d23f162d… — 12 model (BTC/ETH/SOL × 1/3/5/15 dk), NEXORA_RESEARCH_LINEAR_V1, hash'li ham JSON, olasılık fonksiyonu.
  STAGE2 6cd303fb… — kapalı mum birleştirme (yalnız son kesintisiz dilim) ve 14 özellik (r1 … vwap20).
Bu modül Stage1 dosyasını ÇALIŞTIRMAZ: SHA doğrulanır, MODELS sözlüğü `ast.literal_eval` ile okunur (kod yürütme yok),
Stage1.load'daki sözleşme denetimleri aynen uygulanır. Özellik formülleri Stage2.features ile aynı işlem sırasıyla yazılmıştır;
eşitlik testlerle Stage2'nin kendisine karşı doğrulanır (tests/test_genesis_ozellik.py).

Bilinen sınırlar (gizlenmez):
  * Modellerin eğitim kodu ve HEDEF tanımı bu pakette YOK; model JSON'unda hedef alanı yok → HEDEF_DOGRULANAMADI.
    Olasılık yalnız "tanı" (probability_diagnostic) olarak kullanılır; karar WAIT.
  * Warmup: EMA'lar son kesintisiz dilimin başından başlar (Stage2: ROLLING_SEGMENT_APPROXIMATION); eğitimdeki tam geçmişten farkı
    warmup_farki() ile ÖLÇÜLÜR (sentetik veride), gerçek eğitim fixture'ı yoktur.
  * Önbellek anahtarı: (coin, tf, son kapalı mum zamanı, dilim veri SHA'sı, model SHA, FORMUL_SURUMU). Geç gelen / revize / eksik
    mum dilim SHA'sını değiştirir → yeniden hesap. Artımlı EMA KULLANILMAZ (dilim başı her dakika kaydığından referansla eşit olmaz)."""
import ast, hashlib, json, math, statistics as st, struct
from collections import OrderedDict

STAGE1_SHA = "d23f162d615c3db383b4a524f9f69a1560eefa539de0366aa84a567b3538b1c6"
STAGE2_SHA = "6cd303fbbe433231c3bd690358ce5de7d66ae4e52b18374d8f3907a52253f8eb"
FEATURES = "r1 r5 r20 vol10 vol30 volume_z atr14 adx14 trend20 rsi14 cmf20 obv20 mfi14 vwap20".split()
COINS = ("BTC", "ETH", "SOL"); TFS = (1, 3, 5, 15)
FORMUL_SURUMU = "stage2-6cd303fb"
WARMUP_BAR = 60
HEDEF_DURUMU = "HEDEF_DOGRULANAMADI"          # eğitim kodu yok


class GenesisHatasi(ValueError):
    pass


def _gerek(x, kod):
    if not x: raise GenesisHatasi(kod)


def _div(a, b): return a / b if b else math.nan


def _ema(a):
    out = []; prev = None; count = 0
    for x in a:
        if math.isfinite(x):
            prev = x if prev is None else prev * 13 / 14 + x / 14; count += 1
        out.append(prev if count >= 14 and prev is not None else math.nan)
    return out


# ----------------------------------------------------------------------------------------------------- modeller (Stage1)
def modelleri_yukle(stage1_yolu):
    """Dönüş: {(coin, tf): (model_dict, model_sha256)}. Stage1 dosyası çalıştırılmaz."""
    with open(stage1_yolu, "rb") as f: ham = f.read()
    _gerek(hashlib.sha256(ham).hexdigest() == STAGE1_SHA, "STAGE1_SHA")
    agac = ast.parse(ham.decode("utf-8"))
    kayit = None
    for n in agac.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and getattr(n.targets[0], "id", None) == "MODELS":
            kayit = ast.literal_eval(n.value)
    _gerek(isinstance(kayit, dict), "MODELS_YOK")
    out = {}
    for ad, rec in kayit.items():
        _gerek(hashlib.sha256(rec["raw"].encode()).hexdigest() == rec["sha256"], "MODEL_HASH")
        m = json.loads(rec["raw"]); n = len(m["feature_names"])
        _gerek(m["format"] == "NEXORA_RESEARCH_LINEAR_V1" and m["research_only"] is True and m["default"] == "WAIT" and n == 14, "SOZLESME")
        _gerek(len(set(m["feature_names"])) == n and all(len(m[k]) == n for k in ("feature_mean", "feature_std", "weights_fp64")), "BICIM")
        _gerek(all(math.isfinite(x) for k in ("feature_mean", "feature_std", "weights_fp64") for x in m[k])
               and all(x > 0 for x in m["feature_std"]) and math.isfinite(m["bias"]) and m["clip"] == 12, "SAYISAL")
        _gerek(m["feature_names"] == FEATURES, "OZELLIK_SIRASI")
        out[(m["coin"], m["tf"])] = (m, rec["sha256"])
    _gerek(len(out) == 12 and set(out) == {(c, t) for c in COINS for t in TFS}, "ENVANTER")
    return out


def olasilik(m, degerler):
    """Stage1.probability ile aynı: float32'ye yuvarlama, (x-ort)/std ±12 kırpma, lojistik (±32)."""
    _gerek(set(degerler) == set(m["feature_names"]), "OZELLIK_SOZLESMESI")
    x = [struct.unpack("f", struct.pack("f", float(degerler[k])))[0] for k in m["feature_names"]]
    _gerek(all(math.isfinite(v) for v in x), "SONLU_DEGIL")
    v = sum(w * max(-12, min(12, (a - u) / s)) for a, u, s, w in zip(x, m["feature_mean"], m["feature_std"], m["weights_fp64"])) + m["bias"]
    return 1 / (1 + math.exp(-max(-32, min(32, v))))


def model_maliyeti(m):
    """Bellek/işlem maliyeti: 14 ağırlık, 14 ortalama, 14 std; tahmin başına 14 çarpma + 1 exp."""
    return dict(parametre=3 * len(m["feature_names"]) + 1, json_bayt=len(json.dumps(m, separators=(",", ":"))), carpma=len(m["feature_names"]))


# ----------------------------------------------------------------------------------------------------- mumlar ve özellikler (Stage2)
def mum_sozlesmesi(rows):
    """Stage2 OHLCV sözleşmesi: dakika hizası, sonlu, 0 < l ≤ min(o,c) ≤ max(o,c) ≤ h, v ≥ 0."""
    _gerek(rows and all(r[0] % 60 == 0 and all(math.isfinite(x) for x in r) and 0 < r[3] <= min(r[1], r[4]) <= max(r[1], r[4]) <= r[2]
                        and r[5] >= 0 for r in rows), "OHLCV_SOZLESMESI")


def kapali_bar(rows, tf, now):
    """Yalnız KAPANMIŞ ve TAM (tüm 1 dk mumları olan) tf barları; yalnız en son kesintisiz dilim (boşluk köprülenmez)."""
    groups = {}; step = tf * 60
    for r in rows:
        t = r[0] // step * step
        if t + step <= now: groups.setdefault(t, []).append(r)
    out = []
    for t, g in sorted(groups.items()):
        if [r[0] for r in g] != list(range(t, t + step, 60)): continue
        out.append((t, g[0][1], max(r[2] for r in g), min(r[3] for r in g), g[-1][4], sum(r[5] for r in g)))
    i = len(out) - 1
    while i > 0 and out[i][0] - out[i - 1][0] == step: i -= 1
    return out[i:] if out else []


def ozellikler(b):
    _gerek(len(b) >= WARMUP_BAR, "WARMUP_60_BAR_ALTI")
    _, o, h, l, c, v = zip(*b); n = len(c)
    r = [c[i] / c[i - 1] - 1 for i in range(1, n)]
    delta = [c[i] - c[i - 1] for i in range(1, n)]
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, n)]
    up = [0] + [h[i] - h[i - 1] for i in range(1, n)]; dn = [0] + [l[i - 1] - l[i] for i in range(1, n)]
    atr = _ema(tr); dp = _ema([a if a > b and a > 0 else 0 for a, b in zip(up, dn)]); dm = _ema([b if b > a and b > 0 else 0 for a, b in zip(up, dn)])
    dx = []
    for a, bb, z in zip(dp, dm, atr):
        p = _div(a, z); q = _div(bb, z); dx.append(_div(abs(p - q), p + q))
    valid = [i for i, x in enumerate(dx) if math.isfinite(x)]
    _gerek(bool(valid) and all(math.isfinite(x) for x in dx[valid[0]:]), "DX_TANIMSIZ")
    adx = 100 * _ema(dx)[-1]
    gain = _ema([max(x, 0) for x in delta])[-1]; loss = _ema([max(-x, 0) for x in delta])[-1]
    lv = [math.log1p(x) for x in v[-30:]]; tp = [(a + bb + d) / 3 for a, bb, d in zip(h, l, c)]
    mf = [(2 * c[i] - h[i] - l[i]) / (h[i] - l[i]) * v[i] if h[i] != l[i] else 0 for i in range(n - 20, n)]
    ob = [(1 if delta[i - 1] > 0 else -1 if delta[i - 1] < 0 else 0) * v[i] for i in range(n - 20, n)]
    pos = sum(tp[i] * v[i] for i in range(n - 14, n) if tp[i] > tp[i - 1]); neg = sum(tp[i] * v[i] for i in range(n - 14, n) if tp[i] < tp[i - 1])
    den = sum(v[-20:])
    vals = [r[-1], c[-1] / c[-6] - 1, c[-1] / c[-21] - 1, st.stdev(r[-10:]), st.stdev(r[-30:]), _div(lv[-1] - st.mean(lv), st.stdev(lv)),
            atr[-1] / c[-1], adx, _div(c[-1] - c[-21], sum(abs(x) for x in delta[-20:])), 100 * _div(gain, gain + loss), _div(sum(mf), den),
            _div(sum(ob), den), 100 * _div(pos, pos + neg), _div(c[-1], _div(sum(a * bb for a, bb in zip(tp[-20:], v[-20:])), den)) - 1]
    _gerek(all(math.isfinite(x) for x in vals), "SONLU_OLMAYAN_OZELLIK")
    return dict(zip(FEATURES, vals))


def veri_sha(b):
    return hashlib.sha256(json.dumps(b).encode()).hexdigest()


# ----------------------------------------------------------------------------------------------------- önbellek + profil
class OzellikOnbellegi:
    """LRU. Anahtar: (coin, tf, son_bar_t, bar sayısı, içerik parmak izi, model_sha, FORMUL_SURUMU). Değişmeyen kapalı mum için
    yeniden hesap yok. Parmak izi süreç içi hash(tuple(bar)) (C hızında); denetim için SHA-256 (veri_sha) yalnız çıktıda üretilir —
    SHA-256'yı anahtar yapmak 1200 barda yeniden hesaptan YAVAŞTI (ölçüm: kanit/genesis_olcum.json)."""

    def __init__(self, kapasite=64):
        self.k = kapasite; self.d = OrderedDict(); self.say = dict(isabet=0, hesap=0, gecersiz_kilinan=0)
        self.son_anahtar = {}

    def al(self, coin, tf, b, model_sha):
        anahtar = (coin, tf, b[-1][0], len(b), hash(tuple(b)), model_sha, FORMUL_SURUMU)
        onceki = self.son_anahtar.get((coin, tf))
        if onceki is not None and onceki[2] == anahtar[2] and onceki != anahtar: self.say["gecersiz_kilinan"] += 1   # aynı bar, veri revize
        self.son_anahtar[(coin, tf)] = anahtar
        if anahtar in self.d:
            self.d.move_to_end(anahtar); self.say["isabet"] += 1; return self.d[anahtar], anahtar
        f = ozellikler(b); self.say["hesap"] += 1
        self.d[anahtar] = f
        while len(self.d) > self.k: self.d.popitem(last=False)
        return f, anahtar


def profil_tani(modeller, coin, tf, rows, now, onbellek=None):
    """Tek profil için araştırma tanısı. Hata → WAIT + neden (fail closed). Karar her zaman WAIT."""
    try:
        mum_sozlesmesi(rows)
        b = kapali_bar(rows, tf, now)
        _gerek(b and 0 <= now - b[-1][0] - tf * 60 < tf * 60 + 90, "BAYAT_KAPALI_MUM")
        m, h = modeller[(coin, tf)]
        f, anahtar = onbellek.al(coin, tf, b, h) if onbellek else (ozellikler(b), None)
        p = olasilik(m, f); _gerek(0 <= p <= 1, "OLASILIK")
        return dict(coin=coin, tf=tf, bar=len(b), kapanis_utc=b[-1][0] + tf * 60, probability_diagnostic=p, decision="WAIT",
                    reason="WAIT_INDEPENDENT", warmup="ROLLING_SEGMENT_APPROXIMATION", hedef=HEDEF_DURUMU, model_sha256=h,
                    data_sha256=veri_sha(b), formul=FORMUL_SURUMU, bagimsiz_dogrulama=False)
    except (GenesisHatasi, KeyError, ValueError, ZeroDivisionError, st.StatisticsError) as e:
        return dict(coin=coin, tf=tf, decision="WAIT", reason="WAIT_DATA_OR_MODEL", detail=str(e)[:80], bagimsiz_dogrulama=False)


def warmup_farki(bars_uzun, uzunluklar=(60, 120, 240, 480)):
    """Aynı son bar için farklı geçmiş uzunluklarıyla özellikler; en uzun geçmişe göre en büyük mutlak / göreli fark."""
    ref = ozellikler(bars_uzun); out = {}
    for L in uzunluklar:
        if L > len(bars_uzun): continue
        f = ozellikler(bars_uzun[-L:])
        out[L] = {k: dict(mutlak=abs(f[k] - ref[k]), goreli=abs(f[k] - ref[k]) / (abs(ref[k]) or 1.0)) for k in FEATURES}
    return dict(referans_bar=len(bars_uzun), farklar=out)
