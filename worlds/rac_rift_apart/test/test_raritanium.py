"""World 0.4.0: collecting Raritanium sends checks (raritanium_checks)."""

from BaseClasses import ItemClassification

from . import RiftApartTestBase
from ..locations import LOCATIONS

RARITANIUM = [info for info in LOCATIONS.values() if info.kind == "raritanium"]


def raritanium_names(test: RiftApartTestBase) -> list[str]:
    return sorted((loc.name for loc in test.multiworld.get_locations(test.player) if loc.name.startswith("Raritanium:")),
                  key=lambda name: int(name.split()[1]))


class TestNoRaritaniumChecksByDefault(RiftApartTestBase):
    def test_none(self) -> None:
        self.assertEqual(raritanium_names(self), [])
        self.assertEqual(self.world.fill_slot_data()["raritanium_checks"], 0)


class TestRaritaniumChecks(RiftApartTestBase):
    options = {"raritanium_checks": 250}

    def test_one_every_25_up_to_the_limit(self) -> None:
        self.assertEqual(raritanium_names(self), [f"Raritanium: {n} collected" for n in range(25, 251, 25)])
        self.assertEqual(self.world.fill_slot_data()["raritanium_checks"], 250)

    def test_they_hold_nothing_anyone_needs(self) -> None:
        needed = next(item for item in self.multiworld.itempool if item.player == self.player and item.advancement)
        for name in raritanium_names(self):
            location = self.multiworld.get_location(name, self.player)
            self.assertFalse(location.item_rule(needed), name)
            if location.item is not None:
                self.assertFalse(location.item.classification & ItemClassification.progression,
                                 f"{name} holds {location.item.name}")

    def test_always_reachable(self) -> None:
        state = self.multiworld.get_all_state(False)
        for name in raritanium_names(self):
            self.assertTrue(self.multiworld.get_location(name, self.player).can_reach(state), name)


class TestRaritaniumChecksAll(RiftApartTestBase):
    options = {"raritanium_checks": "all", "hero_level_checks": 19, "weapon_level_checks": 5}

    def test_all_forty(self) -> None:
        self.assertEqual(len(raritanium_names(self)), 40)
        self.assertEqual(len(RARITANIUM), 40)


class TestRaritaniumChecksRoundDown(RiftApartTestBase):
    options = {"raritanium_checks": 60}

    def test_only_whole_steps(self) -> None:
        self.assertEqual(raritanium_names(self), ["Raritanium: 25 collected", "Raritanium: 50 collected"])
