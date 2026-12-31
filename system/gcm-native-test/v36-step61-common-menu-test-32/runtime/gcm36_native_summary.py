import hashlib
from pathlib import Path
import runpy

bridge = Path("/userdata/system/gcm-native-test/step61-common-content/gcm-platform-native-bridge.py")
if bridge.is_symlink() or hashlib.sha256(bridge.read_bytes()).hexdigest() != "efdded9c6887d84d2aa585794fa0e23999f9c3b4b98a226b30c9066a2325404f":
    raise ValueError("Common native bridge changed")
runpy.run_path(str(bridge), run_name="__main__")
