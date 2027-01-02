"""Stable shared action route; immutable implementation pinned."""
import hashlib
from pathlib import Path
import runpy
path=Path(__file__).resolve().parent / 'gcm-global-uninstall-v03.py'
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='0541b090a3ad4d9312f675fe205a55a9eb5340275f980f7ae9e3b3421d81797e':
    raise ValueError("Shared action implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
