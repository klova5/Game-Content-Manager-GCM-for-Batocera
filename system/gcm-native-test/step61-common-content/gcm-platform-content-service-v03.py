"""Shared content services; capabilities are specific to each operation."""
import hashlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {
    "gcm-platform-content-engine-v08.py":
        "c7d9439aa9a35a2768636ae753c7c0fdce967927fff9696a7baf0224bbde0fa3",
    "gcm-platform-candidate-inventory-v03.py":
        "3569a4cb9ef8ba1289c120ee4ee9f33b601ca9e9fd930689b96fc33ec7fd6f2c",
    "gcm-platform-installed-evidence-v02.py":
        "6b95f72db99e7e976bc3d9e8eb26eb07ec4236b12884139f8560355b5183a085",
    "gcm-game-content-verification.py":
        "db155aeeac255734f3a41e23c138adb621c19db789865cc7f3455cb508448811",
    "gcm-platform-managed-copy.py":
        "e5632bedd77963ae50ffb050fcf2e398d935faa834322ba212a43020148d3f57",
    "gcm-platform-verification-batch-v02.py":
        "dfe8168fd573979765db6a43feec4ae439aa8632a47b250ca1e59043c6da041f",
}

def load(name):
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
    return load("gcm-platform-content-engine-v08.py").discover(systems)

def inspect(path, system):
    return load("gcm-platform-content-engine-v08.py").inspect(path, system)

def verify_content(path, system):
    return load("gcm-platform-content-engine-v08.py").verify_content(path, system)

def check_container(path, system):
    return load("gcm-platform-content-engine-v08.py").check_container(path, system)

def verify_game_content(base, source, system):
    if system != "ps4":
        raise ValueError("Game-bound payload adapter unavailable for this scope")
    return load("gcm-game-content-verification.py").verify(base, source, system)

def candidates(base, sources, system, content_type,
               installed_root=None, allow_unrelated=False):
    return load("gcm-platform-candidate-inventory-v03.py").query(
        base, sources, system, content_type,
        installed_root=installed_root, allow_unrelated=allow_unrelated)

def verify_installed(base, source, installed, system, content_type,
                     allow_unrelated=False):
    return load("gcm-platform-installed-evidence-v02.py").verify(
        base, source, installed, system, content_type,
        allow_unrelated=allow_unrelated)

def preview_copy(base, source, system, content_type):
    return load("gcm-platform-managed-copy.py").preview(
        base, source, system, content_type)

def copy_package(base, source, system, content_type):
    return load("gcm-platform-managed-copy.py").copy(
        base, source, system, content_type)

def batch_component():
    load("gcm-platform-verification-batch-v02.py")
    return ROOT / "gcm-platform-verification-batch-v02.py"
