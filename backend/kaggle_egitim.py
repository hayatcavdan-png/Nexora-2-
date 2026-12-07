"""NEXORA 8 — Kaggle eğitim koşucusu (4 CPU / 30 GiB). Üretim sunucusunda ÇALIŞTIRILMAZ; ağ, emir, üretim DB'si yok.

Ne yapar (coin × profil başına, ör. BTC:HL_001):
  1. Veri: <veri>/<COIN>.(npz|csv|parquet) 1 dk UTC mum (t[s|ms], o, h, l, c, v). Kullanım hakkı: --hak JSON
     (kaynak, belge, onaylayan, tarih, [venue, urun]) → V8_MANIFEST.json `kullanim_hakki`; veri_hakki.manifest_hakki geçmezse
     DATA_BLOCKED. BTC/USD grubu perpetual veriyle eğitilmez. Scalping: yön ön eğitimi ile maliyet doğrulaması ayrı aşamadır.
  2. Kapsam: tarih defterindeki BÜTÜN dış pencereler eğitim/optimizasyondan çıkarılır (veri_kapsami); dış blok yeni holdout
     sayılmaz → en fazla VALIDATION_PENDING. Hiçbir model PAPER_APPROVED yapılmaz.
  3. Eğitim: egitim.egit (12 parametrik aile; Optuna kalıcı SQLite deposu → kesilen çalışma kaldığı denemeden sürer) →
     model_yarisi.profil_yarisi (8 aday + 121 nedensel kart, veri güdümlü aile) → yerel artefakt + taşınabilir JSON paket.
  4. Kontrol noktası: <cikti>/kontrol.sqlite — aynı (iş, kod sürümü, ayar, veri imzası) TAMAM ise tekrar eğitilmez;
     --atla ile önceki başarılı modeller (ör. Dot'un 11 araştırma modeli) korunur ve hiç çalıştırılmaz. Hata kaydı silinmez.
  5. Kaynak: süreç havuzu (en çok 4 işçi), işçi başına RLIMIT_AS (--bellek-gib, varsayılan 7) → 4 × 7 GiB < 30 GiB.

Örnek (Kaggle):
  python kaggle_egitim.py --veri /kaggle/input/nexora-hl --hak /kaggle/input/nexora-hl/hak.json \
     --cikti /kaggle/working/nexora --sadece BTC:HL_001,SOL:HL_001,SOL:HL_005,SOL:HL_030
"""
import argparse, hashlib, json, os, resource, shutil, sqlite3, sys, time, traceback
from concurrent.futures import ProcessPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

KOSUCU_SURUM = "nexora-kaggle-2-icerik-imza"   # 2: reservoir/hak İÇERİK imzası, kontrat şeması, göstergeye özgü ısınma
YENIDEN_EGITIM = ("BTC:HL_001", "SOL:HL_001", "SOL:HL_005", "SOL:HL_030")
SEMA = """CREATE TABLE IF NOT EXISTS is_(anahtar TEXT PRIMARY KEY, is_adi TEXT, durum TEXT, ts REAL, sure_sn REAL, sonuc TEXT, hata TEXT);"""
PAKETLENIR = ("lojistik", "lightgbm", "xgboost", "optuna_lightgbm")
EN_AZ_ORNEK = 100                                  # örtüşmeyen tanı örneği eşiği (DÜŞÜRÜLMEZ)
KONTRAT_AZAMI_BAR = 1000


def kontrat_oku(yol):
    """--dot-contract: GERÇEK JSON dosyası {PROFIL_ID: [ufuk_bar, karar_bar]}. Dosya yok / JSON değil / bilinmeyen profil /
    pozitif tam sayı olmayan değer → ValueError (sessizce boş kontrata düşülmez). Dönüş: (kontrat, dosya sha256)."""
    if not yol or not os.path.isfile(yol): raise ValueError(f"--dot-contract gerçek bir JSON dosyası olmalı: {yol!r}")
    with open(yol, "rb") as fh: ham = fh.read()
    try: k = json.loads(ham.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e: raise ValueError(f"--dot-contract JSON değil: {e}") from None
    if not isinstance(k, dict) or not k: raise ValueError("--dot-contract boş olmayan bir nesne olmalı {PROFIL: [ufuk_bar, karar_bar]}")
    from nexora.v8 import egitim as E
    bilinen = {p.id for p in E.profil_listesi()}; out = {}
    for pid, v in k.items():
        if pid not in bilinen: raise ValueError(f"--dot-contract bilinmeyen profil: {pid}")
        if (not isinstance(v, list) or len(v) != 2 or any(isinstance(x, bool) or not isinstance(x, int) for x in v)
                or not all(1 <= x <= KONTRAT_AZAMI_BAR for x in v)):
            raise ValueError(f"--dot-contract {pid}: [ufuk_bar, karar_bar] 1..{KONTRAT_AZAMI_BAR} tam sayı olmalı, gelen {v!r}")
        out[pid] = [int(v[0]), int(v[1])]
    return out, hashlib.sha256(ham).hexdigest()


def icerik_imzasi(kok, onbellek=None):
    """Bir klasör ağacının İÇERİK imzası: sıralı (göreli yol, boyut, sha256). Aynı yol altında içerik değişirse imza değişir →
    eski kontrol noktası sonucu kullanılmaz. onbellek: JSON dosyası; (yol, boyut, mtime_ns) aynıysa dosya yeniden hash'lenmez."""
    eski = {}
    if onbellek and os.path.exists(onbellek):
        try:
            with open(onbellek, encoding="utf-8") as fh: eski = json.load(fh)
        except ValueError: eski = {}
    yeni, h = {}, hashlib.sha256()
    for kd, dirs, fs in os.walk(kok):
        dirs.sort()
        for f in sorted(fs):
            p = os.path.join(kd, f); g = os.path.relpath(p, kok); st = os.stat(p); iz = [st.st_size, st.st_mtime_ns]
            e = eski.get(g)
            if e and e[:2] == iz: sh = e[2]
            else:
                hh = hashlib.sha256()
                with open(p, "rb") as inp:
                    for blk in iter(lambda: inp.read(1 << 20), b""): hh.update(blk)
                sh = hh.hexdigest()
            yeni[g] = iz + [sh]; h.update(json.dumps([g, st.st_size, sh]).encode())
    if onbellek:
        with open(onbellek, "w", encoding="utf-8") as fh: json.dump(yeni, fh)
    return h.hexdigest(), {g: v[2] for g, v in yeni.items()}


def hak_imzasi(hak):
    """--hak içeriği + belge dosyasının sha256'sı. Hak eklenince / değişince DATA_BLOCKED kontrol noktası yeniden değerlendirilir."""
    h = hashlib.sha256(json.dumps(hak or {}, sort_keys=True, ensure_ascii=False).encode())
    b = (hak or {}).get("belge")
    if b and os.path.isfile(b):
        with open(b, "rb") as fh: h.update(hashlib.sha256(fh.read()).hexdigest().encode())
    return h.hexdigest()


# ------------------------------------------------------------------------------------------------------------ veri
def mum_oku(yol):
    """npz / csv / parquet → [(t_sn, o, h, l, c, v)] sıralı; tekrar, dakikaya hizasız ve bozuk satır elenir."""
    import numpy as np
    if yol.endswith(".npz"):
        z = np.load(yol); t, o, h, l, c, v = (z[k] for k in ("t", "o", "h", "l", "c", "v"))
    else:
        import pandas as pd
        df = pd.read_parquet(yol) if yol.endswith(".parquet") else pd.read_csv(yol)
        ad = {k.lower(): k for k in df.columns}
        al = lambda *s: df[next(ad[x] for x in s if x in ad)].to_numpy()
        t = al("t", "time", "timestamp", "open_time"); o = al("o", "open"); h = al("h", "high"); l = al("l", "low")
        c = al("c", "close"); v = al("v", "volume")
        if not np.issubdtype(t.dtype, np.number): t = pd.to_datetime(t, utc=True).astype("int64") // 10**9
    t = np.asarray(t, np.int64); t = np.where(t > 10**12, t // 1000, t)
    c = np.asarray(c, float); h = np.asarray(h, float); l = np.asarray(l, float)
    ok = (t % 60 == 0) & np.isfinite(c) & (h >= l) & (c > 0)
    sira = np.argsort(t[ok], kind="stable"); T = t[ok][sira]; tek = np.r_[True, T[1:] != T[:-1]]
    sec = lambda a: np.asarray(a, float)[ok][sira][tek]
    return list(zip(T[tek].tolist(), sec(o).tolist(), sec(h).tolist(), sec(l).tolist(), sec(c).tolist(), sec(v).tolist()))


def dis_pencere_disinda(mumlar):
    """Defterdeki bütün dış (test) pencereleri çıkarılır — önceki testlerin bağımsızlığı korunur."""
    from nexora.v8 import veri_kapsami as VK
    dis = VK.dis_pencereler(VK.defter())
    return [m for m in mumlar if not any(a <= m[0] < b for a, b in dis)]


def veri_hazirla(veri, coin, grup, hak, calisma, reservoir=None):
    """Coin dosyasını manifestli npz'ye çevirir ve hak kapısından geçirir. Dönüş: (mumlar, sha256, neden).
    reservoir: Hydromancer Reservoir kökü → eksik dakikalar kanıtla onarılır (bosluk_onarim), dış pencereler ÇIKARILMADAN önce."""
    import numpy as np
    from nexora.v8 import manifest as MAN, veri_hakki as VH
    yol = next((os.path.join(veri, f"{coin}{u}") for u in (".npz", ".parquet", ".csv") if os.path.exists(os.path.join(veri, f"{coin}{u}"))), None)
    if yol is None: return None, None, f"{coin}: veri dosyası yok"
    ham = mum_oku(yol); rapor = None
    if reservoir:
        from nexora.v8 import bosluk_onarim as BO
        fl, dfr, yok = BO.reservoir_oku(reservoir, coin, BO.gunler(BO.eksik_dakikalar([x[0] for x in ham])))
        b, _, rapor = BO.onar(ham, fl, dfr); rapor["bulunamayan"] = yok[:50]
        ham = [(int(r[0]), *r[1:]) for r in b.tolist()]
    m = dis_pencere_disinda(ham)
    if len(m) < 1000: return None, None, f"{coin}: dış pencereler çıkarıldıktan sonra yetersiz mum ({len(m)})"
    d = os.path.join(calisma, "veri", grup, coin); os.makedirs(d, exist_ok=True)
    if rapor:
        with open(os.path.join(d, "bosluk_raporu.json"), "w", encoding="utf-8") as fh: json.dump(rapor, fh, ensure_ascii=False, indent=1)
    a = np.array(m, float); f = f"{coin}.npz"
    np.savez(os.path.join(d, f), t=a[:, 0].astype(np.int64), o=a[:, 1], h=a[:, 2], l=a[:, 3], c=a[:, 4], v=a[:, 5])
    MAN.kaydet(d, f, MAN.Anahtar(grup, hak.get("venue", "hyperliquid"), hak.get("urun", "perp"), coin, "dot-arsiv", "v8", 60, 0, 60),
               len(m), int(a[0, 0]), int(a[-1, 0]), ustune_yaz=True)
    if hak.get("belge") and os.path.exists(hak["belge"]):
        hedef = os.path.join(d, os.path.basename(hak["belge"])); shutil.copy(hak["belge"], hedef)
        mm = MAN.oku(d); mm["kullanim_hakki"] = dict(kaynak=hak.get("kaynak"), belge=os.path.basename(hedef),
                                                     belge_sha256=MAN.sha256_dosya(hedef), onaylayan=hak.get("onaylayan"),
                                                     tarih=hak.get("tarih"), amac="egitim")
        with open(os.path.join(d, MAN.MANIFEST_AD), "w", encoding="utf-8") as fh: json.dump(mm, fh, ensure_ascii=False, indent=1)
    izin, neden = VH.manifest_hakki(d, grup)
    if not izin: return None, None, f"DATA_BLOCKED — {neden}"
    return m, MAN.sha256_dosya(os.path.join(d, f)), None


# ------------------------------------------------------------------------------------------------------------ tek iş
def is_calistir(is_adi, ayar):
    resource.setrlimit(resource.RLIMIT_AS, (ayar["bellek_gib"] << 30, ayar["bellek_gib"] << 30))
    from nexora.v8 import egitim as E, model_yarisi as Y
    coin, pid = is_adi.split(":"); bas = time.time()
    prof = next(p for p in E.profil_listesi() if p.id == pid)
    m, sha, neden = veri_hazirla(ayar["veri"], coin, prof.grup, ayar["hak"], ayar["cikti"], ayar.get("reservoir"))
    br = os.path.join(ayar["cikti"], "veri", prof.grup, coin, "bosluk_raporu.json")
    bosluk = json.load(open(br, encoding="utf-8")) if ayar.get("reservoir") and os.path.exists(br) else None
    maliyet = maliyet_bagla(ayar["cikti"], coin, os.path.join(ayar["cikti"], "veri", prof.grup, coin)) \
        if prof.grup == "scalping" and m is not None else None
    if m is None: return dict(is_adi=is_adi, durum="DATA_BLOCKED", neden=neden)
    contract = ayar.get("contract", {}).get(pid)
    if contract:
        prof.ufuk_bar,prof.karar_bar=contract
        prof._dot_strict=True
        from nexora.v8 import isinma as IS
        # Ortak ısınma TABANDIR (147 bar). Eski: arama uzayının üst sınırıyla 400 bar → 240 dk'da parça başına 66,7 gün
        # atılıyordu. Göstergeye özgü ısınma seçim sonrası egitim.egit / model_yarisi tarafında uygulanır; 100 örnek eşiği değişmez.
        prof._dot_warmup=IS.ISINMA_TABAN
    if prof.mum_dk == 1 and ayar.get("bir_dk_son"): m = m[-ayar["bir_dk_son"]:]
    depo = "sqlite:///" + os.path.join(ayar["cikti"], "optuna.sqlite")
    if contract:
        import numpy as np
        bb=E.utc_birlestir(m,prof.mum_dk); t=bb[:,0].astype(np.int64)
        if len(t)<400:return dict(is_adi=is_adi,durum="DATA_BLOCKED",neden="400 tam bar yok")
        aa=dict(t=t,c=bb[:,4]); y0,_,k0,e0=E.etiketle(aa,prof)
        gd,vd=E.bolumle(k0,e0); good=E.koruma(aa,prof,prof._dot_warmup)&(y0!=0)
        clean=int((vd&good).sum())
        # Count strictly nonoverlapping observed diagnostic decisions; no sample or threshold inflation.
        ix=np.flatnonzero(vd&good); last=-1; indep=0
        for i in ix:
            if k0[i]>=last:indep+=1;last=e0[i]
        if indep<EN_AZ_ORNEK:return dict(is_adi=is_adi,durum="DATA_BLOCKED",neden=f"tanı için {indep} örtüşmeyen örnek; eşik {EN_AZ_ORNEK}",diagnostic_n=clean,diagnostic_nonoverlap=indep)
    a = E.egit(m, prof, butce=ayar["butce"], optuna_depo=depo, calisma=f"{coin}:{pid}:{sha[:12]}",
               kapsam=ayar.get("parametre_kapsami", "temel"))
    if a.get("durum") != "RESEARCH": return dict(is_adi=is_adi, durum=a.get("durum","TRAINING_FAILED"), neden=a.get("neden") or a.get("durum"))
    secim = [(x["kod"], x["p"]) for x in a["secim"]]
    k = os.path.join(ayar["cikti"], "modeller", coin, pid, a["model_hash"])
    y = Y.profil_yarisi(m, prof, secim, klasor=k, butce=ayar["butce"], havuz=ayar["havuz"])
    if y.get("durum") == "DATA_BLOCKED": return dict(is_adi=is_adi,durum="DATA_BLOCKED",neden=y.get("neden"))
    if contract and y.get("artefakt") and not y["artefakt"]["yeniden_yukleme"]["tamam"]:
        raise ValueError("Gerçek artefakt yeniden yükleme eşitliği geçmedi")
    dn = (y.get("veri") or {}).get("dis_ortusmeyen")
    if contract and dn is not None and dn < EN_AZ_ORNEK:          # seçilen göstergelerin gerçek ısınmasından sonra yeniden sayılır
        return dict(is_adi=is_adi, durum="DATA_BLOCKED", neden=f"seçim sonrası tanı bloğunda {dn} örtüşmeyen örnek; eşik {EN_AZ_ORNEK}",
                    diagnostic_nonoverlap=dn, isinma=y.get("isinma"))
    model_var = y.get("politika") == "model"
    out = dict(is_adi=is_adi, coin=coin, profil=pid, grup=prof.grup, veri_sha256=sha, egitim_hash=a["model_hash"],
               secim=a["secim"], kombinasyon=a.get("kombinasyon"), dis_egitim=a.get("dis"),
               parametre_kapsami=a.get("parametre_kapsami"), arama=a.get("arama"),
               contract=dict(mum_dk=prof.mum_dk,ufuk_dk=prof.mum_dk*prof.ufuk_bar,karar_dk=prof.mum_dk*prof.karar_bar), bosluk=bosluk,
               maliyet=maliyet,
               yaris={kk: y.get(kk) for kk in ("adaylar", "secilen", "politika", "politika_neden", "rapor_modeli", "dis", "artefakt",
                                                "isinma", "veri", "havuz")},
               sure_sn=round(time.time() - bas, 1), durum="VALIDATION_PENDING" if model_var else "REJECTED",
               neden="dış blok yeni bağımsız test değil; PAPER_APPROVED yok" if model_var else y.get("politika_neden"))
    if y.get("rapor_modeli") in PAKETLENIR and not ayar["havuz"]:
        out["paket"] = paket_yaz(m, prof, secim, y["rapor_modeli"], ayar, k)
    elif y.get("rapor_modeli"):
        out["paket"] = dict(durum="yerel artefakt", neden="havuz aile özellikli model taşınabilir pakette henüz yok; yerel artefakt kullanılır")
    return out


def paket_yaz(m, prof, secim, ad, ayar, klasor):
    """Rapor modelini yarıştaki geliştirme satırlarıyla yeniden kurup taşınabilir pakete yazar (Android / hafif motor)."""
    import numpy as np
    from nexora.v8 import egitim as E, isinma as IS, model_paketi as PK, model_yarisi as Y
    b = E.utc_birlestir(m, prof.mum_dk)
    A = dict(t=b[:, 0].astype(np.int64), o=b[:, 1], h=b[:, 2], l=b[:, 3], c=b[:, 4], v=b[:, 5])
    yv, _, karar, etiket = E.etiketle(A, prof); gm, _ = E.bolumle(karar, etiket, 0.2)
    gel = np.flatnonzero(gm & (yv != 0)); gel = gel[gel >= IS.profil_isinma(secim, prof.mum_dk)["bar"]]
    X = E._X(A, secim); model = Y._olustur(ad, ayar["butce"]).fit(X[gel], (yv[gel] > 0).astype(float))
    p = PK.paketle(model, prof.id, prof.mum_dk, secim, ufuk_dk=prof.ufuk_bar * prof.mum_dk,
                   egitim=dict(kosucu=KOSUCU_SURUM, model=ad, gelistirme=int(len(gel)), durum_tavani="VALIDATION_PENDING"))
    yol = os.path.join(klasor, f"{prof.id}.nexora-model.json"); h = PK.yaz(p, yol)
    return dict(dosya=os.path.relpath(yol, ayar["cikti"]), sha256=h, govde_sha256=p["sha256"])


# ------------------------------------------------------------------------------------------------------------ ana
def kod_surumu():
    """Koşuda gerçekten çalışan bileşen sürümleri. Onarım / maliyet / aile sürümü de girer: sonuç 3'te bunlar yoktu ve eski kodla
    koşulduğu ancak dosya listesinden anlaşılabildi."""
    from nexora.v8 import (aile as A, bosluk_onarim as BO, egitim as E, havuz_ozellik as H, maliyet_kaniti as MK,
                           model_paketi as P, model_yarisi as Y)
    return "|".join([KOSUCU_SURUM, E.EGITIM_SURUM, Y.YARIS_SURUM, H.HAVUZ_SURUM, P.PAKET_SURUM, BO.ONARIM_SURUM, MK.MALIYET_SURUM,
                     A.YONTEM])


KOD_SURUMU_AD = "KOD_SURUMU.json"                  # kaggle/paketle.sh yazar: commit + kod_imzasi


def _kod_dosyalari(kok):
    """İmzaya giren kaynaklar (kök = backend/ ile kaggle/'ın üst klasörü): v8 modülleri, koşucu, research_runner yaması."""
    import glob
    d = sorted(glob.glob(os.path.join(kok, "backend", "nexora", "v8", "*.py")))
    d += [os.path.join(kok, "backend", "kaggle_egitim.py"), os.path.join(kok, "kaggle", "research_runner_yamasi.py")]
    return [x for x in d if os.path.isfile(x)]


def kod_imzasi(kok=None):
    """İçerik imzası (yol + bayt). Paket ile çalışan kopya aynı mı: eski / karışık kod koşusunu yakalar."""
    kok = kok or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    h = hashlib.sha256()
    for f in _kod_dosyalari(kok):
        h.update(os.path.relpath(f, kok).replace(os.sep, "/").encode()); h.update(b"\0")
        with open(f, "rb") as fh: h.update(fh.read())
        h.update(b"\0")
    return h.hexdigest()


def surum_denetimi(kok=None):
    """Notebook ön denetimi. Dönüş: (ok, rapor). ok = gerekli modüller içe aktarılıyor VE (paket bilgisi varsa) imza tutuyor."""
    kok = kok or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    rapor = dict(kod_imzasi=kod_imzasi(kok), sorunlar=[])
    try: rapor["kod_surumu"] = kod_surumu()
    except ImportError as e: rapor["sorunlar"].append(f"modül eksik: {e}")
    yol = os.path.join(kok, KOD_SURUMU_AD)
    if os.path.isfile(yol):
        with open(yol, encoding="utf-8") as fh: paket = json.load(fh)
        rapor["paket"] = paket
        if paket.get("kod_imzasi") != rapor["kod_imzasi"]: rapor["sorunlar"].append("kod imzası paketle tutmuyor (eski ya da değiştirilmiş kod)")
        if rapor.get("kod_surumu") and paket.get("kod_surumu") != rapor["kod_surumu"]: rapor["sorunlar"].append("kod sürümü paketle tutmuyor")
    else:
        rapor["paket"] = None; rapor["uyari"] = f"{KOD_SURUMU_AD} yok: kod kaggle/paketle.sh ile paketlenmemiş, commit bilinmiyor"
    return not rapor["sorunlar"], rapor


def veri_imzasi(veri):
    h = hashlib.sha256()
    for f in sorted(os.listdir(veri)):
        p = os.path.join(veri, f)
        if os.path.isfile(p):
            h.update(f.encode());
            with open(p,"rb") as inp:
                for block in iter(lambda:inp.read(1<<20),b""): h.update(block)
    return h.hexdigest()


def anahtar(is_adi, ayar, kod_surum):
    g = {k: ayar[k] for k in ("butce", "havuz", "bir_dk_son", "veri_imza")}
    if ayar.get("parametre_kapsami", "temel") != "temel": g["parametre_kapsami"] = ayar["parametre_kapsami"]
    g["contract"]=ayar.get("contract",{}); g["hak"] = ayar.get("hak_imza")
    if ayar.get("reservoir"):
        from nexora.v8 import bosluk_onarim as BO
        g["reservoir"] = [ayar.get("reservoir_imza"), BO.ONARIM_SURUM]     # yol DEĞİL içerik (master komut §13, §20-2)
    return hashlib.sha256(json.dumps([is_adi, kod_surum, g], sort_keys=True).encode()).hexdigest()


def maliyet_gunleri(n, defter_bas="2025-12-15", arsiv_bit="2026-11-18"):
    """Defter kapsamındaki GELİŞTİRME günlerinden eşit aralıklı n gün (dış pencereler kullanılmaz)."""
    import datetime as dt
    import numpy as np
    from nexora.v8 import veri_kapsami as VK
    gun = []
    for bas, bit, _ in VK.kapsam()["kullanilabilir"]:
        d = max(dt.date.fromisoformat(bas), dt.date.fromisoformat(defter_bas)); son = min(dt.date.fromisoformat(bit), dt.date.fromisoformat(arsiv_bit))
        while d < son: gun.append(d.isoformat()); d += dt.timedelta(days=1)
    if len(gun) <= n: return gun
    return [gun[int(i)] for i in np.linspace(0, len(gun) - 1, n).round().astype(int)]


def maliyet_olc(veri, reservoir, cikti, n_gun):
    """Her coin için defterden spread + kayma ölçümü → <cikti>/maliyet/<COIN>/ (bbo.json, kayma.json, ozet.json)."""
    from nexora.v8 import maliyet_kaniti as MK
    gunler = maliyet_gunleri(n_gun); out = {}
    for f in sorted(os.listdir(veri)):
        coin, uz = os.path.splitext(f)
        if uz not in (".npz", ".csv", ".parquet"): continue
        olc, saat, yok = MK.reservoir_defter(reservoir, coin, gunler)
        oz = MK.ozetle(olc, saat); d = os.path.join(cikti, "maliyet", coin)
        if not oz["gecerli"]: out[coin] = dict(durum="OLCULEMEDI", bulunamayan=yok[:20]); continue
        MK.kanit_yaz(d, oz, coin, gunler)
        out[coin] = dict(durum="OLCULDU", gun=len(gunler) - len(yok), goruntu=oz["gecerli"], spread_bp=oz["spread_bp"],
                         karsilastirma=MK.varsayim_karsilastir(oz, coin), bulunamayan=yok[:20], fonlama="OLCULMEDI (kaynakta yok)")
        with open(os.path.join(d, "ozet.json"), "w", encoding="utf-8") as fh: json.dump(out[coin], fh, ensure_ascii=False, indent=1)
    with open(os.path.join(cikti, "maliyet_ozeti.json"), "w", encoding="utf-8") as fh: json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps({k: (v["durum"], (v.get("karsilastirma") or {}).get("muhafazakar")) for k, v in out.items()}, ensure_ascii=False))
    return 0


def maliyet_bagla(cikti, coin, d):
    """Ölçülmüş kanıt varsa scalping veri klasörüne (manifest) bağlar; scalping aşamalarını döndürür."""
    import shutil as _sh
    from nexora.v8 import maliyet_kaniti as MK, veri_hakki as VH
    k = os.path.join(cikti, "maliyet", coin)
    if os.path.exists(os.path.join(k, "bbo.json")):
        for ad in ("bbo.json", "kayma.json"): _sh.copy(os.path.join(k, ad), os.path.join(d, ad))
        from nexora.v8 import manifest as MAN
        m = MAN.oku(d); mk = dict(m.get("maliyet_kaniti") or {})
        for ad in ("bbo", "kayma"): mk[ad] = dict(dosya=f"{ad}.json", sha256=MAN.sha256_dosya(os.path.join(d, f"{ad}.json")))
        mk["fonlama_neden"] = "Reservoir fonlama oranı geçmişi içermiyor; ölçülmedi (PAPER kapısı kapalı kalır)"; m["maliyet_kaniti"] = mk
        with open(os.path.join(d, MAN.MANIFEST_AD), "w", encoding="utf-8") as fh: json.dump(m, fh, ensure_ascii=False, indent=1)
    a = VH.scalping_asamalari(d)
    oz = os.path.join(k, "ozet.json")
    return dict(on_egitim=list(a["on_egitim"]), maliyet=list(a["maliyet"]),
                olcum=json.load(open(oz, encoding="utf-8")) if os.path.exists(oz) else None)


def bosluk_gunleri(veri, cikti):
    """Her coin dosyasında dış pencereler DIŞINDA kalan eksik dakikaların günleri → indirilecek Reservoir dosyaları (JSON)."""
    from nexora.v8 import bosluk_onarim as BO, veri_kapsami as VK
    dis = VK.dis_pencereler(VK.defter()); out = {}
    for f in sorted(os.listdir(veri)):
        coin, uz = os.path.splitext(f)
        if uz not in (".npz", ".csv", ".parquet"): continue
        eks = [x for x in BO.eksik_dakikalar([m[0] for m in mum_oku(os.path.join(veri, f))]).tolist() if not any(a <= x < b for a, b in dis)]
        g = BO.gunler(eks)
        out[coin] = dict(eksik_dk=len(eks), gun=g, dosya=sorted({BO.FILLS_DESEN.format(dex="hyperliquid", gun=x) for x in g} |
                                                               {BO.DEFTER_DESEN.format(gun=x) for x in g}))
    with open(os.path.join(cikti, "bosluk_gunleri.json"), "w", encoding="utf-8") as fh: json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps({k: dict(eksik_dk=v["eksik_dk"], gun=len(v["gun"])) for k, v in out.items()}, ensure_ascii=False))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--veri", required=True); ap.add_argument("--cikti", required=True)
    ap.add_argument("--hak", help="kullanım hakkı JSON: kaynak, belge, onaylayan, tarih (yoksa DATA_BLOCKED)")
    ap.add_argument("--sadece", help="COIN:PROFIL,… (varsayılan: yeniden eğitilecek 4 model)", default=",".join(YENIDEN_EGITIM))
    ap.add_argument("--atla", help="korunacak başarılı işler: COIN:PROFIL,… ya da JSON liste dosyası")
    ap.add_argument("--butce", type=int, default=24); ap.add_argument("--isci", type=int, default=4)
    ap.add_argument("--bellek-gib", type=int, default=7)
    ap.add_argument("--havuzsuz", action="store_true", help="121 kart aile özelliklerini kapat (taşınabilir paket üretilir)")
    ap.add_argument("--bir-dk-son", type=int, default=0, help="1 dk profillerde son N mum (0 = hepsi)")
    ap.add_argument("--dot-contract",help="Versioned exact research horizon and cadence in bars")
    ap.add_argument("--parametre-kapsami", choices=("temel", "genis"), default="temel",
                    help="genis: 12 temel aileye ek 29 parametrik gösterge, aşamalı (varsayılan tarama → en iyi 6'ya bütçe) — ayrı hipotez")
    ap.add_argument("--reservoir", help="Hydromancer Reservoir kökü (fills_perp/, orderbooks_perps/) → eksik dakika onarımı")
    ap.add_argument("--bosluk-gunleri", action="store_true", help="yalnız onarım için indirilecek gün dosyalarını listele ve çık")
    ap.add_argument("--maliyet-kaniti", action="store_true", help="--reservoir defterinden spread + kayma ölç ve çık (fonlama yok)")
    ap.add_argument("--maliyet-gun", type=int, default=14, help="maliyet ölçümü için geliştirme günü sayısı (eşit aralıklı)")
    ap.add_argument("--surum", action="store_true", help="kod sürümü + içerik imzası denetimi (JSON) ve çık; tutmazsa çıkış kodu 2")
    if argv is None: argv = sys.argv[1:]
    if "--surum" in argv:                          # --veri/--cikti gerekmeden
        ok, rapor = surum_denetimi(); print(json.dumps(rapor, ensure_ascii=False, indent=1)); return 0 if ok else 2
    a = ap.parse_args(argv); os.makedirs(a.cikti, exist_ok=True)
    if a.bosluk_gunleri: return bosluk_gunleri(a.veri, a.cikti)
    if a.maliyet_kaniti:
        if not a.reservoir: ap.error("--maliyet-kaniti için --reservoir gerekli")
        return maliyet_olc(a.veri, a.reservoir, a.cikti, a.maliyet_gun)
    hak = {}
    if a.hak:
        with open(a.hak, encoding="utf-8") as fh: hak = json.load(fh)
        if hak.get("belge") and not os.path.isabs(hak["belge"]): hak["belge"] = os.path.join(os.path.dirname(os.path.abspath(a.hak)), hak["belge"])
    ayar = dict(veri=a.veri, cikti=a.cikti, hak=hak, butce=a.butce, bellek_gib=a.bellek_gib, havuz=not a.havuzsuz,
                bir_dk_son=a.bir_dk_son, veri_imza=veri_imzasi(a.veri), reservoir=a.reservoir, parametre_kapsami=a.parametre_kapsami)
    ayar["hak_imza"] = hak_imzasi(hak)
    if a.reservoir:
        ayar["reservoir_imza"], rdos = icerik_imzasi(a.reservoir, os.path.join(a.cikti, "reservoir_imza_onbellek.json"))
        with open(os.path.join(a.cikti, "reservoir_sha256.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(imza=ayar["reservoir_imza"], dosya=rdos), fh, ensure_ascii=False, indent=1)
    if a.dot_contract:
        try: ayar["contract"], ayar["contract_sha256"] = kontrat_oku(a.dot_contract)
        except ValueError as e: ap.error(str(e))
    atla = set()
    if a.atla:
        if os.path.exists(a.atla):
            with open(a.atla, encoding="utf-8") as fh: atla = set(json.load(fh))
        else: atla = {x.strip() for x in a.atla.split(",") if x.strip()}
    isler = [x.strip() for x in a.sadece.split(",") if x.strip() and x.strip() not in atla]
    db = sqlite3.connect(os.path.join(a.cikti, "kontrol.sqlite")); db.executescript(SEMA); ks = kod_surumu(); yap = []
    for i in isler:
        r = db.execute("SELECT durum FROM is_ WHERE anahtar=?", (anahtar(i, ayar, ks),)).fetchone()
        if r and r[0] != "HATA": print(f"ATLANDI (kontrol noktası: {r[0]}): {i}", flush=True); continue
        yap.append(i)
    print(json.dumps(dict(surum=ks, kod_imzasi=kod_imzasi(), korunan=sorted(atla), calisacak=yap, contract_sha256=ayar.get("contract_sha256"),
                          reservoir_imza=ayar.get("reservoir_imza"), hak_imza=ayar["hak_imza"]), ensure_ascii=False), flush=True)
    if yap:                                       # Optuna şemasını işçilerden önce bir kez kur (paralel alembic yarışı → IntegrityError)
        try:
            from nexora.v8 import egitim as E
            E.optuna_deposu("sqlite:///" + os.path.join(a.cikti, "optuna.sqlite"))
        except ImportError:
            pass
    with ProcessPoolExecutor(max_workers=max(1, min(a.isci, 4))) as ex:
        fut = {ex.submit(is_calistir, i, ayar): i for i in yap}
        for f in as_completed(fut):
            i = fut[f]
            try: s = f.result(); durum, hata = s["durum"], None
            except Exception as e: s, durum, hata = None, "HATA", f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}"
            with db:
                db.execute("INSERT OR REPLACE INTO is_ VALUES(?,?,?,?,?,?,?)", (anahtar(i, ayar, ks), i, durum, time.time(),
                           (s or {}).get("sure_sn"), json.dumps(s, ensure_ascii=False, default=str) if s else None, hata))
            print(f"{i}: {durum} {(s or {}).get('neden') or hata or ''}"[:400], flush=True)
    ozet = [dict(is_adi=r[0], durum=r[1], sure_sn=r[2]) for r in db.execute("SELECT is_adi, durum, sure_sn FROM is_ ORDER BY is_adi")]
    with open(os.path.join(a.cikti, "ozet.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(surum=ks, kod_imzasi=kod_imzasi(), korunan=sorted(atla), isler=ozet, contract_sha256=ayar.get("contract_sha256"),
                       reservoir_imza=ayar.get("reservoir_imza"), hak_imza=ayar["hak_imza"],
                       kural="PAPER_APPROVED yok: bağımsız dış test yapılmadı"), fh,
                  ensure_ascii=False, indent=1)
    return 0 if all(x["durum"] != "HATA" for x in ozet) else 1


if __name__ == "__main__":
    sys.exit(main())
