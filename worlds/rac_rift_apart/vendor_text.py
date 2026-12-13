"""Ms. Zurkon's weapon descriptions say what buying each one sends ("Reward: Hookshot -> Alice"). World 0.4.0,
option shop_checks; Windows only.

The game keeps its text in one loaded file, an Insomniac DAT1 asset, and her description card reads it every time it
shows a weapon. Seen in the game (3.630.1.0, Epic, 2026-12-12): the English text is a single asset of type 0x122BB0AB
in a large private read-write block of memory, with three sections that matter here:

- SECTION_KEYS: the text ids (the engine's 32-bit hash of the tag, rivet.hash), in entry order
- SECTION_OFFSETS: where each entry's text starts in SECTION_TEXT, in the same order
- SECTION_TEXT: the strings, UTF-8, each ending with a zero byte, packed one after the other

So a weapon's description is found from its tag (GameItemData.DisplayDescriptionTag, e.g. WEAPON_PROTOGRENADE_DESC)
and rewritten in place, never past its own zero byte: a longer reward is cut short. Changing the Shatterbomb's text
this way showed on her card at once; so did all 16 written by VendorText (a long one wraps to a second line, and the
arrow shows). A weapon you own shows its old text: her card keeps a copy of it. Nothing is written to disk, and a game restart brings the game's own text back
(the client writes again once it finds the table).
"""

from __future__ import annotations

import struct
import sys
import zlib
from dataclasses import dataclass, field
from typing import Iterable, Protocol

LOCALIZATION_TYPE = 0x122BB0AB
SECTION_KEYS = 0x06A58050
SECTION_OFFSETS = 0xF80DEEB4
SECTION_TEXT = 0x70A382B8
SIGNATURE = b"1TAD" + struct.pack("<I", LOCALIZATION_TYPE)
MAX_SECTIONS = 32
MAX_ROOM = 1024                 # longest text slot looked at

# Her weapons' description tags and their ids (rivet.hash of the tag, read in the game). Each has 93 to 191 bytes.
DESCRIPTION_TAGS: dict[str, tuple[str, int]] = {
    "vendor:blackhole_storm": ("WEAPON_WARPRIFLE_DESC", 378045415),
    "vendor:bombardier": ("WEAPON_CARPETBOMBER_DESC", 2414020433),
    "vendor:buzz_blades": ("WEAPON_BUZZ_BLADES_DESC", 3918283406),
    "vendor:cold_snap": ("WEAPON_ICICLEBLAST_DESC", 274660680),
    "vendor:drillhound": ("WEAPON_TUNNELER_DESC", 4005771029),
    "vendor:enforcer": ("WEAPON_PROTOSHOTGUN_DESC", 1378246353),
    "vendor:glove_of_doom": ("WEAPON_GLOVE_OF_DOOM_DESC", 1374660810),
    "vendor:headhunter": ("WEAPON_FOSSILIZER_DESC", 38769965),
    "vendor:lightning_rod": ("WEAPON_LIGHTNINGROD_DESC", 3276487568),
    "vendor:mr_fungi": ("WEAPON_MRFUNGI_DESC", 525612171),
    "vendor:negatron_collider": ("WEAPON_KAMEHAMEHA_DESC", 2961991641),
    "vendor:ricochet": ("WEAPON_RICOCHET_DESC", 1114372833),
    "vendor:shatterbomb": ("WEAPON_PROTOGRENADE_DESC", 1387012613),
    "vendor:topiary_sprinkler": ("WEAPON_TOPIARYBLASTER_DESC", 2505553131),
    "vendor:void_repulser": ("WEAPON_MAGSHIELD_DESC", 3658177690),
    "vendor:warmonger": ("WEAPON_WARMONGER_DESC", 2184846036),
}


def tag_id(tag: str) -> int:
    """Same CRC initial value and final XOR as rivet.hash."""
    return zlib.crc32(tag.encode("ascii"), 0xEDB88320 ^ 0xFFFFFFFF) ^ 0xFFFFFFFF


# The locked row uses the uppercase display name and the coming-soon card.
# Keep its normal name and its upgrade descriptions intact.
ROW_TAGS = {key.removeprefix("vendor:"): tag.removesuffix("_DESC")
            for key, (tag, _) in DESCRIPTION_TAGS.items()}
ROW_TAGS["burst_pistol"] = "WEAPON_BURSTPISTOL"
TEXT_TAGS = dict(DESCRIPTION_TAGS)
for weapon, base in ROW_TAGS.items():
    for prefix, suffix in (("row", "_UC"), ("card", "_DESC_SOON")):
        TEXT_TAGS[f"{prefix}:{weapon}"] = (base + suffix, tag_id(base + suffix))


def lock_labels(locked: set[str], checked: set[str]) -> dict[str, str]:
    labels = {}
    for weapon in locked & ROW_TAGS.keys():
        if weapon == "burst_pistol":
            labels["row:burst_pistol"] = "NO AP CHECK"
            labels["card:burst_pistol"] = "Burst Pistol - AP item"
        elif "vendor:" + weapon in checked:
            labels["row:" + weapon] = "AP SENT"
            labels["card:" + weapon] = "AP SENT - " + weapon.replace("_", " ").title()
    return labels


def reward_text(item: str, player: str | None) -> str:
    """What her card says: "Reward: Hookshot -> Alice", or "Reward: Hookshot (yours)"."""
    return f"Reward: {item} → {player}" if player else f"Reward: {item} (yours)"


def fit(text: str, room: int) -> bytes:
    """The text as UTF-8 with its zero byte, cut (at a character boundary) to fit a slot of `room` bytes."""
    data = text.encode("utf-8")[: max(0, room - 1)]
    while data:
        try:
            data.decode("utf-8")
            break
        except UnicodeDecodeError:
            data = data[:-1]
    return data + b"\0"


class Memory(Protocol):
    def regions(self) -> Iterable[tuple[int, int]]: ...         # (address, size) of committed read-write memory
    def read(self, address: int, size: int) -> bytes: ...       # fewer bytes (or none) where it cannot be read
    def write(self, address: int, data: bytes) -> None: ...     # raises OSError
    def alive(self) -> bool: ...


@dataclass
class Table:
    """The game's text table, where it is in memory."""
    base: int
    keys: int
    offsets: int
    count: int
    text: int
    text_size: int
    index: dict[int, int] = field(default_factory=dict)        # text id -> entry

    def load_index(self, memory: Memory) -> None:
        raw = memory.read(self.keys, self.count * 4)
        if len(raw) != self.count * 4:
            raise OSError("text table unreadable")
        self.index = {h: i for i, h in enumerate(struct.unpack(f"<{self.count}I", raw))}

    def slot(self, memory: Memory, text_id: int) -> tuple[int, bytes] | None:
        """Where a text id's string is, and the string with its zero byte as it is now."""
        entry = self.index.get(text_id)
        if entry is None:
            return None
        raw = memory.read(self.offsets + 4 * entry, 4)
        if len(raw) != 4:
            return None
        offset = struct.unpack("<I", raw)[0]
        if offset >= self.text_size:
            return None
        address = self.text + offset
        data = memory.read(address, min(MAX_ROOM, self.text_size - offset))
        end = data.find(b"\0")
        return (address, data[: end + 1]) if end != -1 else None


def parse_header(memory: Memory, base: int) -> Table | None:
    head = memory.read(base, 16)
    if len(head) != 16 or head[:8] != SIGNATURE:
        return None
    count = struct.unpack_from("<I", head, 12)[0]
    if not 0 < count <= MAX_SECTIONS:
        return None
    table = memory.read(base + 16, 12 * count)
    if len(table) != 12 * count:
        return None
    sections = {sid: (off, size) for sid, off, size in struct.iter_unpack("<III", table)}
    if not all(s in sections for s in (SECTION_KEYS, SECTION_OFFSETS, SECTION_TEXT)):
        return None
    (keys_off, keys_size), (offs_off, offs_size) = sections[SECTION_KEYS], sections[SECTION_OFFSETS]
    text_off, text_size = sections[SECTION_TEXT]
    if keys_size != offs_size or keys_size % 4 or not keys_size:
        return None
    return Table(base, base + keys_off, base + offs_off, keys_size // 4, base + text_off, text_size)


def find_table(memory: Memory, chunk: int = 64 << 20) -> Table | None:
    """Look through memory, largest blocks first, for the text table's header."""
    for address, size in sorted(memory.regions(), key=lambda r: -r[1]):
        offset = 0
        while offset < size:
            n = min(chunk + len(SIGNATURE) - 1, size - offset)
            data = memory.read(address + offset, n)
            i = data.find(SIGNATURE)
            while i != -1:
                table = parse_header(memory, address + offset + i)
                if table:
                    return table
                i = data.find(SIGNATURE, i + 1)
            offset += chunk
    return None


class VendorText:
    """Keeps her weapons' descriptions saying what buying each one sends."""

    def __init__(self, open_memory) -> None:
        self.open_memory = open_memory     # () -> Memory, or raises OSError when the game is not running
        self.memory: Memory | None = None
        self.table: Table | None = None
        self.originals: dict[str, bytes] = {}     # the game's own text of each slot
        self.mine: dict[str, bytes] = {}          # what was written there
        self.written = 0
        self.problem: str | None = None

    def close(self) -> None:
        close = getattr(self.memory, "close", None)
        if close:
            close()
        self.memory, self.table = None, None
        self.originals, self.mine = {}, {}

    def apply(self, rewards: dict[str, str]) -> int:
        """Write each location's reward text into its weapon's description; returns how many were written now."""
        try:
            if self.memory is not None and not self.memory.alive():
                self.close()                      # the game was closed: its next run is another process
            if self.memory is None:
                self.memory = self.open_memory()
            if self.table is None or parse_header(self.memory, self.table.base) is None:
                self.originals, self.mine = {}, {}
                self.table = find_table(self.memory)
                if self.table is None:
                    self.problem = "the game's text is not loaded yet"
                    return 0
                self.table.load_index(self.memory)
            done = 0
            # A real delivery releases its lock. Restore the game's name immediately.
            for key in list(self.mine):
                if key.startswith(("row:", "card:")) and key not in rewards:
                    slot = self.table.slot(self.memory, TEXT_TAGS[key][1])
                    if slot and slot[1] == self.mine[key]:
                        self.memory.write(slot[0], self.originals[key])
                    self.mine.pop(key)
            for key, text in rewards.items():
                tag = TEXT_TAGS.get(key)
                slot = tag and self.table.slot(self.memory, tag[1])
                if not slot:
                    continue
                address, current = slot
                original = self.originals.setdefault(key, current)
                wanted = fit(text, len(original))
                if current == wanted:
                    continue
                if current != original and current != self.mine.get(key):
                    # neither the game's text nor ours: the table was loaded again; look again next time
                    self.table, self.originals, self.mine = None, {}, {}
                    self.problem = "the game's text moved"
                    return done
                self.memory.write(address, wanted)
                self.mine[key] = wanted
                done += 1
            self.written += done
            self.problem = None
            return done
        except OSError as error:
            self.problem = str(error) or type(error).__name__
            self.close()
            return 0


    def restore(self) -> int:
        """Put the game's own text back where ours still is."""
        restored = 0
        try:
            if self.memory is None or self.table is None or not self.memory.alive():
                return 0
            for key, mine in list(self.mine.items()):
                slot = self.table.slot(self.memory, TEXT_TAGS[key][1])
                if slot and slot[1] == mine:
                    self.memory.write(slot[0], self.originals[key])
                    restored += 1
            self.mine = {}
        except OSError as error:
            self.problem = str(error)
        return restored


# ---------------------------------------------------------------------------------------------- Windows process memory
class ProcessMemory:
    """The running game's memory (ReadProcessMemory / WriteProcessMemory)."""

    EXE = "RiftApart.exe"

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("the game's memory can only be reached on Windows")
        import ctypes
        import ctypes.wintypes as wt
        self.ctypes, self.k32 = ctypes, ctypes.WinDLL("kernel32", use_last_error=True)

        class MBI(ctypes.Structure):
            _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                        ("AllocationProtect", wt.DWORD), ("PartitionId", wt.WORD), ("RegionSize", ctypes.c_size_t),
                        ("State", wt.DWORD), ("Protect", wt.DWORD), ("Type", wt.DWORD)]

        class PE(ctypes.Structure):
            _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                        ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                        ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                        ("szExeFile", ctypes.c_char * 260)]

        self.MBI = MBI
        k = self.k32
        k.OpenProcess.restype = wt.HANDLE
        k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        k.CreateToolhelp32Snapshot.restype = wt.HANDLE
        k.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
        k.Process32First.argtypes = [wt.HANDLE, ctypes.POINTER(PE)]
        k.Process32Next.argtypes = [wt.HANDLE, ctypes.POINTER(PE)]
        k.CloseHandle.argtypes = [wt.HANDLE]
        k.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
        k.WaitForSingleObject.restype = wt.DWORD
        k.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(MBI), ctypes.c_size_t]
        k.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                        ctypes.POINTER(ctypes.c_size_t)]
        k.WriteProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t,
                                         ctypes.POINTER(ctypes.c_size_t)]
        snap = k.CreateToolhelp32Snapshot(0x2, 0)
        entry, pid = PE(), None
        entry.dwSize = ctypes.sizeof(PE)
        ok = k.Process32First(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.decode(errors="replace").lower() == self.EXE.lower():
                pid = entry.th32ProcessID
                break
            ok = k.Process32Next(snap, ctypes.byref(entry))
        k.CloseHandle(snap)
        if pid is None:
            raise OSError("the game is not running")
        # query, read, write, operation, synchronize
        self.handle = k.OpenProcess(0x0400 | 0x0010 | 0x0020 | 0x0008 | 0x00100000, False, pid)
        if not self.handle:
            raise OSError(f"cannot open the game's process (error {ctypes.get_last_error()})")

    def close(self) -> None:
        if self.handle:
            self.k32.CloseHandle(self.handle)
            self.handle = None

    def alive(self) -> bool:
        return bool(self.handle) and self.k32.WaitForSingleObject(self.handle, 0) == 0x102     # WAIT_TIMEOUT

    def regions(self) -> Iterable[tuple[int, int]]:
        mbi, address = self.MBI(), 0
        while self.k32.VirtualQueryEx(self.handle, self.ctypes.c_void_p(address), self.ctypes.byref(mbi),
                                      self.ctypes.sizeof(mbi)):
            base, size = mbi.BaseAddress or 0, mbi.RegionSize
            # committed, private, read-write
            if mbi.State == 0x1000 and mbi.Type == 0x20000 and mbi.Protect == 0x04:
                yield base, size
            address = base + size
            if address >= 0x7FFFFFFFFFFF:
                break

    def read(self, address: int, size: int) -> bytes:
        buf = self.ctypes.create_string_buffer(size)
        got = self.ctypes.c_size_t()
        self.k32.ReadProcessMemory(self.handle, self.ctypes.c_void_p(address), buf, size, self.ctypes.byref(got))
        return buf.raw[: got.value]

    def write(self, address: int, data: bytes) -> None:
        done = self.ctypes.c_size_t()
        if not self.k32.WriteProcessMemory(self.handle, self.ctypes.c_void_p(address), data, len(data),
                                           self.ctypes.byref(done)) or done.value != len(data):
            raise OSError(f"cannot change the game's text (error {self.ctypes.get_last_error()})")
