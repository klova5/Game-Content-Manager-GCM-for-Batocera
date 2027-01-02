# GCM – Game Content Manager for Batocera (5.0)

GCM adds a **Game Content Manager** to Batocera's game menu (Advanced Game Options) and main menu. It finds,
verifies, installs, enables and uninstalls **updates and DLC** for each game, from your internal
storage and external drives, without touching your original files.

> Keep backups of anything you care about: GCM changes emulator content and, for Switch 2, game files.

## Supported

| | |
|---|---|
| Batocera | **44** stable, x86_64 (Xorg) and x86-64-v3 (Wayland/LabWC) |
| Nintendo Switch | Eden, Eden Nightly, Citron, suyu, Ryujinx, Ryujinx Canary, Kenji-NX and Emuendo (updates and DLC) |
| Nintendo Switch 2 | Lichii (updates and DLC for NUP games) |
| PlayStation 4 | shadPS4 (updates and DLC) |
| Other systems | RPCS3, Cemu, Vita3K and others: update management (varies by system) |

## What it does

- **Detected / Available lists** per game: content found on your drives, and content GCM has verified.
- **Verify** checks each package's integrity once; unchanged files are never read again (proof reuse).
- **Install / Enable / Apply Changes** registers verified content with the emulator.
- **Uninstall** removes the content from the emulator and deletes GCM's own copies; your original
  packages on internal and external drives are never deleted. Uninstalled items return to Detected.
- **Copy to GCM** keeps a GCM-managed copy of a Switch update or DLC (optional; Switch registers in place).
- Works with exFAT/FAT external drives (stable file identity even though those drives have no file numbers).

## Changes in 5.0

Release `GCM-v5.0`, for Batocera 44 stable.

- **Rebuilt frontend, with ScreenScraper.** GCM's frontend is now built with Batocera's own build system from
  Batocera 44's frontend source and patches, plus GCM's changes, and with GCM's own ScreenScraper developer
  login. ScreenScraper is back in the scraper list (Main menu > Scraper) while GCM is running; before, GCM's
  frontend had no ScreenScraper at all. You can still enter your own ScreenScraper account in the scraper settings
  for your own daily quota, as on standard Batocera.

- **All seven emulators of the new Switch add-on.** The Switch add-on (now from the SBUA) installs Eden, Eden
  Nightly, Citron, suyu, Ryujinx, Ryujinx Canary and Kenji-NX, each with its own settings and NAND (for example
  `configs/eden` and `/userdata/saves/switch/eden`), and no longer the shared `configs/yuzu`. GCM listed Eden as
  NEEDS WORK and the others wrongly or not at all. Now every Switch game gets the Game Content Manager for the
  emulator it is set to (its own choice in Advanced game options, else the Switch system's, else the default, Eden),
  and GCM works on that emulator's files only: Eden, Eden Nightly, Citron and suyu through GCM's Citron backend,
  Ryujinx, Ryujinx Canary and Kenji-NX through its Ryujinx backend. Installing an update for an Eden game puts it in
  Eden, not in Citron. An emulator you have not started yet is listed with a note to start it once. Switch keys are
  also found in `/userdata/bios/switch`, where the new add-on puts them.
- **Restarting GCM over SSH:** `batocera-services stop GCM` typed in an SSH session now hands over to the standard
  frontend and waits until it is running, as switching GCM off in its own Services menu does; `batocera-services
  start GCM` then brings GCM back. Before, the stop was treated as a shutdown and left a black screen until a reboot.
  A shutdown or reboot still stops GCM without starting the standard frontend.
- **PS3 update packages (.pkg):** the PS3 update page's SCAN SYSTEM now also finds update packages for the game
  (by its content ID and PARAM.SFO), not only unpacked update folders. GCM checks the package's own checksum, unpacks
  it like RPCS3's package installer does, and installs it into RPCS3's `dev_hdd0/game/<game ID>` on top of what is
  there (the game's own data, or an earlier update), keeping a copy of every file it replaces. Several updates
  stack in version order; UNINSTALL removes them newest first and puts back exactly what was there before. Packages
  with SDAT files are not supported yet: GCM says so, and RPCS3 (File > Install Packages) can install them.
- **DEEP SCAN: choose the drives.** Picking DEEP SCAN (or FAST + DEEP) now lists every mounted drive with an on/off
  switch; only the drives switched on are searched, so the whole system is searched only when every drive is on.
  FAST SCAN is unchanged, and now also looks in `<drive>/batocera-roms/<system>` (ROM folders kept on another drive).
- **MANUAL SCAN:** SCAN SYSTEM's third button (it replaces FAST + DEEP; run FAST SCAN and then DEEP SCAN for that).
  Pick a drive and browse it: the list shows its folders and only the file types that console's updates come in.
  Selecting a folder asks SCAN FOLDER (that folder and the folders in it) or BROWSE FOLDER; selecting a file asks
  "Scan this file?". What it finds is added to the earlier scan results; if the file or folder holds nothing for
  this game, GCM says why (for example, which game a package is for). B goes back one folder.
- **Ryujinx family (Ryujinx, Ryujinx-canary, Kenji-NX, Emuendo) as fast as the emulator's own menus:**
  VERIFY reads only the package header and content list (game, type, version, every part present with the right
  size), as the emulator does, instead of hashing the whole file; results are marked as header-checked. INSTALL
  asks each time: REGISTER IN PLACE (instant; the update stays on its drive) or COPY TO GCM STORAGE (copied in one
  read, then the emulator uses the copy). Originals are never changed; APPLY still selects the update.
- **Instant re-checks of Switch updates and DLC:** GCM reuses a verification result while the file is provably
  unchanged (same device, inode, size, modification and change times). Packages in GCM's own storage stay
  verified across reboots; a copy GCM makes of a verified package is recorded as verified. Any change to a file
  means a full check again.
- **Faster Ryujinx, Ryujinx-canary, Kenji-NX and Emuendo installs:** after registering, GCM re-verifies only the
  game being installed instead of re-reading every registered update and DLC of every Switch game. The other games
  keep their last check (their settings and files are still compared whenever they are used); after a reboot the
  first install still checks all of them once.
- **Ryujinx, Ryujinx-canary, Kenji-NX and Emuendo installs no longer fail after a Switch game is deleted or renamed.**
  Before registering an update or DLC, GCM re-checks every game it has recorded; a game whose file had gone made that
  check, the install and its undo stop with "No such file or directory" (shown as "Inspect Ryujinx registration").
- **No more duplicate scan buttons:** the update and DLC pages of PS3, Wii U, PS Vita, Xbox 360, 3DS and the other
  consoles with their own scan showed SCAN SYSTEM and SCAN STATUS twice since 4.1; they show them once again.
- **Emuendo** (BUA add-on, Switch online play) is supported through GCM's Ryujinx backend: Emuendo runs its own
  Ryujinx but links each game's update and DLC lists to the Switch add-on Ryujinx's, so updates and DLC GCM installs
  for Ryujinx are Emuendo's too. Games set to "Emuendo: NetPlay" get the Game Content Manager like Ryujinx games, and
  the GAME CONTENT MANAGER page lists it as SUPPORTED VIA RYUJINX (it was under NEEDS WORK). GCM checks the sharing on
  disk first: Emuendo's launcher, or its games' lists being links to Ryujinx's.
- How the frontend is built: [emulationstation/BUILD.md](emulationstation/BUILD.md) and
  [tools/build-frontend.sh](tools/build-frontend.sh).

## Changes in 4.5

Release `GCM-v4.5`, for Batocera 44 stable.


- **Symlinked ROM folders:** ROM FOLDERS ON OTHER DRIVES now shows where a linked ROM folder points
  (e.g. `LINK TO WD_BLACK/roms/ps3`) and can take it over: **USE IT AS A GCM DRIVE FOLDER** on the console's page,
  or **USE MY LINKS AS GCM DRIVE FOLDERS** for all of them at once. The link is replaced by a GCM drive folder for the
  same folder on the drive, so GCM manages the console's updates and DLC like any other folder; the games stay where they
  are, and GCM finds the drive by its ID, so a drive whose name changes (e.g. NVMe drives renumbered at boot) keeps
  working. A link broken by such a rename is recognised when the same folder is on a connected drive, and can be
  converted too. **USE INTERNAL STORAGE**, or uninstalling GCM, puts a link back, pointing where the folder is now.
  Links to internal storage or to a missing folder are left alone.

## Changes in 4.4

Release `GCM-v4.4`, for Batocera 44 stable.


- **ROM FOLDERS ON OTHER DRIVES** (GAME CONTENT MANAGER → STORAGE): keep a console's games on another drive.
  Pick the console, the drive and the folder (or let GCM create `<console>` there); GCM shows that folder as
  `/userdata/roms/<console>`, now and at every boot. It is a bind mount, not a symlink, so GCM, the emulators
  and the game lists see a normal folder. The drive is remembered by its ID, so renaming it or changing USB ports
  does not matter. If the drive is not connected, the console uses internal storage; nothing is ever copied or
  deleted. **USE INTERNAL STORAGE** undoes it. After a change: Main menu → Game settings → Update gamelists.
  GCM refuses a ROM folder that is a symlink and leaves alone a folder something else already mounted.

## Changes in 4.3

Release `GCM-v4.3`, for Batocera 44 stable.


- **GCM starts again by itself** when its frontend closes (a crash, a kill, or a setting that restarts the
  frontend), as Batocera does for its own frontend. A shutdown, reboot, suspend or service stop still ends it,
  and if GCM closes 3 times in a row within 30 seconds of starting, the standard frontend takes over.
- **Restart GCM from the menu, no SSH needed:** System Settings → Services → **GCM** off brings up the
  standard frontend (also from GCM's own menu); switching it on again brings GCM back.
- The service is now called **GCM** in the Services menu (it was `GCMV36`); installing moves "start at boot"
  over, and the old `GCMV36` and `GCMV35` entries are removed.
- A leftover shutdown marker or `/tmp/restart.please` no longer stops GCM from starting again until a reboot.
- **NO DLC/UPDATE FUNCTION:** the GAME CONTENT MANAGER page now tells apart a system GCM does not support yet
  (NOT SUPPORTED) from an emulator that cannot load updates or DLC at all, such as Kyty for PS5.

## Changes in 4.2

Release `GCM-v4.2`, for Batocera 44 stable.

- **Faster start at boot:** GCM takes over about a second after the standard frontend appears (it was about
  12 seconds). It switches once the standard frontend has been up for 0.5 seconds, checked every 0.1 seconds.
- **Safe start for slower systems:** if that first takeover fails, the standard frontend comes back and GCM
  tries again (up to two more times), this time waiting until the standard frontend has finished loading its
  game lists, theme and splash screen. A frontend that never reports this is taken over after 3 minutes; if
  every attempt fails, the standard frontend stays.

## Changes in 4.1

Release `GCM-v4.1`, for Batocera 44 stable.

- **MANUAL INSTALL** on a game's UPDATES and DLC pages, for an update or DLC GCM did not detect for that game
  (another game's or region's ID included). GCM warns first and cannot confirm the game uses it.
  - **PS4 (shadPS4):** lists the PS4 packages and unpacked folders GCM found; installs the chosen one into the game's
    `<GAME ID>-UPDATE` folder or `DLC/<GAME ID>/<label>` (packages are unpacked with GCM's PS4 extractor), checks every
    file, never overwrites, and lists it as INSTALLED BY YOU with REMOVE. E.g. a US DLC for an EU game.
  - **Switch 2 (Lichii):** copies the chosen package to GCM's Switch 2 store for this game; it is then installed from
    the Available list like any other item. Lichii only uses content whose ID matches the game.
- **MANUAL CONTENT for Windows games** (GAME CONTENT MANAGER page): mark files as a game, an update or DLC, pair them
  with a game, and copy them as-is into the game's folder or another folder you pick; every copy is checked, recorded
  and removable.
- Consoles without updates or DLC are no longer listed as needing work.

## Changes in 4.0 developer preview 1

Release `GCM-v4.0-preview-1`, for Batocera 44 stable. A big enough update to start version 4.0 (it was
planned as v3.6 developer preview 5); internal names such as `v36-permanent` and the `GCMV36` service stay
as they are, so earlier previews update in place.

- **Switch 2 (Lichii):** updates and DLC for games stored as `.nup` files, on the same Detected / Available
  pages as the other consoles. GCM writes them into the game file with its own NUP tool
  (`system/add-ons/game-content-manager/switch2/gcm-nup.py`): the new file is written beside the old one,
  every package is checked and every copied byte compared, and only then does it replace the original.
  Anything taken out of a game is saved to GCM's Switch 2 store first (`/userdata/system/game-content/switch2`);
  **REMOVE GCM COPY** deletes a store copy of an item that is in the game.
- **Emulator scanner** (at every boot): finds new emulators and add-on consoles and decides whether GCM can
  manage them. Emulators that share a supported emulator's storage (e.g. Eden linked to Citron's folder) are
  handled automatically by that emulator's backend.
- **Content inspector** (at every boot): identifies update and DLC files by their contents (Switch and
  Switch 2 packages, PS4 / PS3 packages, Wii WADs, Xbox 360 packages, unpacked game folders), on every
  console GCM manages and on connected drives.
- **GAME CONTENT MANAGER** in the main menu: what the scanner and inspector found, what needs work before GCM
  can manage it, **RESCAN NOW**, and a manual **copy as-is** for files GCM cannot identify (with a warning;
  GCM cannot confirm such a file works).
- **Backup drive:** a connected drive with `roms/switch_update` (e.g. a backup HDD) is detected for Switch
  updates and DLC; when it is unplugged GCM uses the internal folder again.
- **Batocera x86-64-v3 (Wayland) image:** the permanent supervisor starts the GCM frontend inside the stock
  frontend's Wayland session (`WAYLAND_DISPLAY`, SDL/Qt Wayland settings) instead of forcing an Xorg display
  and cookie. On the x86_64 (Xorg) image nothing changes. Covered by `tests/test_supervisor_wayland.py`.
- A Citron content folder on the internal drive that is missing is created again, so it no longer blanks
  every Switch game's UPDATES and DLC.

## Changes in developer preview 4

Release `GCM-v3.6-preview-4` (5.7 MB), for Batocera 44 stable.


- **Frontend rebuilt on Batocera v44 stable's EmulationStation** (commit `04b2a9e`, with Batocera's own v44
  patches and build options). GCM's frontend now matches Batocera's: the v44 menu options, the power-button
  shutdown through EmulationStation, PulseAudio sound, text-to-speech and the x86_64-only options
  (e.g. *Hide EmulationStation when running a game*). Earlier previews used the July 2026 source.
- How to build it: [`emulationstation/BUILD.md`](emulationstation/BUILD.md).

## Changes in developer preview 3

Release `GCM-v3.6-preview-3` (5.4 MB). Tested on the Batocera v44 beta of Nov 16 2026.

- **Batocera v44 beta (61TI):** GCM falls back to whatever frontend Batocera ships, so a Batocera update no
  longer stops GCM from starting (it only refuses if something is mounted over the standard frontend).
  GCM finds the X display's cookie itself (Batocera 44 moved it to `/userdata/system/.serverauth.<n>`).
- **Citron (61TJ):** an update installed for both Ryujinx and Citron (two byte-identical copies, proven by
  their verified SHA-256) counts as one; Citron's own install copy is the active one. Before, the game's
  UPDATES and DLC showed UNKNOWN ("multiple indistinguishable active update registrations").
- **PS4 (61TJ):** while GCM checks a game's update and DLC files the menu says `ASSESSING` (was
  `UNASSESSED`), `CHECK FAILED` if the check fails, and `NOT RECOGNISED` for DLC folders it cannot
  identify. The value updates by itself when the check finishes (frontend change in `GuiGcmNative.h` and
  `gcm-emulationstation.patch`).

## Install

Download `gcm-v5.0-batocera44-x86_64.zip` from this repository's
[Releases](https://github.com/klova5/Game-Content-Manager-GCM-for-Batocera/releases), copy it to
`/userdata/system` on the Batocera device, then from Batocera's terminal (or an SSH session on the device):

```bash
cd /userdata/system
unzip gcm-v5.0-batocera44-x86_64.zip      # or: python3 -m zipfile -e gcm-v5.0-batocera44-x86_64.zip .
cd gcm-v5.0
bash install.sh --check     # only checks the device; writes nothing
bash install.sh --start     # installs and switches to GCM (and at every boot)
```

`bash install.sh` without `--start` installs without switching; it prints the command to switch later.
Updating an earlier version: `bash install.sh --replace --start` (the BUA app does this for you).

## Switching frontends

GCM runs as its own build of Batocera's EmulationStation. The standard frontend stays installed.

```bash
python3 /userdata/system/add-ons/game-content-manager/v36-permanent/gcm-frontend-switch.py v36   # GCM
python3 /userdata/system/add-ons/game-content-manager/v36-permanent/gcm-frontend-switch.py v34   # standard
python3 /userdata/system/add-ons/game-content-manager/v36-permanent/gcm-frontend-switch.py status
```

Without a terminal: **System Settings → Services → GCM** switches GCM off (the standard frontend comes back)
and on again (GCM takes over), in GCM's menu and in the standard one.

## Uninstall

```bash
bash uninstall.sh           # back to the standard frontend; removes GCM's program files
bash uninstall.sh --purge   # also removes GCM's state and GCM-managed copies in /userdata/system/game-content
```

Games, saves and emulator settings are never removed.

## Logs

- `/userdata/system/logs/gcm-v36-debug.log` – errors caught in GCM menus, and crash details
- `/userdata/system/logs/gcm-v36-permanent.log` – frontend supervisor
- `/userdata/system/logs/gcm-emulator-scan.txt` – what the emulator scanner found
- `/userdata/system/logs/gcm-content-inspection.txt` – what the content inspector found
- `/userdata/system/logs/gcm-uninstall-cleanup.log` – what uninstall cleanup deleted

## Known limitations

- Built for Batocera 44 on 64-bit PCs (the x86_64 and x86-64-v3 images); other versions and
  architectures are refused by the installer. On x86-64-v3 the supervisor change above is needed
  (not yet in a release zip).
- Folder names still carry development history (`/userdata/system/gcm-native-test/...`): hundreds of
  files locate and verify each other by exact path and checksum, so they are kept as they are for now.
- Citron loads every update/DLC file in its folders: an update or DLC that is *your own file* in one of
  Citron's folders cannot be uninstalled from GCM (GCM never deletes originals); remove or move the file.
- Switch 2: changing a game rewrites its `.nup` file (about 1-2 minutes for 30 GB) and needs free space for one
  copy of it next to the game. Lichii must be closed.
- A console the scanner reports as needing work still needs a GCM backend before its updates and DLC can be
  managed.

## Licence

GCM's own code is licensed under the **GNU General Public License v3.0** ([LICENSE](LICENSE)).
The GCM frontend in the release zip is a build of Batocera's EmulationStation and keeps its own licence
(see [NOTICE.md](NOTICE.md)).

## Repository layout

| Folder | Contents |
|---|---|
| `system/` | The GCM tools exactly as installed under `/userdata/system` (Python; the menu calls them) |
| `emulationstation/` | GCM's menu (`es-app/src/guis/GuiGcmNative.h`), its patch to Batocera's EmulationStation, and `BUILD.md` |
| `installer/` | `install.sh`, `uninstall.sh` and `gcm_install.py`, as shipped in the release zip |
| `tests/` | Offline fixtures: `bash tests/run_tests.sh` (Python 3; g++ for the frontend test; the `zstandard` module for the NUP tests) |
| `tools/` | `repin.py`: after editing files in `system/`, updates every checksum that pins them |

The release zip also contains the prebuilt GCM frontend (Batocera EmulationStation with GCM's menu),
built for Batocera 44 x86_64. How it is built from Batocera's EmulationStation, GCM's header and
[`gcm-emulationstation.patch`](emulationstation/gcm-emulationstation.patch): [`emulationstation/BUILD.md`](emulationstation/BUILD.md). See [NOTICE.md](NOTICE.md) for its licence.

Tools find and verify each other by exact path and SHA-256: editing a file in `system/` makes the tools
that pin it refuse to run until their pins are updated. `tools/repin.py` does that:
`python3 tools/repin.py system <relative/path>=<edited copy> ...`
