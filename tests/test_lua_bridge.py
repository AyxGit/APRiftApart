"""lua/20_ap_bridge.lua against RatchetRA's real scripts (see lua_harness.py). Run with pytest from the repo root."""

from __future__ import annotations

import pytest

pytest.importorskip("lupa")

from lua_harness import ROOT, Game, ratchetra_dir  # noqa: E402

RATCHETRA = ratchetra_dir()
pytestmark = pytest.mark.skipif(RATCHETRA is None, reason="set RATCHETRA_DIR to a RatchetRA checkout")

SEED = "ap-12345678901234567890-1"
OPTIONS = {"armor_pods": True, "collectibles": True, "omega_weapons": True, "arsenal_restored_weapons": False}


def status(game: Game) -> dict[str, str]:
    return dict(part.split("=", 1) for part in game.call("ap_status").split(";") if "=" in part)


def started(game: Game, options: dict | None = None) -> Game:
    """Seed made for the slot, and the companion found no saved progress (the first session of a slot)."""
    assert status(game)["state"] == "waiting"
    game.call("ap_set_seed", SEED, options or OPTIONS)
    assert game.run_until(lambda: status(game)["state"] != "generating"), game.logs[-20:]
    assert status(game)["state"] == "restoring", game.logs[-20:]
    assert game.call("rando_mark_restored") == "ok"
    assert status(game)["state"] == "ready"
    return game


@pytest.fixture()
def game() -> Game:
    return started(Game(RATCHETRA))


def test_full_script_set_shares_pickup_and_shop_events(monkeypatch):
    import lua_harness

    monkeypatch.setattr(lua_harness, "RATCHETRA_SCRIPTS",
                        lua_harness.RATCHETRA_SCRIPTS + ["16_rando_spawners", "17_rando_omega", "enemy"])
    g = Game(RATCHETRA)
    # Even counting ten optional probes missing on Epic, we fit the hook's limit.
    assert sum(len(handlers) for handlers in g.h.events.values()) <= 64
    assert g.eval("AP_BRIDGE.shared_events") == 11
    assert g.eval("rivet.on_event == HARNESS.api and AP_finish_event_setup == nil")
    for name in ("WeaponAddedEvent", "GadgetItemAddedEvent", "PurchaseWeaponEvent", "VendorPurchaseEvent",
                 "WeaponXPEvent", "WeaponLevelUpEvent"):
        assert len(g.h.events[name]) == 1
    started(g, {**OPTIONS, "shop_checks": True})
    g.lua.execute("RANDO_OMEGA.refresh = false")
    before = g.eval("RANDO_REAL.visit_weapons")
    g.fire("WeaponAddedEvent", WeaponType=1001)
    assert g.eval("RANDO_REAL.visit_weapons") == before + 1
    assert g.eval("RANDO_OMEGA.refresh and AP_BRIDGE.weapon_added.type == 1001")
    g.fire("GadgetItemAddedEvent", InventoryHandle=900, ConfigTypeHash=2983765807)
    assert g.eval("RANDO.state.gadgets_seen.omniglove and RANDO_OMEGA.inv_handles[900] ~= nil")


def test_shared_listener_preserves_order_and_survives_registration_and_consumer_errors():
    from lua_harness import EVENTS, STAND_IN
    from lupa.lua54 import LuaRuntime

    lua = LuaRuntime()
    lua.execute(STAND_IN)
    lua.execute("""
        local fail = true
        rivet.on_event = function(...)
            if fail then fail = false; error("not ready") end
            return HARNESS.api(...)
        end
    """)
    lua.execute(EVENTS.read_text(encoding="utf-8"))
    lua.execute("""
        local function on(fn) rivet.on_event("WeaponAddedEvent", fn) end
        assert(not pcall(on, function() error("stale") end))
        HARNESS.sequence = ""
        on(function() HARNESS.sequence = "A"; error("one handler failed") end)
        on(function(ev) HARNESS.sequence = HARNESS.sequence .. ev.fields.WeaponType end)
        assert(AP_finish_event_setup() == 1)
        HARNESS.fire("WeaponAddedEvent", {WeaponType=42})
    """)
    assert lua.eval("HARNESS.sequence") == "A42"
    assert lua.eval("#HARNESS.logs") == 1


def test_companion_waits_for_the_client() -> None:
    fresh = Game(RATCHETRA)
    fresh.frame(30)
    # RatchetRA's companion asks for a random seed: nothing is made until the client names the slot's seed
    assert fresh.call("rando_use_seed", "") == "generating"
    fresh.frame(30)
    assert status(fresh)["state"] == "waiting"
    assert fresh.eval("RANDO_SEED") is None


def test_seed_is_the_slots_and_starts_empty(game: Game) -> None:
    assert status(game)["seed"] == SEED
    assert game.eval("#RANDO_SEED.start.items") == 0
    assert game.eval("RANDO_SEED.settings.shop_weapons") == 0
    assert game.eval("RANDO_SEED.settings.hub") is True
    # nothing was handed out at the start: every starting item comes from the server
    assert game.eval("next(RANDO.state.inventory)") is None
    assert game.eval("next(RANDO.state.access)") is None
    assert game.eval("#(RANDO.state.currency_queue or {})") == 0


def test_options_reach_ratchetra() -> None:
    fresh = Game(RATCHETRA)
    fresh.call("ap_set_seed", SEED, {**OPTIONS, "armor_pods": False, "collectibles": False})
    fresh.run_until(lambda: status(fresh)["state"] != "generating")
    assert fresh.eval("RANDO_SEED.settings.armor") is False
    assert fresh.eval("RANDO_SEED.locations['source:pirate_head']") is None
    assert fresh.eval("RANDO_SEED.locations['spybot:1']") is None


def test_gold_bolt_is_a_check_and_pays_nothing(game: Game) -> None:
    lid = game.eval("RANDO.on_gold_bolt('Sargasso 2')")
    assert lid.startswith("goldbolt:")
    assert game.call("ap_checks", 1) == f"1|{lid}"
    assert game.eval(f"RANDO.state.paid['{lid}']") is True
    # RatchetRA's own placement there was not given
    assert game.eval("next(RANDO.state.inventory)") is None
    assert game.eval("next(RANDO.state.access)") is None
    assert game.eval("#(RANDO.state.currency_queue or {})") == 0
    # the same Gold Bolt again is not a second check
    game.eval("RANDO.on_gold_bolt('Sargasso 2')")
    assert status(game)["checked"] == "1"


def test_story_mission_and_collectible_checks(game: Game) -> None:
    game.eval("RANDO.on_mission_state('MIS_SARG_01_FIRST_VISIT', 4)")
    game.eval("RANDO.on_collectible('spybot', 1234, true)")
    count, _, keys = game.call("ap_checks", 1).partition("|")
    assert "planet:sargasso" in keys.split(",")
    assert "spybot:1" in keys.split(",")
    assert int(count) == len(keys.split(","))


def test_nefarious_city_factory_spybot_and_out_of_order_gold_bolts(game: Game) -> None:
    receive(game, "access:nefarious_city", "omniglove")
    game.fire("GainGoldBoltEvent", BoltName="Nefarious City 1", TotalBolts=1)
    # The factory sends both callbacks with RynoId zero on Epic.
    game.fire("RYNOPlayPickedUpEvent", RynoId=0)
    game.fire("RYNOScriptPickupEvent", RynoId=0)
    game.fire("GainGoldBoltEvent", BoltName="Nefarious City 3", TotalBolts=2)
    assert set(checks(game)) == {"goldbolt:01", "goldbolt:02", "spybot:1"}
    assert game.eval("RANDO.state.collectibles.spybot") == 1
    game.fire("GainGoldBoltEvent", BoltName="Nefarious City 3", TotalBolts=2)
    assert status(game)["checked"] == "3"
    game.fire("GainGoldBoltEvent", BoltName="Nefarious City 2", TotalBolts=3)
    assert set(checks(game)) == {"goldbolt:01", "goldbolt:02", "goldbolt:03", "spybot:1"}


@pytest.mark.parametrize("hub_started", [False, True])
def test_story_missions_are_isolated_by_visit(hub_started: bool) -> None:
    """Replay every mission independently, including revisits before their first visits."""
    import runpy

    data = runpy.run_path(str(ROOT / "worlds" / "rac_rift_apart" / "data.py"))
    story = {k: loc["segment"] for k, loc in data["LOCATIONS"].items() if loc["kind"] in ("planet", "story")}
    assert len(story) == 19
    seen = set()
    for visit in data["SEGMENTS"]:
        for i, mission in enumerate(visit["missions"]):
            g = started(Game(RATCHETRA))
            g.frame(60)
            g.eval("RANDO_HUB.state()").started = hub_started
            assert bool(g.eval("RANDO.hub_active()")) == hub_started
            for state in (0, 1, 2, 3, 5):
                g.fire("MissionStateChangedEvent", MissionName=mission, MissionState=state)
            assert not checks(g) and status(g)["complete"] == "0", mission
            g.fire("MissionStateChangedEvent", MissionName=mission, MissionState=4)
            expected = {k for k, segment in story.items() if segment == visit["id"]} if i == 0 else set()
            before = checks(g)
            assert set(before) & story.keys() == expected, mission
            # Legacy side fallbacks must at least belong to this visit.
            assert all(data["LOCATIONS"][k]["segment"] == visit["id"] for k in before), mission
            assert (status(g)["complete"] == "1") == (visit["kind"] == "finale")
            g.fire("MissionCompleteEvent", MissionName=mission)
            assert checks(g) == before
            seen.update(expected)
    assert seen == story.keys()


def test_prefixes_cups_and_manual_finishes_cannot_pay_story_or_goal(game: Game) -> None:
    for mission in ("MIS_SARG_TEST", "MIS_MEGA_FINAL_UNKNOWN", "MIS_NEFCITY_01_EXTRA", "MIS_SAV_LORE"):
        game.fire("MissionCompleteEvent", MissionName=mission)
    game.fire("MissionCompleteEvent", MissionName="MIS_ZURK_ARENA_BRONZE_CUP")
    assert checks(game) == ["side:zurkies_bronze"]
    game.lua.execute("""
        RANDO_HUB.finish(RANDO_HUB.dest('nefcity_1'), 'by hand')
        RANDO_HUB.finish(RANDO_HUB.dest('finale'), 'by hand')
    """)
    assert checks(game) == ["side:zurkies_bronze"]
    assert status(game)["complete"] == "0"


def test_parade_skip_without_an_event_needs_a_confirmed_write(game: Game) -> None:
    game.lua.execute("""
        RANDO_CAMPAIGN_RT.native_ok = function(op) return op == 'set_state' end
        RANDO_CAMPAIGN_RT.mission_call = function(op, name, cb, state)
            assert(op == 'set_state' and name == 'MIS_INTRO' and state == 4)
            RANDO_CAMPAIGN_RT.known[name] = {state = state}
            cb({kind=op, name=name, code=11, after=state})
        end
    """)
    assert not game.eval("RANDO.collect('planet:corson_v', 'destination corson_intro finished')")
    game.eval("RANDO_HUB.end_prologue()")
    assert checks(game) == ["planet:corson_v"]
    game.fire("MissionCompleteEvent", MissionName="MIS_INTRO")
    assert checks(game) == ["planet:corson_v"]


def test_story_query_discards_a_scan_across_loads(game: Game) -> None:
    game.lua.execute("""
        RANDO_CAMPAIGN_RT.native_ok = function(op) return op == 'query' end
        RANDO_CAMPAIGN_RT.refresh = function(names, cb) HARNESS.reply = cb end
    """)
    run = int(status(game)["run"])
    assert game.call("ap_story", "ap-other", run, True) == "game or slot changed"
    assert game.call("ap_story", SEED, run + 1, True) == "game or slot changed"
    assert game.h.reply is None
    assert game.call("ap_story", SEED, run, True) == "pending"
    game.lua.execute("RANDO.loads_seen = (RANDO.loads_seen or 0) + 1; HARNESS.reply({MIS_INTRO={code=11, after=4}})")
    assert game.call("ap_story", SEED, run, False) == "scene changed"
    assert not checks(game)


def test_story_checks_survive_restore_without_inventing_a_revisit(game: Game) -> None:
    game.fire("MissionCompleteEvent", MissionName="MIS_SARG_01_FIRST_VISIT")
    exported = game.eval("rando_export_chunk(1)")
    later = Game(RATCHETRA)
    later.call("ap_set_seed", SEED, OPTIONS)
    assert later.run_until(lambda: status(later)["state"] == "restoring")
    later.fire("MissionCompleteEvent", MissionName="MIS_SARG_02_REVISIT_SHIPS")
    assert not checks(later)
    assert later.eval(f"rando_import_state((function() {exported} end)())")
    later.fire("MissionCompleteEvent", MissionName="MIS_SARG_01_FIRST_VISIT")
    later.fire("MissionCompleteEvent", MissionName="MIS_SARG_01_CLANKPUZZLE")
    assert checks(later) == ["planet:sargasso"]
    later.fire("MissionCompleteEvent", MissionName="MIS_SARG_02_REVISIT_SHIPS")
    assert set(checks(later)) == {"planet:sargasso", "story2:sargasso", "side:sargasso_trudi"}


def test_items_are_given_once_in_order(game: Game) -> None:
    batch = [["access:savali", ""], ["weapon:enforcer", "Bob"], ["filler:bolts:2500", ""]]
    assert game.call("ap_receive", 1, batch) == "3"
    assert game.eval("RANDO.state.access.savali") is True
    assert game.eval("RANDO.state.inventory['weapon:enforcer']") is True
    assert game.eval("#RANDO.state.currency_queue") == 1
    assert game.eval("RANDO.state.currency_queue[1].why") == "ap:3"
    assert game.eval("RANDO.state.currency_queue[1].count") == 2500
    game.frame(2)
    assert any("Received Enforcer from Bob" in n for n in game.notices)

    # the client sends the whole list again after a reconnect: nothing is given twice
    assert game.call("ap_receive", 1, batch + [["omniglove", ""]]) == "4"
    assert game.eval("#RANDO.state.currency_queue") == 1
    assert game.eval("RANDO.state.inventory['omniglove']") is True

    # a gap (item 6 before item 5) stops the batch
    assert game.call("ap_receive", 6, [["weapon:ricochet", ""]]) == "4"
    assert game.eval("RANDO.state.inventory['weapon:ricochet']") is None


def test_rejected_receipt_stops_batch_and_corrected_replay_only_grants_the_suffix(game: Game) -> None:
    batch = [["filler:bolts:2500", ""], ["unknown", "Bob"], ["glitch", "Bob"]]
    for _ in range(2):
        assert game.call("ap_receive", 1, batch) == "1"
        assert status(game)["received"] == "1"
        assert not game.eval("RANDO.state.inventory.glitch")
    assert status(game)["delivery_error"]
    batch[1][0] = "access:savali"
    assert game.call("ap_receive", 1, batch) == "3"
    assert game.eval("RANDO.state.access.savali and RANDO.state.inventory.glitch")
    assert game.eval("#RANDO.state.currency_queue") == 1
    assert not status(game).get("delivery_error")


def test_failed_currency_queue_is_retryable(game: Game) -> None:
    game.lua.execute("HARNESS.give = RANDO_REAL.give_currency; RANDO_REAL.give_currency = function() return false end")
    batch = [["filler:raritanium:25", "Bob"], ["access:savali", ""]]
    assert game.call("ap_receive", 1, batch) == "0"
    assert game.eval("#RANDO.state.currency_queue == 0 and #AP_BRIDGE.rari_given == 0")
    assert not game.eval("RANDO.state.access.savali")
    game.lua.execute("RANDO_REAL.give_currency = HARNESS.give")
    for _ in range(2):
        assert game.call("ap_receive", 1, batch) == "2"
    assert game.eval("#RANDO.state.currency_queue == 1 and #AP_BRIDGE.rari_given == 1")
    assert game.eval("RANDO.state.currency_queue[1].why") == "ap:1"


@pytest.mark.parametrize("item", ["glitch", "progressive:enforcer"])
def test_unrecorded_grant_does_not_consume_receipt_or_unlock_a_level(item) -> None:
    game = progressive_game()
    game.lua.execute("HARNESS.grant = RANDO.grant; RANDO.grant = function() end")
    batch = [[item, "Bob"]]
    assert game.call("ap_receive", 1, batch) == "0"
    assert game.eval("AP_BRIDGE.copies('weapon:enforcer')") == 0
    game.lua.execute("RANDO.grant = HARNESS.grant")
    assert game.call("ap_receive", 1, batch) == "1"
    assert game.eval("RANDO.state.inventory.glitch or RANDO.state.inventory['weapon:enforcer']")


def test_old_run_cannot_accept_a_batch_or_supply_checks(game: Game) -> None:
    before = status(game)
    game.eval("RANDO.reset_for_new_game('the prologue started')")
    args = (before["seed"], int(before["run"]), before["boot"])
    assert game.call("ap_receive", 1, [["glitch", "Bob"]], *args) == "wait"
    assert not game.eval("RANDO.state.inventory.glitch")
    assert game.call("ap_checks", 1, *args) == "wait"


def test_items_wait_until_the_save_is_restored() -> None:
    fresh = Game(RATCHETRA)
    fresh.call("ap_set_seed", SEED, OPTIONS)
    fresh.run_until(lambda: status(fresh)["state"] != "generating")
    assert fresh.call("ap_receive", 1, [["access:savali", ""]]) == "wait"


def test_identical_short_bolt_sends_queue_separately_in_the_center(game: Game):
    # Hero Level 5 and the first Ardolis story check both paid Relay 10,000 Bolts.
    message = "Sent 10000 Bolts to Relay"
    game.lua.execute("""
        HARNESS.sends = {}
        rivet.notify = function(text, opts)
            if text:match("^Sent ") then
                table.insert(HARNESS.sends, {text=text, kind=opts.type, duration=opts.duration, at=rivet.time()})
            end
        end
    """)
    for _ in range(2):
        assert game.call("ap_say", message) == "ok"
    game.frame(175)
    assert len(game.h.sends) == 1
    game.frame(30)
    assert len(game.h.sends) == 2
    for i in (1, 2):
        entry = game.h.sends[i]
        assert (entry.text, entry.kind, entry.duration) == (message, "center", 3)
    assert game.h.sends[2].at >= game.h.sends[1].at + 3


def test_center_messages_keep_full_names_and_wait_their_turn(game: Game):
    game.lua.execute("""
        HARNESS.hud = {}
        rivet.notify = function(text, opts)
            HARNESS.hud[text] = {kind=opts.type, duration=opts.duration}
        end
    """)
    long_send = "Sent Progressive Burst Pistol to A Very Long Player Name"
    assert game.call("ap_say", long_send) == "ok"
    assert game.call("ap_receive", 1, [["omniglove", "Relay", "Omniglove"], ["filler:bolts:2500", "Bo", "2500 Bolts"]]) == "2"
    game.frame(1)
    assert game.h.hud[long_send].kind == "center" and game.h.hud[long_send].duration == 4
    game.frame(210)
    assert game.h.hud["Received Omniglove from Relay"] is None
    game.frame(60)
    assert game.h.hud["Received Omniglove from Relay"].kind == "center"
    game.frame(200)
    assert game.h.hud["Received 2500 Bolts from Bo"].kind == "corner"
    location = "Archipelago: Nefarious City First Story Mission"
    game.lua.globals().RANDO.say(location, game.lua.table_from({"type": "corner", "duration": 3}))
    assert game.h.hud[location] is None
    game.frame(200)
    assert game.h.hud[location].kind == "center"


def test_receipt_queue_waits_for_shop_close_and_avoids_echo(game: Game):
    game.fire("UIWeaponVendorOpenEvent")
    batch = [["glitch", "Bob", "Glitch"]]
    assert game.call("ap_receive", 1, batch) == "1"
    assert game.call("ap_receive", 1, batch) == "1"
    assert game.call("ap_say", "Sent Moon Pearl to Ada") == "ok"
    game.frame(250)
    assert not any("Received Glitch from Bob" in n or "Sent Moon Pearl" in n for n in game.notices)
    game.fire("UIWeaponVendorCloseEvent")
    game.frame(2)
    assert any("Received Glitch from Bob" in n for n in game.notices)
    assert not any("Sent Moon Pearl" in n for n in game.notices)
    game.frame(400)
    assert sum("Received Glitch from Bob" in n for n in game.notices) == 1
    assert sum("Sent Moon Pearl to Ada" in n for n in game.notices) == 1


def test_omega_scan_is_quiet_but_upgrades_still_appear(game: Game):
    game.lua.execute("""
      AP_BRIDGE.options.omega_weapons = false
      RANDO.say("Randomizer: Omega ready - 20 weapons found")
      RANDO.say("Randomizer: 20 weapons found, Omega not trusted yet (see rivet.log)")
      AP_BRIDGE.options.omega_weapons = true
      RANDO.say("Randomizer: Omega ready - 22 weapons found")
      RANDO.say("Omega Enforcer upgraded")
    """)
    assert not any("weapons found" in n for n in game.notices)
    assert any("Omega ready - 20" in n for n in game.logs)
    assert any("Omega Enforcer upgraded" in n for n in game.notices)


def test_received_index_is_saved_with_ratchetras_state(game: Game) -> None:
    game.call("ap_receive", 1, [["access:savali", ""], ["weapon:enforcer", ""]])
    exported = game.eval("rando_export_chunk(1)")
    assert '["ap_received"]=2' in exported

    # the next session: the companion restores the saved state, and the client continues from item 3
    later = Game(RATCHETRA)
    later.call("ap_set_seed", SEED, OPTIONS)
    later.run_until(lambda: status(later)["state"] != "generating")
    assert later.eval(f"rando_import_state((function() {exported} end)())") is True
    assert status(later)["received"] == "2"
    assert later.call("ap_receive", 1, [["access:savali", ""], ["weapon:enforcer", ""], ["glitch", ""]]) == "3"


def test_finale_reports_the_goal(game: Game) -> None:
    assert status(game)["complete"] == "0"
    game.eval("RANDO.on_mission_state('MIS_MEGA_FINALE', 4)")
    assert status(game)["complete"] == "1"


def test_another_slot_is_refused(game: Game) -> None:
    assert game.call("ap_set_seed", "ap-999-2", OPTIONS) == "wrong_seed"


def test_fixed_seed_setting_is_refused() -> None:
    settings = (RATCHETRA / "SOURCE" / "Lua" / "04_rando_settings.lua").read_text(encoding="utf-8")
    fixed = settings.replace('seed = "random"', 'seed = "my-own-seed"', 1)
    assert fixed != settings
    game = Game(RATCHETRA, settings=fixed)
    game.call("rando_set_arsenal", False)       # the companion's ARSENAL_RESTORED answer
    game.frame(5)
    assert status(game)["state"] == "failed"
    assert "random" in status(game).get("error", "")


def test_spoiler_says_where_the_placements_are(game: Game) -> None:
    assert "Archipelago" in game.eval("RANDO_GEN.spoiler(RANDO_SEED)")


def test_without_the_bridge_ratchetra_pays_its_own_items() -> None:
    """The harness itself: plain RatchetRA pays a Gold Bolt from its own placement."""
    plain = Game(RATCHETRA, bridge=False)
    plain.eval("rando_use_seed('plain-seed')")
    plain.eval("rando_set_arsenal(false)")
    plain.run_until(lambda: plain.eval("RANDO_SEED") is not None)
    plain.eval("rando_mark_restored()")
    lid = plain.eval("RANDO.on_gold_bolt('Sargasso 2')")
    assert plain.eval(f"RANDO.state.paid['{lid}']") is True
    assert plain.eval("next(RANDO.state.inventory)") is not None or \
        plain.eval("#(RANDO.state.currency_queue or {})") > 0 or plain.eval("next(RANDO.state.access)") is not None


# ---------------------------------------------------------------------------------------------- 0.2.0: level-ups
def checks(game: Game) -> list[str]:
    count, _, keys = game.call("ap_checks", 1).partition("|")
    listed = [k for k in keys.split(",") if k]
    assert int(count) == len(listed)
    return listed


def test_weapon_level_up_is_a_check(game: Game) -> None:
    # the events count levels from 0: NewLevel=1 is level 2 on the game's screens
    game.fire("WeaponLevelUpEvent", WeaponName="WEAPON_ENFORCER", PrevLevel=0, NewLevel=1)
    assert checks(game) == ["weaponlevel:enforcer:2"]
    assert status(game)["checked"] == "1"
    assert status(game)["levels"] == "1"
    # a level-up the bridge missed (scripts installed late) is counted with the next one
    game.fire("WeaponLevelUpEvent", WeaponName="WEAPON_ENFORCER", PrevLevel=2, NewLevel=3)
    assert checks(game) == ["weaponlevel:enforcer:2", "weaponlevel:enforcer:3", "weaponlevel:enforcer:4"]
    # nothing is paid for it: no RatchetRA item, no currency
    assert game.eval("next(RANDO.state.inventory)") is None
    assert game.eval("#(RANDO.state.currency_queue or {})") == 0


def test_weapon_names_the_game_uses(game: Game) -> None:
    """Event names are matched like RatchetRA matches its purchase events (WEAPON_MRFUNGI is mr_fungi)."""
    game.fire("WeaponLevelUpEvent", WeaponName="WEAPON_MRFUNGI", NewLevel=1)
    game.fire("WeaponLevelUpEvent", WeaponName="Blackhole Storm", NewLevel=1)
    assert {"weaponlevel:mr_fungi:2", "weaponlevel:blackhole_storm:2"} <= set(checks(game))


def test_unknown_weapon_level_up_is_logged(game: Game) -> None:
    game.fire("WeaponLevelUpEvent", WeaponName="WEAPON_NOT_A_THING", NewLevel=3)
    assert checks(game) == []
    assert any("unknown weapon" in line for line in game.logs)


def test_level_ups_as_the_game_sent_them(game: Game) -> None:
    """The fields recorded in the game (3.630.1.0, Epic): the events count levels from 0, the screens from 1."""
    # the Burst Pistol going from level 2 to level 3 on screen (its level 2 happened before the recording)
    game.fire("WeaponLevelUpEvent", WeaponName="BurstPistol", PrevLevel=1, NewLevel=2, CurrentXP=63613,
              ItemHandle=6391062)
    # the Enforcer, bought at Ms. Zurkon at level 1, reaching level 2
    game.fire("WeaponLevelUpEvent", WeaponName="ProtoShotgun", PrevLevel=0, NewLevel=1, CurrentXP=29387,
              ItemHandle=12591711)
    # Ratchet's first level-up: his maximum health went from 100 to 200
    game.fire("HeroLevelUpBeginEvent", Level=1)
    assert set(checks(game)) == {"weaponlevel:burst_pistol:2", "weaponlevel:burst_pistol:3",
                                 "weaponlevel:enforcer:2", "herolevel:2"}
    # the last level check of a weapon (level 5) comes with NewLevel=4
    game.fire("WeaponLevelUpEvent", WeaponName="ProtoShotgun", PrevLevel=3, NewLevel=4)
    assert "weaponlevel:enforcer:5" in checks(game)


def test_hero_level_up_is_a_check(game: Game) -> None:
    game.fire("HeroLevelUpBeginEvent", Level=3)                  # counted from 0 too: Level=3 is hero level 4
    assert checks(game) == ["herolevel:2", "herolevel:3", "herolevel:4"]


def test_level_ups_wait_for_the_restore() -> None:
    fresh = Game(RATCHETRA)
    fresh.call("ap_set_seed", SEED, OPTIONS)
    fresh.run_until(lambda: status(fresh)["state"] != "generating")
    fresh.fire("HeroLevelUpBeginEvent", Level=1)          # before the companion restored the save
    assert status(fresh)["levels"] == "0"
    fresh.call("rando_mark_restored")
    fresh.frame(120)
    assert checks(fresh) == ["herolevel:2"]


def test_level_ups_are_saved_and_merged(game: Game) -> None:
    game.fire("HeroLevelUpBeginEvent", Level=2)
    exported = game.eval("rando_export_chunk(1)")
    assert "herolevel:3" in exported
    assert "ap_levels" in game.eval("table.concat(RANDO.MERGE_SETS, ',')")

    later = Game(RATCHETRA)
    later.call("ap_set_seed", SEED, OPTIONS)
    later.run_until(lambda: status(later)["state"] != "generating")
    assert later.eval(f"rando_import_state((function() {exported} end)())") is True
    assert set(checks(later)) == {"herolevel:2", "herolevel:3"}


def test_no_level_checks_outside_archipelago() -> None:
    plain = Game(RATCHETRA)                     # no seed asked for
    plain.fire("HeroLevelUpBeginEvent", Level=5)
    assert plain.call("ap_checks", 1) == "0|"


# ---------------------------------------------------------------------------------------------- 0.2.0: multipliers
ECONOMY = dict(BoltMultiplier=1.0, HeroXPMultiplier=1.0, WpnXPMultiplier=1.0, RaritaniumMultiplier=0.0,
               ChallengeBoltMultiplier=1.5, ChallengeHeroXPMultiplier=1.0, ChallengeWpnXPMultiplier=1.0,
               ChallengeRaritaniumMultiplier=0.0)
MULTIPLIED = {**OPTIONS, "bolt_multiplier": 3, "raritanium_multiplier": 2, "weapon_xp_multiplier": 1,
              "hero_xp_multiplier": 4}


def test_multipliers_are_written() -> None:
    game = started(Game(RATCHETRA), MULTIPLIED)
    assert status(game)["econ"] == "waiting"             # no level has loaded its economy config yet
    game.load_config("AAAA000000000001", "LevelEconomyDataConfig", **ECONOMY)
    game.frame(120)
    cfg = game.config("AAAA000000000001")
    assert cfg["BoltMultiplier"] == 3.0
    assert cfg["ChallengeBoltMultiplier"] == 4.5          # the authored value, multiplied
    assert cfg["RaritaniumMultiplier"] == 2.0             # an authored 0 counts as 1
    assert cfg["HeroXPMultiplier"] == 4.0
    assert cfg["WpnXPMultiplier"] == 1.0                  # x1: left alone
    assert status(game)["econ"] == "on"


def test_multipliers_come_back_after_a_level_load() -> None:
    game = started(Game(RATCHETRA), MULTIPLIED)
    game.load_config("AAAA000000000001", "LevelEconomyDataConfig", **ECONOMY)
    game.frame(120)
    writes = game.eval("HARNESS.config_writes")
    game.frame(240)
    assert game.eval("HARNESS.config_writes") == writes   # locked values are not written again
    game.load_config("AAAA000000000001", "LevelEconomyDataConfig", **ECONOMY)   # the level reloads it
    assert game.config("AAAA000000000001")["BoltMultiplier"] == 1.0
    game.frame(120)
    assert game.config("AAAA000000000001")["BoltMultiplier"] == 3.0
    assert game.config("AAAA000000000001")["ChallengeBoltMultiplier"] == 4.5   # not 13.5: from the authored value


def test_economy_pass_spreads_sixteen_records_over_frames_and_drops_stale_ids():
    game = started(Game(RATCHETRA), MULTIPLIED)
    for i in range(16):
        game.load_config(str(i), "LevelEconomyDataConfig", **ECONOMY)
    game.lua.execute("AP_BRIDGE.frames = 119")
    game.frame(1)
    assert sum(game.config(str(i))["BoltMultiplier"] == 3 for i in range(16)) == 2
    game.lua.execute("RANDO.loading = true; AP_BRIDGE.apply_economy(); RANDO.loading = false")
    assert game.eval("AP_BRIDGE.econ.batch") is None
    game.frame(128)
    assert all(game.config(str(i))["BoltMultiplier"] == 3 for i in range(16))
    assert game.eval("AP_BRIDGE.econ.configs") == 16


def test_multiplier_timeout_after_native_write_cannot_double_a_rate():
    game = started(Game(RATCHETRA), MULTIPLIED)
    ref = "AAAA000000000001"
    game.load_config(ref, "LevelEconomyDataConfig", **ECONOMY)
    game.lua.execute("""
        local set = rivet.config_set
        rivet.config_set = function(id, field, value)
            local previous = set(id, field, value)
            if field == 'BoltMultiplier' then error('ran past the frame budget') end
            return previous
        end
    """)
    game.frame(120)
    assert status(game)["econ"] == "error"
    assert game.config(ref)["BoltMultiplier"] == 3
    game.frame(120)
    assert game.config(ref)["BoltMultiplier"] == 3
    assert status(game)["econ"] == "on"


def test_multipliers_off_by_default() -> None:
    game = started(Game(RATCHETRA))
    game.load_config("AAAA000000000001", "LevelEconomyDataConfig", **ECONOMY)
    game.frame(240)
    assert game.config("AAAA000000000001")["BoltMultiplier"] == 1.0
    assert game.eval("HARNESS.config_writes") is None
    assert status(game)["econ"] == "off"


def test_multipliers_need_an_archipelago_seed() -> None:
    plain = Game(RATCHETRA)
    plain.load_config("AAAA000000000001", "LevelEconomyDataConfig", **ECONOMY)
    plain.eval("(function() AP_BRIDGE.options = { bolt_multiplier = 5 } end)()")
    plain.frame(240)
    assert plain.config("AAAA000000000001")["BoltMultiplier"] == 1.0


def test_multiplier_refused_by_the_game() -> None:
    game = started(Game(RATCHETRA), MULTIPLIED)
    game.load_config("AAAA000000000001", "LevelEconomyDataConfig", Comment="no multiplier fields here")
    game.load_config("AAAA000000000002", "LevelEconomyDataConfig", **{**ECONOMY, "BoltMultiplier": "text"})
    game.frame(120)
    assert status(game)["econ"] in ("on", "error")
    assert game.config("AAAA000000000002")["HeroXPMultiplier"] == 4.0   # the other fields still written


def test_options_sent_again_after_the_seed_exists() -> None:
    """The client sends the slot's options again after a reconnect: the bridge takes them and writes."""
    game = started(Game(RATCHETRA))
    game.load_config("AAAA000000000001", "LevelEconomyDataConfig", **ECONOMY)
    assert game.call("ap_set_seed", SEED, MULTIPLIED) == "ready"
    assert game.config("AAAA000000000001")["BoltMultiplier"] == 3.0


# ---------------------------------------------------------------------------------------------- 0.2.0: progressive
PROGRESSIVE = {**OPTIONS, "progressive_weapons": 1,
               "progressive_steps": {"weapon:enforcer": 6, "weapon:burst_pistol": 6, "weapon:combuster": 5}}
THRESHOLD = {2: 1000, 3: 3000, 4: 6000, 5: 10000}      # the stand-in game's XP table for the Enforcer


def progressive_game(records: bool = True) -> Game:
    game = started(Game(RATCHETRA), PROGRESSIVE)
    if records:
        game.weapon_records(enforcer=0)
    return game


def receive(game: Game, *keys: str) -> None:
    first = int(status(game)["received"]) + 1
    assert game.call("ap_receive", first, [[k, ""] for k in keys]) == str(first + len(keys) - 1)


def level_of(xp: int) -> int:
    return 1 + sum(1 for need in THRESHOLD.values() if xp >= need)


def play(game: Game, frames: int, gain: int = 0, every: int = 20) -> None:
    """The stand-in game: the Enforcer earns `gain` XP every `every` frames and reports its level-ups."""
    level = level_of(game.xp("enforcer"))
    for _ in range(frames // every):
        game.set_xp("enforcer", game.xp("enforcer") + gain)
        game.frame(every)
        xp = game.xp("enforcer")
        if level_of(xp) > level:
            game.fire("WeaponLevelUpEvent", WeaponName="WEAPON_ENFORCER", PrevLevel=level - 1,
                      NewLevel=level_of(xp) - 1, CurrentXP=xp)
        level = level_of(game.xp("enforcer"))


def test_first_copy_gives_the_weapon() -> None:
    game = progressive_game()
    receive(game, "progressive:enforcer")
    assert game.eval("RANDO.state.inventory['weapon:enforcer']") is True
    receive(game, "progressive:enforcer")
    assert game.eval("AP_BRIDGE.cap('weapon:enforcer')") == 2
    assert any("up to level 2" in n for n in game.notices)


def test_last_copy_gives_the_omega_upgrade() -> None:
    game = progressive_game()
    receive(game, *["progressive:enforcer"] * 5)
    assert game.eval("RANDO.state.inventory['omega:enforcer']") is None
    assert game.eval("AP_BRIDGE.cap('weapon:enforcer')") == 5
    receive(game, "progressive:enforcer")
    assert game.eval("RANDO.state.inventory['omega:enforcer']") is True
    assert game.eval("AP_BRIDGE.cap('weapon:enforcer')") is None          # no cap: up to 10 with Omega


def test_burst_pistol_first_copy_grants_after_parade_skip() -> None:
    game = progressive_game()
    game.weapon_records(burst_pistol=450)
    game.frame(30)
    assert game.xp("burst_pistol") == 450
    assert game.eval("RANDO.state.inventory['weapon:burst_pistol']") is None
    receive(game, "progressive:burst_pistol")
    assert game.eval("RANDO.state.inventory['weapon:burst_pistol']") is True
    assert game.eval("RANDO.state.real['weapon:burst_pistol'].status") == "queued"
    assert game.eval("AP_BRIDGE.cap('weapon:burst_pistol')") == 1
    game.frame(30)
    assert game.xp("burst_pistol") == 0
    assert game.call("ap_receive", 1, [["progressive:burst_pistol", ""]]) == "1"
    assert game.eval("AP_BRIDGE.copies('weapon:burst_pistol')") == 1
    receive(game, "progressive:burst_pistol")
    assert game.eval("AP_BRIDGE.cap('weapon:burst_pistol')") == 2


def test_burst_pistol_already_owned_is_not_queued_again() -> None:
    game = progressive_game()
    game.fire("PurchaseWeaponEvent", WeaponName="BurstPistol")
    assert game.eval("RANDO.state.real['weapon:burst_pistol'].status") == "owned"
    receive(game, "progressive:burst_pistol")
    assert game.eval("RANDO.state.inventory['weapon:burst_pistol']") is True
    assert game.eval("RANDO.state.real['weapon:burst_pistol'].status") == "owned"
    assert game.eval("RANDO.state.real['weapon:burst_pistol'].tries") == 0


@pytest.mark.parametrize("rate", [1, 3])
def test_weapon_economy_while_inventory_is_rebuilding(rate):
    game = started(Game(RATCHETRA), {**PROGRESSIVE, "weapon_xp_multiplier": rate})
    original = {**ECONOMY, "WpnXPMultiplier": 10.0, "ChallengeWpnXPMultiplier": 12.5}
    ref = "AAAA000000000001"
    game.load_config(ref, "LevelEconomyDataConfig", **original)
    game.frame(120)
    assert game.config(ref)["WpnXPMultiplier"] == 10 * rate
    receive(game, "progressive:burst_pistol", "progressive:enforcer")
    game.frame(10)
    assert status(game)["caps"] == "waiting"
    assert game.config(ref)["WpnXPMultiplier"] == 10 * rate
    assert game.config(ref)["ChallengeWpnXPMultiplier"] == 12.5 * rate
    game.load_config(ref, "LevelEconomyDataConfig", **original)
    game.lua.execute("RANDO.loads_seen=(RANDO.loads_seen or 0)+1")
    game.frame(120)
    assert game.config(ref)["WpnXPMultiplier"] == 10 * rate
    receive(game, "progressive:burst_pistol")
    game.frame(10)
    assert game.config(ref)["WpnXPMultiplier"] == 10 * rate
    assert game.config(ref)["ChallengeWpnXPMultiplier"] == 12.5 * rate
    game.frame(240)
    assert game.config(ref)["WpnXPMultiplier"] == 10 * rate
    game.fire("WeaponLevelUpEvent", WeaponName="BurstPistol", PrevLevel=0, NewLevel=1, CurrentXP=17500)
    game.frame(10)
    assert game.config(ref)["WpnXPMultiplier"] == 10 * rate
    assert game.config(ref)["HeroXPMultiplier"] == original["HeroXPMultiplier"]
    assert game.config(ref)["BoltMultiplier"] == original["BoltMultiplier"]


def ardolis_enforcer_record(monkeypatch):
    import lua_harness

    monkeypatch.setattr(lua_harness, "RATCHETRA_SCRIPTS", lua_harness.RATCHETRA_SCRIPTS + ["17_rando_omega"])
    g = progressive_game(records=False)
    receive(g, "progressive:enforcer", "progressive:enforcer")
    g.lua.execute("""
        local H,O=HARNESS,RANDO_OMEGA
        -- Actual Epic Enforcer through the two ammo fields on Ardolis.
        H.record = "93e7b93f4512869b01000000ea03133e65d100000000904100009041"..("00"):rep(109)
        O.inv = {route="type data",hero_owned=true,records={enforcer={id_at=0x10000,class="GameWeaponItem"}}}
        O.ddl_layout = {live=false,verified=true,omega=184,id=48}
        RANDO.state.ap_wxp["weapon:enforcer"]={floor=29184,level=2}
        rivet.read=function(addr,n)
            local i=(tonumber(addr,16)-0x10000)*2
            return H.record:sub(i+1,i+n*2)
        end
        rivet.write=function(addr,bytes)
            assert(tonumber(addr,16)==0x10010)
            H.write=bytes:gsub("%s","")
            H.record=H.record:sub(1,32)..H.write..H.record:sub(41)
        end
    """)
    return g


def test_ardolis_padded_slot_reaches_the_real_omega_xp_writer(monkeypatch):
    g = ardolis_enforcer_record(monkeypatch)
    assert g.eval("RANDO_OMEGA.xp_holder('enforcer')") is None
    assert g.eval("(AP_BRIDGE.read_xp('weapon:enforcer'))") == 53605
    g.lua.execute("AP_BRIDGE.cap_pass()")
    assert g.h.write == "00720000"
    assert g.eval("(AP_BRIDGE.read_xp('weapon:enforcer'))") == 29184
    assert not checks(g)


@pytest.mark.parametrize("change", [
    "HARNESS.record='00'..HARNESS.record:sub(3)",  # different weapon
    "HARNESS.record=HARNESS.record:gsub('01000000ea03','02000000ea03')",  # unexpected count
    "HARNESS.record=HARNESS.record:gsub('ea03133e','9713133e')",  # placeholder 5015 with high bytes
    "HARNESS.record=HARNESS.record:gsub('ea03133e','97130000')",
    "HARNESS.record=HARNESS.record:sub(1,36)",
    "RANDO_OMEGA.inv.hero_owned=false",
    "RANDO_OMEGA.ddl_layout.verified=false",
    "RANDO.state.inventory['weapon:enforcer']=nil",
    "RANDO.loading=true",
])
def test_padded_slot_rejects_unverified_or_unowned_record(monkeypatch, change):
    g = ardolis_enforcer_record(monkeypatch)
    g.lua.execute(change)
    assert g.eval("(AP_BRIDGE.read_xp('weapon:enforcer'))") is None
    g.lua.execute("AP_BRIDGE.cap_pass()")
    assert g.h.write is None


def test_xp_event_only_clamps_the_named_capped_weapon_on_next_frame():
    game = progressive_game()
    receive(game, "progressive:burst_pistol", "progressive:enforcer", "progressive:enforcer")
    game.weapon_records(enforcer=460, burst_pistol=127)
    game.fire("WeaponXPEvent", WeaponName="ProtoShotgun", Amount=460, CareerAmount=460)
    game.fire("WeaponXPEvent", WeaponName="BurstPistol", Amount=127, CareerAmount=127)
    game.frame(1)
    assert game.xp("burst_pistol") == 0 and game.xp("enforcer") == 460
    assert not checks(game)


def test_capped_weapon_is_locked_at_the_start_of_its_level() -> None:
    game = progressive_game()
    receive(game, "progressive:enforcer")                              # cap 1
    play(game, 200, gain=300)                                          # 3000 XP earned: more than level 2 needs
    assert game.xp("enforcer") < THRESHOLD[2]                          # never reached level 2
    assert game.xp("enforcer") == 0                                    # locked where level 1 began: nothing banked
    assert "weaponlevel:enforcer:2" not in checks(game)
    assert status(game)["caps"] == "on"
    assert game.eval("RANDO.state.ap_wxp['weapon:enforcer'].bank") is None

    receive(game, "progressive:enforcer")                              # cap 2: it earns again
    play(game, 400, gain=300)
    assert "weaponlevel:enforcer:2" in checks(game)
    assert level_of(game.xp("enforcer")) == 2                          # and stops at the new cap
    assert "weaponlevel:enforcer:3" not in checks(game)

    receive(game, *["progressive:enforcer"] * 4)                       # every copy: no cap left
    play(game, 2000, gain=300)
    assert "weaponlevel:enforcer:3" in checks(game)


def test_rollover_past_the_cap_goes_back_and_waits() -> None:
    game = progressive_game()
    receive(game, "progressive:enforcer")                              # cap 1
    game.set_xp("enforcer", 1200)                                      # a whole level between two looks
    game.fire("WeaponLevelUpEvent", WeaponName="WEAPON_ENFORCER", PrevLevel=0, NewLevel=1, CurrentXP=1200)
    game.frame(20)
    assert game.xp("enforcer") == 0
    assert "weaponlevel:enforcer:2" not in checks(game)
    assert any("capped at level 1" in n for n in game.notices)


def test_cap_without_weapon_records() -> None:
    """Records not found (or not trusted): XP is not touched, only the level checks wait for the copies."""
    game = progressive_game(records=False)
    receive(game, "progressive:enforcer")
    game.fire("WeaponLevelUpEvent", WeaponName="WEAPON_ENFORCER", PrevLevel=0, NewLevel=2, CurrentXP=3100)
    assert checks(game) == []
    assert status(game)["caps"] == "waiting"
    receive(game, "progressive:enforcer")
    assert checks(game) == ["weaponlevel:enforcer:2"]
    receive(game, "progressive:enforcer")
    assert checks(game) == ["weaponlevel:enforcer:2", "weaponlevel:enforcer:3"]


def test_no_cap_without_progressive_weapons() -> None:
    game = started(Game(RATCHETRA))
    game.weapon_records(enforcer=0)
    game.call("ap_receive", 1, [["weapon:enforcer", ""]])
    game.set_xp("enforcer", 3100)
    game.fire("WeaponLevelUpEvent", WeaponName="WEAPON_ENFORCER", PrevLevel=0, NewLevel=2, CurrentXP=3100)
    game.frame(100)
    assert game.xp("enforcer") == 3100
    assert checks(game) == ["weaponlevel:enforcer:2", "weaponlevel:enforcer:3"]
    assert status(game)["caps"] == "off"


def test_progressive_copies_are_saved() -> None:
    game = progressive_game()
    receive(game, "progressive:enforcer", "progressive:enforcer")
    exported = game.eval("rando_export_chunk(1)")
    assert "ap_progressive" in game.eval("table.concat(RANDO.MERGE_SETS, ',')")

    later = Game(RATCHETRA)
    later.call("ap_set_seed", SEED, PROGRESSIVE)
    later.run_until(lambda: status(later)["state"] != "generating")
    assert later.eval(f"rando_import_state((function() {exported} end)())") is True
    assert later.eval("AP_BRIDGE.cap('weapon:enforcer')") == 2


# ---------------------------------------------------------------------------------------------- 0.3.0: weapon XP items
def omega_xp_request(game: Game, answer: str) -> None:
    """RatchetRA's Omega module, as far as a weapon XP reward needs it (17_rando_omega.lua O.xp_request)."""
    game.lua.execute(f"""
        RANDO_OMEGA = RANDO_OMEGA or {{}}
        HARNESS.xp_requests = {{}}
        RANDO_OMEGA.xp_request = function(lid, amount)
          HARNESS.xp_requests[#HARNESS.xp_requests + 1] = lid .. "=" .. amount
          return "{answer}"
        end
    """)


def test_weapon_xp_item_is_ratchetras_xp_reward(game: Game) -> None:
    omega_xp_request(game, "queued")
    assert game.call("ap_receive", 1, [["filler:xp:5000", "Bob"]]) == "1"
    # queued like RatchetRA's own XP rewards, under the item's number: its Omega module gives it to a weapon you hold
    assert game.eval("RANDO.state.xp_pending['ap:1']") == 5000
    assert list(game.h.xp_requests.values()) == ["ap:1=5000"]
    game.frame(2)
    assert any("Received 5000 weapon XP from Bob - goes to a weapon you hold" in n for n in game.notices)
    # no currency, no item
    assert game.eval("#(RANDO.state.currency_queue or {})") == 0
    assert game.eval("next(RANDO.state.inventory)") is None
    # the same item number again (a reconnect) is not given twice
    assert game.call("ap_receive", 1, [["filler:xp:5000", "Bob"]]) == "1"
    assert list(game.h.xp_requests.values()) == ["ap:1=5000"]


def test_weapon_xp_item_already_given_is_not_queued_again(game: Game) -> None:
    omega_xp_request(game, "queued")
    game.lua.execute("RANDO.state.xp_done = { ['ap:1'] = { w = 'enforcer', amount = 2000 } }")
    assert game.call("ap_receive", 1, [["filler:xp:2000", ""]]) == "1"
    assert game.eval("RANDO.state.xp_pending['ap:1']") is None


def test_weapon_xp_item_without_ratchetras_omega_module(game: Game) -> None:
    assert game.eval("RANDO_OMEGA") is None
    assert game.call("ap_receive", 1, [["filler:xp:2000", ""]]) == "1"
    assert game.eval("RANDO.state.xp_pending['ap:1']") == 2000       # kept, in case the module is installed later
    assert any("17_rando_omega.lua is not installed" in n for n in game.notices)


# ---------------------------------------------------------------------------------------------- 0.3.0: diagnostics
def test_report_says_what_the_bridge_saw(game: Game) -> None:
    game.load_config("AAAA000000000001", "LevelEconomyDataConfig", **ECONOMY)
    game.call("ap_set_seed", SEED, MULTIPLIED)
    game.fire("WeaponLevelUpEvent", WeaponName="WEAPON_ENFORCER", PrevLevel=0, NewLevel=1, CurrentXP=1200)
    receive(game, "access:savali")
    report = game.call("ap_report")
    assert report.startswith("APRiftApart bridge 0.4.10 (protocol 4)")
    assert "state ready, seed " + SEED in report
    assert "WeaponLevelUpEvent: 1 seen (last: CurrentXP=1200, NewLevel=1, PrevLevel=0, WeaponName=WEAPON_ENFORCER)" \
        in report
    assert "HeroLevelUpBeginEvent: 0 seen" in report
    assert "checked 0 RatchetRA locations, 1 level-ups and 0 purchases; items given 1" in report
    assert "AAAA000000000001: BoltMultiplier=3.0 (authored 1.0)" in report
    assert "weapon records: no weapon records yet" in report
    # the last actions, oldest first
    actions = report.split("== last actions (oldest first)")[1]
    assert actions.index("event WeaponLevelUpEvent") < actions.index("level checks weaponlevel:enforcer:2") \
        < actions.index("item 1 access:savali")
    assert "(this section failed" not in report


def test_report_before_the_seed_exists() -> None:
    fresh = Game(RATCHETRA)
    report = fresh.call("ap_report")
    assert "state waiting, seed -" in report
    assert "options from the client\n  none yet" in report
    assert "(this section failed" not in report


def test_report_lists_capped_weapons() -> None:
    game = progressive_game()
    receive(game, "progressive:enforcer", "progressive:enforcer")
    game.set_xp("enforcer", 3500)
    game.fire("WeaponLevelUpEvent", WeaponName="WEAPON_ENFORCER", PrevLevel=1, NewLevel=2, CurrentXP=3500)
    report = game.call("ap_report")
    assert "weapon records: found\n  held: enforcer 0 XP" in report
    assert "weapon:enforcer: copies 2 of 6, cap 2" in report
    assert "locked weapon:enforcer XP 3500 -> 0" in report


def test_debug_trace_goes_to_rivet_log(game: Game) -> None:
    assert status(game)["debug"] == "off"
    game.fire("HeroLevelUpBeginEvent", Level=1)
    assert not any("[debug]" in line for line in game.logs)
    assert game.call("ap_debug", "on") == "on"
    assert status(game)["debug"] == "on"
    game.fire("HeroLevelUpBeginEvent", Level=2)
    traced = [line for line in game.logs if "[debug]" in line]
    assert any("event HeroLevelUpBeginEvent Level=2" in line for line in traced)
    assert any("level checks herolevel:3" in line for line in traced)
    assert game.call("ap_debug", "off") == "off"
    count = len(game.logs)
    game.fire("HeroLevelUpBeginEvent", Level=3)
    assert not any("[debug]" in line for line in game.logs[count:])


# ---------------------------------------------------------------------------------------------- 0.4.0: shop checks
ENFORCER_CONFIG = float(0x9B8612453FB9E793)       # PurchaseWeaponEvent's WeaponConfig, a Lua number
SHOP = {**OPTIONS, "shop_checks": True}


def test_shop_checks_leave_her_shop_as_the_game_has_it() -> None:
    game = started(Game(RATCHETRA), SHOP)
    assert game.eval("RANDO_SEED.settings.shop") == "vanilla"
    assert game.eval("RANDO.config.shop_close_slots") is False
    # without them every weapon is only an Archipelago item: her slots are closed
    off = started(Game(RATCHETRA))
    assert off.eval("RANDO_SEED.settings.shop") == "shuffle"
    assert off.eval("RANDO_SEED.settings.shop_weapons") == 0


def test_purchase_is_a_check_once() -> None:
    game = started(Game(RATCHETRA), SHOP)
    # as the game sent it on 2026-12-12 (3.630.1.0, Epic), and RatchetRA's own lookup of the name alone
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN", WeaponConfig=ENFORCER_CONFIG)
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOGRENADE")
    assert set(checks(game)) == {"vendor:enforcer", "vendor:shatterbomb"}
    assert status(game)["shop"] == "2"
    assert status(game)["checked"] == "2"
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN", WeaponConfig=ENFORCER_CONFIG)
    assert status(game)["checked"] == "2"
    # her own two VendorPurchaseEvents are not counted again
    game.fire("VendorPurchaseEvent", WeaponName="ProtoShotgun")
    assert status(game)["checked"] == "2"
    # This harness has no AP helper. Checks still count, and the failure is visible.
    assert status(game)["shop_helper"] == "missing"
    assert "unavailable" in status(game)["shop_error"]
    assert game.eval("RANDO.state.ap_shop['vendor:enforcer']") is True


def test_purchase_without_shop_checks_is_nothing(game: Game) -> None:
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN", WeaponConfig=ENFORCER_CONFIG)
    assert status(game)["shop"] == "0"
    assert not [k for k in checks(game) if k.startswith("vendor:")]


def test_purchase_waits_for_the_restore() -> None:
    game = Game(RATCHETRA)
    game.call("ap_set_seed", SEED, SHOP)
    assert game.run_until(lambda: status(game)["state"] == "restoring")
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN", WeaponConfig=ENFORCER_CONFIG)
    assert status(game)["shop"] == "0"
    assert game.call("rando_mark_restored") == "ok"
    game.frame(30)
    assert "vendor:enforcer" in checks(game)


def test_shop_checks_are_saved_and_merged() -> None:
    game = started(Game(RATCHETRA), SHOP)
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN", WeaponConfig=ENFORCER_CONFIG)
    assert "ap_shop" in game.eval("table.concat(RANDO.MERGE_SETS or {}, ',')").split(",")
    saved = game.eval("RANDO.state.ap_shop")
    assert dict(saved.items()) == {"vendor:enforcer": True}


def shop_lines(game: Game) -> list[str]:
    return [line for line in game.call("ap_shop_lines").split("\n") if line]


def test_her_weapons_for_sale_are_listed() -> None:
    game = started(Game(RATCHETRA), SHOP)
    receive(game, "access:corson_v")
    assert game.call("ap_shop_info", [["vendor:enforcer", "sends Hookshot to Alice", "corson_v"],
                                      ["vendor:shatterbomb", "gives you Gold Bolt", "corson_v"],
                                      ["vendor:headhunter", "sends Bolts to Bob", "ardolis"]]) == "3"
    assert status(game)["shop_info"] == "3"
    # in the client's order, only for planets you can reach (no Ardolis yet)
    assert shop_lines(game) == ["Enforcer: sends Hookshot to Alice", "Shatterbomb: gives you Gold Bolt"]
    # a weapon bought, a planet opened
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN", WeaponConfig=ENFORCER_CONFIG)
    receive(game, "access:ardolis")
    assert shop_lines(game) == ["Shatterbomb: gives you Gold Bolt", "Headhunter: sends Bolts to Bob"]


def test_a_weapon_received_before_buying_it_sends_her_check() -> None:
    # her shop shows a weapon you own with a tick and will not sell it (seen 2026-12-12), so the check is sent for you
    game = started(Game(RATCHETRA), SHOP)
    receive(game, "weapon:enforcer", "weapon:burst_pistol")
    assert set(checks(game)) == {"vendor:enforcer"}
    assert status(game)["shop"] == "1" and status(game)["shop_owned"] == "1"
    # buying it later (it cannot be bought, but a stray event) changes nothing
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN", WeaponConfig=ENFORCER_CONFIG)
    assert status(game)["checked"] == "1"


def test_bought_first_then_received_is_one_check() -> None:
    game = started(Game(RATCHETRA), SHOP)
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN", WeaponConfig=ENFORCER_CONFIG)
    receive(game, "weapon:enforcer")
    assert checks(game) == ["vendor:enforcer"]
    assert status(game)["shop_owned"] == "0"


def test_a_first_progressive_copy_sends_her_check() -> None:
    game = started(Game(RATCHETRA), {**PROGRESSIVE, "shop_checks": True})
    game.weapon_records(enforcer=0)
    receive(game, "progressive:mr_fungi")
    assert "vendor:mr_fungi" in checks(game)
    # the second copy only raises the cap
    before = status(game)["shop_owned"]
    receive(game, "progressive:mr_fungi")
    assert status(game)["shop_owned"] == before


def test_received_weapons_without_shop_checks_send_nothing(game: Game) -> None:
    receive(game, "weapon:enforcer")
    assert not [k for k in checks(game) if k.startswith("vendor:")]


def test_a_weapon_owned_another_way_sends_her_check_after_two_looks() -> None:
    game = started(Game(RATCHETRA), SHOP)
    game.lua.execute("RANDO_SHOP.owns = function(key) return HARNESS.owned and HARNESS.owned[key], 'test' end")
    game.lua.execute("HARNESS.owned = { ['weapon:ricochet'] = true }")
    game.frame(320)                                           # one look: not yet
    assert "vendor:ricochet" not in checks(game)
    game.lua.execute("HARNESS.owned = {}")                    # gone again (a checkpoint load): it starts over
    game.frame(300)
    game.lua.execute("HARNESS.owned = { ['weapon:ricochet'] = true }")
    game.frame(300)
    assert "vendor:ricochet" not in checks(game)
    game.frame(300)
    assert "vendor:ricochet" in checks(game)
    assert any("you already have the Ricochet - its check is sent" in n for n in game.notices)
    assert "sent because the weapon was already yours, this session: 1" in game.call("ap_report")


def test_the_bridge_knows_every_weapon_she_sells() -> None:
    import runpy
    data = runpy.run_path(str(ROOT / "worlds" / "rac_rift_apart" / "data.py"))      # generated, no imports
    vendor = sorted(key.split(":", 1)[1] for key, info in data["LOCATIONS"].items() if info["kind"] == "vendor")
    game = Game(RATCHETRA)
    assert game.eval("table.concat(AP_BRIDGE.VENDOR_WEAPONS, ',')").split(",") == vendor


def test_her_shop_opening_is_counted_and_shows_nothing() -> None:
    game = started(Game(RATCHETRA), SHOP)
    game.call("ap_shop_info", [["vendor:enforcer", "sends Hookshot to Alice", None]])
    game.frame(40)                              # the bridge's own start-up notices (planet shuffle) come first
    before = len(game.notices)
    game.fire("UIWeaponVendorOpenEvent")
    game.fire("UIWeaponVendorOpenEvent")
    game.frame(300)
    assert status(game)["shop_opens"] == "2"
    assert game.notices[before:] == []          # the game holds HUD messages back while her screen is open


def test_her_shop_lines_need_shop_checks(game: Game) -> None:
    game.call("ap_shop_info", [["vendor:enforcer", "sends Hookshot to Alice", "corson_v"]])
    assert shop_lines(game) == []


# ---------------------------------------------------------------------------------------------- 0.4.0: Raritanium
RARITANIUM = {**OPTIONS, "raritanium_checks": 100}


def gain(game: Game, new: int, total: int = 0) -> None:
    # as the game sent it on 2026-12-12 (broadcast, from the inventory, about 100 frames after the crystal's pickup)
    game.fire("GainRaritaniumEvent", NewRaritanium=float(new), TotalRaritanium=float(total))


def test_collected_raritanium_sends_a_check_every_25() -> None:
    game = started(Game(RATCHETRA), RARITANIUM)
    for _ in range(12):
        gain(game, 2)
    assert status(game)["raritanium"] == "24"
    assert not [k for k in checks(game) if k.startswith("raritanium:")]
    gain(game, 1)
    assert [k for k in checks(game) if k.startswith("raritanium:")] == ["raritanium:25"]
    assert any("25 Raritanium collected" in n for n in game.notices)
    # a big gain passes several totals, and nothing goes past the slot's limit (100)
    gain(game, 200)
    assert sorted(k for k in checks(game) if k.startswith("raritanium:")) == \
        ["raritanium:100", "raritanium:25", "raritanium:50", "raritanium:75"]
    assert "collected 225 (Archipelago's not counted); checks every 25 up to 100" in game.call("ap_report")


def test_epic_raritanium_running_subtotals_only_check_at_real_thresholds() -> None:
    game = started(Game(RATCHETRA), RARITANIUM)
    # Live Epic run through Scarstu and the Nefarious City factory. The
    # subtotal reset several times, independently of TotalRaritanium.
    for new, total in [(1, 1), (3, 4), (4, 5), (7, 8), (3, 11), (6, 14), (7, 15),
                       (1, 16), (4, 19), (7, 22), (1, 23), (2, 24), (3, 25), (8, 30), (9, 31), (12, 34)]:
        if total == 34:
            receive(game, "filler:raritanium:150")  # Spybot reward, no native gain event
        gain(game, new, total)
        assert int(status(game)["raritanium"]) == total
        assert checks(game) == (["raritanium:25"] if total >= 25 else [])
    assert '["ap_raritanium_total"]=34' in game.eval("rando_export_chunk(1)")
    gain(game, 12, 34)
    assert status(game)["raritanium"] == "34"


def test_raritanium_ignores_old_balance_and_a_reported_ap_grant() -> None:
    game = started(Game(RATCHETRA), RARITANIUM)
    gain(game, 1, 9)
    gain(game, 2, 10)
    receive(game, "filler:raritanium:50")
    gain(game, 52, 60)
    gain(game, 53, 61)
    assert status(game)["raritanium"] == "3"
    assert not checks(game)


@pytest.mark.parametrize("amount", [5, 10, 15, 50, 150, 300])
def test_raritanium_redeems_once_at_the_placed_amount(amount):
    game = started(Game(RATCHETRA), RARITANIUM)
    key = f"filler:raritanium:{amount}"
    receive(game, key)
    assert game.call("ap_receive", 1, [[key, ""]]) == "1"
    assert game.eval("#RANDO.state.currency_queue") == 1
    assert game.eval("RANDO.state.currency_queue[1].count") == amount
    gain(game, amount, amount)
    assert status(game)["raritanium"] == "0"
    assert not checks(game)


def test_raritanium_from_archipelago_is_not_counted() -> None:
    game = started(Game(RATCHETRA), RARITANIUM)
    receive(game, "filler:raritanium:50")
    gain(game, 50)                              # its event, if the game sends one
    gain(game, 2)                               # a crystal
    assert status(game)["raritanium"] == "2"
    gain(game, 50)                              # a second 50 is not Archipelago's any more
    assert status(game)["raritanium"] == "52"
    assert "raritanium:50" in checks(game)


def test_raritanium_without_the_option_sends_nothing(game: Game) -> None:
    gain(game, 100)
    assert not [k for k in checks(game) if k.startswith("raritanium:")]


def test_raritanium_waits_for_the_restore_and_is_saved() -> None:
    game = Game(RATCHETRA)
    game.call("ap_set_seed", SEED, RARITANIUM)
    assert game.run_until(lambda: status(game)["state"] == "restoring")
    gain(game, 30)
    assert status(game)["raritanium"] == "0"
    assert game.call("rando_mark_restored") == "ok"
    game.frame(30)
    assert status(game)["raritanium"] == "30"
    assert "raritanium:25" in checks(game)
    assert '["ap_raritanium"]=30' in game.eval("rando_export_chunk(1)")


# ---------------------------------------------------------------------------------------------- 0.4.0: DeathLink
HP_ANSWER = "hp:0000000060000000:128:136"           # the harness's HeroHealth, max HP at +0x80, current at +0x88


def test_deaths_are_counted(game: Game) -> None:
    assert status(game)["deaths"] == "0"
    game.fire("PlayerDeathEvent", ClientIndex=0, CombatDeath=False, AnimatedDeath=False)
    game.fire("PlayerDeathEvent", ClientIndex=0, CombatDeath=False, AnimatedDeath=False)
    assert status(game)["deaths"] == "2"


def test_deathlink_kills_the_hero_once_and_is_not_sent_back(game: Game) -> None:
    # the bridge says where the hero's HP is; the client writes 0 there and reports it
    assert game.call("ap_kill", "Alice") == HP_ANSWER
    # the death can come before ap_killed: it is not one of yours already
    game.frame(5)
    game.fire("PlayerDeathEvent", ClientIndex=0)
    assert status(game)["deaths"] == "0"
    assert game.call("ap_killed", "Alice") == "ok"
    assert any("DeathLink: Alice died" in n for n in game.notices)
    assert "DeathLink kills 1" in game.call("ap_report")
    # nor is one just after it
    game.frame(30)
    game.fire("PlayerDeathEvent", ClientIndex=0)
    assert status(game)["deaths"] == "0"
    # a later one is
    game.frame(game.eval("AP_BRIDGE.DEATHLINK_GRACE") + 1)
    game.fire("PlayerDeathEvent", ClientIndex=0)
    assert status(game)["deaths"] == "1"


def test_deathlink_waits_while_the_hero_respawns(game: Game) -> None:
    game.fire("PlayerDeathEvent", ClientIndex=0)
    assert game.call("ap_kill", "Alice") == "wait:respawning"
    game.frame(game.eval("AP_BRIDGE.RESPAWN_FRAMES"))
    assert game.call("ap_kill", "Alice") == HP_ANSWER


def test_deathlink_waits_for_the_restore_and_a_refusal() -> None:
    fresh = Game(RATCHETRA)
    assert fresh.call("ap_kill", "Alice") == "wait:not ready"
    game = started(Game(RATCHETRA))
    game.lua.execute("HARNESS.components = {}")
    assert game.call("ap_kill", "Alice") == "wait:the hero has no HeroHealth"
    assert "the hero has no HeroHealth" in game.call("ap_report")
    game.lua.execute("HARNESS.components = { HeroHealth = '0000000060000000' }")
    assert game.call("ap_kill", "Alice") == HP_ANSWER


def test_report_shows_shop_and_deathlink() -> None:
    game = started(Game(RATCHETRA), SHOP)
    game.fire("PurchaseWeaponEvent", WeaponName="WEAPON_PROTOSHOTGUN", WeaponConfig=ENFORCER_CONFIG)
    game.fire("PlayerDeathEvent", ClientIndex=0)
    report = game.call("ap_report")
    assert "== shop checks and DeathLink" in report
    assert "shop checks on, shop_close_slots false; bought vendor:enforcer" in report
    assert "deaths 1; DeathLink kills 0" in report
    assert "PurchaseWeaponEvent: 1 seen" in report
    assert "PlayerDeathEvent: 1 seen" in report


# ------------------------------------------------------------------------------------------------------------
# planet shuffle (0.4.1): the logic is RatchetRA's hub; the bridge switches it on once per save
# ------------------------------------------------------------------------------------------------------------
def test_planet_shuffle_is_switched_on(game: Game) -> None:
    game.frame(40)
    assert game.eval("RANDO.state.planet_shuffle") is True
    assert game.eval("RANDO.state.ap_shuffle_set") is True
    assert status(game)["shuffle"] in ("waiting", "on")
    assert "planet shuffle" in game.call("ap_report")


def test_planet_shuffle_cannot_be_switched_off(game: Game) -> None:
    game.frame(40)
    assert game.eval("RANDO_HUB.set_shuffle(false, 'the 0 key')") is False
    game.frame(40)
    assert game.eval("RANDO.state.planet_shuffle") is True
    assert status(game)["shuffle"] in ("waiting", "on")
    assert any("planet shuffle OFF refused" in line for line in game.logs)
    # also over a New Game
    game.eval("RANDO.reset_for_new_game('the prologue started')")
    game.frame(40)
    assert game.eval("RANDO.state.planet_shuffle") is True


def test_planet_shuffle_found_off_is_switched_back_on(game: Game) -> None:
    game.frame(40)
    game.eval("(function() RANDO.state.planet_shuffle = nil end)()")   # an old save restored with it off
    assert status(game)["shuffle"] == "off"
    game.frame(40)
    assert game.eval("RANDO.state.planet_shuffle") is True


def test_planet_shuffle_set_in_an_old_save_once_restored() -> None:
    fresh = Game(RATCHETRA)
    fresh.call("ap_set_seed", SEED, OPTIONS)
    fresh.run_until(lambda: status(fresh)["state"] != "generating")
    fresh.frame(40)
    # still restoring: nothing is decided before the save is back
    assert fresh.eval("RANDO.state.ap_shuffle_set") is None
    assert fresh.call("rando_mark_restored") == "ok"
    fresh.frame(40)
    assert fresh.eval("RANDO.state.planet_shuffle") is True


def test_planet_shuffle_outside_archipelago_is_left_alone() -> None:
    plain = Game(RATCHETRA, bridge=False)
    plain.frame(40)
    assert plain.eval("RANDO.state == nil or RANDO.state.planet_shuffle == nil") is True


def playable(game: Game, dest: str, access: list[str], done: list[str]) -> bool:
    return game.eval(f"""(function()
      local C, plan = RANDO_CAMPAIGN, RANDO_HUB.plan()
      local d; for _, x in ipairs(plan.destinations) do if x.id == '{dest}' then d = x end end
      local access, done, ids, ab = {{}}, {{}}, {{}}, {{}}
      for _, p in ipairs({{{",".join(repr(a) for a in access)}}}) do access[p] = true end
      for _, x in ipairs({{{",".join(repr(x) for x in done)}}}) do done[x] = true end
      for _, x in ipairs(plan.destinations) do ids[#ids + 1] = x.id; if done[x.id] then for _, g in ipairs(x.grants or {{}}) do ab[g] = true end end end
      return (C.hub_playable(d, done, access, function() return false end, ab, ids))
    end)()""")


def test_coordinates_alone_open_a_planet(game: Game) -> None:
    game.frame(40)
    # Torren IV and Ardolis need no Hoverboots in an Archipelago seed: their Coordinates are enough
    assert playable(game, "torren_1", ["torren_iv"], ["nefcity_1"]) is True
    assert playable(game, "ardolis_1", ["ardolis"], ["nefcity_1"]) is True
    # the story's own order stays: no Coordinates, a second visit before its first, Viceron before its abilities
    assert playable(game, "torren_1", [], ["nefcity_1"]) is False
    assert playable(game, "sargasso_2", ["sargasso"], ["nefcity_1"]) is False
    assert playable(game, "viceron_1", ["viceron"], ["nefcity_1"]) is False
    assert playable(game, "viceron_1", ["viceron"], ["nefcity_1", "torren_1"]) is True


def track_entry_hero(game: Game) -> None:
    """Simulate an active first mission. The hub should select the hero before querying it."""
    game.lua.execute("""
        RANDO_CAMPAIGN_RT.native_ok = function(op) return op == 'query' end
        RANDO_CAMPAIGN_RT.refresh = function(missions, cb)
            assert(HARNESS.requested_hero)
            HARNESS.queried_mission = missions[1]
            cb({ [missions[1]] = {code = 11, after = 2} })
        end
        rivet.hero_play_as = function(hero)
            HARNESS.requested_hero = hero
            error('already playing as that hero')
        end
    """)


def test_early_scarstu_landing_does_not_complete_the_city(game: Game) -> None:
    """Replay the Epic ship event. Seed generation still requires the city before this visit."""
    receive(game, "access:corson_v", "access:nefarious_city", "access:scarstu", "hoverboots", "map_o_matic")
    track_entry_hero(game)
    game.lua.execute("""
        RANDO.state.current_planet = 'nefarious_city'
        local h = RANDO_HUB.state()
        h.started, h.phase, h.current = true, 'hub', 'nefcity_1'
        h.done.corson_intro, h.n_done = 1, 1
    """)
    assert game.run_until(lambda: status(game)["shuffle"] == "on")
    game.fire("PlanetMenuAcceptEvent", DestinationCheckpointName="CHK_ZURK_00_DEFAULT",
              InterplanetaryCheckpointName="CHK_TRANSITION_TO_ZURKIES")
    assert game.eval("RANDO_HUB.menu.planet") == "scarstu"
    game.lua.execute("RANDO.state.current_planet = 'scarstu'")
    assert game.eval("RANDO_HUB.on_arrival('scarstu', 'nefarious_city')")
    assert game.eval("RANDO_HUB.running().id") == "scarstu_1"
    assert game.run_until(lambda: game.h.requested_hero is not None), game.logs[-10:]
    assert game.h.requested_hero == "rivet"
    assert game.h.queried_mission == "MIS_ZURK_01_VISIT_01"
    assert game.eval("RANDO_HUB.state().n_done") == 1
    assert not game.eval("RANDO_HUB.state().done.nefcity_1")
    assert not game.eval("RANDO.state.access.sargasso")
    assert not checks(game)
    assert status(game)["received"] == "5"


def test_scarstu_hero_override_is_local_to_first_visit(game: Game) -> None:
    for visit in game.eval("RANDO_CAMPAIGN.hub_destinations()").values():
        expected = "rivet" if visit.id == "scarstu_1" else visit.hero
        assert game.eval(f"RANDO_HUB.dest('{visit.id}').hero") == expected


def test_story_visit_entry_heroes(game: Game) -> None:
    """Check both the AP world and the hub's actual request against the story visits in PLAYTEST.md."""
    import runpy

    expected = {
        "corson_intro": "ratchet", "nefcity_1": "ratchet", "sargasso_1": "rivet", "scarstu_1": "rivet",
        "savali_1": "ratchet", "cordelion_1": "ratchet", "blizar_1": "rivet", "torren_1": "rivet",
        "scarstu_2": "rivet", "ardolis_1": "ratchet", "sargasso_2": "rivet",
        "savali_2": "ratchet", "viceron_1": "rivet", "finale": "ratchet",
    }
    data = runpy.run_path(str(ROOT / "worlds" / "rac_rift_apart" / "data.py"))
    assert {visit["id"]: visit["hero"] for visit in data["SEGMENTS"]} == expected

    track_entry_hero(game)
    requested = {}
    activate = game.eval("RANDO_HUB.activate")
    for visit in game.eval("RANDO_SEED.hub.destinations").values():
        game.h.requested_hero = game.h.queried_mission = None
        activate(visit)
        assert game.h.queried_mission == visit.missions[1], visit.id
        requested[visit.id] = game.h.requested_hero
    assert requested == expected


@pytest.mark.parametrize("completed", [False, True])
def test_ship_return_to_city_keeps_only_unfinished_city_active(game: Game, completed: bool) -> None:
    receive(game, "access:corson_v", "access:nefarious_city", "access:scarstu")
    game.lua.execute("""
        RANDO.state.current_planet = 'scarstu'
        local h = RANDO_HUB.state()
        h.started, h.phase, h.current = true, 'away', 'scarstu_1'
        h.done.corson_intro, h.n_done = 1, 1
        h.obj.MIS_NEFCITY_01 = {o='OBJ_NEFCITY_BAZAAR_COMPLETE', s=1}
        h.obj.MIS_ZURK_01_VISIT_01 = {o='OBJ_ZURK_03_PUB_POST_MEET_ZURKON_CINE', s=1}
        rivet.hero_play_as = function(hero) HARNESS.requested_hero = hero; error('already playing') end
    """)
    if completed:
        game.lua.execute("RANDO_HUB.state().done.nefcity_1 = 2")
    assert game.run_until(lambda: status(game)["shuffle"] == "on")
    game.fire("PlanetMenuAcceptEvent", DestinationCheckpointName="CHK_NEFCITY_START",
              InterplanetaryCheckpointName="CHK_TRANSITION_TO_NEFARIOUS_CITY")
    game.lua.execute("RANDO.state.current_planet = 'nefarious_city'")
    assert game.eval("RANDO_HUB.on_arrival('nefarious_city', 'scarstu')")
    assert game.run_until(lambda: game.h.requested_hero == "ratchet"), game.logs[-10:]
    assert game.eval("RANDO_HUB.state().current") == (None if completed else "nefcity_1")
    assert not game.eval("RANDO_HUB.state().done.scarstu_1")
    assert game.eval("RANDO_HUB.state().obj.MIS_ZURK_01_VISIT_01.s") == 1
    assert checks(game) == []


def test_new_game_goes_to_the_hub_after_the_parade(game: Game) -> None:
    game.frame(40)

    def objective(name: str, state: int) -> None:
        game.fire("ObjectiveStateChangedEvent", MissionName="MIS_INTRO", ObjectiveName=name, ObjectiveState=state)

    objective("OBJ_INTRO_PARADE_START_CINE", 1)
    game.frame(game.eval("RANDO_HUB.TRIGGER_TIMEOUT") + 300)
    assert game.eval("RANDO.state.planet_shuffle") is True      # kept by the New Game
    assert game.eval("RANDO_HUB.state().phase") == "pre"
    assert not any("going to the hub" in line for line in game.logs)
    objective("OBJ_INTRO_PARADE_PICKUP_WRENCH", 2)
    objective("OBJ_INTRO_GOING_DOWN", 2)
    game.frame(2500)
    assert any("going to the hub" in line for line in game.logs), game.logs[-20:]


# ------------------------------------------------------------------------------------------------------------
# story objectives seen (0.4.1): recorded for future objective checks
# ------------------------------------------------------------------------------------------------------------
def objective(game: Game, mission: str, name: str, state: int) -> None:
    game.fire("ObjectiveStateChangedEvent", MissionName=mission, ObjectiveName=name, ObjectiveState=state)


def pub_meeting(g: Game, skip: bool = False) -> None:
    mission, scene = "MIS_ZURK_01_VISIT_01", "OBJ_ZURK_03_PUB_ZURKON_CINE"
    objective(g, mission, scene, 1)
    objective(g, mission, scene, 2)
    if skip:
        g.fire("MissionObjectiveCompleteEvent", MissionName=mission, ObjectiveName=scene, IsSkipping=True)
    objective(g, mission, "OBJ_ZURK_03_PUB_POST_MEET_ZURKON_CINE", 1)


def test_old_slots_keep_only_existing_checks(game: Game) -> None:
    pub_meeting(game)
    game.fire("MissionCompleteEvent", MissionName="MIS_ZURK_ARENA_CHALLENGE_A1")
    assert checks(game) == []


@pytest.mark.parametrize("key", ["hoverboots", "map_o_matic"])
def test_vanilla_gadget_observation_cannot_supply_an_ap_receipt(key: str) -> None:
    g = started(Game(RATCHETRA), {**OPTIONS, "shuffle_hoverboots": True, "shuffle_map_o_matic": True})
    assert not g.eval(f"RANDO.state.inventory.{key}")
    g.fire("GadgetItemAddedEvent", ConfigTypeHash=g.eval(f"RANDO_DATA.items.{key}.type_id"))
    assert g.eval(f"RANDO.state.gadgets_seen.{key}")
    assert not g.eval(f"RANDO.state.inventory.{key}")
    assert status(g)["received"] == "0"
    assert not checks(g)
    receive(g, key)
    assert g.eval(f"RANDO.state.inventory.{key}")
    assert g.call("ap_receive", 1, [[key, ""]]) == "1"
    assert not checks(g)


def test_pub_meeting_waits_for_the_scene_then_post_meeting_objective() -> None:
    g = started(Game(RATCHETRA), {**OPTIONS, "story_objective_checks": True})
    objective(g, "MIS_ZURK_01_VISIT_01", "OBJ_ZURK_03_PUB_POST_MEET_ZURKON_CINE", 1)
    pub_meeting(g, skip=True)
    assert not checks(g)
    pub_meeting(g)
    pub_meeting(g)
    g.fire("MissionCompleteEvent", MissionName="MIS_ZURK_ARENA_CHALLENGE_A1")
    assert checks(g) == ["objective:scarstu_pub"]
    assert status(g)["checked"] == "1"


@pytest.mark.parametrize("arena", [True, False])
def test_a1_can_check_armor_after_ap_sent_boots_first(arena):
    g = started(Game(RATCHETRA), {**OPTIONS, "arena_checks": arena})
    receive(g, "armor:pirate_legs")
    a1 = "MIS_ZURK_ARENA_CHALLENGE_A1"
    for state in (1, 2, 1, 3):
        g.fire("MissionStateChangedEvent", MissionName=a1, MissionState=state)
    assert checks(g) == []
    g.fire("MissionStateChangedEvent", MissionName=a1, MissionState=4)
    g.fire("MissionCompleteEvent", MissionName=a1)
    assert set(checks(g)) == ({"source:pirate_legs", "arena:1"} if arena else {"source:pirate_legs"})
    assert status(g)["checked"] == ("2" if arena else "1")
    assert status(g)["received"] == "1"


def test_native_boots_scan_and_a1_are_separate_checks():
    g = started(Game(RATCHETRA), {**OPTIONS, "arena_checks": True})
    g.lua.execute("""
        RANDO.state.armor_baseline = {}
        rivet.vanity_owns = function(id) return id == RANDO_DATA.items["armor:pirate_legs"].id end
        for i=300,310 do RANDO_ARMOR.poll(i) end
    """)
    assert checks(g) == ["source:pirate_legs"]
    assert "Robot Pirate Boots observed in game without an AP delivery" in g.call("ap_report")
    g.fire("MissionCompleteEvent", MissionName="MIS_ZURK_ARENA_CHALLENGE_A1")
    receive(g, "armor:pirate_legs")
    g.fire("MissionCompleteEvent", MissionName="MIS_ZURK_ARENA_CHALLENGE_A1")
    assert set(checks(g)) == {"source:pirate_legs", "arena:1"}
    assert status(g)["checked"] == "2"
    assert "Robot Pirate Boots observed in game without an AP delivery" not in g.call("ap_report")


@pytest.mark.parametrize("part,bundle", [
    ("head", "9827564FE7B8F06F"), ("torso", "A518FE7359C380A0"), ("legs", "8FF06EEE40BD44F3"),
])
@pytest.mark.parametrize("ap_first", [True, False])
def test_robot_disguise_pod_sends_once_and_only_ap_grants_armor(part, bundle, ap_first):
    g = started(Game(RATCHETRA), {**OPTIONS, "robot_disguise": True})
    key, lid = "armor:beginning_armor_" + part, "source:beginning_armor_" + part
    assert status(g)["robot_disguise"] == "on"
    assert g.eval("RANDO_ARMOR.status_text()") == "armor sources 0/24"
    assert bundle in g.eval("RANDO_ARMOR.desired()").values()
    if ap_first:
        receive(g, key)
        assert not checks(g)
        assert bundle in g.eval("RANDO_ARMOR.desired()").values()
        assert "pod checked no, AP received yes, pickup unseen" in g.call("ap_report")
    event = g.lua.globals().RANDO_ARMOR.on_event
    event(bundle, 1)
    event(bundle, 1)
    assert checks(g) == [lid]
    if not ap_first:
        assert bundle in g.eval("RANDO_ARMOR.desired()").values()
        assert "pod checked yes, AP received no, pickup intercepted" in g.call("ap_report")
        assert not g.eval("RANDO.state.inventory")[key]
        assert not g.eval("RANDO.state.real")[key]
        assert status(g)["received"] == "0"
        receive(g, key)
    assert bundle not in g.eval("RANDO_ARMOR.desired()").values()
    assert "pod checked yes, AP received yes, pickup intercepted" in g.call("ap_report")
    assert g.eval("RANDO.state.inventory")[key]
    assert g.eval("RANDO.state.real")[key].status == "queued"
    assert status(g)["received"] == "1" and checks(g) == [lid]


def paused_armor_game():
    """Reproduce the Epic pod with an unread event after all actor targets failed."""
    g = started(Game(RATCHETRA), {**OPTIONS, "robot_disguise": True})
    g.lua.execute("""
        local H,G,M = HARNESS,RANDO_REAL,RANDO_ARMOR
        local addr,bytes = 0x12340000,{}
        G.native.addr, G.native.seq = addr,303
        H.requests = 0
        function H.put(off,hex)
            for b in hex:gmatch("%x%x") do bytes[off]=b; off=off+1 end
        end
        function rivet.read(text,n)
            local off,out = tonumber(text,16)-addr,{}
            for i=0,n-1 do out[#out+1]=bytes[off+i] or "00" end
            return table.concat(out," ")
        end
        function rivet.write(text,hex)
            local off = tonumber(text,16)-addr
            H.put(off,hex)
            if off==G.MB.REQ then H.requests=H.requests+1 end
        end
        H.put(8,G.le32(7))
        for _,off in ipairs({G.MB.STATUS,G.MB.VANITY,M.MB.HOOK,M.MB.SEQ}) do H.put(off,G.le32(1)) end
        H.put(G.MB.REQ,G.le32(303))
        H.put(G.MB.DONE,G.le32(303))
        H.put(M.MB.RING+16,M.le64("9827564FE7B8F06F")..G.le32(1)..G.le32(1))
        for _,mode in ipairs(G.TARGET_MODES) do G.native_target_failed(mode) end
        assert(G.native.soft_off and not G.native_ready())
        G.node={kind="node"}
        G.send=function(item) H.node_item=item end
    """)
    return g


def test_actor_pause_still_reads_real_armor_ring_and_delivers_vanity_once():
    g = paused_armor_game()
    g.frame(60)
    assert checks(g) == ["source:beginning_armor_head"]
    assert g.eval("RANDO_ARMOR.last_seq") == 1
    assert not g.eval("RANDO.state.real['armor:beginning_armor_head']")
    assert g.h.requests == 0
    receive(g, "armor:galactic_ranger_head")
    g.frame(30)
    assert g.h.requests == 1 and not g.h.node_item
    assert g.eval("RANDO_REAL.busy.item") == "armor:galactic_ranger_head"
    assert g.eval("RANDO_REAL.u32_at(RANDO_REAL.native.addr + RANDO_REAL.MB.KIND)") == 6
    g.lua.execute("""
        local H,G=HARNESS,RANDO_REAL
        H.put(G.MB.RESULT,G.le32(11))
        H.put(G.MB.RET,G.le32(1))
        H.put(G.MB.DONE,G.le32(304))
    """)
    g.frame(60)
    assert g.eval("RANDO.state.real['armor:galactic_ranger_head'].status") == "confirmed"
    assert g.h.requests == 1 and checks(g) == ["source:beginning_armor_head"]
    assert g.eval("RANDO_REAL.native.soft_off and not RANDO_REAL.native_ready()")
    receive(g, "weapon:enforcer")
    g.frame(30)
    assert g.h.node_item == "weapon:enforcer" and g.h.requests == 1


@pytest.mark.parametrize("change", [
    "RANDO_REAL.native.dead=true",
    "HARNESS.put(8,RANDO_REAL.le32(4))",
    "HARNESS.put(RANDO_REAL.MB.STATUS,RANDO_REAL.le32(2))",
    "HARNESS.put(RANDO_REAL.MB.VANITY,RANDO_REAL.le32(0))",
    "HARNESS.put(RANDO_REAL.MB.DONE,RANDO_REAL.le32(302))",
    "RANDO_REAL.native.bad={}",  # pause unrelated to target exhaustion
    "RANDO_REAL.mission_busy=true",
    "rivet.time_scale=function() return 0 end",
    "rivet.hero=function() return nil end",
])
def test_paused_armor_waits_for_a_safe_delivery(change):
    g = paused_armor_game()
    receive(g, "armor:galactic_ranger_head")
    g.lua.execute(change)
    g.frame(60)
    assert g.h.requests == 0 and not g.h.node_item
    assert g.eval("RANDO.state.real['armor:galactic_ranger_head'].status") == "queued"
    assert g.eval("RANDO_REAL.native.soft_off")


@pytest.mark.parametrize("options", [{}, {"robot_disguise": True, "armor_pods": False}])
def test_unshuffled_robot_mask_is_left_alone(options):
    g = started(Game(RATCHETRA), {**OPTIONS, **options})
    assert status(g)["robot_disguise"] == "off"
    assert "9827564FE7B8F06F" not in g.eval("RANDO_ARMOR.desired()").values()
    assert not g.eval("RANDO_SEED.locations['source:beginning_armor_head']")
    g.lua.execute('RANDO_ARMOR.on_event("9827564FE7B8F06F", 1)')
    assert not checks(g) and not g.eval("RANDO.state.real['armor:beginning_armor_head']")


@pytest.mark.parametrize("ap_first", [True, False])
def test_every_listed_armor_source_is_independent_of_ownership(ap_first):
    g = started(Game(RATCHETRA), {**OPTIONS, "robot_disguise": True})
    armor = g.lua.globals().RANDO_ARMOR
    keys = list(armor.PIECES.values())
    assert len(keys) == len(set(keys)) == 24
    for key in keys:
        lid = armor.SOURCE_OF[key]
        bundle = g.eval("RANDO_DATA.items")[key].id
        assert bundle in armor.desired().values()
        if ap_first:
            receive(g, key)
            assert lid not in checks(g) and bundle in armor.desired().values()
        armor.on_event(bundle, 1)
        armor.on_event(bundle, 1)
        assert checks(g).count(lid) == 1
        if not ap_first:
            assert not g.eval("RANDO.state.real")[key]
            assert bundle in armor.desired().values()
            receive(g, key)
        assert bundle not in armor.desired().values()
        assert g.eval("RANDO.state.inventory")[key]
    assert len(checks(g)) == 24
    assert status(g)["received"] == "24"


def test_robot_mask_ownership_fallback_reports_the_leak_without_refunding_it():
    g = started(Game(RATCHETRA), {**OPTIONS, "robot_disguise": True})
    g.lua.execute("""
        RANDO.state.armor_baseline = {}
        rivet.vanity_owns = function(id) return id == "9827564FE7B8F06F" end
        for i=300,310 do RANDO_ARMOR.poll(i) end
        RANDO_ARMOR.on_event("9827564FE7B8F06F", 1)
    """)
    assert checks(g) == ["source:beginning_armor_head"]
    assert not g.eval("RANDO.state.real['armor:beginning_armor_head']")
    assert "Robot Mask - pod checked yes, AP received no, pickup inventory poll" in g.call("ap_report")


def test_a1_has_no_armor_location_when_armor_is_disabled():
    g = started(Game(RATCHETRA), {**OPTIONS, "armor_pods": False, "arena_checks": True})
    g.fire("MissionCompleteEvent", MissionName="MIS_ZURK_ARENA_CHALLENGE_A1")
    assert checks(g) == ["arena:1"]


def test_battleplex_only_distinct_completed_challenges_survive_reload() -> None:
    options = {**OPTIONS, "arena_checks": True}
    g = started(Game(RATCHETRA), options)
    pub_meeting(g)
    prefix = "MIS_ZURK_ARENA_CHALLENGE_"
    g.fire("ZurkieArenaSelectAcceptEvent", ChallengeMissionName=prefix + "A1")
    for state in (0, 1, 2, 5, 3):
        g.fire("MissionStateChangedEvent", MissionName=prefix + "A1", MissionState=state)
    assert not checks(g)
    g.fire("MissionStateChangedEvent", MissionName=prefix + "A1", MissionState=4)
    g.fire("MissionCompleteEvent", MissionName=prefix + "A1")
    assert checks(g) == ["arena:1"]
    exported = g.eval("rando_export_chunk(1)")
    later = Game(RATCHETRA)
    later.call("ap_set_seed", SEED, options)
    assert later.run_until(lambda: status(later)["state"] == "restoring")
    assert later.eval(f"rando_import_state((function() {exported} end)())")
    later.fire("MissionCompleteEvent", MissionName=prefix + "A1")
    assert checks(later) == ["arena:1"]
    for suffix in "C6 C5 C3 C2 C1 B6 B3 B2 B1 A6 A5 A4 A3 A2".split():
        later.fire("MissionCompleteEvent", MissionName=prefix + suffix)
    assert set(checks(later)) == {f"arena:{i}" for i in range(1, 16)}
    assert status(later)["checked"] == "15"
    assert "distinct Battleplex wins 15/15" in later.call("ap_report")
    assert not later.eval("RANDO.state.hub and RANDO.state.hub.done.scarstu_1")


def test_arena_cups_wait_for_actual_completion_separately_from_visits() -> None:
    g = started(Game(RATCHETRA), {**OPTIONS, "arena_checks": True})
    g.fire("MissionCompleteEvent", MissionName="MIS_ZURK_01_VISIT_01")
    before = set(checks(g))
    assert "planet:scarstu" in before
    assert not any(key.startswith("side:zurkies_") for key in before)
    for cup in ("BRONZE", "SILVER", "GOLD"):
        g.fire("MissionCompleteEvent", MissionName=f"MIS_ZURK_ARENA_{cup}_CUP")
        before.add("side:zurkies_" + cup.lower())
        assert set(checks(g)) == before


def test_objectives_done_are_recorded_in_order(game: Game) -> None:
    objective(game, "MIS_SARG_01_FIRST_VISIT", "OBJ_SARG_01_HEAD_TO_CAVE", 1)      # started: not recorded
    objective(game, "MIS_SARG_01_FIRST_VISIT", "OBJ_SARG_01_HEAD_TO_CAVE", 2)
    objective(game, "MIS_SARG_01_FIRST_VISIT", "OBJ_SARG_01_BOSS", 2)
    objective(game, "MIS_SARG_01_FIRST_VISIT", "OBJ_SARG_01_HEAD_TO_CAVE", 2)      # again: once
    assert game.call("ap_objectives", 1) == \
        "2|MIS_SARG_01_FIRST_VISIT/OBJ_SARG_01_HEAD_TO_CAVE,MIS_SARG_01_FIRST_VISIT/OBJ_SARG_01_BOSS"
    assert game.eval("RANDO.state.ap_objectives_n") == 2


def test_objectives_are_paged_under_the_pipes_limit(game: Game) -> None:
    for i in range(120):
        objective(game, "MIS_SVALI_02_SECOND_VISIT", f"OBJ_SVALI_02_A_RATHER_LONG_OBJECTIVE_NAME_{i:03d}", 2)
    pages = [game.call("ap_objectives", p) for p in (1, 2, 3)]
    assert all(len(text) < 4000 for text in pages)
    assert sum(len(text.split("|", 1)[1].split(",")) for text in pages) == 120


def test_objectives_outside_archipelago_are_not_recorded() -> None:
    plain = Game(RATCHETRA, bridge=False)
    plain.frame(10)
    assert plain.eval("AP_BRIDGE") is None


def test_new_game_still_works_through_the_wrapped_objective_handler(game: Game) -> None:
    game.eval("RANDO.on_gold_bolt('Sargasso 2')")
    run = game.eval("RANDO.state.run")
    objective(game, "MIS_INTRO", "OBJ_INTRO_PARADE_START_CINE", 1)
    game.frame(10)
    assert game.eval("RANDO.state.run") == run + 1
