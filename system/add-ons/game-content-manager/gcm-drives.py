#!/usr/bin/env python3
"""GCM 4.4: ROM FOLDERS ON OTHER DRIVES.

Lets a console's ROM folder live on another drive: the chosen folder on that drive is bind-mounted over
/userdata/roms/<console>, now and at every boot (the GCM service runs "apply" at start). A bind mount is a
real folder to GCM, the emulators and the game lists, unlike a symlink, which GCM refuses to write through.

Rules:
- The drive is remembered by its filesystem UUID, not by /media/<name>.
- A drive that is not connected leaves the console on internal storage; nothing is moved or deleted.
- Games already in the internal folder are hidden (not deleted) while the drive folder is in use.
- GCM only unmounts mounts it made itself; a folder something else mounted is left alone.
- A ROM folder that is a symlink to a folder on another drive can be converted: the link is replaced by a GCM
  drive folder for the same folder (games stay where they are), and USE INTERNAL STORAGE or uninstalling GCM
  puts the link back. Links to anything else are left alone.

Page lines are the GAME CONTENT MANAGER format (see gcm-report.py), so the frontend needs no change.
Commands: drives | drives-console --console C | drives-others [--letter L] | drives-browse --console C --folder T
          drives-use --console C --folder T | drives-release --console C | drives-convert --console C
          drives-convert-all | apply [--wait S] | release-all
"""
import argparse, base64, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(os.environ.get("GCM_SCAN_ROOT", "/"))
U = ROOT / "userdata"
ROMS = U / "roms"
CONFIG = U / "system/game-content/rom-drives.json"
MOUNTINFO = os.environ.get("GCM_MOUNTINFO", "/proc/self/mountinfo")
BY_UUID = Path(os.environ.get("GCM_BY_UUID", str(ROOT / "dev/disk/by-uuid")))
MOUNT = os.environ.get("GCM_MOUNT_CMD", "mount")
UMOUNT = os.environ.get("GCM_UMOUNT_CMD", "umount")
MAX_ROWS = 100
MANAGED = ("switch", "ps4", "ps3", "wiiu", "psvita", "xbox360", "3ds", "wii", "psp", "switch2")
SKIP_FS = {"tmpfs", "proc", "sysfs", "overlay", "squashfs", "devtmpfs", "cgroup", "cgroup2", "autofs"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")
REFRESH = "TO SEE ITS GAMES: MAIN MENU > GAME SETTINGS > UPDATE GAMELISTS."


def clean(v): return str(v).replace("\t", " ").replace("\r", " ").replace("\n", "\\n")
def out(*fields): print("\t".join(clean(f) for f in fields))
def now(): return time.strftime("%Y-%m-%d %H:%M:%S")


def unescape(s):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), s)


def host(path):
    """A path as the system sees it (/media/X) -> where it is under ROOT (the same path on the device)."""
    return ROOT / str(path).lstrip("/")


def shown(path):
    return "/" + str(Path(path).relative_to(ROOT))


# ---------------------------------------------------------------- what is mounted
def mounts():
    """Entries of /proc/self/mountinfo: {dev, root, point, fs, source}."""
    rows = []
    try:
        lines = open(MOUNTINFO).read().splitlines()
    except OSError:
        return rows
    for line in lines:
        left, sep, right = line.partition(" - ")
        a, b = left.split(), right.split()
        if not sep or len(a) < 5 or len(b) < 2:
            continue
        rows.append({"dev": a[2], "root": unescape(a[3]), "point": unescape(a[4]), "fs": b[0], "source": unescape(b[1])})
    return rows


def uuids():
    """{real device path: uuid} from /dev/disk/by-uuid."""
    found = {}
    try:
        for link in BY_UUID.iterdir():
            try:
                found[os.path.realpath(link)] = link.name
            except OSError:
                pass
    except OSError:
        pass
    return found


def drives():
    """Connected drives other than /userdata's: [{uuid, label, point (system path), dev}], by label."""
    rows, ids = mounts(), uuids()
    userdata = [m for m in rows if m["point"] == "/userdata"]
    internal = {m["dev"] for m in userdata}
    seen, found = set(), []
    for m in rows:
        if not (m["point"].startswith("/media/") or m["point"].startswith("/mnt/")) or m["root"] != "/":
            continue
        if m["fs"] in SKIP_FS or not m["source"].startswith("/dev/") or m["dev"] in internal:
            continue
        uuid = ids.get(os.path.realpath(host(m["source"])))
        if not uuid or uuid in seen or not host(m["point"]).is_dir():
            continue
        seen.add(uuid)
        found.append({"uuid": uuid, "label": Path(m["point"]).name, "point": m["point"], "dev": m["dev"]})
    return sorted(found, key=lambda d: d["label"].lower())


def drive_by_uuid(uuid):
    for d in drives():
        if d["uuid"] == uuid:
            return d
    return None


def free_text(path):
    try:
        st = os.statvfs(path)
    except OSError:
        return ""
    free = st.f_bavail * st.f_frsize
    for unit, size in (("TB", 1 << 40), ("GB", 1 << 30), ("MB", 1 << 20)):
        if free >= size:
            return "%.1f %s FREE" % (free / size, unit)
    return "%d KB FREE" % (free >> 10)


# ---------------------------------------------------------------- saved choices
def config():
    try:
        data = json.loads(CONFIG.read_text())
        return data if isinstance(data.get("consoles"), dict) else {"version": 1, "consoles": {}}
    except (OSError, ValueError, AttributeError):
        return {"version": 1, "consoles": {}}


def save(cfg):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_name(CONFIG.name + ".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, CONFIG)


def check_console(console):
    if not console or not NAME.match(console):
        raise ValueError("That console name is not valid")
    return console


def folder_token(uuid, rel):
    return base64.urlsafe_b64encode(("%s/%s" % (uuid, rel)).encode()).decode().rstrip("=")


def from_token(t):
    """-> (drive, relative folder, folder under ROOT); the folder must be a real folder on a connected drive."""
    try:
        text = base64.urlsafe_b64decode(t + "=" * (-len(t) % 4)).decode()
    except (ValueError, UnicodeDecodeError, TypeError):
        raise ValueError("That folder is not valid")
    uuid, _, rel = text.partition("/")
    rel = rel.strip("/")
    if rel and (os.path.normpath(rel) != rel or rel.startswith("..") or "/../" in "/%s/" % rel):
        raise ValueError("That folder is not valid")
    d = drive_by_uuid(uuid)
    if not d:
        raise ValueError("That drive is not connected")
    base = host(d["point"])
    folder = base / rel if rel else base
    probe = base
    for part in Path(rel).parts if rel else ():
        probe = probe / part
        if probe.is_symlink():
            raise ValueError("That folder is a link; choose the real folder")
    return d, rel, folder


# ---------------------------------------------------------------- one console's state
def target(console):
    return ROMS / console


def mounted_at(console):
    point = "/userdata/roms/" + console
    hits = [m for m in mounts() if m["point"] == point]
    return hits[-1] if hits else None


def state(console, entry):
    """(code, text) for a saved console: active, no-drive, no-folder, link, other, pending."""
    t = target(console)
    if t.is_symlink():
        return "link", "ROM FOLDER IS A LINK (REMOVE IT)"
    d = drive_by_uuid(entry.get("uuid"))
    m = mounted_at(console)
    if not d:
        if m:
            return "other", "IN USE BY ANOTHER MOUNT"
        return "no-drive", "DRIVE NOT CONNECTED (USING INTERNAL)"
    folder = host(d["point"]) / entry.get("path", "")
    if not folder.is_dir() or folder.is_symlink():
        return "no-folder", "FOLDER MISSING ON %s" % d["label"]
    if m:
        if m["dev"] == d["dev"] and m["root"].strip("/") == entry.get("path", "").strip("/"):
            return "active", "ON %s" % d["label"]
        return "other", "IN USE BY ANOTHER MOUNT"
    return "pending", "NOT ACTIVE YET"


def link_info(console):
    """For a ROM folder that is a symlink: {raw, shown, drive, rel, ok, why}. ok: it can become a GCM drive folder."""
    t = target(console)
    try:
        raw = os.readlink(t)
    except OSError:
        return None
    real = Path(os.path.realpath(t))
    try:
        where = shown(real)
    except ValueError:
        where = str(real)
    info = {"raw": raw, "shown": where, "drive": None, "rel": "", "ok": False, "why": "", "broken": False}
    if not real.is_dir():
        found = renamed(raw)
        if found:
            # a drive's /media name changes (e.g. NVMe drives renumbered at boot): the same folder on a connected drive
            info.update(drive=found[0], rel=found[1], ok=True, broken=True)
            return info
        info["why"] = "THE FOLDER IT POINTS TO IS MISSING (DRIVE NOT CONNECTED?)"
        return info
    best = None
    for d in drives():
        base = Path(os.path.realpath(host(d["point"])))
        if (real == base or base in real.parents) and (best is None or len(str(base)) > len(str(best[1]))):
            best = (d, base)
    if not best:
        info["why"] = "IT POINTS TO A FOLDER THAT IS NOT ON ANOTHER DRIVE"
        return info
    info.update(drive=best[0], rel="" if real == best[1] else str(real.relative_to(best[1])), ok=True)
    return info


def renamed(raw):
    """A link into /media/<old name>/<folder> that is broken: (drive, folder) when exactly one connected drive has
    that folder (its /media name changed). None otherwise."""
    path = raw if raw.startswith("/") else os.path.normpath(os.path.join("/userdata/roms", raw))
    if path.startswith(str(ROOT).rstrip("/") + "/") and str(ROOT) != "/":
        path = "/" + os.path.relpath(path, ROOT)
    parts = Path(path).parts
    if len(parts) < 4 or parts[1] not in ("media", "mnt"):
        return None
    rest = str(Path(*parts[3:]))
    hits = [d for d in drives() if (host(d["point"]) / rest).is_dir() and not (host(d["point"]) / rest).is_symlink()]
    return (hits[0], rest) if len(hits) == 1 else None


def link_value(info):
    if info and info["ok"] and info.get("broken"):
        return "BROKEN LINK - FOLDER FOUND ON %s" % info["drive"]["label"]
    if info and info["ok"]:
        return "LINK TO %s/%s" % (info["drive"]["label"], info["rel"]) if info["rel"] else "LINK TO %s" % info["drive"]["label"]
    return "LINK (NOT MANAGED BY GCM)"


def convertible():
    cfg = config()["consoles"]
    found = []
    for c in sorted(consoles() - set(cfg)):
        if target(c).is_symlink() and not mounted_at(c):
            info = link_info(c)
            if info and info["ok"]:
                found.append(c)
    return found


def internal_items(console):
    """Entries in the internal ROM folder (what a mount would hide), when nothing is mounted there."""
    t = target(console)
    if mounted_at(console) or not t.is_dir():
        return 0
    try:
        return sum(1 for e in t.iterdir() if not e.name.startswith("."))
    except OSError:
        return 0


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, (r.stderr or r.stdout).strip()


def mount(console, entry):
    """Bind-mounts the saved folder; returns (ok, message)."""
    code, text = state(console, entry)
    if code == "active":
        return True, "already active"
    if code != "pending":
        return False, text.lower()
    d = drive_by_uuid(entry["uuid"])
    src = host(d["point"]) / entry.get("path", "")
    t = target(console)
    t.mkdir(parents=True, exist_ok=True)
    rc, msg = run([MOUNT, "--bind", str(src), str(t)])
    if rc != 0:
        return False, "mount failed: %s" % (msg or rc)
    return (state(console, entry)[0] == "active"), "mounted %s" % shown(src)


def unmount(console, entry):
    """Unmounts only GCM's own mount for this console; returns (ok, message)."""
    code, text = state(console, entry)
    if code != "active":
        return True, "nothing of GCM's mounted"
    rc, msg = run([UMOUNT, str(target(console))])
    if rc != 0:
        return False, "the folder is busy (%s); close the game and try again" % (msg or rc)
    return True, "unmounted"


# ---------------------------------------------------------------- pages
def consoles():
    names = set()
    try:
        names = {e.name for e in ROMS.iterdir() if (e.is_dir() or e.is_symlink()) and NAME.match(e.name)}
    except OSError:
        pass
    return names | set(config()["consoles"])


def console_row(console):
    entry = config()["consoles"].get(console)
    if entry:
        value = state(console, entry)[1]
    elif target(console).is_symlink():
        value = link_value(link_info(console))
    elif mounted_at(console):
        value = "MOUNTED BY SOMETHING ELSE"
    else:
        value = "INTERNAL STORAGE"
    out("PAGE", console.upper(), value, console.upper() + " ROM FOLDER", "drives-console --console %s" % console)


def page_main():
    cfg = config()["consoles"]
    out("GROUP", "ROM FOLDERS ON OTHER DRIVES")
    links = convertible()
    if not cfg:
        out("ROW", "NONE YET", "CHOOSE A CONSOLE BELOW")
    if links:
        out("ACTION", ("USE MY %d LINKS AS GCM DRIVE FOLDERS" % len(links)) if len(links) > 1 else "USE MY LINK AS A GCM DRIVE FOLDER", "",
            "REPLACE THESE ROM FOLDER LINKS WITH GCM DRIVE FOLDERS?\n\n%s\n\nYOUR GAMES STAY WHERE THEY ARE: GCM SHOWS THE SAME "
            "FOLDERS, NOW AND AT EVERY BOOT. ONLY THE LINKS ARE REPLACED. USE INTERNAL STORAGE (OR UNINSTALLING GCM) PUTS A LINK BACK."
            % ", ".join(c.upper() for c in links), "drives-convert-all")
    for c in sorted(cfg):
        console_row(c)
    rest = sorted(consoles() - set(cfg))
    gcm = [c for c in rest if c in MANAGED]
    out("GROUP", "CONSOLES GCM MANAGES")
    for c in gcm:
        console_row(c)
    others = [c for c in rest if c not in MANAGED]
    out("GROUP", "")
    out("PAGE", "ALL OTHER CONSOLES", "%d" % len(others), "ROM FOLDERS ON OTHER DRIVES", "drives-others")
    ds = drives()
    out("GROUP", "CONNECTED DRIVES")
    if not ds:
        out("ROW", "NO OTHER DRIVE FOUND", "CONNECT ONE AND OPEN THIS PAGE AGAIN")
    for d in ds:
        out("ROW", d["label"], free_text(host(d["point"])))


def page_others(letter=None):
    cfg = config()["consoles"]
    others = sorted(c for c in consoles() - set(cfg) if c not in MANAGED)
    if letter:
        others = [c for c in others if (c[0].upper() if c[0].isalpha() else "#") == letter]
    elif len(others) > MAX_ROWS:
        letters = sorted({c[0].upper() if c[0].isalpha() else "#" for c in others})
        out("GROUP", "BY FIRST LETTER")
        for l in letters:
            n = sum(1 for c in others if (c[0].upper() if c[0].isalpha() else "#") == l)
            out("PAGE", l, "%d" % n, "CONSOLES: " + l, "drives-others --letter %s" % l)
        return
    out("GROUP", "CONSOLES")
    if not others:
        out("ROW", "NONE", "")
    for c in others[:MAX_ROWS]:
        console_row(c)


def page_console(console):
    console = check_console(console)
    entry = config()["consoles"].get(console)
    t = target(console)
    out("GROUP", "/userdata/roms/" + console)
    if entry:
        code, text = state(console, entry)
        out("ROW", "STATUS", text)
        d = drive_by_uuid(entry.get("uuid"))
        out("ROW", "DRIVE", d["label"] if d else "%s (NOT CONNECTED)" % entry.get("drive", "?"))
        out("ROW", "FOLDER", "/" + entry.get("path", ""))
        if code == "pending":
            out("ACTION", "USE IT NOW", "", "USE THE DRIVE FOLDER FOR %s NOW?" % console.upper(),
                "drives-use --console %s --folder %s" % (console, folder_token(entry["uuid"], entry.get("path", ""))))
        out("ACTION", "USE INTERNAL STORAGE", "",
            "USE INTERNAL STORAGE FOR %s AGAIN?\n\nGCM STOPS USING THE DRIVE FOLDER. NOTHING IS COPIED OR DELETED ON EITHER SIDE.\n\n%s"
            % (console.upper(), REFRESH), "drives-release --console %s" % console)
    elif t.is_symlink():
        info = link_info(console) or {"ok": False, "shown": "?", "why": "GCM CANNOT READ THE LINK"}
        out("ROW", "STATUS", "LINK (NOT MANAGED BY GCM)")
        out("ROW", "POINTS TO", info["shown"])
        if mounted_at(console):
            out("ROW", "WHY", "ANOTHER SCRIPT OR SERVICE ALREADY MOUNTS A FOLDER HERE; GCM LEAVES IT ALONE.")
        elif info["ok"]:
            if info.get("broken"):
                out("ROW", "FOUND ON", "%s/%s (THE DRIVE'S NAME CHANGED)" % (info["drive"]["label"], info["rel"]))
            out("ACTION", "USE IT AS A GCM DRIVE FOLDER", "", convert_question(console, info), "drives-convert --console %s" % console)
        else:
            out("ROW", "WHY", info["why"])
        return
    elif mounted_at(console):
        out("ROW", "STATUS", "MOUNTED BY SOMETHING ELSE")
        out("ROW", "WHY", "ANOTHER SCRIPT OR SERVICE ALREADY USES A FOLDER HERE; GCM LEAVES IT ALONE.")
        return
    else:
        out("ROW", "STATUS", "INTERNAL STORAGE")
    ds = drives()
    out("GROUP", "CHOOSE A FOLDER ON" if not entry else "CHOOSE ANOTHER FOLDER ON")
    if not ds:
        out("ROW", "NO OTHER DRIVE FOUND", "CONNECT ONE AND OPEN THIS PAGE AGAIN")
    for d in ds:
        out("PAGE", d["label"], free_text(host(d["point"])), "CHOOSE A FOLDER",
            "drives-browse --console %s --folder %s" % (console, folder_token(d["uuid"], "")))


def where_text(info):
    return "%s/%s" % (info["drive"]["label"], info["rel"]) if info["rel"] else info["drive"]["label"]


def convert_question(console, info):
    return ("REPLACE THE LINK /userdata/roms/%s WITH A GCM DRIVE FOLDER FOR %s?\n\nYOUR GAMES STAY WHERE THEY ARE: GCM SHOWS THE "
            "SAME FOLDER, NOW AND AT EVERY BOOT, EVEN IF THE DRIVE'S NAME CHANGES. ONLY THE LINK IS REPLACED. USE INTERNAL STORAGE "
            "(OR UNINSTALLING GCM) PUTS A LINK BACK." % (console, where_text(info)))


def question(console, d, rel):
    q = "USE %s/%s FOR %s GAMES?\n\nGCM SHOWS THAT FOLDER AS /userdata/roms/%s, NOW AND AT EVERY BOOT. NOTHING IS COPIED OR DELETED." % (
        d["label"], rel, console.upper(), console)
    n = internal_items(console)
    if n:
        q += "\n\nTHE INTERNAL FOLDER HAS %d ITEMS: THEY ARE HIDDEN (NOT DELETED) WHILE THE DRIVE FOLDER IS IN USE." % n
    return q


def page_browse(console, t):
    console = check_console(console)
    d, rel, folder = from_token(t)
    if not folder.is_dir():
        out("ERROR", "That folder is gone"); return
    out("GROUP", "%s/%s" % (d["label"], rel))
    if rel:
        out("ACTION", "USE THIS FOLDER", "", question(console, d, rel),
            "drives-use --console %s --folder %s" % (console, t))
        parent = str(Path(rel).parent)
        out("PAGE", ".. (UP ONE FOLDER)", "", "CHOOSE A FOLDER",
            "drives-browse --console %s --folder %s" % (console, folder_token(d["uuid"], "" if parent == "." else parent)))
    new = (rel + "/" if rel else "") + console
    if folder.name != console and not (folder / console).exists():
        out("ACTION", "CREATE \"%s\" HERE AND USE IT" % console, "",
            "CREATE THE FOLDER %s/%s AND USE IT FOR %s GAMES?\n\nIT STARTS EMPTY: COPY YOUR GAMES INTO IT (FROM A PC OR FILE MANAGER).\n\n%s"
            % (d["label"], new, console.upper(), question(console, d, new).split("\n\n", 1)[1]),
            "drives-use --console %s --folder %s --create" % (console, folder_token(d["uuid"], new)))
    try:
        subs = sorted((e for e in folder.iterdir() if e.is_dir() and not e.is_symlink() and not e.name.startswith(".")),
                      key=lambda e: (e.name.lower() != console.lower(), e.name.lower()))
    except OSError:
        subs = []
    out("GROUP", "FOLDERS (%d)" % len(subs))
    for s in subs[:MAX_ROWS]:
        out("PAGE", s.name, "", "CHOOSE A FOLDER",
            "drives-browse --console %s --folder %s" % (console, folder_token(d["uuid"], (rel + "/" if rel else "") + s.name)))


# ---------------------------------------------------------------- actions
def use(console, t, create=False):
    console = check_console(console)
    tgt = target(console)
    if tgt.is_symlink():
        out("ERROR", "/userdata/roms/%s is a link. Remove the link first; GCM does not write through links." % console); return 1
    cfg = config()
    old = cfg["consoles"].get(console)
    m = mounted_at(console)
    if m and not (old and state(console, old)[0] == "active"):
        out("ERROR", "Something else already uses a folder at /userdata/roms/%s; GCM leaves it alone." % console); return 1
    if create:
        # only "<a real folder on the drive>/<console>" can be created
        try:
            uuid, _, rel = base64.urlsafe_b64decode(t + "=" * (-len(t) % 4)).decode().partition("/")
        except (ValueError, UnicodeDecodeError):
            out("ERROR", "That folder is not valid"); return 1
        up = os.path.dirname(rel.strip("/"))
        _, _, parent = from_token(folder_token(uuid, up))
        if os.path.basename(rel.strip("/")) != console or not parent.is_dir() or parent.is_symlink():
            out("ERROR", "That folder is not valid"); return 1
        (parent / console).mkdir(exist_ok=True)
    d, rel, folder = from_token(t)
    if not rel:
        out("ERROR", "Choose a folder on the drive, not the whole drive"); return 1
    if not folder.is_dir():
        out("ERROR", "That folder is gone"); return 1
    if old and state(console, old)[0] == "active":
        ok, msg = unmount(console, old)
        if not ok:
            out("ERROR", "Could not stop using the old folder: %s" % msg); return 1
    entry = {"uuid": d["uuid"], "drive": d["label"], "path": rel, "added": now()}
    ok, msg = mount(console, entry)
    if not ok:
        if old:
            mount(console, old)
        out("ERROR", "Could not use %s/%s: %s" % (d["label"], rel, msg)); return 1
    cfg["consoles"][console] = entry
    save(cfg)
    out("OK", "%s games now come from %s/%s (also after every boot while the drive is connected).\n\n%s"
        % (console.upper(), d["label"], rel, REFRESH))
    return 0


def release(console):
    console = check_console(console)
    cfg = config()
    entry = cfg["consoles"].get(console)
    if not entry:
        out("OK", "%s already uses internal storage." % console.upper()); return 0
    ok, msg = unmount(console, entry)
    if not ok:
        out("ERROR", "Could not stop using the drive folder: %s" % msg); return 1
    back = restore_link(console, entry)
    del cfg["consoles"][console]
    save(cfg)
    if back is True:
        out("OK", "%s uses a link again, as before GCM used the drive folder: %s. Nothing was copied or deleted.\n\n%s"
            % (console.upper(), entry.get("link_now", entry["link"]), REFRESH))
    elif back:
        out("OK", "%s uses internal storage again. %s\n\n%s" % (console.upper(), back, REFRESH))
    else:
        out("OK", "%s uses internal storage again. Nothing was copied or deleted.\n\n%s" % (console.upper(), REFRESH))
    return 0


def restore_link(console, entry):
    """A converted link: put it back (only over the empty folder GCM made). True, a reason, or None (not a link)."""
    if not entry.get("link"):
        return None
    t = target(console)
    if mounted_at(console) or t.is_symlink():
        return "The link was not put back: something else is at /userdata/roms/%s." % console
    link = entry["link"]
    d = drive_by_uuid(entry.get("uuid"))
    if d:
        # point it where the folder is now (the drive's /media name may have changed since the link was made)
        link = str(Path(d["point"]) / entry["path"]) if entry.get("path") else d["point"]
    try:
        if t.is_dir():
            if any(t.iterdir()):
                return "The link (%s) was not put back: the internal folder is not empty." % link
            t.rmdir()
        os.symlink(str(host(link)) if str(ROOT) != "/" and link.startswith("/") else link, t)
    except OSError as e:
        return "The link (%s) was not put back: %s." % (link, e)
    entry["link_now"] = link
    return True


def convert(console):
    """Replace a ROM folder link to a folder on another drive with a GCM drive folder for the same folder."""
    console = check_console(console)
    cfg = config()
    t = target(console)
    if console in cfg["consoles"] or not t.is_symlink() or mounted_at(console):
        return False, "%s: not a link GCM can replace" % console.upper()
    info = link_info(console)
    if not info or not info["ok"]:
        return False, "%s: %s" % (console.upper(), (info or {}).get("why", "GCM cannot read the link").lower())
    d = info["drive"]
    entry = {"uuid": d["uuid"], "drive": d["label"], "path": info["rel"], "added": now(), "link": info["raw"]}
    os.unlink(t)
    t.mkdir()
    ok, msg = mount(console, entry)
    if not ok:
        try:
            t.rmdir()
            os.symlink(info["raw"], t)
        except OSError:
            pass
        return False, "%s: %s (the link was put back)" % (console.upper(), msg)
    cfg["consoles"][console] = entry
    save(cfg)
    return True, "%s: %s" % (console.upper(), where_text(info))


def convert_one(console):
    ok, msg = convert(console)
    if not ok:
        out("ERROR", msg); return 1
    out("OK", "%s games now come from %s through GCM (also after every boot while the drive is connected). The link was replaced; "
              "nothing was copied or deleted.\n\n%s" % (console.upper(), msg.split(": ", 1)[1], REFRESH))
    return 0


def convert_all():
    done, failed = [], []
    for c in convertible():
        ok, msg = convert(c)
        (done if ok else failed).append(msg)
    if not done:
        out("ERROR", "No link was replaced.%s" % ("\n\n" + "\n".join(failed) if failed else "")); return 1
    out("OK", "Now GCM drive folders (links replaced, nothing copied or deleted):\n%s%s\n\n%s"
        % ("\n".join(done), ("\n\nNOT REPLACED:\n" + "\n".join(failed)) if failed else "", REFRESH))
    return 0


def apply(wait=0):
    """At boot: mount every saved folder; keep trying for <wait> seconds for drives that are not connected yet."""
    cfg = config()["consoles"]
    todo = dict(cfg)
    deadline = time.time() + max(0, wait)
    while True:
        for c in sorted(todo):
            code, text = state(c, todo[c])
            if code in ("pending", "active"):
                ok, msg = mount(c, todo[c])
                print("GCM drives: %s: %s" % (c, msg), flush=True)
                del todo[c]
            elif code in ("link", "other", "no-folder"):
                print("GCM drives: %s: %s" % (c, text.lower()), flush=True)
                del todo[c]
        if not todo or time.time() >= deadline:
            break
        time.sleep(2)
    for c in sorted(todo):
        print("GCM drives: %s: drive not connected; using internal storage" % c, flush=True)
    return 0


def release_all():
    """Uninstall: stop GCM's mounts; converted links are put back (and forgotten), so the games stay reachable."""
    cfg = config()
    for c, entry in sorted(cfg["consoles"].items()):
        ok, msg = unmount(c, entry)
        print("GCM drives: %s: %s" % (c, msg), flush=True)
        if ok and entry.get("link"):
            back = restore_link(c, entry)
            print("GCM drives: %s: %s" % (c, "link put back" if back is True else back), flush=True)
            if back is True:
                del cfg["consoles"][c]
    save(cfg)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("drives", "drives-console", "drives-others", "drives-browse", "drives-use",
                                       "drives-release", "drives-convert", "drives-convert-all", "apply", "release-all"))
    p.add_argument("--console"); p.add_argument("--folder"); p.add_argument("--letter")
    p.add_argument("--create", action="store_true"); p.add_argument("--wait", type=int, default=0)
    a = p.parse_args(argv)
    if a.command == "drives": page_main()
    elif a.command == "drives-console": page_console(a.console)
    elif a.command == "drives-others": page_others(a.letter)
    elif a.command == "drives-browse": page_browse(a.console, a.folder)
    elif a.command == "drives-use": return use(a.console, a.folder, a.create)
    elif a.command == "drives-release": return release(a.console)
    elif a.command == "drives-convert": return convert_one(a.console)
    elif a.command == "drives-convert-all": return convert_all()
    elif a.command == "apply": return apply(a.wait)
    elif a.command == "release-all": return release_all()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        out("ERROR", exc); sys.exit(1)
