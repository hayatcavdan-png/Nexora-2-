"""BTC Scalping (BTC:SC_001 … SC_240) için kendi kendine yeten Kaggle notebook'u üretir.

Kullanım:
  bash kaggle/paketle.sh <dist>                       # <dist>/nexora_kod (backend/, kaggle/, KOD_SURUMU.json)
  python3 kaggle/btc_scalping_notebook.py --kod <dist>/nexora_kod --sonuc NEXORA_KAGGLE_MASTER_FINAL_RESULT.zip \
      --cikti NEXORA_KAGGLE_BTC_SCALPING.ipynb

Notebook'a gömülenler:
  * kaynak: eğitimin gerçekten içe aktardığı modüller + KOD_SURUMU.json. Notebook `kaggle_egitim.py --surum` ile imzayı denetler.
  * tohum: ETH/SOL koşusunun DENETLENMİŞ sonucundan kontrat, lisans belgesi, ölçülmüş BTC maliyet kanıtı (spread/kayma; fonlama yok)
    ve Reservoir referans envanteri (dosya SHA'ları + içerik imzası). Önceki modeller / Optuna çalışmaları taşınmaz.

Kurallar: CPU, internet kapalı, gerçek emir yok, PAPER_APPROVED yok. 100 örnek eşiği ve kabul ölçütleri değişmez.
"""
import argparse, base64, hashlib, io, json, os, sys, zipfile

KAYNAK = ["backend/kaggle_egitim.py", "backend/nexora/__init__.py", "backend/nexora/gosterge_havuzu.py", "backend/nexora/havuz_ek.py",
          "backend/nexora/scalp_gosterge.py", "backend/nexora/scalp_kripton.py", "kaggle/research_runner_yamasi.py", "KOD_SURUMU.json"]
KAYNAK_KLASOR = ["backend/nexora/v8"]                       # kod_imzasi bu klasördeki bütün .py dosyalarını kapsar
VERI = ["hl_ucret_2026-12-05.json", "v8_dot_gosterge_eslesme.json", "v8_dot_profiller.json", "v8_tarih_defteri.json", "havuz_karne.json"]
TOHUM = {"contract.json": "contract.json", "license.md": "license.md",
         "engine/maliyet/BTC/bbo.json": "engine/maliyet/BTC/bbo.json", "engine/maliyet/BTC/kayma.json": "engine/maliyet/BTC/kayma.json",
         "engine/maliyet/BTC/ozet.json": "engine/maliyet/BTC/ozet.json",
         "engine/reservoir_sha256.json": "reference/reservoir_sha256.json", "engine/ozet.json": "reference/eth_sol_ozet.json"}
SAYIM = {"BTC": 525492}                                     # ETH/SOL koşusunun doğruladığı ham 1 dk BTC mum sayısı

HUCRE = r'''
from pathlib import Path, PurePosixPath
import base64, hashlib, io, json, math, os, re, shutil, sqlite3, stat, subprocess, sys, zipfile

INPUT = Path("/kaggle/input")
WORK = Path("/kaggle/working")
ROOT = WORK / "nexora_btc_scalping"
OUT, REPORT, SOURCE = ROOT / "engine", ROOT / "report", WORK / "nexora_btc_scalping_source"
CHECKPOINT = WORK / "NEXORA_KAGGLE_BTC_SCALPING_CHECKPOINT.zip"
FINAL = WORK / "NEXORA_KAGGLE_BTC_SCALPING_RESULT.zip"
JOBS = [f"BTC:SC_{t:03}" for t in (1, 3, 5, 15, 30, 60, 120, 180, 240)]
os.environ.update({k: "1" for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "POLARS_MAX_THREADS")})


def need(ok, message):
    if not ok: raise RuntimeError(message)
def sha(p):
    with open(p, "rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()
def sha_b(b): return hashlib.sha256(b).hexdigest()
def read(p): return json.loads(Path(p).read_text(encoding="utf8"))
def strict_json(d):
    if isinstance(d, float) and not math.isfinite(d): return None
    if isinstance(d, dict): return {k: strict_json(v) for k, v in d.items()}
    if isinstance(d, list): return [strict_json(v) for v in d]
    return d
def write(p, d):
    t = p.with_suffix(".tmp"); t.write_text(json.dumps(strict_json(d), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"); os.replace(t, p)
def safe_extract(z, root):
    for i in z.infolist():
        p = PurePosixPath(i.filename)
        need(not p.is_absolute() and ".." not in p.parts and not stat.S_ISLNK(i.external_attr >> 16), "unsafe archive member " + i.filename)
    z.extractall(root)
def check_zip(z):
    names = [i.filename for i in z.infolist() if not i.is_dir()]
    need(len(set(names)) == len(names) and not z.testzip(), "ZIP CRC / duplicate")
    man = {}
    for line in z.read("SHA256SUMS.txt").decode().splitlines():
        h, n = line.split(maxsplit=1); n = n.lstrip("* ")
        need(n not in man and re.fullmatch("[0-9a-f]{64}", h), "invalid manifest"); man[n] = h
    need(set(man) == set(names) - {"SHA256SUMS.txt"}, "ZIP file set mismatch")
    for n, h in man.items():
        with z.open(n) as f: need(hashlib.file_digest(f, "sha256").hexdigest() == h, n + " SHA mismatch")
def db(path): return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
def pack(dest):
    """ROOT'u SHA256SUMS ile paketler (ham mumlar ve npz hariç; SQLite yedeği WAL'dan bağımsız alınır)."""
    temp = dest.with_suffix(".tmp"); lines = []
    with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED, compresslevel=3, strict_timestamps=False) as z:
        for p in sorted(ROOT.rglob("*")):
            if not p.is_file() or p.name == "SHA256SUMS.txt" or p.suffix in (".tmp", ".npz") or p.name.endswith(("-wal", "-shm", "-journal")) \
                    or p.is_relative_to(ROOT / "candles"): continue
            n = p.relative_to(ROOT).as_posix()
            if p.suffix == ".sqlite":
                copy = dest.with_suffix(".sqlite.tmp")
                with db(p) as src, sqlite3.connect(copy) as dst: src.backup(dst)
                lines.append(f"{sha(copy)}  {n}"); z.write(copy, n); copy.unlink()
            else:
                lines.append(f"{sha(p)}  {n}"); z.write(p, n)
        z.writestr("SHA256SUMS.txt", "\n".join(lines) + "\n")
    with zipfile.ZipFile(temp) as z: check_zip(z)
    os.replace(temp, dest); print("ZIP_VERIFIED", dest.name, len(lines), sha(dest), flush=True)
def unique(paths, label):
    p = list(dict.fromkeys(paths)); need(len(p) == 1, f"{label}: expected unique match, got {p}"); return p[0]


def evidence(job, status, result):
    """Teknik kanıt: kaydedilen model dosyalarının SHA'sı + yeniden yükleme eşitliği; Scalping maliyet kanıtı bağlı mı."""
    if status not in {"REJECTED", "VALIDATION_PENDING"}:
        return {"technical": "DATA_BLOCKED" if status == "DATA_BLOCKED" else "TECHNICAL_ERROR", "financial": None}
    try:
        coin, pid = job.split(":"); h = result["egitim_hash"]; need(re.fullmatch("[0-9a-f]{16}", h), "artifact key")
        a = result["yaris"]["artefakt"]; r = a["yeniden_yukleme"]; hashes = a["dosyalar"]
        need(r["tamam"] is True and type(r["n"]) is int and r["n"] > 0 and math.isfinite(r["azami_fark"]) and 0 <= r["azami_fark"] <= 1e-9
             and hashes, "persist/reload/parity evidence missing")
        for name, digest in hashes.items():
            need(Path(name).name == name and name not in {".", ".."}, "invalid artifact name")
            p = OUT / "modeller" / coin / pid / h / name
            need(p.is_file() and sha(p) == digest, "artifact hash failure: " + name)
        cost = (result.get("maliyet") or {}).get("olcum") or {}
        need(cost.get("durum") == "OLCULDU", "measured cost evidence not bound to scalping job")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as e:
        return {"technical": "TECHNICAL_ERROR", "financial": status, "error": str(e)}
    return {"technical": "VERIFIED", "financial": status, "reload_n": r["n"], "max_prediction_delta": r["azami_fark"]}


def restore():
    """Taze oturum: ekli tek kontrol noktası (zip ya da Kaggle'ın açtığı klasör) varsa ondan, yoksa gömülü tohumdan başla."""
    ROOT.mkdir(exist_ok=True)
    if (REPORT / "RESULT.json").exists(): return "SAME_SESSION"
    zips = list(INPUT.rglob(CHECKPOINT.name))
    dirs = [p.parent.parent for p in INPUT.rglob("RESULT.json") if p.parent.name == "report" and (p.parent.parent / "SHA256SUMS.txt").is_file()
            and (p.parent.parent / "reference" / "reservoir_sha256.json").is_file()]
    found = zips or dirs
    need(len(found) <= 1, "attach only the latest BTC scalping checkpoint")
    if not found:
        seed = base64.b64decode(SEED_B64); need(sha_b(seed) == SEED_SHA, "seed SHA")
        with zipfile.ZipFile(io.BytesIO(seed)) as z: check_zip(z); safe_extract(z, ROOT)
        return "SEED"
    if found[0].is_file():
        with zipfile.ZipFile(found[0]) as z: check_zip(z); safe_extract(z, ROOT)
        return "CHECKPOINT_ZIP"
    src = found[0]; names = {}
    for line in (src / "SHA256SUMS.txt").read_text().splitlines():
        h, n = line.split(maxsplit=1); p = PurePosixPath(n)
        need(not p.is_absolute() and ".." not in p.parts and n not in names, "unsafe input manifest")
        need((src / n).is_file() and sha(src / n) == h, "expanded checkpoint SHA mismatch " + n); names[n] = h
    for n in names:
        d = ROOT / n; d.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src / n, d)
    return "CHECKPOINT_DIR"


def source():
    """Gömülü kaynağı açar; kaggle_egitim.py --surum: modüller içe aktarılıyor ve içerik imzası KOD_SURUMU.json ile tutuyor."""
    raw = base64.b64decode(SOURCE_B64); need(sha_b(raw) == SOURCE_SHA, "source payload SHA")
    if SOURCE.exists(): shutil.rmtree(SOURCE)
    with zipfile.ZipFile(io.BytesIO(raw)) as z: need(z.comment.decode() == COMMIT and not z.testzip(), "source provenance"); safe_extract(z, SOURCE)
    p = subprocess.run([sys.executable, str(SOURCE / "backend/kaggle_egitim.py"), "--surum"], capture_output=True, text=True)
    rep = json.loads(p.stdout)
    need(p.returncode == 0 and not rep["sorunlar"], f"code version check failed: {rep['sorunlar']}")
    need(rep["kod_imzasi"] == KOD_IMZASI and rep["paket"]["commit"] == COMMIT, "code signature / commit mismatch")
    return rep


def locate_data():
    """Reservoir onarım kökü (referans SHA'larla birebir) ve tek BTC ham mum dosyası (beklenen satır sayısı)."""
    ref = read(ROOT / "reference/reservoir_sha256.json")["dosya"]
    first = next(iter(ref)); depth = len(PurePosixPath(first).parts) - 1
    cand = {p.parents[depth] for p in INPUT.rglob(PurePosixPath(first).name) if p.as_posix().endswith("/" + first)}
    res = unique([p for p in cand if p.name == "reservoir_repair"] or
                 [p for p in cand if {q.relative_to(p).as_posix() for q in p.rglob("*") if q.is_file()} == set(ref)], "Reservoir repair root")
    need({p.relative_to(res).as_posix() for p in res.rglob("*") if p.is_file()} == set(ref), "Reservoir file list differs from reference")
    for n, h in ref.items(): need(sha(res / n) == h, "Reservoir SHA: " + n)
    data_root = next((p for p in res.parents if p.name == "nexora-v4-prepared-reservoir-378841982"), res.parent)
    sys.path.insert(0, str(SOURCE / "backend")); import kaggle_egitim as K
    raw = unique([p for ext in (".csv", ".npz", ".parquet") for p in data_root.rglob("BTC" + ext) if p.is_file() and not p.is_relative_to(res)],
                 "BTC raw candle file")
    need(len(K.mum_oku(str(raw))) == BTC_ROWS, "BTC raw candle count mismatch")
    candles = ROOT / "candles"; candles.mkdir(exist_ok=True); t = candles / raw.name
    if t.exists(): need(sha(raw) == sha(t), "BTC local copy mismatch")
    else: shutil.copyfile(raw, t)
    return res, candles, dict(reservoir_root=str(res), btc_file=str(raw), btc_sha256=sha(raw), btc_rows=BTC_ROWS)


def main():
    mode = restore()
    seed = base64.b64decode(SEED_B64)
    with zipfile.ZipFile(io.BytesIO(seed)) as z:                    # korunan girdiler değişmemeli
        for n in ("contract.json", "license.md", "reference/reservoir_sha256.json", "engine/maliyet/BTC/bbo.json",
                  "engine/maliyet/BTC/kayma.json", "engine/maliyet/BTC/ozet.json"):
            need(sha(ROOT / n) == sha_b(z.read(n)), "protected item changed: " + n)
    need("license: cc-by-4.0" in (ROOT / "license.md").read_text().lower(), "license marker missing")
    need(read(ROOT / "engine/maliyet/BTC/ozet.json")["durum"] == "OLCULDU", "BTC cost evidence missing")
    code = source()
    res, candles, data = locate_data()
    hak = dict(kaynak="dot_hl_arsiv", belge=str(ROOT / "license.md"), onaylayan="Hydromancer Reservoir CC BY 4.0", tarih="2026-12-06",
               amac="egitim", venue="hyperliquid", urun="perp")
    write(ROOT / "hak.json", hak)
    rf = REPORT / "RESULT.json"; REPORT.mkdir(exist_ok=True)
    result = read(rf) if rf.exists() else dict(commit=COMMIT, code_signature=KOD_IMZASI, seed_sha256=SEED_SHA, jobs=JOBS, results={},
        cost_limits=dict(funding="UNAVAILABLE_NO_IMPUTATION", commission="0.045% taker assumption; tier not verified", paper_approved=False),
        rules="CPU, internet off, no orders, no PAPER_APPROVED, 100-sample threshold unchanged")
    need(result["commit"] == COMMIT and result["jobs"] == JOBS, "resume metadata mismatch")
    result.update(start_mode=mode, code_check=code, data=data); write(rf, result); pack(CHECKPOINT)
    runner = SOURCE / "backend/kaggle_egitim.py"
    args = [sys.executable, "-u", "-W", "ignore", str(runner), "--veri", str(candles), "--cikti", str(OUT), "--hak", str(ROOT / "hak.json"),
            "--reservoir", str(res), "--dot-contract", str(ROOT / "contract.json"), "--parametre-kapsami", "genis",
            "--butce", "24", "--isci", "1", "--bellek-gib", "7"]
    print("START", mode, "commit", COMMIT[:12], "jobs", len(JOBS), flush=True)
    for job in JOBS:
        if job in result["results"]: print("DONE", job, result["results"][job]["status"], flush=True); continue
        old = []
        if (OUT / "kontrol.sqlite").exists():
            with db(OUT / "kontrol.sqlite") as con: old = con.execute("SELECT rowid FROM is_ WHERE is_adi=?", (job,)).fetchall()
        if not old:                                                    # kesintiden önce yazılmış satır geri alınır, yeniden eğitilmez
            with (REPORT / (job.replace(":", "_") + ".log")).open("w") as f:
                subprocess.run(args + ["--sadece", job], stdout=f, stderr=subprocess.STDOUT)
        with db(OUT / "kontrol.sqlite") as con:
            rows = con.execute("SELECT durum, sonuc, hata FROM is_ WHERE is_adi=? ORDER BY ts DESC", (job,)).fetchall()
        if len(rows) == 1: status, data_, error = rows[0]; record = json.loads(data_) if data_ else {}
        else: status, record, error = "HATA", {}, "job row missing or ambiguous; see job log"
        proof = evidence(job, status, record)
        nonoverlap = (record.get("yaris", {}).get("veri") or {}).get("dis_ortusmeyen", record.get("diagnostic_nonoverlap"))
        result["results"][job] = dict(status=status, result=record, error=error, nonoverlapping_diagnostic_samples=nonoverlap, **proof)
        write(rf, result); pack(CHECKPOINT)
        print("JOB", job, status, proof, "n_dis", nonoverlap, flush=True)
    oz = read(OUT / "ozet.json")
    ref = read(ROOT / "reference/eth_sol_ozet.json")
    result["same_reservoir_as_eth_sol"] = oz.get("reservoir_imza") == ref.get("reservoir_imza")
    result["same_contract_as_eth_sol"] = oz.get("contract_sha256") == ref.get("contract_sha256")
    result["same_code_as_eth_sol"] = oz.get("kod_imzasi") == ref.get("kod_imzasi")
    result["summary"] = {k: sum(r["technical"] == k for r in result["results"].values()) for k in ("VERIFIED", "TECHNICAL_ERROR", "DATA_BLOCKED")}
    result["financial_summary"] = {k: sum(r["financial"] == k for r in result["results"].values()) for k in ("REJECTED", "VALIDATION_PENDING")}
    result["paper_approved"] = False
    write(rf, result); pack(FINAL)
    print("SUMMARY", result["summary"], result["financial_summary"], "same_reservoir", result["same_reservoir_as_eth_sol"],
          "same_contract", result["same_contract_as_eth_sol"], "same_code", result["same_code_as_eth_sol"], flush=True)


main()
'''

MD = """# NEXORA · BTC Scalping (SC_001 … SC_240) · commit {kisa}
Keep the notebook and inputs private. Attach the existing private dataset **nexora-v4-prepared-reservoir-378841982**
(the same input used for the ETH/SOL run). Accelerator **None (CPU)**, **Internet off**. Then **Save & Run All** once.

* Code: commit `{commit}`, code signature `{imza}` (identical training code to the ETH/SOL run). Checked with `kaggle_egitim.py --surum`.
* Embedded seed (from the verified ETH/SOL result): contract, CC BY 4.0 licence, measured BTC spread/slippage evidence, Reservoir reference SHA list.
* 9 jobs: BTC:SC_001, 003, 005, 015, 030, 060, 120, 180, 240 — `--parametre-kapsami genis --butce 24 --isci 1`.
* No Codex, Work, paid compute, live trading or PAPER approval. Funding is not imputed; thresholds unchanged.
* If the session is interrupted: attach only the latest `NEXORA_KAGGLE_BTC_SCALPING_CHECKPOINT.zip` and run again; finished jobs are not retrained.
* Output: `/kaggle/working/NEXORA_KAGGLE_BTC_SCALPING_RESULT.zip`.
"""


def zip_bytes(dosyalar, yorum=b""):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for ad, veri in sorted(dosyalar.items()):
            zi = zipfile.ZipInfo(ad, date_time=(2026, 12, 6, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16; z.writestr(zi, veri)
        z.comment = yorum
    return b.getvalue()


def kaynak_topla(kod):
    d = {}
    for f in KAYNAK: d[f] = open(os.path.join(kod, f), "rb").read()
    for k in KAYNAK_KLASOR:
        for f in sorted(os.listdir(os.path.join(kod, k))):
            if f.endswith(".py"): d[f"{k}/{f}"] = open(os.path.join(kod, k, f), "rb").read()
    for f in VERI: d[f"backend/nexora/veri/{f}"] = open(os.path.join(kod, "backend/nexora/veri", f), "rb").read()
    return d


def tohum_topla(sonuc):
    with zipfile.ZipFile(sonuc) as z:
        man = dict((l.split(maxsplit=1)[1].lstrip("* "), l.split()[0]) for l in z.read("SHA256SUMS.txt").decode().splitlines())
        d = {}
        for kaynak, hedef in TOHUM.items():
            veri = z.read(kaynak)
            if hashlib.sha256(veri).hexdigest() != man[kaynak]: sys.exit(f"HATA: {kaynak} sonuç manifestiyle tutmuyor")
            d[hedef] = veri
    if json.loads(d["engine/maliyet/BTC/ozet.json"])["durum"] != "OLCULDU": sys.exit("HATA: BTC maliyet kanıtı ölçülmemiş")
    d["SHA256SUMS.txt"] = "".join(f"{hashlib.sha256(v).hexdigest()}  {n}\n" for n, v in sorted(d.items())).encode()
    return d


def uret(kod, sonuc, cikti):
    ks = json.load(open(os.path.join(kod, "KOD_SURUMU.json"), encoding="utf-8"))
    src = zip_bytes(kaynak_topla(kod), ks["commit"].encode()); seed = zip_bytes(tohum_topla(sonuc))
    bas = (f"SOURCE_SHA = {hashlib.sha256(src).hexdigest()!r}\nSOURCE_B64 = {base64.b64encode(src).decode()!r}\n"
           f"SEED_SHA = {hashlib.sha256(seed).hexdigest()!r}\nSEED_B64 = {base64.b64encode(seed).decode()!r}\n"
           f"COMMIT = {ks['commit']!r}\nKOD_IMZASI = {ks['kod_imzasi']!r}\nBTC_ROWS = {SAYIM['BTC']}\n")
    kod_hucre = bas + HUCRE
    md = MD.format(kisa=ks["commit"][:7], commit=ks["commit"], imza=ks["kod_imzasi"][:16])
    nb = dict(nbformat=4, nbformat_minor=5, metadata=dict(kernelspec=dict(display_name="Python 3", language="python", name="python3"),
                                                          language_info=dict(name="python")),
              cells=[dict(cell_type="markdown", id="btc-sc-md", metadata={}, source=md.splitlines(True)),
                     dict(cell_type="code", id="btc-sc-run", metadata={}, execution_count=None, outputs=[], source=kod_hucre.splitlines(True))])
    with open(cikti, "w", encoding="utf-8") as fh: json.dump(nb, fh, ensure_ascii=False, indent=1)
    return dict(cikti=cikti, commit=ks["commit"], kaynak_sha=hashlib.sha256(src).hexdigest(), tohum_sha=hashlib.sha256(seed).hexdigest(),
                boyut=os.path.getsize(cikti))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--kod", required=True); ap.add_argument("--sonuc", required=True)
    ap.add_argument("--cikti", default="NEXORA_KAGGLE_BTC_SCALPING.ipynb")
    a = ap.parse_args(); print(json.dumps(uret(a.kod, a.sonuc, a.cikti), ensure_ascii=False))
