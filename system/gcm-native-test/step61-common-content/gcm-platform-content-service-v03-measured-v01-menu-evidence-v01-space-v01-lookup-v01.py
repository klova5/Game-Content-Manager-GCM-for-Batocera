"""Shared content services; capabilities are specific to each operation."""
import hashlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {
    "gcm-platform-content-engine-v08-measured-v01.py":
        "2eadc37b338667719b482efd0d125838c0c5bb9a93f071b081ba2adc27df93bc",
    "gcm-platform-candidate-inventory-v03-measured-v01-menu-evidence-v01.py":
        "1476a79ece2ee8288c739e65beafaa130a5435827394712cf724971c017338d9",
    "gcm-platform-installed-evidence-v02-measured-v01-menu-evidence-v01.py":
        "5f0496ce1074f28958a9e72809a42f697289f474b1f98f80090738249bbfabf3",
    "gcm-game-content-verification-measured-v01.py":
        "73d5a8fc5e7648dc474134ddb5521552d8f044c69b47df8826905b85a447c48b",
    "gcm-platform-managed-copy-measured-v01-space-v01.py":
        "97f75fb8715aa8a62bdfb9946893acf0ba3e819532775395e7d71ae9eed1efed",
    "gcm-platform-verification-batch-v02-measured-v01.py":
        "f28e1dff62c219096b02c8bd672d0457fcefef0925d848798b9e654bca7d9d10",
}

_GCM_DECLARED_CODE_NAMES = {'gcm-platform-managed-copy-measured-v01.py': 'gcm-platform-managed-copy-measured-v01-space-v01.py'}

def load(name):
    name = _GCM_DECLARED_CODE_NAMES.get(name, name)
    path = ROOT / name
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != PINS[name]:
        raise ValueError("Shared service dependency changed: " + name)
    spec = importlib.util.spec_from_file_location(name.replace(".", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def capabilities():
    return {
        "schema": "GCM_PLATFORM_SERVICE_CAPABILITIES_V1",
        "discovery": ["ps3", "ps4", "xbox360", "wiiu", "3ds", "psvita", "wii"],
        "payload_verification": {
            "ps4": "SUPPORTED_FORMAT_SUBSET",
            "wii": "SUPPORTED_WAD_SUBSET",
            "3ds": "COMPLETE_UNENCRYPTED_CIA_SYNTHETIC_TESTED",
        },
        "game_bound_payload_verification": ["ps4"],
        "background_payload_verification": ["ps4"],
        "source_bound_installed_update_files": ["ps3", "ps4"],
        "managed_package_copy": ["ps4"],
        "native_installation": [],
        "activation": [],
        "in_game_availability_assessment": [],
        "complete_storage_inventory": False,
    }

def check_dependencies():
    for name in PINS:
        load(name)
    return {"status": "PASS", "capabilities": capabilities()}

def discover(systems=None):
    return load("gcm-platform-content-engine-v08-measured-v01.py").discover(systems)

def inspect(path, system):
    return load("gcm-platform-content-engine-v08-measured-v01.py").inspect(path, system)

def verify_content(path, system):
    return load("gcm-platform-content-engine-v08-measured-v01.py").verify_content(path, system)

def check_container(path, system):
    return load("gcm-platform-content-engine-v08-measured-v01.py").check_container(path, system)

def verify_game_content(base, source, system):
    if system != "ps4":
        raise ValueError("Game-bound payload adapter unavailable for this scope")
    return load("gcm-game-content-verification-measured-v01.py").verify(base, source, system)

def candidates(base, sources, system, content_type,
               installed_root=None, allow_unrelated=False):
    return load("gcm-platform-candidate-inventory-v03-measured-v01-menu-evidence-v01.py").query(
        base, sources, system, content_type,
        installed_root=installed_root, allow_unrelated=allow_unrelated)

def verify_installed(base, source, installed, system, content_type,
                     allow_unrelated=False):
    return load("gcm-platform-installed-evidence-v02-measured-v01-menu-evidence-v01.py").verify(
        base, source, installed, system, content_type,
        allow_unrelated=allow_unrelated)

def preview_copy(base, source, system, content_type):
    return load("gcm-platform-managed-copy-measured-v01-space-v01.py").preview(
        base, source, system, content_type)

def copy_package(base, source, system, content_type):
    return load("gcm-platform-managed-copy-measured-v01-space-v01.py").copy(
        base, source, system, content_type)

def batch_component():
    load("gcm-platform-verification-batch-v02-measured-v01.py")
    return ROOT / "gcm-platform-verification-batch-v02-measured-v01.py"
