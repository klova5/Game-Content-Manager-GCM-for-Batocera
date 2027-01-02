#!/usr/bin/env python3
import hashlib
import importlib.util
from pathlib import Path

path = Path("/userdata/system/gcm-native-test/step60-shared-switch/citron-installed-integrity.py")
expected = "9bce6713108b056917daf4bd25af8f69658736a2069e0bafd1afa9cd0a82ce9d"
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
    raise SystemExit("Global installed-inventory validator changed")
spec = importlib.util.spec_from_file_location("global_inventory_validation", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
snapshot = module.validate()
print("PASS: Global verified inventory valid; records:", len(snapshot["records"]))
