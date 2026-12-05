"""Bölüm C: 27 bağımsız uzman profil kaydı (Hyperliquid, BTC, Scalping × 1/3/5/15/30/60/120/180/240 dk).

Her profil AYRI kayıttır: veri / ürün / strateji / model / kalibrasyon / risk / öğrenme / geçmiş alanları ayrı; ortak olan yalnız
veri ve özellik altyapısıdır. 27 ağır servis KURULMAZ: kayıt bir manifesttir, model eğitimi değildir.
Mum ≠ tahmin ufku ≠ karar sıklığı ≠ işlem vadesi: dördü ayrı alanlardır. 180 dk mum tam UTC 3 saat sınırına hizalıdır.
Durum kanıta bağlıdır (DURUMLAR); hiçbir profil kanıtsız VALIDATED / SHADOW / APPROVED olamaz. Mevcut 8.0.1 karne modelleri
"eski_model" alanında ayrıca gösterilir (formül 8.0.1; v8 kanıtı sayılmaz). BTC 1 gün (hedef dışı) geçmiş olarak korunur.
"""
import json, os

from nexora.v8 import DURUM_SURUM, DURUMLAR, FORMUL_ESKI, sozlesme as S

VERI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "veri")
GRUPLAR = (("hl", "HL", "Hyperliquid"), ("btc", "BTC", "BTC"), ("scalping", "SC", "Scalping"))
BARLAR = (1, 3, 5, 15, 30, 60, 120, 180, 240)
EN_AZ_BAGIMSIZ_AILE = 10
# 8.0.1 karnesindeki hücre → profil eşlemesi (Codex PROFILE_27): Scalping 1/3/5, HL 15 (→ 60 dk kopya/pozisyon), BTC 240
ESKI_HUCRE = {("scalping", 1): 60, ("scalping", 3): 180, ("scalping", 5): 300, ("hl", 15): 900, ("btc", 240): 14400}
HEDEF_DISI = [dict(grup="btc", tf_sn=86400, not_="BTC günlük (1440 dk) 27 hedef profilin dışında; geçmiş kayıt olarak korunur")]
ILK_PILOTLAR = ("SC_001", "HL_015", "BTC_240")   # Codex önerisi; kritik sözleşme + veri hazırsa


def _yukle(ad):
    try:
        with open(os.path.join(VERI, ad), encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError):
        return None


def _aileler():
    from nexora import gosterge_havuzu as GH
    return {k: aile for k, _, aile, *_ in GH.ADAYLAR}


def eski_model_ozeti(karne, grup, tf_sn):
    """8.0.1 karne hücresi: durum, okunan, bağımsız aile sayısı (küme liderlerinin aileleri), formül sürümü."""
    for h in ((karne or {}).get("gruplar", {}).get(grup) or {}).get("hucreler", []):
        if int(h.get("tf", -1)) != tf_sn: continue
        m = h.get("model") or {}
        aile = _aileler()
        kume_aile = {aile.get(u) for k in m.get("kumeler") or [] for u in k.get("uyeler", [])[:1]}
        tum_aile = {aile.get(u) for k in m.get("kumeler") or [] for u in k.get("uyeler", [])}
        bag = len({a for a in kume_aile if a})
        return dict(tf_sn=tf_sn, durum=h.get("durum"), neden=h.get("neden"), okunan_ort=h.get("okunan_ort"),
                    okunan_min=h.get("okunan_min"), kume=len(m.get("kumeler") or []), bagimsiz_aile=bag,
                    temsil_edilen_aile=len({a for a in tum_aile if a}),
                    on_sart_10=bag >= EN_AZ_BAGIMSIZ_AILE,
                    formul_surum=m.get("formul_surum", FORMUL_ESKI), v8_kaniti=False,
                    not_="8.0.1 formül/kural; sözleşme hash'i yok → v8 kanıtı sayılmaz, otomatik PAPER'a geçemez")
    return None


def _dot_ozet(d):
    if not d: return None
    hazir = d.get("hazirlik") or {}
    dis = {a: sum((v.get("binary") or 0) for k, v in blk.items() if k.startswith("outer")) for a, blk in hazir.items()}
    gel = {a: (blk.get("development") or {}).get("binary") for a, blk in hazir.items()}
    return dict(tur=d.get("type"), modellenen=d.get("fitted_and_reported") or [], gelistirme_etiket=gel, dis_etiket=dis,
                btc_kapi=d.get("btc_gate"), uzun_vade_notu=d.get("long_timeframe_research"))


def _durum(grup, bar, dot, eski):
    """(durum, neden, kanıt listesi). Kural sırası: ürün sözleşmesi → veri → araştırma → (yoksa) MISSING."""
    kanit = []
    if eski: kanit.append(f"8.0.1 karne hücresi {eski['tf_sn']} sn: {eski['durum']} (v8 kanıtı değil)")
    if dot: kanit.append(f"Dot V06: {dot['tur']}")
    if grup == "scalping":
        return "DATA_BLOCKED", ("sabit vadeli/ödemeli ürün sözleşmesi ve yetkili veri doğrulanmadı (SC_LAB ≠ SC_SHADOW ≠ ürün); "
                                "15+ dk yalnız araştırma/HTF bağlamı, vade/payout yok"), kanit
    if grup == "btc":
        n = ("hedef fiat BTC/USD için yetkili ücretsiz veri yok; Binance BTCUSDT, cbBTC/Jupiter, HL perp ve UBTC/USDC birbirinin "
             "yerine kullanılmaz")
        if bar == 240 and dot and dot.get("btc_kapi"): n += "; BTC perp 240: yalnız hazırlık (381 geliştirme / 68 dış), ikinci kör blok yok"
        return "DATA_BLOCKED", n, kanit
    if dot and dot.get("modellenen"):
        return "RESEARCH", ("Dot V06'da skorlandı; 170 karşılaştırmada Holm p<0,05 yok; ham arşiv repoda yok; funding/spread/"
                            "slippage doğrulanmadı → ekonomik onay yok"), kanit
    if dot:
        return "RESEARCH", "yalnız hazırlık manifesti (model uydurulmadı); ham arşiv repoda yok", kanit
    return "MISSING", "manifest ve model yok", kanit


def profiller(karne=None):
    from nexora import gosterge_havuzu as GH
    karne = GH.karne_yukle() if karne is None else karne
    dotk = ((_yukle("v8_dot_profiller.json") or {}).get("profiller")) or {}
    out = []
    for grup, kisa, ad in GRUPLAR:
        for bar in BARLAR:
            pid = f"{kisa}_{bar:03d}"
            d = dotk.get(pid); dot = _dot_ozet(d)
            tf = ESKI_HUCRE.get((grup, bar))
            eski = eski_model_ozeti(karne, grup, tf) if tf else None
            durum, neden, kanit = _durum(grup, bar, dot, eski)
            assert durum in DURUMLAR
            aday = None
            if pid == "HL_015":
                aday = dict(ad="ETH15 Optuna (Dot V06, 24 deneme + 11 komşu)", durum="QUARANTINED",
                            neden="geliştirme Δlog-loss −0,0000446; dış +0,000215 / +0,001411 (taban geçilemedi)")
            out.append(dict(
                id=pid, grup=grup, grup_ad=ad, mum_dk=bar,
                tahmin_ufku_dk=(d or {}).get("forecast_horizon_minutes"), karar_sikligi_dk=(d or {}).get("decision_cadence_minutes"),
                vade_dk=(d or {}).get("execution_expiry_minutes"),
                hizalama=("UTC 3 saat (t % 10800 == 0; 00/03/06/…/21)" if bar == 180 else f"UTC {bar} dk (t % {bar * 60} == 0)"),
                durum=durum, neden=neden, kanit=kanit, durum_surum=DURUM_SURUM,
                urun=dict(lab=S.LAB_SOZLESMESI[grup].kod, golge=S.GOLGE_SOZLESMESI[grup].kod,
                          lab_hash=S.LAB_SOZLESMESI[grup].hash(), golge_hash=S.GOLGE_SOZLESMESI[grup].hash(),
                          esit=not S.farklar(S.LAB_SOZLESMESI[grup], S.GOLGE_SOZLESMESI[grup])),
                veri=dict(durum="ham arşiv repoda yok" if dot else "yok"), dot=dot, eski_model=eski, aday=aday,
                strateji=None, model=None, kalibrasyon=None, risk=dict(paper_izni=False), ogrenme=dict(otomatik_terfi=False),
                gecmis=dict(silinmez=True), pilot=pid in ILK_PILOTLAR))
    return out



def ozet(karne=None):
    p = profiller(karne)
    say = {d: sum(1 for x in p if x["durum"] == d) for d in DURUMLAR}
    return dict(surum=DURUM_SURUM, toplam=len(p), sayac=say, onayli=say["APPROVED"], profiller=p, hedef_disi=HEDEF_DISI,
                kural=["27 profil ayrı kayıttır; manifest model eğitimi değildir.",
                       "Mum, tahmin ufku, karar sıklığı ve işlem vadesi ayrı alanlardır.",
                       f"En az {EN_AZ_BAGIMSIZ_AILE} gerçek kullanılabilir girdi ve bağımsız aile; yoksa ABSTAIN, otomatik PAPER yok.",
                       "LAB ile GÖLGE sözleşme hash'i farklıysa gölge sonucu lab sonucunun teyidi sayılmaz.",
                       "Hiçbir profil kanıtsız VALIDATED / SHADOW / APPROVED olamaz; terfi manuel onay ister."])
