"""GCM 5.0: PS3 update packages (.pkg): reading, checking, unpacking and installing on top of the game folder.
Usage: test_ps3_pkg.py <beta-native-folder-batch-v06 folder>. Needs pycryptodomex (on Batocera)."""
import hashlib, importlib.util, json, os, shutil, struct, sys, tempfile
from pathlib import Path
try:
    from Cryptodome.Cipher import AES
except ImportError:
    print("SKIP PS3 package tests: pycryptodomex not installed"); sys.exit(0)
HERE = Path(sys.argv[1]).resolve(); fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n, flush=True)
    if not c: fails.append(n)
def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_").replace(".py", ""), HERE / name)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
KEY = bytes.fromhex("2e7b71d7c9c9a14ea3221f188828b8f8")
TITLE = "BLUS30377"

def sfo(fields):
    keys, vals, table = b"", b"", b""
    for k, v in fields.items():
        raw = v.encode() + b"\0"; cap = (len(raw) + 3) & ~3
        table += struct.pack("<HHIII", len(keys), 0x0204, len(raw), cap, len(vals))
        keys += k.encode() + b"\0"; vals += raw.ljust(cap, b"\0")
    keys = keys.ljust((len(keys) + 3) & ~3, b"\0")
    kt = 20 + len(table)
    return struct.pack("<4sIIII", b"\0PSF", 0x101, kt, kt + len(keys), len(fields)) + table + keys + vals

def make_pkg(path, version, files, dirs=("USRDIR",), overwrite=True, extra_types=None, content=None):
    """A PS3 retail package as Sony's are laid out (header, metadata, encrypted entry table, names, files, footer)."""
    entries = [(d, 4, b"") for d in dirs] + [(n, (extra_types or {}).get(n, 3), d) for n, d in files.items()]
    count = len(entries); names_off = count * 32; blob = b""; name_pos = []
    for n, _, _ in entries:
        name_pos.append(names_off + len(blob)); blob += n.encode().ljust((len(n) + 15) & ~15, b"\0")
    data_pos, body = [], b""
    base = names_off + len(blob)
    for _, _, d in entries:
        data_pos.append(base + len(body)); body += d + bytes((-len(d)) % 16)
    table = b""
    for i, (n, t, d) in enumerate(entries):
        flags = t | (0x80000000 if (overwrite if not isinstance(overwrite, dict) else overwrite.get(n, True)) else 0)
        table += struct.pack(">IIQQII", name_pos[i], len(n), data_pos[i] if t != 4 else 0, len(d), flags, 0)
    plain = table + blob + body
    riv = os.urandom(16)
    enc = AES.new(KEY, AES.MODE_CTR, nonce=b"", initial_value=int.from_bytes(riv, "big")).encrypt(plain)
    cid = (content or "UP0002-%s_00-MW2PATCH%s000000" % (TITLE, version.replace(".", ""))).encode().ljust(0x30, b"\0")
    meta = struct.pack(">II", 2, 4) + struct.pack(">I", 4) + struct.pack(">II", 0xA, 8 + 9) + bytes(8) + TITLE.encode()
    meta_off = 0xC0; data_off = (meta_off + len(meta) + 15) & ~15
    total = data_off + len(enc) + 32
    head = bytearray(0xC0)
    struct.pack_into(">4sHHIIII", head, 0, b"\x7fPKG", 0x8000, 1, meta_off, 2, len(meta), count)
    struct.pack_into(">QQQ", head, 0x18, total, data_off, len(enc))
    head[0x30:0x60] = cid; head[0x70:0x80] = riv
    raw = bytes(head) + meta + bytes(data_off - meta_off - len(meta)) + enc
    raw += hashlib.sha1(raw).digest() + bytes(12)
    Path(path).write_bytes(raw)

def tree(root):
    return {p.relative_to(root).as_posix(): (p.read_bytes() if p.is_file() else None) for p in sorted(Path(root).rglob("*"))}

S = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))).resolve()
try:
    U = S / "userdata"; common = U / "system/gcm-native-test/step61-common-content"; common.mkdir(parents=True)
    game = U / "roms/ps3/Modern Warfare 2.ps3"; (game / "PS3_GAME").mkdir(parents=True)
    (game / "PS3_GAME/PARAM.SFO").write_bytes(sfo({"CATEGORY": "DG", "TITLE_ID": TITLE, "APP_VER": "01.00", "TITLE": "MW2"}))
    hdd = U / "saves/ps3/rpcs3/dev_hdd0/game" / TITLE; (hdd / "USRDIR").mkdir(parents=True)
    # the folder the game made itself (game data, no update), as on batocera-1
    (hdd / "PARAM.SFO").write_bytes(sfo({"CATEGORY": "GD", "TITLE_ID": TITLE}))
    (hdd / "USRDIR/save.dat").write_bytes(b"player data")
    (hdd / "USRDIR/data.bin").write_bytes(b"old data")
    original = tree(hdd)
    pk = U / "roms/ps3"
    make_pkg(pk / "MW2-A0101.pkg", "01.01", {"PARAM.SFO": sfo({"CATEGORY": "GD", "TITLE_ID": TITLE, "APP_VER": "01.01"}),
             "USRDIR/EBOOT.BIN": b"eboot 1.01" * 100, "USRDIR/data.bin": b"data 1.01", "USRDIR/patch/a.txt": b"a"},
             dirs=("USRDIR", "USRDIR/patch"))
    make_pkg(pk / "MW2-A0102.pkg", "01.02", {"PARAM.SFO": sfo({"CATEGORY": "GD", "TITLE_ID": TITLE, "APP_VER": "01.02"}),
             "USRDIR/data.bin": b"data 1.02", "USRDIR/new.bin": b"new in 1.02"})

    pkg = load("gcm-ps3-pkg-v01.py")
    with pkg.Package(pk / "MW2-A0101.pkg") as p1:
        check("reads the content ID, install folder and entries", p1.content_id.startswith("UP0002-" + TITLE) and p1.install_dir == TITLE
              and {e["path"] for e in p1.entries} >= {"PARAM.SFO", "USRDIR/EBOOT.BIN", "USRDIR/patch"})
        check("checks the package's SHA-1 footer", len(p1.verify()) == 64)
        out = S / "x"; p1.extract(out)
        check("unpacks the files decrypted", (out / "USRDIR/EBOOT.BIN").read_bytes() == b"eboot 1.01" * 100 and (out / "USRDIR/patch/a.txt").read_bytes() == b"a")
    bad = S / "bad.pkg"; raw = bytearray((pk / "MW2-A0101.pkg").read_bytes()); raw[0x200] ^= 1; bad.write_bytes(raw)
    try:
        with pkg.Package(bad) as b: b.verify(); ok = False
    except ValueError as e: ok = "checksum" in str(e)
    check("a damaged package fails its checksum", ok)
    sd = S / "sdat.pkg"; make_pkg(sd, "01.03", {"PARAM.SFO": b"x", "USRDIR/a.sdat": b"y"}, extra_types={"USRDIR/a.sdat": 9})
    try: pkg.Package(sd); ok = False
    except ValueError as e: ok = "SDAT" in str(e) and "RPCS3" in str(e)
    check("a package with SDAT files is refused with a pointer to RPCS3's installer", ok)
    trunc = S / "trunc.pkg"; trunc.write_bytes((pk / "MW2-A0101.pkg").read_bytes()[:-100])
    try: pkg.Package(trunc); ok = False
    except ValueError as e: ok = "incomplete" in str(e)
    check("an incomplete download is recognised", ok)

    actions = load("gcm-native-folder-actions-beta-v01.py")
    P = actions.Provider("rpcs3", common, U)
    P.require_stopped = lambda: None
    b1 = P.source(str(game), pk / "MW2-A0101.pkg", "update")
    check("a package for this game is accepted as an update into dev_hdd0/game/" + TITLE,
          b1["version"] == "01.01" and b1["target"] == str(hdd) and b1["content_id"].startswith("UP0002-" + TITLE))
    other = S / "other.pkg"; make_pkg(other, "01.01", {"PARAM.SFO": sfo({"CATEGORY": "GD", "TITLE_ID": "BLUS99999", "APP_VER": "01.01"})},
                                      content="UP0002-BLUS99999_00-OTHERGAME0000000")
    try: P.source(str(game), other, "update"); ok = False
    except ValueError: ok = True
    check("another game's package is refused", ok)
    try: P.source(str(game), pk / "MW2-A0101.pkg", "dlc"); ok = False
    except ValueError: ok = True
    check("a package is not offered as DLC", ok)

    r1 = P._prepare(str(game), str(pk / "MW2-A0101.pkg"), "update", None)
    check("prepare checks and unpacks the package into GCM's store", r1["state"] == "PREPARED" and r1["package_integrity"] == "FOOTER_SHA1_VERIFIED"
          and (Path(r1["prepared_root"]) / "USRDIR/EBOOT.BIN").is_file() and not list((P.state / "unpack").iterdir()))
    check("the original package is untouched", (pk / "MW2-A0101.pkg").is_file())
    r1 = P._install(str(game), r1["item_id"], None)
    check("install goes on top of the existing game folder", r1["state"] == "ENABLED" and (hdd / "USRDIR/EBOOT.BIN").read_bytes() == b"eboot 1.01" * 100
          and (hdd / "USRDIR/data.bin").read_bytes() == b"data 1.01")
    check("the game's own files stay", (hdd / "USRDIR/save.dat").read_bytes() == b"player data")
    check("PARAM.SFO now says 01.01 (RPCS3 shows the update)", b"01.01" in (hdd / "PARAM.SFO").read_bytes())
    check("the files GCM installed are recorded as intact", P.intact(r1))
    r2 = P._prepare(str(game), str(pk / "MW2-A0102.pkg"), "update", None)
    r2 = P._install(str(game), r2["item_id"], None)
    check("a second update stacks on top", (hdd / "USRDIR/data.bin").read_bytes() == b"data 1.02" and (hdd / "USRDIR/new.bin").is_file()
          and r2["overlay"]["sequence"] == r1["overlay"]["sequence"] + 1)
    try: P._move(str(game), r1["item_id"], "uninstall"); ok = False
    except ValueError as e: ok = "newer update first" in str(e)
    check("the older update cannot be removed while the newer one is installed", ok)
    P._move(str(game), r2["item_id"], "uninstall")
    check("removing 01.02 restores 01.01's files", (hdd / "USRDIR/data.bin").read_bytes() == b"data 1.01" and not (hdd / "USRDIR/new.bin").exists()
          and b"01.01" in (hdd / "PARAM.SFO").read_bytes())
    P._move(str(game), r1["item_id"], "disable")
    check("removing 01.01 too puts the folder back exactly as it was", tree(hdd) == original)
    check("no backup left behind once restored", not any((P.state / "overlay-backups").rglob("*.bin")))
    r1 = P._install(str(game), r1["item_id"], None)
    check("a disabled update can be installed again", r1["state"] == "ENABLED" and (hdd / "USRDIR/data.bin").read_bytes() == b"data 1.01")
    (hdd / "USRDIR/data.bin").write_bytes(b"changed by someone")
    check("a file changed after install is noticed", not P.intact(r1))
    try: P._move(str(game), r1["item_id"], "uninstall"); ok = False
    except ValueError as e: ok = "changed" in str(e)
    check("and GCM will not restore over it", ok)
    (hdd / "USRDIR/data.bin").write_bytes(b"data 1.01"); os.utime(hdd / "USRDIR/data.bin")
    # put it back the way GCM recorded it (same content, new stat): re-record to continue
    rec = json.loads(P.path(r1["item_id"]).read_text()); rec["overlay"]["written"]["USRDIR/data.bin"] = P.worker.ident(hdd / "USRDIR/data.bin")
    P.worker.atom(P.path(r1["item_id"]), rec)
    P._move(str(game), r1["item_id"], "uninstall")
    check("uninstall after that restores the original folder", tree(hdd) == original)

    # entries without RPCS3's overwrite flag keep an existing file
    make_pkg(pk / "MW2-A0103.pkg", "01.03", {"PARAM.SFO": sfo({"CATEGORY": "GD", "TITLE_ID": TITLE, "APP_VER": "01.03"}),
             "USRDIR/save.dat": b"should not replace"}, overwrite={"USRDIR/save.dat": False})
    r3 = P._install(str(game), P._prepare(str(game), str(pk / "MW2-A0103.pkg"), "update", None)["item_id"], None)
    check("a file without the overwrite flag keeps the existing one, as in RPCS3", (hdd / "USRDIR/save.dat").read_bytes() == b"player data"
          and "USRDIR/save.dat" in r3["overlay"]["plan"]["kept"])
    P._move(str(game), r3["item_id"], "uninstall")
    check("and its removal leaves that file alone", tree(hdd) == original)

    # interrupted install: the recovery puts everything back
    r1 = json.loads(P.path(r1["item_id"]).read_text())
    real = P._copy_file; calls = {"n": 0}
    def flaky(src, dst, expected=None):
        calls["n"] += 1
        if "data.bin" in str(dst) and "overlay-backups" not in str(dst): raise OSError("power cut")
        return real(src, dst, expected)
    P._copy_file = flaky
    try: P._install(str(game), r1["item_id"], None); ok = False
    except OSError: ok = True
    P._copy_file = real
    rec = json.loads(P.path(r1["item_id"]).read_text())
    check("an interrupted install leaves a recovery record", ok and rec["pending"] and rec["pending"]["kind"] == "overlay-apply")
    P._recover(str(game), r1["item_id"])
    rec = json.loads(P.path(r1["item_id"]).read_text())
    check("recovery puts the game folder back and the item can be installed again", tree(hdd) == original and not rec["pending"] and rec["state"] == "UNINSTALLED")


    # interrupted install of 01.02 on top of 01.01: recovery restores 01.01's files, and 01.01 is still intact
    r1 = P._install(str(game), r1["item_id"], None)
    r2 = json.loads(P.path(r2["item_id"]).read_text())
    P._copy_file = flaky
    try: P._install(str(game), r2["item_id"], None)
    except OSError: pass
    P._copy_file = real
    P._recover(str(game), r2["item_id"])
    r1 = json.loads(P.path(r1["item_id"]).read_text())
    check("an interrupted stacked install recovers to the earlier update, which stays intact",
          (hdd / "USRDIR/data.bin").read_bytes() == b"data 1.01" and not (hdd / "USRDIR/new.bin").exists() and P.intact(r1))
    P._move(str(game), r1["item_id"], "uninstall")
    check("and the earlier update still uninstalls back to the original folder", tree(hdd) == original)
    # no game folder yet: GCM creates it, and removes it again on uninstall
    shutil.rmtree(hdd)
    r1 = P._install(str(game), r1["item_id"], None)
    check("with no game folder yet, install creates it", (hdd / "USRDIR/EBOOT.BIN").is_file())
    P._move(str(game), r1["item_id"], "uninstall")
    check("and uninstall removes it again", not hdd.exists())
finally:
    shutil.rmtree(S, ignore_errors=True)
print("ALL PS3 PACKAGE TESTS PASS" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
