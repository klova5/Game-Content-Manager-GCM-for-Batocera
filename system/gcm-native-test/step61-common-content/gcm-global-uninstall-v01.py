"""Stable shared action route; immutable implementation pinned."""
import hashlib
from pathlib import Path
import runpy
path=Path(__file__).resolve().parent / 'gcm-global-uninstall-v03.py'
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='d2b840ffeb02d0ed013494b672513a6e715adb70c82dfe9e98aa94b37de70c96':
    raise ValueError("Shared action implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
