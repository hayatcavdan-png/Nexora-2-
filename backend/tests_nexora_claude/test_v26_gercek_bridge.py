"""V26: GERÇEK nexora_robot motoru + GERÇEK nexora_claude/robot_bridge.py (V26 kurtarılan üretim kaynağı, SHA a2da66c6…).
Test ikizi YOK. İzole: geçici veritabanı, sahte saat, ağ yok, emir yok, üretim DB'sine yazma yok."""
import hashlib, importlib, json, os, sqlite3, sys, types
from contextlib import closing
from decimal import Decimal
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nexora_claude import depo, muhasebe as MU                               # noqa: E402
from test_kontrol_zinciri import LEG_HL, LEG_SCALP                           # noqa: E402
from test_v25_gercek_motor import M, T, gozlem_kaydi, isci, durum, zincir    # noqa: E402

BRIDGE_SHA = "a2da66c6a92c9750aaff22cc8e266bc0c490fc1fed901fef859acc053a020ed1"
GUN = 86_400_000


@pytest.fixture(autouse=True)
def temiz_ortam(monkeypatch):
    for k in ("NEXORA_ROBOT_MOTOR", "NEXORA_ORTAM", "NEXORA_HOST", "NEXORA_GERCEK_MOTOR_MODUL"):
        monkeypatch.delenv(k, raising=False)


def _modulleri_bosalt():
    for m in ("nexora_robot", "nexora_robot_motor", "nexora_robot_api", "nexora_claude.robot_bridge"):
        sys.modules.pop(m, None)
    import nexora_claude
    if "robot_bridge" in vars(nexora_claude):
        delattr(nexora_claude, "robot_bridge")


@pytest.fixture
def gmotor(tmp_path, monkeypatch):
    _modulleri_bosalt()
    monkeypatch.setenv("NEXORA_ROBOT_DB", str(tmp_path / "robot.sqlite3"))
    R = importlib.import_module("nexora_robot")
    NM = importlib.import_module("nexora_robot_motor")
    B = importlib.import_module("nexora_claude.robot_bridge")
    saat = {"t": T - 30_000}
    mot = NM.GercekRobotMotoru(saat=lambda: saat["t"])
    yield types.SimpleNamespace(R=R, NM=NM, B=B, m=mot, saat=saat, db=str(tmp_path / "robot.sqlite3"))
    _modulleri_bosalt()


def islemler(x, g):
    with x.R.tx(x.db) as c:
        return [json.loads(v[0]) for v in c.execute("SELECT data FROM trades WHERE g=?", (g,))]


def outbox(x):
    with closing(depo.ac(x.db)) as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='nc_outbox'").fetchone():
            return []
        return [json.loads(r[0]) for r in c.execute("SELECT payload_json FROM nc_outbox ORDER BY created_ms")]


def kosu(x, o, g, leg, fiyat, son_dk, cid):
    kay = [gozlem_kaydi(x.R, T - M, bid=100.0)]
    isci(x, kay, T - M + 63_000)
    s, r = o.post(dict(leg, command_id=cid))
    assert s == 200 and r["verified"], r.get("error")
    for k in range(0, son_dk + 2):
        t = T + k * M
        kay.append(gozlem_kaydi(x.R, t, bid=fiyat(k)))
        isci(x, kay[-25:], t + 63_000)
    return kay


def test_kaynak_gercek_bridge_ve_ikiz_degil(gmotor):
    yol = gmotor.B.__file__
    assert hashlib.sha256(open(yol, "rb").read()).hexdigest() == BRIDGE_SHA and "sahte" not in yol


# --- 1) Taze veritabanında ilk açılış ----------------------------------------------------------------------------
def test_taze_db_ilk_acilis_gocu_islemi_bozmaz(tmp_path, gmotor):
    """BULGU-V26-1 regresyonu: robot_bridge.opened → depo.migrate 'BEGIN IMMEDIATE' çalıştırır; motorun işlemi
    açıkken göç yoksa ilk açılış hata vermemeli. Adaptör başlatmadan ÖNCE (işlem dışında) göçü uygular."""
    x = gmotor; o = zincir(tmp_path, x)
    kosu(x, o, "scalp", LEG_SCALP, lambda k: 100.0 + 0.5 * (k + 1), 3, "v26-mig")
    acilan = [p for p in islemler(x, "scalp") if p["status"] in ("open", "CLOSED")]
    assert acilan, islemler(x, "scalp")
    assert [e["type"] for e in outbox(x)] == ["TRADE_OPENED"] * len(acilan)


# --- 2) Tam döngü, GERÇEK çıkış kararı ve GERÇEK bildirim kaydı ---------------------------------------------
def test_scalp_tam_dongu_gercek_bridge(tmp_path, gmotor):
    x = gmotor; o = zincir(tmp_path, x)
    kosu(x, o, "scalp", LEG_SCALP, lambda k: 100.0 + 0.5 * (k + 1), 3, "v26-s1")
    kap = [p for p in islemler(x, "scalp") if p["status"] == "CLOSED"]
    assert kap and all(p["exit_reason"] == "EXPIRY" for p in kap), kap      # scalp: tp_pct yok → yalnız vade
    assert kap[0]["pnl"] == pytest.approx(kap[0]["stake"] * 0.85)
    ev = [e for e in outbox(x) if e["group"] == "scalp"]
    assert len(ev) == len(kap)
    e = ev[0]
    assert e["mode"] == "VIRTUAL_PROXY_ONLY" and e["orders_enabled"] is False and e["payout"] == str(MU.PAYOUT)
    assert Decimal(e["stake_usd"]) == Decimal(str(kap[0]["stake"])) and e["channel"] == depo.KANAL["scalp"]
    s, r = o.post({"group": "scalp", "action": "stop", "command_id": "v26-s2"})
    assert s == 200 and durum(x, "scalp")["reason"] == "USER_STOP"


def test_hl_kar_al_gercek_muhasebe_hedefi(tmp_path, gmotor):
    """HL: GERÇEK bridge.exit_reason → muhasebe.cikis_nedeni. Fiyat %5'i aşınca TAKE_PROFIT (vade beklenmez)."""
    x = gmotor; o = zincir(tmp_path, x)
    kosu(x, o, "hl", LEG_HL, lambda k: 100.0 + 0.8 * (k + 1), 17, "v26-h1")
    kap = [p for p in islemler(x, "hl") if p["status"] == "CLOSED"]
    assert kap and kap[0]["exit_reason"] == "TAKE_PROFIT", kap
    p = kap[0]
    hedef = MU.hedefler(str(p["stake"]), str(p["tp_pct"]), str(p["sl_pct"]))
    assert Decimal(str(p["pnl"])) >= hedef.tp_usd and p["closed_at"] < T + (p["horizon"] + 2) * M + 63_000
    ev = [e for e in outbox(x) if e["group"] == "hl"][0]
    lev = p["leverage"]
    assert ev["nominal_usd"] == str(MU.dec(str(p["stake"]))) and ev["leverage"] == lev
    assert ev["margin_usd"] == str(MU.q2(MU.dec(str(p["stake"])) / MU.dec(str(lev))))
    assert ev["tp_target_usd"] == str(MU.q2(hedef.tp_usd)) and ev["sl_target_usd"] == str(MU.q2(hedef.sl_usd))


def test_hl_zarar_durdur_gercek(tmp_path, gmotor):
    """Fiyat %10'dan fazla düşünce STOP_LOSS; hesap risk sınırına (loss_pct 10 → 100 USD) ulaşılmadığından robot çalışır."""
    x = gmotor; o = zincir(tmp_path, x)
    kosu(x, o, "hl", LEG_HL, lambda k: 100.0 if k < 4 else 85.0, 8, "v26-h2")
    kap = [p for p in islemler(x, "hl") if p["status"] == "CLOSED"]
    assert kap and kap[0]["exit_reason"] == "STOP_LOSS", kap
    assert durum(x, "hl")["running"] is True


def test_hl_hesap_riski_gercek_loss_limit(tmp_path, gmotor):
    """risk_hit → GERÇEK bridge 'LOSS_LIMIT' (V25 ikizi 'RISK' döndürüyordu); motor LOSS_LIMIT ile durur, yeni start 409."""
    x = gmotor; o = zincir(tmp_path, x)
    leg = dict(LEG_HL, stake=1000, loss_pct=1)
    kosu(x, o, "hl", leg, lambda k: 100.0 if k < 4 else 97.0, 8, "v26-h3")
    kap = [p for p in islemler(x, "hl") if p["status"] == "CLOSED"]
    assert kap and kap[0]["exit_reason"] == "LOSS_LIMIT", kap
    st = durum(x, "hl"); assert st["running"] is False and st["reason"] == "LOSS_LIMIT"
    s, r = o.post(dict(leg, command_id="v26-h3b"))
    assert s == 409 and r["error"]["code"] == "LATCHED" and "LOSS_LIMIT" in r["error"]["message"]


# --- 3) Outbox tekilleştirme ve yeniden oynatma ----------------------------------------------------------------
def test_outbox_tekil_ve_yeniden_oynatma_idempotent(tmp_path, gmotor):
    x = gmotor; o = zincir(tmp_path, x)
    kay = kosu(x, o, "scalp", LEG_SCALP, lambda k: 100.0 + 0.5 * (k + 1), 3, "v26-d1")
    once_ev, once_tr = outbox(x), islemler(x, "scalp")
    isci(x, kay[-25:], T + 5 * M + 63_000)                       # aynı kayıtlar tekrar işlenir
    assert outbox(x) == once_ev and islemler(x, "scalp") == once_tr
    p = dict(once_tr[0], status="open")
    with x.R.tx(x.db) as c:                                       # aynı işlem iki kez bildirilse bile tek satır
        x.B.opened(c, p, T); x.B.opened(c, p, T + 1)
    assert len(outbox(x)) == len(once_ev)


def test_opened_islem_disinda_reddedilir(gmotor):
    with closing(sqlite3.connect(":memory:")) as c, pytest.raises(ValueError):
        gmotor.B.opened(c, {"status": "open"}, T)


# --- 4) scalp_risk: UTC gün dönümü ve yeniden başlatma (politika: kilit OTOMATİK gevşemez) ---------------------
def _durum(cfg, equity=1000.0):
    return {"equity": equity, "config": dict(dict(risk_enabled=True, stake=10.0, loss_pct=10.0), **cfg)}


@pytest.mark.parametrize("cfg,pnls,kilit", [
    ({"loss_streak_limit": 2}, [-10.0, -10.0], "LOSS_STREAK"),
    ({"daily_profit_pct": 1.0}, [8.5, 8.5], "PROFIT_LOCK"),
])
def test_scalp_risk_gun_donumunde_kilit_ve_seri_korunur(gmotor, cfg, pnls, kilit):
    B = gmotor.B; s = _durum(cfg); t0 = (T // GUN) * GUN + 3_600_000
    for i, p in enumerate(pnls):
        s["equity"] += p
        assert B.scalp_risk(s, t0 + i * M, pnl=p) in (None, kilit)
    assert s["scalp_risk"]["latch"] == kilit
    seri = s["scalp_risk"]["streak"]
    yeniden = json.loads(json.dumps(s))                           # yeniden başlatma: durum JSON'dan geri yüklenir
    for st in (s, yeniden):
        assert B.scalp_risk(st, t0 + GUN) == kilit                # ertesi UTC günü: kilit sürer
        r = st["scalp_risk"]
        assert r["day"] == (t0 + GUN) // GUN and r["pnl"] == 0 and r["opening"] == st["equity"] and r["streak"] == seri


def test_scalp_risk_gun_icinde_gecerli_ve_gece_yarisi_siniri(gmotor):
    B = gmotor.B; s = _durum({"loss_streak_limit": 3}); gun = (T // GUN) * GUN
    s["equity"] -= 10; B.scalp_risk(s, gun + GUN - 1, pnl=-10.0)
    assert s["scalp_risk"]["day"] == gun // GUN
    s["equity"] -= 10; B.scalp_risk(s, gun + GUN, pnl=-10.0)      # 00:00:00.000 UTC → yeni gün
    r = s["scalp_risk"]
    assert r["day"] == gun // GUN + 1 and r["pnl"] == -10.0 and r["streak"] == 2 and "latch" not in r


def test_scalp_risk_kapaliyken_kilit_uretmez_ama_sayar(gmotor):
    s = _durum({"loss_streak_limit": 1}); s["config"]["risk_enabled"] = False
    assert gmotor.B.scalp_risk(s, T, pnl=-10.0) is None and s["scalp_risk"]["streak"] == 1


def test_motor_kilidi_stop_sonrasi_ve_gun_donumunde_gizlenmez(tmp_path, gmotor):
    """Scalp kilidi s['scalp_risk']['latch'] içinde; üretim STOP'u 'reason'ı USER_STOP yapsa da adaptör kilidi raporlar,
    zincir START'ı niyet yazmadan 409 LATCHED ile reddeder. Gün dönümü kilidi kaldırmaz."""
    x = gmotor; o = zincir(tmp_path, x)
    leg = dict(LEG_SCALP, loss_streak_limit=1)
    kosu(x, o, "scalp", leg, lambda k: 100.0 - 0.5 * (k + 1), 3, "v26-k1")
    st = durum(x, "scalp")
    assert st["running"] is False and st["reason"] == "LOSS_STREAK" and st["scalp_risk"]["latch"] == "LOSS_STREAK"
    with x.R.tx(x.db) as c:                                       # üretim yolu STOP: reason USER_STOP olur
        x.R.command(c, "scalp", "stop", {}, T + 10 * M)
    assert durum(x, "scalp")["reason"] == "USER_STOP"
    x.saat["t"] = T + GUN + 10 * M
    assert x.m.kilitler("scalp") == ["LOSS_STREAK"]
    g = x.m.gozlem("scalp")
    assert g["engine_latch"] == "LOSS_STREAK" and g["engine_latch_scope"] == "PERSISTENT"
    s, r = o.post(dict(leg, command_id="v26-k2"))
    assert s == 409 and r["error"]["code"] == "LATCHED" and "LOSS_STREAK" in r["error"]["message"]
    assert durum(x, "scalp")["running"] is False


@pytest.mark.parametrize("neden,kapsam", [("PROFIT_LOCK", "DAILY_NO_AUTO_RESET"), ("LOSS_BUDGET", "DAILY_NO_AUTO_RESET"),
                                          ("LOSS_STREAK", "PERSISTENT"), ("LOSS_LIMIT", "PERSISTENT"),
                                          ("CAPITAL_LIMIT", "PERSISTENT"), ("LATE_INVALIDATION", "PERSISTENT"),
                                          ("BILINMEYEN_X", "PERSISTENT")])
def test_kilit_kapsami_siniflandirilir(gmotor, neden, kapsam):
    assert gmotor.NM.kilit_kapsami(neden) == kapsam


def test_db_yoksa_kilit_nedeni_acik(tmp_path, monkeypatch):
    _modulleri_bosalt()
    monkeypatch.setenv("NEXORA_ROBOT_DB", str(tmp_path / "yok" / "robot.sqlite3"))
    NM = importlib.import_module("nexora_robot_motor")
    try:
        assert NM.GercekRobotMotoru().kilitler("hl") == ["ENGINE_DB_MISSING"]
        assert not (tmp_path / "yok").exists()
    finally:
        _modulleri_bosalt()


# --- 5) HL muhasebe: ücret, funding, net PnL, pozisyon -----------------------------------------------------------
def test_hl_ucret_funding_net_ve_pozisyon(tmp_path, gmotor):
    x = gmotor; o = zincir(tmp_path, x)
    leg = dict(LEG_HL, stake=300, leverage=3)
    kosu(x, o, "hl", leg, lambda k: 100.0 + 0.8 * (k + 1), 17, "v26-a1")
    p = [p for p in islemler(x, "hl") if p["status"] == "CLOSED"][0]
    cik = p["exit_proof"][0]["best_bid"]
    ref = MU.hl_pnl("LONG", str(p["stake"]), str(p["entry_price"]), str(cik), "10", "0")
    assert float(ref.proxy_funding_haric) == pytest.approx(p["pnl"], rel=1e-9)
    assert float(ref.ucret) == pytest.approx(p["stake"] * 0.001)  # motor ücreti: giriş nominalinin 10 bp'si, çıkış 0
    assert ref.durum == "FUNDING_UNKNOWN" and ref.net is None     # net PnL BLOCKED: funding kaynağı yok
    assert float(ref.miktar) == pytest.approx(p["stake"] / p["entry_price"])        # pozisyon büyüklüğü
    st = durum(x, "hl"); assert st["equity"] == pytest.approx(1000.0 + p["pnl"])
    ev = [e for e in outbox(x) if e["group"] == "hl"][0]
    assert ev["margin_usd"] == "100.00" and ev["leverage"] == 3


# --- 6) APK durumu ↔ gerçek motor durumu uzlaştırma (yeniden başlatma / zincir dışı komut) ------------------------
def test_motor_disaridan_calisirken_zincir_uyumsuzlugu_acik_ve_stop_uzlastirir(tmp_path, gmotor):
    """Sunucu yeniden başladı (bellekteki işçi STOPPED) ama motor çalışıyor → running=false İDDİA EDİLMEZ gibi gizlenmez:
    reason ENGINE_STATE_MISMATCH, engine_running=true, trading_ready=false. Zincir STOP motoru gerçekten durdurur."""
    x = gmotor; o = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    with x.R.tx(x.db) as c:                                       # üretim yolu / önceki süreç motoru başlatmış
        x.R.command(c, "hl", "start", {}, T)
    rb = o.get()[1]["robots"]["hl"]
    assert rb["engine_running"] is True and rb["running"] is False and rb["trading_ready"] is False
    assert rb["reason"] == "ENGINE_STATE_MISMATCH"
    s, r = o.post({"group": "hl", "action": "stop", "command_id": "v26-u1"})
    assert s == 200 and durum(x, "hl")["running"] is False
    rb = o.get()[1]["robots"]["hl"]
    assert rb["engine_running"] is False and rb["reason"] != "ENGINE_STATE_MISMATCH"


def test_motor_disaridan_calisirken_zincir_start_benimser(tmp_path, gmotor):
    x = gmotor; o = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    with x.R.tx(x.db) as c:
        x.R.command(c, "scalp", "start", {}, T - M + 64_000)
    started = durum(x, "scalp")["started"]
    s, r = o.post(dict(LEG_SCALP, command_id="v26-u2"))
    assert s == 200 and r["verified"]
    assert durum(x, "scalp")["started"] == started                # ikinci başlatma yok (idempotent benimseme)
    rb = o.get()[1]["robots"]["scalp"]
    assert rb["running"] is True and rb["engine_running"] is True and rb["reason"] != "ENGINE_STATE_MISMATCH"


def test_zincir_calisirken_motor_disaridan_durursa_running_false(tmp_path, gmotor):
    x = gmotor; o = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    assert o.post(dict(LEG_HL, command_id="v26-u3"))[0] == 200
    with x.R.tx(x.db) as c:                                       # üretim yolu STOP (zincir dışı)
        x.R.command(c, "hl", "stop", {}, T)
    rb = o.get()[1]["robots"]["hl"]
    assert rb["running"] is False and rb["trading_ready"] is False and rb["engine_running"] is False
    assert rb["reason"] == "ENGINE_STOPPED_EXTERNALLY"


def test_motor_kendi_kilidiyle_durunca_zincir_running_false_ve_kilit(tmp_path, gmotor):
    x = gmotor; o = zincir(tmp_path, x)
    leg = dict(LEG_HL, stake=1000, loss_pct=1)
    kosu(x, o, "hl", leg, lambda k: 100.0 if k < 4 else 97.0, 8, "v26-u4")
    rb = o.get()[1]["robots"]["hl"]
    assert rb["running"] is False and rb["reason"] == "LOSS_LIMIT" and rb["engine_latch_scope"] == "PERSISTENT"


# --- 7) 60/180 sn sözleşmesi: iki katman, eşikler DEĞİŞTİRİLMEDİ, sıkı olan kazanır -----------------------------------
@pytest.mark.parametrize("yas_s,zincir_taze,motor_taze", [(30, True, True), (90, False, True), (200, False, False)])
def test_60_180_katmanli_tazelik(tmp_path, gmotor, yas_s, zincir_taze, motor_taze):
    from nexora_claude import kontrol
    assert kontrol.ESIK["hl"]["heartbeat_s"] == 60 and kontrol.ESIK["scalp"]["heartbeat_s"] == 60
    x = gmotor; o = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    assert o.post(dict(LEG_HL, command_id=f"v26-t{yas_s}"))[0] == 200
    x.saat["t"] = T - M + 63_000 + yas_s * 1000
    g = x.m.gozlem("hl")
    assert g["engine_worker_fresh"] is motor_taze and g["engine_worker_fresh_s"] == 180
    rb = o.get()[1]["robots"]["hl"]
    assert rb["worker_fresh"] is zincir_taze and rb["trading_ready"] is (zincir_taze and rb["running"])
    if not zincir_taze:
        assert rb["data_reason"] == "WORKER_STALE" and rb["reason"] in ("PAUSED_DATA", "ENGINE_UNHEALTHY")
    if not motor_taze:                                            # motorun kendi işçisi 180 sn sonra WORKER_GAP ile duraklatır
        with x.R.tx(x.db) as c:
            s = x.R.get(c, "hl")
            if x.saat["t"] - s["updated"] > 180000:
                x.R.pause(c, "hl", s, x.saat["t"], "WORKER_GAP"); x.R.save(c, "hl", s)
        assert durum(x, "hl")["pause_cause"] == "WORKER_GAP"


def test_sunucu_yeniden_baslatma_kalici_niyet_ve_calisan_motor(tmp_path, gmotor):
    """Süreç yeniden başlar: depo niyeti RUNNING, yeni bellek işçisi STOPPED, motor hâlâ çalışıyor → ENGINE_STATE_MISMATCH,
    running=false İDDİASI çelişki olarak işaretlenir (APK NOT_VERIFIED + STOP açık). STOP motoru gerçekten durdurur."""
    x = gmotor; o1 = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    assert o1.post(dict(LEG_SCALP, command_id="v26-r1"))[0] == 200
    o2 = zincir(tmp_path, x)                                      # aynı depo, yeni süreç
    rb = o2.get()[1]["robots"]["scalp"]
    assert rb["intent"] == "RUNNING" and rb["engine_running"] is True and rb["running"] is False
    assert rb["reason"] == "ENGINE_STATE_MISMATCH" and rb["trading_ready"] is False
    s, r = o2.post({"group": "scalp", "action": "stop", "command_id": "v26-r2"})
    assert s == 200 and durum(x, "scalp")["running"] is False and durum(x, "scalp")["reason"] == "USER_STOP"
