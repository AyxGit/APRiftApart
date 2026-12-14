"""Ratchet & Clank: Rift Apart (PC) for Archipelago, built on the RatchetRA randomizer."""

from __future__ import annotations

from typing import Any, ClassVar

from BaseClasses import Item, ItemClassification, Tutorial
from Options import OptionError
from worlds.AutoWorld import WebWorld, World
from worlds.LauncherComponents import Component, Type, components, launch

from . import data
from .items import (GAME_NAME, ITEM_GROUPS, ITEM_NAME_TO_ID, ITEMS, ITEMS_BY_NAME, MAX_LEVEL,
                    PROGRESSIVE_OF, RiftApartItem, classification, copies_for_level, item_pool_keys, pick_filler,
                    progressive, steps, weapon_keys)
from .locations import LOCATION_GROUPS, LOCATION_NAME_TO_ID, LOCATIONS, SEGMENTS, excluded
from .options import RiftApartOptions
from .regions import create_regions, set_completion

WORLD_VERSION = "0.4.10"


def launch_client(*args: str) -> None:
    from .client import launch as launch_rift_apart_client
    launch(launch_rift_apart_client, name="RiftApartClient", args=args)


components.append(Component("Ratchet & Clank: Rift Apart Client", func=launch_client,
                            component_type=Type.CLIENT))


class RiftApartWeb(WebWorld):
    theme = "partyTime"
    tutorials = [Tutorial(
        "Multiworld Setup Guide",
        "Setting up Ratchet & Clank: Rift Apart (PC) with RatchetRA for Archipelago.",
        "English",
        "setup_en.md",
        "setup/en",
        ["APRiftApart contributors"],
    )]


class RiftApartWorld(World):
    """Ratchet and Clank chase Emperor Nefarious across dimensions, now with Rivet and Kit. Weapons, gadgets, armor
    and every planet's Coordinates are shuffled across Gold Bolts, story missions, side activities and armor pods.
    Needs the PC version and the RatchetRA randomizer."""

    game = GAME_NAME
    web = RiftApartWeb()
    options_dataclass = RiftApartOptions
    options: RiftApartOptions
    topology_present = True
    origin_region_name = "Menu"

    item_name_to_id: ClassVar[dict[str, int]] = ITEM_NAME_TO_ID
    location_name_to_id: ClassVar[dict[str, int]] = LOCATION_NAME_TO_ID
    item_name_groups = ITEM_GROUPS
    location_name_groups = LOCATION_GROUPS
    # Universal Tracker regenerates this slot from its slot data alone (see apply_tracker_slot_data)
    ut_can_gen_without_yaml = True

    def __init__(self, multiworld, player: int) -> None:
        super().__init__(multiworld, player)
        self.location_keys: list[str] = []
        self.independent_checks = True
        self.robot_disguise = True
        self.starting_keys: list[str] = []
        self.progressive_steps = 0         # copies of each Progressive weapon (progressive_weapons); see items.steps
        self.tracker_steps = 0             # under Universal Tracker: the real slot's progressive_steps

    # ------------------------------------------------------------------ Universal Tracker
    @staticmethod
    def interpret_slot_data(slot_data: dict[str, Any]) -> dict[str, Any]:
        """Universal Tracker: regenerate with the slot data (it comes back in multiworld.re_gen_passthrough)."""
        return slot_data

    def apply_tracker_slot_data(self) -> None:
        """Under Universal Tracker, take the real slot's options, and the Progressive step count it ended up with
        (fewer when its pool was crowded). Slot data of an older world version keeps the defaults of what it lacks,
        which are that version's behaviour."""
        slot_data = (getattr(self.multiworld, "re_gen_passthrough", None) or {}).get(self.game)
        if not slot_data:
            return
        self.independent_checks = bool(slot_data.get("independent_checks", False))
        self.robot_disguise = bool(slot_data.get("robot_disguise", False))
        # Earlier versions always precollected both gadgets, including Hoverboots.
        if "shuffle_hoverboots" not in slot_data:
            self.options.shuffle_hoverboots = self.options_dataclass.type_hints["shuffle_hoverboots"].from_any(False)
        for name, option_type in self.options_dataclass.type_hints.items():
            if name in slot_data:
                setattr(self.options, name, option_type.from_any(slot_data[name]))
        self.tracker_steps = max((slot_data.get("progressive_steps") or {}).values(), default=0)

    # ------------------------------------------------------------------ generation
    def generate_early(self) -> None:
        self.apply_tracker_slot_data()
        start = [f"access:{SEGMENTS[seg]['planet']}" for seg in data.HUB_START]
        if not self.options.shuffle_hoverboots:
            start.append("hoverboots")
        if not self.options.shuffle_map_o_matic:
            start.append("map_o_matic")

        locked = [key for key, value in data.ITEMS.items()
                  if value["category"] == "coordinates" and key not in start]
        self.random.shuffle(locked)
        start += locked[:self.options.extra_starting_coordinates.value]

        weapons = weapon_keys(self)
        self.random.shuffle(weapons)
        start += weapons[:self.options.starting_weapons.value]

        if progressive(self):
            self.progressive_steps = MAX_LEVEL + 1
            start = [PROGRESSIVE_OF.get(key, key) for key in start]

        self.starting_keys = list(dict.fromkeys(start))
        for key in self.starting_keys:
            self.multiworld.push_precollected(self.create_item(ITEMS[key].name))

    def create_regions(self) -> None:
        create_regions(self)

    def make_pool(self, armor: list[str]) -> list[str]:
        """The pool for this slot's options and progressive_steps, minus what it starts with and the armor dropped."""
        pool = item_pool_keys(self)
        for key in self.starting_keys + armor:
            if key in pool:
                pool.remove(key)        # one copy: a Progressive weapon you start with keeps its other copies
        return pool

    def create_items(self) -> None:
        room = len(self.location_keys)
        # locations that only take filler (Spybots, Lorbs, hero levels) need that much filler in the pool
        filler_only = sum(1 for key in self.location_keys if excluded(LOCATIONS[key], bool(self.options.arena_checks)))

        def fits(keys: list[str]) -> bool:
            filler = sum(1 for key in keys if classification(key) == ItemClassification.filler) + room - len(keys)
            return len(keys) <= room and filler >= filler_only

        # too many items for the locations this slot has: drop the least important first. Armor pieces first, then
        # Omega upgrades, or, with progressive weapons, level steps (the last copy then lifts the cap further).
        # The three new pods reserve space for their corresponding pieces,
        # even if the slot has to reduce Progressive copies or Omega upgrades.
        armor = [key for key in item_pool_keys(self) if data.ITEMS[key]["category"] == "armor"
                 and key.removeprefix("armor:") not in data.ROBOT_DISGUISE]
        self.random.shuffle(armor)
        dropped: list[str] = []
        pool = self.make_pool(dropped)
        while not fits(pool) and armor:
            dropped.append(armor.pop())
            pool = self.make_pool(dropped)
        if progressive(self):
            while not fits(pool) and self.progressive_steps > 1:
                self.progressive_steps -= 1
                pool = self.make_pool(dropped)
        else:
            omega = [key for key in pool if data.ITEMS[key]["category"] == "omega"]
            self.random.shuffle(omega)
            while not fits(pool) and omega:
                pool.remove(omega.pop())
        if self.tracker_steps:
            self.progressive_steps = self.tracker_steps
            pool = self.make_pool(dropped)
        if getattr(self.multiworld, "generation_is_fake", False):
            pool = pool[:room]          # Universal Tracker only needs the locations and their rules
        elif len(pool) > room:
            raise OptionError(f"{self.player_name}: {len(pool)} items do not fit in {room} locations; turn on "
                              f"armor_pods, collectibles or weapon_level_checks, or turn off arsenal_restored_weapons")
        elif not fits(pool):
            raise OptionError(f"{self.player_name}: {filler_only} locations only take filler, but too few filler "
                              f"items fit; lower hero_level_checks or turn off collectibles")

        items = [self.create_item(ITEMS[key].name) for key in pool]
        if progressive(self):
            self.mark_progressive_copies(items)
        items += [self.create_item(ITEMS[pick_filler(self)].name) for _ in range(room - len(pool))]
        self.multiworld.itempool += items

    def level_check_copies(self, weapon: str) -> int:
        """Progressive copies of a weapon that some level check of this slot needs (they must be progression)."""
        top = self.options.weapon_level_checks.value
        if top <= 1 or weapon not in weapon_keys(self):
            return 0
        return copies_for_level(self, weapon, top)

    def mark_progressive_copies(self, items: list[Item]) -> None:
        """Copies a level check needs are progression, the others useful. Copies you start with count first."""
        for weapon, key in PROGRESSIVE_OF.items():
            name = ITEMS[key].name
            needed = self.level_check_copies(weapon) - self.starting_keys.count(key)
            for item in items:
                if item.name == name:
                    item.classification = ItemClassification.progression if needed > 0 else ItemClassification.useful
                    needed -= 1

    def set_rules(self) -> None:
        set_completion(self)

    def create_item(self, name: str) -> Item:
        info = ITEMS_BY_NAME[name]
        kind = classification(info.key)
        if info.category == "progressive_weapon" and self.level_check_copies(data.ITEMS[info.key]["weapon"]):
            kind = ItemClassification.progression   # a copy you start with, or one made outside the pool
        elif info.category == "weapon" and self.level_check_copies(info.key):
            kind = ItemClassification.progression   # its level checks need it
        return RiftApartItem(name, kind, info.id, self.player)

    def get_filler_item_name(self) -> str:
        return ITEMS[pick_filler(self)].name

    def fill_slot_data(self) -> dict[str, Any]:
        return {
            "world_version": WORLD_VERSION,
            "ratchetra_kit": data.RATCHETRA_KIT,
            "goal": self.options.goal.current_key,
            "gold_bolts_required": self.options.gold_bolts_required.value,
            "starting_weapons": self.options.starting_weapons.value,
            "extra_starting_coordinates": self.options.extra_starting_coordinates.value,
            "bolts_percent": self.options.bolts_percent.value,
            "weapon_xp_percent": self.options.weapon_xp_percent.value,
            "omega_weapons": bool(self.options.omega_weapons),
            "arsenal_restored_weapons": bool(self.options.arsenal_restored_weapons),
            "armor_pods": bool(self.options.armor_pods),
            "robot_disguise": self.robot_disguise and bool(self.options.armor_pods),
            "collectibles": bool(self.options.collectibles),
            "shuffle_hoverboots": bool(self.options.shuffle_hoverboots),
            "shuffle_map_o_matic": bool(self.options.shuffle_map_o_matic),
            "require_omniglove": bool(self.options.require_omniglove),
            "story_objective_checks": bool(self.options.story_objective_checks),
            "arena_checks": bool(self.options.arena_checks),
            "independent_checks": self.independent_checks,
            "shop_checks": bool(self.options.shop_checks),
            "shop_progression_max_price": self.options.shop_progression_max_price.value,
            "death_link": bool(self.options.death_link),
            "weapon_level_checks": self.options.weapon_level_checks.value,
            "hero_level_checks": self.options.hero_level_checks.value,
            "raritanium_checks": self.options.raritanium_checks.value,
            "progressive_weapons": self.options.progressive_weapons.value,
            # Progressive copies of each weapon ("weapon:enforcer" -> 6): copy k < steps caps it at level k
            "progressive_steps": {weapon: steps(self, weapon) for weapon in weapon_keys(self)}
            if progressive(self) else {},
            "bolt_multiplier": self.options.bolt_multiplier.value,
            "raritanium_multiplier": self.options.raritanium_multiplier.value,
            "weapon_xp_multiplier": self.options.weapon_xp_multiplier.value,
            "hero_xp_multiplier": self.options.hero_xp_multiplier.value,
        }
