"""Build the APWorld's game data from a RatchetRA checkout.

RatchetRA (https://github.com/ultramegaray0-lgtm/RatchetRA) keeps its game database and campaign model in Lua.
This script reads them and writes ``worlds/rac_rift_apart/data.py``, which the APWorld imports.

    python tools/build_data.py path/to/RatchetRA

Archipelago ids are kept in ``tools/ids.json``. A key that already has an id keeps it, and new keys get the next
free id, so regenerating after a RatchetRA update never renumbers an existing item or location.
"""

from __future__ import annotations

import argparse
import json
import pprint
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_table import read_assignment  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "worlds" / "rac_rift_apart" / "data.py"
IDS = ROOT / "tools" / "ids.json"

ITEM_ID_BASE = 0x52410000      # "RA" in the high bytes
LOCATION_ID_BASE = 0x52410000

PLANET_NAMES = {
    "corson_v": "Corson V",
    "nefarious_city": "Nefarious City",
    "sargasso": "Sargasso",
    "scarstu": "Scarstu Debris Field",
    "savali": "Savali",
    "blizar_prime": "Blizar Prime",
    "torren_iv": "Torren IV",
    "cordelion": "Cordelion",
    "ardolis": "Ardolis",
    "viceron": "Viceron",
}

SIDE_NAMES = {
    "side:ardolis_mapomatic": "Ardolis: Map-O-Matic Side Activity",
    "side:blizar_chef": "Blizar Prime: The Chef's Side Activity",
    "side:sargasso_trudi": "Sargasso: Trudi Activity",
    "side:zurkies_bronze": "Zurkie's Battleplex: Bronze Cup",
    "side:zurkies_silver": "Zurkie's Battleplex: Silver Cup",
    "side:zurkies_gold": "Zurkie's Battleplex: Gold Cup",
}

GADGET_NAMES = {
    "box_breaker": "Box Breaker",
    "glitch": "Glitch",
    "omniglove": "Omniglove",
    "hoverboots": "Hoverboots",
    "map_o_matic": "Map-O-Matic",
}

# Filler the client turns into the game's own currency pickups. The key format is RatchetRA's ("filler:<kind>:<n>").
FILLER = [
    ("filler:bolts:1000", "1000 Bolts"),
    ("filler:bolts:2500", "2500 Bolts"),
    ("filler:bolts:5000", "5000 Bolts"),
    ("filler:bolts:10000", "10000 Bolts"),
    ("filler:raritanium:50", "50 Raritanium"),
    ("filler:raritanium:150", "150 Raritanium"),
    ("filler:raritanium:300", "300 Raritanium"),
    # weapon XP, RatchetRA's own reward kind ("filler:xp:<amount>", given by its Omega module to a weapon you hold)
    ("filler:xp:2000", "2000 Weapon XP"),
    ("filler:xp:5000", "5000 Weapon XP"),
    ("filler:xp:10000", "10000 Weapon XP"),
]

# Level-up locations, Archipelago's own (RatchetRA has none). The game reports them with WeaponLevelUpEvent
# (WeaponName, NewLevel) and HeroLevelUpBeginEvent (Level), both counted from 0: the bridge adds 1 to match the
# game's screens and these locations; see A.shown_level in lua/20_ap_bridge.lua.
WEAPON_MAX_LEVEL = 5            # without Omega; Omega weapons go on to 10, which are not locations
HERO_MAX_LEVEL = 20             # the game's normal-mode cap (HeroLevelConfig.NormalModeLevelCap) is not known yet


def title_part(name: str) -> str:
    """'Carbonox Advanced helmet' -> 'Carbonox Advanced Helmet'."""
    words = name.split(" ")
    words[-1] = words[-1][:1].upper() + words[-1][1:]
    return " ".join(words)


def lua_file(repo: Path, name: str) -> str:
    path = repo / "SOURCE" / "Lua" / name
    if not path.is_file():
        raise SystemExit(f"{path} not found: pass the root of a RatchetRA checkout")
    return path.read_text(encoding="utf-8")


def kit_version(text: str) -> str:
    match = re.search(r'RANDO_FILES\["[^"]+"\]\s*=\s*"([^"]+)"', text)
    return match.group(1) if match else "unknown"


def build(repo: Path) -> dict:
    data_text = lua_file(repo, "01_rando_data.lua")
    gen_text = lua_file(repo, "02_rando_generator.lua")
    camp_text = lua_file(repo, "03_rando_campaign.lua")
    runtime_text = lua_file(repo, "10_rando_runtime.lua")

    db = read_assignment(data_text, "RANDO_DATA")
    segments_raw = read_assignment(camp_text, "C.SEGMENTS")
    location_segment = read_assignment(camp_text, "C.LOCATION_SEGMENT")
    hub_start = read_assignment(camp_text, "C.HUB_START")
    hub_story = re.search(r'^C\.HUB_STORY\s*=\s*"([^"]+)"', camp_text, re.M).group(1)
    always_start = read_assignment(gen_text, "G.ALWAYS_START")
    release = re.search(r'^R\.RELEASE\s*=\s*"([^"]+)"', runtime_text, re.M).group(1)

    planets = {p["id"]: p for p in db["planets"]}
    items_db = db["items"]

    # ---------------------------------------------------------------- campaign segments (visits)
    segments = []
    for seg in segments_raw:
        segments.append({
            "id": seg["id"],
            "planet": seg["planet"],
            "visit": seg.get("visit", 1),
            "hero": seg.get("hero"),
            "kind": seg.get("kind", "visit"),
            "title": seg.get("title", seg["id"]),
            "requires": list(seg.get("requires") or []),
            "after": list(seg.get("after") or []),
            "grants": list(seg.get("grants") or []),
            "missions": list(seg.get("missions") or []),
        })
    first_visit = {}
    for seg in segments:
        if seg["planet"] not in first_visit or seg["visit"] < first_visit[seg["planet"]]["visit"]:
            first_visit[seg["planet"]] = seg

    # ---------------------------------------------------------------- locations
    locations = {}
    bolt_counter: dict[str, int] = {}
    for key in sorted(db["locations"], key=lambda k: (k.split(":")[0], k.split(":")[1].zfill(4))):
        loc = db["locations"][key]
        kind = loc["kind"]
        planet = loc.get("planet")
        if kind == "goldbolt":
            bolt_counter[planet] = bolt_counter.get(planet, 0) + 1
            name = f"{PLANET_NAMES[planet]}: Gold Bolt {bolt_counter[planet]}"
        elif kind == "planet":
            name = f"{PLANET_NAMES[planet]}: First Story Mission"
        elif kind == "story":
            name = f"{PLANET_NAMES[planet]}: Second Story Mission"
        elif kind == "side":
            name = SIDE_NAMES[key]
        elif kind == "armor_source":
            name = "Armor Pod: " + title_part(items_db[loc["armor"]]["name"])
        elif kind == "collectible":
            what = loc["collectible"]
            label = {"spybot": "Spybot", "lorb": "Lorb", "craiggerbear": "CraiggerBear"}[what]
            name = f"{label} #{loc['count']}"
            if planet:
                name = f"{PLANET_NAMES[planet]}: {name}"
        else:
            raise SystemExit(f"unknown location kind {kind!r} at {key}")

        segment = location_segment.get(key)
        if segment is None and planet in first_visit:
            segment = first_visit[planet]["id"]

        locations[key] = {
            "name": name,
            "kind": kind,
            "planet": planet,
            "segment": segment,
            "requires": list(loc.get("requires") or []),
            # RatchetRA's own logic: only these may hold an item the seed needs
            "progression": bool(loc.get("progression")),
            "filler_only": loc.get("holds") == "filler",
            "experimental": bool(loc.get("experimental")),
            "collectible": loc.get("collectible"),
        }

    # ---------------------------------------------------------------- level-ups (Archipelago only)
    level_weapons = sorted(key for key, it in items_db.items()
                           if it["category"] == "weapon" and it.get("acquisition") in ("pool", "reward", "arsenal_restored"))
    for key in level_weapons:
        weapon_name = re.sub(r"\s*\(restored\)$", "", items_db[key]["name"])
        for level in range(2, WEAPON_MAX_LEVEL + 1):
            locations[f"weaponlevel:{key.split(':', 1)[1]}:{level}"] = {
                "name": f"{weapon_name}: Level {level}", "kind": "weapon_level", "planet": None, "segment": None,
                "requires": [key], "progression": False, "filler_only": False, "experimental": True,
                "collectible": None, "weapon": key, "level": level,
            }
    for level in range(2, HERO_MAX_LEVEL + 1):
        locations[f"herolevel:{level}"] = {
            "name": f"Hero Level {level}", "kind": "hero_level", "planet": None, "segment": None, "requires": [],
            "progression": False, "filler_only": True, "experimental": True, "collectible": None, "level": level,
        }

    # ---------------------------------------------------------------- items
    items = {}

    def add(key: str, name: str, category: str, **extra) -> None:
        items[key] = {"name": name, "category": category, **extra}

    for pid in sorted(planets, key=lambda p: planets[p]["story_index"]):
        add(f"access:{pid}", f"Coordinates: {PLANET_NAMES[pid]}", "coordinates", planet=pid)
    for key in sorted(items_db):
        it = items_db[key]
        cat = it["category"]
        if cat == "weapon" and it.get("acquisition") in ("pool", "reward", "arsenal_restored"):
            add(key, it["name"], "weapon", acquisition=it["acquisition"])
        elif cat == "omega":
            add(key, it["name"], "omega", weapon=it["weapon"])
        elif cat == "gadget" and key in GADGET_NAMES:
            add(key, GADGET_NAMES[key], "gadget")
        elif cat == "armor" and it.get("randomizable") and not it.get("owned_from_start"):
            add(key, title_part(it["name"]), "armor", set=it["set"], findable=it.get("findable"))
    for key, name in FILLER:
        kind = key.split(":")[1]
        add(key, name, "filler", currency=kind, amount=int(key.split(":")[2]))
    # Progressive weapons (Archipelago only, option progressive_weapons): the first copy gives the weapon, each further
    # copy raises its level cap; the last one also gives its Omega upgrade when Omega weapons are on.
    omega_of = {it["weapon"]: key for key, it in items_db.items() if it["category"] == "omega"}
    for key in level_weapons:
        weapon_name = re.sub(r"\s*\(restored\)$", "", items_db[key]["name"])
        add(f"progressive:{key.split(':', 1)[1]}", f"Progressive {weapon_name}", "progressive_weapon", weapon=key,
            acquisition=items_db[key]["acquisition"], omega=omega_of.get(key))

    # every requirement must be something the world can model
    item_keys = set(items) | {f"ability:{a}" for a in ("phantom_dash", "hurlshot", "speetle", "dragon_mount",
                                                        "wallrun", "magboots")}
    for key, loc in locations.items():
        for req in loc["requires"]:
            if req not in item_keys:
                raise SystemExit(f"{key} requires {req!r}, which this build does not know")

    names = [v["name"] for v in items.values()] + [v["name"] for v in locations.values()]
    dupes = {n for n in names if names.count(n) > 1}
    if dupes:
        raise SystemExit(f"duplicate names: {sorted(dupes)}")

    return {
        "ratchetra_release": release,
        "ratchetra_kit": kit_version(runtime_text),
        "ratchetra_data": db.get("version"),
        "planet_names": {pid: PLANET_NAMES[pid] for pid in sorted(planets, key=lambda p: planets[p]["story_index"])},
        "story_index": {pid: planets[pid]["story_index"] for pid in planets},
        "segments": segments,
        "hub_start": list(hub_start),
        "hub_story": hub_story,
        "start_kit": list(db["start_kit"]),
        "always_start": list(always_start),
        "locations": locations,
        "items": items,
    }


def assign_ids(data: dict) -> None:
    ids = json.loads(IDS.read_text(encoding="utf-8")) if IDS.is_file() else {"items": {}, "locations": {}}
    for table, base in (("items", ITEM_ID_BASE), ("locations", LOCATION_ID_BASE)):
        known = ids[table]
        next_id = max(known.values(), default=base - 1) + 1
        for key in data[table]:
            if key not in known:
                known[key] = next_id
                next_id += 1
            data[table][key]["id"] = known[key]
    IDS.write_text(json.dumps(ids, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write(data: dict) -> None:
    header = (
        '"""Game data for Ratchet & Clank: Rift Apart, generated from RatchetRA by tools/build_data.py.\n\n'
        f'RatchetRA {data["ratchetra_release"]} (kit {data["ratchetra_kit"]}, data {data["ratchetra_data"]}).\n'
        'Do not edit by hand: change tools/build_data.py and run it again.\n"""\n\n'
    )
    body = []
    for key, value in data.items():
        body.append(f"{key.upper()} = {pprint.pformat(value, width=118, sort_dicts=False)}\n")
    OUT.write_text(header + "\n".join(body), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ratchetra", type=Path, help="root of a RatchetRA checkout")
    args = parser.parse_args()
    data = build(args.ratchetra)
    assign_ids(data)
    write(data)
    print(f"wrote {OUT.relative_to(ROOT)}: {len(data['items'])} items, {len(data['locations'])} locations, "
          f"{len(data['segments'])} visits (RatchetRA {data['ratchetra_release']})")


if __name__ == "__main__":
    main()
