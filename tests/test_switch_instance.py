"""gcm_switch_instance.py and the scanner with the Switch add-on's seven emulators, in a scratch Batocera layout.
Usage: test_switch_instance.py <add-ons/game-content-manager folder>"""
import ast, json, os, subprocess, sys, tempfile
from pathlib import Path
ADDON = Path(sys.argv[1]).resolve(); HELPER = ADDON / "gcm_switch_instance.py"; fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n, flush=True)
    if not c: fails.append(n)
EMUS = ["eden-emu", "ryujinx-emu", "eden-nightly-emu", "citron-emu", "suyu-emu", "ryujinx-canary-emu", "kenjinx-emu"]
with tempfile.TemporaryDirectory() as t:
    r = Path(t); u = r / "userdata"; c = u / "system/configs"
    (c / "emulationstation").mkdir(parents=True); (r / "usr/share/emulationstation").mkdir(parents=True)
    (r / "usr/share/batocera").mkdir(parents=True); (r / "usr/share/batocera/batocera.version").write_text("44\n")
    (c / "emulationstation/es_systems_switch.cfg").write_text(
        "<systemList><system><name>switch</name><emulators>%s</emulators></system></systemList>" % "".join(
            '<emulator name="%s"><cores><core default="%s">%s</core></cores></emulator>' % (e, str(e == "eden-emu").lower(), e)
            for e in EMUS))
    ini = "[Data%20Storage]\nnand_directory=/userdata/saves/switch/{0}/nand\n[UI]\nPaths\\external_content_dirs\\size=1\n"
    for d in ("eden", "eden-nightly/eden", "citron"):
        (c / d).mkdir(parents=True); (c / d / "qt-config.ini").write_text(ini.format(d))
    for d in ("Ryujinx", "Ryujinx-canary", "Kenji-NX"):
        (c / d / "games").mkdir(parents=True); (c / d / "Config.json").write_text('{"game_dirs": []}')
    roms = u / "roms/switch"; roms.mkdir(parents=True)
    for g in ("A.nsp", "B.nsp", "C.nsp", "D.nsp"):
        (roms / g).write_bytes(b"x")
    (roms / "gamelist.xml").write_text("<gameList><game><path>./A.nsp</path><emulator>ryujinx-canary-emu</emulator></game>"
                                       "<game><path>./B.nsp</path><name>B</name></game></gameList>")
    conf = u / "system/batocera.conf"
    conf.write_text('switch["C.nsp"].emulator=kenjinx-emu\nswitch["D.nsp"].emulator=auto\n')
    env = dict(os.environ, GCM_SWITCH_ROOT=str(r))
    env.pop("GCM_SWITCH_EMULATOR", None)
    run = lambda rom: dict(l.split("\t", 1) for l in subprocess.run([sys.executable, "-B", str(HELPER), str(rom)],
                                                                      capture_output=True, text=True, env=env).stdout.split("\n") if "\t" in l)
    a, b, cc, d = (run(roms / g) for g in ("A.nsp", "B.nsp", "C.nsp", "D.nsp"))
    check("a game's own emulator in gamelist.xml (Ryujinx Canary) and its folder",
          a.get("EMULATOR") == "ryujinx-canary-emu" and a.get("FOLDER") == str(c / "Ryujinx-canary"))
    check("a game with no choice uses ES's default (Eden) and Eden's settings",
          b.get("EMULATOR") == "eden-emu" and b.get("SETTINGS") == str(c / "eden/qt-config.ini"))
    check("a game's emulator in batocera.conf (Kenji-NX) and its folder", cc.get("FOLDER") == str(c / "Kenji-NX"))
    check("'auto' means the default", d.get("EMULATOR") == "eden-emu")
    conf.write_text(conf.read_text() + "switch.emulator=citron-emu\n")
    check("the Switch system's own choice comes before the default",
          run(roms / "B.nsp").get("SETTINGS") == str(c / "citron/qt-config.ini"))
    check("a game's own choice comes before the system's", run(roms / "A.nsp").get("EMULATOR") == "ryujinx-canary-emu")
    conf.write_text('switch["C.nsp"].emulator=kenjinx-emu\n')

    # the function each backend file uses, taken from a real backend file
    def backend(kind, rom, extra_env=None, helper=HELPER, file="gamecontentctl.py"):
        src = (ADDON / file).read_text()
        fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "_gcm_switch")
        code = ast.get_source_segment(src, fn) + "\nimport sys, os\nsys.argv=['x'] + (['--rom', %r] if %r else [])\nprint(_gcm_switch(%r, 'DEFAULT'))\nprint(os.environ.get('GCM_SWITCH_EMULATOR',''))" % (str(rom), bool(rom), kind)
        e = dict(env, GCM_SWITCH_INSTANCE=str(helper), **(extra_env or {}))
        return subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, env=e).stdout.split("\n")
    out = backend("ryujinx_root", roms / "A.nsp")
    check("backend: Ryujinx folder for a Ryujinx Canary game", out[0] == str(c / "Ryujinx-canary"))
    check("backend: the game's emulator is passed on to the tools it starts", out[1] == "ryujinx-canary-emu")
    check("backend: Eden Nightly's settings for an Eden Nightly game",
          backend("yuzu_config", roms / "B.nsp", {"GCM_SWITCH_EMULATOR": "eden-nightly-emu"})[0] == str(c / "eden-nightly/eden/qt-config.ini"))
    check("backend: suyu not started yet still gets suyu's own (missing) settings, never another emulator's",
          backend("yuzu_config", roms / "B.nsp", {"GCM_SWITCH_EMULATOR": "suyu-emu"})[0] == str(c / "suyu/qt-config.ini"))
    check("backend: Ryujinx folder for a Ryujinx game", backend("ryujinx_root", roms / "B.nsp", {"GCM_SWITCH_EMULATOR": "ryujinx-emu"})[0] == str(c / "Ryujinx"))
    check("backend: a Ryujinx folder asked for an Eden game gets GCM's usual one",
          backend("ryujinx_root", roms / "B.nsp")[0] == "DEFAULT")
    check("backend: without the helper file, GCM's usual path",
          backend("yuzu_config", roms / "B.nsp", helper=r / "missing.py")[0] == "DEFAULT")
    check("backend: Emuendo games use Ryujinx's folder", backend("ryujinx_root", roms / "B.nsp", {"GCM_SWITCH_EMULATOR": "emuendo"})[0] == str(c / "Ryujinx"))
    # the old Switch pack: Eden in configs/yuzu, configs/eden a link to it, and no game known (pages for all games)
    (c / "yuzu").mkdir(); (c / "yuzu/qt-config.ini").write_text(ini.format("yuzu"))
    check("no game (pages for all games): Citron's old settings first, as before",
          backend("yuzu_config", None, {"GCM_SWITCH_EMULATOR": ""})[0] == str(c / "yuzu/qt-config.ini"))
    (c / "yuzu/qt-config.ini").rename(c / "yuzu/off")
    check("no game, only the Switch add-on's Eden: Eden's settings (as 5.0 before this)",
          backend("yuzu_config", None, {"GCM_SWITCH_EMULATOR": ""})[0] == str(c / "eden/qt-config.ini"))
    (c / "yuzu/off").rename(c / "yuzu/qt-config.ini")
    check("Citron without its own settings but the old pack's: those",
          backend("yuzu_config", roms / "B.nsp", {"GCM_SWITCH_EMULATOR": "citron-emu"})[0] == str(c / "citron/qt-config.ini"))
    (c / "citron/qt-config.ini").unlink()
    check("Citron with only the old pack's settings uses them",
          backend("yuzu_config", roms / "B.nsp", {"GCM_SWITCH_EMULATOR": "citron-emu"})[0] == str(c / "yuzu/qt-config.ini"))
    (c / "citron/qt-config.ini").write_text(ini.format("citron")); (c / "yuzu/qt-config.ini").unlink(); (c / "yuzu").rmdir()

    # the scanner lists all seven as supported, each on its own files
    scan_env = dict(os.environ, GCM_SCAN_ROOT=str(r))
    subprocess.run([sys.executable, "-B", str(ADDON / "gcm-emulator-scan.py")], capture_output=True, text=True, env=scan_env)
    st = {e["emulator"]: e for e in json.loads((ADDON.relative_to(ADDON.anchor) and (u / "system/add-ons/game-content-manager/emulator-registry.json")).read_text())["emulators"] if e["system"] == "switch"}
    check("scanner: Citron and Ryujinx supported by name", st["citron-emu"]["status"] == st["ryujinx-emu"]["status"] == "built-in")
    for emu, route, cfg in (("eden-emu", "citron-emu", "eden/qt-config.ini"), ("eden-nightly-emu", "citron-emu", "eden-nightly/eden/qt-config.ini"),
                            ("suyu-emu", "citron-emu", "suyu/qt-config.ini"), ("ryujinx-canary-emu", "ryujinx-emu", "Ryujinx-canary/Config.json"),
                            ("kenjinx-emu", "ryujinx-emu", "Kenji-NX/Config.json")):
        e = st.get(emu, {})
        check("scanner: %s supported on its own files (%s), through %s" % (emu, cfg, route),
              e.get("status") == "compatible" and e.get("route_as") == route and e.get("config") == "userdata/system/configs/" + cfg)
    check("scanner: suyu not started yet says so", any("not started yet" in x for x in st["suyu-emu"]["evidence"]))
print("ALL SWITCH INSTANCE CHECKS PASS" if not fails else "FAILED: %s" % fails)
sys.exit(1 if fails else 0)
