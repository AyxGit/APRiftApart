"""Compare all story openings with the running game's checkpoint catalog. Read only.

Coordinates are rounded Epic 3.630.1.0 level records, in game units. The live
catalog supplies names and areas. It cannot tell us whether a door opens.
Run from the checkout with a seed loaded: python tools/audit_arrivals.py
"""

from math import dist
from pathlib import Path
import runpy
import sys
from typing import NamedTuple

WORLD = Path(__file__).resolve().parents[1] / "worlds" / "rac_rift_apart"
SEGMENTS = {v["id"]: v for v in runpy.run_path(str(WORLD / "data.py"))["SEGMENTS"]}
Position = tuple[float, float, float]


class Route(NamedTuple):
    objective: str
    opening: str
    start: Position
    alternate: str | None = None
    pad: Position | None = None


# Deliberately outside the shipped bridge. These are test cases, not warp permissions.
ROUTES = {
    "corson_intro": Route("OBJ_INTRO_PARADE_START",
        "CHK_MALINON_INTRO_PARADE_START", (261.2, 66.9, -457.8)),
    "nefcity_1": Route("OBJ_NEFCITY_START",
        "CHK_NEFCITY_START", (-3.3, -13, -190.2),
        "CHK_NEFCITY_SHIP", (-99.2, 24.2, -161.6)),
    "sargasso_1": Route("OBJ_SARG_01_START_POSTCINE",
        "CHK_SARG_01_LEGACY_START_POSTCINE", (443.1, 4.8, 295.8),
        "CHK_SARG_GELFACTORY_LANDINGPAD", (150, 9.3, -329.7)),
    "scarstu_1": Route("OBJ_ZURK_01_LAND_RATCHET_VISIT_1",
        "CHK_ZURK_00_DEFAULT", (-1.5, 7.1, 43.6),
        "CHK_ZURK_LANDING_SHIP", (1, 7, 42)),
    "savali_1": Route("OBJ_SAV_01_START",
        "CHK_SAV_01_START", (-497.4, 354.5, 178.5),
        "CHK_SAV_01_LANDING", (-507, 356, 173.4)),
    "blizar_1": Route("OBJ_BLIZAR_START_POSTINTRO",
        "CHK_BLIZAR_B_LANDINGPAD_DESTROYED_POSTINTRO", (30.2, 32.1, 74.3),
        "CHK_BLIZAR_A_LANDINGPAD", (29.2, 32.1, 72.5)),
    "torren_1": Route("OBJ_MOL_START",
        "CHK_MOL_START", (-164.4, 108.1, 200.1),
        "CHK_MOL_START", (-164.4, 108.1, 200.1)),
    "cordelion_1": Route("OBJ_CORD_LANDED",
        "CHK_CORD_A_LANDED", (-201.8, 190.5, 25.1),
        "CHK_CORD_A_START", (-201.8, 190.5, 25.1)),
    "scarstu_2": Route("OBJ_ZURK_V2B_GO_TO_ZURKONS",
        "CHK_ZURK_VISIT_02B_CP01_LAND", (-1.5, 7.1, 43.5),
        "CHK_ZURK_LANDING_SHIP", (1, 7, 42)),
    "ardolis_1": Route("OBJ_ARD_START",
        "CHK_ARD_START_CINE_COMPLETE", (9, 1.4, 10.8),
        "CHK_ARD_START", (20.5, 2.3, 26.4)),
    "sargasso_2": Route("OBJ_SARG_02_MININGPLATFORM_LANDINGPAD_POSTCINE",
        "CHK_SARG_02_MININGPLATFORM_LANDINGPAD_POSTCINE", (371.7, 9.8, -127.6),
        "CHK_SARG_GELFACTORY_LANDINGPAD", (150, 9.3, -329.7)),
    "savali_2": Route("OBJ_SAVALI_02_START",
        "CHK_SAVALI_02_START", (393, 353.2, 215),
        "CHK_SAV_01_LANDING", (-507, 356, 173.4)),
    "viceron_1": Route("OBJ_ZORDOOM_START_POSTCINE",
        "CHK_ZORDOOM_START", (-136, 1.8, 797.9),
        "CHK_ZORDOOM_POSTMISSION_LANDINGPAD", (-96, 38.9, -260.4)),
    "finale": Route("OBJ_FINALE_RAT_START",
        "CHK_MEGA_FINALE_START", (1225.4, 92.2, 3172.8)),
}


def audit(bridge, to_lua) -> bool:
    if ROUTES.keys() != SEGMENTS.keys():
        raise ValueError("The arrival cases no longer cover exactly the campaign visits.")
    rows = [[visit, SEGMENTS[visit]["planet"], SEGMENTS[visit]["missions"][0],
             r.opening, r.alternate or r.opening] for visit, r in ROUTES.items()]
    answer = bridge.lua("local rows=" + to_lua(rows) + """
        local T, H = RANDO_TRAVEL, RANDO_HUB
        if not (T and T.catalog and T.catalog.done and H and H.plan()) then return "wait" end
        local results = {}
        for _,row in ipairs(rows) do
            local visit, pid, mission, a, b = table.unpack(row)
            local d = H.dest(visit)
            local c = T.catalog.planets[pid] or {}
            local ok = d and d.planet == pid and d.missions[1] == mission
            results[#results+1] = table.concat({visit, ok and "ok" or "visit mismatch",
                tostring(c[a] or "missing"), tostring(c[b] or "missing")}, "|")
        end
        return table.concat(results, "\\n")
    """)
    if answer == "wait":
        raise RuntimeError("Load a campaign and wait for its checkpoint catalog to finish.")
    seen = set()
    valid = True
    for line in answer.splitlines():
        visit, state, first, second = line.split("|")
        r = ROUTES[visit]
        seen.add(visit)
        if state != "ok" or "missing" in (first, second):
            valid = False
        if r.pad is None:
            note = "scripted sequence"
        elif first != second:
            note = f"different areas ({first} / {second})"
        else:
            note = f"{dist(r.start, r.pad):.1f} units in {first}"
        print(f"{visit:<15} {state:<14} {note}")
    return valid and seen == ROUTES.keys()


if __name__ == "__main__":
    sys.path.insert(0, str(WORLD))
    from bridge import BridgeError, LuaError, RivetBridge, to_lua

    try:
        if not audit(RivetBridge(), to_lua):
            raise SystemExit("At least one visit or checkpoint could not be verified.")
    except (BridgeError, LuaError, RuntimeError) as error:
        raise SystemExit(str(error))
