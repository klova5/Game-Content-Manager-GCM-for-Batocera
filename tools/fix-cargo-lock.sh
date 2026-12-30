#!/bin/bash
# Batocera build helper: re-pick a Rust package's dependencies for Batocera's own Rust version.
#
# Some Batocera 44 Rust packages (e.g. host-cargo-c) have no Cargo.lock of their own: their crates are picked
# at download time at the newest versions, which can need a newer Rust than Batocera 44's (1.95), so the
# build stops with "rustc 1.95.0 is not supported by the following packages". This picks again, the newest
# versions that work with Batocera's Rust, and vendors them where Batocera's offline build looks for them.
#
# Run inside Batocera's build container, from the batocera.linux folder, with the package's build folder name:
#   make x86_64-shell BATCH_MODE=1 CMD="bash /build/fix-cargo-lock.sh host-cargo-c-v0.10.19"
# then run the build again.
set -euo pipefail
[ $# -ge 1 ] || { echo "usage: fix-cargo-lock.sh <build folder name>..." >&2; exit 2; }
export PATH=/x86_64/host/bin:$PATH CARGO_HOME=/tmp/fix-cargo-home CARGO_RESOLVER_INCOMPATIBLE_RUST_VERSIONS=fallback
echo "Batocera's Rust: $(rustc --version)"
for name in "$@"; do
    d=/x86_64/build/$name
    [ -f "$d/Cargo.toml" ] || { echo "FAIL: no Rust package in $d" >&2; exit 1; }
    cd "$d"
    [ -d .cargo.gcm-bak ] && { rm -rf .cargo; mv .cargo.gcm-bak .cargo; }
    vendor=$(sed -n 's/^directory *= *"\(.*\)"/\1/p' .cargo/config.toml 2>/dev/null | head -1)
    [ -n "$vendor" ] || { echo "FAIL: no vendored crates set up in $d/.cargo/config.toml" >&2; exit 1; }
    mv .cargo .cargo.gcm-bak                       # reach crates.io, not the vendored copies
    rm -f Cargo.lock
    cargo generate-lockfile
    rm -rf "$vendor"
    cargo vendor --locked "$vendor" >/dev/null
    mv .cargo.gcm-bak .cargo
    rm -f .stamp_built .stamp_host_installed .stamp_staging_installed .stamp_target_installed
    echo "OK: $name (crates picked for $(rustc --version | cut -d' ' -f2))"
done
