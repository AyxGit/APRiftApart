# APRiftApart

Play **Ratchet & Clank: Rift Apart** on PC in an [Archipelago](https://archipelago.gg) multiworld.
Find planet coordinates, buy checks at Ms. Zurkon's shop and send items across games. APRiftApart builds on
[MegaRay's RatchetRA](https://github.com/ultramegaray0-lgtm/RatchetRA).

> **0.4.8 is a playtest build.** Five story objectives and six side activities now have their own
> triggers in new seeds. Use `/story watch` to
> compare the game's progress with Archipelago. The early Scarstu route still needs testing across saves.
>
> [Setup guide](worlds/rac_rift_apart/docs/setup_en.md) · [Options and game rules](worlds/rac_rift_apart/docs/en_Ratchet%20&%20Clank%20Rift%20Apart.md) · [Run checklist](RUN_CHECKLIST.md) · [Playtest steps](PLAYTEST.md)

## Install and play

Use a matching **apworld, bridge and store-specific helper**. If you're updating, close the game and
Archipelago Launcher first.

1. Install [rivet_hook 2.0.1](https://github.com/neptuwunium/rivet_hook/releases) as described in the
   [setup guide](worlds/rac_rift_apart/docs/setup_en.md). It is a separate download.
2. Extract a matching `APRiftApart-<version>.zip` from [Releases](https://github.com/AyxGit/APRiftApart/releases)
   and run `Install-APRiftApart.bat`. For a development version, [build the package](#build-from-source).
   The installer selects the Steam or Epic helper and backs up the files it replaces.
3. Generate a room with your YAML or get the server address and slot name from the host.
4. Open **Ratchet & Clank: Rift Apart Client** from Archipelago Launcher, connect to your slot, then launch
   the game. Choose **New Game** for a fresh run. The client saves RatchetRA progress through its built-in
   companion. Leave the separate companion closed.
5. Run `/game` in the client to check your connection. Before buying a shop check, look for
   `shop helper ready` in `/report`. For gear removal, look for `repair helper ready`.

| Component | Supported version |
|---|---|
| Rift Apart for Windows | 3.630.1.0 on Steam or Epic Games Store |
| rivet_hook | 2.0.1 or 2.0.0 |
| RatchetRA | v0.75 full release, kit 10.0.39, included in the package |
| Archipelago | 0.6.8 or newer |

## Planet shuffle and the first weapon

Planet shuffle is on for Archipelago seeds. There are **10 destinations and 14 story visits**.
The AP parade skip waits for the wrench pickup, even if you idle. Corson V, Nefarious City and Scarstu Debris Field have starting
coordinates. The generator still assumes the city is finished before other visits. **Sargasso needs its own coordinates**
unless your slot starts with them. Viceron also needs Phantom Dash from Nefarious City and Hurlshot from Torren IV.

The **Burst Pistol** is in the weapon pool. With `starting_weapons: 0` you can start with just the wrench.
The first Progressive copy grants the weapon. Weapon level checks begin at level 2. An enabled XP cap holds
a weapon at the start of its allowed level once RatchetRA can read its records.

## Return to the ship

Once the hub starts, use **`/ship`** in the connected client or hold **LB + RB + LT + RT + Back/View**
on one XInput controller while the game has focus. On a USB DualSense hold **L1 + R1 + L2 + R2 + Create**.
Release the buttons before repeating. The native USB shortcut works without an XInput adapter.

Both shortcuts take you to the landing pad in Nefarious City. **Jump at the ship prompt to board.**
Before you finish the city story, the mod activates the ship at the pad. Once you finish it,
the game handles the ship and boarding on its own. The game can autosave.
Use it during normal gameplay outside menus, cinematics, transitions and the finale. It does not
finish your current visit or grant coordinates.
If the city loads slowly and the mod cannot find the ship, the updated client supplies
the missing scene information automatically. Install the matching client and Lua script together.
On the first visit to Zurkie's, approach the weapons-check door from inside after the meeting to
leave before winning a challenge. See the [early ship test](PLAYTEST.md#early-ship-test-on-epic)
and [character order, companions and mid-mission switches](PLAYTEST.md#character-by-story-visit).

Before the city is finished, the bridge can show Sargasso in the cockpit when you have its
coordinates. It waits for you to choose the destination before starting the mission. Removing
the coordinates and reopening the cockpit hides an unstarted offer made by the bridge.
An active story can still appear in the game's menu. If you select Sargasso without its coordinates,
the flight can play before the hub returns you to the city pad. The game can briefly show a fall
while the city loads. The bridge retries a failed landing once.

## If you land in the wrong place

Stand still at the landing point. On a first visit the bridge compares the active objective with
the game's checkpoint catalog and the visit's opening sequence. It requires one matching playable
checkpoint, an unfinished opening and a confirmed ship landing. Moving off the pad cancels recovery.
Normal ship arrivals, revisits, later objectives and story rifts keep the game's destination.
After a verified mismatch the bridge waits for about 2.1 seconds on the pad and loads the story
opening. Once the hero is clear of the pad, the Epic 3.630.1.0 helper can restart once to restore
normal combat. This can discard progress since the checkpoint. If enemies ignore you or you
remain at the pad after the opening is saved, use **Restart from Last Checkpoint** in the pause
menu. Steam still needs this manual step. Restarting before the opening is saved can reload the pad.
See the [arrival audit](PLAYTEST.md#arrival-audit-across-all-14-visits) for the 14 visit comparisons
and the routes still awaiting live tests.

If you're stuck, type **`/stuck`** in the Rift Apart client. You can add a short note, for example
`/stuck Sargasso landed at the factory`. Keep the game open and send the printed **Rift stuck**
reference to Codex on this PC. The snapshot stays in Archipelago's logs. It includes the active
objective, checkpoint, position, recent travel and a sample of nearby enemies. Logging never
restarts the game or sends a check. A live repair can reload a checkpoint and lose unsaved progress.

## Story checks

Run `/story` in the Rift Apart client to compare live mission states, local story checks and
the server's acknowledgements. `/story watch` repeats the scan every 20 seconds and prints changes.
`/story off` stops it. Scanning never sends a location or changes mission progress.

The 19 story locations cover 14 visits. On five visits the first check now requires a specific
objective and the second requires the mission to finish. All six side activities require their own
missions. These eleven changed checks cannot hold progression in new worlds. Older slots keep their
original triggers and IDs. See the [story playtest](PLAYTEST.md#story-checks) for the exact milestones.

## Shop checks and item messages

With `shop_checks` on, the first purchase of each of 16 weapons spends bolts and checks that location.
The helper removes the shop copy. Archipelago decides what the purchase sends and who receives it.
If the AP weapon arrives before you buy it, the bridge checks the otherwise unavailable shop location.

| In the game | Meaning |
|---|---|
| **AP SENT** with a padlock | The purchase is recorded. Reopen the shop to refresh the row. |
| **NO AP CHECK** with a padlock | The one-bolt Burst Pistol has no shop location. Wait for the pistol from AP. |
| **Sent [item] to [player]** | A check in your world sent an item to another player. |
| **Received [item] from [player]** | Your client accepted an AP delivery. Your own items say **from your own world**. |

Item messages wait until you close the shop. The Omega inventory scan stays in the log. A queued payout
can take longer than the notification. Check the balance after reopening and use `/report` to see pending
currency before trying to replace missing bolts.

Use `/shop` for the remaining purchases and `/shop_text off` to disable the Windows reward labels.
With shop checks off, the weapon shop stays closed. Ammo and armor remain available.

## Local save recovery

Run these commands in the **Rift Apart client**, connected to the correct slot. Close the shop and stand in a
safe area. Start with `/audit` and compare the result with your inventory and ship menu. The audit uses
RatchetRA's saved flags and observed items, so it can miss changes in the native save.

| Command | What it does |
|---|---|
| `/audit` | Compare your local coordinates, gadgets and base weapons with the slot's AP receipts. |
| `/repair list` | List supported items and actions. |
| `/repair match Glitch` | Preview restoring a missing AP item or removing an extra one. |
| `/repair add Sargasso` | Preview granting a destination locally to get past a softlock. |
| `/repair remove Burst Pistol` | Preview removing an unexpected weapon. |
| `/repair apply` | Back up and apply the last preview within 90 seconds. |
| `/repair cancel` | Discard the preview. |

Only one item changes per repair. The tools cover the 10 coordinate sets, five gadgets and 20 base
weapons. They protect starting coordinates, your current planet and Omega-equipped weapons. Manual
grants without an AP receipt skip automatic vendor and weapon-level checks. Repairs leave server checks,
other players' items and your receipt history intact. Playing through new locations still sends checks.

**Check the result in game.** A dispatch confirms a request reached the helper. Reopen the menu to verify
the actual inventory. Removing a weapon can cost XP or upgrades, and removing a gadget during a required
mission can strand you. Changing coordinates cannot rewind story progress. Read the
[backup and recovery instructions](worlds/rac_rift_apart/docs/setup_en.md#local-save-repairs) before your run.

## What is randomized

- **Locations** include 25 Gold Bolts, 19 story checks, six side activities, 27 armor pods, 10 Spybots and
  12 Lorbs. Options add shop purchases, weapon levels 2–5, hero levels 2–20 and up to 40 Raritanium checks.
- **Gadget options** put Hoverboots in the pool by default and give Map-O-Matic at the start.
  Set `shuffle_hoverboots` and `shuffle_map_o_matic` independently. Version 0.4.5 starts with both.
- **Optional Scarstu checks** add the first Gastropub meeting with `story_objective_checks`
  and one check per distinct Battleplex victory with `arena_checks`. Both default off during playtesting.
  See the [YAML example](worlds/rac_rift_apart/docs/setup_en.md#make-your-yaml).
- **Items** include coordinates, 20 weapons (29 with ARSENAL_RESTORED), Omega upgrades, Box Breaker,
  Glitch, Omniglove and 21 armor pieces. Filler includes
  Bolts and Raritanium, with weapon XP as an option.
- **Progressive weapons** unlock additional levels as more copies arrive. The final copy can grant Omega
  when enabled. Small pools may combine steps. Multipliers adjust Bolts, Raritanium, weapon XP and hero XP.
- **DeathLink** shares deaths with other players who enable it. The Windows client applies a remote death
  by setting the active hero's current HP to zero.
- **Goals** are defeating Emperor Nefarious or collecting a chosen number of Gold Bolts.
  [Universal Tracker](https://github.com/FarisTheAncient/Archipelago/releases) support is included.

## Known limits

- Story missions can still give their vanilla gadgets. Automatic removal needs per-mission testing, especially
  for Glitch. Use the [run checklist](RUN_CHECKLIST.md) for evidence and pending tests.
- The Epic shop test used a local seed. Test the new helper on both stores and verify persistence after travel,
  reload and reconnect. A duplicate purchase may trigger a refund at the base price if another copy is detected.
- The earlier multiworld log confirmed Hero Level 2 and ordinary DeathLink traffic. Weapon caps in combat,
  deaths during hacking, out-of-order travel and self-found payouts still need live verification.
- Spybots and Lorbs hold only filler until pickup events are confirmed. Two Gold Bolts that require mounts
  can hold only non-progression items.
- Keep the client running to save RatchetRA progress. `/unsaved` is for disposable tests.

## Build from source

The world generates item placements and access rules. The client connects to the AP server over WebSocket
and talks to the game through rivet_hook's local pipe. The Lua bridge records checks, applies deliveries and
coordinates the helper with RatchetRA.

```powershell
python tools/build_apworld.py
python tools/build_package.py "C:\path\to\Ratchet_Rift_Apart_Randomizer_v0.75_Player_Release.zip"
```

The first command builds the apworld and bridge. The second verifies the upstream release and bundled helper
hashes, then writes the complete installer to `dist/`. See [helper build notes](epic/README.md) to rebuild
the Steam and Epic DLLs.

## Repository layout

| Path | Contents |
|---|---|
| `worlds/rac_rift_apart/` | The Archipelago world (becomes `rac_rift_apart.apworld`), its client and its docs |
| `worlds/rac_rift_apart/test/` | Archipelago world tests (logic, pool, options) |
| `lua/20_ap_bridge.lua` | The game-side bridge for RatchetRA |
| `epic/`, `steam/` | Store-specific helper DLLs and the Epic port notes |
| `worlds/rac_rift_apart/repairs.py` | Receipt audit, local repair previews and backups |
| `tools/build_data.py` | Regenerates `data.py` from a RatchetRA checkout; IDs stay fixed in `tools/ids.json` |
| `tools/build_apworld.py` | Packs the world into `rac_rift_apart.apworld` |
| `native/ap_shop.h`, `native/ap_checkpoint.h`, `tools/build_shop_helpers.py` | Shop and repair support, the Epic checkpoint restart and reproducible helper builds |
| `tools/rg_port.py` | Checks whether RatchetRA's helper fits a `RiftApart.exe`, finds where its code moved, writes a new header |
| `tools/helper_check.py` | Runs the helper's own exe checks on a `RiftApart.exe` without starting the game (needs LLVM) |
| `tests/` | Runs RatchetRA's Lua scripts with the bridge in an embedded Lua 5.4 and drives them with the client; tests `rg_port.py` and `epic/` |
| `PLAYTEST.md` | What to check in the game, step by step, and what to send back |
| `RUN_CHECKLIST.md` | December playtest results and unfinished checks |
| `TODO.md` | Checks still to add, and what each needs read from the game first |

## Testing

World tests (from an Archipelago source checkout, with this world copied or linked into its `worlds` folder):

```powershell
python -m pytest worlds/rac_rift_apart
```

Bridge and client tests (needs `pip install lupa pytest`, a RatchetRA checkout, and an Archipelago checkout):

```powershell
$env:RATCHETRA_DIR = "C:\path\to\RatchetRA"
$env:AP_DIR = "C:\path\to\Archipelago"
python -m pytest tests
```

The bridge tests load RatchetRA's real Lua scripts with a stand-in for rivet_hook. They cover seed generation,
item delivery, duplicate protection, save recovery and HUD messages across seven simulated slots. The 0.4.5
development run passed 171 project tests and 183 Archipelago world tests. Real menu behavior, events and
inventory changes still need a running game.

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
