"""Replay independent objectives and exact side mission completions with the real campaign scripts."""

import runpy

import pytest

from test_lua_bridge import Game, ROOT, RATCHETRA, OPTIONS, SEED, checks, objective, started, status

pytestmark = pytest.mark.skipif(RATCHETRA is None, reason="set RATCHETRA_DIR")
DATA = runpy.run_path(str(ROOT / "worlds" / "rac_rift_apart" / "data.py"))
STEPS = DATA["STORY_STEPS"]
SIDES = DATA["SIDE_MISSIONS"]
SPLIT = dict(OPTIONS, independent_checks=True)


@pytest.mark.parametrize("mission", STEPS)
def test_objective_and_visit_are_distinct(mission):
    g = started(Game(RATCHETRA), SPLIT)
    key, name = STEPS[mission]["key"], STEPS[mission]["objective"]
    later = key.replace("planet:", "story2:")
    objective(g, "MIS_WRONG", name, 1)
    objective(g, mission, name, 2)
    objective(g, mission, "OBJ_OTHER", 1)
    assert not checks(g)
    objective(g, mission, name, 1)
    objective(g, mission, name, 2)
    g.fire("MissionObjectiveCompleteEvent", MissionName=mission, ObjectiveName=name, IsSkipping=True)
    objective(g, mission, "OBJ_NEXT", 1)
    assert not checks(g)
    objective(g, mission, name, 1)
    objective(g, mission, name, 2)
    objective(g, "MIS_WRONG", "OBJ_NEXT", 1)
    assert not checks(g)
    objective(g, mission, "OBJ_NEXT", 1)
    assert checks(g) == [key]
    g.fire("MissionCompleteEvent", MissionName=mission)
    assert set(checks(g)) == {key, later}

    g = started(Game(RATCHETRA), SPLIT)
    g.fire("MissionCompleteEvent", MissionName=mission)
    assert checks(g) == [later]
    for _ in range(2):
        g.fire("MissionObjectiveCompleteEvent", MissionName=mission, ObjectiveName=name, IsSkipping=False)
    assert set(checks(g)) == {key, later}


@pytest.mark.parametrize("arena", [True, False])
def test_side_missions_have_no_visit_fallback(arena):
    g = started(Game(RATCHETRA), dict(SPLIT, arena_checks=arena))
    assert len(SIDES) == 6
    g.eval("RANDO_HUB.state()").started = True
    for visit in DATA["SEGMENTS"]:
        for mission in visit["missions"]:
            g.fire("MissionCompleteEvent", MissionName=mission)
    assert not set(checks(g)).intersection(SIDES.values())
    for mission, key in SIDES.items():
        before = set(checks(g))
        g.fire("MissionCompleteEvent", MissionName=mission + "_EXTRA")
        g.fire("MissionStateChangedEvent", MissionName=mission, MissionState=3)
        assert set(checks(g)) == before
        g.fire("MissionStateChangedEvent", MissionName=mission, MissionState=4)
        g.fire("MissionCompleteEvent", MissionName=mission)
        assert set(checks(g)) == before | {key}


def test_pending_objective_can_finish_after_restore_and_audit_is_read_only():
    g = started(Game(RATCHETRA), SPLIT)
    m = "MIS_NEFCITY_01"
    for state in (1, 2):
        objective(g, m, "OBJ_NEFCITY_BAZAAR", state)
    exported = g.eval("rando_export_chunk(1)")
    g = Game(RATCHETRA)
    g.call("ap_set_seed", SEED, SPLIT)
    assert g.run_until(lambda: status(g)["state"] == "restoring")
    assert g.eval(f"rando_import_state((function() {exported} end)())")
    objective(g, m, "OBJ_NEFCITY_BAZAAR_COMPLETE", 1)
    g.fire("MissionCompleteEvent", MissionName="MIS_SARG_GEMQUEST")
    g.lua.execute("""
        RANDO_CAMPAIGN_RT.native_ok=function(op) return op=='query' end
        RANDO_CAMPAIGN_RT.refresh=function(names, cb)
            HARNESS.queried=#names
            local answers={}
            for _,m in ipairs(names) do answers[m]={code=11,after=4} end
            cb(answers)
        end
    """)
    report = g.call("ap_story", SEED, int(status(g)["run"]), True)
    assert g.h.queried == 21 and len(report) < 4095
    assert "OBJ_NEFCITY_BAZAAR=complete" in report and "MIS_SARG_GEMQUEST=4" in report
    assert set(report.split("|")[2].split(",")) == set(checks(g)) == {"planet:nefarious_city", "side:sargasso_trudi"}
