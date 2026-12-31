
"""Cache shared candidate metadata with current-file and proof-state validation."""
import hashlib
import importlib.util
import json
import os
import sqlite3
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {'/userdata/system/add-ons/game-content-manager/gamecontentctl-measured-v01.py': 'fbf07e345c44bb401cac31bbb9491e972ce5419bda3c4ece2c1db33fb29df3d6', '/userdata/system/add-ons/game-content-manager/gcm-native-v32-measured-v01.py': 'c3af8732022a329c6399d9e791459e1382f2abc1f5668c92746669762ed8c2ff', '/userdata/system/add-ons/game-content-manager/gcm-native-v33-measured-v01.py': '94b4597a5529fa5e153263ab7be2e906ef06db0a97c1dcddd16806b581ac2051', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-cnmt-parser.py': 'cf0b35eb3ffb219b881b6e298fec817aac5d1b3ba06314f12590fe4cadfd7b15', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-config-preview.py': '48387f6f5157aaf22f9763813006fce44dbad8828da6c7c78c4351f851fc41a3', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-dlc-inventory-model.py': '914ac9ee5e12b5ea0103af1a160dfee92f6b1727d58f24e92added5720f4e78b', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-dlc-toggle.py': 'ed1c3a66fcc885144fca20541e5b660eebf49dd751b42d02c860253a7c032a9c', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-install-provider-v02.py': '7b40c2b547c626dfe08a5c04c130118915127872875c705a71f9a60354991f28', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-install-provider-v03.py': '641df59a6d25d590be3c9456a71519347e88110c8f00823671cf1a7c59e32407', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-managed-copy-v02.py': 'ab5e1ac407f303ac4e2d5dffe82c9af7d5b79113ceba8a8c1ac36d67b5e0edf0', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-nand-verify-v02.py': '359289de9b15656dee8e8724c01b8d01b5e4d33468192cf3b8dd95430c9db212', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-nand-verify.py': 'ca9c932ef63da0537967bc9af67de9f46b9a6b202bb92b82f3ea1477cd01d0df', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-native-protocol.py': 'a2d71559c17f516187184d9891c4c63829a7e93a7ab462c214ad8085a39bd054', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-native-query-v02.py': '18cd33f2ad875b756e67e0391ffaded9ae7bbde2f2c927050ac89489aefc51d8', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-nsp-identity.py': 'a3c2bc10e9e4468d822c177ce1e29eeee8977a14e66e74e20e23fc108d743e46', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-package-verify-v02.py': 'e01cba90eb55d6ecc1427168e144bb2bdc6e9b95dc3d4e7cfb4b910af2d23748', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-package-verify-v03.py': '637cdf9de9a6b66663ce6a706148c7d977f5f364c0310897cc63510989c2cf7d', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-package-verify.py': 'fd5c2d4eaa5d4b377164f175dc3360ec55ca17751db93479edc0362c379cdc7f', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-publish-managed-update.py': '3016f67f2b8c1568a418fd424ab2314096935c9780262b0dda0ff8e41402936f', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-coverage-v02.py': '42e4f5d252093a97a3bd658318591bbf8e6666439a655b31ef3c0c8cd1b35c22', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-coverage-v03.py': '0f4123a7005feaf14ad1c6bc638e074c24038424f637ccb2c8d7d8507f99eeb7', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-effective-selection-v02.py': 'c69272852f6ecf84a7bf0cdc9f40a60082eb5980d1917544c85a9c5496440b5d', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-inventory-snapshot-v03.py': '53d626ebefdccf3886cdd840b29bf58d3e036459300b4f5f41a82a8fdc57c707', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-registration-transaction-v03.py': '93ccbe859b7e64579dbd4494e35df6b4b9a6b0e2bef5c811d9df328fdf2f1044', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-select-v03.py': 'da133381d714e00cca63b3fe3d02d8d8a8010813471ba1c95bac3d179e267d3a', '/userdata/system/gcm-native-test/step59-citron-backend-v01/citron-update-selection-plan.py': '13acbd30301f0c48dc1c8b9de5958d55087e739981017f53a508fe7afa07f86b', '/userdata/system/gcm-native-test/step60-shared-switch/citron-configuration-transaction-measured-v01.py': 'ff96424fffac01ed98e5784a5fba3aa0a697da056e435d827f2e92f3e82167be', '/userdata/system/gcm-native-test/step60-shared-switch/citron-content-catalog.py': 'f41b1790b2c3a7ca81bee55d9726a0ac0a47c8c89b983b6dcc2a67122fbc3888', '/userdata/system/gcm-native-test/step60-shared-switch/citron-content-install-job-measured-v01-space-v01.py': '995a15f8fe0811aaacd0df3f9edd1155d665f2d667997502d14e338d22ef260f', '/userdata/system/gcm-native-test/step60-shared-switch/citron-content-plan.py': '969947f8fbd844bc07728d4a235a9e7bb30bc7592fd6681eb47054cc3de185ff', '/userdata/system/gcm-native-test/step60-shared-switch/citron-content-publication.py': '050a81ef6be7f7e779c0ab70e4eb13ea445b5bb34431fc724eced506306935e0', '/userdata/system/gcm-native-test/step60-shared-switch/citron-content-registration.py': 'c018c3b617a606fd98ca4e2c6202843beedc400e2b774534871e188a87a4e9b1', '/userdata/system/gcm-native-test/step60-shared-switch/citron-global-inventory-measured-v01.py': 'e091bda3ecf5d80358b7d81b0a16153a4671a37b4cccc821b7ebf0f9d3ca23f1', '/userdata/system/gcm-native-test/step60-shared-switch/citron-install-provider-v02-measured-v01-space-v01.py': '98a630d1d0c0b8de09dce05456d222daf8e64c117b842f4e7c0244a356d93e0d', '/userdata/system/gcm-native-test/step60-shared-switch/citron-install-provider-v03-measured-v01-space-v01.py': 'babad1d9afbd77d3b5e779fc44dcf248ba10c5590ebc75d32025d9309c424369', '/userdata/system/gcm-native-test/step60-shared-switch/citron-install-worker-provider-measured-v01-space-v01.py': 'f969688a32a265033d5876517d0ce16bed97ea39f046f0da55da651f6abba135', '/userdata/system/gcm-native-test/step60-shared-switch/citron-installed-integrity.py': '6979031864ef10c501016236e20b5546c68faccd10c27a67f9b8ddfe96771d2d', '/userdata/system/gcm-native-test/step60-shared-switch/citron-installed-rows-measured-v01.py': '30dde7d6a6ab581940611f2977757d8afac8a18c3e00a4bcfb2e93a03e23ae44', '/userdata/system/gcm-native-test/step60-shared-switch/citron-registration-plan.py': 'e0e22248eb3d8289158a91996b19cd45f1dd7206bc45d6b0cca76ce069fa7965', '/userdata/system/gcm-native-test/step60-shared-switch/citron-update-resolution.py': '397a7693210fde8d1dbe2e3e6f1dff77b953ebff63c4c518841e05ce0a9721c2', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-base-identity-measured-v01.py': '6e57796ac7955c5dc9b31e32c7f940dfd40c47a9ce4c0853f2167a21dbd613de', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-content-engine-measured-v01.py': 'de263058275ea5f9c9e31fe5c4a9be2a9cd8a83c22b237b013fd1e9b3b0f69df', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-index-candidates-measured-v01.py': '534c4c70aff84fc6fc24d98617c323e8b6d9631769ca40a2237cab1b6c45964d', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-managed-copy-measured-v01-space-v01.py': 'b03051254ecf402b48b16c15a548cd865268430286e61b4cbbf2723f91c121d6', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-verification-batch-measured-v01.py': 'a75872cc6ee4986d57fd3978da3a7209afadbc7db10a94842515e5e8498c119c', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-verification-store.py': '07b5e7d7481627f4b4b93ac92a6944cb9bba826cc315f6849dea47b49dcf8195', '/userdata/system/gcm-native-test/step60-shared-switch/gcm-switch-verified-candidates-measured-v01.py': 'b82def9668f15b06a6aa5a9867eb8844d3eb2fbaa7dc9397ae9df59537e4c40f', '/userdata/system/gcm-native-test/v34-development/gcm-native-v34-measured-v01.py': 'a271669e29799e8b8816983dfef1d41b4e705d7bbd8ed19ac2301eec34589fca', '/userdata/system/gcm-native-test/v34-development/gcm-native-v35-measured-v01.py': '7d63b62932c6449e316d1c6caf9538c9914169b0f783ea36465e27c7b95f7c65', '/userdata/system/gcm-native-test/v34-development/gcm-v34-full-scan-measured-v01.py': '61bc39e8708e6a85c328ce8f2c0049fe647f1c751cc07f49976175afc3de44a8', '/userdata/system/gcm-native-test/v34-development/gcm-v34-update-import-measured-v01-space-v01.py': 'ca60a3dc69fb30b5ab7002fd0e7bc04293234771c71bbee68f0128d7d35b298c', '/userdata/system/gcm-native-test/v34-development/gcm-v34-update-migrate.py': 'e653b16a3d8318b8c09a2f93ddf84a8aca882f29f3ed7bd35f7562a6fcc26468', '/userdata/system/gcm-native-test/v34-development/gcm-v35-auto-preview-measured-v01.py': '39f1a368e0ecbb5696f5d5eaad6859f29ce474406855d4e5a4bd94e7a99f9795', '/userdata/system/gcm-native-test/v34-development/gcm-v35-background-measured-v01.py': '9b5fa595036f6dc2eef3065a738d645dd1d4f4336b0273800c1231e2c31cb1b9', '/userdata/system/gcm-native-test/v34-development/gcm-v35-guarded-preview-measured-v01.py': '27cc7e5f5e248ddba89a8f96b8a8aafef416c22f4ef665a372200b47e9c3f979', '/userdata/system/gcm-native-test/v34-development/gcm-v35-internal-integrity-measured-v01.py': '5815ff8c65271ada574829146f39ec64593c29d8a7047e5285afa3e567ee4f05', '/userdata/system/gcm-native-test/v34-development/v35-native-development/gcm-v35-backend-measured-v01.py': '8ce2bbce6d585cce8d29cc7a4907a070ac93e69b49110c826bcb0b3b7afed268', '/userdata/system/gcm-native-test/v34-development/v35-native-development/gcm-v35-nsp-identity-measured-v01.py': 'd480e9ac718ab634ef1335f208f0cc885038229d7f702540ec62eedb8cf8f666', '/userdata/system/gcm-native-test/v34-development/v35-native-development/gcm-v35-verified-install-measured-v01-space-v01.py': '5c4dafd5826105920f17f0b5a90b0aefdbee66157ea934f18c25f26b47e0ae0a', '/userdata/system/gcm-native-test/v34-development/v35-native-development/gcm-v35-verified-inventory-measured-v01.py': '0b6cb244e3fb6841eb5a04e6facd1ccbcf8600a64448f3305a81e0d36bb450c0'}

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
        "v35-native-development/gcm-v35-backend-measured-v01.py")
    backend = load(path,
        "8ce2bbce6d585cce8d29cc7a4907a070ac93e69b49110c826bcb0b3b7afed268")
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

    shared = load(ROOT / "gcm-switch-verified-candidates-measured-v01.py",
        "b82def9668f15b06a6aa5a9867eb8844d3eb2fbaa7dc9397ae9df59537e4c40f")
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
