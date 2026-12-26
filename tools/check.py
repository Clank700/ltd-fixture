#!/usr/bin/env python3
"""Build the challenge objects and compare their function bytes to the targets."""

from __future__ import annotations

import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TARGET = ROOT / "target"
BUILD = ROOT / "build"
UNITS = ("bits", "buffer", "math")
FLAGS = (
    "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m3", "-mthumb",
    "-std=c11", "-O2", "-ffreestanding", "-fno-builtin", "-fno-pic",
    "-fno-pie", "-fno-stack-protector", "-fno-unwind-tables",
    "-fno-asynchronous-unwind-tables", "-ffunction-sections", "-fdata-sections",
    "-fno-ident", "-g0", "-c",
)


def functions(path: Path) -> dict[str, bytes]:
    data = path.read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
        raise ValueError(f"{path}: expected little-endian ELF32")
    header = struct.unpack_from("<HHIIIIIHHHHHH", data, 16)
    shoff, shentsize, shnum, shstrndx = header[5], header[10], header[11], header[12]
    sections = [struct.unpack_from("<IIIIIIIIII", data, shoff + i * shentsize) for i in range(shnum)]
    for section in sections:
        if section[1] in (4, 9) and section[7] < shnum:  # SHT_RELA / SHT_REL
            target_section = sections[section[7]]
            if target_section[1] == 1 and target_section[2] & 0x4:  # allocated code/data
                raise ValueError(f"{path}: relocation-bearing section needs relocation-aware matching")
    shstr = sections[shstrndx]
    section_names = data[shstr[4]:shstr[4] + shstr[5]]

    def cstring(blob: bytes, offset: int) -> str:
        end = blob.find(b"\0", offset)
        if end < 0:
            raise ValueError("unterminated ELF string")
        return blob[offset:end].decode("ascii")

    out: dict[str, bytes] = {}
    for section in sections:
        if section[1] != 2:  # SHT_SYMTAB
            continue
        strings = sections[section[6]]
        strtab = data[strings[4]:strings[4] + strings[5]]
        entsize = section[9] or 16
        for offset in range(section[4], section[4] + section[5], entsize):
            name, value, size, info, _other, index = struct.unpack_from("<IIIBBH", data, offset)
            if info & 0x0F != 2 or index == 0 or size == 0:  # STT_FUNC
                continue
            symbol = cstring(strtab, name)
            code_section = sections[index]
            sec_name = cstring(section_names, code_section[0])
            if not sec_name.startswith(".text"):
                continue
            value &= ~1  # Thumb function symbols may carry the ISA bit.
            start = code_section[4] + value
            out[symbol] = data[start:start + size]
    return out


def similarity(actual: bytes, expected: bytes) -> int:
    if actual == expected:
        return 100
    width = max(len(actual), len(expected))
    if width == 0:
        return 100
    same = sum(a == b for a, b in zip(actual, expected))
    return min(99, (same * 100) // width)


def main() -> int:
    BUILD.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.setdefault("ZIG_GLOBAL_CACHE_DIR", str(BUILD / "zig-cache"))
    version = subprocess.run(
        [sys.executable, "-m", "ziglang", "version"], cwd=ROOT,
        check=True, capture_output=True, text=True, env=env,
    ).stdout.strip()
    if version != "0.16.0":
        raise SystemExit(f"expected ziglang 0.16.0, found {version}")

    reports = []
    fingerprints: dict[str, dict[str, str]] = {}
    total = matched = 0
    for unit in UNITS:
        object_path = BUILD / f"{unit}.o"
        target_path = TARGET / f"{unit}.o"
        command = [sys.executable, "-m", "ziglang", "cc", *FLAGS,
                   str(SRC / f"{unit}.c"), "-o", str(object_path)]
        subprocess.run(command, cwd=ROOT, check=True, env=env)
        actuals = functions(object_path)
        expected = functions(target_path)
        if not expected:
            raise ValueError(f"{target_path}: no function symbols found")
        rows = []
        unit_name = f"src/{unit}.o"
        fingerprints[unit_name] = {}
        for name in sorted(expected):
            target_bytes = expected[name]
            actual_bytes = actuals.get(name, b"")
            percent = similarity(actual_bytes, target_bytes)
            rows.append({"name": name, "size": str(len(target_bytes)), "fuzzy_match_percent": percent})
            fingerprints[unit_name][name] = hashlib.sha256(target_bytes).hexdigest()[:32]
            total += 1
            matched += percent == 100
            print(f"{unit_name:12} {name:16} {len(target_bytes):4} B  {percent:3}%")
        reports.append({"name": unit_name, "functions": rows})

    (BUILD / "report.json").write_text(
        json.dumps({"version": 2, "units": reports}, indent=2) + "\n", encoding="utf-8"
    )
    (BUILD / "fingerprints.json").write_text(
        json.dumps(fingerprints, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"Matched {matched}/{total} functions; compiler ziglang {version}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"check failed: {error}", file=sys.stderr)
        raise SystemExit(1)
