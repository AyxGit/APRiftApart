"""RatchetRA's companion, built into the client (world 0.4.1).

RatchetRA keeps its progress (locations checked, items given, Archipelago's own checks) in a Lua table, and rivet_hook's
Lua cannot write files. RatchetRA's companion (rando_companion\\Start-Companion.bat) saves that table through the pipe
bridge and restores it when the game starts again. The client already talks to the same pipe, so it does the same job
and the companion window is no longer needed.

It does what RandoCompanion.ps1 (RatchetRA v0.75) does for an Archipelago seed, with the same calls and the same files,
so the two can be swapped: saves go to <game folder>\\rando_companion\\randomizer_saves\\rando_<fingerprint>.lua, the
previous save is kept as .bak, a New Game keeps the finished run as .run<N>.lua, and a damaged save falls back to its
.bak. Not needed for Archipelago and left out: the random seed file (the client names the seed) and the
ARSENAL_RESTORED check (the slot's option decides it).
"""

from __future__ import annotations

import os
import re
import sys
import time
from typing import Callable

SAVE_SUBFOLDER = os.path.join("rando_companion", "randomizer_saves")
SAVE_EVERY_SECONDS = 2.0
RUN = re.compile(r'\["run"\]=(\d+)')


class CompanionError(Exception):
    """RatchetRA answered something the companion cannot use."""


class Status:
    """rando_bridge_status(): fingerprint|boot|version|restored|length|chunks|ready|seed"""

    def __init__(self, text: str) -> None:
        parts = text.split("|")
        if len(parts) != 8:
            raise CompanionError(f"unexpected answer from RatchetRA: {text!r}")
        self.fingerprint, self.boot = parts[0], parts[1]
        self.version, self.restored = int(parts[2]), parts[3] == "1"
        self.length, self.chunks = int(parts[4]), int(parts[5])
        self.ready, self.seed = parts[6], parts[7]


def run_of(text: str) -> str:
    """The save's run number: its top-level ["run"] (a New Game's state also holds previous_run's, nested)."""
    depth, i, quote = 0, 0, ""
    while i < len(text):
        char = text[i]
        if quote:
            if char == "\\":
                i += 1
            elif char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        elif depth == 1 and char == "[":
            match = RUN.match(text, i)
            if match:
                return match.group(1)
        i += 1
    return ""


def usable(text: str) -> bool:
    return text.startswith("return {") and text.endswith("}")


def find_game_folder() -> str | None:
    """The folder of the running RiftApart.exe (Windows), or None."""
    if sys.platform != "win32":
        return None
    import ctypes
    import ctypes.wintypes as wt

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                    ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                    ("szExeFile", ctypes.c_char * 260)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wt.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    k.Process32First.argtypes = [wt.HANDLE, ctypes.POINTER(PE)]
    k.Process32Next.argtypes = [wt.HANDLE, ctypes.POINTER(PE)]
    k.OpenProcess.restype = wt.HANDLE
    k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    k.CloseHandle.argtypes = [wt.HANDLE]
    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    entry, pid = PE(), None
    entry.dwSize = ctypes.sizeof(PE)
    ok = k.Process32First(snap, ctypes.byref(entry))
    while ok:
        if entry.szExeFile.decode(errors="replace").lower() == "riftapart.exe":
            pid = entry.th32ProcessID
            break
        ok = k.Process32Next(snap, ctypes.byref(entry))
    k.CloseHandle(snap)
    if pid is None:
        return None
    handle = k.OpenProcess(0x1000, False, pid)      # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        size = wt.DWORD(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not k.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return None
        return os.path.dirname(buffer.value)
    finally:
        k.CloseHandle(handle)


class Companion:
    """One step at a time (step()), from the client's game loop: restore once, then save whenever RatchetRA changes.

    ``evaluate`` runs a Lua expression in the game and returns its value as text; ``game_folder`` finds the game.
    """

    def __init__(self, evaluate: Callable[[str], str], game_folder: Callable[[], str | None] = find_game_folder,
                 log: Callable[[str], None] = print, clock: Callable[[], float] = time.monotonic) -> None:
        self.evaluate = evaluate
        self.game_folder = game_folder
        self.log = log
        self.clock = clock
        self.save_dir: str | None = None
        self.last_boot = ""
        self.last_version = -1
        self.next_save = 0.0
        self.damaged_warned = False
        self.problem = ""
        self.saves = 0
        self.restored_from = ""

    # ------------------------------------------------------------------ files
    def folder(self) -> str | None:
        if self.save_dir is None:
            game = self.game_folder()
            if not game:
                return None
            self.save_dir = os.path.join(game, SAVE_SUBFOLDER)
        os.makedirs(self.save_dir, exist_ok=True)
        return self.save_dir

    def path(self, status: Status) -> str | None:
        folder = self.folder()
        return os.path.join(folder, f"rando_{status.fingerprint}.lua") if folder else None

    @staticmethod
    def read(path: str) -> str:
        with open(path, encoding="utf-8-sig") as file:
            return file.read().strip()

    @staticmethod
    def write(path: str, text: str) -> None:
        with open(path, "w", encoding="utf-8", newline="") as file:
            file.write(text)

    # ------------------------------------------------------------------ the job
    def step(self) -> None:
        """Restore if RatchetRA waits for it, otherwise save if anything changed. Raises CompanionError."""
        status = Status(self.evaluate("rando_bridge_status()"))
        if status.ready != "ready":
            return
        if not status.restored:
            self.restore(status)
            self.last_boot, self.last_version = "", -1
            return
        if (status.boot, status.version) == (self.last_boot, self.last_version):
            return
        if self.clock() < self.next_save:
            return
        if self.save(status):
            self.last_boot, self.last_version = status.boot, status.version
            self.next_save = self.clock() + SAVE_EVERY_SECONDS
            self.saves += 1

    def restore(self, status: Status) -> None:
        path = self.path(status)
        if path is None:
            raise CompanionError("the game's folder was not found, so its saved progress cannot be read")
        if not os.path.isfile(path):
            self.evaluate("rando_mark_restored()")
            self.restored_from = "nothing saved yet"
            self.log(f"No saved progress for this seed yet ({status.fingerprint}): starting fresh.")
            return
        text, source = self.read(path), path
        if not usable(text):
            backup = path + ".bak"
            text = self.read(backup) if os.path.isfile(backup) else ""
            if not usable(text):
                if not self.damaged_warned:
                    self.damaged_warned = True
                    self.log(f"ERROR: {path} is damaged and has no usable .bak. Progress is not restored or saved "
                             f"until that file is fixed or deleted (then restart the client).")
                raise CompanionError(f"{path} is damaged")
            self.log(f"WARNING: {path} is damaged - using the previous save {backup}")
            source = backup
        answer = self.evaluate(f"tostring(rando_import_state((function() {text} end)()))")
        if answer == "true":
            self.restored_from = source
            self.log(f"Restored RatchetRA's progress from {source}.")
            return
        aside = f"{path}.refused-{time.strftime('%Y%m%d-%H%M%S')}"
        self.write(aside, text)
        self.evaluate("rando_mark_restored()")
        self.restored_from = "refused"
        self.log(f"The game refused {source} (a different seed?): kept as {aside}, starting fresh.")

    def save(self, status: Status) -> bool:
        path = self.path(status)
        if path is None:
            raise CompanionError("the game's folder was not found, so progress cannot be saved")
        text = "".join(self.evaluate(f"rando_export_chunk({i})") for i in range(1, status.chunks + 1))
        again = Status(self.evaluate("rando_bridge_status()"))
        if (again.version, again.boot) != (status.version, status.boot):
            return False                                # changed while reading: the next step saves it
        if len(text) != status.length or not text.startswith("return {"):
            raise CompanionError(f"the save was read incompletely ({len(text)} of {status.length} characters)")
        temporary = path + ".ap.tmp"
        self.write(temporary, text)
        if os.path.isfile(path):
            old = self.read(path)
            old_run, new_run = run_of(old), run_of(text)
            if old_run and new_run and old_run != new_run:
                kept = os.path.join(os.path.dirname(path), f"rando_{status.fingerprint}.run{old_run}.lua")
                self.write(kept, old)
                self.log(f"New Game: run {new_run} of this seed starts; run {old_run} is kept as {kept}.")
            self.write(path + ".bak", old)
        os.replace(temporary, path)
        return True
