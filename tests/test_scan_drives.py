"""GCM 5.0: DEEP SCAN searches only the drives picked for it; FAST SCAN also looks in <drive>/batocera-roms/<system>.
Usage: test_scan_drives.py <system folder>"""
import importlib.util, os, shutil, sys, tempfile
from pathlib import Path

SYS = Path(sys.argv[1]).resolve(); fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n, flush=True)
    if not c: fails.append(n)
def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, SYS / rel)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
hexp = lambda p: str(p).encode().hex()

batch = load("gcm_batch", "gcm-native-test/step61-common-content/beta-native-folder-batch-v06/gcm-native-folder-batch-v01.py")
full = load("gcm_full", "gcm-native-test/v34-development/v35-native-development/gcm-v35-full-scan-with-problems-v01.py")
sw2 = load("gcm_sw2", "add-ons/game-content-manager/switch2/gcm-switch2-backend.py")

S = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))).resolve()
try:
    a, b = S / "userdata", S / "media/WD BLACK"
    (a / "roms/ps3").mkdir(parents=True); (b / "batocera-roms/ps3").mkdir(parents=True); (b / "other").mkdir()
    rows = batch.drive_rows([a, b])
    check("each drive is listed with its path in hex and a readable name",
          rows[1].split("\t")[:2] == ["DRIVE", hexp(b)] and rows[1].split("\t")[2].startswith(str(b)) and "GB free" in rows[1])
    check("the Switch 2 and Switch scanners list drives the same way",
          sw2.drive_rows([a, b]) == rows and full.drive_rows([a, b]) == rows)
    check("no drives picked means every drive (as before)", batch.selected_drives([]) is None and batch.selected_drives(None) is None)
    picked = batch.selected_drives(["drive:" + hexp(b)])
    check("picked drives are read back from the scan job", picked == {str(b)})
    s = {"emulator": "rpcs3"}
    deep = [str(p) for m, p in batch.scan_plan(s, "scan-deep", [a, b], picked)]
    check("DEEP SCAN searches only the picked drive", deep == [str(b)])
    check("DEEP SCAN with every drive picked searches the whole system",
          [str(p) for m, p in batch.scan_plan(s, "scan-deep", [a, b], {str(a), str(b)})] == [str(a), str(b)])
    both = list(batch.scan_plan(s, "scan-both", [a, b], picked))
    check("FAST + DEEP: the fast part still covers every drive, the deep part only the picked one",
          [str(p) for m, p in both if m == "deep"] == [str(b)] and {str(p) for m, p in both if m == "fast"} == {str(a / "roms/ps3"), str(b / "batocera-roms/ps3")})
    check("FAST SCAN looks in <drive>/batocera-roms/ps3", (b / "batocera-roms/ps3") in batch.fast_roots_for_mount(b, "rpcs3"))
finally:
    shutil.rmtree(S, ignore_errors=True)
print("ALL SCAN DRIVE TESTS PASS" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
