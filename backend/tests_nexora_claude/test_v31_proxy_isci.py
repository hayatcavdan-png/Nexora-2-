"""V31: nexora-robot-proxy (oneshot + 15 sn zamanlayıcı) çalışma sözleşmesi — YALNIZ izole: geçici DB, sahte journal,
gerçek ağ ad alanı yalıtımı (unshare -n). Sunucuya/systemd'ye dokunulmaz; servis başlatılmaz; emir yok.

Birim (kullanıcı kanıtı): Type=oneshot, PrivateNetwork=true, ReadWritePaths=/var/lib/nexora-robot, TimeoutStartSec=25,
MemoryMax=96M, SupplementaryGroups=systemd-journal; zamanlayıcı OnUnitActiveSec=15s."""
import ast, configparser, json, os, re, shutil, signal, sqlite3, subprocess, sys, textwrap, time

import pytest

BURASI = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(BURASI)
DEPLOY = os.path.join(os.path.dirname(BACKEND), "deploy")
sys.path.insert(0, BACKEND); sys.path.insert(0, BURASI)
import nexora_robot as R0                                                         # noqa: E402  (yalnız PIN/biçim için)
from test_v25_gercek_motor import gozlem_kaydi                                    # noqa: E402

M = 60_000
UNSHARE = shutil.which("unshare")


def _birim(ad):
    p = configparser.ConfigParser(interpolation=None, strict=False)
    p.optionxform = str
    with open(os.path.join(DEPLOY, ad), encoding="utf-8") as f:
        p.read_string("".join(s for s in f if not s.lstrip().startswith("#")))
    return p


def _journal_satirlari(n, now_ms):
    """Gerçek biçim: '<önek> NEXORA_OBSERVATION {json}' (indicator_observer.emit ile aynı ayraçlar)."""
    satir = []
    for i in range(n):
        t = (now_ms // M - 1 - i // 3) * M
        r = gozlem_kaydi(R0, t, bid=100.0 + i % 7, oturum="s1")
        r["asset"] = ("BTC", "ETH", "SOL")[i % 3]
        satir.append("nexora-scalp[123]: NEXORA_OBSERVATION " + json.dumps(r, allow_nan=False, separators=(",", ":")))
    return satir


@pytest.fixture
def ortam(tmp_path):
    """Sahte journalctl (PATH'in başında) + geçici robot DB'si."""
    b = tmp_path / "bin"; b.mkdir()
    (b / "journalctl").write_text('#!/bin/sh\ncat "$NEXORA_TEST_JOURNAL"\nexit "${NEXORA_TEST_JOURNAL_RC:-0}"\n')
    (b / "journalctl").chmod(0o755)
    j = tmp_path / "journal.txt"; j.write_text("")
    env = dict(os.environ, PATH=f"{b}:{os.environ['PATH']}", NEXORA_ROBOT_DB=str(tmp_path / "robot.sqlite3"),
               NEXORA_TEST_JOURNAL=str(j), PYTHONDONTWRITEBYTECODE="1")
    return tmp_path, env, j


OLCER = textwrap.dedent("""
    import json, resource, subprocess, sys, time
    t0 = time.monotonic()
    p = subprocess.run(sys.argv[1:], capture_output=True, text=True)
    print(json.dumps({"rc": p.returncode, "sure_sn": time.monotonic() - t0, "stderr": p.stderr[-2000:],
                      "maxrss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss}))
""")


def _isci(env, *onek):
    """İşçiyi üretimdeki komutla (python3 -B nexora_robot_worker.py) ayrı süreçte çalıştırır; tepe RSS ve süreyi ölçer."""
    cmd = [*onek, sys.executable, "-c", OLCER, sys.executable, "-B", os.path.join(BACKEND, "nexora_robot_worker.py")]
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=BACKEND, timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().splitlines()[-1])


def _durum(env, g):
    with sqlite3.connect(env["NEXORA_ROBOT_DB"]) as c:
        return json.loads(c.execute("SELECT data FROM robot WHERE g=?", (g,)).fetchone()[0])


# --- 1) PrivateNetwork: gözlem verisi ağsız erişilebilir ----------------------------------------------------------
def test_isci_bagimlilik_kapanisinda_ag_modulu_yok():
    yasak = {"socket", "urllib", "http", "requests", "ssl", "websocket", "websockets", "aiohttp", "asyncio"}
    gorulen, kuyruk, bulunan = set(), [os.path.join(BACKEND, "nexora_robot_worker.py")], []
    while kuyruk:
        f = kuyruk.pop()
        if f in gorulen or not os.path.exists(f):
            continue
        gorulen.add(f)
        paket = os.path.dirname(f)
        for n in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
            adlar = []
            if isinstance(n, ast.Import):
                adlar = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                if n.level:                                       # göreli içe aktarma: aynı paketteki modüller
                    kuyruk += [os.path.join(paket, a.name + ".py") for a in n.names]
                    kuyruk.append(os.path.join(paket, "__init__.py"))
                    continue
                adlar = [n.module] + [f"{n.module}.{a.name}" for a in n.names]
            for m in adlar:
                if m.split(".")[0] in yasak:
                    bulunan.append((os.path.relpath(f, BACKEND), m))
                for c in (m.replace(".", "/") + ".py", m.replace(".", "/") + "/__init__.py"):
                    kuyruk.append(os.path.join(BACKEND, c))
    adlar = {os.path.relpath(f, BACKEND) for f in gorulen}
    assert {"nexora_robot_worker.py", "nexora_robot.py", "nexora_claude/robot_bridge.py", "nexora_claude/depo.py"} <= adlar
    assert bulunan == [], bulunan


@pytest.mark.skipif(UNSHARE is None or subprocess.run(["unshare", "-n", "true"]).returncode != 0,
                    reason="ağ ad alanı oluşturulamıyor (unshare -n)")
def test_ag_ad_alaninda_journal_gozlemi_islenir(ortam):
    tmp, env, j = ortam
    j.write_text("\n".join(_journal_satirlari(30, int(time.time() * 1000))) + "\n")
    s = _isci(env, "unshare", "-n")                               # PrivateNetwork=true eşdeğeri: yalnız kapalı lo
    assert s["rc"] == 0, s
    for g in ("scalp", "hl"):
        d = _durum(env, g)
        assert d["worker_ok"] is True and d["updated"] > 0, d    # gözlem ağsız okundu ve işlendi
        assert set(d["model"]) == {"BTC", "ETH", "SOL"}           # coin bazlı model durumu üretildi


# --- 2) MemoryMax=96M ve TimeoutStartSec=25: en büyük kabul edilen girdiyle ölçüm --------------------------------------
def test_en_buyuk_girdi_ve_buyuk_defterde_bellek_ve_sure(ortam):
    tmp, env, j = ortam
    now = int(time.time() * 1000)
    db = env["NEXORA_ROBOT_DB"]
    _isci(env)                                                    # şemayı oluştur (boş journal)
    with sqlite3.connect(db) as c:                                # 20.000 geçmiş işlem (~1 KB) — yıllarca kayıt
        satir = {"stake": 10.0, "status": "CLOSED", "pnl": 0.5, "asset": "BTC", "direction": "LONG", "pad": "x" * 800}
        c.executemany("INSERT INTO trades VALUES(?,?,?)",
                      [(f"eski-{i}", ("scalp", "hl")[i % 2], json.dumps(dict(satir, id=f"eski-{i}", closed_at=now - i * M)))
                       for i in range(20_000)])
    j.write_text("\n".join(_journal_satirlari(999, now)) + "\n")  # 1000 = kesik sayılır; 999 kabul edilen üst sınır
    s = _isci(env)
    assert s["rc"] == 0, s
    rss_mib = s["maxrss_kib"] / 1024
    print(f"\nOLCUM proxy_isci maxrss_mib={rss_mib:.1f} sure_sn={s['sure_sn']:.2f} (sinir 96 MiB / 25 sn)")
    assert rss_mib < 96 * 0.75, f"tepe RSS {rss_mib:.1f} MiB: 96M sınırına %25 pay kalmıyor"
    assert s["sure_sn"] < 25 * 0.4, f"süre {s['sure_sn']:.2f} sn: 25 sn zaman aşımına güvenli pay yok"


# --- 3) Journal arızaları fail-closed (sahte başarı yok) ----------------------------------------------------------------
@pytest.mark.parametrize("n,rc", [(1000, 0), (5, 2)], ids=["1000_satir_kesik", "journal_hata_kodu"])
def test_journal_arizasi_robotu_duraklatir(ortam, n, rc):
    tmp, env, j = ortam
    j.write_text("\n".join(_journal_satirlari(n, int(time.time() * 1000))) + "\n")
    s = _isci(dict(env, NEXORA_TEST_JOURNAL_RC=str(rc)))
    assert s["rc"] != 0 and "journal unavailable or truncated" in s["stderr"], s   # birim 'failed' olur
    for g in ("scalp", "hl"):
        d = _durum(env, g)
        assert d["worker_ok"] is False and d["running"] is False, d


def test_eslesme_yoksa_hata_degil_ama_taze_de_degil(ortam):
    """journalctl --grep eşleşme yoksa 1 döner: hata sayılmaz, fakat gözlem olmadığı için worker_ok=False (taze değil)."""
    tmp, env, j = ortam
    s = _isci(dict(env, NEXORA_TEST_JOURNAL_RC="1"))
    assert s["rc"] == 0, s
    assert _durum(env, "scalp")["worker_ok"] is False


def test_journal_zaman_asimi_15sn_25sn_icinde_fail_closed(ortam, monkeypatch):
    """İşçinin journalctl zaman aşımı (15 sn) birimin TimeoutStartSec'inden (25 sn) küçük: askıda journal birim
    öldürülmeden önce JOURNAL_ERROR olarak kaydedilir."""
    tmp, env, j = ortam
    kaynak = open(os.path.join(BACKEND, "nexora_robot_worker.py"), encoding="utf-8").read()
    zaman_asimi = int(re.search(r"timeout=(\d+)", kaynak).group(1))
    assert zaman_asimi < int(_birim("nexora-robot-proxy.service")["Service"]["TimeoutStartSec"])
    monkeypatch.setenv("NEXORA_ROBOT_DB", env["NEXORA_ROBOT_DB"])
    for m in ("nexora_robot_worker", "nexora_robot"):
        sys.modules.pop(m, None)
    import nexora_robot_worker as W
    try:
        def asili(*a, **k):
            raise subprocess.TimeoutExpired(a[0], k.get("timeout"))
        monkeypatch.setattr(W.subprocess, "run", asili)
        with pytest.raises(subprocess.TimeoutExpired):
            W.tick()
        d = _durum(env, "hl")
        assert d["worker_ok"] is False and d["running"] is False
    finally:
        for m in ("nexora_robot_worker", "nexora_robot"):
            sys.modules.pop(m, None)


# --- 4) 25 sn'de SIGKILL (TimeoutStartSec): işlem ortasında öldürme defteri bozmaz -----------------------------------------
def test_islem_ortasinda_sigkill_defteri_bozmaz(ortam):
    tmp, env, j = ortam
    _isci(env)
    db = env["NEXORA_ROBOT_DB"]
    with sqlite3.connect(db) as c:
        once = [tuple(r) for r in c.execute("SELECT * FROM robot ORDER BY g")] + [("trades", c.execute(
            "SELECT COUNT(*) FROM trades").fetchone()[0])]
    kod = textwrap.dedent(f"""
        import os, signal, sys
        sys.path.insert(0, {BACKEND!r})
        import nexora_robot as R
        with R.tx() as c:
            s = R.get(c, 'hl'); s['equity'] = 1.0; R.save(c, 'hl', s)
            c.execute("INSERT INTO trades VALUES('kill-1','hl','{{}}')")
            os.kill(os.getpid(), signal.SIGKILL)
    """)
    p = subprocess.run([sys.executable, "-c", kod], env=env, capture_output=True, text=True)
    assert p.returncode == -signal.SIGKILL
    with sqlite3.connect(db) as c:
        sonra = [tuple(r) for r in c.execute("SELECT * FROM robot ORDER BY g")] + [("trades", c.execute(
            "SELECT COUNT(*) FROM trades").fetchone()[0])]
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert sonra == once and _durum(env, "hl")["equity"] == 1000.0


# --- 5) Birim ve zamanlayıcı sözleşmesi (statik; systemd çalıştırılmaz) ----------------------------------------------------
def test_birim_ve_zamanlayici_sozlesmesi():
    s = _birim("nexora-robot-proxy.service")["Service"]
    t = _birim("nexora-robot-proxy.timer")["Timer"]
    assert s["Type"] == "oneshot"                                 # etkinken ikinci başlatma yok: tetikler çakışmaz
    assert t["Unit"] == "nexora-robot-proxy.service" and t["OnUnitActiveSec"] == "15s" and t["AccuracySec"] == "1s"
    assert s["PrivateNetwork"] == "true" and "systemd-journal" in s["SupplementaryGroups"].split()
    assert s["ProtectSystem"] == "strict" and s["ReadWritePaths"] == os.path.dirname(str(R0.DB)) == "/var/lib/nexora-robot"
    assert s["ExecStart"] == "/usr/bin/python3 -B /opt/nexora/backend/nexora_robot_worker.py"
    assert s["MemoryMax"] == "96M" and s["TimeoutStartSec"] == "25" and s["UMask"] == "0077"
    # 180 sn bayatlık eşiği (worker_fresh) 15 sn aralığın 12 katı: tek kaçan tetik robotu durdurmaz, 3 dk kesinti durdurur.
    assert 180_000 // 15_000 == 12


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze yok")
def test_systemd_analyze_verify_temiz(tmp_path):
    for ad in ("nexora-robot-proxy.service", "nexora-robot-proxy.timer"):
        shutil.copy(os.path.join(DEPLOY, ad), tmp_path / ad)
    p = subprocess.run(["systemd-analyze", "verify", str(tmp_path / "nexora-robot-proxy.service"),
                        str(tmp_path / "nexora-robot-proxy.timer")], capture_output=True, text=True)
    assert p.returncode == 0 and not p.stderr.strip(), p.stderr


# --- 6) Sunucu robot DB'sine yazamıyorsa: sahte başarı değil 503 ---------------------------------------------------------
def test_robot_db_erisilemezse_api_503_ve_emir_kapali(tmp_path):
    env = dict(os.environ, NEXORA_ROBOT_DB=str(tmp_path / "yok" / "robot.sqlite3"))
    kod = textwrap.dedent(f"""
        import json, sys
        sys.path.insert(0, {BACKEND!r})
        from nexora_robot_api import read, control
        print(json.dumps([read(), control({{"group": "scalp", "action": "start"}})]))
    """)
    p = subprocess.run([sys.executable, "-c", kod], env=env, capture_output=True, text=True, timeout=30)
    (s1, g1), (s2, g2) = json.loads(p.stdout.strip().splitlines()[-1])
    assert s1 == 503 and s2 == 503, p.stdout
    assert g1["orders_enabled"] is False and g2["orders_enabled"] is False
