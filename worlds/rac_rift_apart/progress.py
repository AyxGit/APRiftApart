"""Reconcile one local game run with the checks acknowledged by the AP slot."""

from __future__ import annotations

from time import monotonic
from typing import TYPE_CHECKING, Callable

from .items import ITEM_ID_TO_KEY
from .locations import LOCATION_KEY_TO_ID, LOCATIONS

if TYPE_CHECKING:
    from .client import RiftApartContext


RETRY_SECONDS = 10.0
GOLD_BOLTS = frozenset(loc.id for loc in LOCATIONS.values() if loc.kind == "goldbolt")
AFTER_PHANTOM = {LOCATION_KEY_TO_ID[key] for key in ("goldbolt:03", "story2:nefarious_city")}


class ProgressSync:
    """Local observations and in-flight sends expire together on a run or connection change.

    CommonContext.checked_locations is the server's record. A successful send alone
    does not confirm a check. The server may also know more than a restored save.
    """

    def __init__(self, log: Callable[[str], None]) -> None:
        self.log = log
        self.target: tuple[str, int, str] | None = None
        self.snapshot: tuple[int, str] | None = None
        self.local: list[int] = []
        self.pending: dict[int, float] = {}
        self.waiting_for_glove = False

    async def sync(self, ctx: RiftApartContext, status: dict[str, str]) -> bool:
        target = status["seed"], int(status["run"]), status.get("boot", "")
        if target[0] != ctx.seed_text:
            return False
        if target != self.target:
            self.target = target
            self.snapshot = None
            self.local.clear()
            self.pending.clear()
            self.waiting_for_glove = False

        total = int(status["checked"])
        snapshot = total, status.get("revision", "")
        if snapshot != self.snapshot:
            # The bridge sorts the live list on each page. If it changes partway
            # through, discard all pages and start over with the next status poll.
            keys: list[str] = []
            page = 1
            while len(keys) < total:
                answer = await ctx.game_call("ap_checks", page, *target, status.get("revision"))
                if ctx.progress is not self or ctx.seed_text != target[0]:
                    return False
                count, _, listed = answer.partition("|")
                if count != str(total) or not listed:
                    return False
                keys.extend(listed.split(","))
                page += 1
            if len(keys) != total or len(set(keys)) != total or "" in keys:
                return False
            self.local = [LOCATION_KEY_TO_ID[key] for key in keys if key in LOCATION_KEY_TO_ID]
            self.snapshot = snapshot

        missing = ctx.server_locations - ctx.checked_locations
        self.pending = {lid: due for lid, due in self.pending.items() if lid in missing and lid in self.local}
        # A native story grant can be observed before the real AP receipt.
        hold = bool(ctx.slot_data.get("require_omniglove") and AFTER_PHANTOM.intersection(self.local, missing)
                    and not any(ITEM_ID_TO_KEY.get(i.item) == "omniglove" for i in ctx.items_received))
        if hold and not self.waiting_for_glove:
            self.log("Holding the city check until you receive Omniglove from Archipelago.")
        self.waiting_for_glove = hold
        now = monotonic()
        due = [lid for lid in self.local if lid in missing and self.pending.get(lid, 0) <= now
               and not (hold and lid in AFTER_PHANTOM)]
        if due:
            sent = await ctx.check_locations(due)
            if ctx.progress is not self or ctx.seed_text != target[0]:
                return False
            self.pending.update(dict.fromkeys(sent, now + RETRY_SECONDS))
            if sent:
                self.log(f"Sent {len(sent)} location check(s).")
        return True

    @staticmethod
    def gold_bolts(ctx: RiftApartContext) -> int:
        return len(GOLD_BOLTS.intersection(ctx.server_locations, ctx.checked_locations))
