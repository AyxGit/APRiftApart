"""Simulate the observed Epic ship and pub action graphs. Handles are local to a loaded scene."""

import ctypes

import pytest

from test_lua_bridge import Game, RATCHETRA, SEED, checks, receive, started, status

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
    link(n(8,'SetActorAction',{actors(nil,106),actors('Value',106)}),mover)
    link(n(9,'SetActorAction',{actors(nil,106),actors('Value',107)}),mover)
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
    g.frame(35)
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


def test_ship_command_waits_for_pad_and_only_boards_once():
    g = setup_ship()
    g.lua.execute("RANDO_TRAVEL.last_checkpoint.name='CHK_NEFCITY_START'")
    assert "Wrong" in g.call("ap_ship", "different-seed", 1)
    assert "Wrong" in g.call("ap_ship", SEED, 999)
    assert "cockpit" in request(g)
    assert "Already" in request(g)
    g.frame(125)
    assert g.h.warps == 1 and g.h.boards == 0
    g.lua.execute("RANDO_TRAVEL.last_checkpoint.name='CHK_NEFCITY_SHIP'")
    g.frame(350)
    assert g.h.boards == 1 and g.h.primes == 1
    assert not g.h.invalid and not checks(g)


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
    assert g.h.boards == 1 and g.h.activations == g.h.primes == 0
    assert not g.eval("RANDO_HUB.state().done.sargasso_1")
    assert not checks(g)


def test_pub_exit_only_from_inside_after_meeting():
    g = setup_ship()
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
    assert g.h.opens == 1 and not g.h.invalid and not checks(g)
    assert not g.eval("RANDO_HUB.state().done.scarstu_1")


def test_xinput_chord_requires_one_controller_release_and_game_focus():
    from ship import ShipShortcut, State

    shortcut = ShipShortcut()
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
