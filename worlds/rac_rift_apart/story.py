"""Read-only comparison of the game's mission states, local story checks and server acknowledgements."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Callable

from . import data
from .bridge import LuaError
from .locations import LOCATIONS, SEGMENTS, visit_name

if TYPE_CHECKING:
    from .client import RiftApartContext


STATES = {"0": "inactive", "1": "available", "2": "active", "3": "finishing", "4": "complete", "5": "failed"}
STORY = [loc for loc in LOCATIONS.values() if loc.kind in ("planet", "story")]


def story_report(answer: str, locations: set[int], checked: set[int]) -> list[str]:
    """Compare each location separately, including the two checks on some single visits."""
    _, raw, keys = answer.split("|")
    states = dict(pair.split("=", 1) for pair in raw.split(","))
    local = set(keys.split(","))
    lines = []
    total = verified = mismatches = unknown = 0
    split = any(m in states for m in data.SIDE_MISSIONS)

    def compare(key: str, state: str, missed: bool = False) -> str:
        nonlocal total, verified, mismatches, unknown
        total += 1
        here, server = key in local, LOCATIONS[key].id in checked
        if here == server:
            result = "local + AP" if here else "open"
        else:
            result = "local only" if here else "AP only"
        if state == "unknown":
            unknown += 1
            result += " (unverified)"
        if missed or here != server or (state != "unknown" and here != (state == "complete")):
            mismatches += 1
            result += " (recheck)"
        elif here and state == "complete":
            verified += 1
        return f"{key} {result}"

    for visit, segment in SEGMENTS.items():
        primary, *extra = segment["missions"]
        state = STATES.get(states.get(primary, ""), "unknown")
        checks = []
        for loc in STORY:
            if loc.segment != visit or loc.id not in locations:
                continue
            step = data.STORY_STEPS.get(primary) if split else None
            if step and loc.key == step["key"]:
                evidence = states.get(step["objective"], "unknown")
                result = compare(loc.key, evidence, state == "complete" and evidence != "complete")
                checks.append(f"{step['label']} [{evidence}] {result}")
            else:
                checks.append(compare(loc.key, state))
        if checks:
            lines.append(f"{visit_name(visit)} | {primary} {state} | " + ", ".join(checks))
            for mission in extra:
                lines.append(f"  {mission} {STATES.get(states.get(mission, ''), 'unknown')} (no separate story check)")
    def summary(title: str) -> str:
        return f"{title} | {verified}/{total} confirmed complete | {mismatches} to recheck | {unknown} unverified"

    lines.insert(0, summary("Story missions"))
    if split:
        total = verified = mismatches = unknown = 0
        sides = []
        for mission, key in data.SIDE_MISSIONS.items():
            if LOCATIONS[key].id in locations:
                state = STATES.get(states.get(mission, ""), "unknown")
                sides.append(f"{LOCATIONS[key].name} | {mission} {state} | {compare(key, state)}")
        lines += [summary("Side activities"), *sides]
    return lines


class StoryAudit:
    """Run one scan at a time. A watch belongs to the current seed and game run."""

    def __init__(self, log: Callable[[str], None]) -> None:
        self.log = log
        self.reset()

    def reset(self) -> None:
        self.target: tuple[str, int] | None = None
        self.watch = False
        self.next_scan = 0.0
        self.deadline = 0.0
        self.last: list[str] = []

    def request(self, ctx: RiftApartContext, mode: str) -> bool:
        if mode == "off":
            self.reset()
            self.log("Story watch off.")
            return True
        if mode not in ("", "watch"):
            self.log("Use /story, /story watch or /story off.")
            return False
        status = ctx.game_status
        if not (ctx.seed_text and status.get("state") == "ready" and status.get("seed") == ctx.seed_text
                and ctx.server_locations):
            self.log("Connect the matching game and Archipelago slot before using /story.")
            return False
        watching = self.watch or mode == "watch"
        self.reset()
        self.target = ctx.seed_text, int(status.get("run", 0))
        self.watch = watching
        self.log("Watching story checks every 20 seconds." if self.watch else "Checking story missions.")
        return True

    async def tick(self, ctx: RiftApartContext, status: dict[str, str]) -> None:
        if not self.target:
            return
        target = self.target
        seed, run = target
        if not (status.get("state") == "ready" and status.get("seed") == ctx.seed_text == seed
                and status.get("run") == str(run) and ctx.server_locations):
            self.reset()
            self.log("Story scan stopped because the game or slot changed.")
            return
        now = time.monotonic()
        if now < self.next_scan:
            return
        try:
            answer = await ctx.game_call("ap_story", seed, run, not self.deadline)
            if self.target is not target:
                return  # cancelled, disconnected or superseded while the game was answering
            if answer == "pending":
                if not self.deadline:
                    self.deadline = now + 10
                if now < self.deadline:
                    return
                answer = "mission query timed out"
            if answer.startswith("ok|"):
                lines = story_report(answer, ctx.server_locations, ctx.checked_locations)
            else:
                lines = [f"Story scan unavailable ({answer})."]
        except (LuaError, ValueError) as error:
            self.reset()
            self.log(f"Story scan failed. Check the Lua bridge installation. {error}")
            return
        if lines != self.last:
            self.log(lines[0])
            for line in lines[1:]:
                if line not in self.last:
                    self.log(line)
        if self.watch:
            self.last = lines
            self.deadline = 0.0
            self.next_scan = now + 20
        else:
            self.reset()
