"""7.3 Backtest Laboratuvarı — 1. adım: karar dizileri (ÇEVRİMDIŞI; üretim sunucusunda çalıştırılmaz).

Girdi: coin başına 1 dakikalık mum dizisi (.npz: t, o, h, l, c, v, vb, qv). Kaynak: Binance USDT-M vadeli herkese açık arşivi
(data.binance.vision), 365 gün. Canlı motorla AYNI sınıf (nexora.scalp_motor.CoinMotor) her mumu sırayla işler; geleceği görmez.

Her karar anı T (1 / 3 / 5 dk mumun kapanışı) için:
  giriş = T'de başlayan 1 dk mumun AÇILIŞI (T'den sonraki ilk işlem)
  vade  = T + 60/180/300 sn'de biten 1 dk mumun KAPANIŞI (vadeden önceki son işlem)
  sonuç = +1 yukarı, −1 aşağı, 0 berabere (iade)
Uzmanların yönü, gücü, sinyal skoru, aile teyidi, bileşenler, AI özellik vektörü, rejim ve (7.4) gösterge atomları kaydedilir.
  python3 scalp_lab_uret.py <mum_klasoru> <cikti_klasoru> [coin ...]   (numpy gerekir; yalnızca geliştirme ortamında)"""
import os, sys, time
from multiprocessing import Pool

import numpy as np

from nexora.scalp_gosterge import REJIMLER, aile_teyidi, sinyal_skoru
from nexora import kripton_kapi
from nexora.scalp_kripton import ATOM_SIRA
from nexora.scalp_motor import CoinMotor
from nexora.scalp_strateji import OZELLIKLER, TF_SN, UZMANLAR

UZ = tuple(UZMANLAR)
BIL = ("trend", "momentum", "hacim", "akis", "yapi", "volatilite", "veri")
RJ = {r: i for i, r in enumerate(REJIMLER)}


def uret(yol, cikti):
    coin = os.path.basename(yol).split("USDT")[0]
    d = np.load(yol)
    t0 = int(d["t"][0]); n = len(d["t"])
    o_arr, c_arr = d["o"], d["c"]
    sut = {k: d[k].tolist() for k in ("t", "o", "h", "l", "c", "v", "vb")}
    qv = d["qv"]
    cm = CoinMotor(coin)
    boy = {tf: n * 60 // tf for tf in TF_SN}
    A = {tf: dict(t=np.zeros(boy[tf], np.int64), y=np.zeros(boy[tf], np.int8), ret=np.zeros(boy[tf], np.float32),
                  rj=np.full(boy[tf], -1, np.int8), tam=np.zeros(boy[tf], np.bool_),
                  b=np.full((boy[tf], len(BIL)), np.nan, np.float32), x=np.zeros((boy[tf], len(OZELLIKLER)), np.float32),
                  yon=np.zeros((boy[tf], len(UZ)), np.int8), guc=np.zeros((boy[tf], len(UZ)), np.float32),
                  skor=np.full((boy[tf], len(UZ)), np.nan, np.float32), aile=np.zeros((boy[tf], len(UZ)), np.int8),
                  skor_y=np.full(boy[tf], np.nan, np.float32), skor_a=np.full(boy[tf], np.nan, np.float32),
                  likit=np.zeros(boy[tf], np.float32),
                  atom=np.zeros((boy[tf], len(ATOM_SIRA)), np.int8)) for tf in TF_SN}   # 7.4: gösterge atomları (kombinasyon testi)
    say = dict.fromkeys(TF_SN, 0)
    bas = time.time()
    for i in range(n):
        m = (sut["t"][i], sut["o"][i], sut["h"][i], sut["l"][i], sut["c"][i], sut["v"][i], sut["vb"][i])
        for k in cm.mum(m):
            ei = (k.t - t0) // 60; xi = ei + k.tf // 60 - 1
            if xi >= n: continue
            a = A[k.tf]; j = say[k.tf]; say[k.tf] += 1
            giris, vade = float(o_arr[ei]), float(c_arr[xi])
            a["t"][j] = k.t; a["y"][j] = (vade > giris) - (vade < giris); a["ret"][j] = vade / giris - 1
            a["rj"][j] = RJ.get(k.rejim, -1); a["tam"][j] = k.tam
            a["b"][j] = [np.nan if k.b[x] is None else k.b[x] for x in BIL]
            a["x"][j] = k.x; a["atom"][j] = k.av
            sy, sa = sinyal_skoru(k.b, 1), sinyal_skoru(k.b, -1)
            a["skor_y"][j] = np.nan if sy is None else sy; a["skor_a"][j] = np.nan if sa is None else sa
            a["likit"][j] = float(qv[max(0, ei - 60):ei].sum()) / 60 if ei > 0 else 0.0
            for u, ad in enumerate(UZ):
                s = k.oylar.get(ad)
                if s:
                    a["yon"][j, u] = s.yon; a["guc"][j, u] = s.guc
                    sk = sinyal_skoru(k.b, s.yon); a["skor"][j, u] = np.nan if sk is None else sk
                    a["aile"][j, u] = aile_teyidi(k.b, s.yon)
    for tf in TF_SN:
        a = {k: v[:say[tf]] for k, v in A[tf].items()}
        np.savez(os.path.join(cikti, f"{coin}_{tf}.npz"), **a)
    return f"{coin}: {n} mum, karar {say} · {time.time() - bas:.0f} sn"


def _is(arg):
    try: return uret(*arg)
    except Exception as e: return f"HATA {arg[0]}: {type(e).__name__}: {e}"


if __name__ == "__main__":
    sys.argv = kripton_kapi.lab_kapisi(sys.argv)          # NATIVE V2: Kripton yalnız --kripton-arastirma ile (açık araştırma modu)
    kaynak, cikti = sys.argv[1], sys.argv[2]
    os.makedirs(cikti, exist_ok=True)
    coinler = sys.argv[3:] or sorted(f[:-4].replace("USDT", "") for f in os.listdir(kaynak) if f.endswith(".npz"))
    isler = [(os.path.join(kaynak, f"{c}USDT.npz"), cikti) for c in coinler]
    with Pool(min(4, len(isler)), initializer=kripton_kapi.arastirma_modu_ac if kripton_kapi.arastirma_modu() else None) as p:
        for r in p.imap_unordered(_is, isler): print(r, flush=True)
