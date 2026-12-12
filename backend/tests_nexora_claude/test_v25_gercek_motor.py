"""V25: GERÇEK nexora_robot motoru (V24 üretim kaynağı) + nexora_robot_motor adaptörü, Scalping ve Hyperliquid AYRI AYRI.
İzole: geçici veritabanı, sahte saat, ağ yok, emir yok. robot_bridge üretim kaynağı yok → yalnız arabirim ikizi (sahte_robot_bridge)."""
import importlib, json, os, sys, types
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nexora_claude import gercek_motor, kontrol, sunucu_baglama as SB      # noqa: E402
from nexora_claude.robot_yasam import RobotYasam                            # noqa: E402
import sahte_robot_bridge                                                   # noqa: E402
from test_kontrol_zinciri import LEG_HL, LEG_SCALP, O, Ortam                   # noqa: E402

M = 60000
T = 1_765_000_020_000 // M * M + 5 * M          # dakika sınırı


@pytest.fixture(autouse=True)
def temiz_ortam(monkeypatch):
    for k in ("NEXORA_ROBOT_MOTOR", "NEXORA_ORTAM", "NEXORA_HOST", "NEXORA_GERCEK_MOTOR_MODUL"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def motor(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "nexora_claude.robot_bridge", sahte_robot_bridge)
    import nexora_claude
    monkeypatch.setattr(nexora_claude, "robot_bridge", sahte_robot_bridge, raising=False)
    sahte_robot_bridge.ACILAN.clear(); sahte_robot_bridge.SCALP_KILIT["deger"] = None
    for m in ("nexora_robot", "nexora_robot_motor"):
        sys.modules.pop(m, None)
    monkeypatch.setenv("NEXORA_ROBOT_DB", str(tmp_path / "robot.sqlite3"))
    R = importlib.import_module("nexora_robot")
    NM = importlib.import_module("nexora_robot_motor")
    saat = {"t": T - 30_000}
    mot = NM.GercekRobotMotoru(saat=lambda: saat["t"])
    yield types.SimpleNamespace(R=R, NM=NM, m=mot, saat=saat, db=str(tmp_path / "robot.sqlite3"))
    for m in ("nexora_robot", "nexora_robot_motor"):                # test ikizli modül başka testlere sızmaz
        sys.modules.pop(m, None)


def gozlem_kaydi(R, t, *, bid=100.0, yon="LONG", p=0.7, oturum="s1", nesil=1):
    prof = {str(h): {"proxy_direction": yon, "proxy_probability_up": p} for h in (1, 3, 5, 15, 30, 60, 120, 180, 240)}
    return dict(kind="MINUTE_OBSERVATION", asset="BTC", session_id=oturum, generation=nesil, model_sha256=R.PIN,
                venue="hyperliquid", product="native_perpetual", sampled_health_ok=True, decision="WAIT",
                financial_approval=False, paper_enabled=False, orders_enabled=False, best_bid=bid, best_ask=bid + 0.01,
                top_bid_qty=1e6, top_ask_qty=1e6, minute_start_utc_ms=t, quote_event_ms=t + 500, quote_receive_ms=t + 700,
                finalized_receive_ms=t + 62_500, earliest_entry_proxy_ms=t + 2 * M, proxy_profiles=prof, model_history_minutes=600)


def isci(x, kayitlar, now):
    x.saat["t"] = now
    with x.R.tx(x.db) as c:
        x.R.process(c, kayitlar, now)


def durum(x, g):
    with x.R.tx(x.db) as c:
        return x.R.get(c, g)


def zincir(tmp_path, x):
    a = gercek_motor.GercekMotorAdaptoru(x.m)
    o = Ortam(tmp_path)
    o.yasam = RobotYasam(a, kilit_sorgu=a.kilitler)
    o.z = kontrol.KontrolZinciri(o.c, o.yasam, a.gozlem, saat=lambda: x.saat["t"])
    a.yapilandirma_bagla(lambda g: o.z.kayit(O, g)["config"])      # sunucu_baglama ile aynı bağ (depo yapılandırması)
    return o


def test_adaptor_sozlesmeye_uyar_emir_yolu_yok(motor):
    a = gercek_motor.GercekMotorAdaptoru(motor.m)
    assert a.orders_enabled is False and motor.m.orders_enabled is False and a.duraklatma_destekli is False
    assert not any(hasattr(motor.m, k) for k in ("order", "emir", "place_order", "submit"))


@pytest.mark.parametrize("g,leg,son_dk", [("scalp", LEG_SCALP, 3), ("hl", LEG_HL, 17)])
def test_gercek_motor_tam_dongu_ayri_ayri(tmp_path, motor, g, leg, son_dk):
    """Başlat → taze telemetri → sinyal → giriş → vade sonu kapanış (PnL) → durdur; diğer robot etkilenmez."""
    x = motor; o = zincir(tmp_path, x)
    kay = [gozlem_kaydi(x.R, T - M, bid=100.0)]
    isci(x, kay, T - M + 63_000)                                   # işçi zamanlayıcısı: başlatmadan önce de çalışır
    s, r = o.post(dict(leg, command_id=f"v25-{g}-1"))
    assert s == 200 and r["verified"], r.get("error")
    assert durum(x, g)["running"] is True and durum(x, "hl" if g == "scalp" else "scalp")["running"] is False
    rb = o.get()[1]["robots"][g]
    assert rb["running"] and rb["worker_fresh"] and rb["telemetry_source"] == "NEXORA_ROBOT_PROXY_V1"
    assert rb["model_hash"] == x.R.PIN and rb["worker_revision"] == rb["intent_revision"]
    for k in range(0, son_dk + 2):                                 # her dakika gözlem; fiyat yükselir
        t = T + k * M
        kay.append(gozlem_kaydi(x.R, t, bid=100.0 + 0.5 * (k + 1)))
        isci(x, kay[-25:], t + 63_000)
    islemler = []
    with x.R.tx(x.db) as c:
        islemler = [json.loads(v[0]) for v in c.execute("SELECT data FROM trades WHERE g=?", (g,))]
    kapanan = [p for p in islemler if p["status"] == "CLOSED"]
    assert kapanan and kapanan[0]["exit_reason"] == "EXPIRY" and kapanan[0]["pnl"] > 0, islemler
    assert kapanan[0]["direction"] == "LONG" and sahte_robot_bridge.ACILAN
    st = durum(x, g); assert abs(st["equity"] - (1000.0 + sum(p["pnl"] for p in kapanan))) < 1e-9     # muhasebe tutarlı
    from nexora_claude import muhasebe as MU                       # referans muhasebe ile çapraz kontrol
    for p in kapanan:
        cik = p["exit_proof"][0]
        if g == "scalp":
            orta = (cik["best_bid"] + cik["best_ask"]) / 2
            assert float(MU.scalp_pnl(MU.scalp_sonuc(p["direction"], str(p["entry_mid"]), str(orta)), str(p["stake"]))) == pytest.approx(p["pnl"])
        else:
            px = cik["best_bid"] if p["direction"] == "LONG" else cik["best_ask"]
            ref = MU.hl_pnl(p["direction"], str(p["stake"]), str(p["entry_price"]), str(px), "10", "0")      # motor: giriş nominalinin 10 bp'si
            assert float(ref.proxy_funding_haric) == pytest.approx(p["pnl"], rel=1e-9)
            assert ref.durum == "FUNDING_UNKNOWN"          # BULGU: motor PnL'i fonlama hariçtir (net değil)
    s, r = o.post({"group": g, "action": "stop", "command_id": f"v25-{g}-2"})
    assert s == 200 and r["verified"] and durum(x, g)["running"] is False and durum(x, g)["reason"] == "USER_STOP"


@pytest.mark.parametrize("g,leg", [("scalp", LEG_SCALP), ("hl", LEG_HL)])
def test_duraklat_desteklenmiyor_niyet_degismez(tmp_path, motor, g, leg):
    x = motor; o = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    o.post(dict(leg, command_id=f"p-{g}-1"))
    s, r = o.post({"group": g, "action": "pause", "command_id": f"p-{g}-2"})
    assert s == 409 and r["error"]["code"] == "PAUSE_UNSUPPORTED"
    rb = o.get()[1]["robots"][g]
    assert rb["intent"] == "RUNNING" and rb["running"] and durum(x, g)["running"] is True     # motor ve niyet tutarlı


@pytest.mark.parametrize("g,leg,neden", [("scalp", LEG_SCALP, "LOSS_BUDGET"), ("hl", LEG_HL, "LOSS_LIMIT")])
def test_motor_risk_kilidi_korunur(tmp_path, motor, g, leg, neden):
    x = motor; o = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    with x.R.tx(x.db) as c:
        s = x.R.get(c, g); s.update(running=False, reason=neden); x.R.save(c, g, s)
    s, r = o.post(dict(leg, command_id=f"k-{g}-1"))
    assert s == 409 and r["error"]["code"] == "LATCHED" and neden in r["error"]["message"]
    x.m.durdur(g)                                                  # STOP kilidi SİLMEZ
    assert durum(x, g)["reason"] == neden and durum(x, g)["running"] is False
    with pytest.raises(x.NM.MotorKilitli):
        x.m.baslat(g)


def test_veri_kesintisi_taze_sayilmaz_ve_isci_bayatligi(tmp_path, motor):
    x = motor; o = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    o.post(dict(LEG_SCALP, command_id="d-1"))
    isci(x, [gozlem_kaydi(x.R, T + 4 * M)], T + 10 * M)            # boşluk: güncel gözlem yok
    rb = o.get()[1]["robots"]["scalp"]
    assert rb["worker_fresh"] is False and rb["trading_ready"] is False and rb["data_reason"] is not None
    x.saat["t"] = T + 30 * M                                        # işçi hiç çalışmadı → nabız bayat
    rb = o.get()[1]["robots"]["scalp"]
    assert rb["worker_fresh"] is False and rb["running"] is False   # sağlıksız motor çalışıyor gösterilmez


def test_motor_zaten_calisiyorsa_baslat_tekrarlanmaz(motor):
    x = motor
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    x.m.baslat("hl"); bas = durum(x, "hl")["started"]
    x.m.baslat("hl")
    assert durum(x, "hl")["started"] == bas and durum(x, "hl")["running"] is True


def test_bridge_yoksa_zincir_kodlu_503(monkeypatch, tmp_path):
    """V26: robot_bridge artık depoda; yokluğu sys.modules[...]=None ile canlandırılır (koruma hâlâ kodlu 503)."""
    for m in ("nexora_robot", "nexora_robot_motor"):
        monkeypatch.delitem(sys.modules, m, raising=False)
    monkeypatch.setitem(sys.modules, "nexora_claude.robot_bridge", None)
    import nexora_claude
    monkeypatch.delattr(nexora_claude, "robot_bridge", raising=False)
    monkeypatch.setenv("NEXORA_GERCEK_MOTOR_MODUL", "nexora_robot_motor")
    monkeypatch.setenv("NEXORA_ROBOT_DB", str(tmp_path / "r.sqlite3"))
    with pytest.raises(SB.MotorYapilandirmaHatasi) as e:
        SB.motor_sec()
    assert e.value.kod == "ENGINE_CONTRACT_INVALID" and "robot_bridge" in e.value.mesaj


def test_gozlem_bilinmeyeni_sifir_yapmaz_db_yaratmaz(motor):
    g = motor.m.gozlem("scalp")                                     # motor veritabanı yok
    assert g["worker_heartbeat_ms"] is None and g["model_hash"] is None and g["feed_recv_ms"] is None
    assert gercek_motor.GercekMotorAdaptoru(motor.m).kilitler("scalp") == ["ENGINE_DB_MISSING"]      # V26: açık neden
    with pytest.raises(FileNotFoundError):
        motor.m.baslat("scalp")
    assert not os.path.exists(motor.db)
    with motor.R.tx(motor.db) as c:                                 # işçi kurdu, henüz çalışmadı
        pass
    g = motor.m.gozlem("scalp")
    assert g["worker_heartbeat_ms"] is None and g["model_hash"] is None and g["feed_recv_ms"] is None


@pytest.mark.parametrize("g,leg,deg", [("scalp", dict(LEG_SCALP, stake=25, horizons=[1, 3, 5]), {"stake": 25.0}),
                                       ("hl", dict(LEG_HL, stake=200, tp_pct=10, leverage=3), {"stake": 200.0, "tp_pct": 10.0, "leverage": 3.0})])
def test_uygulama_ayarlari_motora_ulasir(tmp_path, motor, g, leg, deg):
    x = motor; o = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    s, r = o.post(dict(leg, command_id=f"a-{g}"))
    assert s == 200, r.get("error")
    cfg = durum(x, g)["config"]
    assert all(cfg[k] == v for k, v in deg.items()), cfg


def test_hl_risk_siniri_motorda_kapatir_ve_kilitler(tmp_path, motor):
    x = motor; o = zincir(tmp_path, x)
    kay = [gozlem_kaydi(x.R, T - M, bid=100.0)]
    isci(x, kay, T - M + 63_000)
    s, r = o.post(dict(LEG_HL, loss_pct=1, command_id="r-1"))       # 1000 * %1 = 10 $ zarar sınırı
    assert s == 200, r.get("error")
    for k in range(0, 9):
        t = T + k * M
        kay.append(gozlem_kaydi(x.R, t, bid=100.0 if k < 5 else 85.0))     # girişten (T+3dk) sonra %15 düşüş
        isci(x, kay[-25:], t + 63_000)
    st = durum(x, "hl")
    with x.R.tx(x.db) as c:
        kap = [json.loads(v[0]) for v in c.execute("SELECT data FROM trades WHERE g='hl'")]
    assert any(p["status"] == "CLOSED" and p["exit_reason"] == "RISK" and p["pnl"] < -10 for p in kap), kap
    assert st["running"] is False and st["reason"] == "LOSS_LIMIT"
    s, r = o.post(dict(LEG_HL, command_id="r-2"))
    assert s == 409 and r["error"]["code"] == "LATCHED" and "LOSS_LIMIT" in r["error"]["message"]


@pytest.mark.parametrize("g,leg", [("scalp", LEG_SCALP), ("hl", LEG_HL)])
def test_yeniden_baslatma_sonrasi_stop_kalici_motoru_durdurur(tmp_path, motor, g, leg):
    x = motor; o = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    assert o.post(dict(leg, command_id=f"rs-{g}-1"))[0] == 200
    a = gercek_motor.GercekMotorAdaptoru(x.m)
    yeni = RobotYasam(a, kilit_sorgu=a.kilitler)
    assert yeni.durdur(g)["ok"] and durum(x, g)["running"] is False


def test_kilit_sorgusu_hatasi_niyetten_sonra_kacmaz(tmp_path, motor):
    x = motor; o = zincir(tmp_path, x)
    isci(x, [gozlem_kaydi(x.R, T - M)], T - M + 63_000)
    sayac = {"n": 0}
    def kirik(g):
        sayac["n"] += 1
        if sayac["n"] > 1:
            raise OSError("db kilitli")
        return []
    o.yasam.kilit_sorgu = kirik
    s, r = o.post(dict(LEG_HL, command_id="kk-1"))                  # istisna isle() dışına sızmaz, kodlu yanıt
    assert s in (409, 503) and r["error"]["code"] in ("LATCHED", "ENGINE_LATCH_UNKNOWN") and durum(x, "hl")["running"] is False


def test_besleme_tazeligi_en_eski_varliga_gore(motor):
    x = motor
    k = [gozlem_kaydi(x.R, T - M)]
    eski = dict(gozlem_kaydi(x.R, T - 3 * M), asset="ETH")             # 4 dk penceresinde, BTC den eski
    isci(x, k + [eski], T - M + 63_000)
    g = x.m.gozlem("scalp")
    assert len(durum(x, "scalp")["model"]) == 2
    assert g["feed_recv_ms"] == min(v["minute"] for v in durum(x, "scalp")["model"].values()) + M


def test_sayisal_olmayan_ayar_valueerror(motor):
    with pytest.raises(ValueError):
        motor.NM.motor_yapilandirmasi("hl", {"stake": "abc"})
    with pytest.raises(ValueError):
        motor.NM.motor_yapilandirmasi("hl", {"stake": True})
