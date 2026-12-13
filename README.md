# APRiftApart

An [Archipelago](https://archipelago.gg) multiworld integration for **Ratchet & Clank: Rift Apart** (PC), built on
top of [RatchetRA](https://github.com/ultramegaray0-lgtm/RatchetRA), the single-player Rift Apart randomizer by
MegaRay.

> **Status: early, untested in the game.** The Archipelago world generates and passes Archipelago's tests, and the
> game-side bridge runs against RatchetRA's real Lua scripts in a test harness, but nobody has played a multiworld
> with it yet. Expect rough edges, and please report what you find. Have the game? The
> **[playtest checklist](PLAYTEST.md)** covers what needs checking in about an hour.
>
> **Epic Games Store version:** supported with a rebuilt RatchetRA helper DLL, checked in the game. See
> **[epic/](epic/README.md)**.

## How it works

RatchetRA already does the hard parts of a Rift Apart randomizer: it runs inside the game through
[rivet_hook](https://github.com/neptuwunium/rivet_hook), detects Gold Bolts, story missions, side activities and armor
pods, and can give weapons, gadgets, armor, Bolts, Raritanium and planet Coordinates. APRiftApart adds three pieces:

| Piece | Where | What it does |
|---|---|---|
| Archipelago world | `worlds/rac_rift_apart/` | Items, locations, options and logic for the Archipelago generator. Built from RatchetRA's own data tables (`tools/build_data.py`). |
| Game bridge | `lua/20_ap_bridge.lua` | One more Lua script next to RatchetRA's. It puts RatchetRA into Archipelago mode: found locations are reported instead of paid out, and items come from the server. |
| Client | `worlds/rac_rift_apart/client.py` | Connects the Archipelago server to the game through rivet_hook's named-pipe bridge. Starts from the Archipelago Launcher. |

```
Archipelago server  <-- websocket -->  Rift Apart Client  <-- \\.\pipe\rivet_hook -->  rivet_hook + RatchetRA + 20_ap_bridge.lua
```

RatchetRA keeps running its own systems (planet shuffle, Ms. Zurkon's shop, armor interception). The client does
the job of RatchetRA's companion (saving and restoring its progress), and the bridge switches planet shuffle on. The
bridge forces the settings Archipelago needs and empties RatchetRA's starting inventory, so every
item you get, including your starting items, comes from the Archipelago server.

## What is randomized

- **Locations (99, up to 250 with level and shop checks):** 25 Gold Bolts, story missions on every planet, 6 side
  activities (Zurkie's Battleplex cups, Trudi on Sargasso, the Chef on Blizar Prime, the Map-O-Matic on Ardolis), 27
  armor pods, 10 Spybots and 12 Lorbs. Optionally, weapon level-ups (levels 2-5 of every weapon), hero level-ups
  (2-20) and buying each of Ms. Zurkon's 16 weapons.
- **Items:** 10 planet Coordinates, weapons (20, or 29 with ARSENAL_RESTORED), 20 Omega upgrades, gadgets (Box
  Breaker, Glitch, Omniglove), 21 armor pieces, and Bolts and Raritanium as filler, with weapon XP as an option.
- **Progressive weapons (option):** as in the Ratchet & Clank 3 world, each weapon becomes a stack of Progressive
  items. The first gives the weapon, each further one lets it reach one more level, and the last gives its Omega
  upgrade. A capped weapon is locked at the start of its level: XP it earns there is lost.
- **Multipliers (option):** Bolts, Raritanium, weapon XP and hero XP, through the game's own economy settings (the
  ones Challenge Mode raises), outside Challenge Mode too.
- **Shop checks (option):** Ms. Zurkon sells her own weapons, and the first purchase of each is a check. Her weapon
  descriptions say what buying each one sends ("Reward: Hookshot → Alice"; the client writes the game's loaded text in
  memory, on Windows), and the client lists it too. How dear a weapon may be and still hold progression is an option.
- **Raritanium checks (option):** every 25 Raritanium you collect sends a check, up to a total you choose (at most
  40 checks). You keep the Raritanium; Archipelago's own Raritanium items don't count.
- **DeathLink (option):** your deaths are sent, and a death from someone else sets Ratchet's HP to 0 (the client
  writes it in the game's memory, on Windows).
- **Goal:** defeat Emperor Nefarious, or collect a number of Gold Bolts.
- **Tracker:** [Universal Tracker](https://github.com/FarisTheAncient/Archipelago/releases) support, without a YAML.

Planet Coordinates gate the planets, following RatchetRA's planet-shuffle (hub) model: you start with Corson V,
Nefarious City and Scarstu Debris Field, and Nefarious City's story opens the rest of the galaxy. The full list of
options is in the [game page](worlds/rac_rift_apart/docs/en_Ratchet%20&%20Clank%20Rift%20Apart.md).

## Install and play

See the **[setup guide](worlds/rac_rift_apart/docs/setup_en.md)**. In short:

1. Install rivet_hook (not included).
2. Extract `APRiftApart-<version>.zip` and run `Install-APRiftApart.bat`. The package bundles RatchetRA v0.75 (MIT),
   its helper for Steam and our Epic build, the bridge and the apworld; the installer picks the helper for your
   store and backs up what it replaces. Build the package with `python tools/build_package.py <RatchetRA zip>`.
3. Generate with your YAML, and host.
4. Open **Ratchet & Clank: Rift Apart Client** from the Archipelago Launcher, connect, then start the game and choose
   **New Game**. RatchetRA's companion isn't needed: the client saves its progress.

## Requirements

| | Version |
|---|---|
| Ratchet & Clank: Rift Apart | v3.630.1.0: Steam (the build RatchetRA supports), or Epic Games Store with [`epic/rando_give.dll`](epic/README.md) |
| rivet_hook | 2.0.1 (2.0.0 also works) |
| RatchetRA | v0.75 full release (kit 10.0.39) |
| Archipelago | 0.6.8 or newer |

## Known limits

- **Not yet played in the game.** See [Testing](#testing) for what has and has not been checked.
- Spybots and Lorbs: RatchetRA has not confirmed their pickup events in the game yet, so these locations only ever
  hold filler, and the option can turn them off.
- Two Gold Bolts need the speetle or the dragon mount, which RatchetRA does not model; they only hold
  non-progression items.
- Without `shop_checks`, Ms. Zurkon's weapon shop is closed (RatchetRA's `shop_weapons = 0`), because its stock
  would bypass the item pool.
- 0.4.0's shop checks and DeathLink use purchase, shop and death events that have been watched in the game, but no
  seed has used them yet. DeathLink's kill was tried by hand in the game: a deadly `DamageRequest` event is ignored
  (the game's damage doesn't go through events), but setting the current HP in his `HeroHealth` component to 0
  killed Ratchet within two seconds, and he came back at full HP. Not yet during a seed. Her
  descriptions were rewritten by the client's own code in a running game (all 16; "Reward: Gold Bolt (yours)" and a
  long reward that wraps to a second line showed on her card, arrow included); not yet during a seed. A weapon you
  own shows its old description, which doesn't matter: its check has been sent. The HUD can't help in her shop: the game holds HUD messages back while it is open.
- The level-up events the level checks use have been watched in the game (Epic version): they name the weapon in a
  way the bridge matches, and count levels from 0 where the game's screens count from 1, which the bridge allows for.
  No seed has been played with them yet. The rest of the 0.2.0 options (progressive weapon caps, multipliers) and
  0.3.0's weapon XP items use a config and weapon XP that nobody has driven through rivet_hook yet. The level cap
  holds a weapon's XP back through RatchetRA's weapon records: whether the level shown drops back at once is not
  known. rivet_hook cannot reach the game's own XP table
  (`WeaponConfig.LevelList` is an array of structs), so the cap cannot be set there.
- The client saves RatchetRA's progress only while it runs and has found the game's folder (Windows). `/unsaved`
  starts without saving.
- One game version only, 3.630.1.0. RatchetRA's helper DLL is pinned to the exact exe: RatchetRA's DLL to the Steam
  one, `epic/rando_give.dll` to the Epic one. After a game update, `tools/rg_port.py` can find where the code moved.

## Repository layout

| Path | Contents |
|---|---|
| `worlds/rac_rift_apart/` | The Archipelago world (becomes `rac_rift_apart.apworld`), its client and its docs |
| `worlds/rac_rift_apart/test/` | Archipelago world tests (logic, pool, options) |
| `lua/20_ap_bridge.lua` | The game-side bridge for RatchetRA |
| `epic/` | RatchetRA's helper DLL rebuilt for the Epic Games Store exe, its source header, and how it was made |
| `tools/build_data.py` | Regenerates `data.py` from a RatchetRA checkout; IDs stay fixed in `tools/ids.json` |
| `tools/build_apworld.py` | Packs the world into `rac_rift_apart.apworld` |
| `tools/rg_port.py` | Checks whether RatchetRA's helper fits a `RiftApart.exe`, finds where its code moved, writes a new header |
| `tools/helper_check.py` | Runs the helper's own exe checks on a `RiftApart.exe` without starting the game (needs LLVM) |
| `tests/` | Runs RatchetRA's Lua scripts with the bridge in an embedded Lua 5.4 and drives them with the client; tests `rg_port.py` and `epic/` |
| `PLAYTEST.md` | What to check in the game, step by step, and what to send back |
| `TODO.md` | Checks still to add, and what each needs read from the game first |

## Testing

World tests (from an Archipelago source checkout, with this world copied or linked into its `worlds` folder):

```powershell
python -m pytest worlds/rac_rift_apart
```

Bridge and client tests (needs `pip install lupa pytest`, a RatchetRA checkout, and an Archipelago checkout):

```powershell
$env:RATCHETRA_DIR = "C:\path\to\RatchetRA"; $env:AP_DIR = "C:\path\to\Archipelago"; python -m pytest tests
```

The bridge tests load RatchetRA's real scripts with a stand-in for rivet_hook's API, so they check the bridge's
logic against RatchetRA's code: seed generation, checks, item delivery, duplicate protection, save and restore. They
cannot check anything that needs the running game: rivet_hook's pipe, the game's events, or RatchetRA's DLL.

`tests/test_rg_port.py` needs only pytest. It runs the address checker on made-up exes laid out from the helper's
header (one as it is, one with its code and data moved), and checks that `epic/rando_give.dll` holds the byte tables
of `epic/rando_give_core.h`. With `RATCHETRA_DIR` set it also uses RatchetRA's header and checks that the Epic header
differs from it only in numbers.

## Updating for a new RatchetRA release

```powershell
python tools/build_data.py C:\path\to\RatchetRA
```

This rewrites `worlds/rac_rift_apart/data.py`. Existing item and location IDs never change; new ones are added to
`tools/ids.json`. Then check `lua/20_ap_bridge.lua` against RatchetRA's changes (`A.WRITTEN_FOR_KIT`), and run the
tests.

## Credits and license

- [RatchetRA](https://github.com/ultramegaray0-lgtm/RatchetRA) by MegaRay (MIT): the randomizer this builds on. The
  item, location and logic tables in `data.py` are generated from its data files, and `epic/` is its helper DLL
  with the Epic addresses.
- [rivet_hook](https://github.com/neptuwunium/rivet_hook) (EUPL-1.2): the game hook. Not included here; install it
  yourself.
- [Archipelago](https://github.com/ArchipelagoMW/Archipelago) (MIT).

APRiftApart is released under the [MIT License](LICENSE). See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
Unofficial fan project, not affiliated with Insomniac Games or Sony Interactive Entertainment. You need your own copy
of the game.
