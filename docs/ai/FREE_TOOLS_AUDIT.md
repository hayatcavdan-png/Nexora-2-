# Ücretsiz araç denetimi (Aşama 02)

Tarih: 05.12.2026. Sürüm, lisans, son yayın tarihi ve paket boyutu PyPI'dan alındı. Lisansı metadata'da olmayan üç paketin (LightGBM, TA-Lib, VectorBT) lisans dosyası, indirilen paketin içinden okundu.

RAM, CPU ve disk değerleri bu laboratuvar ortamında ölçüldü (Python 3.13, 4 çekirdek).

## Sonuç

| Karar | Paketler |
|---|---|
| **Laboratuvara kuruldu** (sürüm sabit, `backend/requirements-lab.txt`) | NumPy, Pandas, SciPy, scikit-learn, LightGBM, Optuna |
| **Kurulmadı** | XGBoost, River, TA-Lib, VectorBT, CCXT, MLflow, Ollama, DuckDB, Polars, SHAP, APScheduler, LangGraph |
| **Üretim sunucusuna eklenen** | **Hiçbiri.** `requirements.txt` değişmedi |

Üretimde neden paket yok?
- LightGBM'i içe aktarmak tek başına ≈ 134 MB RAM tutuyor. scikit-learn ≈ 126–140 MB, SciPy ≈ 86 MB.
- Sunucunun kapasitesi bilinmiyor; taşıma belgesi 1 GB RAM'lik sunucuyu yeterli sayıyor.
- Bu yüzden eğitilen modeller (lojistik ağırlıklar, karar ağaçları, kalibrasyon tablosu) JSON olarak dışa aktarılır ve sunucuda saf Python'la değerlendirilir.
- Değerlendiricinin laboratuvar modeliyle aynı sonucu verdiği testle denetlenir.

## Ölçümler

### İçe aktarma belleği (RSS artışı)

| Modül | RAM | Süre |
|---|---|---|
| numpy | +17 MB | 0,06 sn |
| pandas | +54 MB | 0,19 sn |
| scipy.stats | +86 MB | 0,47 sn |
| sklearn.linear_model | +140 MB | 0,79 sn |
| lightgbm | +134 MB | 0,70 sn |
| optuna | +30 MB | 0,12 sn |

### Eğitim maliyeti (500.000 satır × 121 özellik, 4 çekirdek)

| İş | Süre |
|---|---|
| LightGBM, 200 ağaç | 19,1 sn |
| Lojistik regresyon | 0,2 sn |
| İzotonik kalibrasyon | 1,4 sn |
| Optuna 200 deneme (örnekleyici yükü) | 0,3 sn |
| LightGBM tek karar | ≈ 0,02 ms |

Tepe bellek: 851 MB.

### Kurulu boyut

| Paket | Disk |
|---|---|
| scikit-learn | 33 MB |
| SciPy | 92 MB |
| LightGBM | 10 MB |
| Optuna | 4 MB (+ SQLAlchemy 22 MB, Alembic 3 MB) |

## Paket paket değerlendirme

| Paket | Sürüm (son yayın) | Lisans | Paket | Fayda | Karar |
|---|---|---|---|---|---|
| NumPy | 2.5.3 kurulu (2.5.5, 15.11.2026) | BSD-3 | 15,7 MB | Bütün laboratuvar hesapları | Laboratuvarda var |
| Pandas | 3.0.5 kurulu (3.1.2, 30.11.2026) | BSD-3 | 12,0 MB | CSV / zip okuma | Laboratuvarda var |
| SciPy | 1.18.1 (21.08.2026) | BSD-3 | 35,3 MB | İstatistik testleri; scikit-learn'ün zorunlu bağımlılığı | **Laboratuvar** |
| scikit-learn | 1.9.1 (10.09.2026) | BSD-3 | 9,2 MB | Lojistik regresyon, izotonik / Platt kalibrasyonu, Brier ve log-loss | **Laboratuvar** |
| LightGBM | 4.7.0 (18.07.2026) | MIT (lisans dosyası) | 3,5 MB | Doğrusal olmayan etkileşimleri yakalayan challenger modeli. Ağaçlar JSON'a aktarılabilir; yerleşik ağaç SHAP katkısı (`pred_contrib`) var | **Laboratuvar** |
| Optuna | 5.1.0 (16.11.2026) | MIT | 0,4 MB | Bayes / TPE parametre araması, erken budama, kaldığı yerden devam (SQLite) | **Laboratuvar** |
| XGBoost | 3.4.1 (15.08.2026) | Apache-2.0 | 57,6 MB | LightGBM ile aynı işi yapar | Kurulmadı (tekrar; büyük) |
| River | 0.27.0 (13.11.2026) | BSD-3 | 2,8 MB | Çevrimiçi öğrenme | Kurulmadı. Model her yeni veriyle kendini güncellerse doğrulama kapısı atlanır. Sürekli öğrenme, doğrulamalı yeniden eğitimle yapılacak |
| TA-Lib | 0.8.4 (05.12.2026) | BSD-2 (lisans dosyası) | 5,6 MB | Hazır göstergeler | Kurulmadı. Göstergelerimiz kendi kodumuzda ve bağımsız referans testleriyle doğrulanmış. TA-Lib eklemek ikinci bir hesap yolu açar ve canlı ile laboratuvar arasında fark riski doğurur |
| VectorBT | 1.2.2 (28.11.2026) | **Apache 2.0 + Commons Clause** (lisans dosyası) | 0,5 MB (+12 bağımlılık, numba dahil) | Hızlı backtest | **Kurulmadı: lisans uyumsuz.** Commons Clause yazılımın "satılmasını" yasaklıyor; NEXORA'nın ücretli üyelik planı var |
| CCXT | 4.5.96 (04.12.2026) | MIT | 7,0 MB | Çok borsalı API | Kurulmadı. Yalnız iki herkese açık uç nokta (Hyperliquid, Binance) kullanılıyor. CCXT emir gönderme yolları da taşıyor; gereksiz yüzey |
| MLflow | 3.18.0 (03.11.2026) | Apache-2.0 | 12,6 MB (+12 bağımlılık) | Deney ve model kaydı | Kurulmadı. Ayrı bir sunucu süreci ister. Model sürümleri JSON kayıt defteri ve git ile tutuluyor |
| Ollama | 0.6.5 istemci (03.12.2026) | MIT | — | Yerel büyük dil modeli | Kurulmadı. Modeller GB'larca RAM ister; sayısal karar için gerekmiyor |
| DuckDB | 2.0.1 (20.11.2026) | MIT | 24,9 MB | SQL analitik | Kurulmadı. Veri numpy dizilerinde; şimdilik ölçülebilir fayda yok |
| Polars | 2.2.0 (24.11.2026) | MIT | 1,0 MB (+çekirdek) | Hızlı tablo işleme | Kurulmadı. Pandas ve numpy yetiyor |
| SHAP | 0.54.1 (16.10.2026) | MIT | 0,6 MB (+8 bağımlılık) | Model açıklaması | Kurulmadı. LightGBM'in yerleşik `pred_contrib` çıktısı aynı ağaç SHAP değerlerini veriyor |
| APScheduler | 3.11.3 (28.06.2026) | MIT | 0,1 MB | Zamanlayıcı | Kurulmadı. systemd zamanlayıcıları kullanılıyor (11 birim) |
| LangGraph | 1.2.25 (01.12.2026) | MIT | 0,3 MB (+6 bağımlılık) | Dil modeli ajan akışları | Kurulmadı. Orkestratör deterministik Python ile kuruluyor; ajanlar dil modeli çağırmıyor |

Güvenlik: kurulan dört paket ve bağımlılıkları PyPI'dan sabit sürümle alındı. Hiçbiri ağ servisi açmıyor.

Optuna'nın SQLite deney kaydı yalnız laboratuvar dizininde tutulur.

## Ücretsiz veri kaynakları (Aşama 00'da yoklandı)

| Kaynak | İçerik | Kullanım |
|---|---|---|
| Binance `data.binance.vision` | 1 dk mum (alıcı hacmi dahil), 5 dk Open Interest ve long/short oranları, funding, emir defteri derinliği, BTC 2017'den bu yana | Laboratuvar |
| Hyperliquid info API | Mum (en çok 5000), funding geçmişi, anlık Open Interest ve emir defteri | Laboratuvar (funding) ve canlı |
| Geçmiş likidasyon | **Ücretsiz kaynak bulunamadı** | Yalnız canlıda toplanabilir |

Ücretli API, abonelik ya da sunucu kullanılmadı.

Bu oturumda bağlı RunPod (ücretli GPU) kullanılmadı. Kullanılması sahibinin ayrıca onayını gerektirir. Şu anki modeller için GPU gerekmiyor: 500 bin satırlık LightGBM eğitimi 4 çekirdekte 19 sn sürüyor.
