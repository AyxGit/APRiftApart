"""Replay the Epic cockpit data observed after the first Scarstu story mission."""

import pytest

from test_lua_bridge import Game, RATCHETRA, checks, receive, started, status

pytestmark = pytest.mark.skipif(RATCHETRA is None, reason="set RATCHETRA_DIR")

# Only ShowInMenu is writable. Simulate the story layer separately so a coordinate
# can restore the original flag without making a mission available.
COCKPIT = r"""
local F, s = HARNESS, RANDO.state
local base, mail, pack = 0x140000000, 0x10100000, string.pack
local sys = base+0x51384b0
local data, writable = {}, {}
F.flags, F.reads, F.writes = {}, 0, 0
F.story = {[2]=true,[4]=true,[5]=true,[6]=true,[9]=true}
F.order = {8,4,7,3,9,6,2,5,10,1}
local ids={0xcf087384,0xd9ead93d,0x20a8471b,0xf1f7a43f,0xc4a4a329,
           0x4be1c420,0xa569e5ec,0x5c396d56,0xf1b58a60,0xa585b244}
F.current, F.count, F.rows = 6,10,0x20100000
data[mail+0x30] = pack("<I8",base)
data[base+0x60847b] = "\x80\x78\x78\x00"
data[base+0x2f08360+8*17] = pack("<I8",base+0x6092d0)
data[sys] = pack("<I8",base+0x2fa2fb8)
function F.build(rows)
    F.rows = rows
    writable = {}
    for i,level in ipairs(F.order) do
        local p = rows+(i-1)*432
        data[p] = pack("<I4I4",ids[i],level)
        writable[p+120] = level
        F.flags[level] = level==1 and 0 or 1
    end
end
F.build(F.rows)
F.data, F.base = data, base
AP_BRIDGE.shop_channel = function() return mail end
rivet.read = function(text,n)
    local p = tonumber(text,16)
    F.reads = F.reads+1
    local v = data[p]
    if p==sys+40 then
        v=pack("<I8I4",F.rows,F.count)
        if F.moving then F.rows=F.rows+0x10000 end
    elseif p==sys+144 then v=pack("<I4",F.current)
    elseif writable[p] then v=string.char(F.flags[writable[p]]) end
    assert(v and #v==n,"unexpected read")
    return (v:gsub(".",function(c) return string.format("%02X ",c:byte()) end))
end
rivet.write = function(text,hex)
    local level=assert(writable[tonumber(text,16)],"not a visibility flag")
    assert(hex=="00" or hex=="01")
    F.writes = F.writes+1
    if F.fail==F.writes then return false end
    F.flags[level]=tonumber(hex)
    return 1
end
s.current_planet = "nefarious_city"
local h=RANDO_HUB.state()
h.started,h.current,h.phase=true,"nefcity_1","hub"
h.obj.MIS_SAV_01={s=1,o="OBJ_SAV_01_GO_TO_SAV"}
h.obj.MIS_BLIZAR={s=1,o="OBJ_BLIZAR_GO_TO_BLIZAR"}
"""


def cockpit():
    g = started(Game(RATCHETRA))
    receive(g, "access:corson_v", "access:nefarious_city", "access:scarstu", "access:ardolis")
    g.frame(10)
    assert g.eval("RANDO_HUB.enabled()")
    g.lua.execute(COCKPIT)
    return g


def visible(g):
    return [i for i in range(1, 11) if g.h.flags[i] and g.h.story[i]]


def test_scarstu_story_offers_only_owned_destinations_then_coordinates_restore_one():
    g = cockpit()
    assert visible(g) == [2, 4, 5, 6, 9]
    g.frame(10)
    assert visible(g) == [2, 4, 9]
    assert g.h.flags[1] == 0 and g.h.writes == 6
    reads = g.h.reads
    g.frame(90)
    assert g.h.reads == reads
    assert "cockpit filter: hidden" in g.call("ap_report")
    receive(g, "access:savali")
    g.frame(10)
    assert visible(g) == [2, 4, 5, 9] and g.h.writes == 7
    assert g.eval("RANDO_HUB.state().obj.MIS_SAV_01.o") == "OBJ_SAV_01_GO_TO_SAV"
    assert g.eval("RANDO_HUB.state().obj.MIS_BLIZAR.s") == 1
    receive(g, "access:sargasso")
    g.frame(10)
    assert g.h.flags[3] == 1 and 3 not in visible(g)
    g.h.story[3] = True
    assert 3 in visible(g)
    g.lua.execute("RANDO.state.access.sargasso=nil")
    g.frame(10)
    assert 3 not in visible(g) and not checks(g) and status(g)["received"] == "6"


def test_protects_live_planet_during_scripted_rift_and_preserves_native_hidden_rows():
    g = cockpit()
    g.h.flags[6] = 0
    g.frame(10)
    g.h.current = 7  # Savali during the Juggernaut fight
    g.lua.execute("RANDO.state.current_planet='savali'")
    g.frame(10)
    assert 5 in visible(g)
    g.h.current = 6
    g.lua.execute("RANDO.state.current_planet='nefarious_city'")
    g.frame(10)
    assert 5 not in visible(g)
    receive(g, "access:blizar_prime")
    g.frame(10)
    assert g.h.flags[6] == 0
    g.lua.execute("RANDO.restored=false")
    g.frame(10)
    assert visible(g) == [2, 4, 5, 9] and g.h.flags[1] == 0


@pytest.mark.parametrize("change", [
    "F.data[F.base+0x60847b]='fake'", "F.data[F.base+0x51384b0]=string.rep('x',8)",
    "F.data[F.base+0x2f08360+8*17]=string.rep('x',8)", "F.count=9", "F.current=10",
    "F.data[F.rows+9*432]=F.data[F.rows]", "F.flags[1]=2", "F.data[F.rows+9*432]=nil",
    "F.moving=true", "RANDO.loading=true", "RANDO.restored=false",
    "rivet.scene_ready=function() return false end", "RANDO_HUB.enabled=function() return false end",
    "AP_BRIDGE.shop_channel=function() return nil end", "RANDO_SEED.ap=nil",
])
def test_unverified_cockpit_or_inactive_game_never_writes(change):
    g = cockpit()
    g.lua.execute("local F=HARNESS; " + change)
    g.lua.globals().AP_BRIDGE.refresh_planet_menu()
    assert g.h.writes == 0


def test_failed_batch_rolls_back_and_new_table_does_not_inherit_ownership():
    g = cockpit()
    g.h.fail = 4
    g.frame(10)
    assert g.h.writes > 4 and sum(g.h.flags.values()) == 9
    assert "skipped" in g.eval("AP_BRIDGE.menu_status")
    g.frame(300)
    assert visible(g) == [2, 4, 9]
    g.lua.execute("HARNESS.build(0x31100000); HARNESS.flags[5]=0; RANDO.loads_seen=42")
    receive(g, "access:savali")
    g.frame(10)
    assert visible(g) == [2, 4, 9] and g.h.flags[5] == 0


def test_script_cleanup_releases_only_flags_changed_by_the_filter():
    g = cockpit()
    g.h.flags[6] = 0
    g.frame(10)
    assert visible(g) == [2, 4, 9]
    g.lua.execute("AP_BRIDGE.refresh_planet_menu=nil; collectgarbage('collect')")
    assert visible(g) == [2, 4, 5, 9] and g.h.flags[1] == 0
