"""GCM 5.0 Phase 1: Ryujinx-family header check, REGISTER IN PLACE and COPY TO GCM STORAGE.
Usage: test_header_install.py <system folder>"""
import hashlib, importlib.util, json, os, sys, tempfile, types
from pathlib import Path
SYS = Path(sys.argv[1]).resolve(); ROOT = SYS.parent; fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n, flush=True)
    if not c: fails.append(n)
def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, SYS / rel); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
def raises(fn, text=""):
    try: fn(); return False
    except Exception as e: return text in str(e)
BOOT = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
APP, UPD = "0100F8F0000A2000", "0100F8F0000A2800"

# ---- package verifier: structure without hashing
pv = load("pv", "gcm-native-test/step59-citron-backend-v01/citron-package-verify-v03.py")
def rec(t, n, size):
    h = hashlib.sha256(str(n).encode()).hexdigest(); return {"type_number": t, "content_id": h[:32], "sha256": h, "size": size}
records = [rec(1, 1, 100), rec(3, 2, 50)]
meta = "a" * 32 + ".cnmt.nca"
entries = {meta: (0, 10), records[0]["content_id"] + ".nca": (10, 100), records[1]["content_id"] + ".nca": (110, 50)}
class NoHash:
    def sha256_member(self, *a): raise AssertionError("hashed")
r = pv.verify_records(None, entries, meta, records, "update", NoHash(), hashes=False)
check("header check: parts present with the right sizes, nothing hashed", r["verified_primary_records"] == 2)
check("header check claims no content hashes", r["primary_content_hashes_verified"] is False and r["present_content_hashes_verified"] is False)
bad = dict(entries); bad[records[0]["content_id"] + ".nca"] = (10, 99)
check("header check: a part with the wrong size is refused", raises(lambda: pv.verify_records(None, bad, meta, records, "update", NoHash(), hashes=False), "size"))
bad = dict(entries); del bad[records[1]["content_id"] + ".nca"]
check("header check: a missing part is refused", raises(lambda: pv.verify_records(None, bad, meta, records, "update", NoHash(), hashes=False), "Missing"))
bad = dict(entries); bad["b" * 32 + ".nca"] = (200, 5)
check("header check: an extra unlisted part is refused", raises(lambda: pv.verify_records(None, bad, meta, records, "update", NoHash(), hashes=False), "extra"))
calls = []
class Hash:
    def sha256_member(self, s, e, n): calls.append(n); return {v["content_id"] + ".nca": v["sha256"] for v in records}[n]
pv.verify_records(None, entries, meta, records, "update", Hash())
check("the full check still hashes every part", len(calls) == 2)
f1 = pv.fingerprint(UPD, 3342336, meta, records)
check("content-list identity is stable and changes with the content", f1 == pv.fingerprint(UPD, 3342336, meta, list(reversed(records)))
      and f1 != pv.fingerprint(UPD, 3342336, meta, [records[0], rec(3, 9, 50)]) and len(f1) == 64)

# ---- shared verifier levels
store = load("store", "gcm-native-test/step60-shared-switch/gcm-switch-verification-store.py")
for name in ("gcm-switch-content-engine.py", "gcm-switch-content-engine-measured-v01.py"):
    eng = load("eng", "gcm-native-test/step60-shared-switch/" + name)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); eng.PROOF_CACHE = t / "state/cache.json"; eng.MANAGED_ROOT = t / "gc"; eng._filesystem = lambda p: "ext4"
        rom = t / "Splatoon 2.nsp"; rom.write_bytes(b"b"); upd = t / "upd.nsp"; upd.write_bytes(b"u" * 64)
        seen = {"guard": 0, "hashes": []}
        def fake_package_verify(source, app, kind, hashes=True):
            seen["hashes"].append(hashes)
            out = {"application_id": app, "title_id": UPD, "content_type": kind, "internal_version": 3342336, "sha256": "f" * 64,
                   "source_size": 64, "primary_content_hashes_verified": hashes, "present_content_hashes_verified": hashes}
            if not hashes: out.update(verification="HEADER", sha256_kind="CONTENT_LIST_FINGERPRINT", header_structure_verified=True)
            return out
        def fake_load(key):
            if key == "metadata": return types.SimpleNamespace(inspect=lambda b, f: {"cnmt": {"type": 0x80, "title_id": APP, "related_id": UPD}})
            if key == "package": return types.SimpleNamespace(verify=fake_package_verify)
            if key == "guard": seen["guard"] += 1; raise RuntimeError("guard")
            raise KeyError(key)
        eng.load = fake_load
        eng._gcm_progress = lambda: types.SimpleNamespace(instrument_switch=lambda m: m)
        proof = eng.verify(rom, upd, "update", level="header")
        check(name + ": header level skips the full-read update check and hashes nothing", seen["guard"] == 0 and seen["hashes"] == [False])
        check(name + ": a header result says HEADER and claims no hashes",
              proof["verification"] == "HEADER" and proof["primary_content_hashes_verified"] is False and proof["status"] == "PASS")
        check(name + ": GCM's verification record accepts a header result", store.valid(proof))
        check(name + ": but not one that claims neither", not store.valid(dict(proof, verification="FULL")))
        seen["hashes"].clear()
        eng.verify(rom, upd, "update", level="header")
        check(name + ": a header result is reused while the file is unchanged", seen["hashes"] == [])
        check(name + ": a full check is never answered with a header result", raises(lambda: eng.verify(rom, upd, "update"), "guard") and seen["hashes"] == [True])
        check(name + ": unknown levels are refused", raises(lambda: eng.verify(rom, upd, "update", level="quick"), "level"))

# ---- Ryujinx inventory
for name in ("ryujinx-installed-integrity-v02-measured-v01.py", "ryujinx-installed-integrity-v02.py"):
    integ = load("integ", "gcm-native-test/step60-shared-switch/" + name)
    check(name + ": accepts full and header results", integ.verified({"primary_content_hashes_verified": True, "present_content_hashes_verified": True})
          and integ.verified({"verification": "HEADER", "header_structure_verified": True}) and not integ.verified({"verification": "HEADER"}))
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); rom = t / "g.nsp"; rom.write_bytes(b"g"); integ.STORE = t / "inv.json"
        integ.STORE.write_text(json.dumps({"schema": "GCM_RYUJINX_SHARED_VERIFIED_INVENTORY_V1", "boot_id": BOOT,
                                           "games": {str(rom.resolve()): {"records": [{"sha256": "a" * 64}]}}}))
        integ.dependencies = lambda: (None, None)
        check(name + ": a record saved before the header check is refreshed like one from an earlier boot", raises(lambda: integ.validate(str(rom)), "Fresh"))
    src = (SYS / "gcm-native-test/step60-shared-switch" / name).read_text()
    check(name + ": re-checks registered content with the header check", 'engine.verify(rom, source, kind, level="header")' in src)

# ---- REGISTER IN PLACE (update)
ip = load("ip", "gcm-native-test/step61-common-content/beta-switch-dlc-inplace-v02/gcm-switch-dlc-inplace-v02.py")
with tempfile.TemporaryDirectory() as t:
    t = Path(t); ip.STATE = t / "state"; ip.SWITCH = t / "switch"; (t / "switch").mkdir()
    rom = t / "roms/Splatoon 2.nsp"; rom.parent.mkdir(); rom.write_bytes(b"g")
    upd = t / "usb/sxs-splatoon2.nsp"; upd.parent.mkdir(); upd.write_bytes(b"u")
    cfg = t / "Ryujinx/games/0100f8f0000a2000/updates.json"; cfg.parent.mkdir(parents=True)
    original = json.dumps({"selected": "/old.nsp", "paths": ["/old.nsp"]}).encode(); cfg.write_bytes(original)
    state = {"records": [], "fail": False, "app": APP}
    adapter = types.SimpleNamespace(
        snapshot=lambda r: {"application_id": APP, "configuration": {"updates": {"path": str(cfg), "document": json.loads(cfg.read_text())}}},
        read_configuration=lambda p, d: (Path(p).read_bytes(), json.loads(Path(p).read_bytes())) if Path(p).exists() else (None, d))
    def everify(r, s, kind, level="full"):
        assert level == "header"
        return {"status": "PASS", "application_id": state["app"], "content_type": kind, "title_id": UPD, "internal_version": 3342336}
    engine = types.SimpleNamespace(verify=everify)
    def validate(r):
        if state["fail"]: raise ValueError("boom")
        doc = json.loads(cfg.read_text())
        return {"records": [{"content_type": "update", "registered_path": p, "title_id": UPD, "internal_version": 3342336} for p in doc["paths"]],
                "native_snapshot": {"configuration": {"updates": {"document": doc}}}}
    integrity = types.SimpleNamespace(dependencies=lambda: (adapter, engine), identity=lambda p: [os.stat(p).st_ino, os.stat(p).st_mtime_ns], validate=validate)
    ip.load = lambda k: integrity
    ip.ryujinx_fresh = lambda *a, **k: None
    ip.ryujinx_ensure_closed = lambda: None
    handed = []
    ip.ryujinx_store_update = lambda roms, proofs=None, progress=None: handed.append(proofs)
    quiet = lambda *a: None
    res = ip.ryujinx_register_update(str(rom), str(upd), quiet)
    doc = json.loads(cfg.read_text())
    check("REGISTER IN PLACE adds the update at its own path", doc["paths"] == ["/old.nsp", str(upd)] and res["registered"] == 1)
    check("the selected update is unchanged (APPLY selects)", doc["selected"] == "/old.nsp")
    check("its header result is handed to the re-check, so nothing is read again", handed and os.path.realpath(upd) in (handed[0] or {}))
    check("the update file itself is untouched", upd.read_bytes() == b"u")
    res = ip.ryujinx_register_update(str(rom), str(upd), quiet)
    check("registering it again changes nothing", res["already"] == 1 and json.loads(cfg.read_text())["paths"].count(str(upd)) == 1)
    cfg.write_bytes(original); state["app"] = "0100000000010000"
    check("an update for another game is refused", raises(lambda: ip.ryujinx_register_update(str(rom), str(upd), quiet), "another game") is False
          and raises(lambda: ip.ryujinx_register_update(str(rom), str(upd), quiet), "belong") and cfg.read_bytes() == original)
    state["app"] = APP; state["fail"] = True
    check("a failed re-check restores updates.json exactly", raises(lambda: ip.ryujinx_register_update(str(rom), str(upd), quiet), "boom") and cfg.read_bytes() == original)
    journals = sorted((t / "state/transactions").glob("ryujinx-update-*/journal.json"))
    check("every attempt leaves a journal; the failed one says rolled back", journals and any(json.loads(j.read_text())["state"] == "rolled_back" for j in journals))

# ---- INSTALL modes and the copy
cs = load("cs", "gcm-native-test/step61-common-content/beta-switch-content-store-v02/gcm-switch-content-store-v02.py")
with tempfile.TemporaryDirectory() as t:
    t = Path(t); cs.STORE = t / "game-content/switch"
    upd = t / "usb/u.nsp"; upd.parent.mkdir(); upd.write_bytes(b"data" * 1000)
    fake = types.SimpleNamespace(ryujinx_register_update=lambda r, s, p: {"registered": 1, "already": 0, "path": str(s)}, safe=lambda p: Path(p))
    cs._INPLACE[:] = [fake]
    copies = []
    cs.ryujinx_copy = lambda rom, kind, tokens, progress: copies.append((kind, tokens)) or {"copied": 1}
    tok = str(upd).encode().hex(); quiet = lambda *a: None
    r = cs.install("/r.nsp", "ryujinx-emu", "update", tok, "inplace", quiet)
    check("REGISTER IN PLACE registers and copies nothing", r["registered"] == 1 and r["copied"] == 0 and not copies)
    r = cs.install("/r.nsp", "ryujinx-emu", "update", tok, "copy", quiet)
    check("COPY TO GCM STORAGE registers, then copies that update into GCM storage", copies == [("update", [tok])] and r["copied"] == 1)
    check("Citron and Eden are not switched over yet (Phase 2)", raises(lambda: cs.install("/r.nsp", "citron-emu", "update", tok, "inplace", quiet), "Ryujinx family"))
    check("DLC keep VERIFY's in-place registration", raises(lambda: cs.install("/r.nsp", "ryujinx", "dlc", tok, "inplace", quiet), "DLC"))
    check("an unknown mode is refused", raises(lambda: cs.install("/r.nsp", "ryujinx", "update", tok, "move", quiet), "Choose"))
    dest = t / "game-content/switch/updates" / APP / "u.nsp"
    check("the header-mode copy copies in one pass", cs.copy_verified(str(upd), dest, "not-a-file-hash", quiet, header=True) == "copied"
          and dest.read_bytes() == upd.read_bytes())
    check("an identical copy already there is reused", cs.copy_verified(str(upd), dest, "x", quiet, header=True) == "reused")
    other = t / "game-content/switch/updates" / APP / "v.nsp"; other.write_bytes(b"different")
    check("a different file under the same name is refused", raises(lambda: cs.copy_verified(str(upd), other, "x", quiet, header=True), "different"))
    dest2 = t / "game-content/switch/updates" / APP / "w.nsp"
    check("a full-checked package still must match its SHA-256", raises(lambda: cs.copy_verified(str(upd), dest2, "0" * 64, quiet), "does not match") and not dest2.exists())

# ---- VERIFY batch
for name in ("gcm-switch-verification-batch.py", "gcm-switch-verification-batch-measured-v01.py"):
    b = load("b", "gcm-native-test/step60-shared-switch/" + name)
    levels = []
    b.dependency = lambda n, e: types.SimpleNamespace(verify=lambda r, s, k, level="full": levels.append(level) or {}, record=lambda p: None)
    tok = {"token": "/x.nsp".encode().hex()}
    b.run_one("/r.nsp", tok, "ryujinx-emu"); b.run_one("/r.nsp", tok, "ryujinx"); b.run_one("/r.nsp", tok, "citron-emu")
    check(name + ": VERIFY header-checks Ryujinx-family games and fully checks Citron", levels == ["header", "header", "full"])

# ---- frontend
h = (ROOT / "emulationstation/es-app/src/guis/GuiGcmNative.h").read_text()
check("frontend: INSTALL offers REGISTER IN PLACE / COPY TO GCM STORAGE / CANCEL for the Ryujinx family",
      '_("REGISTER IN PLACE"), [run]() { run("inplace"); }' in h and '_("COPY TO GCM STORAGE"), [run]() { run("copy"); }' in h
      and "if (gcmV36IsRyujinx(emulator))\n                        {\n                            gcmV50ChooseInstall(" in h)
check("frontend: install runs the content store's install action", '" install --rom "' in h and "gcm-switch-content-store-v02.py" in h)
print("ALL HEADER INSTALL TESTS PASS" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
