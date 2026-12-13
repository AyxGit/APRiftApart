"""World 0.4.0: Ms. Zurkon's weapons as checks (shop_checks), and DeathLink."""

from BaseClasses import ItemClassification

from . import RiftApartTestBase
from ..locations import LOCATIONS

VENDOR = [info for info in LOCATIONS.values() if info.kind == "vendor"]


def location_names(test: RiftApartTestBase) -> set[str]:
    return {loc.name for loc in test.multiworld.get_locations(test.player)}


class TestNoShopChecksByDefault(RiftApartTestBase):
    def test_no_vendor_locations(self) -> None:
        names = location_names(self)
        for info in VENDOR:
            self.assertNotIn(info.name, names)

    def test_slot_data(self) -> None:
        slot = self.world.fill_slot_data()
        self.assertIs(slot["shop_checks"], False)
        self.assertIs(slot["death_link"], False)


class TestShopChecks(RiftApartTestBase):
    options = {"shop_checks": True, "death_link": True}

    def test_her_sixteen_weapons(self) -> None:
        self.assertEqual(len(VENDOR), 16)
        names = location_names(self)
        for info in VENDOR:
            self.assertIn(info.name, names)
            self.assertTrue(info.name.startswith("Ms. Zurkon: "))
            self.assertGreater(info.price, 0)
        self.assertIn("Ms. Zurkon: Enforcer", names)
        self.assertIn("Ms. Zurkon: Shatterbomb", names)

    def test_weapons_stay_in_the_pool(self) -> None:
        pool = {item.name for item in self.multiworld.itempool if item.player == self.player}
        start = {item.name for item in self.multiworld.precollected_items[self.player]}
        for info in VENDOR:
            weapon = self.world.create_item(info.name.split(": ", 1)[1]).name
            self.assertIn(weapon, pool | start)

    def test_dear_slots_hold_nothing_anyone_needs(self) -> None:
        for info in VENDOR:
            location = self.multiworld.get_location(info.name, self.player)
            if info.price > 10000:
                self.assertFalse(info.progression)
                if location.item is not None:
                    self.assertFalse(location.item.classification & ItemClassification.progression,
                                     f"{info.name} holds {location.item.name}")
            else:
                self.assertTrue(info.progression)

    def test_a_slot_belongs_to_its_visit(self) -> None:
        location = self.multiworld.get_location("Ms. Zurkon: Headhunter", self.player)
        self.assertEqual(location.parent_region.name, self.multiworld.get_location(
            next(i.name for i in LOCATIONS.values() if i.segment == "ardolis_1" and i.kind == "story"),
            self.player).parent_region.name)

    def test_slot_data(self) -> None:
        slot = self.world.fill_slot_data()
        self.assertIs(slot["shop_checks"], True)
        self.assertIs(slot["death_link"], True)
