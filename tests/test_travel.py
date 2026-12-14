"""Simulate the observed Epic ship and pub action graphs. Handles are local to a loaded scene."""

import ctypes

import pytest

from test_lua_bridge import Game, OPTIONS, RATCHETRA, SEED, checks, receive, started, status

pytestmark = pytest.mark.skipif(RATCHETRA is None, reason="set RATCHETRA_DIR")

SCENE = """
local H, F = RANDO_HUB, HARNESS
local h = H.state()
h.started, h.current, h.phase = true, 'nefcity_1', 'hub'
h.done.corson_intro, h.n_done = 1, 1
h.obj.MIS_NEFCITY_01 = {o='OBJ_NEFCITY_BAZAAR_COMPLETE',s=1}
RANDO.state.current_planet = 'nefarious_city'
RANDO_TRAVEL.last_checkpoint = {name='CHK_NEFCITY_SHIP'}
F.hero_pos = {-104,24,-159}
F.activations, F.boards, F.opens, F.warps, F.primes = 0,0,0,0,0
rivet.warp = function(cp)
    assert(cp == 'CHK_NEFCITY_SHIP')
    F.warps = F.warps + 1
    return true
end
H.prime_one = function(d, why, cb)
    assert(d.id == 'scarstu_1')
    if why ~= 'AP early ship' then return end   -- RatchetRA primes normally once the city is done
    F.primes = F.primes + 1
    cb(true,'active')
end
local names = {'veh_escape_ship', 'CINE_TRIGGER_JUMP_IN', 'gbl_gp_PlanetMenuRTT_01','simplepromptvolume',
               'weapons check door', 'weapons check door_closed', 'weapons check door_open'}
rivet.name = function(id) return names[id-100] end
rivet.position = function(id)
    if id == 1 then return table.unpack(F.hero_pos) end
    if id == 101 then return -106,24,-161 end
    if id == 102 then return -104,26,-159 end
    if id == 105 then return F.door_x or 14,513,3.5 end
end
local function actors(plug, ...) return {type='actors',plug_name=plug,value={...}} end
function F.scene(base)
    local nodes, entries = {}, {}
    local function n(i, class, vars)
        local v={component=base+i, class=class, zone='test', vars=vars or {}, inputs={}, outputs={}}
        nodes[v.component] = v
        entries[class] = entries[class] or {}
        table.insert(entries[class],{component=v.component})
        return v
    end
    local function link(src, dst, out, into)
        table.insert(src.outputs,{to=dst, plug_name=out,to_plug_name=into})
        table.insert(dst.inputs,{from=src})
    end
    link(n(1,'CheckPlanetaryTravelAction'),n(2,'ActorControlAction',{actors('Target',101,102,103,104)}),'Yes','Activate')
    for i=1,32 do n(50+i,'OnEnterVolumeAction') end
    local gate=n(4,'CheckObjectiveStateAction',{{value='MIS_INTRO'},{value='OBJ_INTRO_PASSIVE_SHIFT'}})
    link(n(3,'OnEnterVolumeAction',{actors(nil,102)}),gate)
    local board=n(5,'PassThruAction')
    link(gate,board,'Complete','In')
    link(board,n(6,'UIViewRTTLoadAction',{actors(nil,103)}))
    local mover=n(7,'SimpleMoverAction',{actors('Start',105)})
    for i=1,25 do n(100+i,'SetActorAction') end
    link(n(8,'SetActorAction',{actors(nil,106),actors('Value',106)}),mover)
    link(n(9,'SetActorAction',{actors(nil,106),actors('Value',107)}),mover)
    mover.inputs, mover.inputs_truncated = {}, true  -- Epic can lose both setters on reverse lookup
    F.nodes=nodes
    rivet.script_nodes = function(class) return entries[class] or {} end
    rivet.script_node = function(id) return assert(nodes[id], 'stale scene handle') end
    rivet.signal = function(id,plug)
        if id==base+2 and plug=='Activate' then F.activations=F.activations+1
        elseif id==base+5 and plug=='In' then F.boards=F.boards+1
        elseif id==base+9 and plug=='In' then F.opens=F.opens+1;F.door_x=17.5
        else F.invalid=true end
    end
end
F.scene(0)
"""


def setup_ship(scarstu=True):
    g = started(Game(RATCHETRA))
    receive(g, "access:nefarious_city")
    if scarstu:
        receive(g, "access:scarstu")
    g.lua.execute(SCENE)
    assert g.run_until(lambda: status(g)["shuffle"] == "on")
    return g


def request(g):
    return g.call("ap_ship", SEED, int(status(g)["run"]))


def test_jump_uses_only_the_native_cockpit_and_rearms():
    g = setup_ship()
    g.frame(60)
    assert (g.h.activations, g.h.primes, g.h.boards) == (1, 1, 0)
    for i in (1, 2):
        g.h.hero_pos[2] = 25.5
        g.frame(130)
        assert g.h.boards == i
        g.h.hero_pos[2] = 24
        g.frame(5)
    assert g.h.activations == g.h.primes == 1
    assert not g.h.invalid and not checks(g)


@pytest.mark.parametrize("objective,expected", [
    ("OBJ_NEFCITY_START", 1), ("OBJ_NEFCITY_BAZAAR", 0), ("OBJ_NEFCITY_BAZAAR_COMPLETE", 0),
])
def test_early_ship_explains_crank_without_advancing_city(objective, expected):
    g = setup_ship()
    g.eval("RANDO_HUB.state().obj.MIS_NEFCITY_01").o = objective
    assert "Jump" in request(g)
    g.frame(300)
    assert sum("bolt crank" in n for n in g.notices) == expected
    assert not any("enemies ignore" in n for n in g.notices)
    assert g.eval("RANDO_HUB.state().obj.MIS_NEFCITY_01.o") == objective
    assert not checks(g) and not g.h.boards and g.h.activations == 1


def test_early_scarstu_return_offers_combat_recovery_without_restarting():
    g = setup_ship()
    g.lua.execute("""
        RANDO.state.current_planet = 'scarstu'
        local h = RANDO_HUB.state()
        h.current, h.phase = 'scarstu_1', 'away'
        h.obj.MIS_ZURK_01_VISIT_01 = {o='OBJ_ZURK_03_PUB_POST_MEET_ZURKON_CINE',s=1}
    """)
    assert "Jump" in request(g)
    g.lua.execute("""
        RANDO.state.current_planet = 'nefarious_city'
        RANDO_HUB.on_arrival('nefarious_city','scarstu')
        rivet.hero_play_as = function() error('already playing') end
        RANDO_TRAVEL.last_checkpoint.name = 'CHK_NEFCITY_SHIP'
    """)
    g.frame(480)
    assert sum("enemies ignore" in n for n in g.notices) == 1
    assert g.h.activations == g.h.warps == 1 and g.h.boards == 0
    assert not checks(g) and not g.eval("RANDO_HUB.state().done.scarstu_1")


def test_ship_scan_reacquires_trigger_when_city_replaces_pad():
    g = setup_ship()
    g.lua.execute("HARNESS.nodes[3].vars={}")
    assert "cockpit" in request(g)
    g.frame(125)
    assert g.h.activations == 1 and not g.h.boards
    g.lua.execute("HARNESS.scene(5000)")
    g.frame(230)
    assert g.h.activations == 2 and not g.h.boards
    g.h.hero_pos[2] = 25.5
    g.frame(10)
    assert g.h.boards == g.h.primes == 1 and not g.h.invalid


def test_warp_shows_ship_before_client_can_find_boarding_volume():
    g = setup_ship()
    g.lua.execute("rivet.script_nodes=function() return {} end")
    assert "Jump" in request(g)
    g.frame(130)
    run, ticket = int(status(g)["run"]), int(status(g)["ship_scan"])
    assert g.call("ap_ship_nodes", SEED, run, ticket, [1], []) == "ok"
    g.frame(150)
    assert g.h.activations == 1 and not g.h.boards
    assert g.call("ap_ship_nodes", SEED, run, ticket, [1], [3]) == "stale"
    ticket = int(status(g)["ship_scan"])
    assert g.call("ap_ship_nodes", SEED, run, ticket, [1], [3]) == "ok"
    g.frame(150)
    assert not status(g)["ship_scan"] and not g.h.boards
    g.h.hero_pos[2] = 25.5
    g.frame(120)
    assert g.h.activations == g.h.boards == g.h.primes == 1
    assert not g.h.invalid and not checks(g)


def test_ship_scan_rejects_stale_replies_and_wrong_connections():
    g = setup_ship()
    g.lua.execute("rivet.script_nodes=function() return {} end")
    g.frame(45)
    ticket = int(status(g)["ship_scan"])
    run = int(status(g)["run"])
    assert g.call("ap_ship_nodes", SEED, run + 1, ticket, [1], [3]) == "stale"
    assert g.call("ap_ship_nodes", SEED, run, ticket + 1, [1], [3]) == "stale"
    g.lua.execute("HARNESS.nodes[4].vars[1].value='BAD_GATE'")
    assert g.call("ap_ship_nodes", SEED, run, ticket, [1], [3]) == "ok"
    assert g.call("ap_ship_nodes", SEED, run, ticket, [1], [3]) == "stale"
    g.frame(65)
    assert not g.h.activations and not g.h.boards


def test_missing_coordinates_do_not_prime_and_normal_parade_keeps_native_jump():
    g = setup_ship(False)
    g.lua.execute("RANDO.state.ap_objectives={['MIS_INTRO/OBJ_INTRO_PASSIVE_SHIFT']=1}")
    g.frame(60)
    g.h.hero_pos[2] = 25.5
    g.frame(10)
    assert g.h.activations == 1
    assert g.h.primes == g.h.boards == 0
    receive(g, "access:scarstu")
    g.frame(60)
    assert g.h.primes == 1


@pytest.mark.parametrize("change", ["HARNESS.nodes[4].vars[1].value='MIS_OTHER'",
                                    "HARNESS.nodes[6].vars[1].value[1]=101",
                                    "HARNESS.nodes[5].zone='other'",
                                    "HARNESS.nodes[2].vars[1].value[4]=101",
                                    "rivet.scene_ready=function() return false end"])
def test_wrong_graph_or_busy_scene_does_nothing(change):
    g = setup_ship()
    g.lua.execute(change)
    g.frame(45)
    g.h.hero_pos[2] = 25.5
    g.frame(10)
    assert g.h.activations == g.h.boards == g.h.primes == 0
    assert not g.h.invalid


def test_reacquire_scene_and_validate_cached_target_on_jump():
    g = setup_ship()
    g.lua.execute("""
        local name = rivet.name
        rivet.name = function(a)
            if a == 666 then error("no actor for handle") end
            return name(a)
        end
        table.insert(HARNESS.nodes[2].vars[1].value, 1, 666)
        HARNESS.nodes[51].vars = {{type='actors',value={666}}}
    """)
    g.frame(35)
    assert g.h.activations == 1
    g.lua.execute("HARNESS.nodes[4].vars[1].value='BAD_GATE'")
    g.h.hero_pos[2] = 25.5
    g.frame(3)
    assert g.h.boards == 0
    g.lua.execute("HARNESS.scene(1000); RANDO.loads_seen = 7")
    g.h.hero_pos[2] = 24
    g.frame(50)
    g.h.hero_pos[2] = 25.5
    g.frame(3)
    assert g.h.activations == 2 and g.h.boards == 1
    assert not g.h.invalid


def mock_sargasso(g, initial):
    g.h.mission_state = initial
    g.lua.execute("""
        local D, F = RANDO_CAMPAIGN_RT, HARNESS
        local call = D.mission_call
        D.native_ok = function(kind) return kind=='query' or kind=='set_state' end
        D.mission_call = function(kind, name, cb, state, ...)
            if name~='MIS_SARG_01_FIRST_VISIT' then return call(kind,name,cb,state,...) end
            local before = F.mission_state
            if kind=='set_state' then F.mission_state=state else assert(kind=='query') end
            cb({code=11,before=before,after=F.mission_state})
        end
    """)


@pytest.mark.parametrize("initial", [0, 1, 2, 4])
def test_only_undo_unstarted_sargasso_offers_created_by_bridge(initial):
    from test_repairs import apply
    g = setup_ship()
    mock_sargasso(g, initial)
    g.frame(60)
    assert g.h.mission_state == initial
    assert "applied" in apply(g, "add", "access:sargasso")
    g.frame(135)
    assert g.h.mission_state == (initial or 1)
    assert bool(g.eval("RANDO_HUB.state().ap_sargasso_offer")) == (initial == 0)
    assert "applied" in apply(g, "remove", "access:sargasso")
    g.frame(135)
    assert g.h.mission_state == initial
    assert not g.eval("RANDO_HUB.state().ap_sargasso_offer")
    assert not checks(g)


def test_sargasso_delivery_and_later_removal_preserve_started_mission():
    from test_repairs import apply
    g = setup_ship()
    mock_sargasso(g, 0)
    receive(g, "access:sargasso")
    g.frame(55)
    assert g.h.mission_state == 1
    g.h.mission_state = 2
    assert "applied" in apply(g, "remove", "access:sargasso")
    g.frame(135)
    assert g.h.mission_state == 2 and not checks(g)


def test_ship_command_waits_for_pad_then_requires_a_jump():
    g = setup_ship()
    g.lua.execute("RANDO_TRAVEL.last_checkpoint.name='CHK_NEFCITY_START'")
    assert "Wrong" in g.call("ap_ship", "different-seed", 1)
    assert "Wrong" in g.call("ap_ship", SEED, 999)
    assert "cockpit" in request(g)
    assert "Already" in request(g)
    g.frame(125)
    assert g.h.warps == 1 and g.h.boards == 0
    g.lua.execute("RANDO_TRAVEL.last_checkpoint.name='CHK_NEFCITY_SHIP'")
    g.frame(50)
    assert g.h.activations == 1 and not g.h.boards
    g.frame(350)
    assert not g.h.boards
    g.h.hero_pos[2] = 25.5
    g.frame(150)
    assert g.h.boards == 1 and g.h.primes == 1
    assert not g.h.invalid and not checks(g)


@pytest.mark.parametrize("change,expected", [
    ("HARNESS.nodes[2].vars[1].value[4]=101", 0),  # missing the native prompt
    ("HARNESS.nodes[4].vars[1].value='MIS_OTHER'", 1),  # ship present, wrong jump path
    ("RANDO.state.ap_objectives={['MIS_INTRO/OBJ_INTRO_PASSIVE_SHIFT']=1}", 1),
])
def test_warp_validates_ship_and_jump_separately(change, expected):
    g = setup_ship()
    g.lua.execute(change)
    assert "Jump" in request(g)
    g.frame(240)
    g.h.hero_pos[2] = 25.5
    g.frame(90)
    assert g.h.activations == expected and not g.h.boards
    assert not g.h.invalid and not checks(g)


@pytest.mark.parametrize("arrival", ["normal", "interrupted", "falling", "other_checkpoint"])
def test_locked_flight_returns_to_pad_only_after_landing(arrival):
    g = setup_ship()
    g.fire("PlanetMenuAcceptEvent", DestinationCheckpointName="CHK_SARG_GELFACTORY_LANDINGPAD",
           InterplanetaryCheckpointName="CHK_TRANSITION_TO_SARG")
    g.lua.execute("""
        RANDO.state.current_planet='sargasso'
        RANDO_HUB.on_arrival('sargasso', 'nefarious_city')
        RANDO_TRAVEL.last_checkpoint={name='CHK_TRANSITION_TO_SARG',planet='sargasso'}
    """)
    g.frame(550)
    assert not g.h.warps
    assert "transition" in request(g)
    assert g.eval("RANDO_HUB.state().sent_back") == 1
    if arrival == "interrupted":
        g.lua.execute("RANDO.state.current_planet='nefarious_city'")
    g.lua.execute("""
        RANDO_TRAVEL.last_checkpoint={name='CHK_SARG_GELFACTORY_LANDINGPAD',
                                     planet='sargasso',frame=RANDO_TRAVEL.frame}
    """)
    g.frame(90)
    assert not g.h.warps
    if arrival != "interrupted":
        assert "transition" in request(g)
    g.frame(320)
    if arrival == "interrupted":
        assert not g.h.warps
        return
    assert g.h.warps == 1
    g.lua.execute("""
        RANDO.state.current_planet='nefarious_city'
        RANDO_HUB.on_arrival('nefarious_city','sargasso')
        rivet.hero_play_as = function() error('already playing') end
        RANDO_TRAVEL.last_checkpoint={name='CHK_NEFCITY_SHIP',planet='nefarious_city'}
    """)
    if arrival != "normal":
        g.lua.execute("HARNESS.hero_pos = {152,-491,-333}")
    if arrival == "other_checkpoint":
        g.lua.execute("RANDO_TRAVEL.last_checkpoint.name='CHK_NEFCITY_START'")
    g.frame(600)
    assert g.h.warps == (2 if arrival == "falling" else 1)
    assert g.eval("RANDO_HUB.state().current") == "nefcity_1"
    assert not checks(g)


@pytest.mark.parametrize("arrival", ["locked", "locked_repeat", "locked_intro", "unlocked", "city_rift"])
def test_automatic_story_trip_respects_coordinates_and_waits_for_touchdown(arrival):
    g = setup_ship()
    if arrival == "unlocked":
        receive(g, "access:sargasso")
    if arrival != "city_rift":
        g.lua.execute("""
            local h = RANDO_HUB.state()
            h.current, h.done.nefcity_1, h.n_done = nil, 2, 2
            RANDO_HUB.session.finished_frame = RANDO_HUB.frame
        """)
    g.lua.execute("""
        local h, t = RANDO_HUB, RANDO_TRAVEL
        RANDO.state.current_planet = 'sargasso'
        h.on_arrival('sargasso', 'nefarious_city')
        t.last_checkpoint = {name='CHK_TRANSITION_TO_SARG', planet='sargasso', loaded=true, frame=t.frame}
        h.on_checkpoint(t.last_checkpoint)
    """)
    if arrival == "unlocked":
        assert g.eval("RANDO_HUB.state().current") == "sargasso_1"
        assert not g.eval("RANDO_HUB.order_kept")
        return
    if arrival == "city_rift":
        assert not g.eval("RANDO_HUB.order_kept")
        assert g.eval("RANDO_HUB.state().current") == "nefcity_1"
    else:
        assert g.eval("RANDO_HUB.order_kept.pid") == "sargasso"
    g.frame(500)
    assert not g.h.warps and not g.eval("RANDO_HUB.expect")
    if arrival == "locked_intro":
        # Epic reported a ready scene and a loaded checkpoint during the
        # city finale's Sargasso cinematic, before the floor was safe.
        g.lua.execute("""
            local t,h = RANDO_TRAVEL,RANDO_HUB
            t.last_checkpoint = {name='CHK_SARG_01_LEGACY_START',planet='sargasso',loaded=true,frame=t.frame}
            h.state().obj.MIS_SARG_01_FIRST_VISIT={o='OBJ_SARG_01_START',s=1}
            h.on_checkpoint(t.last_checkpoint)
        """)
        g.frame(5500)
        assert not g.h.warps and not g.eval("RANDO_HUB.expect")
        assert "story scene" in request(g)
        g.lua.execute("RANDO_HUB.state().obj.MIS_SARG_01_FIRST_VISIT.o='OBJ_SARG_01_START_POSTCINE'")
    g.lua.execute("""
        local t = RANDO_TRAVEL
        t.last_checkpoint = {name='CHK_SARG_01_LEGACY_START_POSTCINE', planet='sargasso', loaded=true, frame=t.frame}
        RANDO_HUB.on_checkpoint(t.last_checkpoint)
    """)
    if arrival == "locked_repeat":
        g.lua.execute("RANDO_TRAVEL.last_checkpoint.loaded=false")
    g.frame(320)
    assert not g.h.warps
    g.frame(100)
    assert g.h.warps == (1 if arrival.startswith("locked") else 0)
    assert not g.eval("RANDO_HUB.state().done.sargasso_1") and not checks(g)
    assert status(g)["received"] == "2"


def interrupted_opening(flight=True):
    g = setup_ship()
    receive(g, "access:sargasso")
    g.lua.execute("""
        local H,T = RANDO_HUB, RANDO_TRAVEL
        H.state().obj.MIS_SARG_01_FIRST_VISIT={o='OBJ_SARG_01_START_POSTCINE',s=1}
        RANDO_CAMPAIGN_RT.known.MIS_SARG_01_FIRST_VISIT={state=2}
        T.hash_names[2498464355]='CHK_SARG_01_LEGACY_START'
        T.catalog = {done=true, planets={sargasso={
            CHK_SARG_01_LEGACY_START='area', CHK_SARG_01_LEGACY_START_POSTCINE='area',
            CHK_SARG_01_POCKETDIMENSION_START_POSTCINE='area'}}}
        H.launch_dest=function() end
        H.prime_one=function() end
        rivet.warp=function(cp)
            HARNESS.target=cp
            HARNESS.warps=HARNESS.warps+1
            return true
        end
        HARNESS.hero_pos={150,9.425,-329.7}
    """)
    if flight:
        g.fire("PlanetMenuAcceptEvent", DestinationCheckpointName="CHK_SARG_GELFACTORY_LANDINGPAD",
               InterplanetaryCheckpointName="CHK_TRANSITION_TO_SARG")
    g.lua.execute("""
        RANDO.state.current_planet='sargasso'
        RANDO_TRAVEL.last_checkpoint={name='CHK_SARG_GELFACTORY_LANDINGPAD',planet='sargasso',
                                      frame=RANDO_TRAVEL.frame,loaded=true}
        if RANDO_HUB.menu then RANDO_HUB.on_arrival('sargasso','nefarious_city')
        else RANDO_HUB.state().current='sargasso_1'; RANDO_HUB.state().phase='away' end
    """)
    return g


@pytest.mark.parametrize("ignored", [True, False])
def test_interrupted_opening_waits_for_touchdown_and_verifies_position(ignored):
    g = interrupted_opening()
    g.h.hero_pos[2] = 33
    g.frame(550)
    assert not g.h.warps
    g.h.hero_pos[2] = 9.425
    g.frame(145)
    assert g.h.warps == 1 and g.h.target == "CHK_SARG_01_LEGACY_START_POSTCINE", g.logs[-10:]
    g.lua.execute("RANDO_TRAVEL.last_checkpoint={name=HARNESS.target,planet='sargasso',loaded=true}")
    if not ignored:
        g.lua.execute("HARNESS.hero_pos={443,4.69,296}")
    g.frame(1100)
    assert g.h.warps == 1
    assert not g.h.queued[1]
    notes = g.eval("table.concat(AP_BRIDGE.notes, ' ')")
    assert ("Still at the pad?" if ignored else "If enemies ignore you") in notes
    assert notes.count("Restart from Last Checkpoint") == 1
    assert not checks(g) and status(g)["deaths"] == "0"


@pytest.mark.parametrize("fps", [30, 60, 120])
def test_touchdown_delay_uses_real_time(fps):
    g = interrupted_opening()
    g.lua.execute(f"rivet.time = function() return HARNESS.frame_no / {fps} end")
    g.h.hero_pos[2] = 32
    g.frame(530)
    assert not g.h.warps
    g.h.hero_pos[2] = 9.425
    g.frame(int(fps * 2.1))
    assert not g.h.warps
    g.frame(9)
    assert g.h.warps == 1
    assert "after touchdown" in g.eval("table.concat(AP_BRIDGE.notes, ' ')")


@pytest.mark.parametrize("change", [
    "", "delayed", "HARNESS.mail[0x170]=1368004068", "HARNESS.mail[0x15c]=0", "HARNESS.mail[0x160]=7",
    "HARNESS.hero_pos={150,9.4,-329.7}", "HARNESS.hero_pos={153,9.4,-329.7}",
    "RANDO_TRAVEL.hash_names[3018096480]=nil", "RANDO_TRAVEL.last_checkpoint.loaded=false",
    "HARNESS.hero_pos[1]=449", "AP_BRIDGE.dl.deaths=1", "RANDO.loads_seen=RANDO.loads_seen+1",
    "RANDO_CAMPAIGN_RT.known.MIS_SARG_01_FIRST_VISIT.state=4",
])
def test_native_restart_is_once_and_only_for_the_confirmed_opening(change):
    g = interrupted_opening()
    g.frame(325)
    assert g.h.warps == 1
    g.lua.execute("""
        local F, T = HARNESS, RANDO_TRAVEL
        F.mail = {[0x15c]=0x31504341, [0x170]=3018096480}
        F.requests = 0
        AP_BRIDGE.shop_channel = function() return 0x120000 end
        local read = RANDO_REAL.u32_at
        RANDO_REAL.u32_at = function(a)
            if a>=0x12015c and a<=0x120170 then return F.mail[a-0x120000] or 0 end
            return read(a)
        end
        rivet.write = function(a, data)
            local offset = tonumber(a,16)-0x120000
            assert(offset == 0x16c or offset == 0x160)
            local value, shift = 0,0
            for byte in data:gmatch("%x%x") do
                value = value | (tonumber(byte,16) << shift)
                shift = shift + 8
            end
            F.mail[offset] = value
            if offset == 0x160 then
                assert(F.mail[0x16c] == 3018096480 and value == 1)
                F.requests = F.requests + 1
                F.mail[0x164], F.mail[0x168] = value, 1
            end
        end
        F.hero_pos = {443,4.7,296}
        T.hash_names[3018096480] = F.target
        T.last_checkpoint = {name=F.target,planet='sargasso',hash=3018096480,loaded=true}
    """)
    if change == "delayed":
        # The opening ID changed a full second before the hero left the ship.
        g.lua.execute("HARNESS.hero_pos = {150,9.4,-329.7}")
        g.frame(60)
        assert g.h.requests == 0
        g.lua.execute("HARNESS.hero_pos = {443,4.7,296}")
        change = ""
    g.frame(6)
    assert g.h.requests == 0
    g.lua.execute(change)
    g.frame(30)
    if not change:
        g.lua.execute("rivet.hero=function() return 2 end")
    g.frame(600)
    assert g.h.requests == int(not change), g.logs[-12:]
    if not change:
        assert "restart changed hero" in g.eval("table.concat(AP_BRIDGE.notes, ' ')")
        assert status(g)["deaths"] == "0"
    assert not g.h.queued[1] and g.h.warps == 1 and not checks(g)


@pytest.mark.parametrize("change", [
    "RANDO_TRAVEL.last_checkpoint.name='CHK_SARG_GELFACTORY_LANDINGPAD'",
    "RANDO_TRAVEL.last_checkpoint.loaded=false", "RANDO_TRAVEL.last_checkpoint.planet='scarstu'",
    "RANDO_HUB.state().done.sargasso_1=1", "RANDO.state.collected['planet:sargasso']=true",
    "RANDO_HUB.state().obj.MIS_SARG_01_FIRST_VISIT.s=2",
])
def test_restart_advice_requires_fresh_matching_opening(change):
    g = interrupted_opening()
    g.frame(325)
    assert g.h.warps == 1
    g.lua.execute("RANDO_TRAVEL.last_checkpoint={name=HARNESS.target,planet='sargasso',loaded=true}")
    g.lua.execute(change)
    g.frame(1500)
    assert g.h.warps == 1 and len(g.h.queued) == 0 and status(g)["deaths"] == "0"
    assert "Restart from Last Checkpoint" not in g.eval("table.concat(AP_BRIDGE.notes, ' ')")


@pytest.mark.parametrize("change", [
    "RANDO_HUB.state().done.sargasso_1=1", "RANDO.state.collected['planet:sargasso']=true",
    "RANDO_HUB.state().obj.MIS_SARG_01_FIRST_VISIT.o='OBJ_SARG_01_BEETLE_RIDE'",
    "RANDO_HUB.state().current='sargasso_2'", "RANDO.state.run=999",
    "RANDO.state.access.sargasso=nil", "HARNESS.hero_pos[1]=160",
    "RANDO_CAMPAIGN_RT.known.MIS_SARG_01_FIRST_VISIT.state=4",
    "RANDO_TRAVEL.last_checkpoint.name='CHK_SARG_01_LEGACY_START_POSTCINE'",
    "HARNESS.hero_pos[1]=150.5", "RANDO_TRAVEL.last_checkpoint.loaded=false",
    "RANDO_TRAVEL.last_checkpoint.frame=-1", "rivet.hero=function() return 0 end",
    "RANDO.loads_seen=RANDO.loads_seen+1", "RANDO_HUB.menu={at=rivet.time()}",
])
def test_no_correction_after_ship_unlock_or_change(change):
    g = interrupted_opening()
    g.frame(205)
    g.lua.execute(change)
    g.frame(750)
    assert not g.h.warps


@pytest.mark.parametrize("change", ["moved", "stale", "no_match", "ambiguous", "ok"])
def test_stuck_local_incident(change):
    g = interrupted_opening(False)
    if change == "no_match":
        g.lua.execute("RANDO_TRAVEL.catalog.planets.sargasso.CHK_SARG_01_LEGACY_START_POSTCINE=nil")
    if change == "ambiguous":
        g.lua.execute("""
            table.insert(RANDO_HUB.dest('sargasso_1').intros, 'CHK_SARG_01_START')
            RANDO_TRAVEL.catalog.planets.sargasso.CHK_SARG_01_START='area'
            RANDO_TRAVEL.catalog.planets.sargasso.CHK_SARG_01_START_POSTCINE='area'
        """)
    ref = "F00D1234"
    report = g.call("ap_stuck", SEED, int(status(g)["run"]), ref)
    assert "OBJ_SARG_01_START_POSTCINE" in report and "position 150." in report
    assert g.call("ap_stuck_info", ref, False) == report
    assert "No matching" in g.call("ap_stuck_info", "FFFFFFFF", True)
    g.frame(550)
    assert not g.h.warps and not checks(g)
    if change == "moved":
        g.h.hero_pos[1] = 175
    if change == "stale":
        g.lua.execute("RANDO.state.run=999")
    result = g.call("ap_stuck_info", ref, True)
    assert result.startswith("Queued") == (change == "ok"), result
    if change == "ok":
        assert "No matching" in g.call("ap_stuck_info", ref, True)
    g.frame(540)
    assert g.h.warps == int(change == "ok") and not checks(g)


def test_transition_and_sargasso_intro_can_report_ready_while_still_in_flight():
    g = setup_ship()
    g.lua.execute("""
        RANDO_TRAVEL.last_checkpoint.name = 'CHK_TRANSITION_TO_SARG'
        RANDO.state.current_planet = 'sargasso'
        RANDO_HUB.state().current = 'sargasso_1'
    """)
    assert "transition" in request(g)
    g.lua.execute("""
        RANDO_TRAVEL.last_checkpoint.name = 'CHK_SARG_01_LEGACY_START'
        RANDO_HUB.state().obj.MIS_SARG_01_FIRST_VISIT = {o='OBJ_SARG_01_START',s=1}
    """)
    assert "story scene" in request(g)
    assert g.h.warps == 0
    g.lua.execute("RANDO_HUB.state().obj.MIS_SARG_01_FIRST_VISIT.s = 2")
    assert "cockpit" in request(g)


def test_warp_after_reload_without_another_checkpoint_event():
    g = setup_ship()
    g.lua.execute("RANDO_TRAVEL.last_checkpoint = nil")
    assert "cockpit" in request(g)
    g.frame(135)
    assert not g.h.boards
    g.lua.execute("HARNESS.hero_pos = {-99.183,24.097,-161.641}")
    g.frame(160)
    assert g.h.activations == 1 and not g.h.boards and not g.h.invalid


def reload_away_visit(at_title=True):
    """Epic loads the city first even when the companion saved an unfinished visit elsewhere."""
    first = setup_ship()
    receive(first, "access:sargasso")
    first.lua.execute("""
        local h = RANDO_HUB.state()
        h.current, h.phase, h.ap_city_away = 'sargasso_1', 'away', true
        h.obj.MIS_SARG_01_FIRST_VISIT = {o='OBJ_SARG_01_START_POSTCINE',s=1}
        RANDO.state.current_planet = 'sargasso'
    """)
    saved = first.call("rando_export_chunk", 1)
    g = Game(RATCHETRA)
    g.call("ap_set_seed", SEED, OPTIONS)
    assert g.run_until(lambda: status(g)["state"] == "restoring")
    g.lua.execute(SCENE + """
        RANDO.state.current_planet, RANDO_TRAVEL.last_checkpoint = nil, nil
        H.prime_one = function() end
        rivet.hero_play_as = function() error('already playing') end
        local name = rivet.name
        rivet.name = function(id) return id == 1 and F.hero_name or name(id) end
        F.hero_name = 'Ratchet'
        local D = RANDO_CAMPAIGN_RT
        D.native_ok = function(kind) return kind == 'query' end
        D.mission_call = function(kind, mission, cb)
            if kind == 'query' and mission == 'MIS_SARG_01_FIRST_VISIT' then F.query = cb end
        end
    """)
    if at_title:
        g.lua.execute("rivet.hero = function() return 0 end")
    assert g.eval(f"rando_import_state((function() {saved} end)())")
    g.lua.execute("rivet.hero = function() return 1 end")
    assert g.eval("RANDO_HUB.state().current") == "sargasso_1"
    g.fire("PlanetChangedEvent", NewPlanetName="NefCity")
    g.frame(5)
    if at_title:
        g.fire("SaveDataAppliedEvent")
    g.frame(300)
    assert g.eval("RANDO_HUB.state().current") == "nefcity_1"
    g.h.hero_name = "Rivet"
    g.h.hero_pos = g.lua.table_from([443, 4.7, 296])
    g.fire("PlanetChangedEvent", OldPlanetName="NefCity", NewPlanetName="Sargasso")
    g.frame(240)
    return g


def test_reload_restores_away_visit_before_accepting_ship_shortcut():
    g = reload_away_visit()
    assert "transition" in request(g)
    assert g.h.query, g.logs[-12:]
    g.lua.execute("HARNESS.query({code=11, after=2})")
    assert g.eval("RANDO_HUB.running().id") == "sargasso_1"
    assert g.eval("RANDO_HUB.state().phase") == "away"
    assert g.eval("RANDO_HUB.state().ap_city_away")
    assert not g.h.warps and not checks(g)
    assert "cockpit" in request(g)


@pytest.mark.parametrize("change", [
    "HARNESS.hero_name='Ratchet'", "RANDO.state.access.sargasso=nil",
    "RANDO_HUB.state().done.sargasso_1=1", "RANDO_HUB.state().obj.MIS_SARG_01_FIRST_VISIT.s=2",
    "RANDO.state.run=RANDO.state.run+1", "HARNESS.after=4",
    "RANDO_HUB.on_arrival('sargasso','sargasso')",
    "RANDO_HUB.state().obj.MIS_NEFCITY_01.o='OBJ_NEFCITY_SHIFT'",
])
def test_reload_rejects_stale_or_wrong_mission_reply(change):
    g = reload_away_visit()
    assert g.h.query
    g.lua.execute(change)
    g.lua.execute("HARNESS.query({code=11,after=HARNESS.after or 2})")
    assert g.eval("RANDO_HUB.state().current") == "nefcity_1"
    assert "transition" in request(g)
    assert not g.h.warps and not checks(g)


def test_city_story_rift_after_restore_is_not_a_profile_load():
    g = reload_away_visit(at_title=False)
    assert not g.h.query
    assert "transition" in request(g)
    assert not g.h.warps and not checks(g)


def test_ship_from_another_visit_after_city_completion():
    g = setup_ship()
    g.lua.execute("""
        RANDO.state.current_planet = 'sargasso'
        local h = RANDO_HUB.state()
        h.current, h.phase, h.done.nefcity_1 = 'sargasso_1', 'away', 2
    """)
    assert "cockpit" in request(g)
    g.lua.execute("""
        RANDO.state.current_planet = 'nefarious_city'
        RANDO_HUB.on_arrival('nefarious_city','sargasso')
        rivet.hero_play_as = function() error('already playing') end
    """)
    g.frame(235)
    g.h.hero_pos[2] = 25.5
    g.frame(120)
    assert g.h.warps == 1 and g.h.boards == g.h.activations == g.h.primes == 0
    assert not g.eval("RANDO_HUB.state().done.sargasso_1")
    assert not checks(g)


def test_story_unlock_during_warp_releases_ship_and_rejects_pending_scan():
    g = setup_ship()
    g.lua.execute("rivet.script_nodes=function() return {} end")
    assert "Jump" in request(g)
    g.frame(130)
    ticket = int(status(g)["ship_scan"])
    g.lua.execute("RANDO_HUB.state().done.nefcity_1 = 2")
    assert g.call("ap_ship_nodes", SEED, int(status(g)["run"]), ticket, [1], [3]) == "stale"
    g.lua.execute("HARNESS.scene(0)")
    g.frame(200)
    assert not status(g)["ship_scan"] and g.h.activations == g.h.boards == g.h.primes == 0
    assert "Jump" in request(g)
    assert g.h.warps == 2 and not checks(g)


def test_story_unlock_disables_cached_early_jump_and_needs_no_script_nodes():
    g = setup_ship()
    assert "Jump" in request(g)
    g.frame(220)
    assert g.h.activations == 1 and not g.h.boards
    g.lua.execute("RANDO_HUB.state().done.nefcity_1 = 2")
    g.h.hero_pos[2] = 25.5
    g.frame(110)
    assert not g.h.boards
    g.lua.execute("rivet.script_node, rivet.script_nodes, rivet.signal = nil, nil, nil")
    assert "Jump" in request(g)
    g.frame(330)
    assert "Jump" in request(g)
    assert g.h.activations == g.h.primes == 1 and g.h.warps == 3
    assert not status(g)["ship_scan"] and not checks(g)


@pytest.mark.parametrize("wrong_zone", [False, True])
def test_pub_exit_only_from_inside_after_meeting(wrong_zone):
    g = setup_ship()
    if wrong_zone:
        g.lua.execute("HARNESS.nodes[9].zone='unrelated'")
    g.lua.execute("""
        RANDO.state.current_planet='scarstu'
        local h=RANDO_HUB.state()
        h.current,h.phase='scarstu_1','away'
        h.obj.MIS_ZURK_01_VISIT_01={o='OBJ_ZURK_03_PUB_ZURKON_CINE',s=1}
        HARNESS.hero_pos={14,513,2.7}
    """)
    g.frame(70)
    assert not g.h.opens
    g.lua.execute("RANDO_HUB.state().obj.MIS_ZURK_01_VISIT_01.o='OBJ_ZURK_03_PUB_POST_MEET_ZURKON_CINE'")
    g.h.hero_pos[3] = 4.2
    g.frame(40)
    assert not g.h.opens
    g.h.hero_pos[3] = 2.7
    g.frame(145)
    assert g.h.opens == int(not wrong_zone) and not g.h.invalid and not checks(g)
    assert not g.eval("RANDO_HUB.state().done.scarstu_1")


def test_xinput_chord_requires_one_controller_release_and_game_focus():
    from ship import ShipShortcut, State

    shortcut = ShipShortcut()
    shortcut.winmm = None
    pads = [State(0, 0x300, 255, 255), State(0, 0x020, 0, 0), State(), State()]

    def read(slot, ptr):
        ctypes.memmove(ptr, ctypes.byref(pads[slot]), ctypes.sizeof(State))
        return 0

    assert ctypes.sizeof(State) == 16
    shortcut.get_state = read
    shortcut.focused = lambda: True
    assert not shortcut.pressed()
    pads[0].buttons |= 0x020
    assert shortcut.pressed()
    assert not shortcut.pressed()
    pads[0].left = 0
    assert not shortcut.pressed()
    shortcut.focused = lambda: False
    pads[0].left = 100
    assert not shortcut.pressed()
    shortcut.focused = lambda: True
    assert not shortcut.pressed()
    pads[0].right = 0
    assert not shortcut.pressed()
    pads[0].right = 100
    assert shortcut.pressed()


def test_dualsense_create_chord_with_no_xinput():
    from ship import ShipShortcut

    class Joysticks:
        masks = [0x1F0, 0xF0, 0x100]

        def joyGetNumDevs(self):
            return len(self.masks)

        def joyGetDevCapsW(self, slot, caps, size):
            caps._obj.vendor = 0x054C if slot else 0
            caps._obj.product = 0x0CE6
            return 0

        def joyGetPosEx(self, slot, state):
            state._obj.buttons = self.masks[slot]
            return 0

    shortcut = ShipShortcut()
    shortcut.get_state = None
    shortcut.winmm = Joysticks()
    shortcut.focused = lambda: True
    assert shortcut.available and not shortcut.pressed()  # no cross-pad chord
    shortcut.winmm.masks[1] = 0x1F0
    assert shortcut.pressed() and not shortcut.pressed()
    shortcut.winmm.masks[1] = 0xF0
    assert not shortcut.pressed()
    shortcut.focused = lambda: False
    shortcut.winmm.masks[1] = 0x1F0
    assert not shortcut.pressed()
