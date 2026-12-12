from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from BaseClasses import Item, ItemClassification

from . import data

if TYPE_CHECKING:
    from . import RiftApartWorld

GAME_NAME = "Ratchet & Clank: Rift Apart"


class RiftApartItem(Item):
    game = GAME_NAME


class ItemInfo(NamedTuple):
    key: str            # RatchetRA's item key, e.g. "weapon:enforcer" or "access:savali"
    name: str
    id: int
    category: str


ITEMS: dict[str, ItemInfo] = {
    key: ItemInfo(key, value["name"], value["id"], value["category"]) for key, value in data.ITEMS.items()
}
ITEMS_BY_NAME: dict[str, ItemInfo] = {info.name: info for info in ITEMS.values()}
ITEM_NAME_TO_ID: dict[str, int] = {info.name: info.id for info in ITEMS.values()}
ITEM_ID_TO_KEY: dict[int, str] = {info.id: info.key for info in ITEMS.values()}

# Gadgets some location needs; only these are progression.
GATING_GADGETS = {req for loc in data.LOCATIONS.values() for req in loc["requires"]
                  if data.ITEMS.get(req, {}).get("category") == "gadget"}

# The prologue hands out a Burst Pistol whatever happens, so finding another adds nothing.
DUD_ITEMS = {"weapon:burst_pistol"}

FILLER_KEYS = [key for key, value in data.ITEMS.items() if value["category"] == "filler"]

ITEM_GROUPS: dict[str, set[str]] = {
    "Coordinates": {i.name for i in ITEMS.values() if i.category == "coordinates"},
    "Weapons": {i.name for i in ITEMS.values() if i.category == "weapon"},
    "Omega Weapons": {i.name for i in ITEMS.values() if i.category == "omega"},
    "Gadgets": {i.name for i in ITEMS.values() if i.category == "gadget"},
    "Armor": {i.name for i in ITEMS.values() if i.category == "armor"},
    "Bolts": {i.name for i in ITEMS.values() if i.key.startswith("filler:bolts:")},
    "Raritanium": {i.name for i in ITEMS.values() if i.key.startswith("filler:raritanium:")},
}


def classification(key: str) -> ItemClassification:
    category = data.ITEMS[key]["category"]
    if category == "coordinates":
        return ItemClassification.progression
    if category == "gadget":
        return ItemClassification.progression if key in GATING_GADGETS else ItemClassification.useful
    if category in ("weapon", "omega"):
        return ItemClassification.filler if key in DUD_ITEMS else ItemClassification.useful
    return ItemClassification.filler


def weapon_keys(world: RiftApartWorld) -> list[str]:
    allowed = {"pool", "reward"}
    if world.options.arsenal_restored_weapons:
        allowed.add("arsenal_restored")
    return [key for key, value in data.ITEMS.items()
            if value["category"] == "weapon" and value.get("acquisition") in allowed]


def item_pool_keys(world: RiftApartWorld) -> list[str]:
    """Every item key this slot puts in the pool, before filler and before anything is started with."""
    keys: list[str] = []
    keys += [key for key, value in data.ITEMS.items() if value["category"] == "coordinates"]
    keys += [key for key, value in data.ITEMS.items()
             if value["category"] == "gadget" and key not in data.ALWAYS_START]
    keys += weapon_keys(world)
    if world.options.omega_weapons:
        keys += [key for key, value in data.ITEMS.items() if value["category"] == "omega"
                 and value["weapon"] in weapon_keys(world)]
    if world.options.armor_pods:
        keys += [key for key, value in data.ITEMS.items() if value["category"] == "armor"]
    return keys


def pick_filler(world: RiftApartWorld) -> str:
    """A random currency filler key, Bolts or Raritanium as bolts_percent says."""
    bolts = [k for k in FILLER_KEYS if k.startswith("filler:bolts:")]
    raritanium = [k for k in FILLER_KEYS if k.startswith("filler:raritanium:")]
    if world.random.randrange(100) < world.options.bolts_percent:
        return world.random.choice(bolts)
    return world.random.choice(raritanium)
