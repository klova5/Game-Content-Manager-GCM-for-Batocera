#!/usr/bin/env python3
"""GCM 4.3 device update (batocera-1 and other GCM 4.2 installs): GCM restarts itself when it exits,
and the GCMV36 Services switch works from GCM's own menu. Downloads the supervisor and service from
commit b26f75f, checks their checksums, keeps this device's checksum lines in the supervisor, and
backs up both files first. Run as root:  python3 -B gcm-4.3-update.py
"""
import subprocess
COMMIT = "b26f75f"
BASE = "https://raw.githubusercontent.com/klova5/Game-Content-Manager-GCM-for-Batocera/" + COMMIT + "/"
for rel, dest, want in (
        ("system/services/GCMV36", "/tmp/gcm43-GCMV36", "32596c6615f88d29f8e26904126497d3d9f4bf3a662922fa9e16b02cc7e9d26a"),
        ("system/add-ons/game-content-manager/v36-permanent/gcm-v36-permanent-supervisor.py", "/tmp/gcm43-sup.py",
         "a972c9ed7007580cbbbedbc44f87f3fa271d8fb6c92ba99ef99d4dbbdb0339a0")):
    subprocess.run(["curl", "-fsSL", "-o", dest, BASE + rel], check=True)
    import hashlib
    if hashlib.sha256(open(dest, "rb").read()).hexdigest() != want:
        raise SystemExit("STOP: download damaged: " + rel + "; nothing changed")
print("Downloads checked")
import hashlib, json, os, py_compile, re, shutil, sys, time
from pathlib import Path
R = Path(os.environ.get("GCM_TEST_ROOT", "/"))
V = R / "userdata/system/add-ons/game-content-manager/v36-permanent"
SERVICE = R / "userdata/system/services/GCMV36"
SUP = V / "gcm-v36-permanent-supervisor.py"
KEEP = V / "previous" / ("4.3-before-" + time.strftime("%Y%m%d-%H%M%S"))
PIN = re.compile(r'((?:V34_SHA|V36_SHA) = ")([0-9a-f]{64})(")')
norm = lambda t: hashlib.sha256(re.sub(r'((?:V34_SHA|V36_SHA|EXPECTED) = ")[0-9a-f]{64}(")', r'\1PIN\2', t).encode()).hexdigest()
cur = SUP.read_text()
new = Path("/tmp/gcm43-sup.py").read_text()
pins = {m.group(0).split(" =")[0]: m.group(2) for m in PIN.finditer(cur)}
if len(pins) != 2:
    sys.exit("STOP: the supervisor's checksum lines were not found; nothing changed")
if norm(cur) == norm(new):
    print("Supervisor: already the 4.3 version")
elif norm(cur) != "ea1bfddd13cd39febcdb03f3bbabbde1394c9956bf08052bd6ddd78df083a19d":
    sys.exit("STOP: the supervisor is not the 4.2 version; nothing changed")
out = PIN.sub(lambda m: m.group(1) + pins[m.group(0).split(" =")[0]] + m.group(3), new)
KEEP.mkdir(parents=True)
shutil.copy2(SUP, KEEP / SUP.name); shutil.copy2(SERVICE, KEEP / "GCMV36")
tmp = V / ".gcm43-sup.new"; tmp.write_text(out); os.chmod(tmp, SUP.stat().st_mode & 0o777)
py_compile.compile(str(tmp), cfile=str(V / ".gcm43.pyc"), doraise=True); os.remove(V / ".gcm43.pyc")
os.replace(tmp, SUP)
assert {m.group(0) for m in PIN.finditer(SUP.read_text())} == {m.group(0) for m in PIN.finditer(cur)}
tmp = SERVICE.with_name(".GCMV36.gcm43"); shutil.copyfile("/tmp/gcm43-GCMV36", tmp); os.chmod(tmp, 0o755); os.replace(tmp, SERVICE)
try:
    d = json.loads((V / "deployment.json").read_text()); d["supervisor_sha256"] = hashlib.sha256(SUP.read_bytes()).hexdigest()
    (V / "deployment.json").write_text(json.dumps(d, indent=2) + "\n")
except (OSError, ValueError):
    pass
os.remove("/tmp/gcm43-sup.py"); os.remove("/tmp/gcm43-GCMV36")
print("PASS: supervisor updated (checksum lines unchanged) and GCMV36 service updated")
print("Backup: " + str(KEEP))
print("The running supervisor keeps the old behaviour until GCM is next started.")
