"""8.0 İndikatör Havuzu gölge servisi (nexora-havuz): BTC ve Hyperliquid. SALT ÖLÇÜM — işlem yok, anahtar yok.
  python3 havuz_takip.py          # servis döngüsü (5 dakikada bir)
  python3 havuz_takip.py rapor    # özet
HAVUZ=0 ile kapanır. BTC ve Hyperliquid motorlarının kararlarına ve veritabanlarına yazmaz (bkz. nexora/havuz_golge.py)."""
import json, sys, time

from nexora import gosterge_havuzu as GH, havuz_golge as HG

TUR_SN = 300


def tur(db, now=None):
    now = now or time.time(); karne = GH.karne_yukle(); out = {}
    for ad, f in (("btc", lambda: HG.btc_turu(db, karne, now)), ("hl", lambda: HG.hl_turu(db, karne, now))):
        try: out[ad] = f()
        except Exception as e:
            out[ad] = dict(hata=f"{type(e).__name__}: {str(e)[:120]}")
            HG._yaz(db, "son_hata", dict(ts=now, grup=ad, hata=out[ad]["hata"]))
    HG._yaz(db, "nabiz", now); db.commit()
    return out


def main(argv):
    if argv[:1] == ["rapor"]:
        print(json.dumps(HG.ozet(), ensure_ascii=False, indent=1)); return
    if not HG.acik():
        print("HAVUZ=0: havuz gölge servisi kapalı"); return
    db = HG.db_ac()
    print("İndikatör Havuzu gölge servisi başladı (BTC + Hyperliquid; PAPER ölçüm, işlem yok)", flush=True)
    while True:
        bas = time.time()
        r = tur(db, bas)
        if any(v.get("yeni") or v.get("kapanan") or v.get("hata") for v in r.values()):
            print(f"{time.strftime('%H:%M')} {r}", flush=True)
        time.sleep(max(30, TUR_SN - (time.time() - bas)))


if __name__ == "__main__":
    main(sys.argv[1:])
