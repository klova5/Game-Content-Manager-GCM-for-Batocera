"""Stable shared action route; immutable implementation pinned."""
import hashlib
from pathlib import Path
import runpy
path=Path(__file__).resolve().parent / 'gcm-global-uninstall-job-v03.py'
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='18ec9a81a1ecb3fa05198ee0cff7aa280e42d2f6c529f4874faf36139d3a567d':
    raise ValueError("Shared action implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
