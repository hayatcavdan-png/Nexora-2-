#!/usr/bin/env bash
# V32 YEDEK — yalnız servisler KAPALIYKEN (ikinci örnek riski olmamalı). Servis başlatmaz/durdurmaz.
# Kuru çalışma varsayılan; yazmak için: bash 01_yedek.sh --uygula
# Çıkış: 0 yedek + defter TUTARLI | 6 yedek alındı ama defter KANIT_YOK (ör. boş defter: sahibinin kararı gerekir)
#        | 4 komut hatası / defter TUTARSIZ | 3 ön kontrol riski.
source "$(dirname "${BASH_SOURCE[0]}")/ortak.sh"
onkontrol_temiz
[ -f "$ROBOT_DIZIN/robot.sqlite3" ] || dur "robot DB yok ($ROBOT_DIZIN/robot.sqlite3): yedeklenecek defter yok"
HEDEF="$YEDEK_KOK/v32-$(date -u +%Y%m%dT%H%M%SZ)"
calistir mkdir -p "$HEDEF"
calistir chmod 700 "$HEDEF"
# SQLite backup API (ham dosya kopyası değil); kaynak salt okunur ve yüzde-kodlu URI ile açılır.
calistir python3 -c 'import pathlib,sqlite3,sys; s=sqlite3.connect(pathlib.Path(sys.argv[1]).resolve().as_uri()+"?mode=ro",uri=True); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()' \
  "$ROBOT_DIZIN/robot.sqlite3" "$HEDEF/robot.sqlite3"
if [ -e "$ISARET" ]; then calistir cp -p "$ISARET" "$HEDEF/AKTIF_SUNUCU"; fi
calistir tar -C "$(dirname "$KOK")" -czf "$HEDEF/backend.tar.gz" "$(basename "$KOK")"
calistir sh -c "cd '$SYSTEMD_DIZIN' && tar -czf '$HEDEF/systemd.tar.gz' nexora-*"
# Yedek kopya üzerinde salt okunur defter denetimi; sonuç da manifeste girer (sonradan değiştirilemez).
dene sh -c "python3 '$BURASI_DIZIN/robot_defter_denetim.py' '$HEDEF/robot.sqlite3' > '$HEDEF/defter_denetim.json'"
calistir sh -c "cd '$HEDEF' && sha256sum robot.sqlite3 backend.tar.gz systemd.tar.gz defter_denetim.json > SHA256SUMS"
echo "YEDEK $HEDEF"
[ "$UYGULA" -eq 1 ] || exit 0
karar="$(denetim_karari "$HEDEF/defter_denetim.json")"
echo "DEFTER_DENETIMI ${karar:-OKUNAMADI}"
case "$karar" in
  TUTARLI) exit 0;;
  KANIT_YOK) echo "Defter tutarlılığı KANITLANAMADI; 02_dagit yalnız --kanitsiz-defter-kabul ile sürer (sahibinin kararı)."; exit 6;;
  *) echo "HATA: defter TUTARSIZ veya denetim okunamadı — geçiş DURUR." >&2; exit 4;;
esac
