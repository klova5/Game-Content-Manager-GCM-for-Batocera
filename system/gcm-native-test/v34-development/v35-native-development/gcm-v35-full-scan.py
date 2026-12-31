"""Shared scanner route with reported per-file identification problems."""
import hashlib
from pathlib import Path
import runpy
path=Path('/userdata/system/gcm-native-test/v34-development/v35-native-development/gcm-v35-full-scan-with-problems-v01.py')
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='8959bdd953f6c9b4b7e7e7260605640535ff9dc009e4a9eef75e7aeca33b9f0c':
    raise ValueError("Scanner implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
