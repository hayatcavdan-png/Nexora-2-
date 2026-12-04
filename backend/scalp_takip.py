"""Scalping PAPER servisi (nexora-scalp). Gerçek işlem YOK; hiçbir platforma emir gönderilmez, anahtar kullanılmaz.
  python3 scalp_takip.py          # servis döngüsü
  python3 scalp_takip.py rapor    # strateji karnesi (kazanma oranı ve başa baş eşiği)

Döngü (5 sn): anlık orta fiyatlar (Hyperliquid allMids) → vadesi dolan işlemler sonuçlanır. Her yeni dakikada (mum kapandıktan
2 sn sonra) her coin için son 60 adet 1 dk mum alınır; YALNIZCA kapanmış mumlarla sinyal üretilir; sinyal varsa o anki orta
fiyattan sanal işlem açılır. Ağ hatası işlemleri bozmaz: vadesinden 2 dk sonra hâlâ fiyat yoksa işlem iade edilir."""
import sqlite3, sys, time

from nexora import hl, scalp


def mumlar(ist, coin, now):
    r = ist.info({"type": "candleSnapshot", "req": {"coin": coin, "interval": "1m",
                                                     "startTime": int((now - 70 * 60) * 1000), "endTime": int(now * 1000)}}) or []
    bu_dakika = int(now // 60 * 60 * 1000)
    k = sorted((int(m["t"]), float(m["c"])) for m in r if int(m["t"]) < bu_dakika)       # oluşmakta olan mum dışarıda
    return [c for _, c in k[-60:]]


def tur(s, ist, now, yeni_dakika):
    fiyatlar = {k: v for k, v in ist.ortalar().items() if k in scalp.COINLER}
    kapanan = s.sonuclandir(fiyatlar, now)
    acilan = 0
    if yeni_dakika:
        for coin in scalp.COINLER:
            try: k = mumlar(ist, coin, now)
            except Exception as e:
                print(f"{coin} mum hatası: {type(e).__name__}", flush=True); continue
            for strateji, yon in scalp.sinyaller(k).items():
                if yon and s.ac(strateji, coin, yon, fiyatlar.get(coin), now): acilan += 1
    s.nabiz(now)
    return kapanan, acilan


def main(argv):
    db = sqlite3.connect(scalp.DB, timeout=30)
    s = scalp.Scalp(db)
    if argv[:1] == ["rapor"]:
        sat = db.execute("SELECT * FROM sc_islem WHERE durum!='acik'").fetchall()
        print(f"varlık {s.varlik():.2f} $ · ödeme %{scalp.ODEME * 100:.0f} · başa baş %{scalp.basabas() * 100:.2f} · süre {scalp.SURE_SN // 60} dk")
        for x in scalp.strateji_istat(sat):
            print(f"  {x['ad']:<36} n={x['n']:<4} kazanma %{x['oran_pct']}  K/Z {x['kz']:+.2f} $  {x['yargi']}")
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
            if scalp.acik_mi():
                kapanan, acilan = tur(s, ist, now, yeni)
                if kapanan or acilan: print(f"açılan {acilan} · sonuçlanan {kapanan} · varlık {s.varlik():.2f} $", flush=True)
        except Exception as e:
            print(f"Scalping tur hatası: {type(e).__name__}: {str(e)[:100]}", flush=True)
        time.sleep(5)


if __name__ == "__main__":
    main(sys.argv[1:])
