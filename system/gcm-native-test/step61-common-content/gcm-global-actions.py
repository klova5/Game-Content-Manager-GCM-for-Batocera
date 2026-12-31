"""Stable shared GCM route; declared dependency names pinned."""
import hashlib
from pathlib import Path
import runpy
path=Path(__file__).resolve().parent / 'gcm-global-content-action-job-unified-v01-prepared-action-v01-file-reuse-v01-item-progress-v01-switch-routes-v01-lifecycle-v01-space-v01-lookup-v01.py'
if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!='b6f918064aa081448c088d5982bb4ccaf9819698deb489f8f48ebb24c7fff017':
    raise ValueError("Shared GCM implementation changed")
if __name__=="__main__":runpy.run_path(str(path),run_name="__main__")
