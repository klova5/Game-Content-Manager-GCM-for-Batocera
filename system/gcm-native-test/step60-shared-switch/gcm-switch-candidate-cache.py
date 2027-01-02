
"""Cache shared candidate metadata with current-file and proof-state validation."""
import hashlib
import importlib.util
import json
import os
import sqlite3
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {'/userdata/system/add-ons/game-content-manager/gamecontentctl.py': 'e3e086de9a3220c012ce92adafdad03cd0885a7142c464491b1645e08b05408b', '/userdata/system/add-ons/game-content-manager/gcm-native-v32.py': 'f6a573a8af3e412f41c3319c1b83288f62b6ff570cfc6d924ae5b22b35a83a2f', '/userdata/system/add-ons/game-content-manager/gcm-native-v33.py': 'ed990e1dbaf710965f02fa555ef530661d34d4a566b444b83c4765cf1ee059cc', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-cnmt-parser.py': 'cf0b35eb3ffb219b881b6e298fec817aac5d1b3ba06314f12590fe4cadfd7b15', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-config-preview.py': '48387f6f5157aaf22f9763813006fce44dbad8828da6c7c78c4351f851fc41a3', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-dlc-inventory-model.py': '914ac9ee5e12b5ea0103af1a160dfee92f6b1727d58f24e92added5720f4e78b', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-dlc-toggle.py': 'ed1c3a66fcc885144fca20541e5b660eebf49dd751b42d02c860253a7c032a9c', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-install-provider-v02.py': '7b40c2b547c626dfe08a5c04c130118915127872875c705a71f9a60354991f28', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-install-provider-v03.py': '8677455da8d581bb984df68adb8ca5684c4d0ef0dfe813b8ff91c069c30c78bd', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-managed-copy-v02.py': 'ab5e1ac407f303ac4e2d5dffe82c9af7d5b79113ceba8a8c1ac36d67b5e0edf0', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-nand-verify-v02.py': '359289de9b15656dee8e8724c01b8d01b5e4d33468192cf3b8dd95430c9db212', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-nand-verify.py': 'ca9c932ef63da0537967bc9af67de9f46b9a6b202bb92b82f3ea1477cd01d0df', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-native-protocol.py': 'a2d71559c17f516187184d9891c4c63829a7e93a7ab462c214ad8085a39bd054', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-native-query-v02.py': '18cd33f2ad875b756e67e0391ffaded9ae7bbde2f2c927050ac89489aefc51d8', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-nsp-identity.py': 'a3c2bc10e9e4468d822c177ce1e29eeee8977a14e66e74e20e23fc108d743e46', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-package-verify-v02.py': 'e01cba90eb55d6ecc1427168e144bb2bdc6e9b95dc3d4e7cfb4b910af2d23748', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-package-verify-v03.py': 'bb55e6eb0aa1d02e73e9191ca4df3c75b0eadabd8e2f5c228578d22d4586c886', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-package-verify.py': 'fd5c2d4eaa5d4b377164f175dc3360ec55ca17751db93479edc0362c379cdc7f', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-publish-managed-update.py': '3016f67f2b8c1568a418fd424ab2314096935c9780262b0dda0ff8e41402936f', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-coverage-v02.py': '42e4f5d252093a97a3bd658318591bbf8e6666439a655b31ef3c0c8cd1b35c22', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-coverage-v03.py': '0f4123a7005feaf14ad1c6bc638e074c24038424f637ccb2c8d7d8507f99eeb7', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-effective-selection-v02.py': 'c69272852f6ecf84a7bf0cdc9f40a60082eb5980d1917544c85a9c5496440b5d', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-inventory-snapshot-v03.py': '53d626ebefdccf3886cdd840b29bf58d3e036459300b4f5f41a82a8fdc57c707', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-registration-transaction-v03.py': '93ccbe859b7e64579dbd4494e35df6b4b9a6b0e2bef5c811d9df328fdf2f1044', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-select-v03.py': 'da133381d714e00cca63b3fe3d02d8d8a8010813471ba1c95bac3d179e267d3a', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-selection-plan.py': '13acbd30301f0c48dc1c8b9de5958d55087e739981017f53a508fe7afa07f86b', '/userdata/system/gcm-native-test/step60-shared-switch/citron-configuration-transaction.py': 'b21c4a74e5535be44eafe4e5916a2e20cbf7e1785fa9e6283cb83b4203e8353d', '/userdata/system/gcm-native-test/step60-shared-switch/citron-content-catalog.py': '40621a8c6e1b678ca02ec92a4d6f56f01438be939b9ec856b14ee6bb9a424243', '/userdata/system/gcm-native-test/step60-shared-switch/citron-content-install-job.py': '2dc1d632ead1bc8ae346f104a917d460930c6a66977d06bfe370001e6453aef6', '/userdata/system/gcm-native-test/step60-shared-switch/citron-content-plan.py': '969947f8fbd844bc07728d4a235a9e7bb30bc7592fd6681eb47054cc3de185ff', '/userdata/system/gcm-native-test/step60-shared-switch/citron-content-publication.py': '050a81ef6be7f7e779c0ab70e4eb13ea445b5bb34431fc724eced506306935e0', '/userdata/system/gcm-native-test/step60-shared-switch/citron-content-registration.py': 'c018c3b617a606fd98ca4e2c6202843beedc400e2b774534871e188a87a4e9b1', '/userdata/system/gcm-native-test/step60-shared-switch/citron-global-inventory.py': 'dc08a0b8a338238e586d639f6325775db86ff39994e68a39108811b11d610647', '/userdata/system/gcm-native-test/step60-shared-switch/citron-install-provider-v02.py': '568ad6d6e2c9a46a39c63e678f3679c6f2c018bb96e8d1df190a17d79e16a75a', '/userdata/system/gcm-native-test/step60-shared-switch/citron-install-provider-v03.py': '994970556d73a15d381b370d911471d9a4c0ab025ec94c1d4ca6820d06940cc5', '/userdata/system/gcm-native-test/step60-shared-switch/citron-install-worker-provider.py': '600ef00e510866ff54574b25e542101ea87c827a6e672efd7b133e2821e64368', '/userdata/system/gcm-native-test/step60-shared-switch/citron-installed-integrity.py': '9bce6713108b056917daf4bd25af8f69658736a2069e0bafd1afa9cd0a82ce9d', '/userdata/system/gcm-native-test/step60-shared-switch/citron-installed-rows.py': 'f976f50021160806a8d052c9e70849942c994eeb535c2beb50ba834b6dd91335', '/userdata/system/gcm-native-test/step60-shared-switch/citron-registration-plan.py': 'e0e22248eb3d8289158a91996b19cd45f1dd7206bc45d6b0cca76ce069fa7965', '/userdata/system/gcm-native-test/step60-shared-switch/citron-update-resolution.py': '397a7693210fde8d1dbe2e3e6f1dff77b953ebff63c4c518841e05ce0a9721c2', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-base-identity.py': 'f77f1adce84c0e97ce92294f9c32bb76a2e61625a1455b9604134e6b1849757d', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-content-engine.py': 'abd82c4e7bc532b603fc9dd5eb8c1a3d1dc26c92026b6f2ff4d361e08ae6395e', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-index-candidates.py': 'fcf202bade6b55d31b27eb90cb44f31c968f487fe8e3d4e625e23358aff65b2f', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-managed-copy.py': '172d102df5b984f01f093e578263a2deb5cea5286d9cd1135baeb88f5fa07f06', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-verification-batch.py': '7a2a10def05f51cb73a3cb46cd640308d3c0cff028793fda6d54cffbcb5c7c49', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-verification-store.py': 'd06f4668656f99c820aff01f5a1e4a4fb2b32a6a7261571fccd659dc0f73e177', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-verified-candidates.py': 'e482d7c65b9670b5a2997fd0229ad4243bca19dcebd04efc057b032bc6b7ae70', '/userdata/system/gcm-native-test/v34-development/gcm-native-v34.py': '81a5d5e1766132a06eda8d5a2b90521d47213db41f0b84408f4ce1fd6cbea1ad', '/userdata/system/gcm-native-test/v34-development/gcm-native-v35.py': 'c7849802eda48ead003c8f2db60d2461a678ce36bf45d51e2e2673c387a7ef47', '/userdata/system/gcm-native-test/v34-development/gcm-v34-full-scan.py': '4bc842b121751e78b169b400a54b148371ba18e1b6c482b75dc69beb77e289db', '/userdata/system/gcm-native-test/v34-development/gcm-v34-update-import.py': 'd7b064e8809ad352cd2785c7134973e9db1c7fbf6ed74167c7a86a163ed56009', '/userdata/system/gcm-native-test/v34-development/gcm-v34-update-migrate.py': 'e653b16a3d8318b8c09a2f93ddf84a8aca882f29f3ed7bd35f7562a6fcc26468', '/userdata/system/gcm-native-test/v34-development/gcm-v35-auto-preview.py': '2f372c00799df5ce3531d237e3e634e86b0590860ff9b8b1c190cd1617e525d5', '/userdata/system/gcm-native-test/v34-development/gcm-v35-background.py': '7a9efbec42b6a9aa341b071f1ca64580c41d714c9b55849a84633a6ebd75e2b1', '/userdata/system/gcm-native-test/v34-development/gcm-v35-guarded-preview.py': '0fac479891f22558364124033250f6ec4dc77262339eb0c94a4ffaf3dad4df52', '/userdata/system/gcm-native-test/v34-development/gcm-v35-internal-integrity.py': 'dd85cbb625fec9f95c0f8ad6d68f8a87359bc5044177a488e77ad5379b612cf5', '/userdata/system/gcm-native-test/v34-development/v35-native-development/gcm-v35-backend.py': '7f1ce0ac49c07a081f03c45b1dd06088a67e540cc7ef92818223907d4e65ec71', '/userdata/system/gcm-native-test/v34-development/v35-native-development/gcm-v35-nsp-identity.py': '6da1ec6323b28980add834e4abc1a7f21fc9baf19770f44c2568674be96bf7cc', '/userdata/system/gcm-native-test/v34-development/v35-native-development/gcm-v35-verified-install.py': '19e01da73ec4cb15e08aa4f38fa855314822f2fb32ed0148cd23c435c46f1c3a', '/userdata/system/gcm-native-test/v34-development/v35-native-development/gcm-v35-verified-inventory.py': '8f3801ae213efbc9e5eda20a7a0ee85613e6b81aced9b6f56b5074d2f59fe1ca'}

def load(path, expected):
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Candidate cache dependency changed: " + path.name)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def identity(path):
    path = Path(path)
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    return [os.path.realpath(path), st.st_dev, st.st_ino, st.st_size,
            st.st_mtime_ns, st.st_ctime_ns]

def fingerprint(rom):
    for name, expected in PINS.items():
        path = Path(name)
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Shared code changed: " + path.name)
    path = Path(
        "/userdata/system/gcm-native-test/v34-development/"
        "v35-native-development/gcm-v35-backend.py")
    backend = load(path,
        "7f1ce0ac49c07a081f03c45b1dd06088a67e540cc7ef92818223907d4e65ec71")
    database = Path(backend.DB_PATH).resolve(strict=True)
    backend.db = lambda: sqlite3.connect(
        database.as_uri() + "?mode=ro", uri=True)
    indexed = backend.list_packages(system="switch")
    indexed.sort(key=lambda item: item["path"])
    files = {
        item["path"]: identity(item["path"])
        for item in indexed if Path(item["path"]).suffix.lower() == ".nsp"
    }
    proof_store = ROOT / "state/verified-content.json"
    if proof_store.is_symlink():
        raise ValueError("Unsafe shared proof store")
    proof_digest = (
        hashlib.sha256(proof_store.read_bytes()).hexdigest()
        if proof_store.exists() else None)
    value = {
        "boot": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "rom": identity(rom),
        "database": str(database),
        "indexed": indexed,
        "files": files,
        "proof_store": proof_digest,
        "cache_code": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

def candidates(rom, content_type):
    if content_type not in ("update", "dlc"):
        raise ValueError("Unsupported content type")
    rom = str(Path(rom).resolve(strict=True))
    folder = ROOT / "state/candidate-query-cache"
    if folder.is_symlink() or folder.parent.is_symlink():
        raise ValueError("Unsafe candidate cache directory")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = hashlib.sha256((rom + "\0" + content_type).encode()).hexdigest()
    path = folder / (key + ".json")
    if path.is_symlink():
        raise ValueError("Unsafe candidate cache file")
    before = fingerprint(rom)
    try:
        saved = json.loads(path.read_text())
    except (FileNotFoundError, ValueError, UnicodeError):
        saved = None
    if (isinstance(saved, dict)
        and saved.get("schema") == "GCM_SHARED_CANDIDATE_CACHE_V1"
        and saved.get("fingerprint") == before
        and saved.get("rom") == rom
        and saved.get("content_type") == content_type
        and isinstance(saved.get("result"), dict)):
        if fingerprint(rom) != before:
            raise ValueError("Candidate inputs changed during cache validation")
        return saved["result"]

    shared = load(ROOT / "gcm-switch-verified-candidates.py",
        "e482d7c65b9670b5a2997fd0229ad4243bca19dcebd04efc057b032bc6b7ae70")
    result = shared.candidates(rom, content_type)
    if fingerprint(rom) != before:
        raise ValueError("Candidate inputs changed during discovery")
    saved = {
        "schema": "GCM_SHARED_CANDIDATE_CACHE_V1",
        "fingerprint": before, "rom": rom,
        "content_type": content_type, "result": result,
    }
    fd, temporary = tempfile.mkstemp(prefix=".candidates-", dir=folder)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(saved, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return result
