"""ROM FOLDERS ON OTHER DRIVES (gcm-drives.py): a fake drive, a fake /proc/self/mountinfo and a fake mount."""
import base64, json, os, subprocess, sys, tempfile
from pathlib import Path
DR = Path(sys.argv[1]).resolve(); REPORT = DR.parent / "gcm-report.py"; fails = []
def check(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + ("" if c else " :: " + str(x)[:700])); c or fails.append(n)

FAKE_MOUNT = r'''import os, sys
root, info = os.environ["GCM_SCAN_ROOT"], os.environ["GCM_MOUNTINFO"]
esc = lambda s: s.replace(" ", "\\040")
args = sys.argv[1:]
lines = open(info).read().splitlines()
if os.path.basename(sys.argv[0]).startswith("umount"):
    point = "/" + os.path.relpath(args[0], root)
    if os.environ.get("FAKE_BUSY"):
        print("target is busy", file=sys.stderr); sys.exit(32)
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].split(" - ")[0].split()[4] == esc(point):
            del lines[i]; break
    else:
        sys.exit(1)
else:
    assert args[0] == "--bind", args
    src, dst = "/" + os.path.relpath(args[1], root), "/" + os.path.relpath(args[2], root)
    best = None
    for l in lines:
        a = l.split(" - ")[0].split()
        p = a[4].replace("\\040", " ")
        if a[3] == "/" and (src == p or src.startswith(p.rstrip("/") + "/")) and (best is None or len(p) > len(best[1])):
            best = (a[2], p)
    sub = "/" + os.path.relpath(src, best[1]) if src != best[1] else "/"
    lines.append("99 1 %s %s %s rw - bind none rw" % (best[0], esc(sub), esc(dst)))
open(info, "w").write("\n".join(lines) + "\n")
'''

with tempfile.TemporaryDirectory() as t:
    t = Path(t); root = t / "root"
    roms = root / "userdata/roms"
    for c in ("switch", "ps4", "n64", "amiga"):
        (roms / c).mkdir(parents=True)
    (roms / "switch/Internal Game.nsp").write_bytes(b"x"); (roms / "switch/Other.nsp").write_bytes(b"y")
    (root / "userdata/system/add-ons/game-content-manager").mkdir(parents=True)
    ssd = root / "media/ROMS SSD"; (ssd / "batocera-roms/switch").mkdir(parents=True)
    (ssd / "batocera-roms/switch/Drive Game.nsp").write_bytes(b"z"); (ssd / "batocera-roms/ps3").mkdir()
    (root / "media/OTHER").mkdir(parents=True)
    dev = root / "dev"; byu = dev / "disk/by-uuid"; byu.mkdir(parents=True)
    for d in ("sda1", "sdb1", "sdc1"):
        (dev / d).write_text("")
    os.symlink("../../sda1", byu / "INTERNAL-0000"); os.symlink("../../sdb1", byu / "AAAA-1111"); os.symlink("../../sdc1", byu / "CCCC-3333")
    info = t / "mountinfo"
    base = ["20 1 8:1 / /userdata rw - ext4 /dev/sda1 rw", "30 1 8:17 / /media/ROMS\\040SSD rw - exfat /dev/sdb1 rw",
            "31 1 8:33 / /media/OTHER rw - ext4 /dev/sdc1 rw", "5 1 0:5 / /dev rw - devtmpfs devtmpfs rw"]
    info.write_text("\n".join(base) + "\n")
    bindir = t / "bin"; bindir.mkdir()
    (bindir / "mount").write_text("#!%s\n%s" % (sys.executable, FAKE_MOUNT)); (bindir / "umount").write_text("#!%s\n%s" % (sys.executable, FAKE_MOUNT))
    for b in ("mount", "umount"):
        (bindir / b).chmod(0o755)
    env = dict(os.environ, GCM_SCAN_ROOT=str(root), GCM_MOUNTINFO=str(info), GCM_BY_UUID=str(byu),
               GCM_MOUNT_CMD=str(bindir / "mount"), GCM_UMOUNT_CMD=str(bindir / "umount"))
    def run(*a, tool=DR, **extra):
        return subprocess.run([sys.executable, "-B", str(tool), *a], capture_output=True, text=True, env=dict(env, **extra)).stdout
    def lines(o, kind): return [l.split("\t") for l in o.splitlines() if l.startswith(kind + "\t")]
    tok = lambda u, r: base64.urlsafe_b64encode(("%s/%s" % (u, r)).encode()).decode().rstrip("=")
    cfgfile = root / "userdata/system/game-content/rom-drives.json"
    bound = lambda point: [l for l in info.read_text().splitlines() if l.split(" - ")[0].split()[4] == point.replace(" ", "\\040")]

    o = run("drives")
    check("main page: nothing saved yet", "ROW\tNONE YET" in o, o)
    check("a console GCM manages is listed with INTERNAL STORAGE", "PAGE\tSWITCH\tINTERNAL STORAGE\tSWITCH ROM FOLDER\tdrives-console --console switch" in o, o)
    check("other consoles sit behind ALL OTHER CONSOLES", "PAGE\tALL OTHER CONSOLES\t2" in o and "\tN64\t" not in o, o)
    names = [r[1] for r in lines(o, "ROW")]
    check("connected drives: the two drives, not /userdata or /dev", "ROMS SSD" in names and "OTHER" in names and "userdata" not in names, o)
    o = run("drives-others")
    check("ALL OTHER CONSOLES lists n64 and amiga", "PAGE\tN64\tINTERNAL STORAGE" in o and "PAGE\tAMIGA" in o, o)

    o = run("drives-console", "--console", "switch")
    pages = lines(o, "PAGE")
    check("console page offers each drive", [p[1] for p in pages] == ["OTHER", "ROMS SSD"], o)
    o = run("drives-browse", "--console", "switch", "--folder", tok("AAAA-1111", ""))
    check("drive root: no USE THIS FOLDER (whole drive)", "USE THIS FOLDER" not in o, o)
    check("drive root: lists its folders", any(p[1] == "batocera-roms" for p in lines(o, "PAGE")), o)
    check("drive root: offers to create a switch folder", any(a[1] == 'CREATE "switch" HERE AND USE IT' for a in lines(o, "ACTION")), o)
    o = run("drives-browse", "--console", "switch", "--folder", tok("AAAA-1111", "batocera-roms"))
    check("the console's own folder is listed first", lines(o, "PAGE")[1][1] == "switch", o)
    o = run("drives-browse", "--console", "switch", "--folder", tok("AAAA-1111", "batocera-roms/switch"))
    use = [a for a in lines(o, "ACTION") if a[1] == "USE THIS FOLDER"]
    check("folder page: USE THIS FOLDER", len(use) == 1, o)
    check("the question warns the 2 internal items are hidden, not deleted", "HAS 2 ITEMS" in use[0][3] and "NOT DELETED" in use[0][3], use)
    check("no create offer where the folder exists", "CREATE" not in o.replace("CREATE THE", ""), o)

    for bad in (tok("AAAA-1111", "../.."), tok("AAAA-1111", "batocera-roms/../../x"), tok("ZZZZ-9999", "x"), "!!notbase64"):
        o = run("drives-use", "--console", "switch", "--folder", bad)
        check("rejected folder token %r" % bad[:20], o.startswith("ERROR") and not cfgfile.exists(), o)
    o = run("drives-use", "--console", "../etc", "--folder", tok("AAAA-1111", "batocera-roms/switch"))
    check("rejected console name", o.startswith("ERROR"), o)

    o = run("drives-use", "--console", "switch", "--folder", use[0][4].split("--folder ")[1])
    check("use: OK, and says how to refresh the game lists", o.startswith("OK\t") and "UPDATE GAMELISTS" in o, o)
    check("use: bind mount made on /userdata/roms/switch from the drive folder", bound("/userdata/roms/switch") and " 8:17 /batocera-roms/switch " in bound("/userdata/roms/switch")[0], info.read_text())
    cfg = json.loads(cfgfile.read_text())["consoles"]["switch"]
    check("use: saved by UUID with the folder", cfg["uuid"] == "AAAA-1111" and cfg["path"] == "batocera-roms/switch" and cfg["drive"] == "ROMS SSD", cfg)
    o = run("drives")
    check("main page: switch is ON ROMS SSD", "PAGE\tSWITCH\tON ROMS SSD" in o, o)
    o = run(tool=REPORT)
    check("GAME CONTENT MANAGER page links the drive page with the count", "PAGE\tROM FOLDERS ON OTHER DRIVES\t1 CONSOLE\tROM FOLDERS ON OTHER DRIVES\tdrives" in o, o)
    o = run("drives-console", "--console", "switch", tool=REPORT)
    check("gcm-report.py passes drives commands through", "ROW\tSTATUS\tON ROMS SSD" in o and "ACTION\tUSE INTERNAL STORAGE" in o, o)

    info.write_text("\n".join(base) + "\n")  # reboot
    check("after a reboot the console is NOT ACTIVE YET until apply", "SWITCH\tNOT ACTIVE YET" in run("drives"))
    o = run("apply")
    check("apply mounts it again", bound("/userdata/roms/switch") and "switch: mounted" in o, o)
    o = run("apply")
    check("apply twice: no second mount", len(bound("/userdata/roms/switch")) == 1 and "already active" in o, o)

    info.write_text("\n".join(l for l in base if "sdb1" not in l) + "\n")  # reboot without the drive
    o = run("apply")
    check("drive not connected: apply leaves internal storage", not bound("/userdata/roms/switch") and "drive not connected" in o, o)
    check("drive not connected: the page says so", "SWITCH\tDRIVE NOT CONNECTED (USING INTERNAL)" in run("drives"))
    check("drive not connected: internal games untouched", (roms / "switch/Internal Game.nsp").exists())
    info.write_text("\n".join(base) + "\n"); run("apply")

    o = run("drives-release", "--console", "switch", FAKE_BUSY="1")
    check("busy folder: release fails and keeps the choice", o.startswith("ERROR") and "busy" in o and "switch" in json.loads(cfgfile.read_text())["consoles"], o)
    o = run("drives-release", "--console", "switch")
    check("release: unmounted, choice removed, nothing deleted", o.startswith("OK") and not bound("/userdata/roms/switch")
          and "switch" not in json.loads(cfgfile.read_text())["consoles"] and (ssd / "batocera-roms/switch/Drive Game.nsp").exists()
          and (roms / "switch/Internal Game.nsp").exists(), o)

    (root / "userdata/elsewhere").mkdir(); (roms / "n64").rmdir(); os.symlink(str(root / "userdata/elsewhere"), roms / "n64")
    o = run("drives-console", "--console", "n64")
    check("a link to internal storage: explained, nothing offered", "LINK (NOT MANAGED BY GCM)" in o and "NOT ON ANOTHER DRIVE" in o
          and "PAGE" not in o and "ACTION" not in o, o)
    o = run("drives-use", "--console", "n64", "--folder", tok("AAAA-1111", "batocera-roms/ps3"))
    check("a ROM folder that is a link: use refused", o.startswith("ERROR") and "link" in o and not bound("/userdata/roms/n64"), o)
    o = run("drives-convert", "--console", "n64")
    check("a link to internal storage: convert refused, link kept", o.startswith("ERROR") and (roms / "n64").is_symlink(), o)

    # links to folders on another drive (what users set up by hand): GCM can take them over
    (ssd / "games/psp").mkdir(parents=True); (ssd / "games/psp/a.iso").write_bytes(b"p")
    os.symlink(str(ssd / "games/psp"), roms / "psp")
    (ssd / "games/wii").mkdir(); os.symlink("../../media/ROMS SSD/games/wii", roms / "wii")   # a relative link
    os.symlink(str(ssd / "games/gone"), roms / "gamecube")                                    # dangling
    o = run("drives")
    check("a link to a drive folder shows where it goes", "PAGE\tPSP\tLINK TO ROMS SSD/games/psp" in o and "PAGE\tWII\tLINK TO ROMS SSD/games/wii" in o, o)
    allact = [a for a in lines(o, "ACTION") if a[1].startswith("USE MY")]
    check("main page offers to convert the 2 convertible links (not the dangling or internal one)",
          len(allact) == 1 and allact[0][1] == "USE MY 2 LINKS AS GCM DRIVE FOLDERS" and "PSP, WII" in allact[0][3] and "GAMECUBE" not in allact[0][3], o)
    o = run("drives-console", "--console", "gamecube")
    check("a dangling link: says the folder is missing", "MISSING" in o and "ACTION" not in o, o)
    o = run("drives-console", "--console", "psp")
    conv = [a for a in lines(o, "ACTION") if a[1] == "USE IT AS A GCM DRIVE FOLDER"]
    check("console page: offers USE IT AS A GCM DRIVE FOLDER, says games stay and how to undo",
          len(conv) == 1 and "STAY WHERE THEY ARE" in conv[0][3] and "PUTS A LINK BACK" in conv[0][3], o)
    o = run("drives-convert", "--console", "psp")
    check("convert: OK", o.startswith("OK") and "UPDATE GAMELISTS" in o, o)
    check("convert: the link is now a real folder with the drive folder mounted on it",
          not (roms / "psp").is_symlink() and (roms / "psp").is_dir() and " 8:17 /games/psp " in (bound("/userdata/roms/psp") or [""])[0], info.read_text())
    e = json.loads(cfgfile.read_text())["consoles"]["psp"]
    check("convert: the link's target is saved", e["link"] == str(ssd / "games/psp") and e["path"] == "games/psp" and e["uuid"] == "AAAA-1111", e)
    check("convert: games untouched on the drive", (ssd / "games/psp/a.iso").read_bytes() == b"p")
    check("converted console shows ON the drive", "PAGE\tPSP\tON ROMS SSD" in run("drives"))
    o = run("drives-convert-all")
    check("convert all: the remaining (relative) link converted", o.startswith("OK") and "WII" in o and bound("/userdata/roms/wii")
          and json.loads(cfgfile.read_text())["consoles"]["wii"]["link"] == "../../media/ROMS SSD/games/wii", o)
    check("convert all: dangling and internal links left alone", (roms / "gamecube").is_symlink() and (roms / "n64").is_symlink())
    check("no convert offer left", "USE MY" not in run("drives"))
    info.write_text("\n".join(base) + "\n"); run("apply")  # reboot
    check("converted folders come back at boot", bound("/userdata/roms/psp") and bound("/userdata/roms/wii"), info.read_text())
    o = run("drives-release", "--console", "psp")
    check("USE INTERNAL STORAGE on a converted link puts the link back", o.startswith("OK") and "LINK AGAIN" in o.upper()
          and (roms / "psp").is_symlink() and os.readlink(roms / "psp") == str(ssd / "games/psp") and not bound("/userdata/roms/psp"), o)
    check("the console is a link again on the page, convertible again", "PAGE\tPSP\tLINK TO ROMS SSD/games/psp" in run("drives"))

    with open(info, "a") as f:
        f.write("77 1 8:33 /games /userdata/roms/ps4 rw - bind none rw\n")
    o = run("drives-console", "--console", "ps4")
    check("something else mounted there: GCM leaves it alone", "MOUNTED BY SOMETHING ELSE" in o and "PAGE" not in o, o)
    o = run("drives-use", "--console", "ps4", "--folder", tok("AAAA-1111", "batocera-roms/ps3"))
    check("something else mounted there: use refused", o.startswith("ERROR") and len(bound("/userdata/roms/ps4")) == 1, o)

    o = run("drives-use", "--console", "amiga", "--folder", tok("CCCC-3333", "amiga"), "--create")
    check("create: makes the folder on the drive and uses it", o.startswith("OK") and (root / "media/OTHER/amiga").is_dir() and bound("/userdata/roms/amiga"), o)
    o = run("drives-use", "--console", "amiga", "--folder", tok("CCCC-3333", "x/notamiga"), "--create")
    check("create: only a folder named after the console", o.startswith("ERROR") and not (root / "media/OTHER/x").exists(), o)
    o = run("drives-use", "--console", "amiga", "--folder", tok("AAAA-1111", "batocera-roms/ps3"))
    check("choose another folder: old mount replaced", o.startswith("OK") and len(bound("/userdata/roms/amiga")) == 1
          and " 8:17 /batocera-roms/ps3 " in bound("/userdata/roms/amiga")[0], info.read_text())
    run("release-all")
    check("release-all: GCM's mounts gone, the other mount kept", not bound("/userdata/roms/amiga") and not bound("/userdata/roms/wii")
          and len(bound("/userdata/roms/ps4")) == 1, info.read_text())
    check("release-all (uninstall): a converted link is put back and forgotten", (roms / "wii").is_symlink()
          and "wii" not in json.loads(cfgfile.read_text())["consoles"] and "amiga" in json.loads(cfgfile.read_text())["consoles"])

    # a link put back only over GCM's own empty folder
    run("drives-convert", "--console", "psp")
    info.write_text("\n".join(l for l in base if "sdb1" not in l) + "\n")   # drive gone: nothing mounted
    (roms / "psp/new.iso").write_bytes(b"n")                                   # user put a file in the internal folder
    info.write_text("\n".join(base) + "\n")
    o = run("drives-release", "--console", "psp")
    check("release: a non-empty internal folder is kept, the link is not forced back", o.startswith("OK") and "NOT EMPTY" in o.upper()
          and (roms / "psp/new.iso").exists() and not (roms / "psp").is_symlink(), o)

    # the drive's /media name changes (NVMe drives renumbered at boot)
    (ssd / "games/dc").mkdir(); (ssd / "games/dc/d.cdi").write_bytes(b"d")
    os.symlink(str(root / "media/OLD NAME/games/dc"), roms / "dc")          # a link made when the drive had another name
    o = run("drives-others")
    check("a broken link whose folder is on a connected drive: found", "PAGE\tDC\tBROKEN LINK - FOLDER FOUND ON ROMS SSD" in o, o)
    o = run("drives-console", "--console", "dc")
    check("its page says where and why, and offers to convert", "FOUND ON\tROMS SSD/games/dc (THE DRIVE'S NAME CHANGED)" in o
          and "ACTION\tUSE IT AS A GCM DRIVE FOLDER" in o, o)
    o = run("drives-convert", "--console", "dc")
    check("a broken link converts to the folder where it is now", o.startswith("OK") and " 8:17 /games/dc " in (bound("/userdata/roms/dc") or [""])[0], o)
    os.symlink(str(root / "media/NOWHERE/games/zzz"), roms / "saturn")
    check("a broken link with no folder anywhere stays MISSING", "MISSING" in run("drives-console", "--console", "saturn"))

    new_ssd = root / "media/RENAMED"; ssd.rename(new_ssd)                  # reboot: the same drive, another name
    base2 = [l.replace("/media/ROMS\\040SSD", "/media/RENAMED") for l in base]
    info.write_text("\n".join(base2) + "\n")
    o = run("apply")
    check("after the rename, boot mounts the same folders from the new name", "dc: mounted /media/RENAMED/games/dc" in o
          and " 8:17 /games/dc " in (bound("/userdata/roms/dc") or [""])[0], o)
    o = run("drives-console", "--console", "dc")
    check("the page shows the drive's current name", "ROW\tDRIVE\tRENAMED" in o and "STATUS\tON RENAMED" in o, o)
    o = run("drives-release", "--console", "dc")
    check("undo after the rename: the link points where the folder is now", o.startswith("OK") and (roms / "dc").is_symlink()
          and os.readlink(roms / "dc") == str(new_ssd / "games/dc") and (roms / "dc" / "d.cdi").exists(), o)
    o = run("drives-console", "--console", "dc")
    check("and it shows as a working link again", "POINTS TO\t/media/RENAMED/games/dc" in o and "ACTION\tUSE IT AS A GCM DRIVE FOLDER" in o, o)

print("ALL DRIVES TESTS PASS" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
