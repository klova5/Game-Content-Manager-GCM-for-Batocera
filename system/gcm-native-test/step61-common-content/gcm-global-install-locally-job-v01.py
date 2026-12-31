"""Stable shared action route; immutable implementation pinned."""
import hashlib
from pathlib import Path
import runpy
path=Path(__file__).resolve().parent / 'gcm-global-install-locally-job-v02.py'
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='752362591687901c84fd68d8417caf73575d64a3af2c5631ee353a2dfcbe2bd5':
    raise ValueError("Shared action implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
