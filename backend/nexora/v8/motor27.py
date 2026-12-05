"""27 bağımsız AI motoru (HL-01…HL-240, BTC-01…BTC-240, SC-01…SC-240): kayıt, durum tablosu, motor durum dosyaları ve grup
başına AYRI karar motorları.

Her motorun kendi: eğitim veri seti, gösterge seçimi, gösterge parametreleri, strateji kombinasyonu, tahmin modeli, kalibrasyon,
rejim analizi, risk profili, performans kartı, öğrenme geçmişi, şampiyon–aday kaydı, model artefaktı ve gölge altyapısı vardır
(`motor_durumu`). Kaynak: Master AI çıktısı (ajan.db kontrol noktaları) + veri hakkı kapısı + profil kaydı.

Durumlar (yalnız kanıtla yükselir):
  DATA_BLOCKED       gerçek, kullanım hakkı doğrulanmış veri yok (FIXTURE çalıştırması bunu DEĞİŞTİRMEZ)
  TRAINING_FAILED    veri var ama eğitim / yarış başarısız (kütüphane, hata, yetersiz satır)
  REJECTED           eğitim tamam; hiçbir aday iç katlarda taban + maliyet sonrası kabul ölçütünü geçmedi → işlemsiz politika
  TRAINED            yalnız iç doğrulama (dış blok yok)
  VALIDATION_PENDING eğitildi; dış blok yeni bağımsız test DEĞİL (önceki dış dönemler yeniden kullanılmaz) → yeni pencere bekleniyor
  SHADOW_READY       yeni bağımsız testte kabul + ≥10 bağımsız aile + LAB=GÖLGE sözleşmesi
  PAPER_APPROVED     SHADOW_READY + olgun gölge kanıtı kabul + manuel onay kaydı (sampiyon.v8_onay). Otomatik verilmez.

Karar motorları (HL / BTC / Scalping ayrı nesneler) yalnız PAPER_APPROVED profillerle maliyet sonrası beklenen değer (LONG vs
SHORT) hesaplar ve portföy risk kapısından sanal kontrol ister; emir AÇMAZ. Mevcut HL kopyalama ve BTC motorları değiştirilmez.
"""
import json, os, sqlite3

from nexora.v8 import egitim as E
from nexora.v8 import isinma as IS
from nexora.v8 import profiller as PR
from nexora.v8 import risk as R
from nexora.v8 import scalp_urun as SU
from nexora.v8 import veri_hakki as VH

MOTOR_SURUM = "v8-motor27-1"
DURUMLAR27 = ("DATA_BLOCKED", "TRAINING_FAILED", "REJECTED", "TRAINED", "VALIDATION_PENDING", "SHADOW_READY", "PAPER_APPROVED")
BILESENLER = ("veri_seti", "gosterge_secimi", "gosterge_parametreleri", "strateji_kombinasyonu", "tahmin_modeli", "kalibrasyon",
              "rejim_analizi", "risk_profili", "performans_karti", "ogrenme_gecmisi", "sampiyon_aday", "model_artefakti",
              "golge_altyapisi")


def motor_adi(pid):
    """HL_015 → HL-15, SC_001 → SC-01, BTC_240 → BTC-240."""
    g, b = pid.split("_"); return f"{g}-{int(b):02d}"


def _ajan_sonuclari(klasor):
    """{profil: {adim: sonuc}} (yalnız tamamlanan adımlar)."""
    out = {}
    yol = os.path.join(klasor or "", "ajan.db")
    if not klasor or not os.path.exists(yol): return out
    db = sqlite3.connect(f"file:{yol}?mode=ro", uri=True)
    try:
        for is_, adim, durum, sonuc, hata, ts in db.execute("SELECT is_, adim, durum, sonuc, hata, ts FROM ajan_adim"):
            if not is_.startswith("uzman:"): continue
            out.setdefault(is_.split(":", 1)[1], {}).setdefault("_ts", {})[adim] = ts
            if durum == "hata":                                   # başarısız adım gizlenmez → TRAINING_FAILED
                out.setdefault(is_.split(":", 1)[1], {})[adim] = dict(durum="HATA", _hata=(hata or "")[:200]); continue
            if durum != "tamam": continue
            try: out.setdefault(is_.split(":", 1)[1], {})[adim] = json.loads(sonuc or "null")
            except ValueError: pass
    finally:
        db.close()
    return out


def _onay_var(klasor, pid, mh):
    yol = os.path.join(klasor or "", "sampiyon.db")
    if not (klasor and mh and os.path.exists(yol)): return False
    db = sqlite3.connect(f"file:{yol}?mode=ro", uri=True)
    try: return bool(db.execute("SELECT 1 FROM v8_onay WHERE profil=? AND model_hash=?", (pid, mh)).fetchone())
    except sqlite3.Error: return False
    finally: db.close()


def durum_belirle(veri, egitim, yaris, golge_kanit=None, onay=False, aile_esik=E.EN_AZ_AILE, sozlesme_esit=True, maliyet_kaniti=True):
    """Saf işlev: (durum, engel). FIXTURE verisi gerçek durumu yükseltmez."""
    veri = veri or {}
    if veri.get("durum") in (None, "DATA_BLOCKED", "FIXTURE"):
        return "DATA_BLOCKED", veri.get("kaynak") if veri.get("durum") == "DATA_BLOCKED" else "gerçek, kullanım hakkı doğrulanmış veri yok"
    eg = egitim or {}
    for ad, x in (("eğitim", eg), ("model yarışı", yaris or {})):
        if x.get("_hata"): return "TRAINING_FAILED", f"{ad} adımı hata: {x['_hata']}"
    if eg.get("durum") == "DATA_BLOCKED": return "DATA_BLOCKED", eg.get("neden")
    if eg.get("durum") != "RESEARCH": return "TRAINING_FAILED", eg.get("neden") or eg.get("durum") or "eğitim adımı tamamlanmadı"
    y = yaris or {}
    if y.get("durum") in (None, "ATLANDI"): return "TRAINED", "model yarışı çalıştırılmadı"
    if y.get("durum") != "TRAINED": return "TRAINING_FAILED", y.get("neden") or y.get("durum")
    if y.get("artefakt") and not y["artefakt"]["yeniden_yukleme"]["tamam"]: return "TRAINING_FAILED", "artefakt yeniden yükleme tahmini tutmadı"
    if y.get("politika") != "model": return "REJECTED", y.get("politika_neden")
    d = y.get("dis") or {}
    if not d: return "TRAINED", "dış blok değerlendirmesi yok"
    if not d.get("yeni_holdout"): return "VALIDATION_PENDING", "dış blok yeni bağımsız test değil; yeni tarih penceresi gerekli"
    if (d.get("net_alt") or 0) <= 0: return "REJECTED", "yeni bağımsız testte maliyet sonrası alt sınır ≤ 0"
    if len(eg.get("aileler") or []) < aile_esik: return "VALIDATION_PENDING", f"bağımsız aile < {aile_esik}"
    if not sozlesme_esit: return "VALIDATION_PENDING", "LAB ≠ GÖLGE sözleşmesi"
    if not (golge_kanit or {}).get("kabul"): return "SHADOW_READY", "olgun gölge kanıtı yok"
    if not maliyet_kaniti: return "SHADOW_READY", "fonlama / BBO / kayma kanıtı eksik → PAPER onayı yok"
    if not onay: return "SHADOW_READY", "manuel onay kaydı yok"
    return "PAPER_APPROVED", None


def _ufuk_tutma(p, prof):
    if p["grup"] == "scalping":
        sp = SU.PROFILLER[p["id"]]; return sp.tahmin_ufku_dk, sp.karar_sikligi_dk, sp.azami_pozisyon_dk
    return (p.get("tahmin_ufku_dk") or prof.ufuk_bar * prof.mum_dk, p.get("karar_sikligi_dk") or prof.mum_dk,
            p.get("vade_dk") or prof.ufuk_bar * prof.mum_dk)


def _risk_profili(grup):
    if grup == "scalping":
        r = SU.RISK; return dict(islem_risk_pct=r.islem_risk_pct, gunluk_zarar_pct=r.gunluk_zarar_pct, maks_acik=r.maks_acik,
                                 kaldirac=r.kaldirac, martingale=False, yz_limit_artiramaz=True)
    s = R.Sinir(); return dict(islem_pct=s.islem_pct, grup_pct=s.grup_pct, toplam_pct=s.toplam_pct, kume_pct=s.kume_pct,
                               kaldirac=1.0, martingale=False, yz_limit_artiramaz=True)


def motorlar(klasor=None, karne=None):
    """27 motorun durum satırları + bağımsız bileşenleri."""
    kayit = {p["id"]: p for p in PR.profiller(karne if karne is not None else {})}
    profs = {p.id: p for p in E.profil_listesi()}
    sonuc = _ajan_sonuclari(klasor); out = []
    for pid, prof in profs.items():
        p = kayit[pid]; s = sonuc.get(pid, {})
        veri, eg, yr = s.get("veri"), s.get("egitim") or {}, s.get("model_yarisi") or {}
        fixture = (veri or {}).get("durum") == "FIXTURE"
        mh = eg.get("model_hash")
        durum, engel = durum_belirle(veri, eg, yr, golge_kanit=None, onay=_onay_var(klasor, pid, mh),
                                     sozlesme_esit=p["urun"]["esit"],
                                     maliyet_kaniti=(prof.grup != "scalping") or bool((veri or {}).get("maliyet_kaniti")))
        if durum == "DATA_BLOCKED": engel = f"{engel or ''}{' · ' if engel else ''}{VH.grup_engeli(prof.grup)}"
        ufuk, karar, tutma = _ufuk_tutma(p, prof)
        secim = [(x["kod"], x["p"]) for x in eg.get("secim") or []] or [(k, E.VARSAYILAN[k]) for k, *_ in E.OZELLIKLER]
        isn = IS.profil_isinma(secim, prof.mum_dk)
        d = yr.get("dis") or {}; sec = yr.get("secilen") or yr.get("rapor_modeli")
        kanit = dict(fixture=fixture, kaynak="FIXTURE (sentetik; performans kanıtı DEĞİL)" if fixture else None)
        satir = dict(
            motor=motor_adi(pid), profil=pid, grup=prof.grup, mum_dk=prof.mum_dk, tahmin_ufku_dk=ufuk, karar_sikligi_dk=karar,
            azami_tutma_dk=tutma, hizalama=p["hizalama"], durum=durum, engel=engel,
            veri_kaynagi=(veri or {}).get("kaynak") or "yok", egitim_ornek=(yr.get("veri") or {}).get("gelistirme"),
            bagimsiz_test_ornek=0, dis_blok_ornek=d.get("n"),
            gostergeler=[k for k, _ in secim] if eg.get("secim") else [], parametreler=[dict(kod=k, p=v) for k, v in secim] if eg.get("secim") else [],
            model=sec, politika=yr.get("politika"), artefakt=yr.get("artefakt"),
            tahmin=dict(logloss=d.get("logloss"), isabet=d.get("isabet"), ece=d.get("ece")) if d else None,
            net_beklenti=dict(ort=d.get("net_ort"), alt=d.get("net_alt"), ust=d.get("net_ust"), birim="% / karar (maliyet sonrası)") if d else None,
            risk=dict(azami_dusus=d.get("azami_dusus"), **_risk_profili(prof.grup)), golge="yok (durum SHADOW_READY değil)",
            isinma=isn, kanit=kanit, model_hash=mh, son_egitim_ts=(s.get("_ts") or {}).get("egitim"),
            yarisma={k: {kk: v.get(kk) for kk in ("durum", "logloss", "net_ort", "net_alt", "p_holm", "secim_engeli", "neden")}
                     for k, v in (yr.get("adaylar") or {}).items()})
        satir["bilesenler"] = motor_durumu(satir, p, eg, yr)
        out.append(satir)
    return out


def motor_durumu(satir, p, eg, yr):
    """Bir motorun 13 bağımsız bileşeni (her biri yalnız bu profile ait)."""
    return dict(
        veri_seti=dict(kaynak=satir["veri_kaynagi"], bar=(yr.get("veri") or {}).get("bar"), gelistirme=satir["egitim_ornek"],
                       dis=satir["dis_blok_ornek"], fixture=satir["kanit"]["fixture"]),
        gosterge_secimi=satir["gostergeler"], gosterge_parametreleri=satir["parametreler"],
        strateji_kombinasyonu=eg.get("kombinasyon"), tahmin_modeli=dict(secilen=yr.get("secilen"), rapor=yr.get("rapor_modeli")),
        kalibrasyon=eg.get("kalibrasyon"), rejim_analizi=dict(yontem="gerçekleşmiş volatilite medyan eşiği (yalnız eğitim)",
                                                              aday=(yr.get("adaylar") or {}).get("rejim_uyarlamali")),
        risk_profili=satir["risk"], performans_karti=dict(tahmin=satir["tahmin"], net=satir["net_beklenti"]),
        ogrenme_gecmisi=dict(egitim_surum=eg.get("surum"), yaris_surum=yr.get("surum"), deneme=eg.get("deneme_toplam")),
        sampiyon_aday=dict(model_hash=satir["model_hash"], otomatik_terfi=False, onay_kapisi="sampiyon.Kayit.onayla + terfi"),
        model_artefakti=satir["artefakt"], golge_altyapisi=dict(sozlesme_esit=p["urun"]["esit"], kuyruk=satir["durum"] in ("SHADOW_READY", "PAPER_APPROVED")))


def tablo(klasor=None, karne=None):
    m = motorlar(klasor, karne)
    say = {d: sum(1 for x in m if x["durum"] == d) for d in DURUMLAR27}
    return dict(surum=MOTOR_SURUM, toplam=len(m), sayac=say, paper_onayli=say["PAPER_APPROVED"], motorlar=m,
                veri_hakki=VH.kaynak_ozeti(), ucret=ucret_ayari(),
                kural=["FIXTURE (sentetik) çalıştırma yalnız altyapı kanıtıdır; gerçek durumu yükseltmez.",
                       "Kullanım hakkı doğrulanmamış veri eğitimde kullanılmaz → DATA_BLOCKED.",
                       "PAPER_APPROVED yalnız yeni bağımsız test + gölge kanıtı + manuel onayla; otomatik terfi yok.",
                       "Karar motorları emir açmaz; HL kopyalama ve BTC motorları değiştirilmedi."])


def ucret_ayari():
    yol = os.path.join(PR.VERI, "hl_ucret_2026-12-05.json")
    try:
        with open(yol, encoding="utf-8") as f: return json.load(f)
    except OSError: return dict(durum="yok")


def yaz(klasor_cikti, t):
    """Motor başına ayrı durum dosyası + tablo."""
    for m in t["motorlar"]:
        d = os.path.join(klasor_cikti, "motorlar", m["profil"]); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "motor.json"), "w", encoding="utf-8") as f:
            json.dump(m, f, ensure_ascii=False, indent=1, sort_keys=True, default=str)
    with open(os.path.join(klasor_cikti, "motor27_tablo.json"), "w", encoding="utf-8") as f:
        json.dump(t, f, ensure_ascii=False, indent=1, default=str)


def ekran_ozeti(klasor=None):
    """Android / API için hafif özet (bileşen gövdeleri olmadan)."""
    t = tablo(klasor)
    alan = ("motor", "profil", "grup", "mum_dk", "tahmin_ufku_dk", "karar_sikligi_dk", "azami_tutma_dk", "durum", "engel", "veri_kaynagi",
            "egitim_ornek", "bagimsiz_test_ornek", "gostergeler", "model", "politika", "tahmin", "net_beklenti", "model_hash",
            "son_egitim_ts", "parametreler")
    return dict(var=True, surum=t["surum"], sayac=t["sayac"], paper_onayli=t["paper_onayli"], kural=t["kural"],
                ucret_durum=t["ucret"].get("durum"),
                motorlar=[{k: m.get(k) for k in alan} | dict(azami_dusus=m["risk"].get("azami_dusus"), isinma_dk=m["isinma"]["dk"],
                                                            fixture=m["kanit"]["fixture"],
                                                            artefakt_sha=next(iter((m.get("artefakt") or {}).get("dosyalar", {}).values()), None))
                          for m in t["motorlar"]])


# --------------------------------------------------------------------------------------------------------- karar motorları
class KararMotoru:
    """Bir grubun (hl | btc | scalping) AYRI karar motoru. Emir açmaz; yalnız karar + gerekçe üretir."""

    def __init__(self, grup, satirlar, risk_kapi=None):
        if grup not in ("hl", "btc", "scalping"): raise ValueError(grup)
        self.grup = grup; self.satir = {m["profil"]: m for m in satirlar if m["grup"] == grup}; self.kapi = risk_kapi

    def degerlendir(self, profil, p_yukari, hareket_pct, maliyet_pct, coin="BTC", tutar=1.0, yeterli_bar=None):
        """LONG/SHORT maliyet sonrası beklenen değer (EV) karşılaştırması. Dönüş dict(yon, ev_long, ev_short, izin, neden)."""
        m = self.satir.get(profil)
        if m is None: return dict(yon=0, izin=False, neden=f"{profil} bu grubun motoru değil ({self.grup})")
        ev_l = (2 * p_yukari - 1) * hareket_pct - maliyet_pct; ev_s = (1 - 2 * p_yukari) * hareket_pct - maliyet_pct
        out = dict(profil=profil, motor=m["motor"], ev_long=round(ev_l, 6), ev_short=round(ev_s, 6), yon=0, izin=False)
        if m["durum"] != "PAPER_APPROVED": return dict(out, neden=f"işlem yok: motor durumu {m['durum']} (yalnız PAPER_APPROVED)")
        if yeterli_bar is not None and yeterli_bar < m["isinma"]["bar"]:
            return dict(out, neden=f"işlem yok: ısınma {yeterli_bar} < {m['isinma']['bar']} bar")
        yon = 1 if ev_l >= ev_s else -1; ev = max(ev_l, ev_s)
        if ev <= 0: return dict(out, neden="işlem yok: maliyet sonrası EV ≤ 0")
        if self.kapi is not None:
            ok, neden = self.kapi.kontrol_sanal(self.grup, coin, yon, tutar)
            if not ok: return dict(out, neden=f"risk kapısı: {neden}")
        return dict(out, yon=yon, izin=True, neden="PAPER fırsatı (emir bu modülde açılmaz)")

    def profil_sec(self, adaylar):
        """adaylar: [dict(profil, p_yukari, hareket_pct, maliyet_pct, ...)] → izinli ve EV'si en yüksek karar ya da işlemsiz."""
        k = [self.degerlendir(**a) for a in adaylar]
        izinli = [x for x in k if x["izin"]]
        return max(izinli, key=lambda x: max(x["ev_long"], x["ev_short"])) if izinli else dict(yon=0, izin=False, kararlar=k,
                                                                                               neden="izinli motor yok → işlemsiz")
