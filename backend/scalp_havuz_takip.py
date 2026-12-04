"""Scalper gölge havuzu servisi (nexora-scalphavuz). TAMAMEN PAPER: emir gönderilmez, anahtar kullanılmaz; Hyperliquid'in herkese açık
verisi okunur. Kurallar ve hesaplar nexora/scalp_havuz.py'de.
  python3 scalp_havuz_takip.py          # servis: günlük keşif (arka iş parçacığı) + WebSocket ile anlık gölge kopya
  python3 scalp_havuz_takip.py kesif    # keşfi şimdi bir kez çalıştır (≈ 2 saat; hız sınırına uyar) ve sonucu yazdır
  python3 scalp_havuz_takip.py rapor    # aday karnesi ve gölge sonuçları

Hız sınırı: HL REST ağırlığı IP başına dakikada 1200 ve nexora-hl / nexora-scalp ile paylaşılıyor. Keşif dolum isteği (ağırlık ≈ 120)
ISTEK_ARA_SN'de bir gönderilir (dakikada ≈ 290 ağırlık). Gölge kopya tek WebSocket bağlantısıyla izlenir (allMids + en çok 10 cüzdan);
yalnızca kopya açılış/kapanış anında emir defteri REST ile okunur (ağırlık 2; günde en çok birkaç yüz)."""
import json, socket, sqlite3, sys, threading, time

import requests

from nexora import hl, scalp_havuz as H
from nexora.ws_client import WSClient, WSClosed

WS = "wss://api.hyperliquid.xyz/ws"
ISTEK_ARA_SN = 25                # 300 aday × 25 sn ≈ 2 saat; dakikada ≈ 290 ağırlık (sınırın ~%25i)
KESIF_ARALIK_SN = 24 * 3600
KESIF_TEKRAR_SN = 3600
PING_SN, BAKIM_SN, NABIZ_SN = 30, 60, 30


def kesif(db_yol, ist=None, bekle=time.sleep, log=print, now=None):
    """Liderlik tablosu (akış) → ön süzgeç → en iyi adayların son dolumları → DNA → karar. Dönüş: takip listesi."""
    ist = ist or hl.Istemci(zaman_asimi=30)
    r = ist.s.get(H.LIDER, timeout=60, stream=True); r.raise_for_status()
    try: adaylar = [a for a in map(H.on_suzgec, H.lider_akis(r.iter_content(1 << 16))) if a]
    finally: r.close()
    sec = H.kesif_sec(adaylar)
    log(f"keşif: ön süzgeçten {len(adaylar)} geçti; {len(sec)} adayın dolumları inceleniyor", flush=True)
    satirlar = []
    for i, a in enumerate(sec):
        if i: bekle(ISTEK_ARA_SN)
        f = None
        for deneme in range(3):
            try: f = ist.info({"type": "userFills", "user": a["wallet"], "aggregateByTime": True}) or []; break
            except Exception as e:
                log(f"  {a['wallet'][:10]} dolum hatası: {type(e).__name__}", flush=True); bekle(60 * (deneme + 1))
        if f is None: continue
        d = H.dna(f, a["hesap"], a["wallet"]); d.update(a); satirlar.append(d)
    db = sqlite3.connect(db_yol, timeout=30)
    try: takip = H.Havuz(db).kesif_yaz(satirlar, now)
    finally: db.close()
    log(f"keşif bitti: {len(satirlar)} incelendi, {len(takip)} cüzdan gölgede", flush=True)
    return takip


def defter_fiyati(ist):
    """Kopya olayında o anki işlem fiyatı: alışta en iyi satış, satışta en iyi alış (REST l2Book, ağırlık 2). allMids WebSocket
    akışı ~10 sn'de bir yenilendiği için kısa işlemlerde kullanılmaz (yalnızca defter okunamazsa yedek)."""
    def f(coin, alis):
        alislar, satislar = ist.defter(coin)
        taraf = satislar if alis else alislar
        return taraf[0][0] if taraf else None
    return f


def abone_ol(ws, takip):
    ws.send_text(json.dumps({"method": "subscribe", "subscription": {"type": "allMids"}}))
    for w in takip:
        ws.send_text(json.dumps({"method": "subscribe", "subscription": {"type": "userFills", "user": w}}))


def oturum(havuz, ws, takip, mids, durdur=lambda: False, saat=time.time):
    """Tek WebSocket oturumu. Takip listesi değişince ya da bağlantı sessiz kalınca döner (yeniden bağlanılır)."""
    abone_ol(ws, takip)
    son_ping = son_bakim = son_nabiz = saat()
    while not durdur():
        m = json.loads(ws.recv())
        now = saat()
        if m.get("channel") == "userFills" and (m.get("data") or {}).get("isSnapshot"):
            havuz.telafi((m["data"].get("user") or "").lower(), m["data"].get("fills") or [], mids, now)
        else:
            H.mesaj_isle(havuz, m, mids, now)
        if now - son_ping >= PING_SN: ws.send_text('{"method":"ping"}'); son_ping = now
        if now - son_nabiz >= NABIZ_SN: havuz.nabiz(now); son_nabiz = now
        if now - son_bakim >= BAKIM_SN:
            son_bakim = now; havuz.zaman_asimi(mids, now)
            yeni = havuz.takip_listesi()
            if yeni != takip:
                n = havuz.takipten_cikan(yeni, mids, now)
                print(f"takip listesi değişti ({len(takip)} → {len(yeni)}); {n} kopya kapatıldı", flush=True)
                return


def _kesif_gerekli(havuz, now):
    """Son başarılı keşif 24 saatten eskiyse; ama başarısız denemeden sonra en az 1 saat beklenir (39 MB'lık tablo boşuna inmesin)."""
    son, deneme = havuz._al("son_kesif_ts"), havuz._al("son_kesif_deneme_ts")
    if deneme is not None and now - deneme < KESIF_TEKRAR_SN: return False
    return son is None or now - son >= KESIF_ARALIK_SN


def main(argv):
    if argv[:1] == ["kesif"]:
        kesif(H.DB); rapor(H.DB); return
    if argv[:1] == ["rapor"]:
        rapor(H.DB); return
    db = sqlite3.connect(H.DB, timeout=30, check_same_thread=False)
    havuz = H.Havuz(db, fiyat=defter_fiyati(hl.Istemci(zaman_asimi=5)))
    print(f"Scalper gölge havuzu başladı (PAPER; en çok {H.MAKS_TAKIP} cüzdan, kopya {H.POZ_USD:.0f} $, maliyet "
          f"{H.KOPYA_MALIYET_BPS:.0f} bps/tur; gerçek işlem yok)", flush=True)
    kesif_is = None
    bekle, mids = 5, {}
    while True:
        now = time.time()
        if (kesif_is is None or not kesif_is.is_alive()) and _kesif_gerekli(havuz, now):
            havuz._yaz("son_kesif_deneme_ts", now); db.commit()
            kesif_is = threading.Thread(target=_kesif_guvenli, daemon=True); kesif_is.start()
        takip = havuz.takip_listesi()
        if not takip:
            havuz.nabiz(now); time.sleep(60); continue
        try:
            ws = WSClient.connect(WS, timeout=90)
            try: oturum(havuz, ws, takip, mids)
            finally: ws.close()
            bekle = 5
        except (OSError, WSClosed, ValueError, socket.timeout) as e:
            print(f"WebSocket hatası: {type(e).__name__}; {bekle} sn sonra yeniden bağlanılacak", flush=True)
            time.sleep(bekle); bekle = min(bekle * 2, 300)


def _kesif_guvenli():
    try: kesif(H.DB)
    except Exception as e: print(f"keşif hatası: {type(e).__name__}: {str(e)[:120]}", flush=True)


def rapor(db_yol):
    o = H.ozet(db_yol)
    if o is None: print("Havuz veritabanı yok ya da boş."); return
    print(f"durum {o['durum']} · nakit {o['nakit']:.2f} $ (K/Z {o['toplam_kz']:+.2f}) · açık {o['acik']} · işlem {o['genel_islem']} · "
          f"kazanma %{o['genel_kazanma_pct']} · ort {o['genel_ort_bps']} bps · kopya verimi %{o['genel_verim_pct']}")
    print(f"son keşif: {o['kesif_aday']} aday incelendi, {o['uygun_sayisi']} uygun, {o['takip_sayisi']} gölgede · elenme: {o['elenme_nedenleri']}")
    for t in o["takip"]:
        print(f"  {t['wallet']} {t['tip']:<10} puan {t['puan']} · DNA: medyan {t['tut_med_dk']} dk, {t['tur_gun']} tur/gün, "
              f"maliyet sonrası {t['dna_biz_bps']:+} bps PF {t['dna_biz_pf']} · gölge: {t['islem']} işlem, ort {t['ort_bps']} bps, "
              f"kaynak {t['kaynak_ort_bps']} bps, gecikme {t['gecikme_ms']} ms · {t['yargi']}")


if __name__ == "__main__":
    try: main(sys.argv[1:])
    except KeyboardInterrupt: pass
