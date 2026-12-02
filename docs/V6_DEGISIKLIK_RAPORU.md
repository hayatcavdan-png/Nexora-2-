# NEXORA AI 6.0 — Değişiklik Raporu (02.12.2026)

Sahibin onayladığı tasarım görseline göre Android uygulamasının görsel yeniden tasarımı ve bunu besleyen sunucu verileri.
Tüm hesaplar **PAPER** (sanal). Gerçek işlem modu açılmadı. Bot algoritmaları, cüzdan keşif algoritması ve risk
parametreleri değiştirilmedi. Veritabanı sıfırlanmadı, işlem geçmişi silinmedi.

## Geri dönüş noktası

- **`yedek-v5.38.0` dalı** (commit `5f3eddd`): 6.0 öncesindeki son çalışan sürüm.
- Sunucuyu 5.38'e döndürmek için:
  `cd /opt/nexora && sudo git fetch origin && sudo git checkout 5f3eddd && sudo bash deploy/guncelle.sh`.
  `guncelle.sh` `origin/main`'i çektiği için kalıcı geri dönüşte 6.0 değişikliğinin `main`'den geri alınması gerekir.
- Uygulama için 5.38.0 APK'sını yeniden kurun (aynı imza: üzerine kurulur).
- 6.0'da yeni eklenen veritabanı alanları: `hlp_durum`'da `durduruldu`, `v2_durum`'da `durduruldu`.
  Bunlar yalnızca anahtar–değer satırlarıdır; eski sürüm bu satırları görmez ve yok sayar.

## Sunucu

| Uç | Kim | Ne |
|---|---|---|
| `GET /operasyon` | kurucu | Özet kartları, üç grubun metrikleri, sermaye dağılımı, risk özeti, keşif, servisler, CPU/RAM/disk, üyeler, aşamalar. Her bölüm ayrı korunur. |
| `GET /grup?kod=solana\|hl\|btc` | kurucu; üye yalnızca kendi `solana` hesabını görür | Grup işlem merkezi: 1G/7G/30G/90G/Tümü değer serisi, açık ve kapanan işlemler, ayarlar. |
| `POST /grup/durdur`, `/grup/baslat` `{kod}` | kurucu | Grup başına ya da `hepsi`. Yanıt, durumu veritabanından geri okur. |
| `GET /uyeler` | kurucu | Üye listesi. E-posta maskeli; parola, oturum ve anahtar bilgisi verilmez. |

**Durdurma kapısı (Hyperliquid ve BTC, yeni):** Durdurulan grup yalnızca **yeni pozisyon açmaz**. Açık pozisyonlar
kapatılmaz. Hyperliquid'de kapanış, tasfiye ve fonlama aynen sürer. BTC'de riski azaltan satış yapılmaya devam eder.
Solana'da mevcut acil durdurma bayrağı kullanılır.

**Risk skoru (0–100), yalnızca ölçülen bileşenlerden:**

- **Solana:** günlük zarar sınırının kullanılan payı ile açık pozisyon payının toplam risk sınırına oranından büyük olanı.
- **Hyperliquid:** kullanılan teminatın izin verilen en fazla teminata oranı.
- **BTC:** BTC'deki pay × (oynaklık / %45 hedef).
- **Genel skor:** grup skorlarının grup değerleriyle ağırlıklı ortalaması.
- **Eşikler:** 0–34 düşük, 35–59 orta, 60–79 yüksek, 80 ve üstü kritik.

Formül `/operasyon` yanıtındaki `risk.aciklama` alanında da yazılıdır.

**Ölçümler (sahte değer yok):**

- **CPU/RAM/disk ve çalışma süresi:** `/proc` ve disk kullanımından okunur.
- **Veritabanı gecikmesi:** gerçek sorgu süresi.
- **Hyperliquid veri bağlantısı:** son başarılı yanıt, istek süresi ve son hata.
- **Solana takip:** kalp atışı yaşı.
- **BTC motoru:** son karar zamanı.

Okunamayan değer `null` döner; uygulama bunu "Veri alınamadı" ya da "—" olarak gösterir.

### Cüzdan ekranı: zaman aşımı ve "0 cüzdan" sorunu

**Kök neden:** `/kopya-ozet` (üyelerin "Cüzdanlar" ekranı) ve `/cuzdanlar` her istekte tam raporu önbelleksiz yeniden
hesaplıyordu (`build_report` ve cüzdan başına analiz geçmişi). Büyük defterde bu, telefonun 25 sn'lik zaman aşımını aştı.
Ayrıca uygulama, başarısız yanıtta özet kutusunu boşaltıyordu.

**Çözüm:**

- Sunucu tarafında arka plan önbelleği (`nexora/arka_onbellek.py`): değer bayatlayınca eski değer hemen döner, yenisi
  ayrı iş parçacığında hesaplanır. İlk hesap 8 sn'yi aşarsa yanıt `hazirlaniyor` olur. Önbellek sunucu açılışında ısıtılır.
- Uygulama tarafında `hazirlaniyor` yanıtında önceki liste korunur ve yeni ekran yükleyicisi (`V6Veri.kt`) devreye girer:
  - başarısız istek sıfır gösterilmez;
  - son iyi veri zamanıyla ekranda kalır;
  - hata olursa bekleme süresi ikiye katlanır (en çok 2 dk);
  - sonsuz döner yükleme yerine iskelet ve Yenile düğmesi gösterilir.

## Uygulama 6.0.0

- **Tasarım sistemi** (`V6Tasarim.kt`):
  - yeni palet (zemin `#030712`, kart `#10182F`, neon mor/pembe/mavi/turkuaz, pozitif `#00F58A`, negatif `#FF4567`, altın `#FFB800`);
  - cam kartlar ve kontrollü neon parıltı;
  - grup kimlikleri: Solana mor+turkuaz, Hyperliquid zümrüt+turkuaz, BTC altın+turuncu;
  - çizilmiş vektör ikonlar ve grup logoları;
  - etkileşimli grafik (dokun/sürükle ile tarih ve değer), halka grafik, yarım daire risk göstergesi, CPU/RAM/disk halkaları, iskelet.
- **Özgün robot maskot** (`V6Robot.kt`): vektör çizim, holografik analiz ekranları. Yavaş süzülme ve göz kırpma
  animasyonu düşük maliyetlidir; "Animasyonları azalt" ayarı açıkken durur.
- **İki bağımsız arayüz** (`V6Menu.kt`):
  - **Yönetici alt menüsü:** Kontrol Paneli · İşlem Grupları · (NEXORA AI) · Raporlar · Ayarlar.
  - **Üye alt menüsü:** Ana Sayfa · İşlem Grupları · (NEXORA AI) · İşlemler · Profil.
  - Ortada büyük dairesel NEXORA düğmesi vardır. Solana, Hyperliquid ve BTC için alt menüde ayrı düğme yoktur.
  - Kurucu, başlıktaki "YÖNETİCİ MODU" hapıyla üye görünümüne geçer, "Yönetici" düğmesiyle geri döner.
  - Yetki sunucuda denetlenir.
- **Yönetici Operasyon Merkezi** (`V6Yonetici.kt`):
  - başlık ve özet kartları;
  - yatay kayan modül menüsü (Genel Bakış, Bot Yönetimi, İşlem Grupları, Keşif & Analiz, Sistem, Üyeler, Geliştirme);
  - üç grup kartı;
  - Bot Kontrol Merkezi (Tümünü Başlat / Tümünü Durdur / Acil Durdurma; onaylı ve sunucu onaylı);
  - sermaye dağılımı, risk yönetimi, cüzdan keşfi, AI analiz merkezi;
  - sistem ve sunucu durumu, üye yönetimi, geliştirme ve aşamalar, canlı sistem teşhisi.
  - Geniş ekranda kartlar iki sütuna geçer.
- **Üye ana ekranı** (`V6Uye.kt`):
  - portföy kartı (1G/7G/30G/90G/Tümü, dokunarak değer);
  - üç grup kartı (üyede HL ve BTC kilitli);
  - bildirimler ve risk uyarıları;
  - açık ve son kapanan işlemler, kopyalanan trader'lar, 7 günlük kazanç geçmişi;
  - NEXORA AI piyasa özeti (kaynak ve zamanıyla).
- **İşlem grupları** (`V6Gruplar.kt`): merkez ekran ve her grup için ayrı işlem merkezi.
  - **Ölçümler:** sermaye, kullanılabilir, pozisyonlarda, gerçekleşen/gerçekleşmemiş K/Z, gün/hafta/ay, açık/kapanan,
    başarı, maks. düşüş, risk, sinyal, takip, veri güncelliği.
  - **İşlem kartları:** giriş, güncel/çıkış, büyüklük, süre, neden, kaynak.
  - **Grup başına Başlat/Durdur.**
  - **Mevcut uzman ekranları:** Hyperliquid Trader Laboratuvarı, BTC Motoru.
- **NEXORA AI Analiz Merkezi** (`V6Ai.kt`): piyasa rejimi ve trend, Trader DNA, cüzdan analizi, token skoru,
  risk analizi, bot performans analizi, günlük sistem değerlendirmesi.
  - Solana / Hyperliquid / BTC filtresi vardır.
  - Her kartta kaynak ve zaman yazar.
  - Anormal işlem tespiti "henüz yok" olarak işaretlidir.
- **Raporlar ve Üyeler** (`V6Rapor.kt`):
  - **Raporlar:** günlük/haftalık/aylık getiri, maks. düşüş, kapanan işlem sayısı, etkileşimli grafik, grup bazlı tablo.
    Altında mevcut ayrıntılı rapor ve teşhis kartı yer alır.
  - **Üyeler:** sayılar, maskeli liste, arama ve filtre.
- **Mevcut ekranlar korunur:** kâr faktörü, ücretler, Karne, Keşfet, Bot, Sistem, Yol haritası, Hesabım ve Ayarlar
  6.0 paletiyle aynen çalışır.

## Test sonuçları

- **Sunucu:** `python3 -m unittest discover -s tests` → **798 test geçti**. Bunların 16'sı yeni eklenen `test_operasyon` testleridir:
  - değer eğrisi, dönem, maks. düşüş;
  - grup metrikleri;
  - risk ve sermaye;
  - HL ve BTC durdurma kapıları (yeni pozisyon açılmaz, açık pozisyon kapanır);
  - sistem ölçümü;
  - üyeler ve maskeleme;
  - aşamalar ve keşif;
  - arka plan önbelleği;
  - sunucu uçları ve yetkiler (üye 403, anahtarsız 401).
- **Arayüz derleme:** yeni Kotlin dosyaları Compose Desktop düzeneğinde derlendi ve ekranları çizildi.
  Gerçek Android derlemesi GitHub Actions'taki APK işinde yapılır.

## Ekran görüntüleri

`docs/v6/` klasöründedir. **ÖRNEK VERİ** ile çizildiler: geçici veritabanları gerçek sunucu kodundan geçirildi.
Sayılar uydurmadır ve yalnızca düzeni göstermek içindir; uygulamaya girmez. Görüntüler masaüstü Compose ile çizildi.
Telefonda yazı tipi ve kenar yumuşatma çok küçük farklar gösterebilir.

| Dosya | Ekran |
|---|---|
| `yonetici_ilk.jpg`, `yonetici_tam.jpg` | Yönetici Operasyon Merkezi (ilk ekran / tüm sayfa) |
| `uye_ilk.jpg`, `uye_tam.jpg` | Üye ana ekranı |
| `gruplar.jpg`, `uye_gruplar.jpg` | İşlem Grupları merkezi (yönetici / üye) |
| `grup_solana.jpg`, `grup_hl.jpg`, `grup_btc.jpg` | Grup işlem merkezleri |
| `ai_yonetici.jpg` | NEXORA AI Analiz Merkezi |
| `raporlar.jpg`, `uyeler.jpg` | Raporlar, Üye Yönetimi |

## Tamamlanamayan ya da sunucu güncellemesi gerektiren işlevler

1. **Sunucu güncellemesi şart:** `sudo bash /opt/nexora/deploy/guncelle.sh`. Güncellenmeyen sunucuda:
   - Yönetici paneli "Sunucu 6.0 öncesi sürümde" uyarısı gösterir.
   - Grup ekranları "sunucu güncel değil" der.
   - Üye ana ekranı `/komuta` ile çalışır; grafik ve işlem listeleri `/grup` gelince dolar.
2. **Sermaye dağılımı ayarı yok.** Pay, grupların şu anki değerinden hesaplanır. Görseldeki %50/%30/%20 uygulanmadı.
3. **Paket/abonelik sistemi yok.** Rol değiştirme ve hesap kapatma uygulamadan yapılmaz; liste salt okunurdur.
4. **Anormal işlem tespiti yok.** Kartta "henüz yok" yazar.
5. **Hyperliquid ve BTC grupları üye hesaplarına açık değil.** Üyede bu kartlar kilitli görünür.
6. **Solana pozisyonlarında "kalan süre" yok**, çünkü süre tabanlı çıkış kuralı yok.
7. **"Acil Durdurma" ile "Tümünü Durdur" aynı sunucu işlemini yapar:** üç grupta yeni pozisyon açılışı durur.
   Açık pozisyonları zorla kapatan bir komut bilinçli olarak eklenmedi. Onay penceresi bunu açıkça yazar.
8. **Grup bazlı kâr faktörü ve komisyon ayrımı** yalnızca Solana'nın mevcut ayrıntılı raporundadır.
9. **Bildirim zili ayrı bir bildirim merkezi açmaz.** Yöneticide Raporlar'a, üyede İşlemler'e gider; uyarılar ana ekrandaki kartta görünür.
10. **Ekran görüntüleri gerçek telefondan değil.** Kurulumdan sonra telefonda kontrol edilmeli.

## Düzeltme

5.38 notlarında BTC kartındaki çizgi için "son 2 saat" yazmıştım. Doğrusu **son 24 saatin saatlik kapanışları**
(Hyperliquid 1 saatlik mumlar). `asamalar.json` düzeltildi.
