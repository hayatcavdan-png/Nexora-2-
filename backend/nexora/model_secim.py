"""G12-4 Dinamik model seçimi — YALNIZ ARAŞTIRMA ADAYI; standart kütüphane; arşive yazmaz/silmez; otomatik üretim terfisi YOK.

Girdi: arşiv manifesti (sunucudan salt okunur dışa aktarılır; bkz. G12 teslim belgesi). Her model kaydı:
  {yol, sha256, boyut, surum (V4..V10), aile, bicim, hedef{tur, ufuk_bar}, coin, tf_dk, ozellik_surumu, normalizasyon_surumu,
   egitim_araligi{bas, bit}, ortam{python, kutuphane{ad: surum}}, dogrulama{brier, n, kaynak: oof|dogrulama|test}, rejim?}
Kurallar:
  * V6 başlangıç paketi (START_ONLY) tamamlanmış eğitim sayılmaz → elenir.
  * pickle / joblib / tam torch (.pt/.pth) üretimde AÇILMAZ (GUVENSIZ_BICIM). Güvenli: .json (LogReg/XGBoost JSON), .ubj (XGBoost
    UBJSON), .txt (LightGBM metin modeli), .safetensors (PyTorch ağırlık). Dönüştürülemeyen engelli kalır.
  * Dosya yoksa / SHA veya boyut uyuşmazsa DATA_BLOCKED; gerekli kütüphane ortamda yoksa ENV_BLOCKED.
  * Hedef / coin / vade uyumsuzsa elenir. Rejim bilgisi olmayan modele uzmanlık atanmaz.
  * Seçim ölçütü yalnız out-of-fold veya doğrulama kümesi; test kümesi ölçütü seçimde KULLANILMAZ (TEST_KUMESI_SECIMDE).
  * Sıralama deterministik: (brier, boyut, sha256). Çoklu test için Holm düzeltmesi. Seçim = araştırma challenger'ı; terfi YOK.
"""
import hashlib, json, math, os, time
from collections import OrderedDict

GUVENLI_BICIM = {".json": None, ".ubj": "xgboost", ".txt": "lightgbm", ".safetensors": "safetensors"}
GUVENSIZ_BICIM = {".pkl", ".pickle", ".joblib", ".pt", ".pth", ".bin", ".sav", ".dill"}
SURUMLER = ("V4", "V5", "V6", "V7", "V8", "V9", "V10", "V11")
BASLANGIC_SURUM = {"V6"}
MAKS_MODEL_BAYT = 64 * 1024 * 1024
API_MAKS_KAYIT = 60
API_MAKS_BAYT = 32 * 1024


def bicim(yol):
    return os.path.splitext(yol)[1].lower()


def sha256_dosya(yol, parca=1 << 20):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for b in iter(lambda: f.read(parca), b""): h.update(b)
    return h.hexdigest()


def dosya_dogrula(yol, sha, boyut, maks=MAKS_MODEL_BAYT):
    """(ok, neden). Boyut önce stat ile (büyük dosya okunmaz), sonra akışlı SHA256."""
    if not os.path.isfile(yol): return False, "DATA_BLOCKED:DOSYA_YOK"
    b = os.path.getsize(yol)
    if b > maks: return False, f"DATA_BLOCKED:BOYUT_SINIRI({b}>{maks})"
    if boyut is not None and b != boyut: return False, f"DATA_BLOCKED:BOYUT({b}≠{boyut})"
    if sha256_dosya(yol) != sha: return False, "DATA_BLOCKED:SHA"
    return True, None


def envanter_ozet(manifest):
    """Dosya sayısı ile benzersiz davranış (SHA) sayısı ayrı; sürümler ayrı; V6 başlangıç; güvensiz biçim ve engeller açık."""
    m = manifest.get("modeller", [])
    sha = {}
    for x in m: sha.setdefault(x.get("sha256"), []).append(x.get("yol"))
    surum = {}
    for x in m: surum[x.get("surum", "?")] = surum.get(x.get("surum", "?"), 0) + 1
    guvensiz = sum(1 for x in m if bicim(x.get("yol", "")) in GUVENSIZ_BICIM)
    return dict(dosya=len(m), benzersiz_sha=len(sha), tekrar_sha=sum(1 for v in sha.values() if len(v) > 1), surum=dict(sorted(surum.items())),
                v6_baslangic=sum(1 for x in m if x.get("surum") in BASLANGIC_SURUM), guvensiz_bicim=guvensiz,
                engelli=sum(1 for x in m if x.get("guvenli_yukleme") is False or bicim(x.get("yol", "")) in GUVENSIZ_BICIM),
                arsiv_uyesi=manifest.get("arsiv_uyesi"), not_="dosya sayısı ≠ benzersiz model davranışı")


def _kutuphane_var(aile_kut, ortam):
    return aile_kut is None or aile_kut in (ortam or {})


def degerlendir(x, coin, tf_dk, hedef, ortam, kok="."):
    """Tek aday: dict(sha, durum SECILEBILIR|ELENDI, neden[], olcut)."""
    n = []
    if x.get("surum") not in SURUMLER: n.append("SURUM_BILINMIYOR")
    if x.get("surum") in BASLANGIC_SURUM: n.append("V6_BASLANGIC_PAKETI")
    b = bicim(x.get("yol", ""))
    if b in GUVENSIZ_BICIM: n.append("GUVENSIZ_BICIM")
    elif b not in GUVENLI_BICIM: n.append("BICIM_BILINMIYOR")
    if (x.get("coin"), x.get("tf_dk")) != (coin, tf_dk): n.append("COIN_VADE_UYUMSUZ")
    if x.get("hedef") != hedef: n.append("HEDEF_UYUMSUZ")
    d = x.get("dogrulama") or {}
    if d.get("kaynak") == "test": n.append("TEST_KUMESI_SECIMDE")
    elif d.get("kaynak") not in ("oof", "dogrulama") or not isinstance(d.get("brier"), (int, float)) or not math.isfinite(d["brier"]):
        n.append("DOGRULAMA_OLCUTU_YOK")
    if not n:
        if not _kutuphane_var(GUVENLI_BICIM.get(b), ortam): n.append(f"ENV_BLOCKED:{GUVENLI_BICIM.get(b)}")
        else:
            ok, neden = dosya_dogrula(os.path.join(kok, x["yol"]), x.get("sha256"), x.get("boyut"))
            if not ok: n.append(neden)
    uzmanlik = x.get("rejim") if x.get("rejim") else None            # uydurma uzmanlık yok
    return dict(sha256=x.get("sha256"), yol=x.get("yol"), surum=x.get("surum"), aile=x.get("aile"), durum="ELENDI" if n else "SECILEBILIR",
                neden=n, brier=d.get("brier"), n_dogrulama=d.get("n"), boyut=x.get("boyut"), rejim_uzmanligi=uzmanlik)


def aday_listesi(manifest, coin, tf_dk, hedef, ortam=None, kok="."):
    """Deterministik aday listesi + her adayın seçilme/elenme nedeni. Terfi YOK: sonuç yalnız araştırma challenger'ı."""
    tum = [degerlendir(x, coin, tf_dk, hedef, ortam or {}, kok) for x in manifest.get("modeller", [])
           if x.get("coin") == coin and x.get("tf_dk") == tf_dk]
    sec = sorted((a for a in tum if a["durum"] == "SECILEBILIR"), key=lambda a: (a["brier"], a["boyut"] or 0, a["sha256"]))
    eln = sorted((a for a in tum if a["durum"] != "SECILEBILIR"), key=lambda a: (a["sha256"] or "", a["yol"] or ""))
    if sec: durum = "OK"
    elif any(k.startswith("DATA_BLOCKED") for a in eln for k in a["neden"]): durum = "DATA_BLOCKED"
    elif any(k.startswith("ENV_BLOCKED") for a in eln for k in a["neden"]): durum = "ENV_BLOCKED"
    else: durum = "ADAY_YOK"
    return dict(coin=coin, tf_dk=tf_dk, hedef=hedef, secilebilir=sec, elenen=eln, challenger=sec[0]["sha256"] if sec else None,
                terfi="YOK", durum=durum)


def holm(p_degerleri, alfa=0.05):
    """{ad: p} → {ad: reddedildi mi} — Holm-Bonferroni (adaylar arası çoğul test)."""
    s = sorted(p_degerleri.items(), key=lambda kv: (kv[1], kv[0])); m = len(s); out = {}; dur = False
    for i, (ad, p) in enumerate(s):
        if dur or p > alfa / (m - i): dur = True; out[ad] = False
        else: out[ad] = True
    return out


def hata_korelasyonu(a, b):
    """İki modelin hata dizileri (aynı örnekler) arasında Pearson korelasyonu; araştırma ölçümü."""
    n = len(a)
    if n != len(b) or n < 3: return None
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a)); sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    if sa == 0 or sb == 0: return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


def kalibrasyon_yeterli(n, en_az=200, kutu=10):
    """Kalibrasyon (güvenilirlik eğrisi) için kutu başına ortalama ≥20 örnek gerekir."""
    return dict(yeterli=n >= en_az, n=n, kutu=kutu, kutu_basina=round(n / kutu, 1), en_az=en_az)


class ModelOnbellek:
    """Sınırlı LRU: tüm modeller RAM'e aynı anda yüklenmez. yukleyici(yol) yalnız güvenli biçimler için çağrılır."""

    def __init__(self, maks_bayt=32 * 1024 * 1024, maks_adet=4):
        self.maks_bayt, self.maks_adet = maks_bayt, maks_adet; self.d = OrderedDict(); self.bayt = 0
        self.say = dict(isabet=0, kacirma=0, cikarilan=0, red=0); self.son_maliyet = None

    def al(self, kayit, yukleyici, kok="."):
        sha = kayit["sha256"]
        if sha in self.d: self.d.move_to_end(sha); self.say["isabet"] += 1; return self.d[sha][0]
        if bicim(kayit["yol"]) not in GUVENLI_BICIM: self.say["red"] += 1; raise PermissionError("GUVENSIZ_BICIM")
        yol = os.path.join(kok, kayit["yol"])
        ok, neden = dosya_dogrula(yol, sha, kayit.get("boyut"), maks=self.maks_bayt)
        if not ok: self.say["red"] += 1; raise FileNotFoundError(neden)
        b = os.path.getsize(yol)
        while self.d and (len(self.d) >= self.maks_adet or self.bayt + b > self.maks_bayt):
            _, (_, eb) = self.d.popitem(last=False); self.bayt -= eb; self.say["cikarilan"] += 1
        self.say["kacirma"] += 1
        t0 = time.perf_counter(); m = yukleyici(yol); sure = time.perf_counter() - t0
        self.d[sha] = (m, b); self.bayt += b
        self.son_maliyet = dict(sha256=sha, boyut=b, yukleme_ms=round(1000 * sure, 3))
        return m


def json_logreg_yukle(yol):
    """Standart kütüphane hafif model: {"tur":"logreg","w":[...],"b":float} — pickle yok."""
    with open(yol, encoding="utf-8") as f: d = json.load(f)
    w = d.get("w")
    if d.get("tur") != "logreg" or not isinstance(w, list) or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in w + [d.get("b", 0.0)]):
        raise ValueError("MODEL_BICIM")
    return d


def logreg_tahmin(m, x):
    z = m.get("b", 0.0) + sum(w * v for w, v in zip(m["w"], x))
    z = max(-60.0, min(60.0, z)); return 1.0 / (1.0 + math.exp(-z))


def kayit_ekle(yol, olay):
    """Champion/challenger ARAŞTIRMA kaydı: yalnız ekleme (JSONL). Üretim seçimini değiştirmez."""
    d = dict(olay, ts=olay.get("ts", time.time()), terfi="YOK")
    with open(yol, "a", encoding="utf-8") as f: f.write(json.dumps(d, sort_keys=True, ensure_ascii=False) + "\n")
    return d


def geri_donus_plani(kayit_yolu, coin, tf_dk):
    """Kayıtlardaki son champion'dan önceki champion (yoksa None). Yalnız plan; uygulamaz."""
    ch = []
    if os.path.exists(kayit_yolu):
        with open(kayit_yolu, encoding="utf-8") as f:
            for satir in f:
                d = json.loads(satir)
                if d.get("tur") == "champion" and d.get("coin") == coin and d.get("tf_dk") == tf_dk: ch.append(d["sha256"])
    return dict(simdiki=ch[-1] if ch else None, geri_donus=ch[-2] if len(ch) > 1 else None, uygulama="ELLE_ONAY")


def terfi_et(*_a, **_k):
    raise PermissionError("Otomatik üretim terfisi kapalı: G12 yalnız araştırma adayı teslim eder")


def api_ozet(listeler):
    """Sınırlı boyutlu özet; model ağırlığı/yolu içermez (Android'e ağırlık gönderilmez)."""
    out = []
    for L in listeler:
        out.append(dict(coin=L["coin"], tf_dk=L["tf_dk"], durum=L["durum"], challenger=(L["challenger"] or "")[:12] or None,
                        secilebilir=len(L["secilebilir"]), elenen=len(L["elenen"]),
                        neden=sorted({k.split(":")[0] for a in L["elenen"] for k in a["neden"]})[:8], terfi="YOK"))
        if len(out) >= API_MAKS_KAYIT: break
    s = json.dumps(out, separators=(",", ":"))
    while len(s.encode()) > API_MAKS_BAYT and out: out.pop(); s = json.dumps(out, separators=(",", ":"))
    return out
