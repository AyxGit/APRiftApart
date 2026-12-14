"""The client's game loop against RatchetRA and the bridge in the Lua harness, with the server side stubbed out.

Needs an Archipelago source checkout (AP_DIR) as well as what lua_harness.py needs.
"""

from __future__ import annotations

import asyncio
import importlib
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

pytest.importorskip("lupa")

from lua_harness import ROOT, Game, ratchetra_dir  # noqa: E402

AP_DIR = os.environ.get("AP_DIR")
RATCHETRA = ratchetra_dir()
pytestmark = pytest.mark.skipif(not (AP_DIR and RATCHETRA), reason="set AP_DIR and RATCHETRA_DIR")


@pytest.fixture(scope="module")
def world():
    sys.path.insert(0, AP_DIR)
    import worlds
    worlds.__path__.insert(0, str(ROOT / "worlds"))     # this repository's copy of the world wins
    package = importlib.import_module("worlds.rac_rift_apart")
    loaded = Path(package.__file__).resolve().parent
    if not loaded.is_relative_to(ROOT):
        # the Archipelago checkout has its own copy of the world (for its world tests): fine if it is this code
        ours = ROOT / "worlds" / "rac_rift_apart"
        stale = [f.name for f in ours.glob("*.py")
                 if not (loaded / f.name).is_file() or (loaded / f.name).read_bytes() != f.read_bytes()]
        if stale:
            pytest.skip(f"{loaded} holds a different copy of the world ({', '.join(stale)}): update or remove it")
    # Archipelago built its data package before this world was imported: add it, as an installed world would be
    worlds.network_data_package["games"][package.RiftApartWorld.game] = \
        package.RiftApartWorld.get_data_package_data()
    return package


class GameBridge:
    """Stands in for RivetBridge: the same chunks, run in the harness instead of sent down the pipe."""

    def __init__(self, game: Game) -> None:
        self.game = game

    def call(self, function: str, *args) -> str:
        return self.game.call(function, *args)

    def lua(self, chunk: str) -> str:
        value = self.game.lua.execute(chunk)
        return "" if value is None else str(value)


def make_context(world, game: Game):
    from NetUtils import NetworkItem
    from worlds.rac_rift_apart.client import RiftApartContext

    ctx = RiftApartContext(None, None)
    ctx.bridge = GameBridge(game)
    ctx.slot = 1
    ctx.server_seed_name = "98765"       # as RoomInfo sets it; seed_name stays None (Archipelago 0.6.8 and later)
    ctx.slot_data = {"goal": "emperor_nefarious", "gold_bolts_required": 20, "armor_pods": True,
                     "collectibles": True, "omega_weapons": True, "arsenal_restored_weapons": False,
                     "ratchetra_kit": "10.0.39", "weapon_level_checks": 5, "hero_level_checks": 5,
                     "bolt_multiplier": 2, "raritanium_multiplier": 1, "weapon_xp_multiplier": 1,
                     "hero_xp_multiplier": 1}
    ctx.server_locations = set(world.RiftApartWorld.location_name_to_id.values())
    ctx.player_names = {0: "Archipelago", 1: "Me", 2: "Bob"}
    from NetUtils import NetworkSlot, SlotType
    ctx.slot_info = {1: NetworkSlot("Me", ctx.game, SlotType.player),
                     2: NetworkSlot("Bob", ctx.game, SlotType.player)}
    ctx.sent_checks = []
    ctx.sent_messages = []

    async def check_locations(locations):
        ctx.sent_checks.extend(locations)
        return set(locations)

    async def send_msgs(msgs):
        ctx.sent_messages.extend(msgs)

    ctx.check_locations = check_locations
    ctx.send_msgs = send_msgs
    # never the real game's memory in tests (a game may be running on this machine)
    from worlds.rac_rift_apart.vendor_text import VendorText

    def no_game():
        raise OSError("no game in tests")

    ctx.vendor_text = VendorText(no_game)
    ctx.open_game_memory = no_game
    # nor the real game's save folder: the built-in companion is off unless a test points it at a folder of its own
    ctx.companion_on = False
    ctx.companion.game_folder = lambda: None
    ctx.network_item = NetworkItem
    return ctx


def ids(world, *names):
    table = world.RiftApartWorld.item_name_to_id
    return [table[n] for n in names]


def test_post_phantom_checks_wait_for_received_upgrade_across_reconnect(world):
    async def run():
        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        try:
            ctx.slot_data["require_omniglove"] = True
            table = world.locations.LOCATION_KEY_TO_ID
            await ctx.tick()
            game.frame(5)
            game.call("rando_mark_restored")
            game.lua.execute("""
                RANDO.state.collected = {["planet:nefarious_city"]=true, ["goldbolt:03"]=true,
                                         ["story2:nefarious_city"]=true}
            """)
            await ctx.tick()
            assert ctx.sent_checks == [table["planet:nefarious_city"]]
            ctx.on_package("Connected", {"slot_data": ctx.slot_data})
            ctx.sent_checks.clear()
            await ctx.tick()
            assert ctx.sent_checks == [table["planet:nefarious_city"]]
            ctx.items_received.append(ctx.network_item(ids(world, "Omniglove")[0], 40, 2))
            await ctx.tick()
            await ctx.tick()
            assert ctx.sent_checks[1:] == [table["goldbolt:03"], table["story2:nefarious_city"]]
        finally:
            await ctx.shutdown()

    asyncio.run(run())


@pytest.mark.parametrize("progressive", [False, True])
def test_burst_pistol_delivery_after_parade_skip(world, progressive):
    async def run():
        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        try:
            ctx.slot_data.update(starting_weapons=0, shop_checks=True, progressive_weapons=int(progressive),
                                 progressive_steps={"weapon:burst_pistol": 6} if progressive else {})
            await ctx.tick()
            game.frame(5)
            assert game.call("rando_mark_restored") == "ok"
            assert game.eval("RANDO.state.inventory['weapon:burst_pistol']") is None
            name = "Progressive Burst Pistol" if progressive else "Burst Pistol"
            item_id, = ids(world, name)
            ctx.items_received = [ctx.network_item(item_id, 1234, 2)]
            await ctx.tick()
            await ctx.tick()
            assert game.eval("RANDO.state.ap_received") == 1
            assert game.eval("RANDO.state.inventory['weapon:burst_pistol']") is True
            assert game.eval("RANDO.state.real['weapon:burst_pistol'].status") == "queued"
            assert not ctx.sent_checks
        finally:
            await ctx.shutdown()

    asyncio.run(run())


def test_seven_slots_with_different_item_tables(world):
    async def run():
        from NetUtils import NetworkSlot, SlotType
        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        try:
            await ctx.tick()
            game.frame(5)
            game.call("rando_mark_restored")
            item_id, = ids(world, "Glitch")
            for slot in range(2, 8):
                name = f"Game {slot}"
                ctx.player_names[slot] = f"Alias {slot}"
                ctx.slot_info[slot] = NetworkSlot(f"P{slot}", name, SlotType.player)
                ctx.item_names.update_game(name, {f"Treasure {slot}": item_id})
                ctx.on_package("PrintJSON", {"type": "ItemSend", "receiving": slot,
                                            "item": ctx.network_item(item_id, slot, 1)})
            ctx.items_received = [ctx.network_item(item_id, 45, 7)]
            for _ in range(3):
                await ctx.tick()
            game.frame(1300)
            for slot in range(2, 8):
                assert sum(f"Sent Treasure {slot} to Alias {slot}" in n for n in game.notices) == 1
            assert sum("Received Glitch from Alias 7" in n for n in game.notices) == 1
            assert not ctx.sent_checks
        finally:
            await ctx.shutdown()

    asyncio.run(run())


def test_robot_mask_pod_pays_bolts_and_a_friend_sends_the_mask(world) -> None:
    async def run():
        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        try:
            ctx.slot_data["robot_disguise"] = True
            await ctx.tick()
            game.frame(5)
            assert game.call("rando_mark_restored") == "ok"
            await ctx.tick()
            location = world.locations.LOCATION_KEY_TO_ID["source:beginning_armor_head"]
            bolts, mask = ids(world, "2500 Bolts", "Robot Mask")
            for _ in range(2):
                game.lua.execute('RANDO_ARMOR.on_event("9827564FE7B8F06F", 1)')
                await ctx.tick()
            assert ctx.sent_checks == [location]
            ctx.items_received.append(ctx.network_item(bolts, location, 1))
            await ctx.tick()
            assert game.eval("RANDO.state.currency_queue[1].why") == "ap:1"
            assert not game.eval("RANDO.state.inventory['armor:beginning_armor_head']")
            assert not game.eval("RANDO.state.real['armor:beginning_armor_head']")
            ctx.items_received.append(ctx.network_item(mask, 1234, 2))
            await ctx.tick()
            await ctx.tick()
            assert game.eval("RANDO.state.inventory['armor:beginning_armor_head']")
            assert game.eval("RANDO.state.real['armor:beginning_armor_head'].status") == "queued"
            assert game.eval("RANDO.state.ap_received") == 2
            assert ctx.sent_checks == [location]
        finally:
            await ctx.shutdown()

    asyncio.run(run())


def test_robot_disguise_slot_rejects_an_older_bridge_before_seeding(world) -> None:
    async def run():
        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        try:
            ctx.slot_data["robot_disguise"] = True
            game.lua.execute("""
                local status = ap_status
                function ap_status() return (status():gsub(";robot_disguise=off", "")) end
            """)
            await ctx.tick()
            assert "Robot Disguise armor support" in ctx.last_problem
            assert game.eval("RANDO_SEED") is None
            assert not ctx.sent_checks
        finally:
            await ctx.shutdown()

    asyncio.run(run())


@asynccontextmanager
async def playing(world, **options):
    game = Game(RATCHETRA)
    ctx = make_context(world, game)
    try:
        ctx.slot_data.update(options)
        await ctx.tick()
        game.frame(5)
        assert game.call("rando_mark_restored") == "ok"
        yield ctx, game
    finally:
        await ctx.shutdown()


def test_unknown_item_id_pauses_at_valid_prefix_and_resumes(world) -> None:
    async def run():
        async with playing(world) as (ctx, game):
            bolts, savali, glitch = ids(world, "2500 Bolts", "Coordinates: Savali", "Glitch")
            ctx.items_received = [ctx.network_item(i, 123, 2) for i in (bolts, -999, glitch)]
            for _ in range(2):
                await ctx.tick()
                assert game.eval("RANDO.state.ap_received") == 1
                assert not game.eval("RANDO.state.inventory.glitch")
                assert "-999" in ctx.delivery_problem
            ctx.items_received[1] = ctx.network_item(savali, 123, 2)
            await ctx.tick()
            assert not ctx.delivery_problem
            assert game.eval("RANDO.state.ap_received == 3 and #RANDO.state.currency_queue == 1")
            assert game.eval("RANDO.state.access.savali and RANDO.state.inventory.glitch")
    asyncio.run(run())


@pytest.mark.parametrize("change", ["new_game", "same_run_restore", "restart"])
def test_same_check_count_still_sends_the_new_location(world, change) -> None:
    async def run():
        async with playing(world) as (ctx, game):
            first = game.eval("RANDO.on_gold_bolt('Savali 1')")
            await ctx.tick()
            ctx.checked_locations.update(ctx.sent_checks)
            if change == "new_game":
                game.eval("RANDO.reset_for_new_game('the prologue started')")
            elif change == "same_run_restore":
                game.lua.execute("RANDO.state.collected = {}; RANDO.mark_changed()")
            else:
                # Even a restart with a matching run number and revision invalidates the cache.
                revision = game.eval("RANDO.version")
                game.lua.execute("RANDO.state.collected = {}; RANDO.boot = 'other'")
            second = game.eval("RANDO.on_gold_bolt('Sargasso 2')")
            if change == "restart":
                game.lua.globals().RANDO.version = revision
            await ctx.tick()
            await ctx.tick()
            assert ctx.sent_checks == [world.locations.LOCATION_KEY_TO_ID[k] for k in (first, second)]
    asyncio.run(run())


def test_client_pauses_with_legacy_bridge_and_retries_after_update(world) -> None:
    async def run():
        async with playing(world) as (ctx, game):
            ctx.items_received = [ctx.network_item(ids(world, "Glitch")[0], 10, 2)]
            game.lua.execute("""
                HARNESS.status = ap_status
                function ap_status() return (HARNESS.status():gsub(";receipt_ack=1", "")) end
            """)
            await ctx.tick()
            assert "matching Lua bridge" in ctx.delivery_problem
            assert not game.eval("RANDO.state.inventory.glitch")
            game.lua.execute("ap_status = HARNESS.status")
            await ctx.tick()
            assert not ctx.delivery_problem and game.eval("RANDO.state.inventory.glitch")
    asyncio.run(run())


@pytest.mark.parametrize("change", ["reconnect", "new_location", "same_count"])
def test_checks_interrupted_between_pages_are_read_again_before_sending(world, change) -> None:
    async def run():
        async with playing(world) as (ctx, game):
            game.lua.execute('AP_BRIDGE.PAGE = 1; RANDO.state.collected = {["goldbolt:04"]=true, ["goldbolt:10"]=true}')
            call = ctx.game_call

            async def interrupt(name, *args):
                if name == "ap_checks" and args[0] == 2:
                    if change == "reconnect":
                        ctx.on_package("Connected", {"slot_data": ctx.slot_data})
                    elif change == "same_count":
                        game.lua.execute('RANDO.state.collected = {["goldbolt:01"]=true, ["goldbolt:10"]=true}; RANDO.mark_changed()')
                    else:
                        game.lua.execute('RANDO.state.collected["goldbolt:01"]=true; RANDO.mark_changed()')
                return await call(name, *args)

            ctx.game_call = interrupt
            await ctx.tick()
            assert not ctx.sent_checks
            ctx.game_call = call
            await ctx.tick()
            table = world.locations.LOCATION_KEY_TO_ID
            expected = [table["goldbolt:04"], table["goldbolt:10"]]
            if change == "new_location":
                expected.insert(0, table["goldbolt:01"])
            elif change == "same_count":
                expected[0] = table["goldbolt:01"]
            assert ctx.sent_checks == expected
    asyncio.run(run())


def test_partial_lua_ack_retries_without_replaying_the_prefix(world) -> None:
    async def run():
        async with playing(world) as (ctx, game):
            items = ids(world, "Coordinates: Savali", "2500 Bolts", "Glitch")
            ctx.items_received = [ctx.network_item(item, 10, 2) for item in items]
            game.lua.execute("HARNESS.give = RANDO_REAL.give_currency; RANDO_REAL.give_currency = function() return false end")
            await ctx.tick()
            assert "Item 2" in ctx.delivery_problem
            assert game.eval("RANDO.state.ap_received == 1 and not RANDO.state.inventory.glitch")
            game.lua.execute("RANDO_REAL.give_currency = HARNESS.give")
            await ctx.tick()
            assert game.eval("RANDO.state.ap_received == 3 and RANDO.state.inventory.glitch")
            assert game.eval("#RANDO.state.currency_queue") == 1
            assert game.eval("table.concat(RANDO.state.history)").count("received Coordinates: Savali") == 1
            assert not ctx.delivery_problem
    asyncio.run(run())


def test_gold_bolt_goal_uses_confirmed_slot_checks_across_reconnect(world) -> None:
    async def run():
        async with playing(world, goal="gold_bolts", gold_bolts_required=2) as (ctx, game):
            key = game.eval("RANDO.on_gold_bolt('Sargasso 2')")
            table = world.locations.LOCATION_KEY_TO_ID
            ctx.checked_locations.update([table["goldbolt:10"], table["planet:nefarious_city"]])
            await ctx.tick()
            assert ctx.sent_checks == [table[key]] and not ctx.finished_game
            ctx.checked_locations.add(table[key])
            ctx.on_package("Connected", {"slot_data": ctx.slot_data})
            for _ in range(2):
                await ctx.tick()
            assert ctx.finished_game
            ctx.on_package("Connected", {"slot_data": ctx.slot_data})
            await ctx.tick()
            assert len([m for m in ctx.sent_messages if m.get("cmd") == "StatusUpdate"]) == 1
            assert ctx.sent_checks == [table[key]]
    asyncio.run(run())


def test_unconfirmed_checks_retry_until_acknowledged(world, monkeypatch) -> None:
    async def run():
        from worlds.rac_rift_apart import progress
        now = [100.0]
        monkeypatch.setattr(progress, "monotonic", lambda: now[0])
        async with playing(world) as (ctx, game):
            key = game.eval("RANDO.on_gold_bolt('Savali 1')")
            lid = world.locations.LOCATION_KEY_TO_ID[key]
            await ctx.tick()
            await ctx.tick()
            assert ctx.sent_checks == [lid]
            now[0] += 60
            await ctx.tick()
            assert ctx.sent_checks == [lid, lid]
            ctx.checked_locations.add(lid)
            now[0] += 60
            await ctx.tick()
            assert ctx.sent_checks == [lid, lid]
    asyncio.run(run())


def test_client_plays_a_session(world) -> None:
    asyncio.run(play_a_session(world))


async def play_a_session(world) -> None:
    game = Game(RATCHETRA)
    ctx = make_context(world, game)
    NetworkItem = ctx.network_item

    # first poll: the client names the slot's seed and RatchetRA makes it
    await ctx.tick()
    game.frame(5)
    assert "seed=ap-98765-1" in game.call("ap_status")

    # the companion finds no saved progress; then the starting inventory and two found items arrive
    game.call("rando_mark_restored")
    savali, hoverboots, enforcer, bolts = ids(world, "Coordinates: Savali", "Hoverboots", "Enforcer", "2500 Bolts")
    ctx.items_received = [NetworkItem(hoverboots, -2, 0), NetworkItem(savali, -2, 0),
                          NetworkItem(enforcer, 1234, 2), NetworkItem(bolts, 77, 1)]
    await ctx.tick()
    assert game.eval("RANDO.state.ap_received") == 4
    assert game.eval("RANDO.state.access.savali") is True
    assert game.eval("RANDO.state.inventory['weapon:enforcer']") is True
    assert game.eval("RANDO.state.currency_queue[1].why") == "ap:4"

    # a Gold Bolt in the game becomes a location check on the server
    lid = game.eval("RANDO.on_gold_bolt('Savali 1')")
    await ctx.tick()
    location = world.locations.LOCATION_KEY_TO_ID[lid]
    assert ctx.sent_checks == [location]
    await ctx.tick()
    assert ctx.sent_checks == [location]                     # not sent twice

    # an item this slot sent to someone else is shown on the HUD
    for _ in range(2):
        ctx.queue_item_message({"type": "ItemSend", "receiving": 2, "item": NetworkItem(hoverboots, location, 1)})
    ctx.queue_item_message({"type": "ItemSend", "receiving": 1, "item": NetworkItem(bolts, 77, 1)})
    ctx.queue_item_message({"type": "ItemSend", "receiving": 3, "item": NetworkItem(1, 100, 2)})
    assert ctx.hud_messages == ["Sent Hoverboots to Bob"]
    await ctx.tick()
    # Two receipts, a Gold Bolt check and the send share the same HUD slot.
    game.frame(720)
    assert sum("Archipelago:" in n and "Gold Bolt" in n for n in game.notices) == 1, game.notices
    assert sum("Sent Hoverboots to Bob" in n for n in game.notices) == 1
    assert sum("Received Enforcer from Bob" in n for n in game.notices) == 1
    assert any("Received 2500 Bolts from your own world" in n for n in game.notices)

    # level-ups are checks too
    game.fire("WeaponLevelUpEvent", WeaponName="ProtoShotgun", PrevLevel=0, NewLevel=2)   # counted from 0
    game.fire("HeroLevelUpBeginEvent", Level=1)
    await ctx.tick()
    names = {world.RiftApartWorld.location_id_to_name[i] for i in ctx.sent_checks}
    assert {"Enforcer: Level 2", "Enforcer: Level 3", "Hero Level 2"} <= names

    # the slot's Bolt multiplier reaches the game's economy config when a level loads it
    game.load_config("AAAA000000000001", "LevelEconomyDataConfig", BoltMultiplier=1.0, ChallengeBoltMultiplier=1.0)
    game.frame(120)
    assert game.config("AAAA000000000001")["BoltMultiplier"] == 2.0

    # the game's scripts are loaded again (the options are gone): the client sends them again
    game.eval("(function() AP_BRIDGE.options = {}; AP_BRIDGE.econ.written = {} end)()")
    game.load_config("AAAA000000000001", "LevelEconomyDataConfig", BoltMultiplier=1.0, ChallengeBoltMultiplier=1.0)
    await ctx.tick()
    assert game.config("AAAA000000000001")["BoltMultiplier"] == 2.0

    # the final battle is the goal
    game.eval("RANDO.on_mission_state('MIS_MEGA_FINALE', 4)")
    await ctx.tick()
    assert {"cmd": "StatusUpdate", "status": 30} in ctx.sent_messages
    await ctx.shutdown()


def test_client_reports_a_missing_bridge(world) -> None:
    async def run() -> str:
        from worlds.rac_rift_apart.bridge import LuaError

        game = Game(RATCHETRA, bridge=False)
        ctx = make_context(world, game)

        class Missing(GameBridge):
            def call(self, function, *args):
                try:
                    return super().call(function, *args)
                except Exception as error:      # lupa's LuaError: what rivet_hook would report
                    raise LuaError(str(error)) from error

        ctx.bridge = Missing(game)
        await ctx.tick()
        await ctx.shutdown()
        return ctx.last_problem

    assert "20_ap_bridge.lua is not loaded" in asyncio.run(run())


def test_client_completes_ship_scan_after_empty_lua_results(world) -> None:
    async def run():
        from test_travel import SCENE

        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        try:
            await ctx.tick()
            game.frame(5)
            game.call("rando_mark_restored")
            game.lua.execute(SCENE + """
                RANDO.state.access.nefarious_city = true
                rivet.script_nodes = function() return {} end
            """)
            game.frame(50)
            assert game.h.activations == 0
            requests = []

            def request(command):
                requests.append(command)
                name = command.split()[1]
                return {"ok": True, "result": {"nodes": [
                    {"class": name, "component": 1 if name == "CheckPlanetaryTravelAction" else 3}
                ]}}

            ctx.bridge.request = request
            await ctx.tick()
            game.frame(100)
            await ctx.tick()
            assert requests == ["script.nodes CheckPlanetaryTravelAction 8", "script.nodes OnEnterVolumeAction 512"]
            assert game.h.activations == 1 and not game.h.invalid and not ctx.sent_checks
        finally:
            await ctx.shutdown()

    asyncio.run(run())


def test_ship_request_bound_to_run_and_slot(world) -> None:
    async def run():
        from worlds.rac_rift_apart.client import RiftApartCommandProcessor
        from test_travel import SCENE

        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        commands = RiftApartCommandProcessor(ctx)
        try:
            commands("/ship")
            assert not ctx.ship_request
            await ctx.tick()
            game.frame(5)
            game.call("rando_mark_restored")
            game.lua.execute(SCENE)
            game.lua.execute("RANDO.state.access.nefarious_city = true")
            game.frame(50)
            await ctx.tick()
            commands("/ship")
            assert ctx.ship_request
            game.lua.execute("RANDO.state.run = RANDO.state.run + 1")
            await ctx.tick()
            assert not game.h.warps
            commands("/ship")
            await ctx.tick()
            assert game.h.warps == 1 and not ctx.ship_request
            assert not ctx.sent_checks
        finally:
            await ctx.shutdown()

    asyncio.run(run())


def test_client_debug_and_report(world, tmp_path) -> None:
    """/debug turns the bridge's trace on (and back on after the game's scripts reload); /report saves a file."""
    async def run() -> None:
        from worlds.rac_rift_apart.client import RiftApartCommandProcessor

        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        ctx.report_dir = str(tmp_path)
        commands = RiftApartCommandProcessor(ctx)

        # a report works before the seed exists (when something is stuck, that is when it is wanted)
        commands("/report")
        await ctx.tick()
        reports = list(tmp_path.glob("RiftApart_report_*.txt"))
        assert len(reports) == 1
        text = reports[0].read_text(encoding="utf-8")
        assert text.startswith("Ratchet & Clank: Rift Apart client 0.4.10 (protocol 4)")
        assert "server not connected" in text
        assert "slot options: " in text and "bolt_multiplier=2" in text
        assert "APRiftApart bridge 0.4.10 (protocol 4)" in text
        assert "state waiting" in text
        assert not ctx.want_report

        commands("/debug on")
        await ctx.tick()
        assert "debug=on" in game.call("ap_status")
        game.eval("AP_BRIDGE.debug == true")
        # the game's scripts are loaded again: the trace is off there, the client turns it on again
        game.lua.execute("AP_BRIDGE.debug = false")
        await ctx.tick()
        assert "debug=on" in game.call("ap_status")
        commands("/debug off")
        await ctx.tick()
        assert "debug=off" in game.call("ap_status")
        assert commands("/debug sideways") is False
        await ctx.shutdown()

    asyncio.run(run())


def test_report_pages_preserve_one_snapshot_across_utf8_boundaries(world) -> None:
    from worlds.rac_rift_apart.bridge import read_report

    game = Game(RATCHETRA)
    game.lua.execute("""
        HARNESS.calls = 0
        function ap_report()
            HARNESS.calls = HARNESS.calls + 1
            return string.rep("A", 3599) .. "→" .. string.rep("B", 8000) .. "last action"
        end
    """)

    class LimitedPipe(GameBridge):
        def lua(self, chunk):
            result = super().lua(chunk)
            assert len(result.encode("utf-8")) <= 4095
            return result

    assert read_report(LimitedPipe(game)) == "A" * 3599 + "→" + "B" * 8000 + "last action"
    assert game.eval("HARNESS.calls") == 1
    assert game.eval("AP_BRIDGE.report_snapshot") is None


def test_stuck_report_stays_local_and_audits_split_slots(world, tmp_path) -> None:
    async def run():
        from worlds.rac_rift_apart.client import RiftApartCommandProcessor
        from worlds.rac_rift_apart.story import story_report

        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        ctx.slot_data["independent_checks"] = True
        ctx.report_dir = str(tmp_path)
        commands = RiftApartCommandProcessor(ctx)
        try:
            assert not commands("/stuck")
            await ctx.tick()
            game.frame(10)
            game.call("rando_mark_restored")
            await ctx.tick()
            assert "independent_checks=on" in game.call("ap_status")
            assert commands("/stuck ship pad")
            await ctx.tick()
            report, = tmp_path.glob("RiftApart_stuck_*.txt")
            ref = report.stem.split("_")[-1]
            assert len(ref) == 8 and "ship pad" in report.read_text()
            assert game.call("ap_stuck_info", ref, False) in report.read_text()
            assert not ctx.sent_checks
            table = world.locations.LOCATION_KEY_TO_ID
            states = "MIS_NEFCITY_01=2,OBJ_NEFCITY_BAZAAR=complete,MIS_SARG_GEMQUEST=4"
            keys = ["planet:nefarious_city", "side:sargasso_trudi"]
            present = {table[k] for k in keys}
            lines = story_report(f"ok|{states}|{','.join(keys)}", present | {table["story2:nefarious_city"]}, present)
            assert "1/2 confirmed complete | 0 to recheck" in lines[0]
            assert any("Side activities | 1/1 confirmed complete" in s for s in lines)
            assert any("Reach the Bazaar [complete]" in s and "story2:nefarious_city open" in s for s in lines)
        finally:
            await ctx.shutdown()

    asyncio.run(run())


def test_story_watch_is_read_only_and_reports_each_source(world) -> None:
    async def run():
        from worlds.rac_rift_apart.client import RiftApartCommandProcessor

        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        commands = RiftApartCommandProcessor(ctx)
        lines = []
        ctx.story.log = lines.append
        try:
            assert commands("/story") is False
            await ctx.tick()
            game.frame(10)
            game.call("rando_mark_restored")
            await ctx.tick()
            game.lua.execute("""
                RANDO_CAMPAIGN_RT.native_ok = function(op) return op == 'query' end
                RANDO_CAMPAIGN_RT.mission_call = function(op, m, cb)
                    assert(op == 'query')
                    HARNESS.queries = (HARNESS.queries or 0) + 1
                    local result = {code=11, after=0}
                    if m == 'MIS_NEFCITY_01' or m == 'MIS_MEGA_FINALE' then result.after = 4 end
                    if m == 'MIS_SAV_01' then result.code = 9 end
                    if m == 'MIS_INTRO' then HARNESS.reply = cb else cb(result) end
                end
            """)
            table = world.locations.LOCATION_KEY_TO_ID
            ctx.checked_locations.add(table["planet:nefarious_city"])
            assert commands("/story watch")
            await ctx.tick()
            assert game.h.queries == 15 and ctx.story.deadline
            game.lua.execute("HARNESS.reply({code=11, after=0})")
            await ctx.tick()
            assert any("0/19 confirmed complete | 3 to recheck | 1 unverified" in line for line in lines)
            assert any("planet:nefarious_city AP only" in line and "story2:nefarious_city open (recheck)" in line
                       for line in lines)
            assert any("MIS_SAV_01 unknown" in line for line in lines)
            assert not ctx.sent_checks and not ctx.finished_game and game.call("ap_checks", 1) == "0|"
            game.fire("MissionCompleteEvent", MissionName="MIS_NEFCITY_01")
            await ctx.tick()
            assert game.h.queries == 15
            assert ctx.sent_checks == [table["story2:nefarious_city"]]  # the server already has the first

            async def rescan():
                lines.clear()
                ctx.story.next_scan = 0
                await ctx.tick()
                game.lua.execute("HARNESS.reply({code=11, after=0})")
                await ctx.tick()

            await rescan()
            assert any("story2:nefarious_city local only" in line for line in lines)
            ctx.checked_locations.update(ctx.sent_checks)
            await rescan()
            assert any("2/19 confirmed complete" in line for line in lines)
            await rescan()
            assert not lines and len(ctx.sent_checks) == 1 and not ctx.finished_game
            assert commands("/story off") and not ctx.story.target
            assert commands("/story")
            ctx.server_seed_name = "different"
            await ctx.tick()
            assert not ctx.story.target and "slot changed" in lines[-1]
        finally:
            await ctx.shutdown()

    asyncio.run(run())


def test_client_shop_checks_and_deathlink(world) -> None:
    """World 0.4.0: Ms. Zurkon's purchases are checks, the HUD learns what each sends; deaths go both ways."""
    async def run() -> None:
        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        NetworkItem = ctx.network_item
        ctx.update_data_package({"games": {ctx.game: world.RiftApartWorld.get_data_package_data()}})
        ctx.slot_data.update(shop_checks=True, death_link=True)
        ctx.want_scout = True                               # what a Connected packet with shop_checks does
        deaths_sent = []

        async def send_death(text: str = "") -> None:     # CommonContext's needs a live server
            deaths_sent.append(text)

        ctx.send_death = send_death
        await ctx.tick()
        game.frame(5)
        game.call("rando_mark_restored")
        await ctx.tick()
        assert "DeathLink" in ctx.tags
        assert game.eval("RANDO_SEED.settings.shop") == "vanilla"

        # the client asks the server what buying each of her weapons sends, once
        scouts = [m for m in ctx.sent_messages if m.get("cmd") == "LocationScouts"]
        assert len(scouts) == 1 and scouts[0]["create_as_hint"] == 0
        vendor_ids = {world.locations.LOCATION_KEY_TO_ID[k] for k in world.locations.LOCATIONS
                      if k.startswith("vendor:")}
        assert set(scouts[0]["locations"]) == vendor_ids and len(vendor_ids) == 16
        enforcer_at = world.locations.LOCATION_KEY_TO_ID["vendor:enforcer"]
        fungi_at = world.locations.LOCATION_KEY_TO_ID["vendor:mr_fungi"]
        hoverboots, = ids(world, "Hoverboots")
        ctx.on_package("LocationInfo", {"locations": [NetworkItem(hoverboots, enforcer_at, 2, 1),
                                                       NetworkItem(hoverboots, fungi_at, 1, 1)]})
        await ctx.tick()
        assert "shop_info=2" in game.call("ap_status")
        # her shop opens: this window lists them, cheapest first, on planets you can reach
        game.call("ap_receive", 1, [["access:corson_v", ""], ["access:nefarious_city", ""]])
        assert game.eval("RANDO.state.access.corson_v") is True
        listed = []
        from worlds.rac_rift_apart import client as client_module

        class Capture:
            def info(self, text, *args):
                listed.append(text)

        real_logger, client_module.logger = client_module.logger, Capture()
        try:
            game.fire("UIWeaponVendorOpenEvent")
            await ctx.tick()
        finally:
            client_module.logger = real_logger
        assert "  Enforcer: sends Hoverboots to Bob" in listed and "  Mr. Fungi: gives you Hoverboots" in listed
        assert listed.index("  Enforcer: sends Hoverboots to Bob") < listed.index("  Mr. Fungi: gives you Hoverboots")
        # the game's scripts are loaded again (what it knew is gone): the client tells it again
        game.lua.execute("AP_BRIDGE.shop_info = {}")
        await ctx.tick()
        assert "shop_info=2" in game.call("ap_status")

        # her weapons' descriptions in the game's text say it too (a stand-in for the game's memory)
        from test_vendor_text import game as text_memory
        from worlds.rac_rift_apart.vendor_text import DESCRIPTION_TAGS, VendorText
        memory = text_memory()
        ctx.vendor_text, ctx.vendor_text_next = VendorText(lambda: memory), 0.0
        await ctx.tick()
        assert set(ctx.vendor_text.mine) == {"vendor:enforcer"}       # Mr. Fungi has no slot in the stand-in
        assert ctx.shop_rewards["vendor:enforcer"] == "Reward: Hoverboots \u2192 Bob"
        assert ctx.shop_rewards["vendor:mr_fungi"] == "Reward: Hoverboots (yours)"
        assert memory.text(0x5000_0123, DESCRIPTION_TAGS["vendor:enforcer"][1]) == "Reward"   # its test slot is short

        # buying is a check
        game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN")
        await ctx.tick()
        assert enforcer_at in ctx.sent_checks
        assert memory.text(0x5000_0123, DESCRIPTION_TAGS["vendor:enforcer"][1]).startswith("Done")
        assert "Enforcer" not in game.call("ap_shop_lines")
        assert "Mr. Fungi" in game.call("ap_shop_lines")
        # Previously checked by another client, absent from this local test save.
        ctx.checked_locations.add(fungi_at)
        await ctx.tick()
        assert game.call("ap_shop_lines") == ""
        assert ctx.displayed_shop_checks == {"vendor:enforcer", "vendor:mr_fungi"}
        assert game.eval("RANDO.state.ap_shop['vendor:mr_fungi']") is True
        assert game.eval("RANDO.state.inventory['weapon:mr_fungi']") is None
        # Names change on the live lock signal, not on a normal story padlock.
        from test_vendor_text import FakeMemory, text_table
        base, row, pistol = 0x5000_0123, 48112276, 1983639102
        memory = FakeMemory({base: bytearray(text_table({row: "THE ENFORCER", pistol: "BURST PISTOL",
                                                        **{k: "Test description" for _, k in DESCRIPTION_TAGS.values()}})
                                            + b"\0" * 64)})
        ctx.vendor_text = VendorText(lambda: memory)
        game.lua.execute("AP_BRIDGE.shop_locked={enforcer=true,burst_pistol=true}")
        await ctx.tick()
        assert memory.text(base, row) == "AP SENT"
        assert memory.text(base, pistol) == "NO AP CHECK"
        # The early pistol can arrive before a script reload releases the
        # vendor lock. Shared UI strings must still show the weapon's name.
        ctx.items_received.append(NetworkItem(ids(world, "Progressive Burst Pistol")[0], -2, 0, 1))
        await ctx.shop({"shop_helper": "ready", "shop_locked": "enforcer,burst_pistol"})
        assert memory.text(base, pistol) == "BURST PISTOL"
        assert memory.text(base, row) == "AP SENT"
        assert ctx.locked_rows == {"enforcer"}
        game.lua.execute("AP_BRIDGE.shop_locked={burst_pistol=true}")
        await ctx.tick()
        assert memory.text(base, row) == "THE ENFORCER"

        # a death in the game goes to the others, once
        game.fire("PlayerDeathEvent", ClientIndex=0)
        await ctx.tick()
        assert deaths_sent == ["Me was defeated in Rift Apart."]
        await ctx.tick()
        assert len(deaths_sent) == 1

        # someone else's waits out the respawn, then sets the hero's HP to 0; that death is not sent back
        import struct
        from test_vendor_text import FakeMemory
        hero = FakeMemory({0x6000_0000: bytearray(248)})
        hero.write(0x6000_0080, struct.pack("<ff", 200.0, 0.0))
        hero.write(0x6000_0088, struct.pack("<f", 170.0))
        ctx.open_game_memory = lambda: hero
        ctx.on_deathlink({"time": 1.0, "source": "Bob", "cause": "Bob fell"})
        await ctx.tick()
        assert ctx.pending_kill == "Bob"
        game.frame(game.eval("AP_BRIDGE.RESPAWN_FRAMES"))
        await ctx.tick()
        assert ctx.pending_kill is None
        assert struct.unpack("<f", hero.read(0x6000_0088, 4))[0] == 0.0
        assert struct.unpack("<f", hero.read(0x6000_0080, 4))[0] == 200.0        # max HP untouched
        assert any("DeathLink: Bob died" in n for n in game.notices)
        game.frame(10)
        game.fire("PlayerDeathEvent", ClientIndex=0)
        await ctx.tick()
        assert len(deaths_sent) == 1
        await ctx.shutdown()

    asyncio.run(run())


def test_client_without_deathlink_leaves_deaths_alone(world) -> None:
    async def run() -> None:
        game = Game(RATCHETRA)
        ctx = make_context(world, game)
        await ctx.tick()
        game.frame(5)
        game.call("rando_mark_restored")
        game.fire("PlayerDeathEvent", ClientIndex=0)
        await ctx.tick()
        assert "DeathLink" not in ctx.tags
        assert not [m for m in ctx.sent_messages if m.get("cmd") in ("Bounce", "LocationScouts")]
        await ctx.shutdown()

    asyncio.run(run())


def test_client_saves_and_restores_ratchetras_progress(world, tmp_path) -> None:
    asyncio.run(companion_session(world, tmp_path))


async def companion_session(world, tmp_path) -> None:
    game = Game(RATCHETRA)
    ctx = make_context(world, game)
    ctx.companion_on = True
    ctx.companion.game_folder = lambda: str(tmp_path)
    await ctx.tick()
    game.frame(5)
    await ctx.tick()                     # restoring: the client finds nothing saved and starts fresh
    assert "state=ready" in game.call("ap_status")
    lid = game.eval("RANDO.on_gold_bolt('Sargasso 2')")
    ctx.companion_next = 0.0
    await ctx.tick()
    saved = list((tmp_path / "rando_companion" / "randomizer_saves").glob("rando_*.lua"))
    assert saved and lid in saved[0].read_text(encoding="utf-8")

    again = Game(RATCHETRA)              # the game restarted
    ctx.bridge = GameBridge(again)
    ctx.options_sent = False
    await ctx.tick()
    again.frame(5)
    await ctx.tick()
    assert "state=ready" in again.call("ap_status")
    assert again.eval(f"RANDO.state.collected['{lid}']") is True
