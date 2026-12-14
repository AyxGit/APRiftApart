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
    ("filler:raritanium:5", "5 Raritanium"),
    ("filler:raritanium:10", "10 Raritanium"),
    ("filler:raritanium:15", "15 Raritanium"),
    # Retain the names and IDs used by rooms generated through 0.4.8.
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
# Raritanium milestones use increases in GainRaritaniumEvent.TotalRaritanium,
# excluding AP payouts. A full run has yet to be measured, so these hold no progression.
RARITANIUM_STEP = 25
RARITANIUM_MAX = 1000

# Ms. Zurkon's weapons (option shop_checks): buying each one the first time is a location, Archipelago's own. Each
# slot opens at a point of the story (its VendorConfig slot's MissionShow/MissionUnlock, which rivet_hook cannot read:
# it skips arrays of structs). The visit whose story opens it, and its price in Bolts, from Gamepressure's weapon list
# (https://www.gamepressure.com/ratchet-clank-rift-apart/list-of-all-weapons/z5e961); in the game on 2026-12-12 the
# Shatterbomb and Mr. Fungi were for sale and the Negatron Collider locked on the first Nefarious City visit, as it
# says. The Shatterbomb's slot is one RatchetRA closes in its own seeds; the game's own vendor sells it.
VENDOR = {
    "weapon:enforcer": ("corson_intro", 1250),
    "weapon:shatterbomb": ("corson_intro", 1250),
    "weapon:mr_fungi": ("nefcity_1", 3000),
    "weapon:negatron_collider": ("nefcity_1", 5000),        # later on the visit, "while following the Phantom"
    "weapon:topiary_sprinkler": ("sargasso_1", 4000),
    "weapon:ricochet": ("sargasso_1", 6500),                # after rescuing Morts at the factory
    "weapon:lightning_rod": ("scarstu_1", 8000),
    "weapon:drillhound": ("scarstu_1", 10000),              # after Francois in the arena
    "weapon:void_repulser": ("savali_1", 17500),            # end of the first visit
    "weapon:glove_of_doom": ("torren_1", 22500),
    "weapon:buzz_blades": ("torren_1", 27500),
    "weapon:cold_snap": ("cordelion_1", 20000),
    "weapon:bombardier": ("scarstu_2", 25000),              # after Dr. Nefarious
    "weapon:warmonger": ("scarstu_2", 30000),
    "weapon:blackhole_storm": ("sargasso_2", 35000),        # after protecting Morts
    "weapon:headhunter": ("ardolis_1", 40000),
}
# Which of them may hold an item someone needs is the world's option shop_progression_max_price (regions.py): the
# planets come in any order, so a dear slot can open long before its price is easy to pay.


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
    bridge = (ROOT / "lua" / "20_ap_bridge.lua").read_text(encoding="utf-8")
    visit_heroes = read_assignment(bridge, "A.VISIT_HEROES")
    story_steps = read_assignment(bridge, "A.STORY_STEPS")
    side_missions = read_assignment(bridge, "A.SIDE_MISSIONS")
    disguise = read_assignment(bridge, "A.ROBOT_DISGUISE")
    legacy_sets = read_assignment(bridge, "A.LEGACY_ARMOR_SETS")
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
            "hero": visit_heroes.get(seg["id"], seg.get("hero")),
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

    # Keep the old item and location IDs for existing rooms. The native set
    # is called beginning_armor, but its three pieces are found in game.
    for part, piece in disguise.items():
        item = items_db["armor:" + part]
        if item["id"] != piece["id"] or item["set"] != "beginning_armor":
            raise SystemExit(f"Unknown Robot Disguise bundle for {part}")
        locations["source:" + part] = {
            "name": "Armor Pod: " + piece["name"], "kind": "armor_source",
            "planet": None, "segment": None, "requires": [], "progression": False,
            "filler_only": True, "experimental": True, "collectible": None,
        }
    legacy_sources = [lid for lid, loc in db["locations"].items() if loc["kind"] == "armor_source"
                      and items_db[loc["armor"]]["set"] in legacy_sets]

    # The game uses nonconsecutive mission suffixes. Count distinct victories independently of play order.
    locations["objective:scarstu_pub"] = {
        "name": "Scarstu Debris Field: Gastropub Meeting", "kind": "objective",
        "planet": "scarstu", "segment": "scarstu_1", "requires": [], "progression": False,
        "filler_only": True, "experimental": True, "collectible": None,
    }
    for win in range(1, 16):
        locations[f"arena:{win}"] = {
            "name": f"Zurkie's Battleplex: Distinct Win {win}", "kind": "arena", "planet": "scarstu",
            "segment": "scarstu_1" if win <= 5 else "scarstu_2", "requires": [], "progression": False,
            "filler_only": True, "experimental": True, "collectible": None, "amount": win,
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

    for amount in range(RARITANIUM_STEP, RARITANIUM_MAX + 1, RARITANIUM_STEP):
        locations[f"raritanium:{amount}"] = {
            "name": f"Raritanium: {amount} collected", "kind": "raritanium", "planet": None, "segment": None,
            "requires": [], "progression": False, "filler_only": False, "experimental": True, "collectible": None,
            "amount": amount,
        }

    # ---------------------------------------------------------------- Ms. Zurkon's weapons (Archipelago only)
    segment_ids = {seg["id"]: seg for seg in segments}
    for key, (segment, price) in VENDOR.items():
        if key not in items_db or segment not in segment_ids:
            raise SystemExit(f"VENDOR: {key} or its visit {segment} is not in this RatchetRA version")
        known = items_db[key].get("price")
        if known is not None and int(known) != price:
            raise SystemExit(f"VENDOR: {key} costs {known} in RatchetRA's data, {price} here")
        weapon_name = re.sub(r"\s*\(restored\)$", "", items_db[key]["name"])
        locations[f"vendor:{key.split(':', 1)[1]}"] = {
            "name": f"Ms. Zurkon: {weapon_name}", "kind": "vendor", "planet": segment_ids[segment]["planet"],
            "segment": segment, "requires": [], "progression": True,
            "filler_only": False, "experimental": True, "collectible": None, "weapon": key, "price": price,
        }
    vendor_db = {k for k, it in items_db.items() if it.get("vendor")}
    if not vendor_db <= set(VENDOR):
        raise SystemExit(f"VENDOR lacks RatchetRA's vendor weapons {sorted(vendor_db - set(VENDOR))}")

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
    for part, piece in disguise.items():
        add("armor:" + part, piece["name"], "armor", set="beginning_armor", findable="pickup")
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

    # Keep the client, generated world and bridge on the same trigger registry.
    paired = {}
    for seg in segments:
        keys = {key for key, loc in locations.items()
                if loc["segment"] == seg["id"] and loc["kind"] in ("planet", "story")}
        if len(keys) == 2:
            paired[seg["missions"][0]] = "planet:" + seg["planet"]
    if paired != {m: step["key"] for m, step in story_steps.items()}:
        raise SystemExit("Each paired story visit needs its own first objective")
    sides = [key for key, loc in locations.items() if loc["kind"] == "side"]
    if sorted(sides) != sorted(side_missions.values()):
        raise SystemExit("Each side activity needs one distinct mission")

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
        "story_steps": story_steps,
        "side_missions": side_missions,
        "robot_disguise": sorted(disguise),
        "legacy_armor_sources": sorted(legacy_sources),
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
