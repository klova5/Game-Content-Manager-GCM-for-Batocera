"""GCM 5.0: uninstalling Switch content also forgets its saved verification results (verified-proof-cache.json),
as it always did for verified-content.json, so the item does not come straight back as verified under AVAILABLE.
Runs the real cleanup step of the managed delete and of every DLC delete bridge.
Usage: test_uninstall_forget_cache.py <system folder>"""
import importlib.util, json, sys, tempfile
from pathlib import Path
SYS = Path(sys.argv[1]); fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n, flush=True)
    if not c: fails.append(n)
C = SYS / "gcm-native-test/step61-common-content"
names = ["beta-managed-delete-v01/gcm-managed-delete-v01.py"] + ["beta-dlc-stage-separation-v0%d/delete-bridge.py" % i for i in (1, 2, 3, 4)]
for name in names:
    spec = importlib.util.spec_from_file_location("mod", C / name); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); common = t / "step61-common-content"; (common / "state").mkdir(parents=True)
        shared = t / "step60-shared-switch/state"; shared.mkdir(parents=True)
        rom = t / "roms/Splatoon 2.nsp"; rom.parent.mkdir(); rom.write_bytes(b"b")
        copy = t / "game-content/switch/0100F8F0000A2000/updates/u.nsp"; copy.parent.mkdir(parents=True); copy.write_bytes(b"u")
        ext = t / "usb/u.nsp"; ext.parent.mkdir(); ext.write_bytes(b"u")
        class Tx:
            def raw(self, p): return Path(p).read_bytes() if Path(p).exists() else None
        class M:
            COMMON = common
            def transaction(self): return Tx()
            def read(self, p): return json.loads(Path(p).read_text())
            def packed(self, d): return json.dumps(d).encode()
            def safe(self, p): return Path(p)
        m = M()
        s = {"rom": str(rom), "kind": "update", "application_id": "0100F8F0000A2000", "emulator": "ryujinx"}
        rec = lambda src, app="0100F8F0000A2000", sha="ab" * 32: {"base": str(rom), "content_type": "update", "application_id": app, "source": str(src), "sha256": sha}
        cache = shared / "verified-proof-cache.json"
        cache.write_text(json.dumps({"schema": "GCM_SWITCH_PROOF_CACHE_V1", "records": {
            "copy": rec(copy), "ext": rec(ext), "other": rec(t / "usb/other.nsp", app="0100000000010000", sha="cd" * 32)}}))
        mod.registration_changes = lambda m_, s_, chosen: iter(())
        mod.local_digest = lambda m_, root: "ab" * 32
        if hasattr(mod, "suppressed"): mod.suppressed = lambda m_, s_: {}
        if hasattr(mod, "registry"): mod.registry = lambda m_, s_: common / "state/deleted.json"
        chosen = [{"roots": [str(copy)], "sources": [str(ext)], "gui_tokens": []}]
        changes = [c for c in mod.cache_changes(m, s, chosen) if c["path"] == str(cache)]
        after = json.loads(changes[0]["after"]) if changes else {"records": {}}
        check(name + ": uninstall forgets the saved results for the copy and its original", len(changes) == 1 and "copy" not in after["records"] and "ext" not in after["records"])
        check(name + ": other games' saved results are kept", "other" in after["records"])
print("ALL UNINSTALL CACHE TESTS PASS" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
