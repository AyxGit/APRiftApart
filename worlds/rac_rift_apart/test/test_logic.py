from BaseClasses import CollectionState, LocationProgressType

from . import RiftApartTestBase
from .. import data
from ..locations import LOCATIONS, visit_event, visit_name


class TestDefaults(RiftApartTestBase):
    def test_independent_checks_do_not_gate_progression(self) -> None:
        from .test_tracker import tracker_copy

        slot = self.world.fill_slot_data()
        self.assertTrue(slot.pop("independent_checks"))
        keys = {v["key"] for v in data.STORY_STEPS.values()} | set(data.SIDE_MISSIONS.values())
        self.assertEqual(len(keys), 11)
        progression = self.world.create_item("Hoverboots")
        self.assertTrue(progression.advancement)
        for key in keys:
            location = self.world.get_location(LOCATIONS[key].name)
            self.assertTrue(location.progress_type == LocationProgressType.EXCLUDED
                            or not location.item_rule(progression), key)
        legacy = tracker_copy(slot).worlds[1]
        self.assertFalse(legacy.independent_checks)
        self.assertEqual(set(legacy.location_keys), set(self.world.location_keys))

    def fresh_state(self) -> CollectionState:
        """The starting items only: no events, no sweep."""
        return CollectionState(self.multiworld)

    def give(self, state: CollectionState, *names: str) -> None:
        for name in names:
            location = self.multiworld.get_location(f"Finish {name[:-len(' Complete')]}", self.player) \
                if name.endswith(" Complete") else None
            item = location.item if location else self.world.create_item(name)
            state.collect(item, True)

    def can_fly(self, state: CollectionState, seg: str) -> bool:
        return self.multiworld.get_entrance(f"Fly to {visit_name(seg)}", self.player).access_rule(state)

    def test_hub_start_is_open(self) -> None:
        """The prologue and Nefarious City are playable with the starting items alone."""
        state = self.fresh_state()
        for seg in ("corson_intro", "nefcity_1"):
            self.assertTrue(self.can_fly(state, seg), seg)

    def test_zurkies_waits_for_nefarious_city(self) -> None:
        """Generation keeps the city requirement until the early return works without manual help."""
        state = self.fresh_state()
        self.assertFalse(self.can_fly(state, "scarstu_1"))
        self.give(state, visit_event("nefcity_1"))
        self.assertTrue(self.can_fly(state, "scarstu_1"))

    def test_coordinates_open_planets(self) -> None:
        state = self.fresh_state()
        self.give(state, visit_event("nefcity_1"))
        self.assertFalse(self.can_fly(state, "savali_1"))
        self.give(state, "Coordinates: Savali")
        self.assertTrue(self.can_fly(state, "savali_1"))

    def test_viceron_needs_both_abilities(self) -> None:
        state = self.fresh_state()
        self.give(state, visit_event("nefcity_1"), "Coordinates: Viceron")
        self.assertFalse(self.can_fly(state, "viceron_1"))
        self.give(state, visit_event("torren_1"))
        self.assertTrue(self.can_fly(state, "viceron_1"))

    def test_finale_needs_every_visit(self) -> None:
        state = self.fresh_state()
        events = [visit_event(seg["id"]) for seg in data.SEGMENTS if seg["kind"] != "finale"]
        self.give(state, *events[:-1])
        self.assertFalse(self.can_fly(state, "finale"))
        self.give(state, events[-1])
        self.assertTrue(self.can_fly(state, "finale"))

    def test_omniglove_bolt(self) -> None:
        bolt = LOCATIONS["goldbolt:03"].name
        self.assertFalse(self.can_reach_location(bolt))
        self.collect_by_name("Omniglove")
        self.assertTrue(self.can_reach_location(bolt))

    def test_unverified_pickups_hold_filler_only(self) -> None:
        for info in LOCATIONS.values():
            if info.kind == "collectible" and info.collectible in ("spybot", "lorb"):
                location = self.multiworld.get_location(info.name, self.player)
                self.assertEqual(location.progress_type, LocationProgressType.EXCLUDED, info.name)

    def test_armor_pods_hold_no_progression(self) -> None:
        coordinates = self.world.create_item("Coordinates: Savali")
        weapon = self.world.create_item("Enforcer")
        for info in LOCATIONS.values():
            if info.kind == "armor_source":
                if info.key in data.LEGACY_ARMOR_SOURCES:
                    self.assertNotIn(info.key, self.world.location_keys)
                    continue
                location = self.multiworld.get_location(info.name, self.player)
                if info.filler_only:
                    self.assertEqual(location.progress_type, LocationProgressType.EXCLUDED, info.name)
                else:
                    self.assertFalse(location.item_rule(coordinates), info.name)
                    self.assertTrue(location.item_rule(weapon), info.name)

    def test_robot_disguise_pods_and_legacy_tracker(self) -> None:
        from .test_tracker import tracker_copy

        slot = self.world.fill_slot_data()
        self.assertTrue(slot.pop("robot_disguise"))
        legacy = tracker_copy(slot).worlds[1]
        self.assertEqual(len(data.LEGACY_ARMOR_SOURCES), 6)
        self.assertEqual(len(data.ROBOT_DISGUISE), 3)
        self.assertEqual(set(legacy.location_keys) - set(self.world.location_keys), set(data.LEGACY_ARMOR_SOURCES))
        self.assertEqual(set(self.world.location_keys) - set(legacy.location_keys),
                         {"source:" + part for part in data.ROBOT_DISGUISE})
        for part in data.ROBOT_DISGUISE:
            name = data.ITEMS["armor:" + part]["name"]
            self.assertEqual(sum(i.name == name for i in self.multiworld.itempool), 1)
            self.assertFalse(any(i.name == name for i in legacy.multiworld.itempool))
            self.assertEqual(self.world.get_location("Armor Pod: " + name).progress_type,
                             LocationProgressType.EXCLUDED)

    def test_unknown_ability_bolts_hold_no_progression(self) -> None:
        coordinates = self.world.create_item("Coordinates: Savali")
        for key in ("goldbolt:06", "goldbolt:22"):        # Trudi and the Speetle
            location = self.multiworld.get_location(LOCATIONS[key].name, self.player)
            self.assertFalse(location.item_rule(coordinates), key)

    def test_phantom_dash_bolt_is_in_logic(self) -> None:
        coordinates = self.world.create_item("Coordinates: Savali")
        location = self.multiworld.get_location(LOCATIONS["goldbolt:23"].name, self.player)
        self.assertTrue(location.item_rule(coordinates))

    def test_pool_matches_locations(self) -> None:
        mine = [i for i in self.multiworld.itempool if i.player == self.player]
        locations = [loc for loc in self.multiworld.get_locations(self.player) if loc.address is not None]
        self.assertEqual(len(mine), len(locations))

    def test_starting_inventory(self) -> None:
        start = {item.name for item in self.multiworld.precollected_items[self.player]}
        for name in ("Coordinates: Corson V", "Coordinates: Nefarious City", "Coordinates: Scarstu Debris Field",
                     "Map-O-Matic"):
            self.assertIn(name, start)
        self.assertNotIn("Hoverboots", start)
        boots = [item for item in self.multiworld.itempool if item.player == self.player and item.name == "Hoverboots"]
        self.assertEqual(len(boots), 1)
        self.assertTrue(boots[0].advancement)
        weapons = start & self.world.item_name_groups["Weapons"]
        self.assertEqual(len(weapons), 2)

    def test_hoverboots_gate_both_visits(self) -> None:
        state = self.fresh_state()
        self.give(state, visit_event("nefcity_1"), "Coordinates: Torren IV", "Coordinates: Ardolis")
        for seg in ("torren_1", "ardolis_1"):
            self.assertFalse(self.can_fly(state, seg))
        self.give(state, "Hoverboots")
        for seg in ("torren_1", "ardolis_1"):
            self.assertTrue(self.can_fly(state, seg))


class TestRequireOmniglove(RiftApartTestBase):
    options = {"require_omniglove": True}

    def test_city_opening_and_upgrade(self) -> None:
        from .test_tracker import tracker_copy
        from ..regions import requirement_names

        slot = self.world.fill_slot_data()
        self.assertTrue(slot["require_omniglove"])
        self.assertTrue(tracker_copy(slot).worlds[1].options.require_omniglove)
        for req in ("ability:wallrun", "ability:phantom_dash"):
            self.assertEqual(requirement_names([req], True), (["Omniglove"], []))
        self.assertEqual(requirement_names(["ability:grapple", "ability:rift_tether"], True), ([], []))
        for key in ("planet:nefarious_city", "goldbolt:01"):
            self.assertTrue(self.can_reach_location(LOCATIONS[key].name))
        gated = [LOCATIONS[key].name for key in ("story2:nefarious_city", "goldbolt:03", "planet:scarstu")]
        gated.append(f"Finish {visit_name('nefcity_1')}")
        for name in gated:
            self.assertFalse(self.can_reach_location(name), name)
        self.collect_by_name("Omniglove")
        for name in gated:
            self.assertTrue(self.can_reach_location(name), name)


class TestGoldBoltGoal(RiftApartTestBase):
    options = {"goal": "gold_bolts", "gold_bolts_required": 25}


class TestMinimal(RiftApartTestBase):
    options = {"armor_pods": False, "collectibles": False, "omega_weapons": False, "starting_weapons": 0}

    def test_burst_pistol_is_a_useful_pool_item(self) -> None:
        self.assertNotIn("weapon:burst_pistol", self.world.starting_keys)
        pistols = [i for i in self.multiworld.itempool if i.player == self.player and i.name == "Burst Pistol"]
        self.assertEqual(len(pistols), 1)
        self.assertTrue(pistols[0].useful)

    def test_no_armor_or_collectibles(self) -> None:
        self.assertFalse(self.world.fill_slot_data()["robot_disguise"])
        names = {loc.name for loc in self.multiworld.get_locations(self.player)}
        for info in LOCATIONS.values():
            if info.kind in ("armor_source", "collectible"):
                self.assertNotIn(info.name, names)


class TestEverything(RiftApartTestBase):
    """The largest pool (restored weapons, everything at the start) still fits."""
    options = {"arsenal_restored_weapons": True, "starting_weapons": 4, "extra_starting_coordinates": 7}


class TestCrowded(RiftApartTestBase):
    """With no armor pods or collectibles and the restored weapons on, the pool is bigger than the locations: Omega
    upgrades are dropped to make room."""
    options = {"armor_pods": False, "collectibles": False, "arsenal_restored_weapons": True, "starting_weapons": 0}


class TestData(RiftApartTestBase):
    run_default_tests = False

    def test_every_visit_has_a_region(self) -> None:
        for seg in data.SEGMENTS:
            self.assertIsNotNone(self.multiworld.get_region(visit_name(seg["id"]), self.player))

    def test_ids_are_unique(self) -> None:
        self.assertEqual(len({v["id"] for v in data.ITEMS.values()}), len(data.ITEMS))
        self.assertEqual(len({v["id"] for v in data.LOCATIONS.values()}), len(data.LOCATIONS))
