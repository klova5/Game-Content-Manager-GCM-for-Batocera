"""Shared scanner route with reported per-file identification problems."""
import hashlib
from pathlib import Path
import runpy
path=Path('/userdata/system/gcm-native-test/v34-development/v35-native-development/gcm-v35-full-scan-with-problems-v01.py')
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='2e596d2b098e28c4b4e79cae2e842fa73ecb71bee33de054117a8d34ec8a25b2':
    raise ValueError("Scanner implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
