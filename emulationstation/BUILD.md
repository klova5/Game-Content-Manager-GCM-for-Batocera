# Building the GCM frontend

The GCM frontend is Batocera's own EmulationStation with GCM's menus added. Since developer preview 4
it is built from the **same source and patches as Batocera v44 stable's frontend**.

## Source

1. Batocera EmulationStation at commit `04b2a9e6cee66e1b89434b8a2cfa23d952875e53` (the version Batocera 44
   stable ships), with its `external/pugixml` submodule:
   https://github.com/batocera-linux/batocera-emulationstation
2. Batocera's six v44 patches, applied in alphabetical order with `patch -p1`, from
   `package/batocera/emulationstation/batocera-emulationstation/` in the `batocera-44` branch of
   https://github.com/batocera-linux/batocera.linux:
   `001-no-next-slot`, `002-quit-add-shift`, `003-fix-sleep-theme-downloader`, `004-http-api-shutdown`,
   `batocera-emulationstation-battery-event`, `batocera-emulationstation-config-event-codes`.
3. GCM's changes:
   - copy [`es-app/src/guis/GuiGcmNative.h`](es-app/src/guis/GuiGcmNative.h) into the same folder;
   - apply [`gcm-emulationstation.patch`](gcm-emulationstation.patch) with `patch -p1`. It includes
     `GuiGcmNative.h` in `GuiMenu.cpp`, adds the **UPDATES** and **DLC** rows to a game's Advanced Game
     Options (`GuiMenu::popSpecificConfigurationGui`, before *Screen ratio choice*) for the consoles GCM
     manages (Switch 2 included), routes emulators the GCM scanner found compatible to their family's
     backend (e.g. Eden to Citron), adds **GAME CONTENT MANAGER** to the main menu (above *System
     settings*), and shows Advanced Game Options for PS3 and PS4 games (`GuiGameOptions.cpp`).

## Build

Cross-compile with a Batocera 44 x86_64 buildroot toolchain (Batocera's SDL2 is patched; plain SDL2 lacks
`SDL_Joystick*EventCodeById` and `SDL_JoystickDevicePathById`). Use Batocera's x86_64 options:

```
cmake -S <source> -B <build> -DCMAKE_TOOLCHAIN_FILE=<buildroot>/host/share/buildroot/toolchainfile.cmake \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS="-D_LARGEFILE_SOURCE -D_LARGEFILE64_SOURCE -D_FILE_OFFSET_BITS=64 -O2 -g0 -D_FORTIFY_SOURCE=1 -DX86_64" \
  -DBATOCERA=ON -DGL=ON -DDISABLE_KODI=OFF -DENABLE_PULSE=ON -DENABLE_TTS=ON -DENABLE_FILEMANAGER=ON
cmake --build <build>
```

The release ships the result with debug data removed (`strip --strip-debug`).

### With Batocera's build system (tools/build-frontend.sh)

[`tools/build-frontend.sh`](../tools/build-frontend.sh) does all of the above on a PC with Batocera 44's
build system, whose `make x86_64-pkg PKG=batocera-emulationstation` has been run once (a few hours): it takes
that build's patched frontend source, applies GCM's changes from GitHub, and builds in Batocera's build
container with the ScreenScraper login below.

### ScreenScraper

Batocera's frontend compiles the ScreenScraper scraper in only when it is built with a ScreenScraper
developer login (`#ifdef SCREENSCRAPER_DEV_LOGIN`); without one, ScreenScraper is missing from the scraper
list. Batocera builds with its own private login. GCM builds with GCM's own, which is **never committed**:
it lives in a keys file on the build machine, as Batocera's does (`keys.txt`).

1. Once, create the keys file (it prompts; nothing is shown or saved in the shell history):

   ```bash
   read -rp "devid: " ID; read -rsp "devpassword: " PW; echo; read -rp "softname: " SN; printf 'SCREENSCRAPER_DEV_LOGIN=devid=%s&devpassword=%s\nSCREENSCRAPER_SOFTNAME=%s\n' "$ID" "$PW" "$SN" > ~/.gcm-keys && chmod 600 ~/.gcm-keys && unset ID PW SN
   ```

   The login is put into URLs as is, so a password with characters other than letters, digits, `-`, `_`
   and `.` must be written URL-encoded, and must not contain `"` or `\`. The softname is the name
   registered with ScreenScraper (ES sends it followed by its version, e.g. `GCM 42`); without it, ES
   would send `Batocera-Emulationstation`.

2. Add both to the cmake command above:

   ```bash
   -DSCREENSCRAPER_DEV_LOGIN="$(grep -E '^SCREENSCRAPER_DEV_LOGIN=' ~/.gcm-keys | cut -d= -f2-)" \
   -DSCREENSCRAPER_SOFTNAME="$(grep -E '^SCREENSCRAPER_SOFTNAME=' ~/.gcm-keys | cut -d= -f2-)"
   ```

   cmake caches them: after changing the keys file, re-run cmake (or delete the build folder).

3. Check the result has the scraper (prints `SCREENSCRAPER IN`):

   ```bash
   grep -q jeuInfos.php <build>/emulationstation && echo "SCREENSCRAPER IN" || echo "SCREENSCRAPER MISSING"
   ```

The login ends up inside the released binary, as in Batocera's, so use a login made for GCM only.

## Rebasing on a new Batocera version

Take the EmulationStation commit and patches listed in that Batocera version's
`batocera-emulationstation.mk`, apply them, then copy `GuiGcmNative.h` and apply `gcm-emulationstation.patch`
(adjusting its context if the menu code moved). `GuiGcmNative.h` uses only EmulationStation's public GUI
classes, so it normally needs no changes.
