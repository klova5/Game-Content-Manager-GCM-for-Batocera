#!/usr/bin/env python3
"""Which Switch emulator a game uses, and where that emulator keeps its files.

The Switch add-on installs several emulators, each with its own settings and its own NAND (saves, installed
firmware, updates and DLC): Eden, Eden Nightly, Citron and suyu (yuzu family: qt-config.ini) and Ryujinx,
Ryujinx Canary and Kenji-NX (Ryujinx family: a folder with games/<title id>/updates.json and dlc.json).
GCM has one backend per family; the frontend calls it with the family's name (citron-emu, ryujinx-emu) and
the game's ROM. This finds which of the emulators that game is set to, the way ES does (the game's own
setting, then the Switch system's, then the default in ES's system list), so the backend works on that
emulator's files.

Backends load this file by path and call yuzu_config(default) or ryujinx_root(default). With no game (pages
for all games), or a game set to an emulator of the other family, they get what GCM used before.

  gcm_switch_instance.py <rom>      prints the game's emulator and its files
"""
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(os.environ.get("GCM_SWITCH_ROOT", "/"))          # tests use a scratch root
U = ROOT / "userdata"
CONFIGS = U / "system/configs"
SYSTEM = "switch"

# ES emulator name: its settings, first that exists (the old Switch pack kept Eden, and Citron, in configs/yuzu)
YUZU = {
    "eden-emu": ("eden/qt-config.ini", "yuzu/qt-config.ini"),
    "eden": ("eden/qt-config.ini", "yuzu/qt-config.ini"),
    "eden-nightly-emu": ("eden-nightly/eden/qt-config.ini",),
    "citron-emu": ("citron/qt-config.ini", "yuzu/qt-config.ini"),
    "citron": ("citron/qt-config.ini", "yuzu/qt-config.ini"),
    "suyu-emu": ("suyu/qt-config.ini",),
}
# ES emulator name: its folder in configs. Emuendo links its games' lists to Ryujinx's.
RYUJINX = {
    "ryujinx-emu": "Ryujinx",
    "ryujinx": "Ryujinx",
    "ryujinx-canary-emu": "Ryujinx-canary",
    "kenjinx-emu": "Kenji-NX",
    "emuendo": "Ryujinx",
}
LEGACY_YUZU = ("yuzu/qt-config.ini", "eden/qt-config.ini")
ENV = "GCM_SWITCH_EMULATOR"


def _read(path, limit=32 << 20):
    try:
        with open(path, "rb") as f:
            return f.read(limit).decode("utf-8", "replace")
    except OSError:
        return ""


def _from_gamelist(rom):
    """The game's emulator in its folder's gamelist.xml (ES saves a game's own choice there)."""
    rom = Path(rom)
    for folder in [rom.parent, *rom.parents][:4]:
        text = _read(folder / "gamelist.xml")
        if not text or "<emulator>" not in text:
            continue
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            continue
        want = os.path.normpath(str(rom))
        for game in root.iter("game"):
            path = (game.findtext("path") or "").strip()
            if not path:
                continue
            listed = os.path.normpath(path if path.startswith("/") else str(folder / path))
            if listed == want:
                return (game.findtext("emulator") or "").strip() or None
    return None


def _from_conf(rom):
    """The game's, then the Switch system's emulator in batocera.conf."""
    text = _read(U / "system/batocera.conf", 4 << 20)
    name = Path(rom).name
    game = system = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#") or "=" not in line:
            continue
        key, value = (s.strip() for s in line.split("=", 1))
        if key == '%s["%s"].emulator' % (SYSTEM, name):
            game = value
        elif key == "%s.emulator" % SYSTEM:
            system = value
    pick = lambda v: v if v and v.lower() not in ("auto", "default") else None
    return pick(game), pick(system)


def _default():
    """The Switch system's default emulator in ES's system lists (the core marked default)."""
    lists = sorted((CONFIGS / "emulationstation").glob("es_systems*.cfg")) + [ROOT / "usr/share/emulationstation/es_systems.cfg"]
    for f in lists:
        text = _read(f, 8 << 20)
        if "<name>%s</name>" % SYSTEM not in text:
            continue
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            continue
        for system in root.iter("system"):
            if (system.findtext("name") or "").strip() != SYSTEM:
                continue
            first = None
            for emu in system.iter("emulator"):
                name = (emu.get("name") or "").strip()
                first = first or name
                if any(c.get("default") == "true" for c in emu.iter("core")):
                    return name
            if first:
                return first
    return None


def game_emulator(rom):
    """The ES emulator name a Switch game runs with, lower case, or None."""
    own = _from_gamelist(rom)
    game, system = _from_conf(rom)
    name = own or game or system or _default()
    return name.lower() if name else None


def _rom_from_argv(argv):
    for i, a in enumerate(argv):
        if a == "--rom" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--rom="):
            return a.split("=", 1)[1]
    return None


def current_emulator(argv=None):
    """This game's emulator: from GCM_SWITCH_EMULATOR (set for the tools a backend starts), else from the
    --rom of this program's command line. Remembered in GCM_SWITCH_EMULATOR for the tools it starts."""
    name = os.environ.get(ENV, "").strip().lower()
    if name:
        return name
    rom = _rom_from_argv(sys.argv if argv is None else argv)
    if not rom:
        return None
    name = game_emulator(rom)
    if name:
        os.environ[ENV] = name
    return name


def _first(candidates):
    paths = [CONFIGS / c for c in candidates]
    return next((p for p in paths if p.is_file()), paths[0])


def yuzu_config(default="/userdata/system/configs/yuzu/qt-config.ini", emulator=None):
    """The qt-config.ini GCM's yuzu-family (Citron) backend works on for this game."""
    name = emulator or current_emulator()
    if name in YUZU:
        return str(_first(YUZU[name]))
    found = [CONFIGS / c for c in LEGACY_YUZU if (CONFIGS / c).is_file()]
    return str(found[0]) if found else default


def ryujinx_root(default="/userdata/system/configs/Ryujinx", emulator=None):
    """The folder GCM's Ryujinx backend works on for this game."""
    name = emulator or current_emulator()
    if name in RYUJINX:
        return str(CONFIGS / RYUJINX[name])
    return default


def ryujinx_roots():
    """Every Ryujinx-family emulator's folder: what content may still be in use when GCM deletes a copy."""
    return sorted({str(CONFIGS / f) for f in RYUJINX.values()} | {str(CONFIGS / "ryujinx")})


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[-1].strip())
        sys.exit(2)
    emu = game_emulator(sys.argv[1])
    print("EMULATOR\t%s" % (emu or "unknown"))
    if emu in YUZU:
        print("SETTINGS\t%s" % yuzu_config(emulator=emu))
    elif emu in RYUJINX:
        print("FOLDER\t%s" % ryujinx_root(emulator=emu))
    else:
        print("FILES\tnot a Switch emulator GCM supports")
