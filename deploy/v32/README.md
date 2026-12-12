# NEXORA V32 — Dağıtım, yedek, tek aktif sunucu ve geri alma paketi

**HAZIRLANDI, ÇALIŞTIRILMADI.** Bu paketteki hiçbir komut V31'de sunucuda çalıştırılmadı. Tüm betikler varsayılan
olarak **kuru çalışma** yapar (yalnız ne yapılacağını yazdırır); değişiklik yalnız `--uygula` ile yapılır.
**Hiçbir betik servis başlatmaz, enable etmez, unmask etmez** (testle zorlanır: `test_v31_v32_paket.py`).
Kum havuzu testleri: `test_v31_v32_paket.py` 33/33 (sahte systemctl/pgrep/journalctl/id; gerçek sunucu yok).

| Betik | Nerede | Ne yapar |
|---|---|---|
| `00_onkontrol.sh` | her iki makine | SALT OKUNUR. Birimler, süreçler, tekil kilitler, AKTIF_SUNUCU işareti, robot DB sahibi/izni, sunucu ReadWritePaths, `NEXORA_BBO_OBSERVE=1`, `journalctl --grep`. Çıkış 0 TEMIZ · 3 IKINCI_ORNEK_RISKI · 5 SOZLESME_EKSIK · 2 araç eksik |
| `01_yedek.sh` | YENİ makine | SQLite backup API ile robot DB kopyası, kod ve birim arşivi, kopya üzerinde `robot_defter_denetim.py`, hepsi SHA256SUMS'ta. Çıkış 0 TUTARLI · 6 KANIT_YOK (boş defter dahil) · 4 TUTARSIZ/hata |
| `02_dagit.sh <paket> <sha256> <yedek>` | YENİ makine | Paket SHA'sını ve yedeğin SHA256SUMS'unu doğrular; defter TUTARLI değilse durur (KANIT_YOK yalnız `--kanitsiz-defter-kabul`); V22 `GELECEK_TOLERANS_SN` kilidi yoksa veya pakette DB varsa reddeder; kodu kopyalar; `dropin/` eklerini kurar; `daemon-reload`; işaret `AKTIF <makine>` |
| `03_eski_sunucu_kapat.sh <makine_adı>` | ESKİ makine | 5 birimi stop + disable + mask (mask/eksik birim hatası UYARI); tümü kapalı DOĞRULANIRSA işaret `DEVREDILDI` |
| `09_geri_al.sh <yedek> [--db-geri-yukle]` | YENİ makine | stop + disable; drop-in'leri kaldırır; kodu yedekten açar (servis DB'lerinin üzerine yazmaz); robot DB yalnız `--db-geri-yukle` ile ve yalnız TUTARLI yedekten; canlı DB ve -wal/-shm kenara taşınır, silinmez |
| `robot_defter_denetim.py <kopya>` | herhangi | `mode=ro`; TUTARLI 0 · TUTARSIZ 1 · KANIT_YOK 2. **nc_trade=0 başarı kanıtı değildir.** |

Yollar ortam değişkeniyle değiştirilebilir: `NEXORA_KOK`, `NEXORA_ROBOT_DIZIN`, `NEXORA_SYSTEMD_DIZIN`,
`NEXORA_YEDEK_KOK`, `NEXORA_ENV_DOSYASI`, `NEXORA_PROXY_UID` (997), `NEXORA_SUNUCU_KULLANICI` (nexora).

## Sıra (yalnız sahibi onayıyla, bakım penceresinde)

1. ESKİ makinede: `bash 00_onkontrol.sh` → sonra `bash 03_eski_sunucu_kapat.sh "$(hostname -s)"` (kuru) → çıktıyı oku → `--uygula`.
   Robot DB'si yeni makineye taşınıyorsa `DEVREDILDI` işareti DB ile birlikte taşınır.
2. YENİ makinede: `bash 00_onkontrol.sh` → 0 veya 5 olmalı. 3 ise DUR.
3. `bash 01_yedek.sh` (kuru) → `bash 01_yedek.sh --uygula` → çıkış 0 ve `DEFTER_DENETIMI TUTARLI`.
4. Paket: depodan `git archive --format=tar.gz -o nexora-v32.tar.gz <commit> backend` ve `sha256sum`.
5. `bash 02_dagit.sh nexora-v32.tar.gz <sha256> /var/backups/nexora/v32-<zaman>` (kuru) → `--uygula`.
6. `bash 00_onkontrol.sh` **0 (TEMIZ)** olmadan hiçbir servis başlatılmaz. Başlatma bu paketin parçası değildir;
   ayrı, elle ve sahibinin açık onayıyla yapılır. PAPER/gerçek emir etkinleştirmesi YOKTUR.
7. Sorun olursa: `bash 09_geri_al.sh /var/backups/nexora/v32-<zaman>` (kuru) → `--uygula`.

## Tek aktif sunucu garantisi (katmanlar)
- Aynı makine: oneshot birim + `flock -n -E 75` drop-in'leri (sunucu/scalp/hl/robot-proxy); elle başlatılan süreç
  `00_onkontrol` süreç taramasıyla yakalanır.
- Makineler arası: `AKTIF_SUNUCU` işareti robot DB dizininde; başka makinede `AKTIF` görülürse tüm adımlar durur.
  ESKİ makinede birimler disable + `mask` edilir; mask, birim dosyası /etc altında gerçek dosyaysa başarısız olabilir
  (dosya silinmez); bu durumda güvence disable + kapalılık doğrulamasıdır.
- SINIR: iki makine farklı DB kopyalarıyla çalışırsa işaret bunu göremez; eski makinede `03` uygulanmadan yeni
  makinede başlatma yapılmamalıdır (insan prosedürü).

## Bilinen koşullar (üretimde doğrulanmalı)
- `nexora-sunucu` robot DB'ye yazabilmeli: `dropin/nexora-sunucu.service__20-robot-db.conf` + sunucu uid = proxy uid
  (997). Aksi halde `/nexora-robot` başlat/durdur 503 döner (fail-closed, emir yok).
- `nexora-scalp` ortamında `NEXORA_BBO_OBSERVE=1` olmalı; yoksa gözlem yok, robot hiç taze olmaz (fail-closed).
- `journalctl --grep` pcre2 desteği gerektirir.
- Geri almada `tar` yeni eklenen dosyaları silmez (eski kod onları kullanmaz).
