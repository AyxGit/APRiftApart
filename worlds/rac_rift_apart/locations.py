from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from BaseClasses import Location

from . import data
from .items import GAME_NAME, weapon_keys

if TYPE_CHECKING:
    from . import RiftApartWorld


class RiftApartLocation(Location):
    game = GAME_NAME


class LocationInfo(NamedTuple):
    key: str            # RatchetRA's location key, e.g. "goldbolt:07" or "source:pirate_head"
    name: str
    id: int
    kind: str
    planet: str | None
    segment: str | None
    requires: tuple[str, ...]
    progression: bool   # RatchetRA allows an item the seed needs here
    filler_only: bool   # RatchetRA only ever puts currency here
    collectible: str | None
    weapon: str | None = None   # weapon_level / vendor: the weapon, e.g. "weapon:enforcer"
    level: int = 0              # weapon_level / hero_level: the level reached
    price: int = 0              # vendor: what Ms. Zurkon asks for it, in Bolts
    amount: int = 0             # total Raritanium collected or distinct arena challenges won


LOCATIONS: dict[str, LocationInfo] = {
    key: LocationInfo(key, v["name"], v["id"], v["kind"], v["planet"], v["segment"], tuple(v["requires"]),
                      v["progression"], v["filler_only"], v["collectible"], v.get("weapon"), v.get("level", 0),
                      v.get("price", 0), v.get("amount", 0))
    for key, v in data.LOCATIONS.items()
}
LOCATION_NAME_TO_ID: dict[str, int] = {info.name: info.id for info in LOCATIONS.values()}
LOCATION_ID_TO_KEY: dict[int, str] = {info.id: info.key for info in LOCATIONS.values()}
LOCATION_KEY_TO_ID: dict[str, int] = {info.key: info.id for info in LOCATIONS.values()}

SEGMENTS: dict[str, dict] = {seg["id"]: seg for seg in data.SEGMENTS}

# Story abilities, and the visit whose story hands each one out. RatchetRA does not know where the Speetle and Trudi
# (the dragon mount) are first given, so locations that need them are treated as late-game, non-progression spots.
ABILITY_GRANTERS: dict[str, str] = {grant: seg["id"] for seg in data.SEGMENTS for grant in seg["grants"]}
STARTING_ABILITIES = set(data.START_KIT)


def visit_name(seg_id: str) -> str:
    seg = SEGMENTS[seg_id]
    planet = data.PLANET_NAMES[seg["planet"]]
    if seg["kind"] == "intro":
        return f"{planet}: Prologue"
    if seg["kind"] == "finale":
        return f"{planet}: Final Battle"
    visits = sum(1 for other in data.SEGMENTS if other["planet"] == seg["planet"] and other["kind"] == "visit")
    return f"{planet} (Visit {seg['visit']})" if visits > 1 else planet


def visit_event(seg_id: str) -> str:
    """The event item a visit gives when its story is done."""
    return f"{visit_name(seg_id)} Complete"


LEVEL_KINDS = ("weapon_level", "hero_level")


def included(world: RiftApartWorld, info: LocationInfo) -> bool:
    if info.kind == "objective":
        return bool(world.options.story_objective_checks)
    if info.kind == "arena":
        return bool(world.options.arena_checks)
    if info.kind == "weapon_level":
        return info.level <= world.options.weapon_level_checks.value and info.weapon in weapon_keys(world)
    if info.kind == "hero_level":
        return info.level <= world.options.hero_level_checks.value + 1
    if info.kind == "armor_source":
        if info.key in data.LEGACY_ARMOR_SOURCES:
            return bool(world.options.armor_pods) and not world.robot_disguise
        if info.key.removeprefix("source:") in data.ROBOT_DISGUISE:
            return bool(world.options.armor_pods) and world.robot_disguise
        return bool(world.options.armor_pods)
    if info.kind == "vendor":
        return bool(world.options.shop_checks)
    if info.kind == "raritanium":
        return info.amount <= world.options.raritanium_checks.value
    if info.kind == "collectible":
        # CraiggerBears have no event bound in RatchetRA at all, so they are never locations
        return bool(world.options.collectibles) and info.collectible in ("spybot", "lorb")
    return True


def unknown_abilities(info: LocationInfo) -> list[str]:
    """Story abilities this location needs whose source RatchetRA does not know."""
    out = []
    for req in info.requires:
        if req.startswith("ability:"):
            ability = req.split(":", 1)[1]
            if ability not in ABILITY_GRANTERS and ability not in STARTING_ABILITIES:
                out.append(ability)
    return out


SPLIT_KEYS = frozenset(step["key"] for step in data.STORY_STEPS.values())


def excluded(info: LocationInfo, arena_checks: bool = False) -> bool:
    """Only filler goes here: RatchetRA says so, or its pickup event is not confirmed in the game yet."""
    return info.filler_only or info.kind == "collectible" or (arena_checks and info.key.startswith("side:zurkies_"))


def non_progression(info: LocationInfo, independent_checks: bool = False) -> bool:
    """No item anyone needs goes here (RatchetRA keeps it out of logic)."""
    # Unverified triggers can take useful items in small pools, but never progression.
    return (excluded(info) or not info.progression or bool(unknown_abilities(info))
            or (independent_checks and (info.kind == "side" or info.key in SPLIT_KEYS)))


LOCATION_GROUPS: dict[str, set[str]] = {
    "Gold Bolts": {i.name for i in LOCATIONS.values() if i.kind == "goldbolt"},
    "Story Missions": {i.name for i in LOCATIONS.values() if i.kind in ("planet", "story")},
    "Story Objectives": {i.name for i in LOCATIONS.values() if i.kind == "objective"},
    "Battleplex": {i.name for i in LOCATIONS.values() if i.kind == "arena" or i.key.startswith("side:zurkies_")},
    "Side Activities": {i.name for i in LOCATIONS.values() if i.kind == "side"},
    "Armor Pods": {i.name for i in LOCATIONS.values() if i.kind == "armor_source"},
    "Spybots": {i.name for i in LOCATIONS.values() if i.collectible == "spybot"},
    "Lorbs": {i.name for i in LOCATIONS.values() if i.collectible == "lorb"},
    "Weapon Levels": {i.name for i in LOCATIONS.values() if i.kind == "weapon_level"},
    "Hero Levels": {i.name for i in LOCATIONS.values() if i.kind == "hero_level"},
    "Ms. Zurkon": {i.name for i in LOCATIONS.values() if i.kind == "vendor"},
}
for _pid, _pname in data.PLANET_NAMES.items():
    _names = {i.name for i in LOCATIONS.values() if i.planet == _pid}
    if _names:
        LOCATION_GROUPS[_pname] = _names
