#!/usr/bin/env python3
"""V32 robot defter tutarlılık denetimi — SALT OKUNUR (sqlite mode=ro). Yalnız YEDEK KOPYA üzerinde çalıştırın.

Eski defter (robot + trades) ile yeni tablolar (nc_outbox, nc_trade, nc_migration) arasındaki tutarlılığı ölçer.
Sonuç: TUTARLI (çıkış 0) | TUTARSIZ (çıkış 1) | KANIT_YOK (çıkış 2: dosya/tablo/satır eksik, bozuk dosya veya BOŞ
defter — karar verilemez).

Önemli: nc_trade=0 bir BAŞARI kanıtı DEĞİLDİR. Üretim akışında nc_trade hiç yazılmaz; boş olması yalnız ikinci bir
defter yazarının olmadığını gösterir. Veri bütünlüğü kararı robot/trades/nc_outbox değişmezlerinden verilir.
Değişmezler (nexora_robot.py): equity = 1000 + Σ pnl(status=CLOSED) (VOID kaydı pnl=None ve equity'den düşülmüş);
açık pozisyon robot.pending'de, trades'te değil; her TRADE_OPENED olayı açılmış bir işleme eşlenir.
Kullanım: python3 robot_defter_denetim.py /yedek/robot.sqlite3"""
import hashlib, json, sqlite3, sys
from pathlib import Path

TOHUM_EQUITY = 1000.0
TOLERANS = 1e-6
TABLOLAR = {"nc_migration", "nc_robot", "nc_command", "nc_trade", "nc_outbox", "nc_ack", "nc_prefs", "nc_device",
            "robot", "trades", "sqlite_sequence"}
ACILMIS = ("open", "CLOSED", "VOID")


def _ac(yol):
    p = Path(yol)
    if not p.is_file():
        raise FileNotFoundError(yol)
    c = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _tid(islem_id):
    return hashlib.sha256(islem_id.encode()).hexdigest()[:32]


class KanitYok(Exception):
    pass


def _grup(c, g, bulgu):
    satir = c.execute("SELECT data FROM robot WHERE g=?", (g,)).fetchone()
    if satir is None:
        raise KanitYok(f"robot tablosunda '{g}' satırı yok")
    s = json.loads(satir[0])
    tr = [json.loads(r[0]) for r in c.execute("SELECT data FROM trades WHERE g=?", (g,))]
    kapali = [p for p in tr if p.get("status") == "CLOSED"]
    beklenen = TOHUM_EQUITY + sum(float(p.get("pnl") or 0) for p in kapali)
    if abs(float(s["equity"]) - beklenen) > TOLERANS:
        bulgu.append(f"{g}: equity {s['equity']} ≠ 1000 + ΣPnL(CLOSED) = {beklenen} (çift/eksik muhasebe)")
    acik = s.get("pending") if isinstance(s.get("pending"), dict) else None
    ids = {p.get("id") for p in tr}
    if acik and acik.get("id") in ids:
        bulgu.append(f"{g}: açık pozisyon hem pending hem trades'te (çift kayıt)")
    acilmis = {_tid(p["id"]) for p in tr if p.get("status") in ACILMIS}
    if acik and acik.get("status") == "open":
        acilmis.add(_tid(acik["id"]))
    olay = [r["trade_id"] for r in c.execute(
        "SELECT trade_id FROM nc_outbox WHERE grp=? AND event_type='TRADE_OPENED'", (g,))]
    yetim = sorted(set(olay) - acilmis)
    if yetim:
        bulgu.append(f"{g}: {len(yetim)} TRADE_OPENED olayı açılmış bir işleme eşlenmiyor (yetim bildirim)")
    if len(olay) != len(set(olay)):
        bulgu.append(f"{g}: aynı işlem için birden fazla TRADE_OPENED (çift bildirim)")
    return {"islem": len(tr), "kapali": len(kapali), "equity": s["equity"], "beklenen_equity": round(beklenen, 6),
            "acik_pozisyon": bool(acik and acik.get("status") == "open"), "bildirim": len(olay),
            "bildirimsiz_acilis": len(acilmis - set(olay))}


def denetle(yol):
    try:
        c = _ac(yol)
    except (FileNotFoundError, sqlite3.Error) as e:
        return 2, {"karar": "KANIT_YOK", "neden": type(e).__name__}
    try:
        return _denetle(c)
    except KanitYok as e:
        return 2, {"karar": "KANIT_YOK", "neden": str(e)}
    except (sqlite3.DatabaseError, ValueError, KeyError, TypeError) as e:   # bozuk dosya/JSON: karar verilemez
        return 2, {"karar": "KANIT_YOK", "neden": f"okunamadı: {type(e).__name__}"}
    finally:
        c.close()


def _denetle(c):
    tablolar = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {"robot", "trades", "nc_outbox", "nc_trade", "nc_migration"} <= tablolar:
        return 2, {"karar": "KANIT_YOK", "neden": "tablo eksik", "tablolar": sorted(tablolar)}
    bulgu = []
    butunluk = c.execute("PRAGMA integrity_check").fetchone()[0]
    if butunluk != "ok":
        bulgu.append(f"integrity_check: {butunluk}")
    surumler = [r[0] for r in c.execute("SELECT version FROM nc_migration ORDER BY version")]
    if surumler != [1]:                     # V32 yalnız göç-1'i tanır; yeni göç bu aracın güncellenmesini gerektirir
        bulgu.append(f"nc_migration {surumler} ≠ [1]")
    nc_trade = c.execute("SELECT COUNT(*) FROM nc_trade").fetchone()[0]
    if nc_trade:
        bulgu.append(f"nc_trade {nc_trade} satır: ikinci defter yazarı var (çift muhasebe riski)")
    gruplar = {g: _grup(c, g, bulgu) for g in ("scalp", "hl")}
    rapor = {"bulgular": bulgu, "tablo_sayisi": len(tablolar),
             "eksik_tablo": sorted(TABLOLAR - tablolar), "user_version": c.execute("PRAGMA user_version").fetchone()[0],
             "nc_migration": surumler, "nc_trade_satir": nc_trade,
             "nc_trade_yorumu": "Beklenen boş; aktarım/göç başarısını KANITLAMAZ (üretimde yazılmaz).",
             "gruplar": gruplar}
    if bulgu:
        return 1, {"karar": "TUTARSIZ", **rapor}
    if not any(g["islem"] or g["bildirim"] or g["acik_pozisyon"] for g in gruplar.values()):
        return 2, {"karar": "KANIT_YOK", "neden": "defter boş: tutarlılık değişmezleri sınanacak kayıt yok", **rapor}
    return 0, {"karar": "TUTARLI", **rapor}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("kullanım: robot_defter_denetim.py <yedek robot.sqlite3>", file=sys.stderr)
        sys.exit(2)
    kod, rapor = denetle(sys.argv[1])
    print(json.dumps(rapor, ensure_ascii=False, indent=1))
    sys.exit(kod)
