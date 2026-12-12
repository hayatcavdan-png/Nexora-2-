#!/usr/bin/env bash
# V32 GERİ ALMA — birimleri durdur + disable, drop-in'leri kaldır, kodu yedekten geri koy. Servis BAŞLATMAZ.
# Kullanım: bash 09_geri_al.sh <yedek_dizini> [--db-geri-yukle] [--uygula]
# Robot DB YALNIZ --db-geri-yukle ile ve yalnız yedekteki denetim TUTARLI ise geri yüklenir; canlı DB ve -wal/-shm
# dosyaları silinmez, '.geri-alma-<zaman>' adıyla kenara taşınır. Servis veritabanlarının (*.db, *.sqlite3) üzerine
# kod geri alımında YAZILMAZ. Eksik birimler (not-found) geri almayı yarıda kesmez.
source "$(dirname "${BASH_SOURCE[0]}")/ortak.sh"
YEDEK="${1:-}"
{ [ -d "$YEDEK" ] && [ -f "$YEDEK/SHA256SUMS" ]; } || dur "kullanım: 09_geri_al.sh <yedek_dizini> [--db-geri-yukle] [--uygula]" 2
(cd "$YEDEK" && sha256sum -c --quiet SHA256SUMS) || dur "yedek bütünlüğü bozuk (SHA256SUMS)"
DB_GERI=0; for a in "$@"; do [ "$a" = "--db-geri-yukle" ] && DB_GERI=1; done
if [ "$DB_GERI" -eq 1 ] && [ "$(denetim_karari "$YEDEK/defter_denetim.json")" != "TUTARLI" ]; then
  dur "yedekteki defter TUTARLI değil: DB geri yüklenmez"
fi
for b in $BIRIMLER; do dene systemctl stop "$b"; done
for b in $BIRIMLER; do dene systemctl disable "$b"; done
for d in "$BURASI_DIZIN"/dropin/*.conf; do
  ad="$(basename "$d")"; calistir rm -f "$SYSTEMD_DIZIN/${ad%%__*}.d/${ad#*__}"
done
calistir systemctl daemon-reload
calistir tar -C "$(dirname "$KOK")" -xzf "$YEDEK/backend.tar.gz" --exclude='*.db' --exclude='*.db-*' --exclude='*.sqlite3*'
if [ "$DB_GERI" -eq 1 ]; then
  ek=".geri-alma-$(date -u +%Y%m%dT%H%M%SZ)"
  for f in robot.sqlite3 robot.sqlite3-wal robot.sqlite3-shm; do
    if [ -e "$ROBOT_DIZIN/$f" ]; then calistir mv "$ROBOT_DIZIN/$f" "$ROBOT_DIZIN/$f$ek"; fi
  done
  calistir install -m 0600 -o "$PROXY_UID" "$YEDEK/robot.sqlite3" "$ROBOT_DIZIN/robot.sqlite3"
else
  echo "DB geri yüklenmedi (yalnız --db-geri-yukle ile)"
fi
calistir mkdir -p "$ROBOT_DIZIN"
calistir sh -c "echo 'GERI_ALINDI $(makine) $(utc)' > '$ISARET'"
echo "Doğrulama (salt okunur): bash 00_onkontrol.sh → servisler kapalı"
