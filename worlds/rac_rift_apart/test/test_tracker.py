"""World 0.3.0: Universal Tracker support and weapon XP filler.

Universal Tracker connects to a slot, takes its slot data, and generates the slot again on its own (an empty YAML, a
different seed) with that slot data in multiworld.re_gen_passthrough and multiworld.generation_is_fake set. These tests
do the same and check that the tracker's copy has the slot's locations, and that every location is in logic for the
same items in both.
"""

import json
from random import Random

from BaseClasses import CollectionState, MultiWorld
from test.general import setup_multiworld
from worlds.AutoWorld import call_all

from . import RiftApartTestBase
from .. import RiftApartWorld, data
from ..items import GAME_NAME, ITEM_GROUPS, ITEM_ID_TO_KEY

TRACKER_STEPS = ("generate_early", "create_regions", "create_items", "set_rules", "connect_entrances", "generate_basic")


def tracker_copy(slot_data: dict, seed: int = 4242) -> MultiWorld:
    """The slot as Universal Tracker regenerates it: default options, the slot data passed through."""
    multiworld = setup_multiworld(RiftApartWorld, steps=(), seed=seed)
    multiworld.generation_is_fake = True
    multiworld.re_gen_passthrough = {GAME_NAME: json.loads(json.dumps(slot_data))}    # as the server sends it
    for step in TRACKER_STEPS:
        call_all(multiworld, step)
    return multiworld


def reachable(multiworld: MultiWorld, item_names: list[str]) -> set[str]:
    """The locations in logic with exactly these items (Universal Tracker drops the copy's own starting items)."""
    multiworld.precollected_items[1] = []
    state = CollectionState(multiworld)
    for name in item_names:
        state.collect(multiworld.create_item(name, 1), True)
    return {loc.name for loc in multiworld.get_reachable_locations(state, 1)}


class TrackerTest(RiftApartTestBase):
    """Checks a slot made with `options` against its Universal Tracker copy."""
    __test__ = False

    def setUp(self) -> None:
        super().setUp()
        self.slot_data = self.world.fill_slot_data()
        self.copy = tracker_copy(self.slot_data)
        self.copy_world = self.copy.worlds[1]

    def test_same_options(self) -> None:
        for name in self.world.options_dataclass.type_hints:
            if name in self.slot_data:
                self.assertEqual(getattr(self.world.options, name).value, getattr(self.copy_world.options, name).value,
                                 name)
        self.assertEqual(self.world.progressive_steps, self.copy_world.progressive_steps)

    def test_same_locations(self) -> None:
        mine = {loc.name for loc in self.multiworld.get_locations(self.player)}
        self.assertEqual(mine, {loc.name for loc in self.copy.get_locations(1)})

    def test_same_logic(self) -> None:
        """For the slot's own items, in random amounts: the same locations are in logic in both."""
        items = [item.name for item in self.multiworld.itempool if item.player == self.player] + \
                [item.name for item in self.multiworld.precollected_items[self.player]]
        random = Random(7)
        for amount in (0, 5, 15, 30, 60, len(items)):
            some = random.sample(items, min(amount, len(items)))
            self.assertEqual(reachable(self.multiworld, some), reachable(self.copy, some), f"{amount} items")

    def test_pool_fills_the_locations(self) -> None:
        """The copy's pool is cut to its locations, never an error: it only needs the locations and their rules."""
        mine = [item for item in self.multiworld.itempool if item.player == self.player]
        self.assertEqual(len(self.copy.itempool), len(mine))


class TestTrackerDefaults(TrackerTest):
    __test__ = True


class TestTrackerLevels(TrackerTest):
    __test__ = True
    options = {"weapon_level_checks": "up_to_level_4", "hero_level_checks": 10, "goal": "gold_bolts",
               "gold_bolts_required": 15, "starting_weapons": 4, "extra_starting_coordinates": 3}


class TestTrackerBattleplex(TrackerTest):
    __test__ = True
    options = {"story_objective_checks": True, "arena_checks": True,
               "shuffle_hoverboots": False, "shuffle_map_o_matic": True}


class TestTrackerProgressive(TrackerTest):
    __test__ = True
    options = {"progressive_weapons": "manual_leveling", "weapon_level_checks": "up_to_level_5"}


class TestTrackerProgressiveCrowded(TrackerTest):
    """The slot ended up with fewer Progressive copies than its options give: the tracker takes the slot's count."""
    __test__ = True
    options = {"progressive_weapons": "manual_leveling", "weapon_level_checks": "up_to_level_3",
               "armor_pods": False, "collectibles": False}

    def test_steps_came_from_the_slot(self) -> None:
        self.assertLess(self.world.progressive_steps, 6)
        self.assertEqual(self.world.progressive_steps, self.copy_world.progressive_steps)


class TestTrackerOlderSlot(RiftApartTestBase):
    """Tracker regeneration also supports slots from before each option existed."""
    options = {"weapon_level_checks": "up_to_level_2"}

    def test_old_slots_start_with_both_gadgets(self) -> None:
        copy = tracker_copy({"world_version": "0.4.5"})
        self.assertTrue({"hoverboots", "map_o_matic"} <= set(copy.worlds[1].starting_keys))
        self.assertFalse(any(k.startswith(("arena:", "objective:")) for k in copy.worlds[1].location_keys))

    def test_older_slot_data(self) -> None:
        slot_data = self.world.fill_slot_data()
        for key in ("starting_weapons", "extra_starting_coordinates", "bolts_percent", "weapon_xp_percent"):
            del slot_data[key]
        slot_data["world_version"] = "0.2.0"
        copy = tracker_copy(slot_data)
        self.assertEqual({loc.name for loc in self.multiworld.get_locations(self.player)},
                         {loc.name for loc in copy.get_locations(1)})


class TestTrackerHooks(RiftApartTestBase):
    def test_hooks(self) -> None:
        self.assertTrue(RiftApartWorld.ut_can_gen_without_yaml)
        self.assertIsInstance(RiftApartWorld.__dict__["interpret_slot_data"], staticmethod)
        self.assertEqual(RiftApartWorld.interpret_slot_data({"goal": "gold_bolts"}), {"goal": "gold_bolts"})

    def test_normal_generation_ignores_tracker_paths(self) -> None:
        self.assertFalse(getattr(self.multiworld, "generation_is_fake", False))
        self.assertEqual(self.world.tracker_steps, 0)


# ---------------------------------------------------------------------------------------------- weapon XP filler
def filler_names(test: RiftApartTestBase) -> list[str]:
    filler = {data.ITEMS[k]["name"] for k in data.ITEMS if data.ITEMS[k]["category"] == "filler"}
    return [item.name for item in test.multiworld.itempool if item.player == test.player and item.name in filler]


class TestRaritaniumFiller(RiftApartTestBase):
    options = {"bolts_percent": 0, "weapon_xp_percent": 0}

    def test_new_rooms_only_generate_small_packs(self) -> None:
        rewards = {"5 Raritanium", "10 Raritanium", "15 Raritanium"}
        self.assertEqual(ITEM_GROUPS["Raritanium"], rewards)
        names = filler_names(self)
        self.assertTrue(names)
        self.assertLessEqual(set(names), rewards)
        self.assertEqual({self.world.get_filler_item_name() for _ in range(100)}, rewards)

    def test_existing_ids_keep_their_original_amounts(self) -> None:
        for code, amount in [(1379991641, 50), (1379991642, 150), (1379991643, 300)]:
            self.assertEqual(ITEM_ID_TO_KEY[code], f"filler:raritanium:{amount}")
            self.assertEqual(self.world.create_item(f"{amount} Raritanium").code, code)


class TestNoWeaponXPByDefault(RiftApartTestBase):
    def test_no_xp(self) -> None:
        self.assertTrue(filler_names(self))
        self.assertFalse(set(filler_names(self)) & ITEM_GROUPS["Weapon XP"])


class TestWeaponXPFiller(RiftApartTestBase):
    options = {"weapon_xp_percent": 100}

    def test_all_filler_is_xp(self) -> None:
        names = filler_names(self)
        self.assertTrue(names)
        self.assertLessEqual(set(names), ITEM_GROUPS["Weapon XP"])
        self.assertEqual(self.world.fill_slot_data()["weapon_xp_percent"], 100)

    def test_xp_is_filler(self) -> None:
        for name in ITEM_GROUPS["Weapon XP"]:
            self.assertTrue(self.world.create_item(name).filler, name)


class TestWeaponXPFillerShare(RiftApartTestBase):
    options = {"weapon_xp_percent": 50, "hero_level_checks": 19}

    def test_some_of_each(self) -> None:
        names = filler_names(self)
        xp = [n for n in names if n in ITEM_GROUPS["Weapon XP"]]
        self.assertTrue(0 < len(xp) < len(names))


class TestWeaponXPWithProgressive(RiftApartTestBase):
    """Progressive weapons hold XP back at their caps, so the option is ignored there."""
    options = {"weapon_xp_percent": 100, "progressive_weapons": "manual_leveling", "hero_level_checks": 19}

    def test_no_xp(self) -> None:
        self.assertTrue(filler_names(self))
        self.assertFalse(set(filler_names(self)) & ITEM_GROUPS["Weapon XP"])
