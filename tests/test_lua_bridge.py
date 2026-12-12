"""lua/20_ap_bridge.lua against RatchetRA's real scripts (see lua_harness.py). Run with pytest from the repo root."""

from __future__ import annotations

import pytest

pytest.importorskip("lupa")

from lua_harness import Game, ratchetra_dir  # noqa: E402

RATCHETRA = ratchetra_dir()
pytestmark = pytest.mark.skipif(RATCHETRA is None, reason="set RATCHETRA_DIR to a RatchetRA checkout")

SEED = "ap-12345678901234567890-1"
OPTIONS = {"armor_pods": True, "collectibles": True, "omega_weapons": True, "arsenal_restored_weapons": False}


def status(game: Game) -> dict[str, str]:
    return dict(part.split("=", 1) for part in game.call("ap_status").split(";") if "=" in part)


def started(game: Game) -> Game:
    """Seed made for the slot, and the companion found no saved progress (the first session of a slot)."""
    assert status(game)["state"] == "waiting"
    game.call("ap_set_seed", SEED, OPTIONS)
    assert game.run_until(lambda: status(game)["state"] != "generating"), game.logs[-20:]
    assert status(game)["state"] == "restoring", game.logs[-20:]
    assert game.call("rando_mark_restored") == "ok"
    assert status(game)["state"] == "ready"
    return game


@pytest.fixture()
def game() -> Game:
    return started(Game(RATCHETRA))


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


def test_items_are_given_once_in_order(game: Game) -> None:
    batch = [["access:savali", ""], ["weapon:enforcer", "Bob"], ["filler:bolts:2500", ""]]
    assert game.call("ap_receive", 1, batch) == "3"
    assert game.eval("RANDO.state.access.savali") is True
    assert game.eval("RANDO.state.inventory['weapon:enforcer']") is True
    assert game.eval("#RANDO.state.currency_queue") == 1
    assert game.eval("RANDO.state.currency_queue[1].why") == "ap:3"
    assert game.eval("RANDO.state.currency_queue[1].count") == 2500
    assert any("From Bob: Enforcer" in n for n in game.notices) or \
        any("Enforcer" in line for line in game.logs)

    # the client sends the whole list again after a reconnect: nothing is given twice
    assert game.call("ap_receive", 1, batch + [["omniglove", ""]]) == "4"
    assert game.eval("#RANDO.state.currency_queue") == 1
    assert game.eval("RANDO.state.inventory['omniglove']") is True

    # a gap (item 6 before item 5) stops the batch
    assert game.call("ap_receive", 6, [["weapon:ricochet", ""]]) == "4"
    assert game.eval("RANDO.state.inventory['weapon:ricochet']") is None


def test_items_wait_until_the_save_is_restored() -> None:
    fresh = Game(RATCHETRA)
    fresh.call("ap_set_seed", SEED, OPTIONS)
    fresh.run_until(lambda: status(fresh)["state"] != "generating")
    assert fresh.call("ap_receive", 1, [["access:savali", ""]]) == "wait"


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
