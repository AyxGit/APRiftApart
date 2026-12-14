"""Local recovery against RatchetRA, a simulated helper and temporary save folders."""

import asyncio
from pathlib import Path

import pytest

from test_client import AP_DIR, ids, make_context, world  # noqa: F401
from test_lua_bridge import Game, RATCHETRA, checks, receive, status
from test_shop_returns import MOCK, ack, purchase, setup

pytestmark = pytest.mark.skipif(not (AP_DIR and RATCHETRA), reason="set AP_DIR and RATCHETRA_DIR")


def apply(g, action, key):
    snapshot = g.call("ap_repair_state", action, key)
    assert not snapshot.startswith("error|"), snapshot
    return g.call("ap_repair_apply", action, key, snapshot, g.eval("RANDO.version"), True)


def activate(g):
    g.lua.execute("HARNESS.mail[0x158]=0x31525041; RANDO.state.current_planet='scarstu'")


def phantom_scene(enabled=True):
    g = setup({"shop_checks": False, "require_omniglove": enabled})
    activate(g)
    g.lua.execute("""
        RANDO.state.current_planet = 'nefarious_city'
        RANDO_HUB.state().obj.MIS_NEFCITY_01 = {s=1, o='OBJ_NEFCITY_SKIDD_GETGLOVE_COMPLETE'}
    """)
    g.frame(1)
    return g


def test_only_story_upgrade_is_removed_and_ap_copy_can_arrive():
    g = phantom_scene()
    for key in ("grapple", "rift_tether", "omniglove"):
        g.fire("GadgetItemAddedEvent", ConfigTypeHash=g.eval(f"RANDO_DATA.items.{key}.type_id"))
        g.frame(1)
    assert list(g.h.requested.values()) == ["98F2996246EB8469"]
    assert g.h.mail[0x14c] == 0x31525041
    assert g.call("ap_receive", 1, [["omniglove", "Bob"]]) == "wait"
    ack(g)
    assert g.eval("RANDO.state.gadgets_seen.grapple and RANDO.state.gadgets_seen.rift_tether")
    assert "omniglove=absent" in g.call("ap_repair_state")
    assert status(g)["received"] == "0" and not checks(g)
    receive(g, "omniglove")
    assert g.eval("RANDO.state.real.omniglove.status") == "queued"
    g.fire("GadgetItemAddedEvent", ConfigTypeHash=2983765807)
    g.frame(150)
    assert g.h.purchase_requests == 1 and status(g)["received"] == "1"


@pytest.mark.parametrize("case", ["legacy", "delivered", "race", "different_scene", "different_load", "missing_helper"])
def test_omniglove_guard_leaves_unrelated_grants_alone(case):
    g = phantom_scene(case != "legacy")
    if case == "delivered":
        receive(g, "omniglove")
    if case == "different_scene":
        g.lua.execute("RANDO_HUB.state().obj.MIS_NEFCITY_01.o='OBJ_NEFCITY_BAZAAR'")
    if case == "missing_helper":
        g.h.mail[0x158] = 0
    g.fire("GadgetItemAddedEvent", ConfigTypeHash=2983765807)
    if case == "race":
        receive(g, "omniglove")
    if case == "different_load":
        g.lua.execute("RANDO.loads_seen=(RANDO.loads_seen or 0)+1")
    g.frame(180)
    assert not g.h.purchase_requests and not checks(g)
    assert g.eval("RANDO.state.gadgets_seen.omniglove")


@pytest.mark.parametrize("key", ["glitch", "box_breaker", "omniglove", "map_o_matic", "hoverboots"])
def test_story_gadget_removal_and_later_receipt_without_shop_checks(key):
    g = setup({"shop_checks": False})
    activate(g)
    it = g.eval(f"RANDO_DATA.items['{key}']")
    g.fire("GadgetItemAddedEvent", ConfigTypeHash=it.type_id)
    assert key + "=observed" in g.call("ap_repair_state")
    assert apply(g, "remove", key).startswith("pending")
    assert g.h.mail[0x14c] == 0x31525041
    assert g.h.requested[1] == it.id
    assert g.call("ap_receive", 1, [[key, "Bob"]]) == "wait"
    ack(g)
    assert key + "=absent" in g.call("ap_repair_state")
    assert status(g)["shop_sent"] == "0"
    assert not checks(g)
    receive(g, key)
    assert g.eval(f"RANDO.state.real['{key}'].status") == "queued"
    assert status(g)["received"] == "1"


def test_no_automatic_shop_or_level_check_for_a_manual_weapon():
    g = setup()
    activate(g)
    assert apply(g, "add", "weapon:enforcer").startswith("grant queued")
    g.fire("WeaponLevelUpEvent", WeaponName="ProtoShotgun", PrevLevel=0, NewLevel=1)
    g.lua.execute("RANDO_SHOP.owns = function(key) return key=='weapon:enforcer' end")
    g.frame(605)
    assert not checks(g)
    assert status(g)["received"] == "0"
    assert "weapon:enforcer=queued*" in g.call("ap_repair_state")
    receive(g, "weapon:enforcer")
    assert checks(g) == ["vendor:enforcer"]
    assert g.eval("RANDO.state.ap_manual['weapon:enforcer']") is None


def test_helper_refusal_leaves_state_intact_and_manual_intent_never_leaks():
    g = setup()
    activate(g)
    receive(g, "glitch")
    assert "delivery in progress" in g.call("ap_repair_state", "remove", "glitch")
    g.fire("GadgetItemAddedEvent", ConfigTypeHash=g.eval("RANDO_DATA.items.glitch.type_id"))
    assert apply(g, "remove", "glitch").startswith("pending")
    ack(g, 2)
    assert status(g)["repair"].startswith("uncertain")
    assert g.eval("RANDO.state.inventory.glitch")
    purchase(g)
    assert g.h.mail[0x14c] == 0
    ack(g)
    assert checks(g) == ["vendor:enforcer"]
    assert status(g)["received"] == "1"


def test_manual_grant_suppression_survives_save_reload():
    from test_lua_bridge import SEED, SHOP
    g = setup()
    activate(g)
    apply(g, "add", "weapon:enforcer")
    apply(g, "add", "access:sargasso")
    exported = g.call("rando_export_chunk", 1)
    later = Game(RATCHETRA)
    later.call("ap_set_seed", SEED, SHOP)
    later.run_until(lambda: status(later)["state"] == "restoring")
    assert later.eval(f"rando_import_state((function() {exported} end)())")
    assert later.eval("RANDO.state.access.sargasso")
    later.lua.execute("RANDO_SHOP.owns = function(key) return key=='weapon:enforcer' end")
    later.frame(605)
    assert not checks(later)
    assert later.eval("RANDO.state.ap_manual['weapon:enforcer']")
    assert status(later)["received"] == "0"


@pytest.mark.parametrize("route", ["ship", "story"])
@pytest.mark.parametrize("source", ["absent", "manual", "removed", "received"])
def test_sargasso_arrival_after_local_repair_and_reload(route, source):
    """Check the hub's landing decision after Nefarious City, up to the native flight."""
    from test_lua_bridge import SEED, SHOP

    g = setup()
    receive(g, "access:corson_v", "access:nefarious_city", "access:scarstu", "hoverboots", "map_o_matic")
    g.lua.execute("""
        RANDO.state.current_planet = 'nefarious_city'
        local h = RANDO_HUB.state()
        h.started, h.phase = true, 'hub'
        h.done.corson_intro, h.done.nefcity_1, h.n_done = 1, 1, 2
    """)
    key = "access:sargasso"
    if source != "absent":
        assert apply(g, "add", key).startswith("add ")
    if source in ("removed", "received"):
        assert apply(g, "remove", key).startswith("remove ")
    if source == "received":
        receive(g, key)

    saved = g.call("rando_export_chunk", 1)
    later = Game(RATCHETRA)
    later.call("ap_set_seed", SEED, SHOP)
    assert later.run_until(lambda: status(later)["state"] == "restoring")
    assert later.eval(f"rando_import_state((function() {saved} end)())")
    assert later.run_until(lambda: status(later)["shuffle"] == "on")
    opened = source in ("manual", "received")
    assert later.eval("RANDO_HUB.playable_on('sargasso') ~= nil") is opened
    assert later.eval("RANDO_HUB.playable_on('scarstu') ~= nil")
    assert ("access:sargasso=open*" in later.call("ap_repair_state")) == (source == "manual")

    if route == "ship":
        later.fire("PlanetMenuAcceptEvent", DestinationCheckpointName="CHK_SARG_GELFACTORY_LANDINGPAD",
                   InterplanetaryCheckpointName="CHK_TRANSITION_TO_SARG")
        assert later.eval("RANDO_HUB.menu.planet") == "sargasso"
    else:
        # The game's automatic trip at the end of the city has no ship event.
        later.lua.execute("RANDO_HUB.session.finished_frame = RANDO_HUB.frame")
    later.lua.execute("RANDO.state.current_planet = 'sargasso'")
    assert later.eval("RANDO_HUB.on_arrival('sargasso', 'nefarious_city')")
    if opened:
        assert later.eval("RANDO_HUB.state().current") == "sargasso_1"
        assert "travel away" in later.call("ap_repair_state", "remove", key)
    elif route == "ship":
        assert later.eval("RANDO_HUB.state().sent_back") == 1
    else:
        assert later.eval("RANDO_HUB.order_kept.pid") == "sargasso"
    assert not checks(later)
    assert status(later)["received"] == ("6" if source == "received" else "5")


def test_held_extra_weapon_removal_cannot_trigger_a_vendor_or_level_check():
    g = setup()
    activate(g)
    g.lua.execute("RANDO_OMEGA={held={enforcer=true}}")
    assert "weapon:enforcer=observed" in g.call("ap_repair_state")
    assert apply(g, "remove", "weapon:enforcer").startswith("pending")
    ack(g)
    g.frame(610)
    assert not checks(g)
    assert status(g)["shop_sent"] == "0"
    assert status(g)["received"] == "0"


@pytest.mark.parametrize("variant", ["placeholder", "active", "xp", "wrong_id", "unreadable", "other_owner"])
def test_removed_weapon_with_leftover_ammo_after_hero_change(variant):
    g = setup()
    activate(g)
    g.lua.execute("""
        RANDO_OMEGA = {
            held={enforcer=true}, inv={hero_owned=true,records={enforcer={id_at=55}}},
            ID_OF={enforcer="expected"}, REL={xp=16}, EMPTY_SLOT_FROM=5000,
            slot_of=function() return 5027 end, hex64=function() return "expected" end,
            read=function() return {string.byte(string.rep("\\0", 20),1,20)} end
        }
    """)
    assert "weapon:enforcer=observed" in g.call("ap_repair_state")
    assert apply(g, "remove", "weapon:enforcer").startswith("pending")
    ack(g)
    g.lua.execute({
        "placeholder": "",
        "active": "RANDO_OMEGA.slot_of=function() return 1008 end",
        "xp": "RANDO_OMEGA.read=function() local b={}; for i=1,20 do b[i]=0 end; b[17]=1; return b end",
        "wrong_id": "RANDO_OMEGA.ID_OF.enforcer='different'",
        "unreadable": "RANDO_OMEGA.read=function() error('busy') end",
        "other_owner": "RANDO_OMEGA.inv.hero_owned=false",
    }[variant])
    if variant == "placeholder":
        assert "weapon:enforcer=absent" in g.call("ap_repair_state")
        assert apply(g, "add", "weapon:enforcer").startswith("grant queued")
        assert "weapon:enforcer=absent" not in g.call("ap_repair_state")
    else:
        assert "weapon:enforcer=observed" in g.call("ap_repair_state")
    assert not checks(g)


def test_duplicate_gadget_is_refused_even_when_a_delivery_was_marked_failed():
    g = setup()
    activate(g)
    g.lua.execute("RANDO.state.gadgets_seen.glitch=true; RANDO.state.real.glitch={status='failed'}")
    assert "already recorded" in g.call("ap_repair_state", "add", "glitch")
    assert "unsupported" in g.call("ap_repair_state", "add", "grapple")
    assert not g.h.purchase_requests


def test_protected_items_and_changed_scene_cannot_be_removed():
    g = setup()
    assert "APR1" in g.call("ap_repair_state", "remove", "glitch")
    activate(g)
    g.lua.execute("RANDO.state.access.savali=true; RANDO.state.current_planet='savali'; "
                  "RANDO.state.omega.enforcer=true")
    for key in ["access:savali", "access:scarstu", "access:nefarious_city", "access:corson_v",
                "weapon:enforcer", "omega:enforcer", "grapple", "filler:bolts:2500", "weapon:combuster"]:
        assert g.call("ap_repair_state", "remove", key).startswith("error|")
    snapshot = g.call("ap_repair_state", "remove", "glitch")
    g.lua.execute("RANDO.loads_seen=RANDO.loads_seen+1")
    assert g.call("ap_repair_apply", "remove", "glitch", snapshot, g.eval("RANDO.version"), True).startswith("cancelled")
    g.fire("UIWeaponVendorOpenEvent")
    assert "close the shop" in g.call("ap_repair_state")
    assert not g.h.purchase_requests


async def client(world, tmp_path, monkeypatch):
    from worlds.rac_rift_apart import repairs
    from worlds.rac_rift_apart.client import RiftApartCommandProcessor

    g = Game(RATCHETRA)
    ctx = make_context(world, g)
    ctx.companion.game_folder = lambda: str(tmp_path / "game")
    monkeypatch.setattr(repairs, "native_folder", lambda: tmp_path / "saves")
    messages = []
    ctx.repairs.log = messages.append
    await ctx.tick()
    g.frame(5)
    assert g.call("rando_mark_restored") == "ok"
    g.lua.execute(MOCK)
    activate(g)
    await ctx.tick()
    return ctx, g, RiftApartCommandProcessor(ctx), messages


def test_client_audit_backup_confirm_and_match(world, tmp_path, monkeypatch):
    async def run():
        ctx, g, command, log = await client(world, tmp_path, monkeypatch)
        try:
            slot = tmp_path / "saves" / "profile" / "slot0-s.save"
            slot.parent.mkdir(parents=True)
            slot.write_bytes(b"native slot")
            (slot.parent / "-userprefs.save").write_bytes(b"untouched")
            assert command("/repair list")
            assert command("/repair add Blizar Prime")
            await ctx.tick()
            assert not g.eval("RANDO.state.access.blizar_prime")
            assert "PREVIEW ONLY" in " ".join(log)
            assert command("/repair apply")
            await ctx.tick()
            assert g.eval("RANDO.state.access.blizar_prime"), log
            assert not command("/repair apply")
            backup, = (Path(ctx.companion.folder()) / "repairs").iterdir()
            assert (backup / "slots/profile/slot0-s.save").read_bytes() == slot.read_bytes()
            assert not (backup / "slots/profile/-userprefs.save").exists()
            text = next(backup.glob("rando_*.lua")).read_text()
            assert '["access"]={}' in text
            assert command("/audit")
            await ctx.tick()
            assert any("No AP receipt" in m and "Blizar Prime" in m for m in log)
            assert command("/repair match Blizar Prime")
            await ctx.tick()
            assert command("/repair apply")
            await ctx.tick()
            assert not g.eval("RANDO.state.access.blizar_prime")
            assert not ctx.sent_checks and not ctx.sent_messages
            assert not g.h.purchase_requests
        finally:
            await ctx.shutdown()
    asyncio.run(run())


def test_restoring_missing_grant_after_manual_removal_keeps_receipts(world, tmp_path, monkeypatch):
    async def run():
        from datetime import datetime
        from worlds.rac_rift_apart import repairs

        class FrozenClock:
            @staticmethod
            def now():
                return datetime(2026, 12, 13, 12, 35, 41)

        monkeypatch.setattr(repairs, "datetime", FrozenClock)
        ctx, g, command, log = await client(world, tmp_path, monkeypatch)
        try:
            item_id, = ids(world, "Glitch")
            ctx.items_received = [ctx.network_item(item_id, 5, 2)]
            await ctx.tick()
            g.fire("GadgetItemAddedEvent", ConfigTypeHash=g.eval("RANDO_DATA.items.glitch.type_id"))
            assert command("/repair remove Glitch")
            await ctx.tick()
            assert command("/repair apply")
            await ctx.tick()
            assert g.h.purchase_requests == 1, log
            ack(g)
            assert command("/audit") is False  # waiting for the client to read the acknowledgment
            await ctx.tick()
            assert command("/audit")
            await ctx.tick()
            assert any("Missing locally" in m and "Glitch" in m for m in log)
            assert command("/repair match Glitch")
            await ctx.tick()
            assert command("/repair apply")
            await ctx.tick()
            assert g.eval("RANDO.state.inventory.glitch"), log
            assert len(list((Path(ctx.companion.folder()) / "repairs").iterdir())) == 2
            assert g.eval("RANDO.state.ap_manual.glitch") is None
            assert not ctx.sent_checks and not ctx.sent_messages
            assert status(g)["received"] == "1"
        finally:
            await ctx.shutdown()
    asyncio.run(run())


@pytest.mark.parametrize("cause", ["stale", "cancel", "disconnected", "new_item", "folder", "expired", "version"])
def test_client_fails_closed(world, tmp_path, monkeypatch, cause):
    async def run():
        from worlds.rac_rift_apart import repairs
        ctx, g, command, log = await client(world, tmp_path, monkeypatch)
        try:
            assert not command("/repair add Progressive Burst Pistol")
            assert command("/repair add Map-O-Matic")
            await ctx.tick()
            assert ctx.repairs.preview, log
            if cause == "stale":
                g.lua.execute("RANDO.state.current_planet='savali'")
            elif cause == "cancel":
                assert command("/repair cancel")
            elif cause == "disconnected":
                ctx.on_package("Connected", {"slot_data": ctx.slot_data})
            elif cause == "new_item":
                item_id, = ids(world, "Glitch")
                ctx.items_received = [ctx.network_item(item_id, 5, 2)]
            elif cause == "folder":
                ctx.companion.game_folder = lambda: None
            elif cause == "expired":
                from dataclasses import replace
                ctx.repairs.preview = replace(ctx.repairs.preview, expiry=0)
            elif cause == "version":
                real = repairs.backup

                def interrupted(*args):
                    result = real(*args)
                    g.lua.execute("RANDO.mark_changed()")
                    return result
                monkeypatch.setattr(repairs, "backup", interrupted)
            command("/repair apply")
            await ctx.tick()
            assert not g.eval("RANDO.state.inventory.map_o_matic"), log
            assert not ctx.sent_checks
            assert not command("/repair apply")
        finally:
            await ctx.shutdown()
    asyncio.run(run())
