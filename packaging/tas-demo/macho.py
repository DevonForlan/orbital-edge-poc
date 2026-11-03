"""Minimal Mach-O inspector (standard library only) used by the package build, its verification and the tests.

It answers, without a Mac: which CPU architecture(s) does this file contain, does each slice carry a code signature
load command (``LC_CODE_SIGNATURE``; on Apple Silicon every executed Mach-O must be signed, at least ad hoc), and what
minimum macOS version does it declare. It never executes anything.
"""

from __future__ import annotations

import struct
from pathlib import Path

CPU_TYPES = {0x0100000C: "arm64", 0x01000007: "x86_64", 0x0000000C: "arm", 0x00000007: "i386"}
LC_CODE_SIGNATURE = 0x1D
LC_VERSION_MIN_MACOSX = 0x24
LC_BUILD_VERSION = 0x32
PLATFORM_MACOS = 1


def _xyz(v: int) -> str:
    return f"{v >> 16}.{(v >> 8) & 0xFF}.{v & 0xFF}"


def _thin(data: bytes, off: int) -> dict | None:
    magic = struct.unpack_from("<I", data, off)[0]
    if magic == 0xFEEDFACF:           # 64-bit little endian (the only thin layout modern macOS binaries use)
        cputype, _sub, _ftype, ncmds, _size, _flags, _res = struct.unpack_from("<iiIIIII", data, off + 4)
        p = off + 32
    elif magic == 0xFEEDFACE:         # 32-bit little endian
        cputype, _sub, _ftype, ncmds, _size, _flags = struct.unpack_from("<iiIIII", data, off + 4)
        p = off + 28
    else:
        return None
    signed, minos = False, None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, p)
        if cmd == LC_CODE_SIGNATURE:
            signed = True
        elif cmd == LC_VERSION_MIN_MACOSX:
            minos = _xyz(struct.unpack_from("<I", data, p + 8)[0])
        elif cmd == LC_BUILD_VERSION:
            platform, minos_raw = struct.unpack_from("<II", data, p + 8)
            if platform == PLATFORM_MACOS:
                minos = _xyz(minos_raw)
        p += size
    return {"arch": CPU_TYPES.get(cputype & 0xFFFFFFFF, hex(cputype & 0xFFFFFFFF)), "signed": signed, "minos": minos}


def inspect(path: Path) -> list[dict] | None:
    """Return one dict per architecture slice, or None when the file is not a Mach-O binary."""
    try:
        with open(path, "rb") as f:
            head = f.read(8)
            if len(head) < 8:
                return None
            magic = struct.unpack(">I", head[:4])[0]
            if magic in (0xCAFEBABE, 0xCAFEBABF):       # universal ("fat") binary; Java class files share 0xCAFEBABE
                n = struct.unpack(">I", head[4:8])[0]
                if n == 0 or n > 8:
                    return None
                f.seek(0)
                data = f.read()
                slices = []
                for i in range(n):
                    entry = 8 + i * (32 if magic == 0xCAFEBABF else 20)
                    if magic == 0xCAFEBABF:
                        _ct, _cs, offset, _size, _al = struct.unpack_from(">iiQQI", data, entry)
                    else:
                        _ct, _cs, offset, _size, _al = struct.unpack_from(">iiIII", data, entry)
                    s = _thin(data, offset)
                    if s is None:
                        return None
                    slices.append(s)
                return slices
            if struct.unpack("<I", head[:4])[0] in (0xFEEDFACF, 0xFEEDFACE):
                f.seek(0)
                s = _thin(f.read(), 0)
                return [s] if s else None
    except (OSError, struct.error):
        return None
    return None


def survey(root: Path) -> dict:
    """Inspect every Mach-O file below ``root``: {relative path: [slices]} plus summary sets."""
    found: dict[str, list[dict]] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink():
            r = inspect(p)
            if r:
                found[p.relative_to(root).as_posix()] = r
    archs = sorted({s["arch"] for v in found.values() for s in v})
    unsigned = sorted(k for k, v in found.items() for s in v if s["arch"] == "arm64" and not s["signed"])
    minos = sorted({s["minos"] for v in found.values() for s in v if s["minos"]})
    return {"files": found, "archs": archs, "unsigned_arm64": unsigned, "minos": minos}
