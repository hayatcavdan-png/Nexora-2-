"""Scalping PAPER servisi (nexora-scalp). Gerçek işlem YOK; hiçbir platforma emir gönderilmez, anahtar kullanılmaz.
  python3 scalp_takip.py          # servis döngüsü
  python3 scalp_takip.py rapor    # strateji karnesi (kazanma oranı ve başa baş eşiği)

Döngü (5 sn; Pocket Robot oturumu sürerken 1 sn): anlık orta fiyatlar (Hyperliquid allMids) → vadesi dolan işlemler sonuçlanır.
Her yeni dakikada (mum kapandıktan 2 sn sonra) her coin için son 250 adet 1 dk mum alınır; YALNIZCA kapanmış mumlarla sinyal üretilir
(strateji sinyalleri son 60 mumla); sinyal varsa o anki orta fiyattan sanal işlem açılır. Ağ hatası işlemleri bozmaz: vadesinden
2 dk sonra hâlâ fiyat yoksa işlem iade edilir. Pocket Robot kuralı ayrı sanal hesaplarda ölçülür (nexora/scalp_robot.py)."""
import sqlite3, sys, time

from nexora import hl, scalp, scalp_robot


def mumlar(ist, coin, now):
    r = ist.info({"type": "candleSnapshot", "req": {"coin": coin, "interval": "1m",
                                                     "startTime": int((now - 260 * 60) * 1000), "endTime": int(now * 1000)}}) or []
    bu_dakika = int(now // 60 * 60 * 1000)
    k = sorted((int(m["t"]), float(m["c"])) for m in r if int(m["t"]) < bu_dakika)       # oluşmakta olan mum dışarıda
    return [c for _, c in k[-250:]]


def tur(s, ist, now, yeni_dakika, robot=None):
    fiyatlar = {k: v for k, v in ist.ortalar().items() if k in scalp.COINLER}
    kapanan = s.sonuclandir(fiyatlar, now)
    if robot is not None: robot.adim(fiyatlar, now)
    acilan = 0
    if yeni_dakika:
        for coin in scalp.COINLER:
            try: k = mumlar(ist, coin, now)
            except Exception as e:
                print(f"{coin} mum hatası: {type(e).__name__}", flush=True); continue
            for strateji, yon in scalp.sinyaller(k[-60:]).items():
                if yon and s.ac(strateji, coin, yon, fiyatlar.get(coin), now): acilan += 1
            if robot is not None:
                yon, _ = scalp_robot.robot_sinyal(k)
                if yon: robot.basla_hepsi(coin, yon, fiyatlar.get(coin), now)
    s.nabiz(now)
    return kapanan, acilan


def main(argv):
    db = sqlite3.connect(scalp.DB, timeout=30)
    s = scalp.Scalp(db)
    robot = scalp_robot.Robot(db)
    if argv[:1] == ["rapor"]:
        sat = db.execute("SELECT * FROM sc_islem WHERE durum!='acik'").fetchall()
        print(f"varlık {s.varlik():.2f} $ · ödeme %{scalp.ODEME * 100:.0f} · başa baş %{scalp.basabas() * 100:.2f} · süre {scalp.SURE_SN // 60} dk")
        for x in scalp.strateji_istat(sat):
            print(f"  {x['ad']:<36} n={x['n']:<4} kazanma %{x['oran_pct']}  K/Z {x['kz']:+.2f} $  {x['yargi']}")
        print(f"Pocket Robot kuralı (×{scalp_robot.KAT}, en çok {scalp_robot.MAKS_ADIM} adım, ödeme %{scalp_robot.ODEME * 100:.0f}, "
              f"başa baş %{100 / (1 + scalp_robot.ODEME):.2f}):")
        for x in scalp_robot.ozet(db):
            print(f"  {x['ad']:<10} bakiye {x['nakit']:.2f} $ · tur {x['tur']} · battı {x['batma']} · toplam K/Z {x['toplam_kz']:+.2f} $ · "
                  f"işlem {x['islem']} kazanma %{x['oran_pct']} · döngü +{x['dongu_kazanilan']}/−{x['dongu_kaybedilen']} · "
                  f"en uzun kayıp serisi {x['en_uzun_seri']}")
        return
    print(f"Scalping PAPER servisi başladı: {','.join(scalp.COINLER)} · {scalp.SURE_SN // 60} dk · ödeme %{scalp.ODEME * 100:.0f} (gerçek işlem yok)",
          flush=True)
    ist = hl.Istemci(zaman_asimi=10)
    son_dakika = None
    while True:
        now = time.time()
        dakika = int(now // 60)
        yeni = dakika != son_dakika and now % 60 >= 2          # mum kapandıktan 2 sn sonra, dakikada bir kez
        if yeni: son_dakika = dakika
        try:
            if scalp.acik_mi() or robot.aktif():
                kapanan, acilan = tur(s, ist, now, yeni, robot)
                if kapanan or acilan: print(f"açılan {acilan} · sonuçlanan {kapanan} · varlık {s.varlik():.2f} $", flush=True)
        except Exception as e:
            print(f"Scalping tur hatası: {type(e).__name__}: {str(e)[:100]}", flush=True)
        time.sleep(1 if robot.aktif() else 5)          # Pocket Robot oturumu sürerken vade (5 sn) kaçmasın


if __name__ == "__main__":
    main(sys.argv[1:])
