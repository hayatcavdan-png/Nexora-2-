# NEXORA 8.0 — Claude kapanış matrisi (güncel)

Dal: `feature/nexora-8-closure` (PR #54). **Main'e birleştirilmedi, dağıtım yok, gerçek emir yok.**
Önceki kapanış işleri (131bc82 → e33c1df) korunmuştur; bu belge onların üstüne **Scalping kripto PERP PAPER geçişini**
ve kalan engelleri ekler. Durum: ✅ kapandı · 🟡 kısmi (kod hazır, veri/ortam engeli) · ⛔ engel (bu görevde giderilemez).

## A. Önceki kapanış (e33c1df'e kadar) — korunan

| Kod | Konu | Durum | Kanıt |
|---|---|---|---|
| AUDIT-07 / P0-1 | Çapalı iki kafesli gösterge durumu, restart paritesi | ✅ | `test_v8_kapanis_restart.py` |
| P1-COVERAGE / ARTIFACT | Lab ↔ canlı ortak karar kapısı, ≥10 bağımsız aile | ✅ | `test_v8_kapanis_kapi.py` |
| P1-OVERFIT / P0-4 | İç kat eleme, etiket maskesi, blok-p Holm, taban politika | ✅ | `test_v8_lab.py`, `test_v8_kapanis_kapi.py` |
| P1-VERSION | `SCALP_V8_KAPI=0` bypass kaldırıldı | ✅ | `test_v8_scalp.py` |
| AUDIT-03..06 | 27 profil eğitim hattı + Master AI DAG, otomatik terfi yok | ✅ | `test_v8_kapanis_egitim.py` |
| AUDIT-09 | Atomik ortak portföy kapısı, HL günlük zarar | ✅ | `test_v8_kapanis_risk.py` |
| NEW-BTC-PNL | Ücret dahil K/Z ayrı sütun (ileriye dönük) | ✅ | `test_v8_btc_pnl.py` |
| ML adaptörleri | LightGBM / XGBoost / River / Optuna adaptörleri, güvenli hata | ✅ (bkz. B-22) | `test_v8_kapanis_ml.py` |

## B. Scalping kripto PERP PAPER geçişi (bu görev)

| # | Gereksinim | Durum | Uygulama | Test (`test_v8_scalp_perp.py`) |
|---|---|---|---|---|
| 1 | Sabit vadeli sistem + kayıtlar arşivi (silme yok, muhasebe değişmez) | ✅ | `scalp_master.Master(arsiv=True)` yeni işlem yazmaz; açıklar eski kesin vade kuralıyla kapanır. `scalp_master.arsivle()` SQLite yedekleme API'siyle salt okunur kopya + SHA-256 manifest; kaynağa yazmaz. Servis varsayılanı `arsiv=True`. Sözleşmeler `sozlesme.ARSIV` | `Arsiv.*` |
| 2 | Hyperliquid fiyatı | ✅ | Canlı: HL WebSocket `bbo` + `trades`. Lab: `candleSnapshot` (`scalp_lab_perp.hl_mumlar`, sayfalı, doğrulamalı), `fundingHistory` (`hl_fonlama`) | `Lab.test_hl_mum_*` |
| 3 | BTC / ETH / SOL perp | ✅ | `scalp_urun.COINLER`; diğer coin reddedilir | `test_ai_seviyeleri_*` |
| 4 | 9 bağımsız uzman profili (1…240 dk) | ✅ | `scalp_urun.PROFILLER` SC_001…SC_240; `profiller.py` ve `egitim.profil_listesi()` yeni sözleşmeye bağlı | `test_dokuz_profil_sureler_ayri` |
| 5 | Mum ≠ tahmin ufku ≠ azami pozisyon süresi | ✅ | Ayrı alanlar: `mum_dk`, `tahmin_ufku_dk`, `azami_pozisyon_dk`, `karar_sikligi_dk`; vade alanı yok | aynı |
| 6 | LONG / SHORT PAPER | ✅ | `Pozisyon`, `dolum` (LONG ask'tan alır / bid'e satar; SHORT tersi) | `Muhasebe.*`, `Motor.*` |
| 7 | %85 / %92 sabit ödeme yeni motordan kaldırıldı | ✅ | Perp sözleşmelerinde `odeme=""`; `egitim.ODEME=None`, scalping değerlendirmesi maliyetli perp getirisi (`v8-egitim-2`) | `test_lab_golge_paper_*` |
| 8 | K/Z = giriş/çıkış/miktar/maliyet | ✅ | Tek fonksiyon `scalp_urun.muhasebe` (lab, gölge, paper aynı) | `test_long_short_kz_ucret_dahil` |
| 9 | Dinamik SL / TP / azami süre / doğrulanabilir trailing | ✅ | ATR katı, profil aralığında; trailing yalnız bar kapanışında, yalnız lehte; `iz_log` + `iz_dogrula` ile yeniden üretilebilir; olay defterine yazılır; restart'ta korunur | `Pozisyon_.*`, `test_short_take_profit_*`, `test_restart_*` |
| 10 | Komisyon / spread / kayma / fonlama; doğrulanamayan → araştırma | ✅ | Taker %0,045 (kademe doğrulanmadı), spread dolumda, kayma defter VWAP ya da 1 bp varsayım, fonlama saatlik (bilinmeyen saat aleyhte varsayım, sıfır değil). `kanit_durumu` → `ARASTIRMA` | `test_fonlama_*`, `test_dolum_*` |
| 11 | Gösterge havuzu + otomatik parametre optimizasyonu bağlı | ✅ | `scalp_lab_perp.optimize`: `egitim.OZELLIKLER` (12 aile) parametreleri + SL/TP/trailing birlikte; yalnız geliştirme penceresi, 3 ileri kat medyanı | `test_optimizasyon_*` |
| 12 | Optuna / LightGBM / XGBoost / River adaptörleri korundu | ✅ | `ml_adaptor.py` değişmedi; Optuna TPE perp optimizasyonunda da kullanılır | `test_optimizasyon_optuna`, `test_v8_kapanis_ml.py` |
| 13 | AI: parite / yön / parametre / strateji / çıkış seviyeleri, risk içinde | ✅ | `scalp_paper.YZSecici`: seviyeler profil aralığına kırpılır, coin başına en iyi aday, kanıtsız aday paper'a gidemez | `test_ai_seviyeleri_profil_araliginda` |
| 14 | HL kopya grubu ile bağımsız muhasebe/strateji | ✅ | Ayrı veritabanı `SCALP_PERP_DB`, ayrı varlık; `hl_paper` değişmedi; portföy kapısında ayrı grup anahtarı | `test_portfoy_kapisi_ve_hl_kopya_*` |
| 15 | BTC motoru ve Solana sistemi değişmedi | ✅ | Diff'te BTC/Solana dosyası yok | `git diff --stat` |
| 16 | Ortak portföy risk motoru: aynı yönlü / korelasyonlu | ✅ | `PortfoyKapisi.rezerve` (grup %1,5 / toplam %3 / küme %1 / kill switch / mükerrer) + motor içi korelasyon (ρ ≥ 0,8 aynı yönde en çok 2); rezervasyon dolumda onaylanır, dolmazsa geri alınır | `Motor.*` |
| 17 | Android Scalping ekranları | ✅ (derleme ⛔ E-6) | Yeni `V80ScalpPerp.kt` (LONG/SHORT, giriş/çıkış, miktar, SL/TP/iz, ücret/fonlama/spread/kayma, ARAŞTIRMA etiketi, 9 profil, risk); "Genel" sekmesi perp; sabit ödemeli Master sekmeleri "Arşiv ·" etiketli; Scalping notu yenilendi | sunucu verisi: `Ekran.test_perp_ekran_verisi` |
| 18 | Lab / gölge / paper aynı fiyat-maliyet-muhasebe sözleşmesi | ✅ | `SC_LAB_HL_PERP` = `SC_SHADOW_HL_PERP` = `SC_PAPER_HL_PERP` (yalnız aşama/kaynak farklı; `ekonomik_farklar` boş). Lab dolumu 1 dk OHLC + yarım-spread **vekilidir** → lab sonucu her zaman ARAŞTIRMA | `test_lab_golge_paper_*` |
| 19 | Dot'un mevcut araştırması kullanıldı, yeni araştırma yok | ✅ | `v8_dot_profiller.json`, `v8_tarih_defteri.json` okundu; Dot/Codex/ChatGPT'de görev başlatılmadı | — |
| 20 | Kullanım hakkı doğrulanmış veriyle eğitim altyapısı | 🟡 | `VeriHakki` kapısı: doğrulanmadıkça hücre RESEARCH, PAPER kanıtı olamaz. HL API hakkı **doğrulanmadı** (E-2) | `test_kullanim_hakki_*` |
| 21 | Önceki dış testler yeni bağımsız test sayılmaz | ✅ | `bagimsiz_test_penceresi`: tarih defterindeki tüm geliştirme + dış pencerelerle örtüşme ve dondurmadan önceki veri reddedilir | aynı |
| 22 | Dört eksik Python kütüphanesi | ✅ | Ağ vardı: izole venv'de lightgbm 4.6.0, xgboost 3.0.2, river 0.22.0, optuna 4.4.0 (+ scikit-learn 1.9.1) kuruldu; gerçek kütüphane testleri geçti. Üretime kurulmadı. Sklearn'süz ortamda patlayan stub testine atlama koruması eklendi (önceden de başarısızdı) | `test_v8_kapanis_ml.py` (venv) |
| 23 | Yalnız etkilenen testler | ✅ | Bölüm D | — |
| 24 | Kalan engeller güncellendi | ✅ | Bölüm E | — |

### Uygulanan risk kuralları

| Kural | Değer | Nerede |
|---|---|---|
| Kaldıraç | 1x (toplam nominal ≤ varlık; pozisyon başına ≤ varlık / 3) | `RiskSiniri.kaldirac`, `boyut` |
| İşlem başı risk | %0,5 (stop'ta; ücret + kayma payı dahil) | `boyut` |
| Günlük zarar | %3 (UTC günü, gerçekleşen net) | `PaperMotor._risk` |
| Eşzamanlı Scalping pozisyonu | en çok 3, coin başına 1 | aynı |
| Martingale | yok — boyut yalnız varlık ve stop mesafesine bağlı | `boyut` |
| Eksik / bayat fiyat | > 5 sn bayat kotasyon fiyat sayılmaz; girişte taze veri yoksa işlem yok; bayat veride çıkış ertelenir, ilk taze kotasyonda (boşluk işaretli) | `kotasyon`, `zaman` |
| Pozitif beklenti | karne hücresi: güncel perp sözleşme hash'i + yeni bağımsız test + `DOGRULANMIS` maliyet + blok bootstrap alt sınır > 0 + n_etkin ≥ 100 + manuel onay | `kanit_izni` |
| AI risk artıramaz | `RiskSiniri` dondurulmuş; `sikilastir` gevşetmede `ValueError`; `YZSecici` / `PaperMotor` gevşek sınırla kurulamaz | `test_risk_yukseltilemez_ai_dahil` |

## C. Bugünkü durum

- Yeni motor kurulu ve gölgede ölçer; **PAPER pozisyon açmaz**, çünkü karnede kanıtlı hücre yok (E-1…E-4). Bu tasarım gereğidir.
- Sentetik veriyle üretilen hiçbir sayı performans kanıtı değildir; testler yalnız mekanizmayı sınar.

## D. Çalıştırılan testler (yalnız etkilenenler)

| Ortam | Kapsam | Sonuç |
|---|---|---|
| Sistem Python 3.13.18 (ML kütüphanesi yok) | Değişen modülleri içe aktaran 21 eski dosya + tüm `test_v8_*.py` (yeni `test_v8_scalp_perp.py` dahil) | **355 geçti, 8 atlandı, 0 başarısız** (atlananlar: ML kütüphanesi yok) |
| İzole venv (4 kütüphane kurulu) | tüm `test_v8_*.py` | **143 geçti, 2 atlandı, 0 başarısız** (atlananlar: "kurulu değil" güvenli hata yolları) |

## E. Kalan engeller

| Kod | Engel | Tür | Giderme yolu |
|---|---|---|---|
| E-1 | HL hesap ücret kademesi doğrulanmadı (taker %0,045 varsayım) | veri | Sahip HL hesabındaki ücret kademesini belgelerse `UCRET_DOGRULANDI=True` |
| E-2 | HL API verisinin model eğitimi için kullanım hakkı hukuken doğrulanmadı | hukuk / veri | Şartların sahip/hukuk onayı → `VeriHakki(dogrulandi=True, dogrulayan=…)` |
| E-3 | Lab'da tarihsel BBO / L2 defter yok → spread/kayma ölçülemez (vekil) | veri | Gölgede ölçülen işlemler biriktikçe DOĞRULANMIŞ kanıt mümkün |
| E-4 | Yeni bağımsız test penceresi henüz yok (dondurmadan sonra yeterli süre geçmedi) | zaman | Strateji dondurulduktan sonraki ilk temiz takvim penceresi |
| E-5 | Canlı gölge `l2Book` anlık görüntüsü almıyor; kayma şimdilik varsayım | teknik (kısmi) | Servise kotasyon başına defter görüntüsü (HL ağırlık sınırı paylaşımlı) |
| E-6 | Android derlemesi bu ortamda yapılamadı (Android SDK yok) | ortam | SDK'lı makinede `./gradlew assembleDebug` |
| E-7 | 120/180/240 dk profiller canlıda 64 bar ısınma bekler (≈ 5–11 gün); tohumlama sınırlı | teknik | HL native aralık mumlarıyla tohumlama (180 = 3 × 1 sa) |
| E-8 | Fiat BTC/USD hedefi, BTC perp ikinci kör blok (önceki matris) | veri | değişmedi |
