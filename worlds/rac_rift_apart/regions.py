"""Regions and rules.

The model is RatchetRA's planet shuffle ("hub") mode (03_rando_campaign.lua):

* The game is a set of visits: one planet's story for one trip there (Sargasso, Savali and Zurkie's have two).
* A visit can be played once you hold its planet's Coordinates, the visits it follows are done, and you have what it
  requires. The prologue, Nefarious City and Zurkie's Battle Arena have starting coordinates.
* Generation still expects the city to be finished before relying on other planets.
* The optional AP Omniglove replaces the story source of Dash and wall-running. The city can be
  entered without the upgrade. Its completion event then waits for it.
* The final battle needs every other visit done.

Gold Bolts, story missions and side activities belong to a visit. Armor pods and Spybots can be anywhere, so they
count as reachable once every visit before the finale is done, and they never hold an item anyone needs.

Level-ups (weapon_level_checks, hero_level_checks) are Archipelago's own locations. A weapon's levels need the weapon,
or with progressive_weapons that many of its Progressive copies; hero levels need nothing. With progressive_weapons a
level may hold another Progressive weapon of the same slot (so one weapon's levels can unlock another's, as in the
Ratchet & Clank 3 world); without, levels never hold anything anyone needs. Neither ever holds an item anyone needs:
reaching a level is a grind no seed should ask for.

Ms. Zurkon's weapons (shop_checks) are Archipelago's own locations too. Each belongs to the visit whose story opens
its slot (her stock is the same on every planet, so it stays for sale from then on). Only slots up to
shop_progression_max_price Bolts may hold an item anyone needs: Bolts are not in the logic, and the planets come in any
order, so a dear slot can open long before it is affordable.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from BaseClasses import CollectionState, ItemClassification, LocationProgressType, Region
from worlds.generic.Rules import add_item_rule, add_rule

from . import data
from .items import ITEMS, PROGRESSIVE_OF, RiftApartItem, copies_for_level, progressive

PROGRESSIVE_NAMES = frozenset(ITEMS[key].name for key in PROGRESSIVE_OF.values())
from .locations import (ABILITY_GRANTERS, LEVEL_KINDS, LOCATIONS, STARTING_ABILITIES, RiftApartLocation, excluded,
                        included, non_progression, visit_event, visit_name)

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


def requirement_names(requires, require_omniglove: bool = False) -> tuple[list[str], list[str]]:
    """Split a requires list into item names and visit-complete events."""
    names, events = [], []
    for req in requires:
        if require_omniglove and req in ("ability:phantom_dash", "ability:wallrun"):
            names.append(ITEMS["omniglove"].name)
            continue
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

    names, events = requirement_names(seg["requires"], bool(world.options.require_omniglove))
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
            if seg["id"] == data.HUB_STORY and world.options.require_omniglove:
                add_rule(done, lambda state: state.has(ITEMS["omniglove"].name, player))
        region.locations.append(done)

    late = before_finale()
    for info in LOCATIONS.values():
        if not included(world, info):
            continue
        parent = regions[info.segment] if info.segment else galaxy
        location = RiftApartLocation(player, info.name, info.id, parent)
        parent.locations.append(location)
        world.location_keys.append(info.key)

        if info.kind in LEVEL_KINDS and info.weapon and progressive(world):
            # the weapon's Progressive copies: the first gives it, each further one a level
            name = ITEMS[PROGRESSIVE_OF[info.weapon]].name
            add_rule(location, lambda state, name=name, weapon=info.weapon, level=info.level:
                     state.has(name, player, copies_for_level(world, weapon, level)))
        elif info.kind in LEVEL_KINDS:
            if info.weapon:
                add_rule(location, lambda state, name=ITEMS[info.weapon].name: state.has(name, player))
        else:
            names, events = requirement_names(info.requires, bool(world.options.require_omniglove))
            # Keep the Bazaar and the first observed bolt reachable. Until the other
            # pickups and shop unlocks are verified, never require them to find the glove.
            if (world.options.require_omniglove and info.segment == data.HUB_STORY
                    and info.key not in ("planet:nefarious_city", "goldbolt:01")):
                names.append(ITEMS["omniglove"].name)
            if world.options.arena_checks or world.independent_checks:
                # Five distinct challenges per cup. The game opens Silver on the second visit and
                # Gold after Viceron. Keep the original cup logic for older slots.
                if (info.kind == "arena" and info.amount > 5) or info.key in ("side:zurkies_silver", "side:zurkies_gold"):
                    events.extend(visit_event(v) for v in ("scarstu_1", "torren_1", "cordelion_1"))
                if (info.kind == "arena" and info.amount > 10) or info.key == "side:zurkies_gold":
                    events.extend(visit_event(v) for v in ("scarstu_2", "viceron_1"))
            if info.segment is None:
                events += late      # found somewhere in the galaxy: only certain once everything is open
            needed = sorted(set(names) | set(events))
            if needed:
                add_rule(location, lambda state, needed=needed: state.has_all(needed, player))

        if excluded(info, bool(world.options.arena_checks)):
            location.progress_type = LocationProgressType.EXCLUDED
        elif info.kind == "weapon_level" and progressive(world):
            # as in the Ratchet & Clank 3 world: a level can hold another of your weapons' levels (level one weapon
            # to unlock the next), but nothing else anyone needs, so no other progress ever waits for a grind
            add_item_rule(location, lambda item: not item.advancement or (item.player == player
                                                                          and item.name in PROGRESSIVE_NAMES))
        elif (non_progression(info, world.independent_checks) or info.segment == FINALE
              or (info.kind == "vendor" and info.price > world.options.shop_progression_max_price.value)):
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
