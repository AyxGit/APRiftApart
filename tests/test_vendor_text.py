"""vendor_text.py against a stand-in for the game's memory: a text table laid out as the game's (see its docstring)."""

from __future__ import annotations

import importlib.util
import struct
import sys

import pytest

from lua_harness import ROOT

spec = importlib.util.spec_from_file_location("vendor_text", ROOT / "worlds" / "rac_rift_apart" / "vendor_text.py")
vt = importlib.util.module_from_spec(spec)
sys.modules["vendor_text"] = vt
spec.loader.exec_module(vt)

SHATTERBOMB = vt.DESCRIPTION_TAGS["vendor:shatterbomb"][1]
ENFORCER = vt.DESCRIPTION_TAGS["vendor:enforcer"][1]
OTHER = 0x12345678


def text_table(strings: dict[int, str], extra: int = 0) -> bytes:
    """A DAT1 text asset: header, section table, ids, offsets, packed strings (and an unrelated section)."""
    ids = list(strings)
    blob, offsets = b"", []
    for h in ids:
        offsets.append(len(blob))
        blob += strings[h].encode("utf-8") + b"\0"
    keys = struct.pack(f"<{len(ids)}I", *ids)
    offs = struct.pack(f"<{len(ids)}I", *offsets)
    sections = [(0xD540A903, b"\x01\0\0\0"), (vt.SECTION_KEYS, keys), (vt.SECTION_OFFSETS, offs),
                (vt.SECTION_TEXT, blob)]
    header_size = 16 + 12 * len(sections)
    body, table, at = b"", b"", header_size
    for sid, data in sections:
        table += struct.pack("<III", sid, at + len(body), len(data))
        body += data + b"\0" * (-len(data) % 4)
    return vt.SIGNATURE + struct.pack("<II", header_size + len(body), len(sections)) + table + body


class FakeMemory:
    def __init__(self, regions: dict[int, bytearray]) -> None:
        self.blocks = regions
        self.writes: list[tuple[int, bytes]] = []
        self.running = True

    def regions(self):
        return [(a, len(b)) for a, b in self.blocks.items()]

    def _block(self, address: int):
        for a, b in self.blocks.items():
            if a <= address < a + len(b):
                return a, b
        return None, None

    def read(self, address: int, size: int) -> bytes:
        a, b = self._block(address)
        return bytes(b[address - a:address - a + size]) if b is not None else b""

    def write(self, address: int, data: bytes) -> None:
        a, b = self._block(address)
        b[address - a:address - a + len(data)] = data
        self.writes.append((address, data))

    def alive(self) -> bool:
        return self.running

    def text(self, table_at: int, text_id: int) -> str:
        t = vt.parse_header(self, table_at)
        t.load_index(self)
        return t.slot(self, text_id)[1][:-1].decode("utf-8")


GAME_TEXT = {OTHER: "Some other text", SHATTERBOMB: "Feel the power of a test grenade, in a slot of this size.",
             ENFORCER: "Short."}


def game(table_at: int = 0x5000_0123, noise: bytes = b"") -> FakeMemory:
    block = bytearray(noise + b"\0" * 0x123 + text_table(GAME_TEXT) + b"\0" * 64)
    # a decoy: the signature with a broken section table, before the real one
    decoy = bytearray(vt.SIGNATURE + struct.pack("<II", 0, 99))
    return FakeMemory({0x1000_0000: bytearray(4096), 0x2000_0000: decoy + bytearray(64), table_at - 0x123 - len(noise): block})


def test_reward_text() -> None:
    assert vt.reward_text("Hookshot", "Alice") == "Reward: Hookshot \u2192 Alice"
    assert vt.reward_text("Gold Bolt", None) == "Reward: Gold Bolt (yours)"


def test_only_checked_locked_rows_are_marked_and_names_are_restored():
    assert all(vt.tag_id(tag) == key for tag, key in vt.DESCRIPTION_TAGS.values())
    row, card, pistol = 465817231, 1686929121, 1983639102
    originals = {row: "SHATTERBOMB", card: "Coming soon, a powerful new weapon", pistol: "BURST PISTOL"}
    base = 0x5000_0123
    mem = FakeMemory({base: bytearray(text_table({**GAME_TEXT, **originals, 1412041601: "Coming soon description"}) + b"\0"*64)})
    text = vt.VendorText(lambda: mem)
    assert not vt.lock_labels({"shatterbomb"}, set())
    labels = vt.lock_labels({"shatterbomb", "burst_pistol"}, {"vendor:shatterbomb"})
    assert text.apply(labels) == 4
    assert mem.text(base, row) == "AP SENT"
    assert mem.text(base, card) == "AP SENT - Shatterbomb"
    assert mem.text(base, pistol) == "NO AP CHECK"
    text.apply(vt.lock_labels({"burst_pistol"}, {"vendor:shatterbomb"}))
    assert mem.text(base, row) == originals[row]
    assert mem.text(base, card) == originals[card]
    assert text.restore() == 2
    assert mem.text(base, pistol) == originals[pistol]


def test_fit_cuts_at_a_character() -> None:
    assert vt.fit("abc", 10) == b"abc\0"
    assert vt.fit("abcdef", 4) == b"abc\0"
    assert vt.fit("ab\u2192", 4) == b"ab\0"          # the arrow's 3 bytes do not fit after "ab" in 3
    assert vt.fit("ab\u2192", 6) == "ab\u2192".encode() + b"\0"


def test_finds_the_table_and_writes_in_place() -> None:
    mem = game()
    text = vt.VendorText(lambda: mem)
    assert text.apply({"vendor:shatterbomb": "Reward: Hookshot \u2192 Alice"}) == 1
    assert text.table.base == 0x5000_0123
    assert mem.text(0x5000_0123, SHATTERBOMB) == "Reward: Hookshot \u2192 Alice"
    assert mem.text(0x5000_0123, OTHER) == "Some other text"          # the next string is untouched
    # nothing changes: nothing is written again
    assert text.apply({"vendor:shatterbomb": "Reward: Hookshot \u2192 Alice"}) == 0
    assert len(mem.writes) == 1


def test_long_rewards_are_cut_to_the_slot() -> None:
    mem = game()
    text = vt.VendorText(lambda: mem)
    assert text.apply({"vendor:enforcer": "Reward: Progressive Blackhole Storm \u2192 Somebody"}) == 1
    assert mem.text(0x5000_0123, ENFORCER) == "Reward"                # "Short." has 7 bytes with its zero
    assert mem.text(0x5000_0123, OTHER) == "Some other text"


def test_a_changed_reward_is_written_again() -> None:
    mem = game()
    text = vt.VendorText(lambda: mem)
    text.apply({"vendor:shatterbomb": "Reward: A \u2192 B"})
    assert text.apply({"vendor:shatterbomb": "Reward: C (yours)"}) == 1
    assert mem.text(0x5000_0123, SHATTERBOMB) == "Reward: C (yours)"


def test_text_not_found_yet_and_no_game() -> None:
    empty = FakeMemory({0x1000_0000: bytearray(4096)})
    text = vt.VendorText(lambda: empty)
    assert text.apply({"vendor:shatterbomb": "x"}) == 0
    assert text.problem == "the game's text is not loaded yet"

    def no_game():
        raise OSError("the game is not running")

    text = vt.VendorText(no_game)
    assert text.apply({"vendor:shatterbomb": "x"}) == 0
    assert text.problem == "the game is not running"


def test_a_new_game_session_is_found_again() -> None:
    sessions = [game(0x5000_0123), game(0x7000_0123, noise=b"\x11" * 999)]
    text = vt.VendorText(lambda: sessions[0])
    text.apply({"vendor:shatterbomb": "Reward: A \u2192 B"})
    sessions[0].running = False
    sessions.pop(0)
    assert text.apply({"vendor:shatterbomb": "Reward: A \u2192 B"}) == 1
    assert text.table.base == 0x7000_0123
    assert sessions[0].text(0x7000_0123, SHATTERBOMB) == "Reward: A \u2192 B"


def test_text_that_is_neither_the_games_nor_ours_is_left_alone() -> None:
    mem = game()
    text = vt.VendorText(lambda: mem)
    text.apply({"vendor:shatterbomb": "Reward: A \u2192 B"})
    address, _ = text.table.slot(mem, SHATTERBOMB)
    mem.write(address, b"Something else\0")                          # the game loaded its text again
    mem.writes.clear()
    assert text.apply({"vendor:shatterbomb": "Reward: A \u2192 B"}) == 0
    assert mem.writes == [] and text.problem == "the game's text moved"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_process_memory_without_the_game() -> None:
    try:
        vt.ProcessMemory().close()
    except OSError as error:
        assert "not running" in str(error)
