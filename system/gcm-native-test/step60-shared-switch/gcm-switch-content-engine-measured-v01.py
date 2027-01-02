
"""Shared Switch discovery and verification; no emulator registration writes."""
import argparse
import contextlib
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

DEV = Path("/userdata/system/gcm-native-test/v34-development")
COMPONENTS = Path("/userdata/system/gcm-native-test/step59-citron-backend-v01")
PINS = {
    "candidates": (Path(__file__).resolve().parent / "gcm-switch-index-candidates-measured-v01.py",
        "5a1ae30cfd58d5be1b386fb1a3a2a5eedd5978b7a89f143aa04d95eaba2cdcfa"),
    "package": (COMPONENTS / "citron-package-verify-v03.py",
        "bb55e6eb0aa1d02e73e9191ca4df3c75b0eadabd8e2f5c228578d22d4586c886"),
    "metadata": (DEV / "gcm-v35-auto-preview-measured-v01.py",
        "39f1a368e0ecbb5696f5d5eaad6859f29ce474406855d4e5a4bd94e7a99f9795"),
    "base": (Path(__file__).resolve().parent / "gcm-switch-base-identity-measured-v01.py",
        "8f75b9d790613c697096e3228d0a376fc9933b2fa50d9895ddcb74f8e85aeb34"),
    "guard": (DEV / "gcm-v35-guarded-preview-measured-v01.py",
        "27cc7e5f5e248ddba89a8f96b8a8aafef416c22f4ef665a372200b47e9c3f979"),
}
CHECKS = (
    "preview_passed", "identity_match", "main_content_hashes_verified",
    "meta_archive_hash_verified", "base_meta_nca_sha256_verified",
    "base_source_stat_unchanged", "update_source_stat_unchanged",
    "source_stat_unchanged_during_scan",
)


# Optional measured telemetry; original content checks remain authoritative.
def _gcm_progress():
    import hashlib as _hashlib
    import importlib.util as _importlib
    from pathlib import Path as _Path
    if "_GCM_PROGRESS_MODULE" not in globals():
        _path = _Path('/userdata/system/gcm-native-test/step61-common-content/gcm-global-action-progress-measured-v01.py')
        if _path.is_symlink() or _hashlib.sha256(_path.read_bytes()).hexdigest() != 'd51d7b1e5dbe6a07e259c356da4f61a60b0fb25ae9c7d608735d121712882c2e':
            raise ValueError("Measured progress dependency changed")
        _spec = _importlib.spec_from_file_location("gcm_measured_progress", _path)
        _module = _importlib.module_from_spec(_spec)
        _spec.loader.exec_module(_module)
        globals()["_GCM_PROGRESS_MODULE"] = _module
    return globals()["_GCM_PROGRESS_MODULE"]

def load(name):
    path, expected = PINS[name]
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Shared dependency changed: " + path.name)
    spec = importlib.util.spec_from_file_location("shared_switch_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def identity(path):
    s = Path(path).stat()
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]

# GCM 5.0: a verified result is reused while the file is provably unchanged, so checking the same package again
# is instant (as when the emulator registers it itself) instead of re-reading gigabytes. It is reused only for
# the same game file and package path, with identical device, inode, size, modification and change times (the
# kernel updates the change time on any write, rename or permission change), and only if this verifier produced
# it. Results last across reboots only for packages in GCM's own storage on a Linux filesystem; any other
# package's result is reused only within the boot that verified it.
PROOF_CACHE = Path(__file__).resolve().parent / "state" / "verified-proof-cache.json"
MANAGED_ROOT = Path("/userdata/system/game-content/switch")
CTIME_FILESYSTEMS = ("ext4", "btrfs", "xfs", "f2fs")

def _boot():
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()

def _verifier():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

def _filesystem(path):
    import re as _re
    best, kind = None, None
    try:
        lines = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return None
    for line in lines:
        left, _, right = line.partition(" - ")
        fields = left.split()
        if len(fields) < 5 or not right.split():
            continue
        point = _re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), fields[4])
        inside = path == point or path.startswith(point.rstrip("/") + "/")
        if inside and (best is None or len(point) >= len(best)):
            best, kind = point, right.split()[0]
    return kind

def _persistent(source):
    try:
        root = str(MANAGED_ROOT.resolve(strict=True))
    except OSError:
        return False
    text = str(source)
    return text.startswith(root + "/") and _filesystem(text) in CTIME_FILESYSTEMS

def _cache_key(base, source, content_type, level="full"):
    text = str(base) + "\0" + str(source) + "\0" + content_type + ("" if level == "full" else "\0" + level)
    return hashlib.sha256(text.encode()).hexdigest()

def _level(proof):
    return "header" if proof.get("verification") == "HEADER" else "full"

def _cache_read():
    try:
        if PROOF_CACHE.is_symlink() or PROOF_CACHE.parent.is_symlink():
            return {}
        state = json.loads(PROOF_CACHE.read_text())
    except (OSError, ValueError):
        return {}
    if (not isinstance(state, dict) or state.get("schema") != "GCM_SWITCH_PROOF_CACHE_V1"
            or not isinstance(state.get("records"), dict)):
        return {}
    return state["records"]

def _cached(base, source, content_type, level="full"):
    proof = _cache_read().get(_cache_key(base, source, content_type, level))
    if not isinstance(proof, dict) or proof.get("verifier") != _verifier() or _level(proof) != level:
        return None
    if (proof.get("status") != "PASS" or proof.get("base") != str(base)
            or proof.get("source") != str(source) or proof.get("content_type") != content_type):
        return None
    try:
        if proof.get("source_stats") != [identity(base), identity(source)]:
            return None
    except OSError:
        return None
    boot = _boot()
    if proof.get("boot_id") != boot and not _persistent(source):
        return None
    result = dict(proof)
    result.pop("verifier", None)
    result["boot_id"] = boot
    return result

def _remember(proof):
    # Saving a result only saves time later: a failure here never fails a verification.
    try:
        import fcntl
        import os
        folder = PROOF_CACHE.parent
        if folder.is_symlink() or PROOF_CACHE.is_symlink():
            return
        folder.mkdir(mode=0o700, exist_ok=True)
        with open(folder / ".verified-proof-cache.lock", "a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            boot, kept = _boot(), {}
            for key, item in _cache_read().items():
                try:
                    if (Path(item["source"]).is_file() and Path(item["base"]).is_file()
                            and (item.get("boot_id") == boot or _persistent(item["source"]))):
                        kept[key] = item
                except Exception:
                    continue
            kept[_cache_key(proof["base"], proof["source"], proof["content_type"], _level(proof))] = dict(
                proof, verifier=_verifier())
            fd, name = tempfile.mkstemp(prefix=".verified-proof-cache-", dir=folder)
            try:
                with os.fdopen(fd, "w") as stream:
                    json.dump({"schema": "GCM_SWITCH_PROOF_CACHE_V1", "records": kept}, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(name, PROOF_CACHE)
            finally:
                Path(name).unlink(missing_ok=True)
    except Exception:
        pass

def remember_copy(proof, destination, digest, source_digest=None):
    """GCM copied a verified package into its own storage and read the copy back: the copy has the same bytes
    (same SHA-256) as the verified file, so the result is recorded for the copy too. A header-checked result
    has no whole-file SHA-256, so the caller passes the original's SHA-256 read during the copy instead."""
    try:
        base, copy = inputs(proof["base"], destination)
        expected = source_digest if _level(proof) == "header" else proof.get("sha256")
        if (proof.get("status") != "PASS" or not digest or digest != expected
                or proof.get("source_stats", [None])[0] != identity(base)):
            return
        record = {key: value for key, value in proof.items() if key != "verifier"}
        record.update(source=str(copy), source_stats=[identity(base), identity(copy)], boot_id=_boot())
        _remember(record)
    except Exception:
        pass

def inputs(rom, package):
    base = Path(rom).resolve(strict=True)
    source = Path(package).resolve(strict=True)
    if not base.is_file() or not source.is_file() or base.samefile(source):
        raise ValueError("Distinct base game and content files required")
    if base.suffix.lower() not in (".nsp", ".xci") or source.suffix.lower() != ".nsp":
        raise ValueError("NSP/XCI base and NSP content required")
    return base, source

def candidates(rom, content_type):
    if content_type not in ("update", "dlc"):
        raise ValueError("Unsupported content type")
    return load("candidates").candidates(rom, content_type)

def verify(rom, package, content_type, level="full"):
    """level "full": every part's SHA-256 and the guarded update check (reads the whole file).
    level "header" (GCM 5.0): the game, type, version and package structure from the header and content list,
    as the emulator reads it; the result says verification HEADER and claims no content hashes."""
    if content_type not in ("update", "dlc"):
        raise ValueError("Unsupported content type")
    if level not in ("full", "header"):
        raise ValueError("Unsupported verification level")
    base, source = inputs(rom, package)
    cached = _cached(base, source, content_type, level)
    if cached is not None:
        return cached
    before = [identity(base), identity(source)]
    metadata = load("metadata")
    packages = _gcm_progress().instrument_switch(load("package"))

    with tempfile.TemporaryDirectory(prefix="gcm-shared-switch-") as temporary:
        folder = Path(temporary)
        base_folder = folder / "base"
        base_folder.mkdir()
        verification_base = base
        if base.suffix.lower() == ".xci":
            verification_base, base_report = load("base").xci_application(
                base, folder / "xci")
        else:
            base_report = metadata.inspect(base, base_folder)
        base_cnmt = base_report["cnmt"]
        if base_cnmt["type"] != 0x80:
            raise ValueError("Selected ROM is not a base application")
        application_id = base_cnmt["title_id"]
        report = packages.verify(source, application_id, content_type, **({"hashes": False} if level == "header" else {}))
        if content_type == "update" and level == "header":
            if base_cnmt["related_id"] != report["title_id"]:
                raise ValueError("Base and update identities are not reciprocal")
        elif content_type == "update":
            if base_cnmt["related_id"] != report["title_id"]:
                raise ValueError("Base and update identities are not reciprocal")
            guard = load("guard")
            # The existing guard restricts reports to its own results directory.
            with tempfile.TemporaryDirectory(
                    prefix="shared-switch-", dir=guard.RESULTS) as guarded:
                output = Path(guarded) / "report.json"
                result = subprocess.run([
                    sys.executable, "-B", str(PINS["guard"][0]),
                    "--base", str(verification_base), "--update", str(source),
                    "--output", str(output),
                ], capture_output=True, text=True, timeout=1900)
                if result.returncode or not output.is_file():
                    raise ValueError("Shared guarded update verification failed")
                proof = json.loads(output.read_text())
                if (
                    proof.get("status") != "PASS"
                    or not all(proof.get(field) is True for field in CHECKS)
                    or proof.get("import_authorized") is not False
                    or proof.get("changes_performed") is not False
                    or proof.get("base_title_id") != application_id
                    or proof.get("patch_title_id") != report["title_id"]
                    or str(proof.get("patch_version")) != str(report["internal_version"])
                ):
                    raise ValueError("Guarded update proof mismatch")

    after = [identity(base), identity(source)]
    if before != after:
        raise ValueError("Base game or content changed during verification")
    if level == "header":
        if report.get("verification") != "HEADER" or report.get("header_structure_verified") is not True:
            raise ValueError("Header check did not pass")
    elif (report.get("primary_content_hashes_verified") is not True
            or report.get("present_content_hashes_verified") is not True):
        raise ValueError("Required content hash checks did not pass")
    proof = {
        "schema": "GCM_SHARED_SWITCH_CONTENT_PROOF_V1",
        **report,
        "status": "PASS",
        "base": str(base),
        "source": str(source),
        "source_stats": after,
        "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "base_metadata_verified": True,
        "identity_match": True,
        "import_authorized": False,
        "changes_performed": False,
    }
    _remember(proof)
    return proof

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("candidates", "verify", "check-dependencies"))
    parser.add_argument("--rom")
    parser.add_argument("--source")
    parser.add_argument("--type", choices=("update", "dlc"))
    args = parser.parse_args()
    with contextlib.redirect_stdout(sys.stderr):
        if args.action == "check-dependencies":
            for name in PINS:
                load(name)
            result = {"status": "PASS", "game_allowlist": False,
                      "content_types": ["update", "dlc"]}
        else:
            if not args.rom or not args.type:
                raise ValueError("--rom and --type required")
            if args.action == "verify":
                if not args.source:
                    raise ValueError("--source required")
                result = verify(args.rom, args.source, args.type)
            else:
                result = candidates(args.rom, args.type)
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}))
        sys.exit(1)
