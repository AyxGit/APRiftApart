"""Ratchet & Clank: Rift Apart (PC) for Archipelago, built on the RatchetRA randomizer."""

from __future__ import annotations

from typing import Any, ClassVar

from BaseClasses import Item, Tutorial
from Options import OptionError
from worlds.AutoWorld import WebWorld, World
from worlds.LauncherComponents import Component, Type, components, launch

from . import data
from .items import (DUD_ITEMS, GAME_NAME, ITEM_GROUPS, ITEM_NAME_TO_ID, ITEMS, ITEMS_BY_NAME, RiftApartItem,
                    classification, item_pool_keys, pick_filler, weapon_keys)
from .locations import LOCATION_GROUPS, LOCATION_NAME_TO_ID, SEGMENTS
from .options import RiftApartOptions
from .regions import create_regions, set_completion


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

    def __init__(self, multiworld, player: int) -> None:
        super().__init__(multiworld, player)
        self.location_keys: list[str] = []
        self.starting_keys: list[str] = []

    # ------------------------------------------------------------------ generation
    def generate_early(self) -> None:
        start = [f"access:{SEGMENTS[seg]['planet']}" for seg in data.HUB_START]
        start += list(data.ALWAYS_START)

        locked = [key for key, value in data.ITEMS.items()
                  if value["category"] == "coordinates" and key not in start]
        self.random.shuffle(locked)
        start += locked[:self.options.extra_starting_coordinates.value]

        weapons = [key for key in weapon_keys(self) if key not in DUD_ITEMS]
        self.random.shuffle(weapons)
        start += weapons[:self.options.starting_weapons.value]

        self.starting_keys = list(dict.fromkeys(start))
        for key in self.starting_keys:
            self.multiworld.push_precollected(self.create_item(ITEMS[key].name))

    def create_regions(self) -> None:
        create_regions(self)

    def create_items(self) -> None:
        pool = [key for key in item_pool_keys(self) if key not in self.starting_keys]
        room = len(self.location_keys)

        if len(pool) > room:
            # too many items for the locations this slot has: drop the least important first
            for category in ("armor", "omega"):
                spare = [key for key in pool if data.ITEMS[key]["category"] == category]
                self.random.shuffle(spare)
                while len(pool) > room and spare:
                    pool.remove(spare.pop())
            if len(pool) > room:
                raise OptionError(f"{self.player_name}: {len(pool)} items do not fit in {room} locations; "
                                  f"turn on armor_pods or collectibles, or turn off arsenal_restored_weapons")

        items = [self.create_item(ITEMS[key].name) for key in pool]
        items += [self.create_item(ITEMS[pick_filler(self)].name) for _ in range(room - len(pool))]
        self.multiworld.itempool += items

    def set_rules(self) -> None:
        set_completion(self)

    def create_item(self, name: str) -> Item:
        info = ITEMS_BY_NAME[name]
        return RiftApartItem(name, classification(info.key), info.id, self.player)

    def get_filler_item_name(self) -> str:
        return ITEMS[pick_filler(self)].name

    def fill_slot_data(self) -> dict[str, Any]:
        return {
            "world_version": "0.1.0",
            "ratchetra_kit": data.RATCHETRA_KIT,
            "goal": self.options.goal.current_key,
            "gold_bolts_required": self.options.gold_bolts_required.value,
            "omega_weapons": bool(self.options.omega_weapons),
            "arsenal_restored_weapons": bool(self.options.arsenal_restored_weapons),
            "armor_pods": bool(self.options.armor_pods),
            "collectibles": bool(self.options.collectibles),
        }
