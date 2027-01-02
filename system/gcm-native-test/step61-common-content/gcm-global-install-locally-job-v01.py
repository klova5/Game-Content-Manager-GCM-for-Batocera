"""Stable shared action route; immutable implementation pinned."""
import hashlib
from pathlib import Path
import runpy
path=Path(__file__).resolve().parent / 'gcm-global-install-locally-job-v02.py'
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='f6926b1f87645e77a33bd9faa2aaf89c6c3639851a2def5d7c58d56dc2fc042d':
    raise ValueError("Shared action implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
