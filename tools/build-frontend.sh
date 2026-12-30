#!/bin/bash
# Build GCM's frontend (emulationstation) with a Batocera 44 x86_64 build tree, with GCM's ScreenScraper login.
#
# Needs, once:
#   - Batocera 44's build system with the frontend package built:
#       git clone --depth 1 --branch batocera-44 --recurse-submodules --shallow-submodules \
#           https://github.com/batocera-linux/batocera.linux.git ~/batocera.linux
#       cd ~/batocera.linux && make x86_64-pkg PKG=batocera-emulationstation
#   - the keys file ~/.gcm-keys (see emulationstation/BUILD.md, "ScreenScraper"). It is never committed.
#
# Result: ~/batocera.linux/gcm-frontend/build/emulationstation (debug data removed).
# Settings: BATO (Batocera build tree), KEYS (keys file), GCM_REF (GCM branch or commit, default main).
set -euo pipefail

BATO=${BATO:-$HOME/batocera.linux}
KEYS=${KEYS:-$HOME/.gcm-keys}
GCM_URL=https://github.com/klova5/Game-Content-Manager-GCM-for-Batocera.git
GCM_REF=${GCM_REF:-main}
ES_COMMIT=04b2a9e6cee66e1b89434b8a2cfa23d952875e53
W=$BATO/gcm-frontend
die() { echo "FAIL: $*" >&2; exit 1; }

[ -f "$BATO/output/x86_64/host/share/buildroot/toolchainfile.cmake" ] \
    || die "no Batocera toolchain in $BATO (run: make x86_64-pkg PKG=batocera-emulationstation)"
ES_BUILT=""
for d in "$BATO"/output/x86_64/build/batocera-emulationstation-*; do
    [ -f "$d/es-app/src/guis/GuiMenu.cpp" ] && [ -f "$d/.stamp_patched" ] && ES_BUILT=$d
done
if [ -z "$ES_BUILT" ]; then
    ls -d "$BATO"/output/x86_64/build/batocera-emulationstation* 2>&1 || true
    die "no patched Batocera frontend source in $BATO/output/x86_64/build (did make x86_64-pkg PKG=batocera-emulationstation finish?)"
fi
case "$ES_BUILT" in *"$ES_COMMIT"*) ;; *) die "$ES_BUILT is not Batocera 44's frontend ($ES_COMMIT)";; esac
echo "== Batocera frontend: $ES_BUILT"
[ -f "$KEYS" ] || die "no keys file $KEYS (see emulationstation/BUILD.md)"
grep -qE '^SCREENSCRAPER_DEV_LOGIN=devid=[^&]+&devpassword=.+' "$KEYS" || die "$KEYS has no SCREENSCRAPER_DEV_LOGIN"
grep -qE '^SCREENSCRAPER_SOFTNAME=.+' "$KEYS" || die "$KEYS has no SCREENSCRAPER_SOFTNAME"

mkdir -p "$W"
echo "== GCM source ($GCM_REF)"
[ -d "$W/gcm/.git" ] || git clone -q "$GCM_URL" "$W/gcm"
git -C "$W/gcm" fetch -q origin "$GCM_REF"
git -C "$W/gcm" checkout -q --detach FETCH_HEAD
echo "   $(git -C "$W/gcm" log --oneline -1)"

echo "== Batocera's frontend source with Batocera's v44 patches (from the Batocera build)"
rm -rf "$W/src" "$W/build"
cp -a "$ES_BUILT" "$W/src"
rm -rf "$W/src/buildroot-build" "$W/src"/.stamp_* "$W/src"/.files-list*
find "$W/src" \( -name CMakeCache.txt -o -name cmake_install.cmake \) -delete
find "$W/src" -name CMakeFiles -type d -prune -exec rm -rf {} +
[ -f "$W/src/external/pugixml/src/pugixml.cpp" ] || die "pugixml submodule missing in $ES_BUILT"

echo "== GCM's changes"
cp "$W/gcm/emulationstation/es-app/src/guis/GuiGcmNative.h" "$W/src/es-app/src/guis/"
patch -d "$W/src" -p1 -s --no-backup-if-mismatch < "$W/gcm/emulationstation/gcm-emulationstation.patch"

install -m 600 "$KEYS" "$W/keys"
trap 'rm -f "$W/keys"' EXIT
cat > "$W/build-in-docker.sh" <<'EOF'
set -euo pipefail
W=/build/gcm-frontend
L=$(grep -E '^SCREENSCRAPER_DEV_LOGIN=' $W/keys | cut -d= -f2-)
S=$(grep -E '^SCREENSCRAPER_SOFTNAME=' $W/keys | cut -d= -f2-)
CMAKE=$([ -x /x86_64/host/bin/cmake ] && echo /x86_64/host/bin/cmake || echo cmake)
$CMAKE -S $W/src -B $W/build -DCMAKE_TOOLCHAIN_FILE=/x86_64/host/share/buildroot/toolchainfile.cmake \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS="-D_LARGEFILE_SOURCE -D_LARGEFILE64_SOURCE -D_FILE_OFFSET_BITS=64 -O2 -g0 -D_FORTIFY_SOURCE=1 -DX86_64" \
  -DBATOCERA=ON -DGL=ON -DDISABLE_KODI=OFF -DENABLE_PULSE=ON -DENABLE_TTS=ON -DENABLE_FILEMANAGER=ON \
  -DSCREENSCRAPER_DEV_LOGIN="$L" -DSCREENSCRAPER_SOFTNAME="$S" > $W/cmake.log
$CMAKE --build $W/build -j"$(nproc)"
# ES's CMakeLists puts the program in the source folder, not the build folder
cp $W/src/emulationstation $W/build/emulationstation
STRIP=$(ls /x86_64/host/bin/*-linux-gnu-strip | head -1)
$STRIP --strip-debug $W/build/emulationstation
EOF

echo "== Building (inside Batocera's build container)"
cd "$BATO"
make x86_64-shell BATCH_MODE=1 CMD="bash /build/gcm-frontend/build-in-docker.sh"
rm -f "$W/keys"

BIN=$W/build/emulationstation
[ -f "$BIN" ] || die "no $BIN"
grep -q jeuInfos.php "$BIN" && echo "SCREENSCRAPER IN" || die "SCREENSCRAPER MISSING (no developer login compiled in)"
grep -q "GAME CONTENT MANAGER" "$BIN" && echo "GCM MENUS IN" || die "GCM's menus are missing"
echo "PASS: $BIN"
sha256sum "$BIN"
