# Ratchet & Clank: Rift Apart Multiworld Setup Guide

## What you need

- Ratchet & Clank: Rift Apart on PC, version **3.630.1.0**, from Steam or the Epic Games Store. The Epic version also
  needs `epic/rando_give.dll` from APRiftApart (see step 2).
- [rivet_hook](https://github.com/neptuwunium/rivet_hook/releases) 2.0.1 (2.0.0 also works). Download
  `rivet_hook-release-vs.zip`: the smaller `rivet_loader-release-vs.zip` has a `rivet_hook.dll` without the Lua
  scripting RatchetRA runs on.
- [RatchetRA](https://github.com/ultramegaray0-lgtm/RatchetRA/releases) **v0.75, the full Player Release** (not the
  Lite download: Lite has no DLL and no companion).
- [Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases) 0.6.8 or newer.
- From [APRiftApart](https://github.com/AyxGit/APRiftApart): `rac_rift_apart.apworld` and `20_ap_bridge.lua`, from
  its releases page, or built from the repository with `python tools/build_apworld.py` (both land in `dist`).

## Install

1. **Back up your saves**: `Documents\Ratchet & Clank - Rift Apart`.
2. **Install rivet_hook and RatchetRA** by following
   [RatchetRA's installation guide](https://github.com/ultramegaray0-lgtm/RatchetRA/blob/main/DOCUMENTATION/INSTALLATION.md).
   Play a few minutes of a normal RatchetRA seed to make sure it works before adding Archipelago.

   **Epic Games Store version:** RatchetRA's `rando_give.dll` only accepts the Steam exe. Copy
   [`epic/rando_give.dll`](https://github.com/AyxGit/APRiftApart/tree/main/epic) from APRiftApart into the game
   folder (`C:\Program Files\Epic Games\RatchetClank` by default), replacing RatchetRA's. `rivet.log` in the game
   folder then says `direct delivery: helper at 7FEF00000000: ready`.
3. **Add the bridge**: copy `20_ap_bridge.lua` into the game's `scripts` folder, next to RatchetRA's
   `01_rando_data.lua` ... `17_rando_omega.lua`.
4. **Check RatchetRA's settings** in `scripts\04_rando_settings.lua`: `seed` must be `"random"` (the default). The
   Archipelago client chooses the seed. The other settings that matter for Archipelago are overridden by the bridge.
   RatchetRA's `rivet.toml` already turns on the scripts and the pipe bridge the client needs.
5. **Install the world**: double-click `rac_rift_apart.apworld`, or copy it into Archipelago's `custom_worlds` folder.

## Make your YAML

Open the Archipelago Launcher and choose **Generate Template Options** to get
`Ratchet & Clank Rift Apart.yaml`, or write one:

```yaml
name: YourName
game: "Ratchet & Clank: Rift Apart"
"Ratchet & Clank: Rift Apart":
  goal: emperor_nefarious
  omega_weapons: true
  armor_pods: true
  collectibles: true
  starting_weapons: 2
  # 0.2.0, all off by default
  progressive_weapons: manual_leveling    # weapons as in the Ratchet & Clank 3 world
  weapon_level_checks: up_to_level_5
  hero_level_checks: 0
  bolt_multiplier: 2
  weapon_xp_multiplier: 2
```

The options are explained on the game page.

## Play

Every session:

1. Open the Archipelago Launcher and choose **Ratchet & Clank: Rift Apart Client**. Connect to the room
   (`/connect address:port`) with your slot name.
2. Start the game. For a new slot, choose **New Game**. RatchetRA prepares the seed once the client has connected;
   the client log says when the game is ready.

The client saves RatchetRA's progress itself (from 0.4.1), to the same files RatchetRA's companion uses
(`rando_companion\randomizer_saves` in the game folder), so you don't need `Start-Companion.bat` any more. If you'd
rather keep using it, type `/companion off`; don't run both at once.

Planet shuffle is always on for an Archipelago seed: after the opening parade of a New Game, Nefarious City is your
hub and planets open as their Coordinates arrive from the multiworld. RatchetRA's 0 key can't turn it off. A save
that is already past the parade keeps the game's own story order until you start a New Game for the slot. A planet's
Coordinates are all you need to land there (Torren IV and Ardolis don't wait for the Hoverboots, as they do in
RatchetRA on its own); only the story's own order still applies: a second visit after the first, and Viceron after
the stories that give Phantom Dash (Nefarious City) and the Hurlshot (Torren IV).

The client log tells you what it is waiting for. Useful commands:

| Command | What it does |
|---|---|
| `/game` | What the game reports: RatchetRA version, seed, items received, locations checked, and whether the multipliers and progressive weapon caps are active |
| `/companion on` / `off` | The client saves RatchetRA's progress (on, the default), or leaves it to `Start-Companion.bat` (off); without a setting it says where it saves |
| `/unsaved` | Start without restoring or saving RatchetRA's progress. Progress is then **not** saved between game sessions |
| `/resync` | Send every checked location to the server again |
| `/report` | Save a report of what the game side sees (for bug reports and playtests) to Archipelago's `logs` folder |
| `/shop` | With `shop_checks`: list what buying each of Ms. Zurkon's weapons still for sale sends (also listed each time her shop opens) |
| `/shop_text on` / `off` | With `shop_checks`, on Windows: her weapon descriptions say what buying each sends (on by default), or go back to the game's own text |
| `/debug on` | Write every action of the game bridge to rivet_hook's log (`/debug off` stops it) |

### Things to know

- Your starting items (three planets' Coordinates, Hoverboots, the Map-O-Matic and your starting weapons) arrive from
  the server just after the game starts.
- Ms. Zurkon still sells ammo and armor. Her weapon slots are closed, because weapons come from the multiworld, unless
  your YAML turns on `shop_checks`.
- Each Archipelago slot gets its own RatchetRA save (named after the seed), so you can switch between slots or go back
  to normal RatchetRA. Normal RatchetRA needs the bridge file removed.
- Items given while the game was closed are delivered the next time the client connects.
- With multipliers set, they take effect once a level has loaded its economy settings; `/game` says when.
- With `progressive_weapons`, a weapon at its cap is locked at the start of its level: it gains no XP (what it
  earns is lost) until the weapon's next Progressive item. The cap needs RatchetRA to have found your weapons in memory (it does this
  for its own XP rewards); until it has, weapons level as normal and only their level checks wait for the items.

## Troubleshooting

| Client says | Do this |
|---|---|
| `cannot reach \\.\pipe\rivet_hook` | Start the game with rivet_hook installed. Check `[bridge] enabled = true` in `rivet.toml`. |
| `20_ap_bridge.lua is not loaded` | Copy the file into `scripts` and restart the game. |
| `RatchetRA's scripts are not loaded` | Install RatchetRA's full release (see step 2). |
| `the game has a different seed loaded` | Set `seed = "random"` in `04_rando_settings.lua` and restart the game. Started a different slot? Restart the game before switching. |
| `waiting for this seed's saved progress to be restored` | The client restores it once it finds the game; `/companion` says why it can't. With `/companion off`, start `Start-Companion.bat`. Or type `/unsaved`. |
| `Planet shuffle is OFF` / `starts with your next New Game` | Start a New Game for this slot. If it still reads OFF, send a `/report`. |
| `RatchetRA could not make the seed` | Look in rivet_hook's log for `RANDO-SEED` lines and report them. |

If items only ever arrive on Nefarious City, look in `rivet.log` for `direct delivery`. `refused this exe (nothing
patched)` means the helper DLL does not match your game: on the Epic version, use `epic/rando_give.dll` (step 2); on
Steam, use RatchetRA's own.

rivet_hook's log shows more detail. When reporting a problem, type `/report` in the
client and include the report it saves and the client's log (both in Archipelago's `logs` folder), and rivet_hook's
log (`rivet.log` in the game folder: copy it before restarting the game, which starts a new one).
