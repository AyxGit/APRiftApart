"""Regions and rules.

The model is RatchetRA's planet shuffle ("hub") mode (03_rando_campaign.lua):

* The game is a set of visits: one planet's story for one trip there (Sargasso, Savali and Zurkie's have two).
* A visit can be played once you hold its planet's Coordinates, the visits it follows are done, and you have what it
  requires. The prologue, Nefarious City and Zurkie's Battle Arena are open from the start.
* Nefarious City's story is the hub's own: the ship does not travel while it runs, so every other visit waits for it.
* A visit's story hands out story abilities (Phantom Dash from Nefarious City, the Hurlshot from Torren IV).
* The final battle needs every other visit done.

Gold Bolts, story missions and side activities belong to a visit. Armor pods and Spybots can be anywhere, so they
count as reachable once every visit before the finale is done, and they never hold an item anyone needs.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from BaseClasses import CollectionState, ItemClassification, LocationProgressType, Region
from worlds.generic.Rules import add_item_rule, add_rule

from . import data
from .items import ITEMS, RiftApartItem
from .locations import (ABILITY_GRANTERS, LOCATIONS, STARTING_ABILITIES, RiftApartLocation, excluded, included,
                        non_progression, visit_event, visit_name)

if TYPE_CHECKING:
    from . import RiftApartWorld

Rule = Callable[[CollectionState], bool]

MENU = "Menu"
GALAXY = "Galaxy"
FINALE = "finale"
VICTORY = "Victory"
VICTORY_LOCATION = "Defeat Emperor Nefarious"


def coordinates_name(planet: str) -> str:
    return ITEMS[f"access:{planet}"].name


def before_finale() -> list[str]:
    return [visit_event(seg["id"]) for seg in data.SEGMENTS if seg["kind"] != "finale"]


def requirement_names(requires) -> tuple[list[str], list[str]]:
    """Split a requires list into item names and visit-complete events."""
    names, events = [], []
    for req in requires:
        if req.startswith("ability:"):
            ability = req.split(":", 1)[1]
            if ability in STARTING_ABILITIES:
                continue
            if ability in ABILITY_GRANTERS:
                events.append(visit_event(ABILITY_GRANTERS[ability]))
            else:
                events += before_finale()
        else:
            names.append(ITEMS[req].name)
    return names, events


def visit_rule(world: RiftApartWorld, seg: dict) -> Rule:
    player = world.player
    if seg["kind"] == "finale":
        needed = before_finale()
        return lambda state: state.has_all(needed, player)

    names, events = requirement_names(seg["requires"])
    events += [visit_event(after) for after in seg["after"]]
    if seg["id"] not in (data.HUB_STORY,) and seg["kind"] != "intro":
        events.append(visit_event(data.HUB_STORY))
    names.append(coordinates_name(seg["planet"]))
    needed = sorted(set(names) | set(events))
    return lambda state: state.has_all(needed, player)


def create_regions(world: RiftApartWorld) -> None:
    multiworld, player = world.multiworld, world.player
    menu = Region(MENU, player, multiworld)
    galaxy = Region(GALAXY, player, multiworld)
    menu.connect(galaxy)
    regions = {MENU: menu, GALAXY: galaxy}

    for seg in data.SEGMENTS:
        region = Region(visit_name(seg["id"]), player, multiworld)
        regions[seg["id"]] = region
        galaxy.connect(region, f"Fly to {region.name}", visit_rule(world, seg))
        if seg["kind"] == "finale":
            done = RiftApartLocation(player, VICTORY_LOCATION, None, region)
            done.place_locked_item(RiftApartItem(VICTORY, ItemClassification.progression, None, player))
        else:
            done = RiftApartLocation(player, f"Finish {region.name}", None, region)
            done.place_locked_item(RiftApartItem(visit_event(seg["id"]), ItemClassification.progression, None, player))
        region.locations.append(done)

    late = before_finale()
    for info in LOCATIONS.values():
        if not included(world, info):
            continue
        parent = regions[info.segment] if info.segment else galaxy
        location = RiftApartLocation(player, info.name, info.id, parent)
        parent.locations.append(location)
        world.location_keys.append(info.key)

        names, events = requirement_names(info.requires)
        if info.segment is None:
            events += late          # found somewhere in the galaxy: only certain once everything is open
        needed = sorted(set(names) | set(events))
        if needed:
            add_rule(location, lambda state, needed=needed: state.has_all(needed, player))

        if excluded(info):
            location.progress_type = LocationProgressType.EXCLUDED
        elif non_progression(info) or info.segment == FINALE:
            add_item_rule(location, lambda item: not item.advancement)

    multiworld.regions += regions.values()


def gold_bolt_locations(world: RiftApartWorld) -> list[RiftApartLocation]:
    return [world.get_location(info.name) for info in LOCATIONS.values()
            if info.kind == "goldbolt" and info.key in world.location_keys]


def set_completion(world: RiftApartWorld) -> None:
    player = world.player
    if world.options.goal == world.options.goal.option_gold_bolts:
        bolts = gold_bolt_locations(world)
        required = min(world.options.gold_bolts_required.value, len(bolts))
        world.multiworld.completion_condition[player] = \
            lambda state: sum(1 for loc in bolts if loc.can_reach(state)) >= required
    else:
        world.multiworld.completion_condition[player] = lambda state: state.has(VICTORY, player)
