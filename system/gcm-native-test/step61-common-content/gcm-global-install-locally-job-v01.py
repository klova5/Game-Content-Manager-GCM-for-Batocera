"""Stable shared action route; immutable implementation pinned."""
import hashlib
from pathlib import Path
import runpy
path=Path(__file__).resolve().parent / 'gcm-global-install-locally-job-v02.py'
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='3489fbcb0796ac315d6d3d70dc68423bdb3a09060f137606355f6f4b78918cc6':
    raise ValueError("Shared action implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
