"""GCM's files pin each other's checksums (a file refuses to load a dependency whose checksum differs). After
changing a file, tools/repin.py updates the pins. This finds pins left behind: a checksum in a file under
system/ that some earlier version of a file under system/ had, but no file has now. Needs git history."""
import hashlib, re, subprocess, sys
from pathlib import Path

repo = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], capture_output=True, check=True).stdout
try:
    commits = git("rev-list", "--max-count=60", "HEAD").decode().split()
except (subprocess.CalledProcessError, FileNotFoundError):
    print("SKIP pin check: no git history"); sys.exit(0)
now = {}
for p in (repo / "system").rglob("*"):
    if p.is_file() and not p.is_symlink():
        now[p] = p.read_bytes()
current = {hashlib.sha256(b).hexdigest() for b in now.values()}
seen, earlier = set(), {}
for c in commits:
    for line in git("ls-tree", "-r", c, "--", "system").decode().splitlines():
        meta, path = line.split("\t", 1)
        obj = meta.split()[2]
        if obj not in seen:
            seen.add(obj)
            earlier.setdefault(hashlib.sha256(git("cat-file", "blob", obj)).hexdigest(), path)
stale = []
for p, data in now.items():
    if p.suffix not in (".py", ".sh", ".json") and "/services/" not in str(p):
        continue
    for h in set(re.findall(rb"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", data)):
        h = h.decode()
        if h not in current and h in earlier:
            stale.append("%s pins an old %s" % (p.relative_to(repo), earlier[h]))
for s in sorted(stale)[:20]:
    print("FAIL " + s)
print("ALL PINS CURRENT" if not stale else "FAILED: %d stale pins (run tools/repin.py)" % len(stale))
sys.exit(1 if stale else 0)
