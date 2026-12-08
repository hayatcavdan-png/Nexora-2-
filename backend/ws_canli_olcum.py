"""G12.1 — Zaman sınırlı, SALT OKUNUR gerçek ağ ölçümü (Hyperliquid herkese açık WS; emir/hesap/anahtar YOK; DB'ye yazmaz).

Tek ve çift bağlantıyı ayrı dilimlerde ölçer: mesaj/sn, kapsama, kesinti sınıfları (kapanış kodu / EOF / pong yok / sessiz),
kuyruk gecikmesi p50/p95, ping-pong RTT, CPU saniyesi ve RSS. Çıktı etiketi GERCEK_AG (sentetik ölçümlerle karıştırılmaz).
Sınırlar: en çok 600 sn; en çok 2 ek bağlantı (IP bütçesi: 10 bağlantı, üretim servisi 1–2 kullanır); abonelik/ping ortak jeton kovasıyla.
Kullanım: python3 ws_canli_olcum.py --sure 300 --mod ikisi --out /var/tmp/g121_ws_olcum.json
"""
import argparse, json, resource, sys, time

AZAMI_SN = 600
ETIKET = "GERCEK_AG"


def rss_mb():
    try:
        with open("/proc/self/status") as f:
            for s in f:
                if s.startswith("VmRSS:"): return int(s.split()[1]) // 1024
    except OSError:
        return None
    return None


def dilim_olc(yonetici_yap, sure, saat=time.monotonic, uyu=time.sleep, anlik_sn=30):
    """Bir yöneticiyi `sure` sn çalıştırır; ölçüm sözlüğü döner. yonetici_yap(): AkisYoneticisi benzeri nesne."""
    y = yonetici_yap(); bas = saat(); cpu0 = resource.getrusage(resource.RUSAGE_SELF); mesaj = 0; anliklar = []; son = bas
    try:
        while saat() - bas < sure:
            y.adim()
            mesaj += len(y.al(timeout=0.5))
            if saat() - son >= anlik_sn:
                son = saat(); o = y.ozet(); anliklar.append(dict(t=round(son - bas, 1), kapsama=o.get("kapsama"), kuyruk=o.get("kuyruk")))
            uyu(0)
        o = y.ozet()
    finally:
        y.kapat()
    cpu1 = resource.getrusage(resource.RUSAGE_SELF); gecen = max(saat() - bas, 1e-9)
    return dict(etiket=ETIKET, sure_sn=round(gecen, 1), mesaj=mesaj, mesaj_sn=round(mesaj / gecen, 2),
                cpu_sn=round((cpu1.ru_utime + cpu1.ru_stime) - (cpu0.ru_utime + cpu0.ru_stime), 3), rss_mb=rss_mb(),
                ozet=o, anliklar=anliklar)


def calistir(sure, mod, coinler, yap=None, olc=dilim_olc):
    sure = max(10, min(int(sure), AZAMI_SN))
    if yap is None:
        from nexora import akis_baglanti as AB
        from scalp_takip import WS
        yap = lambda cift: AB.AkisYoneticisi(WS, coinler, cift=cift)
    plan = {"tek": [("tek", False, sure)], "cift": [("cift", True, sure)],
            "ikisi": [("tek", False, sure // 2), ("cift", True, sure - sure // 2)]}[mod]
    return dict(etiket=ETIKET, baslangic_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), coinler=coinler,
                azami_sn=AZAMI_SN, toplam_sn=sure, emir=False, hesap_erisimi=False, db_yazma=False,
                dilimler={ad: olc(lambda c=cift: yap(c), s) for ad, cift, s in plan})


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--sure", type=int, default=300); a.add_argument("--mod", choices=("tek", "cift", "ikisi"), default="ikisi")
    a.add_argument("--coin", default="BTC,ETH,SOL"); a.add_argument("--out", required=True)
    x = a.parse_args(argv)
    r = calistir(x.sure, x.mod, [c.strip().upper() for c in x.coin.split(",") if c.strip()])
    with open(x.out, "w") as f: json.dump(r, f, ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: dict(mesaj_sn=v["mesaj_sn"], cpu_sn=v["cpu_sn"], rss_mb=v["rss_mb"]) for k, v in r["dilimler"].items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
