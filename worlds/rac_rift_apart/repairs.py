"""Local softlock recovery. Never send a location, edit receipts or replay a payout."""

from __future__ import annotations

import asyncio
import ctypes
import re
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import data
from .bridge import BridgeError, LuaError
from .companion import Companion, CompanionError, Status, run_of, usable
from .items import ITEMS, ITEM_ID_TO_KEY

SUPPORTED = {key: info for key, info in ITEMS.items()
             if info.category in ("coordinates", "gadget")
             or (info.category == "weapon" and data.ITEMS[key].get("acquisition") in ("pool", "reward"))}
PENDING = {"queued", "sent"}
TIMEOUT = 90


def normalize(name: str) -> str:
    return re.sub("[^a-z0-9]", "", name.casefold())


ALIASES = {normalize(alias): key for key, info in SUPPORTED.items()
           for alias in (info.name, key, key.split(":")[-1], info.name.split(":")[-1])}


def expected_items(receipts) -> set[str]:
    keys = set()
    for item in receipts:
        key = ITEM_ID_TO_KEY.get(item.item)
        if key is None:
            raise ValueError(f"Unrecognized receipt {item.item}. Check the installed world version.")
        if key.startswith(("progressive:", "omega:")):
            key = "weapon:" + key.split(":", 1)[1]
        if key in SUPPORTED:
            keys.add(key)
    return keys


def native_folder() -> Path | None:
    """Use the real Documents location, including Windows folder redirection."""
    if sys.platform == "win32":
        documents = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, documents) == 0:
            return Path(documents.value) / "Ratchet & Clank - Rift Apart"
    return None


def backup(companion: Companion, state: str) -> tuple[Path, int, int]:
    """Export the live companion, even between autosaves. Never replace an existing backup."""
    seed, fingerprint, boot, run, *_ = state.split("|")
    folder = companion.folder()
    if not folder or not re.fullmatch("[0-9a-fA-F]{12}", fingerprint):
        raise CompanionError("Cannot identify the game folder or save fingerprint.")
    before = Status(companion.evaluate("rando_bridge_status()"))
    if (before.seed, before.fingerprint, before.boot, before.restored) != (seed, fingerprint, boot, True):
        raise CompanionError("Save changed before export.")
    text = "".join(companion.evaluate(f"rando_export_chunk({i})") for i in range(1, before.chunks + 1))
    if not usable(text) or len(text.encode("utf-8")) != before.length or run_of(text) != run:
        raise CompanionError("Incomplete save export or wrong run.")
    root = Path(folder) / "repairs"
    root.mkdir(parents=True, exist_ok=True)
    # Windows can return the same timestamp for consecutive exports.
    prefix = datetime.now().strftime("%Y%m%d-%H%M%S-") + fingerprint + "-"
    destination = Path(tempfile.mkdtemp(dir=root, prefix=prefix))
    path = destination / f"rando_{fingerprint}.lua"
    path.write_bytes(text.encode("utf-8"))
    if path.read_bytes() != text.encode("utf-8"):
        raise CompanionError("Could not verify the backup.")
    native = native_folder()
    copies = 0
    if native and native.is_dir():
        for file in native.glob("*/slot*.save"):
            if not re.fullmatch(r"slot\d+[-\w]*\.save", file.name, re.I) or not file.is_file():
                continue
            target = destination / "slots" / file.parent.name / file.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, target)
            if file.read_bytes() != target.read_bytes():
                raise CompanionError("A game save changed during the backup. Try again after autosave.")
            copies += 1
    after = Status(companion.evaluate("rando_bridge_status()"))
    if vars(after) != vars(before):
        raise CompanionError("Game progress changed during the backup. Preview again.")
    return destination, before.version, copies


@dataclass(frozen=True)
class Preview:
    action: str
    key: str
    snapshot: str
    receipts: tuple
    expiry: float


class Repairs:
    def __init__(self, log):
        self.log = log
        self.request = None
        self.preview = None
        self.generation = 0
        self.pending = False

    def reset(self):
        self.generation += 1
        self.preview = self.request = None
        self.pending = False

    def queue(self, ctx, action: str, *parts: str) -> bool:
        action = action.lower()
        if action in ("", "list"):
            for category in ("coordinates", "gadget", "weapon"):
                self.log(", ".join(i.name for i in SUPPORTED.values() if i.category == category))
            self.log("Use /audit, /repair match <name>, /repair add <name> or /repair remove <name>. "
                     "Review the preview, then /repair apply or /repair cancel.")
            return True
        if action == "cancel":
            self.reset()
            self.log("Cleared the repair preview. Dispatched actions cannot be cancelled.")
            return True
        if self.request or self.pending:
            self.log("Wait for the previous request.")
            return False
        previous, self.preview = self.preview, None
        status = ctx.game_status
        if (not ctx.seed_text or status.get("state") != "ready" or status.get("seed") != ctx.seed_text
                or status.get("repairs") != "1"):
            self.log("Connect to this save's AP slot and load the matching 0.4.5 or newer bridge first.")
            return False
        key = ALIASES.get(normalize(" ".join(parts)))
        if action == "apply" and not parts:
            if not previous or time.monotonic() > previous.expiry:
                self.log("No current preview. Preview one item first.")
                return False
        elif action == "audit" and not parts:
            pass
        elif action not in ("match", "add", "remove") or not key:
            self.log("Unknown action or item. See /repair list for exact names.")
            return False
        self.request = (action, key, previous if action == "apply" else None, ctx.seed_text)
        return True

    def audit(self, rows, expected):
        self.log("Local audit of AP coordinates, gadgets and base weapons. These are saved observations, "
                 "so check the inventory and ship menu too. * marks a manual grant.")
        groups = {}
        for key, info in SUPPORTED.items():
            value = rows[key]
            state = value.rstrip("*")
            if state == "absent" and key in expected:
                group = "Missing locally"
            elif state == "absent":
                continue
            elif state in PENDING:
                group = "Delivery pending"
            elif state in ("failed", "tracked"):
                group = "Verify in game"
            elif key not in expected:
                group = "No AP receipt"
            else:
                continue
            groups.setdefault(group, []).append(f"{info.name} ({value})")
        for group, names in groups.items():
            self.log(group + " - " + ", ".join(names))
        if not groups:
            self.log("No discrepancies in the supported items.")
        self.log("Use /repair match <name> to preview one discrepancy. No changes made.")

    async def tick(self, ctx, status):
        if self.pending and status.get("repair") and not status["repair"].startswith("pending"):
            self.log("Local repair - " + status["repair"])
            self.pending = False
            ctx.companion_next = 0
        if not self.request:
            return
        request, self.request = self.request, None
        generation = self.generation
        try:
            await self.process(ctx, request, generation)
        except (ValueError, OSError, CompanionError, BridgeError, LuaError) as error:
            self.log(f"Local repair interrupted. Verify in game before retrying. {error}")

    async def process(self, ctx, request, generation):
        action, key, preview, seed = request
        receipts = tuple(ctx.items_received)
        expected = expected_items(receipts)
        if action == "apply":
            action, key = preview.action, preview.key
        if action == "match":
            action = "add" if key in expected else "remove"
        args = () if action == "audit" else (action, key)
        state = await ctx.game_call("ap_repair_state", *args)
        if state.startswith("error|"):
            raise ValueError(state.split("|", 1)[1])
        slot, _, _, _, given, _, _, planet, raw = state.split("|")
        rows = dict(row.split("=", 1) for row in raw.split(";"))
        if (generation != self.generation or slot != seed or seed != ctx.seed_text or int(given) != len(receipts)
                or tuple(ctx.items_received) != receipts or rows.keys() != SUPPORTED.keys()):
            raise ValueError("Slot, inventory or delivery list changed. Wait for sync and try again.")
        if action == "audit":
            self.audit(rows, expected)
            return
        value = rows[key]
        if (request[0] == "match" and action == "remove"
                and value.rstrip("*") not in {"open", "observed", "owned", "confirmed"}):
            raise ValueError("No confirmed extra copy to remove.")
        if preview is None:
            self.preview = Preview(action, key, state, receipts, time.monotonic() + TIMEOUT)
            entitlement = "received" if key in expected else "no receipt"
            self.log(f"PREVIEW ONLY - {action} {SUPPORTED[key].name} on {planet}. Local {value}, AP {entitlement}. "
                     "Local change only. No checks, progression levels or AP receipts will be edited.")
            if action == "remove":
                self.log("Use a safe area. Removing gear may interrupt a mission or lose upgrades. "
                         "A removed AP item will not automatically replay on reconnect.")
            self.log(f"Use /repair apply within {TIMEOUT}s to back up and apply, or /repair cancel.")
            return
        if preview.snapshot != state or preview.receipts != receipts or time.monotonic() > preview.expiry:
            raise ValueError("Preview expired or changed. Preview again.")
        destination, version, copies = await asyncio.to_thread(backup, ctx.companion, state)
        self.log(f"Local backup at {destination} (companion and {copies} on-disk game slots).")
        if (generation != self.generation or seed != ctx.seed_text or tuple(ctx.items_received) != receipts
                or time.monotonic() > preview.expiry):
            raise ValueError("Preview cancelled or changed during backup.")
        answer = await ctx.game_call("ap_repair_apply", action, key, state, version, key not in expected)
        self.log("Local repair - " + answer)
        self.pending = answer.startswith("pending")
        ctx.companion_next = 0
