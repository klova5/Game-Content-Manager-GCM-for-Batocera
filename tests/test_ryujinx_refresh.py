"""GCM 5.0: Ryujinx-family installs re-verify only the game being installed.
- The other games' entries in GCM's verified-content record are kept, not re-read (that made installs slow).
- A game whose file has gone is dropped (it used to abort every install with "No such file or directory").
- A record from an earlier boot is refreshed in full, as before.
Usage: test_ryujinx_refresh.py <system folder>"""
import importlib.util, json, sys, tempfile
from pathlib import Path
SYS = Path(sys.argv[1]); fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n, flush=True)
    if not c: fails.append(n)
BOOT = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
SCHEMA = "GCM_RYUJINX_SHARED_VERIFIED_INVENTORY_V1"

class FakeIntegrity:
    """Stands in for ryujinx-installed-integrity: refresh() verifies the given games and writes STORE with only them."""
    def __init__(self, store): self.STORE, self.calls, self.meddle = store, [], None
    def refresh(self, roms):
        self.calls.append(list(roms))
        for r in roms:
            if not Path(r).is_file(): raise FileNotFoundError(r)
        result = {"schema": SCHEMA, "boot_id": BOOT, "games": {r: {"checked": "now"} for r in roms}}
        Path(self.STORE).write_text(json.dumps(result))
        if self.meddle: self.meddle()
        return result

d = SYS / "gcm-native-test/step60-shared-switch"
for name in ("ryujinx-install-provider-v02.py", "ryujinx-install-provider-v02-measured-v01-switch-routes-v01-space-v01.py"):
    spec = importlib.util.spec_from_file_location("prov", d / name); prov = importlib.util.module_from_spec(spec); spec.loader.exec_module(prov)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); store = t / "state/ryujinx-verified-inventory.json"; store.parent.mkdir()
        mk8, smash, gone, splat = (t / n for n in ("MK8.nsp", "Smash.nsp", "Jamboree.nsp", "Splatoon 2.nsp"))
        for f in (mk8, smash, splat): f.write_bytes(b"x")
        old = {"schema": SCHEMA, "boot_id": BOOT, "games": {str(mk8): {"checked": "earlier"}, str(smash): {"checked": "earlier"}, str(gone): {"checked": "earlier"}}}
        store.write_text(json.dumps(old))
        fake = FakeIntegrity(store)
        prov.refresh_one(fake, splat)
        saved = json.loads(store.read_text())
        check(name + ": only the game being installed is re-verified", fake.calls == [[str(splat)]])
        check(name + ": the other games keep their last check", saved["games"][str(mk8)] == {"checked": "earlier"} and saved["games"][str(smash)] == {"checked": "earlier"})
        check(name + ": the installed game's fresh result is saved", saved["games"][str(splat)] == {"checked": "now"})
        check(name + ": a game whose file has gone is dropped, not checked", str(gone) not in saved["games"] and str(gone) not in sum(fake.calls, []))
        check(name + ": the real record is used again afterwards", Path(fake.STORE) == store and not list(store.parent.glob(".ryujinx-integrity-*")))
        store.write_text(json.dumps(dict(old, boot_id="an-earlier-boot")))
        fake = FakeIntegrity(store); prov.refresh_one(fake, splat)
        check(name + ": a record from an earlier boot is refreshed in full (games whose file has gone left out)",
              fake.calls == [sorted([str(mk8), str(smash), str(splat)])])
        store.write_text(json.dumps(old))
        fake = FakeIntegrity(store); fake.meddle = lambda: store.write_text(json.dumps(dict(old, games={})))
        try: prov.refresh_one(fake, splat); ok = False
        except ValueError: ok = True
        check(name + ": a record changed by something else meanwhile is not overwritten", ok and json.loads(store.read_text())["games"] == {})
print("ALL RYUJINX REFRESH TESTS PASS" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
