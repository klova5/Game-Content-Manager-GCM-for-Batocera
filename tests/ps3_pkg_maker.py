"""Test helper: PS3 retail packages laid out as Sony's are (used by test_ps3_pkg and test_manual_scan)."""
import hashlib, os, struct
from pathlib import Path
from Cryptodome.Cipher import AES
KEY = bytes.fromhex("2e7b71d7c9c9a14ea3221f188828b8f8")
TITLE = "BLUS30377"

def sfo(fields):
    keys, vals, table = b"", b"", b""
    for k, v in fields.items():
        raw = v.encode() + b"\0"; cap = (len(raw) + 3) & ~3
        table += struct.pack("<HHIII", len(keys), 0x0204, len(raw), cap, len(vals))
        keys += k.encode() + b"\0"; vals += raw.ljust(cap, b"\0")
    keys = keys.ljust((len(keys) + 3) & ~3, b"\0")
    kt = 20 + len(table)
    return struct.pack("<4sIIII", b"\0PSF", 0x101, kt, kt + len(keys), len(fields)) + table + keys + vals

def make_pkg(path, version, files, dirs=("USRDIR",), overwrite=True, extra_types=None, content=None):
    """A PS3 retail package as Sony's are laid out (header, metadata, encrypted entry table, names, files, footer)."""
    entries = [(d, 4, b"") for d in dirs] + [(n, (extra_types or {}).get(n, 3), d) for n, d in files.items()]
    count = len(entries); names_off = count * 32; blob = b""; name_pos = []
    for n, _, _ in entries:
        name_pos.append(names_off + len(blob)); blob += n.encode().ljust((len(n) + 15) & ~15, b"\0")
    data_pos, body = [], b""
    base = names_off + len(blob)
    for _, _, d in entries:
        data_pos.append(base + len(body)); body += d + bytes((-len(d)) % 16)
    table = b""
    for i, (n, t, d) in enumerate(entries):
        flags = t | (0x80000000 if (overwrite if not isinstance(overwrite, dict) else overwrite.get(n, True)) else 0)
        table += struct.pack(">IIQQII", name_pos[i], len(n), data_pos[i] if t != 4 else 0, len(d), flags, 0)
    plain = table + blob + body
    riv = os.urandom(16)
    enc = AES.new(KEY, AES.MODE_CTR, nonce=b"", initial_value=int.from_bytes(riv, "big")).encrypt(plain)
    cid = (content or "UP0002-%s_00-MW2PATCH%s000000" % (TITLE, version.replace(".", ""))).encode().ljust(0x30, b"\0")
    meta = struct.pack(">II", 2, 4) + struct.pack(">I", 4) + struct.pack(">II", 0xA, 8 + 9) + bytes(8) + TITLE.encode()
    meta_off = 0xC0; data_off = (meta_off + len(meta) + 15) & ~15
    total = data_off + len(enc) + 32
    head = bytearray(0xC0)
    struct.pack_into(">4sHHIIII", head, 0, b"\x7fPKG", 0x8000, 1, meta_off, 2, len(meta), count)
    struct.pack_into(">QQQ", head, 0x18, total, data_off, len(enc))
    head[0x30:0x60] = cid; head[0x70:0x80] = riv
    raw = bytes(head) + meta + bytes(data_off - meta_off - len(meta)) + enc
    raw += hashlib.sha1(raw).digest() + bytes(12)
    Path(path).write_bytes(raw)

