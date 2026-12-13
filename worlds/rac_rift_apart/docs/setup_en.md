# Ratchet & Clank: Rift Apart Multiworld Setup Guide

## What you need

- Ratchet & Clank: Rift Apart on PC, version **3.630.1.0**, from Steam or the Epic Games Store.
- [rivet_hook](https://github.com/neptuwunium/rivet_hook/releases) 2.0.1 (2.0.0 also works). Download
  `rivet_hook-release-vs.zip`: the smaller `rivet_loader-release-vs.zip` has a `rivet_hook.dll` without the Lua
  scripting RatchetRA runs on.
- [Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases) 0.6.8 or newer.
- `APRiftApart-<version>.zip` from the [APRiftApart releases](https://github.com/AyxGit/APRiftApart/releases). It
  holds everything else: [RatchetRA](https://github.com/ultramegaray0-lgtm/RatchetRA) v0.75 (MegaRay's randomizer
  that APRiftApart runs on, MIT licence), AP shop helper DLLs for Steam and Epic, the bridge, the
  apworld and an installer. (To build it from the repository: `python tools/build_package.py <RatchetRA v0.75
  player release zip>`, into `dist`.)

## Install

1. **Back up your saves**: `Documents\Ratchet & Clank - Rift Apart`.
2. **Install rivet_hook**: copy `hid.dll` and `rivet_hook.dll` from its zip into the game folder (the one with
   `RiftApart.exe`), make a folder named `mods` there, start the game once to the main menu and quit. If the game
   crashes at start, use `hid_win10.dll` instead, renamed to `hid.dll`.
3. **Run the installer**: extract `APRiftApart-<version>.zip`, close the game and double-click
   `Install-APRiftApart.bat`. It finds the game (Steam or Epic) and Archipelago, backs up every file it replaces into
   `<game folder>\APRiftApart_backup\`, puts RatchetRA's scripts and the bridge in `scripts`, the right
   `rando_give.dll` for your store next to the exe, RatchetRA's `rivet.toml` if yours lacks a setting it needs, and
   the apworld in Archipelago's `custom_worlds`. It asks for a folder it can't find.

   By hand instead: copy the package's `GAME_FOLDER` contents into the game folder, `helpers\steam\rando_give.dll`
   or `helpers\epic\rando_give.dll` next to `RiftApart.exe`, and `rac_rift_apart.apworld` into `custom_worlds`.
4. RatchetRA's companion window (`Start-Companion.bat`) is not needed and not included: the Archipelago client saves
   RatchetRA's progress itself. If you have it from an earlier install, don't run both.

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
  shuffle_hoverboots: true
  shuffle_map_o_matic: false
  story_objective_checks: true  # opt in to the Gastropub meeting
  arena_checks: true            # opt in to 15 distinct victories
  # 0.2.0, all off by default
  progressive_weapons: manual_leveling    # weapons as in the Ratchet & Clank 3 world
  weapon_level_checks: up_to_level_5
  hero_level_checks: 0
  bolt_multiplier: 2
  weapon_xp_multiplier: 2
```

Use matching builds of the world and Lua bridge for these four new settings. Generate a new seed.
Each gadget arrives at the start if its shuffle option is off, or as one randomized item if it is on.
Hoverboots gate Torren IV and Ardolis in logic. Story pickups may still grant equipment early.

Both Scarstu options default off. The meeting checks once after the cinematic. Arena checks count
different challenges won in any order. Replaying a win does not count. With arena checks enabled,
each existing cup location waits for its own completion. These experimental checks and the three
individually tracked cups hold filler during playtesting.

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

After the hub starts, use `/ship` or hold LB + RB + LT + RT + Back/View together on one XInput
controller with the game in focus. On a USB DualSense hold L1 + R1 + L2 + R2 + Create.
Release the buttons before repeating. The city checkpoint can
autosave. Use this during ordinary play, outside cutscenes, combat, menus and the finale.
Both shortcuts leave you beside the city ship. Jump at the prompt to board. Until you finish
the city story, the mod activates the ship for you. After that the game handles it normally.
Returning to the pad does not grant coordinates or complete missions. On the first Scarstu visit the
weapons-check door can open from inside after the meeting, before an arena win.
The generator still expects Nefarious City to be finished first.

For a first-visit ship landing at the wrong place, wait at the pad. If a matching opening
checkpoint loads but your hero stays on the pad, the bridge requests a single restart from
that checkpoint. This can discard unsaved progress. Use `/stuck` to log a failed recovery.

The client log tells you what it is waiting for. Useful commands:

| Command | What it does |
|---|---|
| `/game` | What the game reports: RatchetRA version, seed, items received, locations checked, and whether the multipliers and progressive weapon caps are active |
| `/companion on` / `off` | The client saves RatchetRA's progress (on, the default), or leaves it to `Start-Companion.bat` (off); without a setting it says where it saves |
| `/unsaved` | Start without restoring or saving RatchetRA's progress. Progress is then **not** saved between game sessions |
| `/resync` | Send every checked location to the server again |
| `/report` | Save a report of what the game side sees (for bug reports and playtests) to Archipelago's `logs` folder |
| `/stuck [note]` | Save the active mission, checkpoint, position and recent travel locally. Keep the game open and share the printed reference with Codex on this PC. |
| `/shop` | With `shop_checks`: list what buying each of Ms. Zurkon's weapons still for sale sends (also listed each time her shop opens) |
| `/shop_text on` / `off` | With `shop_checks`, on Windows: her weapon descriptions say what buying each sends (on by default), or go back to the game's own text |
| `/debug on` | Write every action of the game bridge to rivet_hook's log (`/debug off` stops it) |
| `/audit` | Compare coordinates, gadgets and base weapons with the connected slot's receipts |
| `/story` | Compare native mission states, local story checks and AP acknowledgements for this slot |
| `/story watch` / `/story off` | Show changes every 20 seconds or stop watching. A disconnect or a new run stops the watch. |
| `/ship` | Return to Nefarious City's ship from normal gameplay after the hub starts |
| `/repair list` | Show the local recovery commands and supported items |

### Reading story checks

Run `/story` during gameplay with the 0.4.8 bridge and client. New slots show separate totals for
19 story checks and six side activities. An early objective can finish while its mission stays active.
A completed mission counts as
confirmed when both the local save and AP have its check. `recheck` means the three records
disagree. Wait for the server to respond and scan again. `unverified` means the game did not
return a usable mission state. If a mismatch persists, save a `/report` and include the
affected lines from `/story`. The scan leaves missions and AP history untouched.

### Local save repairs

Use the **Rift Apart client** command box while connected to the correct slot. Stand somewhere safe,
close the shop and wait for loading and deliveries to finish. Leave the built-in companion enabled.

1. Run `/audit`. Compare the result with your inventory and ship menu. An asterisk marks a manual grant.
   A delivery marked pending may still arrive. Wait for it before making changes.
2. Preview **one** change. Use `/repair list` to see accepted names. Spaces and hyphens are fine.
3. Check the name, your current planet, the local state and whether AP sent it. Use `/repair cancel` to
   discard the preview or `/repair apply` within 90 seconds to back up and apply that change. A new delivery,
   reconnect, load or relevant inventory change invalidates the preview.
4. Wait for the client result. For gear, "queued" or "dispatched" means the request was made. Close and
   reopen the relevant menu to verify it. Run `/audit` again and check after a normal autosave and reload.

| Goal | Command to preview |
|---|---|
| Restore a missing item from your AP receipts or remove an extra copy with no receipt | `/repair match Glitch` |
| Open a missing destination to escape a softlock | `/repair add Sargasso` |
| Take away an early destination after leaving it | `/repair remove Blizar Prime` |
| Borrow a story gadget for a required hack | `/repair add Glitch` |
| Give back the borrowed gadget after finishing the hack | `/repair remove Glitch` |
| Remove an unexpected weapon | `/repair remove Burst Pistol` |

**Scope and limits**

- The audit compares the slot's receipts to RatchetRA's saved state, observed pickups and available weapon
  records. It cannot inspect every native inventory entry. It does not change anything. Use explicit
  removal only when you can verify the extra item. Never add a second copy of a gadget you already hold.
- Covers 10 coordinate sets, Box Breaker, Glitch, Hoverboots, Map-O-Matic, Omniglove and 20 base weapons.
  Corson V, Nefarious City, Scarstu and your current destination are protected from removal. Coordinates
  change the randomizer's travel list. They cannot rewind a mission, undo a visit or bypass story prerequisites.
  At the early city ship, close and reopen the cockpit after changing Sargasso. The bridge can hide
  its own unstarted offer. Missions already available or started in your game can remain visible.
- Avoid removing gear during a mission that requires it. A weapon can lose XP or upgrades when removed.
  Omega-equipped weapons are protected. There are no commands to edit abilities, restored weapons,
  armor, levels, Progressive copies, currency, or story completion.
- Repairs never change AP receipts, resend locations, or edit another slot. Manual weapons with no AP receipt
  skip automatic vendor and weapon-level checks. A later real receipt restores normal handling. Gameplay
  still triggers normal checks. Removing a received item does not replay it on reconnect. Use `/repair match`
  with its name to request the missing item again. Coordinate and gear changes can persist across sessions.

**Backup and recovery**

Before each confirmed change the client exports the current randomizer state to
`<game folder>\rando_companion\randomizer_saves\repairs\<timestamp>-<fingerprint>-<id>\`. It also copies the
on-disk game slots it finds under Documents into `slots\<profile>\` there. The client prints the path and count.
Zero means only the randomizer state is backed up. Native slots reflect the last game save, so unsaved play
cannot be recovered from them. If a backup or verification fails the client stops before applying the change.

For an immediate rollback, close the game and client first. Keep a copy of your current files. Restore the
matching `rando_<fingerprint>.lua` from the repair folder into `randomizer_saves`. If you also need to restore
the native game, restore **only the corresponding slot** from the matching profile to
`Documents\Ratchet & Clank - Rift Apart\<profile>\`. A local rollback cannot undo server checks or take
items back from other players. Reconnect to the same seed and slot and verify with `/audit`.

### Things to know

- The HUD shows **Sent [item] to [player]** and **Received [item] from [player]**. Self-found items
  say **from your own world**. These notices wait while the shop is open. The Omega inventory scan stays
  in the log. A receipt confirms the AP item arrived. Check `/report` for pending currency payouts.

- The server sends your starting coordinates, unshuffled gadgets and starting weapons after the game starts.
- Ms. Zurkon still sells ammo and armor. Her weapon slots are closed, because weapons come from the multiworld, unless
  your YAML turns on `shop_checks`. For shop checks, confirm that `/report` says `shop helper ready` before buying.
  A purchase checks a location and spends bolts. Only the reward assigned by Archipelago should stay in your inventory.
  Reopen the shop to see the padlock on checked weapons. With shop text on, **AP SENT** means the client
  sent the check and **NO AP CHECK** marks the one-bolt pistol. Use `/shop` to see unchecked purchases.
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
patched)` means the helper DLL does not match your game. Close the game and install the matching
`helpers\epic\rando_give.dll` or `helpers\steam\rando_give.dll` from the APRiftApart package (step 2).
RatchetRA's original helper cannot take back a shop purchase.

rivet_hook's log shows more detail. When reporting a problem, type `/report` in the
client and include the report it saves and the client's log (both in Archipelago's `logs` folder), and rivet_hook's
log (`rivet.log` in the game folder: copy it before restarting the game, which starts a new one).
