"""Stable shared action route; immutable implementation pinned."""
import hashlib
from pathlib import Path
import runpy
path=Path(__file__).resolve().parent / 'gcm-global-uninstall-v03.py'
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='346ce9d7c716e420929f1e33fc8bdbc5d5b9c7b23d6e1a4ee0285791d61b43c1':
    raise ValueError("Shared action implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
