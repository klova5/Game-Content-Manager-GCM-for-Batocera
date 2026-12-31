"""Stable shared action route; immutable implementation pinned."""
import hashlib
from pathlib import Path
import runpy
path=Path(__file__).resolve().parent / 'gcm-global-uninstall-job-v03.py'
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='c6b038504332f677487ddfad4a31782e5c1c622da4033c027de40431188b7bc5':
    raise ValueError("Shared action implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
