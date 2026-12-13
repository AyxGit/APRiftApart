"""Exercise the ship recovery decision for every campaign visit, without changing a live save."""

import runpy

import pytest

from test_lua_bridge import ROOT, RATCHETRA, checks, status
from test_travel import setup_ship

pytestmark = pytest.mark.skipif(RATCHETRA is None, reason="set RATCHETRA_DIR")
AUDIT = runpy.run_path(str(ROOT / "tools" / "audit_arrivals.py"))
ROUTES, SEGMENTS = AUDIT["ROUTES"], AUDIT["SEGMENTS"]


def test_arrival_matrix_covers_the_actual_campaign():
    assert ROUTES.keys() == SEGMENTS.keys()
    assert len(ROUTES) == 14
    assert sum(len(v["missions"]) for v in SEGMENTS.values()) == 15


@pytest.mark.parametrize("visit", ROUTES)
@pytest.mark.parametrize("landing", ["opening", "alternate", "completed"])
def test_visit_arrival_does_not_rewind_other_missions(visit, landing):
    route, segment = ROUTES[visit], SEGMENTS[visit]
    alternate = landing != "opening" and bool(route.alternate)
    cp = route.alternate if alternate else route.opening
    pos = route.pad if alternate else route.start
    g = setup_ship()
    pid = segment["planet"]
    g.h.visit, g.h.planet, g.h.checkpoint = visit, pid, cp
    g.h.opening, g.h.objective = route.opening, route.objective
    g.h.done = landing == "completed"
    g.h.hero_pos = g.lua.table_from(pos)
    g.lua.execute("""
        local H,T,F = RANDO_HUB,RANDO_TRAVEL,HARNESS
        local d,h = H.dest(F.visit),H.state()
        assert(d and d.planet==F.planet)
        local mission = d.missions[1]
        RANDO.state.access[d.planet]=true
        h.done[d.id]=F.done and 1 or nil
        h.obj[mission]={o=F.objective,s=1}
        RANDO_CAMPAIGN_RT.known[mission]={state=2}
        T.hash_names[2498464355]='CHK_SARG_01_LEGACY_START'
        local entries={[F.checkpoint]='area',[F.opening]='area'}
        for _,name in ipairs(H.intros_of(d)) do entries[name]='area' end
        local intro=H.opening_cp(d)
        if intro then entries[intro]='area' end
        T.catalog={done=true,planets={[F.planet]=entries}}
        -- Isolate arrival from the mission activation ladder. The campaign
        -- visit and objective have already been selected for this replay.
        H.playable_on=function() return d end
        H.launch_dest=function() end
        H.prime_one=function() end
        rivet.warp=function(cp) F.target=cp; F.warps=F.warps+1; return true end
    """)
    if route.alternate:
        g.fire("PlanetMenuAcceptEvent", DestinationCheckpointName=cp)
        assert g.eval("RANDO_HUB.menu.planet") == pid
    g.lua.execute("""
        local F = HARNESS
        RANDO.state.current_planet=F.planet
        RANDO_TRAVEL.last_checkpoint={name=F.checkpoint,planet=F.planet,frame=RANDO_TRAVEL.frame,loaded=true}
        RANDO_HUB.on_arrival(F.planet, F.planet=='nefarious_city' and 'scarstu' or 'nefarious_city')
    """)
    g.frame(960)
    # Only the first Sargasso pad mismatch has a verified resume checkpoint.
    expected = visit == "sargasso_1" and landing == "alternate"
    assert g.h.warps == int(expected), g.logs[-10:]
    if expected:
        assert g.h.target == route.opening
    assert not g.h.queued[1]
    assert not checks(g) and status(g)["deaths"] == "0"
