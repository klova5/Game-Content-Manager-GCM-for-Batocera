"""GCM 5.0 MANUAL SCAN: browsing a drive, then scanning one picked file or folder; results add to the last scan's.
Usage: test_manual_scan.py <system folder>. Needs pycryptodomex for the PS3 packages (on Batocera)."""
import hashlib, importlib.util, json, os, shutil, sys, tempfile, uuid
from pathlib import Path
try:
    import Cryptodome  # noqa: F401
except ImportError:
    print("SKIP manual scan tests: pycryptodomex not installed"); sys.exit(0)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ps3_pkg_maker import TITLE, sfo, make_pkg

SYS = Path(sys.argv[1]).resolve(); fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n, flush=True)
    if not c: fails.append(n)
def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, SYS / rel)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
hexp = lambda p: str(p).encode().hex()

batch = load("gcm_batch", "gcm-native-test/step61-common-content/beta-native-folder-batch-v06/gcm-native-folder-batch-v01.py")
S = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))).resolve()
try:
    U = S / "userdata"; ext = S / "media/WD BLACK"
    common = U / "system/gcm-native-test/step61-common-content"; common.mkdir(parents=True)
    game = U / "roms/ps3/Modern Warfare 2.ps3"; (game / "PS3_GAME").mkdir(parents=True)
    (game / "PS3_GAME/PARAM.SFO").write_bytes(sfo({"CATEGORY": "DG", "TITLE_ID": TITLE, "APP_VER": "01.00", "TITLE": "MW2"}))
    (U / "saves/ps3/rpcs3/dev_hdd0/game").mkdir(parents=True)
    ups = ext / "PS3 updates"; (ups / "MW2/old").mkdir(parents=True); (ups / ".hidden").mkdir()
    upd = lambda v: {"PARAM.SFO": sfo({"CATEGORY": "GD", "TITLE_ID": TITLE, "APP_VER": v}), "USRDIR/EBOOT.BIN": b"e" + v.encode()}
    make_pkg(ups / "MW2-A0101.pkg", "01.01", upd("01.01"))
    make_pkg(ups / "MW2/old/MW2-A0102.pkg", "01.02", upd("01.02"))
    make_pkg(ups / "Other.pkg", "01.01", {"PARAM.SFO": sfo({"CATEGORY": "GD", "TITLE_ID": "BLUS99999", "APP_VER": "01.01"})},
             content="UP0002-BLUS99999_00-OTHERGAME0000000")
    (ups / "readme.txt").write_text("x"); (ups / "cover.jpg").write_bytes(b"x")

    batch.COMMON, batch.SYSTEM = common, U
    batch.mounted_storage = lambda: [U, ext]
    batch.save_owned = lambda d: None

    # ---- browser
    rows = batch.browse_rows("rpcs3", hexp(ups))
    kinds = [(r.split("\t")[0], r.split("\t")[2]) for r in rows]
    check("the browser lists folders, then this console's update files", kinds == [("DIR", "MW2"), ("FILE", "MW2-A0101.pkg"), ("FILE", "Other.pkg")])
    check("hidden folders and other files are left out", not any(n in ("readme.txt", "cover.jpg", ".hidden") for _, n in kinds))
    check("files show their size", rows[1].split("\t")[3].endswith(("KB", "MB", "GB")))
    check("each row carries its path for the next step", rows[0].split("\t")[1] == hexp(ups / "MW2"))
    check("Switch shows .nsp/.nsz, Xbox 360 every file, Wii U folders only",
          batch.BROWSE_TYPES.get("eden", batch.SWITCH_TYPES) == (".nsp", ".nsz") and batch.BROWSE_TYPES["xenia"] is None and batch.BROWSE_TYPES["cemu"] == ())
    for bad, why in ((hexp(S / "elsewhere"), "outside the drives"), (hexp(str(ups) + "/../.."), "with .."), ("zz", "not hex")):
        try: batch.browse_rows("rpcs3", bad); ok = False
        except (ValueError, OSError): ok = True
        check("a folder %s is refused" % why, ok)
    check("GCM's own folders under /userdata are not offered", "system" not in [r.split("\t")[2] for r in batch.browse_rows("rpcs3", hexp(U))])

    # ---- scan-path
    def run(paths):
        job = uuid.uuid4().hex; jp = batch.jobs() / job; jp.mkdir(parents=True, exist_ok=True); (jp / "state.json").write_text("{}")
        d = {"job_id": job, "operation": "scan-path", "tokens": ["path:" + hexp(p) for p in paths],
             "scope": batch.scope(str(game), "rpcs3", "update")}
        batch.scan(d); return d
    def index():
        return [Path(c["source"]).name for c in json.loads(batch.index_path(batch.scope(str(game), "rpcs3", "update")).read_text())["candidates"]]
    run([ups / "MW2-A0101.pkg"])
    check("scanning one file finds that update", index() == ["MW2-A0101.pkg"])
    run([ups / "MW2"])
    check("scanning a folder finds the updates in it and its folders, and keeps the earlier result",
          sorted(index()) == ["MW2-A0101.pkg", "MW2-A0102.pkg"])
    try: run([ups / "Other.pkg"]); ok = False
    except batch.ManualNothingFound as e: ok = "BLUS99999" in str(e) and TITLE in str(e)
    check("another game's package is refused with the reason", ok)
    check("and the earlier results stay", sorted(index()) == ["MW2-A0101.pkg", "MW2-A0102.pkg"])
    gone = ups / "MW2/old/MW2-A0102.pkg"; keep = gone.read_bytes(); gone.unlink()
    run([ups / "MW2-A0101.pkg"])
    check("an earlier result whose file has gone (uninstalled, moved, deleted) is dropped", index() == ["MW2-A0101.pkg"])
    gone.write_bytes(keep); run([ups / "MW2"])
    doc = json.loads(batch.index_path(batch.scope(str(game), "rpcs3", "update")).read_text())
    doc["candidates"].append({"token": "external:old-retained", "source": str(ups / "MW2-A0101.pkg"), "origin": "RETAINED_UNINSTALLED_UPDATE"})
    batch.index_path(batch.scope(str(game), "rpcs3", "update")).write_text(json.dumps(doc))
    run([ups / "MW2-A0101.pkg"])
    check("old retained-after-uninstall entries are not carried over (every scan rebuilds them)",
          "external:old-retained" not in [c["token"] for c in json.loads(batch.index_path(batch.scope(str(game), "rpcs3", "update")).read_text())["candidates"]])
    empty = ext / "empty"; empty.mkdir()
    try: run([empty]); ok = False
    except batch.ManualNothingFound as e: ok = "No update for this game" in str(e)
    check("a folder with nothing usable says so", ok)
    try: run([ext / "missing.pkg"]); ok = False
    except batch.ManualNothingFound as e: ok = "Not found" in str(e)
    check("a file that has gone says so", ok)
    try: batch.manual_targets([]); ok = False
    except ValueError: ok = True
    check("a manual scan needs a file or folder", ok)
    check("the batch accepts scan-path jobs", "scan-path" in batch.OPS)

    jobsmod = load("gcm_jobs", "gcm-native-test/step61-common-content/beta-global-update-v01/gcm-global-update-jobs-v01.py")
    check("Xbox 360 / 3DS jobs read the picked path", jobsmod.manual_targets(["path:" + hexp(ups)]) == [ups])
    import inspect
    check("Xbox 360 / 3DS MANUAL SCAN drops earlier results whose file has gone",
          "if Path(c.get('source') or '/nonexistent').exists():found.setdefault" in inspect.getsource(jobsmod))
    wf = (SYS / "gcm-native-test/step61-common-content/beta-global-update-v01/gcm-global-update-workflow-v01.py").read_text()
    check("the Xbox 360 / 3DS list leaves out detected files that have gone",
          "if Path(row.get('source') or '/nonexistent').exists():print('ROW\\tDETECTED" in wf)
    sw2 = load("gcm_sw2", "add-ons/game-content-manager/switch2/gcm-switch2-backend.py")
    check("Switch 2 MANUAL SCAN drops earlier results whose file has gone",
          'Path(c.get("source") or "/nonexistent").exists()' in inspect.getsource(sw2.scan_path))
    check("Switch 2 accepts scan-path jobs", "scan-path" in sw2.OPS and callable(sw2.scan_path))
    full = load("gcm_full", "gcm-native-test/v34-development/v35-native-development/gcm-v35-full-scan-with-problems-v01.py")
    check("the Switch scanner has a path mode", "path" in full.MODES)
finally:
    shutil.rmtree(S, ignore_errors=True)
print("ALL MANUAL SCAN TESTS PASS" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
