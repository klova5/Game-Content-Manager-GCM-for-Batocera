"""Common candidates with separately assessed PS3 installed-file evidence."""
import hashlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {
    "gcm-platform-candidate-inventory.py":
        "67c37598eca05ceb583cd2168a609213246d8e6d75ef4b3c0bf3862935c7aac6",
    "gcm-ps3-content-relationship.py":
        "7999256722375325b4ed5cd049e33fa540dc1cc7fa7ca5e5d103a8037a6ebe84",
    "gcm-platform-installed-evidence.py":
        "db4b6e3af5badadd43bc2eec07dcfe578876d30a3fde613249101249b210d92a",
}

def load(name):
    path = ROOT / name
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != PINS[name]:
        raise ValueError("Inventory dependency changed: " + name)
    spec = importlib.util.spec_from_file_location(name.replace(".", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def query(base, sources, system, content_type,
          installed_root=None, allow_unrelated=False):
    if type(allow_unrelated) is not bool:
        raise ValueError("Explicit unrelated-file policy required")
    if system == "ps4":
        if installed_root is not None:
            raise ValueError("PS4 installed-evidence adapter unavailable")
        return load("gcm-platform-candidate-inventory.py").query(
            base, sources, system, content_type)
    if system != "ps3" or content_type != "update":
        raise ValueError("Inventory adapter unavailable for this scope")

    relationship = load("gcm-ps3-content-relationship.py")
    service = load("gcm-platform-installed-evidence.py")
    rows, problems, seen, matches = [], [], set(), []
    application_id = None
    for raw in sources:
        try:
            source = Path(raw)
            if source.is_symlink():
                raise ValueError("Symlink candidate rejected")
            source = source.resolve(strict=True)
            if str(source) in seen:
                continue
            seen.add(str(source))
            matched = relationship.match(base, source)
            if matched["content_type"] != content_type:
                continue
            if application_id not in (None, matched["application_id"]):
                raise ValueError("Conflicting game identity")
            application_id = matched["application_id"]
            row = {
                "path": str(source),
                "token": str(source).encode("utf-8").hex(),
                "application_id": application_id,
                "content_type": content_type,
                "section": "DETECTED",
                "verification_state": "UNVERIFIED",
                "installed_status": "NOT_ASSESSED",
                "installed_version": None,
                "installed_evidence": None,
                "in_game_availability": "UNVERIFIED",
                "installation_authorized": False,
            }
            if installed_root is not None:
                try:
                    proof = service.verify(
                        base, source, installed_root, system, content_type,
                        allow_unrelated=allow_unrelated)
                except (OSError, ValueError) as exc:
                    row["installed_status"] = "UNRESOLVED"
                    row["installed_error"] = str(exc)[:240]
                else:
                    row["installed_status"] = proof["status"]
                    row["installed_version"] = proof["installed_version"]
                    row["installed_evidence"] = proof
            rows.append(row)
            matches.append((source, matched))
        except (OSError, ValueError) as exc:
            problems.append({"path": str(raw), "error": str(exc)[:240]})

    for source, matched in matches:
        if relationship.match(base, source) != matched:
            raise ValueError("Candidate relationship changed during inventory")
    return {
        "system": system,
        "application_id": application_id,
        "content_type": content_type,
        "query_scope": "SUPPLIED_DISCOVERY_PATHS",
        "complete_storage_inventory": False,
        "rows": sorted(rows, key=lambda row: row["path"]),
        "problems": problems,
    }
