#!/usr/bin/env python3
"""GCM 4.3 device update: the GAME CONTENT MANAGER page says NO DLC/UPDATE FUNCTION for an emulator
that cannot load updates or DLC (Kyty), instead of NOT SUPPORTED or NEEDS WORK.

Installs the emulator scanner and the page's report script from commit 84b0129 (checksums checked;
only over the 4.2 versions), backs both up, then rescans emulators. Run as root:
  python3 -B gcm-4.3-no-function.py
"""
import hashlib, os, shutil, subprocess, sys, time
from pathlib import Path

R = Path(os.environ.get("GCM_TEST_ROOT", "/"))
GCM = R / "userdata/system/add-ons/game-content-manager"
BASE = "https://raw.githubusercontent.com/klova5/Game-Content-Manager-GCM-for-Batocera/84b0129/system/add-ons/game-content-manager/"
FILES = {"gcm-emulator-scan.py": ("f6bbae8ad8097d0c572bca4ad7c01daa8b8432b0c2aff4ed9ba54bc5455f47fd",
                                  "0d89353c264df7c429ecf84ca846239e29b89c2a12f81450981f378fe311c907"),
         "gcm-report.py": ("6817fbe13bcf0fe4829a49ea7f967175b12c73539df94e5bd4d00d29105e63e8",
                           "8de8330d3d387e791f4a26523db674e074e90d9a2cb64504f357e23ce62ef153")}
KEEP = GCM / "v36-permanent" / "previous" / ("4.3-no-function-" + time.strftime("%Y%m%d-%H%M%S"))


def sha(b): return hashlib.sha256(b).hexdigest()


new = {}
for name, (old_sha, new_sha) in FILES.items():
    cur = sha((GCM / name).read_bytes())
    if cur not in (old_sha, new_sha):
        sys.exit("STOP: %s is not the 4.2 version; nothing changed" % name)
    got = subprocess.run(["curl", "-fsSL", BASE + name], capture_output=True, check=True).stdout
    if sha(got) != new_sha:
        sys.exit("STOP: download damaged: %s; nothing changed" % name)
    new[name] = got
print("Downloads checked")
KEEP.mkdir(parents=True)
for name, got in new.items():
    dest = GCM / name
    shutil.copy2(dest, KEEP / name)
    tmp = dest.with_name("." + name + ".gcm43"); tmp.write_bytes(got); os.chmod(tmp, dest.stat().st_mode & 0o777); os.replace(tmp, dest)
print("PASS: emulator scanner and GAME CONTENT MANAGER page updated")
print("Backup: " + str(KEEP))
if "GCM_TEST_ROOT" not in os.environ:
    out = subprocess.run([sys.executable, "-B", str(GCM / "gcm-emulator-scan.py")], capture_output=True, text=True).stdout
    lines = out.splitlines()
    i = next((n for n, l in enumerate(lines) if l.startswith("NO DLC/UPDATE FUNCTION")), None)
    print("\n".join(lines[i:i + 6]) if i is not None else "Rescan done; no emulator without update/DLC loading was found")
    print(lines[-1] if lines else "")
