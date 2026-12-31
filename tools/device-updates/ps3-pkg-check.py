#!/usr/bin/env python3
"""GCM 5.0: why does (or doesn't) the PS3 update scan find a .pkg? Reads only; changes nothing.

  python3 ps3-pkg-check.py "<PS3 game path>"

Lists every .pkg under /userdata/roms and the mounted drives (6 folders deep), says whether the FAST scan looks in
its folder, and asks GCM's own PS3 update code whether it accepts it for that game, and if not, why.
"""
import importlib.util, os, sys
from pathlib import Path

D = Path("/userdata/system/gcm-native-test/step61-common-content/beta-native-folder-batch-v06")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[-4].strip())
        return 2
    rom = os.path.abspath(sys.argv[1])
    batch = load("gcm_batch", D / "gcm-native-folder-batch-v01.py")
    p = batch.provider("rpcs3")
    try:
        base = p.inventory.identity(rom, "rpcs3", Path("/userdata"))
        print("GAME: %s  version %s" % (base["application_id"], base["metadata"]["fields"].get("APP_VER", "?")))
    except Exception as exc:
        print("GAME: GCM cannot read this game: %s" % exc)
        return 1
    mounts = batch.mounted_storage()
    fast = [r for m in mounts for r in batch.fast_roots_for_mount(m, "rpcs3")]
    print("FAST SCAN LOOKS IN: " + ", ".join(str(r) for r in fast))
    print("DEEP SCAN LOOKS IN: " + ", ".join(str(m) for m in mounts))
    found = 0
    for top in [Path("/userdata/roms")] + [m for m in mounts if str(m) != "/userdata"]:
        top_depth = len(top.parts)
        for folder, dirs, files in os.walk(top):
            if len(Path(folder).parts) - top_depth >= 6:
                dirs[:] = []
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in files:
                if not name.lower().endswith(".pkg"):
                    continue
                f = Path(folder) / name
                try:
                    with open(f, "rb") as h:
                        head = h.read(0x60)
                except OSError as exc:
                    print("\n%s\n  cannot read: %s" % (f, exc))
                    continue
                if head[:4] != b"\x7fPKG":
                    continue  # PS4 packages and others
                found += 1
                cid = head[0x30:0x54].split(b"\0")[0].decode("ascii", "replace")
                real = f.resolve()
                in_fast = any(real == r or r in real.parents for r in fast)
                print("\n%s\n  content ID %s (game %s); fast scan looks here: %s" % (f, cid, cid[7:16], "yes" if in_fast else "NO (deep scan only)"))
                try:
                    b = p.source(rom, str(f), "update")
                    print("  GCM ACCEPTS IT: update %s for %s, installs into %s" % (b["version"], b["application_id"], b["target"]))
                except Exception as exc:
                    print("  GCM DOES NOT OFFER IT: %s" % exc)
    if not found:
        print("\nNo PS3 .pkg found in those places.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
