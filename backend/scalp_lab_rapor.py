"""7.3 Backtest Laboratuvarı — karne JSON'undan Türkçe rapor (strateji karneleri + risk raporu). Yalnızca ölçülmüş sayılar yazılır."""
import os


def _o(x, nd=2):
    return "—" if x is None else f"{x:.{nd}f}".replace(".", ",")


def _k(k):
    if not k or not k.get("n"): return "—"
    return f"%{_o(k['oran_pct'])} (n={k['n']:,})".replace(",", ".")


def _ci(k):
    if not k or not k.get("n"): return "—"
    return f"%{_o(k['ci_alt'])}–%{_o(k['ci_ust'])}"


def yaz(out, klasor):
    os.makedirs(klasor, exist_ok=True)
    s = ["# 7.3 Scalping Master Robot — strateji karneleri (backtest)", "",
         f"Kaynak: {out['kaynak']}. Dönem {out['donem']['baslangic']} → {out['donem']['bitis']}. Eğitim {out['donem']['egitim']} · "
         f"doğrulama {out['donem']['dogrulama']} · **dokunulmamış test** {out['donem']['test']} (sınırlarda 1 saat ambargo).", "",
         f"Coin: {', '.join(out['coinler'])} (TON Hyperliquid'de listeden çıkarıldığı için elendi). Toplam simüle edilen sinyal işlemi: "
         f"**{out['toplam_simule']:,}**.".replace(",", "."), "",
         "Kurallar: her hücrede tek ayar (en düşük sinyal skoru S ∈ {0, 50, 60, 70}) yalnızca eğitimde seçilir; doğrulamada tek yönlü kesin "
         "binom testi (H0: kazanma ≤ başa baş) ve Holm düzeltmesi; dokunulmamış testte Wilson %95 alt sınırı başa başın üstünde ve n ≥ 200; "
         "walk-forward (önceki 3 ayda seç, sonraki ayı ölç) oranı başa başın üstünde. Hepsi sağlanmadan hücre **onaylanmaz**.", "",
         "Sonuç birimi: 1 birim tutar; kazanınca +ödeme, kaybedince −1, berabere iade. Net, profit factor (PF), beklenen değer (EV / işlem), "
         "en büyük düşüş (birim) ve en uzun kayıp serisi test dönemine aittir. Bu bir backtesttir; gerçek sonuç garantisi değildir. Fiyatlar "
         "Binance vadeli işlemleridir; canlı ölçüm Hyperliquid fiyatıyla yapılır; ikisi de Pocket Option'ın gerçek performansı değildir.", ""]
    for tf in (60, 180, 300):
        be = out["basabas_pct"][str(tf)]
        s += [f"## {tf} sn vade (ödeme %{_o(100 * out['odeme'][str(tf)], 0)}, başa baş %{_o(be)})", "",
              "| Strateji | S | Eğitim | Doğrulama | Holm p | Test | Test %95 GA | Net | PF | EV | Düşüş | Seri | Walk-forward | Likit coin testi | Onay |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for h in [x for x in out["hucreler"] if x["tf"] == tf]:
            if h.get("skor_min") is None:
                s.append(f"| {h['ad']} | — | — | — | — | — | — | — | — | — | — | — | — | — | hayır: {h['neden']} |"); continue
            t = h["test"]; d = h["dogrulama"]
            s.append(f"| {h['ad']} | {h['skor_min']} | {_k(h['egitim'])} | {_k(d)} | {d.get('p_holm', 1):.2g} | {_k(t)} | {_ci(t)} | "
                     f"{_o(t['net'], 1)} | {_o(t['pf'], 3)} | {_o(t['ev'], 4)} | {_o(t['maks_dusus'], 1)} | {t['en_uzun_seri']} | "
                     f"{_k(h['wf'])} | {_k(h.get('test_likit'))} | {'**EVET**' if h['onay'] else 'hayır'} |")
        s.append("")
        red = [h for h in out["hucreler"] if h["tf"] == tf and not h.get("onay")]
        if red:
            s.append("Onaylanmama nedenleri:"); s.append("")
            for h in red: s.append(f"- {h['ad']}: {h['neden']}")
            s.append("")
    ch = out["coin_hucreleri"]
    if out.get("ters_hipotez"):
        s += ["## Ters yön hipotezleri (yalnızca canlı gölge; backtestle onaylanamaz)", "",
              "Momentum türü uzmanlar (Trend, Momentum, Breakout, Volume) 1–5 dakikada başa başın çok altında kaldı. Ters yönleri testte daha "
              "yüksek görünüyor; ancak bu hipotez test verisi GÖRÜLDÜKTEN sonra tanımlandığı için bu tablo kanıt sayılmaz. Bu hipotezler canlıda "
              "yalnızca gölge hesapta, yeni (dokunulmamış) Hyperliquid verisiyle sınanır ve aktif işleme açılmaz.", "",
              "| Hipotez | Vade | Doğrulama | Test | Test %95 GA | Likit coin testi |", "|---|---|---|---|---|---|"]
        for h in out["ters_hipotez"]:
            s.append(f"| {h['ad']} | {h['tf']} sn | {_k(h['dogrulama'])} | {_k(h['test'])} | {_ci(h['test'])} | {_k(h['test_likit'])} |")
        s.append("")
    s += ["## Coin bazında hücreler", "",
          f"Test edilen strateji × vade × coin hücresi: {len(ch)}; doğrulamayı (Holm) geçen: {sum(1 for h in ch if h['dogrulama']['gecti'])}; "
          f"onaylı: {sum(1 for h in ch if h['onay'])}.", "",
          "Testte en yüksek kazanma oranı (ilk 15; onay ayrıca belirtilmiştir — yüksek oran tek başına kanıt değildir):", "",
          "| Strateji | Vade | Coin | S | Doğrulama | Holm p | Test | Test %95 GA | Onay |", "|---|---|---|---|---|---|---|---|---|"]
    for h in sorted([h for h in ch if h["test"]["n"] >= 200], key=lambda h: -(h["test"]["oran_pct"] or 0))[:15]:
        s.append(f"| {h['ad']} | {h['tf']} sn | {h['coin']} | {h['skor_min']} | {_k(h['dogrulama'])} | {h['dogrulama']['p_holm']:.2g} | "
                 f"{_k(h['test'])} | {_ci(h['test'])} | {'EVET' if h['onay'] else 'hayır'} |")
    s += ["", "## Rejim karnesi (doğrulama + test; model dışı)", "",
          "| Strateji | Vade | Yükselen trend | Düşen trend | Yatay | Yüksek oynaklık |", "|---|---|---|---|---|---|"]
    rj = {}
    for r in out["rejim"]: rj.setdefault((r["strateji"], r["tf"]), {})[r["rejim"]] = r
    adlar = {h["strateji"]: h["ad"] for h in out["hucreler"]}
    for (st, tf), d in rj.items():
        s.append(f"| {adlar.get(st, st)} | {tf} sn | " + " | ".join(_k(d.get(x)) for x in ("yukselen_trend", "dusen_trend", "yatay", "yuksek_oynaklik")) + " |")
    s += ["", "## Coin karnesi (veri özellikleri)", "", "| Coin | 1 dk berabere oranı | Medyan dakikalık hacim |", "|---|---|---|"]
    for c in out["coin_karne"]:
        s.append(f"| {c['coin']} | %{_o(c['berabere_1dk_pct'], 1)} | {c['medyan_hacim_usd_dk']:,} $ |".replace(",", "."))
    s += ["", "Berabere oranı yüksek coinlerde fiyat adımı hareketin yanında büyüktür; kapanış fiyatı alış ve satış arasında sıçradığı için kısa "
          "vadede yapay bir 'dönüş' görülebilir. Bu yüzden karnede likit coinler (1 dk berabere < %5) ayrıca raporlanır ve canlı ölçüm işlem "
          "fiyatı yerine en iyi alış/satış ortasıyla yapılır.", "",
          "## Sinyal skoru kalibrasyonu (model dışı dönem)", "",
          "Sinyal skoru (0–100) göstergelerin bir yönü ne kadar desteklediğidir; kazanma olasılığı DEĞİLDİR. Aşağıdaki tablo, skor dilimlerinin "
          "gerçekleşen kazanma oranını gösterir.", ""]
    for tf, k in out["kalibrasyon"].items():
        s += [f"**{tf} sn** — skor dilimi → gerçekleşen kazanma oranı:", "", "| Skor | n | Kazanma | %95 GA |", "|---|---|---|---|"]
        for r in k["skor"]: s.append(f"| {r['dilim']} | {r['n']:,} | %{_o(r['oran_pct'])} | %{_o(r['ci_alt'])}–%{_o(r['ci_ust'])} |".replace(",", "."))
        s += ["", "AI Master tahmin gücü dilimi (max(p, 1−p)) → gerçekleşen isabet:", "", "| Dilim | n | İsabet |", "|---|---|---|"]
        for r in k["yz"]: s.append(f"| {r['dilim']} | {r['n']:,} | %{_o(r['oran_pct'])} |".replace(",", "."))
        s.append("")
    s += ["## AI Master modeli", ""]
    for tf, m in out["modeller"].items():
        s.append(f"- {tf} sn: eğitim örneği {m['egitim_n']:,}, seçilen olasılık eşiği {m['esik']} (eğitimin son 2 ayında seçildi).".replace(",", "."))
    with open(os.path.join(klasor, "strateji_karneleri.md"), "w", encoding="utf-8") as f: f.write("\n".join(s) + "\n")
    p = out.get("portfoy") or {}
    r = ["# 7.3 Scalping Master Robot — risk raporu", "",
         "## Risk Koruyucu (PAPER başlangıç ayarları; model değiştiremez)", "",
         "| Kural | Değer |", "|---|---|",
         "| İşlem başına tutar | güncel varlığın %0,5'i (en az 1 $) |", "| Aynı anda açık işlem | en çok 3 |", "| Aynı coinde açık işlem | en çok 1 |",
         "| Günlük azami zarar | %3 (gerçekleşen kayıp + açık işlemlerin tamamı kaybedilirse) |",
         "| Yüksek korelasyon | 1 dk getiri korelasyonu ≥ 0,8 olan coinlerde aynı yönlü en çok 1 açık işlem |",
         "| Kayıp serisi | art arda 3 kayıpta 15 dk yeni işlem yok |",
         "| Veri | bayat fiyat, eksik mum, akış kesintisi, saat uyumsuzluğu (> 2 sn) → işlem yok; vade fiyatı doğrulanamazsa iade |",
         "| Martingale | yok; kayıptan sonra tutar büyümez (varlık küçülür, %0,5 da küçülür); sermaye sıfırlanmaz |", "",
         "Araştırma karşılaştırması: sabit vadeli işlemde Kelly oranı f* = (b·p − (1 − p)) / b (b = ödeme). %85 ödemede p ≤ %54,05 iken "
         "f* ≤ 0, yani doğru tutar SIFIRDIR; p = %56'da f* ≈ %4,2, p = %55'te ≈ %2,1. %0,5, kanıtlanmış bir kenar olsa bile Kelly'nin "
         "çeyreğinin altında kalır. Bu yüzden limitler araştırma sonucuyla YÜKSELTİLMEDİ.", "",
         f"## Portföy simülasyonu (test dönemi) — {p.get('tur', '—')}", ""]
    if p.get("islem"):
        mc = p.get("monte_carlo") or {}
        r += [f"Hücreler: {', '.join(p['hucreler'])}.", "",
              "| Ölçü | Değer |", "|---|---|",
              f"| İşlem | {p['islem']} |", f"| Kazanma | %{_o(p['kazanma_pct'])} |", f"| Getiri (1.000 $) | %{_o(p['getiri_pct'])} |",
              f"| En büyük düşüş | %{_o(p['maks_dusus_pct'])} |", f"| En uzun kayıp serisi | {p['en_uzun_seri']} |",
              f"| Zararlı gün / gün | {p['zarar_gunu']} / {p['gun']} |", f"| Günlük sınıra yaklaşan gün (≤ −%2,5) | {p['gunluk_sinira_yaklasan']} |",
              f"| Risk Koruyucu reddi | {', '.join(f'{k}: {v}' for k, v in p['risk_reddi'].items()) or '—'} |", "",
              f"Monte Carlo ({mc.get('tekrar', '—')} tekrar, gün blokları): getiri %5 / %50 / %95 = %{_o(100 * mc.get('getiri_p5', 0))} / "
              f"%{_o(100 * mc.get('getiri_p50', 0))} / %{_o(100 * mc.get('getiri_p95', 0))}; zarar olasılığı %{_o(100 * mc.get('kayip_olasiligi', 0), 1)}; "
              f"en büyük düşüş medyan %{_o(100 * mc.get('dusus_p50', 0))}, %95'lik %{_o(100 * mc.get('dusus_p95', 0))}; en uzun kayıp serisi "
              f"medyan {mc.get('seri_p50', '—')}, %95'lik {mc.get('seri_p95', '—')}.", "", p.get("not_", ""), ""]
    else:
        r.append("Simülasyon için işlem yok.")
    with open(os.path.join(klasor, "risk_raporu.md"), "w", encoding="utf-8") as f: f.write("\n".join(r) + "\n")
