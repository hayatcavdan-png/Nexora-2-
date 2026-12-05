#!/usr/bin/env bash
# NEXORA sunucu güncellemesi: sudo bash /opt/nexora/deploy/guncelle.sh
# Kodu çeker, testleri çalıştırır; testler GEÇMEZSE eski sürüme döner ve servislere dokunmaz.
# Son başarıyla kurulan sürüm .kurulan dosyasında tutulur: önceki çalıştırma yarıda kaldıysa (bağlantı koptu, CTRL+C)
# kod zaten çekilmiş olsa bile testler ve yeniden başlatma bu sefer tamamlanır.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "root olarak çalıştırın: sudo bash /opt/nexora/deploy/guncelle.sh"; exit 1; }
cd /opt/nexora
ONCE="$(sudo -u nexora git rev-parse HEAD)"
sudo -u nexora git pull --ff-only -q || { echo "HATA: git pull başarısız; kod güncellenmedi, servislere dokunulmadı."; exit 1; }
SONRA="$(sudo -u nexora git rev-parse HEAD)"
UZAK="$(sudo -u nexora git rev-parse origin/main 2>/dev/null || true)"
[ -z "$UZAK" ] || [ "$UZAK" = "$SONRA" ] || echo "UYARI: yerel sürüm ($(echo "$SONRA" | cut -c1-7)) origin/main ile aynı değil ($(echo "$UZAK" | cut -c1-7))."
KURULAN="$(cat /opt/nexora/.kurulan 2>/dev/null || true)"
if [ "$ONCE" = "$SONRA" ] && [ "$KURULAN" = "$SONRA" ]; then echo "Zaten güncel: $(sudo -u nexora git log -1 --format='%h %s')"; exit 0; fi
[ -n "$KURULAN" ] && [ "$ONCE" = "$SONRA" ] && ONCE="$KURULAN"   # yarım kalan kurulum: başarısızsa son kurulan sürüme dön
echo "Yeni sürüm: $(sudo -u nexora git log -1 --format='%h %s')"
# 7.1.1: testler kodun GEÇİCİ bir kopyasında çalışır. Böylece üretimdeki veritabanları (nexora_*.db, üyelik, scalp)
# testlerden hiç etkilenmez ve sunucuda oluşmuş bir veritabanı dosyası testin sonucunu değiştiremez.
TEST_DIZIN="$(sudo -u nexora mktemp -d /tmp/nexora-test.XXXXXX)"
CIKTI="$(mktemp)"
trap 'rm -rf "$TEST_DIZIN" "$CIKTI"' EXIT
sudo -u nexora git archive HEAD backend | sudo -u nexora tar -x -C "$TEST_DIZIN"
echo "Testler çalışıyor; birkaç dakika sürebilir. Ekran değişmese de tuşa basmadan bekleyin..."
if ! (cd "$TEST_DIZIN/backend" && sudo -u nexora python3 -m unittest discover -s tests -q) >"$CIKTI" 2>&1; then
  tail -3 "$CIKTI"
  echo "Geçmeyen testler:"; grep -E "^(FAIL|ERROR):|^[A-Za-z]*(Error|Exception):" "$CIKTI" | head -20 || true
  echo "Testler GEÇMEDİ: eski sürüme dönülüyor, servisler değişmedi."
  sudo -u nexora git reset -q --hard "$ONCE"; exit 1
fi
tail -3 "$CIKTI"
install -m 644 deploy/nexora-*.service deploy/nexora-*.timer /etc/systemd/system/
systemctl daemon-reload
for T in deploy/nexora-*.timer; do systemctl enable --now -q "$(basename "$T")"; done
systemctl enable -q nexora-piyasa nexora-bnb nexora-base nexora-hl nexora-scalp nexora-scalphavuz nexora-havuz 2>/dev/null || true
systemctl restart nexora-sunucu nexora-takip nexora-piyasa nexora-bnb nexora-base nexora-hl nexora-scalp nexora-scalphavuz nexora-havuz
sleep 5
systemctl --no-pager --lines=0 status nexora-sunucu nexora-takip nexora-piyasa nexora-bnb nexora-base nexora-hl nexora-scalp nexora-scalphavuz nexora-havuz 2>/dev/null | grep -E "●|Active" || true
journalctl -u nexora-takip -n 3 --no-pager -o cat || true
echo "$SONRA" > /opt/nexora/.kurulan
echo "KURULDU: $(echo "$SONRA" | cut -c1-7)"
