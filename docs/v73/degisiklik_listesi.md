# 7.3 Scalping AI Master Robot: değişiklik listesi

Dal: `scalp-master` · Uygulama: 7.3.0 (versionCode 94) · Yalnızca Scalping grubu · PAPER (gerçek emir, borsa anahtarı ve gerçek para yok).

**Durum:** 05.12.2026'da sahibin onayıyla `main` dalına birleştirildi (#51). Üretim sunucusuna dağıtılmadı.

## 1. Önce: PR #46 (7.1) riskleri giderildi

| Risk (7.1) | Düzeltme |
|---|---|
| Vadesi geçen işlem 120 sn'ye kadar geç okunan güncel fiyatla sonuçlanıyordu | `scalp.py`: vade fiyatı yalnızca vadeden en çok 3 sn sonra okunmuşsa geçerli; değilse işlem iade (`VADE_TOLERANS_SN`) |
| Pocket Robot (5 sn ve 1 dk) kayıpta tutarı ×2,3 katlıyordu (martingale); kasa bitince yeni tur başlıyordu | `scalp_robot.py`: iki hesap da arşivde (`ARSIV`). Yeni oturum ve katlama adımı yok; açık kalan işlem kesin vadeyle (3 sn) sonuçlanır. **5 sn vade aktif seçimden çıkarıldı.** Geçmiş kayıtlar silinmedi |
| 7.1 motoru: işlem başı %2, 6 açık, günlük %10 | 7.1 motoru arşivde (yeni işlem açmaz). Yerine Master Robot'un Risk Koruyucusu geldi (aşağıda) |
| Servis her döngüde REST allMids sorguluyordu (hız sınırı ve bayat fiyat) | `scalp_takip.py`: WebSocket (trades + bbo). REST yalnızca açılışta / yeniden bağlanınca eksik mum ve saatte bir likidite için |

## 2. Yeni sunucu bileşenleri (`backend/`)

| Dosya | Ne yapar |
|---|---|
| `nexora/scalp_gosterge.py` | 30 göstergelik kütüphane (7 aile; yön kararında 5 bağımsız bileşen). Aynı ailedeki göstergeler tek kanıt sayılır (`aile_teyidi`). Verisi olmayan gösterge hesaplanmaz (OBI yalnızca canlı, karara girmez). İleriye bakma yok (testli) |
| `nexora/scalp_mum.py` | İşlem akışından 1 dk mum. 3/5 dk mumlar UTC sınırlarında birleştirilir. Eksik dakika "eksik mum" olarak işaretlenir |
| `nexora/scalp_strateji.py` | 10 uzman (Trend Master, Momentum Hunter, VWAP Sniper, Reversal Master, Breakout Hunter, Volume Intelligence, Order Flow Sniper, Squeeze Detector, Divergence Hunter, Adaptive AI Master) ve 4 ters yön gölge hipotezi |
| `nexora/scalp_motor.py` | Coin başına mum → gösterge → uzman oyları → karar |
| `nexora/scalp_master.py` | Master Robot. **Kesin vade:** giriş = karardan sonraki ilk orta fiyat (10 sn içinde gelmezse geçersiz). Vade fiyatı = vadeden önceki son fiyat; ≤ 30 sn yaşlı olmalı ve akış kesilmemiş olmalı, değilse iade. **Gölge hesap** her sinyali birim tutarla ölçer. **Aktif hesap** yalnızca karne onayı + karantina dışı + canlı gölge teyidi (≥ 100 işlem, ≥ başa baş) ile açar. Ayrıca Risk Koruyucu, saatlik değerlendirme, karantina ve AI Master gölge ağırlık terfisi buradadır |
| `nexora/scalp_lab.py`, `scalp_lab_uret.py`, `scalp_lab_analiz.py`, `scalp_lab_rapor.py` | Backtest laboratuvarı: 365 gün, zaman sıralı bölme, Holm, Wilson, walk-forward, rejim ve coin karnesi, kalibrasyon, Monte Carlo. Çıktısı `nexora/veri/scalp_karne.json` |
| `nexora/scalp_ekran.py` | Uygulamanın Scalping yanıtı: grup özeti, Master sekmeleri, 7.1 arşivi |
| `scalp_takip.py` | nexora-scalp servisi (WebSocket, likidite süzgeci, saat uyumu, nabız). `python scalp_takip.py rapor` karne ve hesap özetini yazar |

Sunucu optimizasyonu:

- SQLite: WAL, `sm_islem_durum` / `sm_islem_karar` indeksleri, `sm_saat` saatlik sayaçları (7 günlük karantina sorgusu tam tarama yapmaz), `sm_mum` önbelleği.
- Saklama: gölge satırı 14 gün, saatlik sayaç 30 gün.
- Fiyat güncellemesi bellekte tutulur; her tikte veritabanına yazılmaz.
- Servis ölçümü: 20 coinde RSS 49 MB (birim sınırı `MemoryMax=150M`).
- Detay yanıtı yaklaşık 37 KB (gzip).

## 3. Risk Koruyucu (model değiştiremez; sınırlar otomatik artmaz)

| Kural | 7.1 | 7.3 |
|---|---|---|
| İşlem başı tutar | %2 | **%0,5** (en az 1 $) |
| Açık işlem | 6 | **3**, coin başına **1** |
| Günlük zarar | %10 | **%3, açık riskler dahil** |
| Korelasyon | yok | ≥ 0,8 korelasyonlu coinlerde aynı yönde en çok 1 |
| Kayıp serisi | yok | art arda 3 kayıpta **15 dk** bekleme |
| Veri | — | bayat fiyat, eksik mum, akış kesintisi, saat sapması > 2 sn → işlem yok |
| Martingale / sıfırlama | Pocket Robot'ta vardı | **yok** (testli: kayıptan sonra tutar büyümez) |

Ayrıntı: [risk_raporu.md](risk_raporu.md).

## 4. Uygulama (Android 7.3.0)

- `V73Master.kt` (yeni) şu sekmeleri ekler:
  - Genel
  - Fırsat Radarı
  - Açık İşlemler
  - İşlem Geçmişi (aktif / gölge)
  - İndikatörler
  - Stratejiler
  - Yapay Zekâ Öğrenme
  - Risk ve Performans
  - 7.1 Arşivi
  - Havuz (kurucu)
  - Ayarlar
- Her sekmede **Tümü / 1 dk / 3 dk / 5 dk** süzgeci var. Alan yoksa "—" görünür; uydurma sayı yok.
- Sinyal skoru olasılık diye gösterilmez. Kalibre olasılık yalnızca onaylı hücrede görünür.
- Kısa vadede fiyat farkı görünsün diye fiyatlar 2–7 ondalıkla gösterilir. Giriş ve vade saniyesi de yazılır.
- Sunucu henüz 7.3 değilse Master sekmeleri "Sunucu 7.3'e güncellenmedi" kartını gösterir. Arşiv sekmesi eski yanıtla da çalışır.
- `V7Aurora.kt`: Scalping başlığı ("Master Robot · 1/3/5 dk · PAPER") ve sekmeleri güncellendi.
- `V71Scalp.kt`: kural notu 7.3 sınırlarına güncellendi.

Ekran görüntüleri: sunucu kod yolunun gerçek Binance verisiyle (01–03.12.2026, 8 coin) yeniden oynatılmasından üretilen yanıtla, masaüstü Compose düzeneğinde çizildi. Üstteki "ÖRNEK VERİ" etiketi bu yüzdendir.

| Sekme | Görüntü |
|---|---|
| Genel | [1_genel.jpg](1_genel.jpg) |
| Fırsat Radarı | [2_firsat_radari.jpg](2_firsat_radari.jpg) |
| Açık İşlemler | [3_acik_islemler.jpg](3_acik_islemler.jpg) |
| İşlem Geçmişi (gölge) | [4_islem_gecmisi_golge.jpg](4_islem_gecmisi_golge.jpg) |
| İndikatörler | [5_indikatorler.jpg](5_indikatorler.jpg) |
| Stratejiler | [6_stratejiler.jpg](6_stratejiler.jpg) |
| Yapay Zekâ Öğrenme | [7_yapay_zeka.jpg](7_yapay_zeka.jpg) |
| Risk ve Performans | [8_risk_performans.jpg](8_risk_performans.jpg) |
| 7.1 Arşivi | [9_arsiv_71.jpg](9_arsiv_71.jpg) |
| Eski sunucuda uyarı | [eski_sunucu_uyari.jpg](eski_sunucu_uyari.jpg) |
| Aktif işlem kartı düzeni | [onizleme_aktif_gecmis_yapay_karne.jpg](onizleme_aktif_gecmis_yapay_karne.jpg) |

Son satır yalnızca düzen önizlemesidir. Bir hücre yapay olarak onaylı sayılıp gölge teyit eşiği 0'a indirilerek üretildi. **Gerçek karne değildir; gerçek karnede onaylı hücre yoktur.**

## 5. Diğer motorların değişmediğinin kanıtı

`git diff --stat origin/main...scalp-master` 26 dosya gösterir. Scalping dışındaki dosyalarda değişen satırlar yalnızca Scalping dallarıdır:

| Dosya | Değişen kısım |
|---|---|
| `backend/server.py` | `_grup_tek`, `_grup_detay`, `_grup_kontrol` içindeki `kod == "scalp"` dalları (+13 −6) |
| `backend/nexora/operasyon.py` | `grup_scalp` → `scalp_ekran.grup`'a yönlendirme; eski gövde `grup_scalp_71` adıyla aynen korundu |
| `backend/tests/test_grup_tek.py`, `test_operasyon.py` | Testlere `SCALP_MASTER_DB` ortam değişkeni ve Scalping beklentileri |

Değişmeyen bileşenler:

- **Hiç dokunulmadı:** Solana motoru, BTC rejim motoru, Hyperliquid kopya / DNA, üyelik, güvenlik, scalper gölge havuzu (`scalp_havuz*`).
- **Yalnızca Scalping dalları değişti:** diğer `deploy/` birimleri ve diğer Android ekranları.

## 6. Testler (gerçekten çalıştırıldı)

```
cd backend && python3 -m pytest -q
897 passed, 8 subtests passed  (python3 -m unittest discover -s tests: Ran 897 tests, OK)
```

`tests/test_scalp_master.py` 32 test içerir:

- **Göstergeler:** referans değerler, aileler, ileriye bakma yok.
- **Mum birleştirme:** 1 dk mumdan 3/5 dk mum.
- **Uzmanlar.**
- **Kesin vade:** berabere, giriş zaman aşımı, bayat fiyat, kesik akış ve sessiz vade durumlarında iade.
- **Gölge ve aktif ayrımı.**
- **Risk Koruyucu:** her kural ayrı test edilir; martingale olmadığı ve sınırların değişmediği de denetlenir.
- **Öğrenme:** karantina, AI terfisi, saatlik değerlendirme.
- **Laboratuvar istatistikleri ve karne tutarlılığı.**
- **Servis:** sahte Hyperliquid ile likidite, geç mum ve arşiv sonuçlandırma.
- **Ekran yanıtı** ile **durdur / başlat**.

Android: CI (`APK Derle`) her gönderimde APK derler. Durum PR sayfasındadır.

## 7. Dağıtım (yapılmadı; denetim sonrası sahibin onayıyla)

Sunucuda `/opt/nexora/deploy/guncelle.sh`. Betik, testleri sunucuda çalıştırır ve servisleri yeniden başlatır. Ardından şu kontroller yapılır:

1. `journalctl -u nexora-scalp -n 50`: WebSocket bağlantısı, likidite tablosu, mum tohumlama.
2. `python3 scalp_takip.py rapor`: karne (onaylı 0 / 30) ve gölge sayaçları.
3. Uygulamada Scalping › Genel: "Veri sağlığı" ✓ ve son değerlendirme zamanı.

Mevcut `nexora_scalp.db` (7.1) silinmez ve arşiv olarak okunur. Master ayrı veritabanı (`nexora_scalp_master.db`) kullanır.

## 8. Yapılmayanlar ve açık konular

- Kârlılık garantisi yok. Backtestte onaylı strateji çıkmadı; aktif hesap işlem açmaz, gölge ölçüm sürer.
- Pocket Option ya da başka bir platforma bağlantı yok ve eklenmeyecek.
- Canlı gölge verisi sunucuda ancak dağıtımdan sonra birikmeye başlar. Karantina ve AI terfisi kararları için günler ya da haftalar gerekir.
- Backtestte 19 coin var (TON Hyperliquid'de listeden çıkarıldı). Canlı radar likidite süzgecinden geçen coinleri izler.
