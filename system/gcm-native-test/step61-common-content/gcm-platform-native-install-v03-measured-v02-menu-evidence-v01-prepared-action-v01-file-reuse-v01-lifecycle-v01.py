"""Native PS4 update installation start/status bridge."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PINS = {
    "gcm-platform-dlc-install-job-v02-measured-v02-menu-evidence-v01-prepared-action-v01-file-reuse-v01-lifecycle-v01.py":
        "a33009a95c1ff0a637c8a200ad4498fbf00a96db0e41b583d8c04f9ed44fbef9",
    "gcm-ps4-base-identity.py":
        "f379faaf240e203a41ff7b53c5c6b41139f7427fbc978b774e131d8d90566438",
    "gcm-platform-native-copy-measured-v01.py":
        "402bc795efe5c83f8b34af22368dd466e975337bac6b34ad46fd86b47ffc42a0",
    "gcm-platform-install-job-v03-measured-v01-menu-evidence-v01.py":
        "a9e616360c893517d1f2e3770f52e8e554da81786ed94970944b02579b29889c",
    "gcm-ps4-install-command-measured-v01-menu-evidence-v01.py":
        "2204da471c5e588a8dc6c9949723933279d52a871cb51828b12c7ac60071d11a",
}

def load(name):
    path = ROOT / name
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != PINS[name]:
        raise ValueError("Native installation dependency changed: " + name)
    spec = importlib.util.spec_from_file_location(name.replace(".", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module



def command(action, rom, emulator, kind, token):
    if emulator != "shadps4" or kind not in ("update", "dlc"):
        raise ValueError("Native installation unavailable for this scope")
    if action not in ("start", "status"):
        raise ValueError("Unsupported installation action")
    name = (
        "gcm-platform-install-job-v03-measured-v01-menu-evidence-v01.py" if kind == "update"
        else "gcm-platform-dlc-install-job-v02-measured-v02-menu-evidence-v01-prepared-action-v01-file-reuse-v01-lifecycle-v01.py"
    )
    job = load(name)
    job.validate_token(token)
    if action == "start":
        job.checked_preflight(rom, token)
    return [
        sys.executable, "-B", str(ROOT / name),
        action, "--rom", str(rom), "--token", token, "--type", kind,
    ]

def run(action, rom, emulator, kind, token):
    result = subprocess.run(
        command(action, rom, emulator, kind, token),
        capture_output=True, text=True, timeout=45)
    lines = [
        line for line in result.stdout.splitlines()
        if line.startswith(("INSTALL\t", "STATUS\t", "ERROR\t"))
    ]
    errors = [line for line in lines if line.startswith("ERROR\t")]
    if result.returncode or errors:
        raise ValueError(
            errors[-1].split("\t", 1)[1] if errors else
            "Installation job command failed")
    if not any(line.startswith("INSTALL\tSTATUS\t") for line in lines):
        raise ValueError("Installation job status missing")
    return "\n".join(lines)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("start", "status"))
    parser.add_argument("--rom", required=True)
    parser.add_argument("--emulator", required=True)
    parser.add_argument("--type", required=True)
    parser.add_argument("--token", required=True)
    args = parser.parse_args()
    print(run(args.action, args.rom, args.emulator, args.type, args.token))
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("ERROR\t" + str(exc).replace("\n", " ").replace("\t", " ")[:1200])
        sys.exit(1)
