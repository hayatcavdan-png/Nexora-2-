#!/usr/bin/env bash
# NEXORA V23 — SALT OKUNUR Tailscale / 8000 portu zaman aşımı teşhisi.
# Sunucuda (kullanıcı çalıştırır):  sudo bash deploy/v23_salt_okunur_teshis.sh > teshis.txt
# İstemcide (Linux/Termux):          TARAF=istemci SUNUCU_TS_IP=... bash deploy/v23_salt_okunur_teshis.sh
# HİÇBİR ŞEYİ DEĞİŞTİRMEZ: servis başlatma/durdurma/restart yok, dosya yazma yok, ayar değişikliği yok, emir yok.
# Çıktıda IP adresleri ve anahtar benzeri dizgeler maskelenir.
set -u
export LC_ALL=C
PORT="${NEXORA_PORT:-8000}"
TARAF="${TARAF:-sunucu}"

maskele() {
  sed -E \
    -e 's/\b([0-9]{1,3})\.([0-9]{1,3})\.[0-9]{1,3}\.[0-9]{1,3}\b/\1.\2.x.x/g' \
    -e 's/\b([0-9a-fA-F]{1,4}:){3,7}[0-9a-fA-F]{0,4}\b/[ipv6]/g' \
    -e 's/(key|token|secret|password|parola|anahtar|authorization)([=:] *)[^ ]+/\1\2[gizli]/Ig' \
    -e 's/(--?[A-Za-z_-]*(key|token|secret|pass|auth)[A-Za-z_-]*)[ =][^ ]+/\1 [gizli]/Ig' \
    -e 's/\b[A-Za-z0-9_-]{32,}\b/[gizli]/g'
}
bolum() { printf '\n===== %s =====\n' "$1"; }
var() { command -v "$1" >/dev/null 2>&1; }

{
bolum "0. Bağlam"
echo "taraf=$TARAF port=$PORT tarih_utc=$(date -u +%FT%TZ) root=$([ "$(id -u)" -eq 0 ] && echo evet || echo hayir)"

bolum "1. Tailscale (yerel)"
if var tailscale; then
  tailscale version 2>&1 | head -1
  echo "--- BackendState:"; tailscale status --json 2>/dev/null | grep -m1 '"BackendState"' || echo "okunamadı"
  echo "--- IPv4 atanmış mı:"; tailscale ip -4 >/dev/null 2>&1 && echo "EVET" || echo "HAYIR (Tailscale bağlı değil / oturum yok)"
  echo "--- netcheck:"; timeout 20 tailscale netcheck 2>&1 | grep -E "UDP|IPv4|Nearest DERP|MappingVaries" | head -6
else
  echo "tailscale komutu YOK"
fi
var systemctl && { echo "--- tailscaled: $(systemctl is-active tailscaled 2>&1) / $(systemctl is-enabled tailscaled 2>&1)"; }

if [ "$TARAF" = "sunucu" ]; then
  bolum "2. NEXORA_HOST ↔ Tailscale IP"
  ENVH=""
  [ -r /etc/nexora.env ] && ENVH="$(grep -E '^NEXORA_HOST=' /etc/nexora.env | tail -1 | cut -d= -f2- | tr -d "\"' ")"
  TSIP="$(tailscale ip -4 2>/dev/null | head -1)"
  if [ -z "$ENVH" ]; then echo "NEXORA_HOST yok veya okunamadı (root ile çalıştırın)"
  elif [ -z "$TSIP" ]; then echo "NEXORA_HOST tanımlı, makinede Tailscale IPv4 YOK → bind EADDRNOTAVAIL beklenir"
  elif [ "$ENVH" = "$TSIP" ]; then echo "EŞLEŞİYOR"
  else echo "UYUŞMUYOR: NEXORA_HOST=$ENVH tailscale=$TSIP"; fi
  if [ -n "$ENVH" ] && var ip; then
    ip -4 -o addr show 2>/dev/null | grep -qw -- "$ENVH" && echo "NEXORA_HOST makinede atanmış: EVET" || echo "NEXORA_HOST makinede atanmış: HAYIR"
  fi

  bolum "3. Port $PORT"
  var ss && { ss -ltnp 2>/dev/null | grep -E ":$PORT\b" || echo "Port $PORT dinlenmiyor"; }

  bolum "4. nexora-sunucu (yalnız durum/günlük; restart YOK)"
  if var systemctl; then
    echo "durum: $(systemctl is-active nexora-sunucu 2>&1) / $(systemctl is-enabled nexora-sunucu 2>&1)"
    systemctl show nexora-sunucu -p After -p NRestarts -p ExecMainStatus -p ActiveEnterTimestamp 2>&1
    echo "--- bind hataları (son 400 satırda):"
    journalctl -u nexora-sunucu -n 400 --no-pager 2>&1 | grep -Ei "kullanımda|atanmış|EADDR|errno|Cannot assign" | tail -5 || true
    echo "--- son 25 satır:"; journalctl -u nexora-sunucu -n 25 --no-pager 2>&1
  fi
  echo "--- /nexora-robot yolunu sunabilecek süreçler (kaynak tespiti):"
  # yalnız PID, kullanıcı, yorumlayıcı ve betik yolu: komut satırı argümanları (olası anahtarlar) YAZDIRILMAZ
  ps -eo pid,user,args 2>/dev/null | grep -Ei "nexora_robot|indicator_observer|uvicorn|gunicorn|server\.py|_takip\.py" | grep -v grep \
    | awk '{s=""; for(i=4;i<=NF;i++) if ($i ~ /\.py$|:app$/) {s=$i; break}; print $1, $2, $3, s}' | head -12
  var systemctl && systemctl list-units --type=service --no-pager 2>/dev/null | grep -Ei "nexora|robot|observer" | head -25
  echo "--- kaynak dosya konumları (yalnız yol ve boyut):"
  find / -xdev \( -name 'nexora_robot*.py' -o -name 'indicator_observer.py' \) -type f -printf '%p %s bayt\n' 2>/dev/null | head -20

  bolum "5. Yerel GET /ping (kimlik gönderilmez)"
  if var curl; then
    for h in "$ENVH" 127.0.0.1; do
      [ -n "$h" ] || continue
      printf '%s -> ' "$h"; curl -s -o /dev/null -m 5 -w '%{http_code} %{time_total}s\n' "http://$h:$PORT/ping" 2>&1 || echo "bağlanamadı"
    done
  fi

  bolum "6. Güvenlik duvarı (salt okunur)"
  var ufw && ufw status 2>&1 | head -15
  var nft && nft list ruleset 2>/dev/null | grep -Ei "8000|tailscale|drop" | head -10
fi

if [ "$TARAF" = "istemci" ]; then
  bolum "2i. İstemci → sunucu"
  H="${SUNUCU_TS_IP:-}"
  if [ -z "$H" ]; then echo "SUNUCU_TS_IP=... ile çalıştırın"; else
    var tailscale && { echo "--- tailscale ping:"; timeout 15 tailscale ping -c 3 "$H" 2>&1; }
    var curl && { printf 'GET /ping -> '; curl -s -o /dev/null -m 8 -w '%{http_code} %{time_total}s\n' "http://$H:$PORT/ping" 2>&1 || echo "ZAMAN AŞIMI / bağlanamadı"; }
  fi
fi

bolum "7. Yorum anahtarı"
cat <<'EOF'
- IPv4 atanmış = HAYIR                         → Tailscale oturumu kapalı: `sudo tailscale up` (kullanıcı onayıyla).
- NEXORA_HOST UYUŞMUYOR                        → Tailscale IP değişmiş: /etc/nexora.env güncellenmeli (onaylı değişiklik).
- Port dinlenmiyor + günlükte "atanmış"/EADDR  → servis Tailscale'den önce başladı: V23 birimi After=tailscaled.service.
- Sunucuda /ping 200, istemcide zaman aşımı    → istemci Tailscale kapalı / ACL / farklı tailnet / cihaz onaysız.
- tailscale ping zaman aşımı                   → iki uç arasında tailnet yolu yok (anahtar süresi dolmuş, ACL).
- Sunucuda da /ping zaman aşımı                → süreç asılı; restart yalnız kullanıcı onayıyla.
EOF
} 2>&1 | maskele
