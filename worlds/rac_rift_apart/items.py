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

# Include whole-visit requirements as well as individual pickups.
GATING_GADGETS = {req for loc in (*data.SEGMENTS, *data.LOCATIONS.values()) for req in loc["requires"]
                  if data.ITEMS.get(req, {}).get("category") == "gadget"}

# Older rooms can still deliver the original amounts through ITEM_ID_TO_KEY.
LEGACY_RARITANIUM = {"filler:raritanium:50", "filler:raritanium:150", "filler:raritanium:300"}
FILLER_KEYS = [key for key, value in data.ITEMS.items()
               if value["category"] == "filler" and key not in LEGACY_RARITANIUM]

ITEM_GROUPS: dict[str, set[str]] = {
    "Coordinates": {i.name for i in ITEMS.values() if i.category == "coordinates"},
    "Weapons": {i.name for i in ITEMS.values() if i.category == "weapon"},
    "Omega Weapons": {i.name for i in ITEMS.values() if i.category == "omega"},
    "Progressive Weapons": {i.name for i in ITEMS.values() if i.category == "progressive_weapon"},
    "Gadgets": {i.name for i in ITEMS.values() if i.category == "gadget"},
    "Armor": {i.name for i in ITEMS.values() if i.category == "armor"},
    "Bolts": {i.name for i in ITEMS.values() if i.key.startswith("filler:bolts:")},
    "Raritanium": {ITEMS[k].name for k in FILLER_KEYS if k.startswith("filler:raritanium:")},
    "Weapon XP": {i.name for i in ITEMS.values() if i.key.startswith("filler:xp:")},
}


def classification(key: str) -> ItemClassification:
    category = data.ITEMS[key]["category"]
    if category == "coordinates":
        return ItemClassification.progression
    if category == "gadget":
        return ItemClassification.progression if key in GATING_GADGETS else ItemClassification.useful
    if category in ("weapon", "omega", "progressive_weapon"):
        return ItemClassification.useful       # level checks can promote weapons and progressive copies
    return ItemClassification.filler


# Progressive weapons: copy k (k < steps) lets the weapon reach level k; the last copy lifts the cap (level 5, or 10
# with its Omega upgrade). MAX_LEVEL is a weapon's cap without Omega.
MAX_LEVEL = 5
PROGRESSIVE_OF: dict[str, str] = {value["weapon"]: key for key, value in data.ITEMS.items()
                                  if value["category"] == "progressive_weapon"}


def progressive(world: RiftApartWorld) -> bool:
    return bool(world.options.progressive_weapons.value)


def full_steps(world: RiftApartWorld, weapon: str) -> int:
    """Copies of a weapon's Progressive item with no level merged: 5, and one more for its Omega upgrade."""
    has_omega = bool(world.options.omega_weapons) and data.ITEMS[PROGRESSIVE_OF[weapon]].get("omega") is not None
    return MAX_LEVEL + (1 if has_omega else 0)


def steps(world: RiftApartWorld, weapon: str) -> int:
    """Copies of a weapon's Progressive item in this slot (fewer when the pool is crowded: the last copy then lifts
    every level left at once)."""
    return max(1, min(world.progressive_steps, full_steps(world, weapon)))


def copies_for_level(world: RiftApartWorld, weapon: str, level: int) -> int:
    """Progressive copies a weapon needs before it can reach `level`."""
    return min(level, steps(world, weapon))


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
    # make_pool removes exactly one copy of each precollected gadget.
    keys += [key for key, value in data.ITEMS.items() if value["category"] == "gadget"]
    if progressive(world):
        for weapon in weapon_keys(world):
            keys += [PROGRESSIVE_OF[weapon]] * steps(world, weapon)
    else:
        keys += weapon_keys(world)
        if world.options.omega_weapons:
            keys += [key for key, value in data.ITEMS.items() if value["category"] == "omega"
                     and value["weapon"] in weapon_keys(world)]
    if world.options.armor_pods:
        keys += [key for key, value in data.ITEMS.items() if value["category"] == "armor"
                 and (world.robot_disguise or key.removeprefix("armor:") not in data.ROBOT_DISGUISE)]
    return keys


def pick_filler(world: RiftApartWorld) -> str:
    """A random filler key: weapon XP as weapon_xp_percent says (never with progressive weapons), then Bolts or
    Raritanium as bolts_percent says."""
    bolts = [k for k in FILLER_KEYS if k.startswith("filler:bolts:")]
    raritanium = [k for k in FILLER_KEYS if k.startswith("filler:raritanium:")]
    xp = [k for k in FILLER_KEYS if k.startswith("filler:xp:")]
    if not progressive(world) and world.random.randrange(100) < world.options.weapon_xp_percent:
        return world.random.choice(xp)
    if world.random.randrange(100) < world.options.bolts_percent:
        return world.random.choice(bolts)
    return world.random.choice(raritanium)
