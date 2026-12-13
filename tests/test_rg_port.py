"""tools/rg_port.py on made-up exes, and epic/ against itself.

The made-up exes are laid out from a real rando_give_core.h: every function the helper checks is placed at its RVA,
with its calls and RIP-relative operands pointing where that header says. One layout is the header's own (it must
come back identical); in the other, code and data moved as a relink moves them, with decoys and look-alike
neighbours planted (it must find every RVA and write a header that passes its own checks). epic/rando_give_core.h is
always used; RatchetRA's own header too when a checkout is found (RATCHETRA_DIR).
"""

from __future__ import annotations

import random
import re
import struct
import sys
from pathlib import Path

import pytest

from lua_harness import ratchetra_dir

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import rg_port as P  # noqa: E402

EPIC_HEADER = ROOT / "epic" / "rando_give_core.h"
EPIC_DLL = ROOT / "epic" / "rando_give.dll"
RATCHETRA = ratchetra_dir()
STEAM_HEADER = RATCHETRA / "SOURCE" / "DLL" / "rando_give_core.h" if RATCHETRA else None

TEXT_VA, TEXT_SIZE = 0x1000, 0x1E00000
DATA_VA, DATA_SIZE = 0x5000000, 0x2000000

HEADERS = [pytest.param(EPIC_HEADER, id="epic")]
if STEAM_HEADER and STEAM_HEADER.is_file():
    HEADERS.append(pytest.param(STEAM_HEADER, id="steam"))


def make_pe(text: bytes) -> bytes:
    """a PE with one code section (the given bytes) and one data section with no file bytes"""
    e, opt_size, headers = 0x80, 0xF0, 0x400
    out = bytearray(headers)
    out[0:2] = b"MZ"
    struct.pack_into("<I", out, 0x3C, e)
    out[e:e + 4] = b"PE\0\0"
    struct.pack_into("<HHI", out, e + 4, 0x8664, 2, 0x12345678)
    struct.pack_into("<H", out, e + 20, opt_size)
    struct.pack_into("<HQ", out, e + 24, 0x20B, 0)
    struct.pack_into("<Q", out, e + 24 + 24, 0x140000000)
    sec = e + 24 + opt_size
    out[sec:sec + 8] = b".text\0\0\0"
    struct.pack_into("<IIII", out, sec + 8, len(text), TEXT_VA, len(text), headers)
    struct.pack_into("<I", out, sec + 36, 0x60000020)
    sec += 40
    out[sec:sec + 8] = b".data\0\0\0"
    struct.pack_into("<IIII", out, sec + 8, DATA_SIZE, DATA_VA, 0, 0)
    struct.pack_into("<I", out, sec + 36, 0xC0000040)
    # a version resource, as the game's has
    ver = b"\xbd\x04\xef\xfe" + struct.pack("<IIIII", 0x10000, (3 << 16) | 630, (1 << 16) | 0, 0, 0)
    return bytes(out) + text + ver


def layout(rvas, arrays, checks, moved, seed) -> bytearray:
    """the code section with every checked function at its (moved) RVA, its references pointing at the moved
    targets; unknown calls moved too. moved(rva) -> new rva."""
    rng = random.Random(seed)
    text = bytearray(rng.randbytes(TEXT_SIZE))
    by_array: dict = {}
    for a, k, imm, t in P.references(arrays, checks, rvas):
        by_array.setdefault(a, {})[k] = (imm, t)
    # longest first, so a function's 16-byte prefix check lands on the same bytes
    for rname, aname in sorted({(rn, an) for _, rn, an in checks}, key=lambda x: -len(arrays[x[1]])):
        b = bytearray(arrays[aname])
        steam, here = rvas[rname], moved(rvas[rname])
        for k, (imm, t) in by_array.get(aname, {}).items():
            struct.pack_into("<i", b, k, moved(rvas[t]) - (here + k + 4 + imm))
        for k in P.guessed_windows(arrays[aname]):
            if k not in by_array.get(aname, {}):
                d = struct.unpack_from("<i", b, k)[0]
                target = steam + k + 4 + d
                struct.pack_into("<i", b, k, (moved(target) - (here + k + 4)) if 0 <= target < DATA_VA + DATA_SIZE
                                 else d)
        at = here - TEXT_VA
        text[at:at + len(b)] = b
    return text


def moved(rva: int) -> int:
    """a relink: low code +0x2350, high code +0x3A10, data +0x8340"""
    if rva >= DATA_VA:
        return rva + 0x8340
    return rva + (0x2350 if rva < 0x1000000 else 0x3A10)


@pytest.fixture(scope="module", params=HEADERS)
def header(request):
    source = request.param.read_text(encoding="utf-8")
    rvas, arrays, checks = P.parse_header(source)
    return source, rvas, arrays, checks


def test_header_parses(header):
    _, rvas, arrays, checks = header
    assert len(rvas) == 41 and len(checks) == 31
    assert arrays["EXPECTED_MS2_STATE"] == arrays["EXPECTED_MS2_STATE_WALK"][:16]
    # every RVA a check names fits the made-up layout
    assert all(TEXT_VA <= rvas[r] < TEXT_VA + TEXT_SIZE - 0x200 for _, r, _ in checks)


def test_own_layout_is_identical(header):
    _, rvas, arrays, checks = header
    pe = P.PE(make_pe(bytes(layout(rvas, arrays, checks, lambda r: r, 1))))
    assert pe.version() == "3.630.1.0"
    r = P.port(pe, rvas, arrays, checks)
    assert r["identical"], [k for k, v in r["exact"].items() if not v]


def test_moved_layout_is_found_and_patched(header):
    source, rvas, arrays, checks = header
    text = layout(rvas, arrays, checks, moved, 2)
    rng = random.Random(3)
    for aname in ("EXPECTED_SEND", "EXPECTED_MS_FIND", "EXPECTED_RESOLVE_HANDLE", "EXPECTED_FIRE_OUTPUT",
                  "EXPECTED_MS2_LOOKUP", "EXPECTED_GET_PLAYERS"):
        for _ in range(3):  # decoys of the short prologues, above every placed function
            at = rng.randrange(0x1C80000, TEXT_SIZE - 64)
            text[at:at + len(arrays[aname])] = arrays[aname]
    # look-alike neighbours, as the Epic exe has: a copy of a handler that reaches every address the same way but
    # one (another message, as RemoveFromInventory would send; a vanity handler that calls another function)
    refs = P.references(arrays, checks, rvas)
    for aname, rname, odd, gap in (("EXPECTED_HANDLER", "ADD_TO_INVENTORY_HANDLER", "ADD_TO_INVENTORY_MSG", 0x280),
                                   ("EXPECTED_VANITY_GIVE_HANDLER", "VANITY_GIVE_HANDLER", "VANITY_GIVE_BUNDLE", 0x250)):
        real = moved(rvas[rname])
        sib = real + gap
        b = bytearray(text[real - TEXT_VA:real - TEXT_VA + len(arrays[aname])])
        for a, k, imm, t in refs:
            if a == aname:
                target = moved(rvas[t]) + (0x2D8 if t == odd else 0)
                struct.pack_into("<i", b, k, target - (sib + k + 4 + imm))
        text[sib - TEXT_VA:sib - TEXT_VA + len(b)] = b
    pe = P.PE(make_pe(bytes(text)))

    r = P.port(pe, rvas, arrays, checks)
    assert not r["identical"]
    assert not r["problems"], r["problems"]
    wrong = {n: (hex(e["here"] or 0), hex(moved(rvas[n]))) for n, e in r["rvas"].items() if e["here"] != moved(rvas[n])}
    assert not wrong
    for a in ("EXPECTED_SEND", "EXPECTED_FIRE_OUTPUT"):
        assert r["found"][a]["count"] > 1
    for a in ("EXPECTED_HANDLER", "EXPECTED_VANITY_GIVE_HANDLER"):
        assert r["found"][a]["count"] == 2 and a in r["chosen"]

    # the patched header passes the helper's own byte checks on that exe, and only numbers changed
    patched = P.patched_header(source, pe, r, arrays, checks, rvas)
    rvas2, arrays2, checks2 = P.parse_header(patched)
    assert checks2 == checks
    r2 = P.port(pe, rvas2, arrays2, checks2)
    assert r2["identical"], [k for k, v in r2["exact"].items() if not v]
    assert all(rvas2[n] == moved(rvas[n]) for n in rvas)
    assert numbers_out(patched) == numbers_out(source)


def test_unrelated_exe_is_refused(header):
    _, rvas, arrays, checks = header
    r = P.port(P.PE(make_pe(random.Random(4).randbytes(TEXT_SIZE))), rvas, arrays, checks)
    assert not r["identical"] and r["problems"]


def test_signature_counting():
    pe = P.PE(make_pe(b"\x90" * 64 + bytes.fromhex("488D0D11223344E8556677884863750000") + b"\x90" * 64))
    assert len(P.count_signature(pe, "48 8D 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 48 63 75")) == 1
    assert len(P.count_signature(pe, "48 8D 0D ?? ?? ?? ?? E8 ?? ?? ?? ?? 48 63 76")) == 0


def numbers_out(text: str) -> str:
    return re.sub(r"0x[0-9A-Fa-f]+u?", "N", re.sub(r"\s+", "", text))


def long_tables(header: Path) -> dict:
    """the header's expected-byte tables longer than 16 bytes: clang keeps those as data in the DLL (the 16-byte
    ones become compares of immediate values in the code)"""
    _, arrays, _ = P.parse_header(header.read_text(encoding="utf-8"))
    return {k: v for k, v in arrays.items() if k.startswith("EXPECTED_") and len(v) > 16}


def test_epic_dll_holds_the_epic_header_tables():
    """every long byte table of epic/rando_give_core.h is in epic/rando_give.dll, so the DLL was built from it"""
    dll = EPIC_DLL.read_bytes()
    tables = long_tables(EPIC_HEADER)
    assert len(tables) == 12
    assert [k for k, v in tables.items() if v not in dll] == []


@pytest.mark.skipif(STEAM_HEADER is None, reason="set RATCHETRA_DIR to a RatchetRA checkout")
def test_epic_dll_holds_no_steam_only_table():
    dll = EPIC_DLL.read_bytes()
    epic, steam = long_tables(EPIC_HEADER), long_tables(STEAM_HEADER)
    changed = [k for k in steam if steam[k] != epic[k]]
    assert len(changed) == 11
    assert [k for k in changed if steam[k] in dll] == []


@pytest.mark.skipif(STEAM_HEADER is None, reason="set RATCHETRA_DIR to a RatchetRA checkout")
def test_epic_header_is_ratchetras_with_other_numbers():
    steam = STEAM_HEADER.read_text(encoding="utf-8")
    epic = EPIC_HEADER.read_text(encoding="utf-8")
    assert numbers_out(epic) == numbers_out(steam)
    assert P.parse_header(epic)[2] == P.parse_header(steam)[2]
