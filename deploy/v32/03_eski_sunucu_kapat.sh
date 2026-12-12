#!/usr/bin/env bash
# V32 ESKİ SUNUCUYU DEVRET — YALNIZ ESKİ makinede. Birimleri durdurur, disable + mask eder; tümü kapalı DOĞRULANIRSA
# işareti DEVREDILDI yapar. Servis başlatmaz. Kuru çalışma varsayılan.
# Kullanım: bash 03_eski_sunucu_kapat.sh <bu_makinenin_adı> [--uygula]   (yanlış makinede çalıştırmaya karşı)
# Not: birim dosyası /etc/systemd/system altında gerçek dosyaysa 'mask' başarısız olur (dosya silinmez, --force
# kullanılmaz); güvence disable + durdurma doğrulamasıdır. mask uyarısı rapora yazılır.
source "$(dirname "${BASH_SOURCE[0]}")/ortak.sh"
[ "${1:-}" = "$(makine)" ] || dur "kullanım: 03_eski_sunucu_kapat.sh <bu_makinenin_adı> [--uygula] (verilen: '${1:-}', bu makine: '$(makine)')" 2
for b in $BIRIMLER; do dene systemctl stop "$b"; done
for b in $BIRIMLER; do dene systemctl disable "$b"; done
for b in $BIRIMLER; do dene systemctl mask "$b"; done
[ "$UYGULA" -eq 1 ] || { echo "Kuru çalışma: işaret yazılmadı."; exit 0; }
acik=""
for b in $BIRIMLER; do birim_kapali "$b" || acik="$acik $b"; done
[ -z "$acik" ] || dur "birimler hâlâ çalışıyor/enable:$acik — DEVREDILDI yazılmadı"
calistir mkdir -p "$ROBOT_DIZIN"
calistir sh -c "echo 'DEVREDILDI $(makine) $(utc)' > '$ISARET'"
echo "Doğrulama (salt okunur): bash 00_onkontrol.sh"
