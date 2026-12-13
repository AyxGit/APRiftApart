"""Scarstu objectives, arena checks and independent starting gadget choices."""

from BaseClasses import CollectionState, LocationProgressType

from . import RiftApartTestBase
from .test_tracker import tracker_copy
from ..locations import LOCATIONS, visit_name


class TestScarstu(RiftApartTestBase):
    options = {"arena_checks": True, "story_objective_checks": True, "shuffle_map_o_matic": True}

    def test_new_checks_and_cups_are_excluded(self) -> None:
        expected = {"objective:scarstu_pub", *(f"arena:{n}" for n in range(1, 16))}
        actual = {k for k in self.world.location_keys if k.startswith(("arena:", "objective:"))}
        self.assertEqual(actual, expected)
        for key in expected | {"side:zurkies_bronze", "side:zurkies_silver", "side:zurkies_gold"}:
            loc = self.world.get_location(LOCATIONS[key].name)
            self.assertEqual(loc.progress_type, LocationProgressType.EXCLUDED, key)
        self.assertEqual(len(self.world.location_keys), len(self.multiworld.itempool))

    def test_later_wins_wait_for_cups(self) -> None:
        state = CollectionState(self.multiworld)

        def finish(visit):
            state.collect(self.world.get_location(f"Finish {visit_name(visit)}").item, True)

        def open_check(key):
            return self.world.get_location(LOCATIONS[key].name).can_reach(state)

        self.assertFalse(open_check("objective:scarstu_pub"))
        finish("nefcity_1")
        self.assertTrue(open_check("objective:scarstu_pub"))
        self.assertTrue(open_check("arena:5"))
        finish("scarstu_1")
        finish("torren_1")
        self.assertFalse(open_check("arena:6"))
        self.assertFalse(open_check("side:zurkies_silver"))
        finish("cordelion_1")
        self.assertTrue(open_check("arena:10"))
        self.assertTrue(open_check("side:zurkies_silver"))
        finish("scarstu_2")
        self.assertFalse(open_check("arena:11"))
        finish("viceron_1")
        self.assertTrue(open_check("arena:15"))
        self.assertTrue(open_check("side:zurkies_gold"))

    def test_each_gadget_in_exactly_one_place(self) -> None:
        for boots in (True, False):
            for map_item in (True, False):
                slot = dict(self.world.fill_slot_data(), shuffle_hoverboots=boots, shuffle_map_o_matic=map_item)
                copy = tracker_copy(slot)
                start = [item.name for item in copy.precollected_items[1]]
                pool = [item.name for item in copy.itempool]
                for name, shuffled in (("Hoverboots", boots), ("Map-O-Matic", map_item)):
                    self.assertEqual(start.count(name), int(not shuffled), slot)
                    self.assertEqual(pool.count(name), int(shuffled), slot)

    def test_independent_options(self) -> None:
        for arena in (True, False):
            for meeting in (True, False):
                slot = dict(self.world.fill_slot_data(), arena_checks=arena, story_objective_checks=meeting)
                keys = tracker_copy(slot).worlds[1].location_keys
                self.assertEqual(sum(k.startswith("arena:") for k in keys), 15 if arena else 0)
                self.assertEqual("objective:scarstu_pub" in keys, meeting)
