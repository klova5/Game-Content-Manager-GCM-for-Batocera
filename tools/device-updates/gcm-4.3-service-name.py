#!/usr/bin/env python3
"""GCM 4.3 device update: the Services menu shows GCM (was GCMV36) and the old GCMV35 entry goes.

Installs the GCM service and frontend switch from commit b6223f5 (checksums checked), moves
"start at boot" from GCMV36 to GCM, and removes GCM's old GCMV36 / GCMV35 service files after
backing them up. The running GCM keeps running. Run as root:  python3 -B gcm-4.3-service-name.py
"""
import hashlib, os, shutil, subprocess, sys, time
from pathlib import Path

R = Path(os.environ.get("GCM_TEST_ROOT", "/"))
TOOLS = {"batocera-services": os.environ.get("GCM_SERVICES_TOOL", "batocera-services"),
         "batocera-settings-get": os.environ.get("GCM_SETTINGS_GET", "batocera-settings-get")}
BASE = "https://raw.githubusercontent.com/klova5/Game-Content-Manager-GCM-for-Batocera/b6223f5/"
SERVICES = R / "userdata/system/services"
V36 = R / "userdata/system/add-ons/game-content-manager/v36-permanent"
SWITCH = V36 / "gcm-frontend-switch.py"
SWITCH_42 = "a75ca6a60f3a2c7aabbfece36d429b404667bebbfcc3ea5b1d332801f0efd899"
FILES = (("system/services/GCM", SERVICES / "GCM", "d7907fb374cfd9d84dd3f5cda10c21bfc9169bf0b2c1c82937a35b21453599ef", 0o755),
         ("system/add-ons/game-content-manager/v36-permanent/gcm-frontend-switch.py", SWITCH,
          "0007ea032fc593259a64724a50bd06f1f26a000a9067cbc85459c74c2c0b466f", 0o644))
KEEP = V36 / "previous" / ("4.3-service-name-" + time.strftime("%Y%m%d-%H%M%S"))


def sha(b): return hashlib.sha256(b).hexdigest()
def tool(*args): return subprocess.run([TOOLS[args[0]], *args[1:]], capture_output=True, text=True).stdout


if SWITCH.exists() and sha(SWITCH.read_bytes()) not in (SWITCH_42, FILES[1][2]):
    sys.exit("STOP: gcm-frontend-switch.py is not the 4.2 version; nothing changed")
data = {}
for rel, dest, want, mode in FILES:
    got = subprocess.run(["curl", "-fsSL", BASE + rel], capture_output=True, check=True).stdout
    if sha(got) != want:
        sys.exit("STOP: download damaged: %s; nothing changed" % rel)
    data[dest] = (got, mode)
print("Downloads checked")

KEEP.mkdir(parents=True)
for p in (SERVICES / "GCMV36", SERVICES / "GCMV35", SWITCH):
    if p.is_file():
        shutil.copy2(p, KEEP / p.name)
for dest, (got, mode) in data.items():
    tmp = dest.with_name("." + dest.name + ".gcm43"); tmp.write_bytes(got); os.chmod(tmp, mode); os.replace(tmp, dest)
print("PASS: GCM service and frontend switch installed")

enabled = tool("batocera-settings-get", "system.services").split()
for name in ("GCMV36", "GCMV35"):
    if name in enabled:
        tool("batocera-services", "disable", name)
    old = SERVICES / name
    if old.is_file() and b"gcm-v3" in old.read_bytes():
        old.unlink()
        print("PASS: removed the old %s service" % name)
if "GCMV36" in enabled or "GCM" in enabled:
    tool("batocera-services", "enable", "GCM")
    print("PASS: GCM starts at boot (moved over from GCMV36)" if "GCMV36" in enabled else "PASS: GCM starts at boot")
else:
    print("Note: GCMV36 was not set to start at boot, so GCM is not either")
print("Backup: " + str(KEEP))
print("Services now:")
print(tool("batocera-services", "list", "user").rstrip())
