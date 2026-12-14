"""World 0.2.0: level-up checks, multipliers and progressive weapons."""

from collections import Counter

from BaseClasses import CollectionState, ItemClassification, LocationProgressType

from . import RiftApartTestBase
from .. import WORLD_VERSION, data
from ..items import ITEMS, MAX_LEVEL, PROGRESSIVE_OF, copies_for_level, full_steps, steps, weapon_keys
from ..locations import LOCATIONS


def pool_counts(test: RiftApartTestBase) -> Counter:
    return Counter(item.name for item in test.multiworld.itempool if item.player == test.player)


def start_counts(test: RiftApartTestBase) -> Counter:
    return Counter(item.name for item in test.multiworld.precollected_items[test.player])


def location_names(test: RiftApartTestBase) -> set[str]:
    return {loc.name for loc in test.multiworld.get_locations(test.player)}


class TestNoLevelChecksByDefault(RiftApartTestBase):
    def test_no_level_locations(self) -> None:
        names = location_names(self)
        for info in LOCATIONS.values():
            if info.kind in ("weapon_level", "hero_level"):
                self.assertNotIn(info.name, names)

    def test_slot_data_defaults(self) -> None:
        slot = self.world.fill_slot_data()
        self.assertEqual(slot["world_version"], WORLD_VERSION)
        for key in ("bolt_multiplier", "raritanium_multiplier", "weapon_xp_multiplier", "hero_xp_multiplier"):
            self.assertEqual(slot[key], 1)
        self.assertEqual(slot["progressive_weapons"], 0)
        self.assertEqual(slot["progressive_steps"], {})


class TestWeaponLevels(RiftApartTestBase):
    options = {"weapon_level_checks": "up_to_level_3", "starting_weapons": 0}

    def test_levels_up_to_the_option(self) -> None:
        names = location_names(self)
        for weapon in weapon_keys(self.world):
            short = weapon.split(":", 1)[1]
            for level in (2, 3):
                self.assertIn(LOCATIONS[f"weaponlevel:{short}:{level}"].name, names)
            self.assertNotIn(LOCATIONS[f"weaponlevel:{short}:4"].name, names)
        # restored weapons are off: their levels are not locations
        for key, value in data.ITEMS.items():
            if value["category"] == "weapon" and value.get("acquisition") == "arsenal_restored":
                self.assertNotIn(LOCATIONS[f"weaponlevel:{key.split(':', 1)[1]}:2"].name, names)

    def test_level_needs_the_weapon(self) -> None:
        for weapon in weapon_keys(self.world):
            name = ITEMS[weapon].name
            state = CollectionState(self.multiworld)
            level = self.multiworld.get_location(f"{name}: Level 3", self.player)
            self.assertFalse(level.can_reach(state), name)
            state.collect(self.world.create_item(name), True)
            self.assertTrue(level.can_reach(state), name)

    def test_weapons_with_level_checks_are_progression(self) -> None:
        for item in self.multiworld.itempool:
            if item.player == self.player and item.code is not None:
                key = next(k for k, v in data.ITEMS.items() if v["id"] == item.code)
                if data.ITEMS[key]["category"] == "weapon":
                    self.assertTrue(item.advancement, item.name)

    def test_levels_never_hold_progression(self) -> None:
        for loc in self.multiworld.get_locations(self.player):
            if loc.name.endswith(tuple(f": Level {n}" for n in range(2, 6))) and loc.item:
                self.assertFalse(loc.item.advancement, loc.name)


class TestHeroLevels(RiftApartTestBase):
    options = {"hero_level_checks": 19, "weapon_level_checks": "up_to_level_5"}

    def test_hero_levels_hold_filler(self) -> None:
        for level in range(2, 21):
            loc = self.multiworld.get_location(f"Hero Level {level}", self.player)
            self.assertEqual(loc.progress_type, LocationProgressType.EXCLUDED)


class TestMultipliers(RiftApartTestBase):
    options = {"bolt_multiplier": 3, "raritanium_multiplier": 2, "weapon_xp_multiplier": 5, "hero_xp_multiplier": 10}
    run_default_tests = False

    def test_slot_data(self) -> None:
        slot = self.world.fill_slot_data()
        self.assertEqual((slot["bolt_multiplier"], slot["raritanium_multiplier"], slot["weapon_xp_multiplier"],
                          slot["hero_xp_multiplier"]), (3, 2, 5, 10))


class TestProgressive(RiftApartTestBase):
    options = {"progressive_weapons": "manual_leveling"}

    def test_crowded_pool_still_contains_all_robot_disguise_pieces(self) -> None:
        for part in data.ROBOT_DISGUISE:
            self.assertEqual(pool_counts(self)[ITEMS["armor:" + part].name], 1)

    def test_no_plain_weapons_or_omega(self) -> None:
        for item in self.multiworld.itempool:
            if item.player == self.player and item.code is not None:
                category = data.ITEMS[next(k for k, v in data.ITEMS.items() if v["id"] == item.code)]["category"]
                self.assertNotIn(category, ("weapon", "omega"), item.name)

    def test_every_weapon_has_its_copies(self) -> None:
        pool, start = pool_counts(self), start_counts(self)
        for weapon in weapon_keys(self.world):
            name = ITEMS[PROGRESSIVE_OF[weapon]].name
            self.assertEqual(pool[name] + start[name], steps(self.world, weapon), name)
            self.assertLessEqual(steps(self.world, weapon), full_steps(self.world, weapon))

    def test_random_weapons_are_the_only_starting_copies(self) -> None:
        start = start_counts(self)
        weapons = self.world.item_name_groups["Progressive Weapons"]
        self.assertEqual(sum(start[name] for name in weapons), self.world.options.starting_weapons.value)

    def test_slot_data(self) -> None:
        slot = self.world.fill_slot_data()
        self.assertEqual(slot["progressive_weapons"], 1)
        self.assertEqual(set(slot["progressive_steps"]), set(weapon_keys(self.world)))

    def test_copies_are_useful_without_level_checks(self) -> None:
        for item in self.multiworld.itempool:
            if item.player == self.player and item.name.startswith("Progressive "):
                self.assertEqual(item.classification, ItemClassification.useful, item.name)


class TestProgressiveLevelChecks(RiftApartTestBase):
    """The Ratchet & Clank 3 way: each level check needs that many Progressive copies of its weapon."""
    options = {"progressive_weapons": "manual_leveling", "weapon_level_checks": "up_to_level_5",
               "starting_weapons": 0}

    def test_full_steps_fit(self) -> None:
        self.assertEqual(self.world.progressive_steps, MAX_LEVEL + 1)
        self.assertEqual(steps(self.world, "weapon:enforcer"), 6)      # 5 levels and its Omega upgrade

    def test_each_level_needs_one_more_copy(self) -> None:
        state = CollectionState(self.multiworld)
        for level in range(2, 6):
            loc = self.multiworld.get_location(f"Enforcer: Level {level}", self.player)
            for _ in range(state.count("Progressive Enforcer", self.player), level - 1):
                state.collect(self.world.create_item("Progressive Enforcer"), True)
            self.assertFalse(loc.can_reach(state), f"level {level} with {level - 1} copies")
            state.collect(self.world.create_item("Progressive Enforcer"), True)
            self.assertTrue(loc.can_reach(state), f"level {level} with {level} copies")

    def test_burst_pistol_needs_both_copies_for_level_two(self) -> None:
        name = "Progressive Burst Pistol"
        self.assertEqual(start_counts(self)[name], 0)
        self.assertEqual(pool_counts(self)[name], steps(self.world, "weapon:burst_pistol"))
        state = CollectionState(self.multiworld)
        level = self.multiworld.get_location("Burst Pistol: Level 2", self.player)
        self.assertFalse(level.can_reach(state))
        state.collect(self.world.create_item(name), True)
        self.assertFalse(level.can_reach(state))
        state.collect(self.world.create_item(name), True)
        self.assertTrue(level.can_reach(state))

    def test_levels_hold_only_progressive_weapons_of_progression(self) -> None:
        for loc in self.multiworld.get_locations(self.player):
            if loc.name.endswith(tuple(f": Level {n}" for n in range(2, 6))) and loc.item and loc.item.advancement:
                self.assertEqual(loc.item.player, self.player, loc.name)
                self.assertTrue(loc.item.name.startswith("Progressive "), f"{loc.name}: {loc.item.name}")

    def test_needed_copies_are_progression(self) -> None:
        pool, start = Counter(), start_counts(self)
        for item in self.multiworld.itempool:
            if item.player == self.player and item.name.startswith("Progressive ") and item.advancement:
                pool[item.name] += 1
        for weapon in weapon_keys(self.world):
            name = ITEMS[PROGRESSIVE_OF[weapon]].name
            self.assertGreaterEqual(pool[name] + start[name], copies_for_level(self.world, weapon, 5), name)


class TestProgressiveCrowded(RiftApartTestBase):
    """Far more copies than locations: level steps are merged (the last copy lifts the rest) until the pool fits."""
    options = {"progressive_weapons": "manual_leveling", "armor_pods": False, "collectibles": False,
               "arsenal_restored_weapons": True, "starting_weapons": 0}

    def test_steps_merged(self) -> None:
        self.assertLess(self.world.progressive_steps, MAX_LEVEL + 1)
        self.assertGreaterEqual(self.world.progressive_steps, 1)
        self.assertLessEqual(sum(1 for i in self.multiworld.itempool if i.player == self.player),
                             len(self.world.location_keys))
