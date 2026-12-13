"""hero_health.py (DeathLink's kill) against a stand-in for the game's memory."""

from __future__ import annotations

import importlib.util
import struct

from lua_harness import ROOT
from test_vendor_text import FakeMemory

spec = importlib.util.spec_from_file_location("hero_health", ROOT / "worlds" / "rac_rift_apart" / "hero_health.py")
hh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hh)

AT = 0x6000_0000


def hero(top: float, now: float) -> FakeMemory:
    mem = FakeMemory({AT: bytearray(248)})
    mem.write(AT + 0x80, struct.pack("<f", top))
    mem.write(AT + 0x88, struct.pack("<f", now))
    mem.writes.clear()
    return mem


def hp(mem: FakeMemory) -> float:
    return struct.unpack("<f", mem.read(AT + 0x88, 4))[0]


def test_parse_answer() -> None:
    assert hh.parse_answer("hp:0000019e78ec5f80:128:136") == (0x19E78EC5F80, 128, 136)
    assert hh.parse_answer("wait:respawning") is None
    assert hh.parse_answer("hp:zz:1:2") is None
    assert hh.parse_answer(None) is None


def test_sets_the_current_hp_to_zero() -> None:
    mem = hero(200.0, 170.0)
    assert hh.zero_health(mem, AT, 0x80, 0x88) == "ok"
    assert hp(mem) == 0.0
    assert struct.unpack("<f", mem.read(AT + 0x80, 4))[0] == 200.0
    assert mem.writes == [(AT + 0x88, struct.pack("<f", 0.0))]


def test_already_at_zero_is_done_without_a_write() -> None:
    mem = hero(200.0, 0.0)
    assert hh.zero_health(mem, AT, 0x80, 0x88) == "ok"
    assert mem.writes == []


def test_anything_that_is_not_hp_is_left_alone() -> None:
    for top, now in ((200.0, 250.0), (0.0, 0.0), (1e9, 5.0), (float("nan"), 1.0), (200.0, -3.0)):
        mem = hero(top, now)
        assert "nothing written" in hh.zero_health(mem, AT, 0x80, 0x88)
        assert mem.writes == []


def test_unreadable() -> None:
    assert hh.zero_health(FakeMemory({}), AT, 0x80, 0x88) == "his HP cannot be read"
