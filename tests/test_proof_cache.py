"""GCM 5.0: Switch verification results are reused while a file is provably unchanged.
- Checking the same unchanged package again returns at once, without re-reading it.
- Any change to the package or the game file (size, times, a replaced file) means a full check again.
- After a reboot, results are kept only for packages in GCM's own storage on a Linux filesystem.
- A copy GCM made of a verified package (same SHA-256) is recorded too, so checking the copy is instant.
Usage: test_proof_cache.py <system folder>"""
import importlib.util, json, os, sys, tempfile, time
from pathlib import Path
SYS = Path(sys.argv[1]); fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n, flush=True)
    if not c: fails.append(n)
d = SYS / "gcm-native-test/step60-shared-switch"
for name in ("gcm-switch-content-engine.py", "gcm-switch-content-engine-measured-v01.py"):
    spec = importlib.util.spec_from_file_location("eng", d / name); eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); eng.PROOF_CACHE = t / "state/verified-proof-cache.json"
        managed = t / "game-content/switch"; (managed / "0100F8F0000A2000/updates").mkdir(parents=True); eng.MANAGED_ROOT = managed
        fs = {"kind": "ext4"}; eng._filesystem = lambda p: fs["kind"]
        boot = {"id": "boot-1"}; eng._boot = lambda: boot["id"]
        calls = []
        def heavy(n): calls.append(n); raise AssertionError("full verification ran")
        eng.load = heavy
        rom = t / "roms/Splatoon 2.nsp"; rom.parent.mkdir(); rom.write_bytes(b"base")
        ext = t / "usb/sxs-splatoon2.nsp"; ext.parent.mkdir(); ext.write_bytes(b"update" * 100)
        copy = managed / "0100F8F0000A2000/updates/sxs-splatoon2.nsp"
        def proof_for(src):
            return {"schema": "GCM_SHARED_SWITCH_CONTENT_PROOF_V1", "status": "PASS", "application_id": "0100F8F0000A2000",
                    "title_id": "0100F8F0000A2800", "content_type": "update", "internal_version": 3342336, "sha256": "ab" * 32,
                    "base": str(rom.resolve()), "source": str(src.resolve()), "source_stats": [eng.identity(rom.resolve()), eng.identity(src.resolve())],
                    "boot_id": boot["id"], "base_metadata_verified": True, "identity_match": True,
                    "primary_content_hashes_verified": True, "present_content_hashes_verified": True,
                    "import_authorized": False, "changes_performed": False}
        try: eng.verify(rom, ext, "update"); first = False
        except AssertionError: first = True
        check(name + ": nothing saved yet, so a full check runs", first and calls)
        eng._remember(proof_for(ext)); calls.clear()
        got = eng.verify(rom, ext, "update")
        check(name + ": an unchanged package is not read again", not calls and got["sha256"] == "ab" * 32 and got["boot_id"] == "boot-1" and "verifier" not in got)
        boot["id"] = "boot-2"
        try: eng.verify(rom, ext, "update"); ok = False
        except AssertionError: ok = True
        check(name + ": after a reboot a package outside GCM's storage is checked again", ok)
        boot["id"] = "boot-1"
        time.sleep(0.01); ext.write_bytes(b"update" * 100)
        try: eng.verify(rom, ext, "update"); ok = False
        except AssertionError: ok = True
        check(name + ": a rewritten package (same size and bytes, new times) is checked again", ok)
        copy.write_bytes(b"update" * 100)
        eng.remember_copy(proof_for(ext), copy, "cd" * 32)
        try: eng.verify(rom, copy, "update"); ok = False
        except AssertionError: ok = True
        check(name + ": a copy whose SHA-256 differs from the verified one is not recorded", ok)
        eng.remember_copy(proof_for(ext), copy, "ab" * 32); calls.clear()
        got = eng.verify(rom, copy, "update")
        check(name + ": GCM's own copy of a verified package is instant", not calls and got["source"] == str(copy.resolve()))
        boot["id"] = "boot-2"
        got = eng.verify(rom, copy, "update")
        check(name + ": after a reboot a package in GCM's storage is still instant", not calls and got["boot_id"] == "boot-2")
        fs["kind"] = "exfat"
        try: eng.verify(rom, copy, "update"); ok = False
        except AssertionError: ok = True
        check(name + ": but not when GCM's storage is on a filesystem without real change times", ok)
        fs["kind"] = "ext4"
        os.chmod(copy, 0o600)
        try: eng.verify(rom, copy, "update"); ok = False
        except AssertionError: ok = True
        check(name + ": any change to the copy (even its permissions) means a full check", ok)
        eng.remember_copy(dict(proof_for(ext), boot_id="boot-2"), copy, "ab" * 32)
        time.sleep(0.01); rom.write_bytes(b"base")
        try: eng.verify(rom, copy, "update"); ok = False
        except AssertionError: ok = True
        check(name + ": a changed game file means a full check", ok)
        rec = json.loads(eng.PROOF_CACHE.read_text())["records"]
        for v in rec.values(): v["verifier"] = "0" * 64
        eng.PROOF_CACHE.write_text(json.dumps({"schema": "GCM_SWITCH_PROOF_CACHE_V1", "records": rec}))
        eng._remember(proof_for(copy)); calls.clear(); eng.verify(rom, copy, "update")
        rec = json.loads(eng.PROOF_CACHE.read_text())["records"]
        for v in rec.values(): v["verifier"] = "0" * 64
        eng.PROOF_CACHE.write_text(json.dumps({"schema": "GCM_SWITCH_PROOF_CACHE_V1", "records": rec}))
        try: eng.verify(rom, copy, "update"); ok = False
        except AssertionError: ok = True
        check(name + ": a result from a different GCM verifier is not trusted", ok)
        eng.PROOF_CACHE.write_text("not json")
        try: eng.verify(rom, copy, "update"); ok = False
        except AssertionError: ok = True
        check(name + ": a damaged saved-results file just means a full check", ok)
        copy.unlink(); eng._remember(proof_for(ext))
        check(name + ": results for files that have gone are dropped", all(Path(v["source"]).is_file() for v in json.loads(eng.PROOF_CACHE.read_text())["records"].values()))
print("ALL PROOF CACHE TESTS PASS" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
