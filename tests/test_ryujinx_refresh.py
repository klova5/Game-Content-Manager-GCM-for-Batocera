"""GCM 5.0: a Switch game deleted or renamed after GCM recorded it must not stop Ryujinx installs.
The Ryujinx-family installer refreshes every recorded game before registering; a missing file made that
refresh (and the rollback) fail with "No such file or directory". Usage: test_ryujinx_refresh.py <system folder>"""
import re, sys, tempfile
from pathlib import Path
SYS = Path(sys.argv[1]); fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n, flush=True)
    if not c: fails.append(n)
d = SYS / "gcm-native-test/step60-shared-switch"
for name in ("ryujinx-install-provider-v02.py", "ryujinx-install-provider-v02-measured-v01-switch-routes-v01-space-v01.py"):
    src = (d / name).read_text()
    line = re.search(r"^ +roms = sorted\(.*\)$", src, re.M)
    check(name + ": the refresh list is built in one place", line is not None)
    if not line: continue
    with tempfile.TemporaryDirectory() as t:
        here, gone, current = Path(t) / "Mario Kart.nsp", Path(t) / "Jamboree.nsp", Path(t) / "Splatoon 2.nsp"
        here.write_bytes(b"x"); current.write_bytes(b"x")
        ns = {"Path": Path, "snapshot": {"games": [str(here), str(gone)]}, "canonical_rom": current}
        exec(line.group(0).strip(), ns)
        check(name + ": a game whose file has gone is left out of the refresh", ns["roms"] == sorted([str(here), str(current)]))
print("ALL RYUJINX REFRESH TESTS PASS" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
