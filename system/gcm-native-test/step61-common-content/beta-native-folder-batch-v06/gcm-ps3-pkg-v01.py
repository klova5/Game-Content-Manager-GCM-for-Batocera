"""GCM 5.0: PS3 retail package (.pkg) reader and unpacker for PS3 updates.

Reads what RPCS3's own package installer reads (rpcs3/Crypto/unpkg.cpp): the header, the metadata (content type,
install folder), the entry table and names, and the files, decrypted with the PS3 retail package key in AES-128-CTR.
It checks the package's own SHA-1 footer before unpacking. Like RPCS3 it marks which files replace an existing one
(entry flag 0x80000000); a file without it is kept when the game folder already has it.

Not supported (refused with a message): debug packages, PSP/Vita packages, and SDAT entries (type 9), which RPCS3
decrypts a second time on install.
"""
import hashlib
import os
import struct
from pathlib import Path, PurePosixPath

from Cryptodome.Cipher import AES

# rpcs3/Crypto/key_vault.h PKG_AES_KEY
KEY = bytes.fromhex("2e7b71d7c9c9a14ea3221f188828b8f8")
OVERWRITE = 0x80000000
PSP = 0x10000000
KNOWN = 0xFF | PSP | OVERWRITE
FILE_TYPES = {1, 2, 3, 5, 6, 0x0E, 0x10, 0x11, 0x13, 0x14, 0x15, 0x16, 0x18, 0x19}
DIR_TYPES = {4, 0x12}
SDAT = 9
MAX_ENTRIES = 100000
CHUNK = 4 * 1024 * 1024


def identity(st):
    return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]


def is_package(path):
    """Quick check: a regular file starting with the PS3/PSP package magic."""
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"\x7fPKG"
    except OSError:
        return False


class Package:
    def __init__(self, path):
        self.path = Path(path)
        if self.path.is_symlink() or not self.path.is_file():
            raise ValueError("Regular PS3 package file required")
        self.stream = self.path.open("rb")
        self.stat = identity(os.fstat(self.stream.fileno()))
        head = self.stream.read(0xC0)
        if len(head) < 0xC0 or head[:4] != b"\x7fPKG":
            raise ValueError("Not a PS3 package")
        release, platform = struct.unpack_from(">HH", head, 4)
        if platform != 1:
            raise ValueError("Not a PS3 package (PSP/Vita)")
        if release != 0x8000:
            raise ValueError("Only PS3 retail packages are supported")
        self.meta_offset, self.meta_count, _meta_size, self.count = struct.unpack_from(">IIII", head, 8)
        self.total_size, self.data_offset, self.data_size = struct.unpack_from(">QQQ", head, 0x18)
        self.content_id = head[0x30:0x54].split(b"\0")[0].decode("ascii", "replace")
        self.counter = int.from_bytes(head[0x70:0x80], "big")
        if self.total_size != self.stat[2] or self.data_offset + self.data_size > self.total_size:
            raise ValueError("PS3 package size disagrees with its header (incomplete download?)")
        if not 1 <= self.count <= MAX_ENTRIES or self.count * 32 > self.data_size:
            raise ValueError("PS3 package entry table outside supported bounds")
        self.content_type, self.install_dir = self._metadata()
        self.entries = self._entries()

    def close(self):
        self.stream.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _metadata(self):
        ctype = install = None
        if self.meta_offset and self.meta_count <= 64:
            self.stream.seek(self.meta_offset)
            block = self.stream.read(0x2000)
            pos = 0
            for _ in range(self.meta_count):
                if pos + 8 > len(block):
                    break
                mid, ln = struct.unpack_from(">II", block, pos)
                data = block[pos + 8:pos + 8 + ln]
                if mid == 2 and ln >= 4:
                    ctype = struct.unpack_from(">I", data)[0]
                elif mid == 0xA and ln > 8:
                    install = data[8:].split(b"\0")[0].decode("ascii", "replace")
                pos += 8 + ln
        return ctype, install

    def _cipher(self, offset):
        if offset < 0 or offset > self.data_size:
            raise ValueError("PS3 package range outside its data")
        cipher = AES.new(KEY, AES.MODE_CTR, nonce=b"", initial_value=(self.counter + offset // 16) % (1 << 128))
        if offset % 16:
            cipher.decrypt(bytes(offset % 16))
        self.stream.seek(self.data_offset + offset)
        return cipher

    def _read(self, offset, size):
        if size < 0 or offset + size > self.data_size:
            raise ValueError("PS3 package entry outside its data")
        cipher = self._cipher(offset)
        data = self.stream.read(size)
        if len(data) != size:
            raise ValueError("PS3 package truncated")
        return cipher.decrypt(data)

    def _entries(self):
        table = self._read(0, self.count * 32)
        entries, seen = [], set()
        for n in range(self.count):
            name_off, name_size, off, size, flags, pad = struct.unpack_from(">IIQQII", table, n * 32)
            kind = flags & 0xFF
            if pad or flags & ~KNOWN:
                raise ValueError("Unknown PS3 package entry flags")
            if flags & PSP:
                raise ValueError("PSP entries in a PS3 package are not supported")
            if not 1 <= name_size <= 1024:
                raise ValueError("Invalid PS3 package entry name")
            name = self._read(name_off, name_size).split(b"\0")[0].decode("utf-8")
            parts = name.split("/")
            if (not name or "\\" in name or ":" in name or PurePosixPath(name).is_absolute()
                    or any(p in ("", ".", "..") for p in parts) or any(ord(c) < 32 or ord(c) == 127 for c in name)
                    or name.casefold() in seen):
                raise ValueError("Unsafe or duplicate PS3 package entry path: " + name[:80])
            seen.add(name.casefold())
            if kind == SDAT:
                raise ValueError("This package contains SDAT files, which GCM cannot install yet; "
                                 "install it with RPCS3 (File > Install Packages)")
            if kind in DIR_TYPES:
                entries.append({"path": name, "kind": "directory"})
            elif kind in FILE_TYPES:
                if off + size > self.data_size:
                    raise ValueError("PS3 package file outside its data: " + name[:80])
                entries.append({"path": name, "kind": "file", "offset": off, "size": size,
                                "overwrite": bool(flags & OVERWRITE), "type": kind})
            else:
                raise ValueError("Unsupported PS3 package entry type 0x%X" % kind)
        return entries

    def file_bytes(self, name, limit=4 * 1024 * 1024):
        found = [e for e in self.entries if e["kind"] == "file" and e["path"] == name]
        if len(found) != 1 or found[0]["size"] > limit:
            return None
        return self._read(found[0]["offset"], found[0]["size"])

    def verify(self, progress=None):
        """The package's own SHA-1 footer over everything before it. Returns the whole file's SHA-256."""
        size = self.stat[2]
        if size < 32:
            raise ValueError("PS3 package too small")
        sha1, whole = hashlib.sha1(), hashlib.sha256()
        self.stream.seek(0)
        remaining, done = size - 32, 0
        while remaining:
            block = self.stream.read(min(CHUNK, remaining))
            if not block:
                raise ValueError("PS3 package truncated")
            sha1.update(block)
            whole.update(block)
            remaining -= len(block)
            done += len(block)
            if progress:
                progress("CHECKING PACKAGE", done, size)
        footer = self.stream.read(32)
        whole.update(footer)
        if len(footer) != 32 or sha1.digest() != footer[:20]:
            raise ValueError("PS3 package checksum mismatch (damaged or incomplete download)")
        if identity(self.path.stat()) != self.stat:
            raise ValueError("PS3 package changed while it was checked")
        return whole.hexdigest()

    def extract(self, dest, progress=None):
        """Unpack every entry under dest (which must not exist). Returns {path: overwrite flag} for files."""
        dest = Path(dest)
        dest.mkdir(mode=0o700)
        total = sum(e["size"] for e in self.entries if e["kind"] == "file")
        done, flags = 0, {}
        for e in self.entries:
            target = dest / e["path"]
            if e["kind"] == "directory":
                target.mkdir(mode=0o755, parents=True, exist_ok=True)
                continue
            target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            cipher = self._cipher(e["offset"])
            remaining = e["size"]
            with target.open("xb") as out:
                while remaining:
                    block = self.stream.read(min(CHUNK, remaining))
                    if not block:
                        raise ValueError("PS3 package truncated")
                    out.write(cipher.decrypt(block))
                    remaining -= len(block)
                    done += len(block)
                    if progress:
                        progress("UNPACKING PACKAGE", done, total)
                out.flush()
                os.fsync(out.fileno())
            os.chmod(target, 0o644)
            flags[e["path"]] = e["overwrite"]
        if identity(self.path.stat()) != self.stat:
            raise ValueError("PS3 package changed while it was unpacked")
        return flags


def update_info(path, sfo_parse):
    """What the update page needs: content ID, title ID, install folder and PARAM.SFO fields."""
    with Package(path) as pkg:
        raw = pkg.file_bytes("PARAM.SFO")
        if raw is None:
            raise ValueError("PS3 package has no PARAM.SFO")
        fields = sfo_parse(raw)
        return {"content_id": pkg.content_id, "title_id": pkg.content_id[7:16], "install_dir": pkg.install_dir,
                "content_type": pkg.content_type, "fields": fields, "stat_identity": pkg.stat,
                "entries": len(pkg.entries), "param_sfo_sha256": hashlib.sha256(raw).hexdigest()}
