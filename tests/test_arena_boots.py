"""A1's physical pickup, AP armor delivery and the win are independent."""
import pytest

from test_lua_bridge import Game, OPTIONS, RATCHETRA, checks, receive, started, status

pytestmark = pytest.mark.skipif(RATCHETRA is None, reason="set RATCHETRA_DIR")
BOOTS = "armor:pirate_legs"
SOURCE = "source:pirate_legs"
A1 = "MIS_ZURK_ARENA_CHALLENGE_A1"


def arena(**options):
    g = started(Game(RATCHETRA), {**OPTIONS, "arena_checks": True, **options})
    g.lua.execute("""
        local H, G = HARNESS, RANDO_REAL
        H.mail = {[0x138]=0x31575041, [0x174]=0x31425041, [0x178]=0, [0x17c]=7}
        H.hero = 314
        G.native = {addr=0x12340000, status=1, version=7, seq=0, next_probe=100000}
        G.native_probe = function() return true end
        G.u32_at = function(a) return H.mail[a-0x12340000] or 0 end
        rivet.hero = function() return H.hero end
        rivet.write = function(a, bytes)
            assert(tonumber(a, 16) == 0x12340178)
            local n, shift = 0, 0
            for hex in bytes:gmatch("%x%x") do
                n = n | (tonumber(hex, 16) << shift)
                shift = shift + 8
            end
            assert(shift == 32)
            H.mail[0x178] = n
        end
        RANDO.state.current_planet = "scarstu"
    """)
    return g


def sync(g):
    g.lua.globals().AP_BRIDGE.guard_arena_boots()
    return g.h.mail[0x178]


@pytest.mark.parametrize("arena_checks", [True, False])
def test_held_pickup_checks_armor_once_and_later_ap_delivery_still_works(arena_checks):
    g = arena(arena_checks=arena_checks)
    assert sync(g) == 314
    g.fire("MissionStateChangedEvent", MissionName=A1, MissionState=2)
    g.fire("MissionStateChangedEvent", MissionName=A1, MissionState=1)
    assert not checks(g)
    g.h.mail[0x17c] += 1
    g.frame(10)
    assert checks(g) == [SOURCE]
    assert not g.eval("RANDO.state.inventory['armor:pirate_legs']")
    assert status(g)["received"] == "0"
    assert "pickups withheld this session 8" in g.call("ap_report")
    for _ in range(2):
        g.fire("MissionCompleteEvent", MissionName=A1)
        g.h.mail[0x17c] += 1
        sync(g)
    assert set(checks(g)) == ({SOURCE, "arena:1"} if arena_checks else {SOURCE})
    receive(g, BOOTS)
    assert sync(g) == 0
    assert g.eval("RANDO.state.inventory['armor:pirate_legs']")
    assert status(g)["received"] == "1"


@pytest.mark.parametrize("condition", [
    "RANDO.state.current_planet='nefarious_city'", "RANDO.loading=true", "RANDO.restored=false",
    "RANDO.state.armor_baseline={['armor:pirate_legs']=true}", "RANDO.config.armor_intercept=false",
    "RANDO_SEED.locations['source:pirate_legs']=nil", "HARNESS.hero=nil",
])
def test_guard_disarms_when_ineligible(condition):
    g = arena()
    assert sync(g) == 314
    g.lua.execute(condition)
    assert sync(g) == 0
    assert not checks(g)


def test_guard_never_arms_on_older_helper_or_vanilla_armor():
    g = arena()
    g.h.mail[0x174] = 0
    assert sync(g) == 0
    assert "APB1 unavailable" in g.call("ap_report")
    assert sync(arena(armor_pods=False)) == 0


def test_script_reload_clears_stale_target_without_importing_old_checks():
    g = arena(armor_pods=False)
    g.h.mail[0x178] = 314
    assert sync(g) == 0
    assert not checks(g)


def test_counter_does_not_carry_over_and_early_receipt_preserves_both_checks():
    g = arena()
    assert sync(g) == 314
    g.h.mail[0x17c] += 1
    g.lua.execute("RANDO.state.run=RANDO.state.run+1; HARNESS.hero=401")
    assert sync(g) == 401
    assert not checks(g)
    receive(g, BOOTS)
    assert sync(g) == 0
    assert not checks(g)
    g.fire("MissionCompleteEvent", MissionName=A1)
    assert set(checks(g)) == {SOURCE, "arena:1"}
