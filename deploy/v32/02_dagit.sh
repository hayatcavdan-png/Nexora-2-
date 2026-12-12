#!/usr/bin/env bash
# V32 DAĞITIM — kod + tekil drop-in'ler + tek aktif sunucu işareti. Servis BAŞLATMAZ / ENABLE ETMEZ.
# Kullanım: bash 02_dagit.sh <paket.tar.gz> <beklenen_sha256> <yedek_dizini> [--kanitsiz-defter-kabul] [--uygula]
# (paket: git archive ile 'backend/' içerir; yedek_dizini: 01_yedek.sh çıktısı, SHA256SUMS doğrulanır)
source "$(dirname "${BASH_SOURCE[0]}")/ortak.sh"
PAKET="${1:-}"; BEKLENEN="${2:-}"; YEDEK="${3:-}"
{ [ -f "$PAKET" ] && [[ "$BEKLENEN" =~ ^[0-9a-f]{64}$ ]] && [ -d "$YEDEK" ]; } \
  || dur "kullanım: 02_dagit.sh <paket.tar.gz> <sha256> <yedek_dizini> [--kanitsiz-defter-kabul] [--uygula]" 2
gercek="$(sha256sum "$PAKET" | cut -c1-64)"
[ "$gercek" = "$BEKLENEN" ] || dur "paket SHA256 uyuşmuyor: $gercek"
[ -f "$YEDEK/SHA256SUMS" ] && (cd "$YEDEK" && sha256sum -c --quiet SHA256SUMS) || dur "yedek doğrulanamadı: $YEDEK"
karar="$(denetim_karari "$YEDEK/defter_denetim.json")"
case "$karar" in
  TUTARLI) ;;
  KANIT_YOK) case " $* " in *" --kanitsiz-defter-kabul "*) echo "UYARI: defter KANIT_YOK, sahibinin kararıyla sürülüyor";;
             *) dur "yedekteki defter KANIT_YOK (yalnız --kanitsiz-defter-kabul ile)";; esac;;
  *) dur "yedekteki defter denetimi TUTARLI değil (${karar:-okunamadı})";;
esac
onkontrol_temiz
GECICI="$(mktemp -d)"; trap 'rm -rf "$GECICI"' EXIT
tar -xzf "$PAKET" -C "$GECICI" || dur "paket açılamadı"
for f in backend/nexora_robot_worker.py backend/nexora_robot.py backend/nexora/hl.py backend/nexora/hl_paper.py; do
  [ -f "$GECICI/$f" ] || dur "pakette eksik: $f"
done
grep -q "GELECEK_TOLERANS_SN" "$GECICI/backend/nexora/hl.py" && grep -q "GELECEK_TOLERANS_SN" "$GECICI/backend/nexora/hl_paper.py" \
  || dur "V22 gelecek-zaman kilidi pakette yok (eski üretim kodu dağıtılamaz)"
[ -z "$(find "$GECICI" \( -name '*.sqlite*' -o -name '*.db' -o -name '*.db-*' -o -name '*.db3' -o -name '*-wal' \
        -o -name '*-shm' -o -name '*-journal' \) -print -quit)" ] \
  || dur "pakette veritabanı dosyası var: canlı verinin üzerine yazılamaz"
calistir cp -a "$GECICI/backend/." "$KOK/"
for d in "$BURASI_DIZIN"/dropin/*.conf; do
  ad="$(basename "$d")"; birim="${ad%%__*}"
  calistir mkdir -p "$SYSTEMD_DIZIN/$birim.d"
  calistir install -m 0644 "$d" "$SYSTEMD_DIZIN/$birim.d/${ad#*__}"
done
calistir systemctl daemon-reload
calistir mkdir -p "$ROBOT_DIZIN"
calistir sh -c "echo 'AKTIF $(makine) $(utc)' > '$ISARET'"
echo "DAGITIM tamam (servisler KAPALI). Başlatma ayrı onaylı adımdır: README adım 6."
