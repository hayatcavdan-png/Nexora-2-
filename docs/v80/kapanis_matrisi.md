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

## F. 27 AI motoru aktivasyon görevi (38dcc71)

Not: Görevde anılan "önceki 58 maddelik matris" dosyası repoda ve bağlı Google Drive'da bulunamadı (yalnız önceki teslim zip'indeydi).
Temel olarak bu belge (A + B + E) kullanıldı; FIXED olup etkilenmeyen maddeler yeniden araştırılmadı. Yeni / güncellenen maddeler:

| # | Gereksinim | Durum | Uygulama / kanıt |
|---|---|---|---|
| F-1 | Dot arşivi (1.576.425 mum / 26.280 fonlama): erişim, bütünlük, kullanım hakkı | ⛔ | Arşiv repoda yok; Drive'da yalnız şifreli `.age` yedekler (açılamaz, içerik doğrulanamaz). Dosya yok → bütünlük/hak doğrulanamadı → kullanılmadı |
| F-2 | Kullanım hakkı kapısı | ✅ | `veri_hakki.py`: manifestte `kullanim_hakki` (kaynak, belge + SHA-256, onaylayan, tarih, amaç) yoksa `master.veri_oku` → DATA_BLOCKED. Alternatif piyasa (Binance BTCUSDT) BTC/USD sayılmaz. `test_v8_motor27.VeriHakki` |
| F-3 | Gerçek piyasa verisi edinimi | ⛔ | api.hyperliquid.xyz, data.binance.vision, api.exchange.coinbase.com → vekil 403; hyperliquid.xyz / gitbook DNS yok. Ücretli API kullanılmadı |
| F-4 | 27 bağımsız motor (13 bileşen) | ✅ altyapı | `motor27.py`: veri seti, gösterge seçimi/parametresi, kombinasyon, model, kalibrasyon, rejim, risk profili, performans kartı, öğrenme geçmişi, şampiyon–aday, artefakt, gölge; motor başına `motorlar/<id>/motor.json` |
| F-5 | 27 motorun gerçek eğitimi | ⛔ DATA_BLOCKED | Hak doğrulanmış veri yok → 27/27 DATA_BLOCKED (`docs/v80/motor27_durum.md`). Sentetik eğitim gerçek gösterilmedi |
| F-6 | Gerçek ML: baseline / lojistik / LightGBM / XGBoost / River / topluluk / rejim-uyarlamalı / Optuna | ✅ | `model_yarisi.py`; seçim yalnız iç katlarla (taban log-loss + maliyet sonrası blok-CI + Holm); geçen yoksa İŞLEMSİZ politika |
| F-7 | Eğit / kaydet / yeniden yükle / tahmin | ✅ | Yerel biçim (LightGBM txt, XGBoost JSON Booster, sklearn/River pickle) + SHA-256 + yeniden yükleme |Δp| ≤ 1e-9: 8/8 aday ve FIXTURE hattında 27/27 profil geçti. Bulunan gerçek hata: xgboost 3.0.2 + sklearn 1.9 `XGBClassifier.save/load_model` → Booster ile düzeltildi |
| F-8 | Gösterge bazlı ısınma (EMA200 240 dk ↔ 1 dk) | ✅ | `isinma.py` (EMA ~1,96(n+1)·ln50/… , Wilder ln50·n); EMA200: 800 bar → 240 dk'da 192.240 dk, 1 dk'da 801 dk; yetersiz geçmişte sinyal yok (`sinyal_izni`), yarışta ısınma öncesi satır atılır |
| F-9 | Bar / ufuk / karar / tutma ayrı | ✅ (önceki) | profil alanları; tablo sütunu |
| F-10 | Gösterge zekâsı (seçim, parametre, kombinasyon 2/3/5/7/10/15, ablasyon, karantina) | ✅ (önceki, korunan) | `egitim.py` (12 aile Optuna/random, kombinasyon, ablasyon), HL_015 karantina; ≥10 aile kuralı |
| F-11 | Doğrulama: walk-forward, purge, embargo, blok bootstrap, Holm, kalibrasyon | ✅ | `ic_katlar` + `IST.blok_ci` + `IST.holm(m=8)` + ECE/Brier; dış blok `yeni_holdout=False` → VALIDATION_PENDING (gelecek test yapılmış gösterilmez) |
| F-12 | HL / BTC / Scalping ayrı karar motorları | ✅ | `motor27.KararMotoru(grup)`: yalnız PAPER_APPROVED; LONG/SHORT maliyet sonrası EV; ısınma + portföy kapısı; emir açmaz. Mevcut HL kopyalama / BTC motorları değişmedi |
| F-13 | Master AI yaşam döngüsü (graphlib + SQLite + River) | ✅ | `master.py` adım grafiğine `model_yarisi` eklendi; restart: kontrol noktası; otomatik terfi yok; manuel onay kapısı korunur |
| F-14 | Paylaşımlı gösterge önbelleği / DuckDB | ✅ | `gosterge_onbellek.py` (DuckDB 2.0.1, yoksa SQLite); 27 ağır servis yok, tek süreç |
| F-15 | HL ücretleri resmi kaynaktan tarihli yapılandırma | 🟡 | `veri/hl_ucret_2026-12-05.json` durum DOGRULANAMADI (kaynak erişilemedi); muhafazakâr temel taker %0,045 |
| F-16 | Canlı L2 (`l2Book`) | ✅ kod / ⛔ canlı ölçüm | `scalp_takip`: BTC/ETH/SOL l2Book aboneliği, `l2_coz` doğrulama, ≤2 sn taze defter perp dolumuna → kayma VWAP ile ölçülür. Tarihsel L2 yok (E-3) |
| F-17 | Android 27 motor kontrol merkezi | ✅ (CI) | `V80Motor27.kt`: Tanımlı / Eğitildi / Doğrulandı / Aktif ayrımı, durum, model, sürüm, son eğitim, isabet, ECE, net EV, azami düşüş, ısınma, engel, FIXTURE etiketi |
| F-18 | PR #54 birleştirme çakışması | ✅ | REST: mergeable=true, mergeable_state=clean (taban `audit/nexora-8-final-verification`); main'e dokunulmadı |
| F-19 | Kaynak ölçümü / izolasyon | ✅ | 27 profil FIXTURE hattı: 489,7 sn, azami RSS 588 MB, CPU 568,6 sn (izole venv, üretim sunucusu değil); artefakt 3,4 MB, önbellek 2,6 MB |

## G. Gerçek eğitim hatalarının kapatılması (Kaggle) — ayrıntı: `kaggle_egitim_duzeltme.md`

| # | Konu | Durum | Kanıt |
|---|---|---|---|
| G-1 | `cannot pickle 'module' object` kök nedeni (adaptör modül tutuyordu) | Düzeltildi | `ml_adaptor` + `test_v8_kaggle_fix::KokNeden` |
| G-2 | BTC HL_001, SOL HL_001/005/030 yeniden eğitim | Kod hazır; gerçek veri Kaggle'da | `kaggle_egitim.py`, Notebook |
| G-3 | LightGBM/XGBoost/River/sklearn kaydet-yükle-tahmin eşitliği; modül koruması | Test edildi | `RunnerYamasi`, `ModelPaketi` |
| G-4 | 4 CPU / 30 GiB yalıtımı; sunucu yalnız hafif çıkarım | Test edildi | `RLIMIT_AS` işçi başına; `sinirli_tahmin` `agir == []` |
| G-5 | 60/120/180/240 dk örneklem (eşik ≥ 100 düşürülmedi) | Analiz edildi | `veri_kapsami.orneklem` |
| G-6 | 323.903 açıklaması; +104 gün bağımsızlığı bozmayan veri | Analiz edildi | `veri_kapsami.kapsam` |
| G-7 | 12 aday → 121 nedensel kart, veri güdümlü aile (kopya ≠ aile) | Bağlandı | `havuz_ozellik`, `profil_yarisi(havuz=True)` |
| G-8 | Optuna kontrol noktası; başarılı iş tekrarlanmaz | Test edildi | `OptunaKontrolNoktasi`, `kontrol.sqlite`, `--atla` |
| G-9 | Scalping: yön ön eğitimi ↔ maliyet doğrulaması ayrı; maliyet kanıtı yoksa PAPER yok | Uygulandı | `scalping_asamalari`, `durum_belirle(maliyet_kaniti)` |
| G-10 | BTC/USD perp veriyle eğitilmez | Uygulandı | `manifest_hakki` |
| G-11 | Android'e aktarılabilir sürümlü artefakt `nexora-model/1` + Kotlin değerlendirici | Uygulandı; Python↔Kotlin fark ≤ 4,4e-16 | `model_paketi`, `NexoraModel.kt`, `android/esitlik` |
| G-12 | Paralel Optuna şema yarışı (`alembic_version UNIQUE`) | Bulundu + düzeltildi | `egitim.optuna_deposu` |

## C. Bugünkü durum

- Yeni motor kurulu ve gölgede ölçer; **PAPER pozisyon açmaz**, çünkü karnede kanıtlı hücre yok (E-1…E-4). Bu tasarım gereğidir.
- Sentetik veriyle üretilen hiçbir sayı performans kanıtı değildir; testler yalnız mekanizmayı sınar.

## D. Çalıştırılan testler (yalnız etkilenenler)

| Ortam | Kapsam | Sonuç |
|---|---|---|
| Sistem Python 3.13.18 (ML kütüphanesi yok) | Değişen modülleri içe aktaran 21 eski dosya + tüm `test_v8_*.py` (yeni `test_v8_scalp_perp.py` dahil) | **355 geçti, 8 atlandı, 0 başarısız** (atlananlar: ML kütüphanesi yok) |
| İzole venv (4 kütüphane kurulu) | tüm `test_v8_*.py` | **143 geçti, 2 atlandı, 0 başarısız** (atlananlar: "kurulu değil" güvenli hata yolları) |
| Sistem Python (27 motor görevi, 38dcc71) | `nexora.v8` / `havuz_ekran` / `v8_ajan` içe aktaran 12 dosya (yeni `test_v8_motor27.py` dahil) | **158 geçti, 10 atlandı, 0 başarısız** |
| İzole venv (+ duckdb 2.0.1) | aynı 12 dosya | **166 geçti, 2 atlandı, 0 başarısız** |
| Sistem Python | `scalp_takip` içe aktaran 3 dosya (canlı L2 testi dahil) | **77 geçti, 1 atlandı, 0 başarısız** |

## E. Kalan engeller

| Kod | Engel | Tür | Giderme yolu |
|---|---|---|---|
| E-1 | HL hesap ücret kademesi doğrulanmadı (taker %0,045 varsayım); resmi ücret sayfası bu oturumdan erişilemedi | veri / ağ | Sahip HL ücret kademesini belgelerse `UCRET_DOGRULANDI=True`; `veri/hl_ucret_<tarih>.json` güncellenir |
| E-2 | HL API verisinin model eğitimi için kullanım hakkı hukuken doğrulanmadı | hukuk / veri | Şartların sahip/hukuk onayı → `VeriHakki(dogrulandi=True, dogrulayan=…)` |
| E-3 | ~~Lab'da tarihsel BBO / L2 defter yok~~ → Hydromancer `orderbooks_perps` (2025-12-15+) ile spread/kayma ölçümü eklendi (`maliyet_kaniti.py`); fonlama oranı geçmişi kaynakta yok | veri | Fonlama: HL `fundingHistory` kullanım hakkı doğrulanıp eklenirse ya da gölgede biriktikçe |
| E-4 | Yeni bağımsız test penceresi henüz yok (dondurmadan sonra yeterli süre geçmedi) | zaman | Strateji dondurulduktan sonraki ilk temiz takvim penceresi |
| E-5 | ~~Canlı gölge `l2Book` almıyor~~ → kod eklendi (F-16); canlı ölçüm sunucu yeniden başlatılıp gölge biriktikçe | teknik | sunucu sürümü güncellenince |
| E-6 | Android SDK yerelde yok → derleme GitHub Actions `APK Derle` ile doğrulanır | ortam | CI sonucu teslim paketinde |
| E-7 | 120/180/240 dk profiller canlıda 64 bar ısınma bekler (≈ 5–11 gün); tohumlama sınırlı | teknik | HL native aralık mumlarıyla tohumlama (180 = 3 × 1 sa) |
| E-8 | Fiat BTC/USD hedefi, BTC perp ikinci kör blok (önceki matris) | veri | değişmedi |
| E-9 | Dot ham arşivi (1.576.425 mum) erişilebilir değil; kullanım hakkı belgesi yok | veri / hukuk | Arşiv + hak belgesi veri klasörüne `V8_MANIFEST.json` `kullanim_hakki` ile konursa `python3 backend/v8_ajan.py --master --yaris --veri <klasör> --cikti <çıktı>` |
| E-10 | Çıkış vekili HL / Binance / Coinbase uçlarını engelliyor | ortam | Ortam ağ izin listesi (kullanıcı onayı) — hak doğrulaması yine gerekli |
| E-11 | Yeni bağımsız test penceresi yok → gerçek veriyle eğitilse bile VALIDATION_PENDING | zaman | dondurma sonrası temiz pencere |
| E-12 | `NEXORA_CHECKPOINT.zip` ve `research_runner.py` bu oturumdan erişilemedi (Drive 10 MB sınırı) | erişim | Notebook checkpoint'i Kaggle'da salt-okunur envanterler; yama kaynağı görmeden uygulanır |
| E-13 | Scalping fonlama maliyeti kanıtsız (Reservoir'da oran yok) → scalping PAPER kapısı kapalı | veri | Hak doğrulanmış fonlama oranı kaynağı |
