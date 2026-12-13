"""DeathLink's kill: Ratchet's current HP set to 0 in the game's memory (world 0.4.0, option death_link; Windows).

The bridge's ap_kill says where his HeroHealth component is ("hp:<address>:<max HP offset>:<current HP offset>"):
rivet_hook knows the address, but its Lua cannot write memory, so the client does. Seen in the game (3.630.1.0, Epic,
2026-12-12): both HPs are floats (200 and 200; a hit took the current one to 170), and writing 0 to the current one
killed Ratchet within two seconds; he came back at 200. The game's own damage cannot be imitated with events: a
queued DamageRequest is ignored, and real hits send none.
"""

from __future__ import annotations

import struct

MAX_HP = 100000.0           # far above any HP the game gives: more means this is not the layout that was seen


def parse_answer(answer: object) -> tuple[int, int, int] | None:
    """ap_kill's "hp:<address hex>:<max offset>:<current offset>" as numbers, or None for any other answer."""
    if not isinstance(answer, str) or not answer.startswith("hp:"):
        return None
    try:
        _, address, off_max, off_now = answer.split(":")
        return int(address, 16), int(off_max), int(off_now)
    except ValueError:
        return None


def zero_health(memory, address: int, off_max: int, off_now: int) -> str:
    """Set the current HP to 0 after checking both values look like HP; "ok", or why nothing was written."""
    raw_max, raw_now = memory.read(address + off_max, 4), memory.read(address + off_now, 4)
    if len(raw_max) != 4 or len(raw_now) != 4:
        return "his HP cannot be read"
    top, now = struct.unpack("<f", raw_max)[0], struct.unpack("<f", raw_now)[0]
    if not (0 < top <= MAX_HP and 0 <= now <= top):         # also false for NaN
        return f"what is there does not look like HP ({now:g} of {top:g}): nothing written"
    if now == 0:
        return "ok"                                          # dying already
    memory.write(address + off_now, struct.pack("<f", 0.0))
    return "ok"
