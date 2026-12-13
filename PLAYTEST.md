# Playtest checklist

See the [December 12 run checklist](RUN_CHECKLIST.md) for confirmed results and open issues.
Use a local server for the steps below. The server's `/send` command can stand in for other players for item tests.

Every step says what to do and what should happen. Note what actually happened, even when it matches. A "no" is just
as useful as a "yes".

## Before you start

1. Install everything as the [setup guide](worlds/rac_rift_apart/docs/setup_en.md) says: rivet_hook, RatchetRA's full
   release, `lua/20_ap_bridge.lua` and `rac_rift_apart.apworld` from the same release.
2. Make a YAML for session A, in Archipelago's `Players` folder:

   ```yaml
   name: Tester
   game: "Ratchet & Clank: Rift Apart"
   "Ratchet & Clank: Rift Apart":
     progressive_weapons: manual_leveling
     weapon_level_checks: up_to_level_3
     hero_level_checks: 5
     bolt_multiplier: 3
     weapon_xp_multiplier: 2
   ```

3. Generate (`Generate` in the Launcher) and host the result (`Host` in the Launcher). Keep the server window open:
   you'll type `/send` commands there.

**rivet_hook rewrites `rivet.log` (in the game folder) each time the game starts.** Copy it somewhere before you
restart the game, or that session's log is lost.

## Session A: progressive weapons, level checks, multipliers

Open the **Ratchet & Clank: Rift Apart Client**, connect (`/connect localhost`, slot `Tester`), and type
`/debug on` first. Then start the game and choose **New Game** (the client saves RatchetRA's progress; no companion
window).

| # | Do | Should happen | Note |
|---|---|---|---|
| A1 | Wait at the title screen and the first level | The client says `Game connected`, then that the game is ready. `/game` says `connected.` | |
| A2 | Play into the prologue | The server sends starting Coordinates, Map-O-Matic and the first Progressive copies of starting weapons. Hoverboots wait for an AP receipt with default settings. | |
| A3 | Pick up a Gold Bolt (or finish a story mission) | The HUD says `Archipelago: <location>`, nothing is paid out, and the client says `Sent 1 location check(s)` | |
| A4 | In the server window: `/send Tester Progressive Enforcer` | The HUD says you got the Enforcer. A second `/send` says `Progressive Enforcer: up to level 2` (if the Enforcer was a starting weapon, the first `/send` already says so) | |
| A5 | Fight with a capped weapon | Its XP bar stays at the start of its level and it never levels up. If it ever does, the HUD says it `is capped at level N` and no level check is sent: note how much XP that took | |
| A6 | `/send Tester Progressive <that weapon>` | The weapon earns XP again, from the start of its level, up to the next level (a level check) | |
| A7 | Level a weapon that is not capped | `Archipelago: <weapon> level 2`, and a check is sent | |
| A8 | Level Ratchet up (hero level) | `Archipelago: Hero level N`, and a check is sent | |
| A9 | Note the Bolts from a crate before and after `/game` says the multipliers are `set in the game` | About 3× as many Bolts. Weapon XP should also come about twice as fast | |
| A10 | Type `/report` in the client | A report is printed and saved to Archipelago's `logs` folder | |
| A11 | Quit the game, **copy `rivet.log`**, start it again and continue | Nothing is given twice, the checks are still checked, the caps still hold, and `/game` says the multipliers are set again | |

### Burst Pistol after the parade skip

Generate a fresh slot with `starting_weapons: 0`, `progressive_weapons: manual_leveling`, and
`weapon_level_checks: up_to_level_5`. Check the starting inventory for zero Progressive Burst Pistols.
Once in Nefarious City, check the wheel before buying anything. If the first story check already awarded a copy,
use a seed where that check awards something else. Send one Progressive Burst Pistol from the server and verify it
appears at level 1. Reconnect and check that the copy count stays at one. Send a second copy and verify the cap
rises to level 2. Repeat with progressive weapons off and send one ordinary Burst Pistol.

## Session B: weapon XP items

Session B needs its own seed. Change the YAML to:

```yaml
"Ratchet & Clank: Rift Apart":
  weapon_level_checks: up_to_level_3
  weapon_xp_percent: 30
```

Generate and host it, then start a new game the same way. RatchetRA gives each seed its own save, so session A's save
is untouched.

| # | Do | Should happen | Note |
|---|---|---|---|
| B1 | Get any weapon, then `/send Tester 5000 Weapon XP` | The HUD says `5000 weapon XP - goes to a weapon you hold` (or `given once your weapons are found`), then RatchetRA's `+5000 weapon XP to <weapon>` | |
| B2 | Look at that weapon | Its XP bar or level moved: at once, or only at its next kill? | |
| B3 | If it crossed a level | The level check is sent (maybe only at the next kill) | |
| B4 | `/report` | The weapons section lists `weapon XP items: 0 waiting, 1 given` | |

## Session C: shop checks and DeathLink

### Epic shop results on 2026-12-13

Tested game 3.630.1.0 with bridge 0.4.4, RatchetRA 10.0.39 and the Epic AP shop helper.
The local test used an unsaved seed with shop checks enabled. The bridge simulated server deliveries.

| Action | Observed |
|---|---|
| Buy the Enforcer with 2,610 bolts and no AP weapons | One `vendor:enforcer` check and one removal request. The player confirmed the weapon was absent. |
| Reopen and buy the Enforcer again | The native row was still buyable. A second removal dispatched and no new check appeared. The helper refunded 1,250 and the player confirmed 1,360 spendable bolts after reopening. |
| Send the Enforcer through `ap_receive` and replay the same receipt | The game confirmed weapon type 1006. The replay left the receipt index at 2, with one vendor check and two removals. |
| Buy the one-bolt Burst Pistol after that delivery | The helper removed the pistol and refunded one bolt. The player could equip the Enforcer and had no pistol. The vendor check count stayed at one. |
| Enable purchase locks and reopen the vendor | The Burst Pistol row showed NO AP CHECK and a padlock. Mr. Fungi returned to the normal price after the temporary unlock test. |
| Buy Shatterbomb with automatic locks running | One `vendor:shatterbomb` check. The helper dispatched the removal and the bridge locked the row about 0.1 seconds later. The player confirmed AP SENT with a padlock on reopening. The Enforcer and Mr. Fungi kept their original requirements. |

Still to verify with a server and saved progress are reconnects, reloads and rewards assigned to another player.

### Multiworld checklist

Session C needs its own seed, and DeathLink needs a second player on DeathLink (a second slot of any game, with its
own client) or the server's admin tools. Change the YAML to:

```yaml
"Ratchet & Clank: Rift Apart":
  shop_checks: true
  death_link: true
```

| # | Do | Should happen | Note |
|---|---|---|---|
| C1 | Check `/report` and open Ms. Zurkon's shop after the parade skip | Shop helper ready, Enforcer and Shatterbomb for sale if unowned | |
| C2 | Select each weapon in her shop | Its description reads `Reward: <item> → <player>` (or `(yours)`). The client's window also lists them each time her shop opens; `/shop` lists them too | |
| C3 | Buy the Enforcer on a seed where the reward is something else. Close the shop and check the wheel, inventory and `/report` | Pay 1,250, see one check, one removal dispatched, no Enforcer and no pending request. The assigned recipient gets the AP reward | |
| C3a | Reopen the shop and compare with `/shop` | Absent from `/shop`. The Enforcer row has a padlock and AP SENT. A repeat purchase, if allowed, costs zero net bolts after the refund and sends no check | |
| C3b | Receive one of her weapons you haven't bought (its item, or a first Progressive copy) | Her shop shows it with a tick, and the client has already sent its check (`/game` counts it) | |
| C3c | Receive an Enforcer after C3. Check the wheel and reload with saved AP progress | One real Enforcer remains, no extra check and no additional removal | |
| C3d | With no Burst Pistol, look at the one-bolt pistol if offered | Locked with NO AP CHECK. An accepted purchase gives no check and refunds the bolt. The weapon unlocks when AP delivers it | |
| C4 | Die (fall off a ledge) | The client says `DeathLink: Sending death to your friends...` once | |
| C5 | Kill the other DeathLink player | Ratchet dies (after respawning, if he had just died), `DeathLink: <name> died` shows, and the client says `Ratchet's HP is set to 0`. It does **not** send that death back | |
| C6 | `/report` | The `shop checks and DeathLink` section lists the purchase, your deaths and the DeathLink kill | |
| C7 | With `raritanium_checks`, collect Raritanium until `/game` passes 25 | `Archipelago: 25 Raritanium collected`, and the client sends a check. A Raritanium item from Archipelago doesn't move `/game`'s count | |

## Optional: Universal Tracker

Install [Universal Tracker](https://github.com/FarisTheAncient/Archipelago/releases), open it from the Launcher and
connect to the same slot. It should show the locations in logic, without needing your YAML. Note anything it shows
as in logic that you couldn't reach.

## Early ship test on Epic

On December 13, 2026, a disposable 0.4.5 profile had starting coordinates for Corson V,
Nefarious City and Scarstu. Nefarious City was at the Bazaar, Sargasso was inactive and
Scarstu's first mission was inactive. The following steps used temporary changes in the
running game. The release still expects the city to be completed first.

| Test | Observed result |
|---|---|
| Warp to `CHK_NEFCITY_SHIP`, enable travel and change destination flags | The landing pad remained empty, including after a same-planet flight. |
| Follow `CheckPlanetaryTravelAction` to the actor group containing `veh_escape_ship`, the prompt, jump trigger and planet menu. Activate that group. | The ship appeared and the X prompt reacted to proximity. X alone failed to board. |
| Inspect the jump trigger | Boarding checked `MIS_INTRO / OBJ_INTRO_PASSIVE_SHIFT`. The skip completed the mission without recording that objective. |
| On a jump in the boarding area, run the normal sequence after that check | The player confirmed X opened the native cockpit. Only Corson V appeared even with all ten level flags on. No second menu was needed. |
| Restore the original travel and level flags, then use RatchetRA's `prime_one` for `scarstu_1` | `MIS_ZURK_01_VISIT_01` became active. Scarstu appeared in the cockpit alongside Corson V. The city stayed active and Sargasso stayed inactive. |
| Select Scarstu in the cockpit | The game's menu selected `CHK_ZURK_00_DEFAULT`. The hub started `scarstu_1` and the game completed `OBJ_ZURK_01_GO_TO_ZURKONS`. Ratchet reached `CHK_ZURK_AREA_WEAP_CHECK`. The temporary boarding hook disabled itself on departure. |
| Reach the Gastropub | The meeting played with Rivet's lines on Ratchet. Clank was absent. The game completed `OBJ_ZURK_03_PUB_ZURKON_CINE`, started `OBJ_ZURK_03_PUB_POST_MEET_ZURKON_CINE` and opened the Bronze Cup. |
| Switch with `H.ensure_hero("rivet")` after the meeting | The player and a screenshot confirmed Rivet with Clank on her back. Verify dialogue on a fresh landing. The actor's internal name lagged behind the visible model in both directions. |
| Return before the first arena win | The weapons-check door stayed shut. A one-time signal to the `SetActorAction` whose Value was `weapons check door_open` moved the door's `SimpleMover` to its open target. Rivet walked out and boarded the real ship. |
| Fly to Corson V | `CHK_NEFCITY_START` loaded. The game showed Ratchet and Find Club Nefarious. Both missions stayed active at their previous objectives. Sargasso remained inactive. AP still showed one check and five receipts. |
| Inspect the return state | The hub cleared its current visit and enabled all ten level flags. Restoring `nefcity_1` and the pre-flight travel settings returned the level mask and travel flag to zero. Retest the bridge's automatic handling on a fresh run. |

This established an early round trip with manual interventions. The 0.4.6 bridge finds these actions
again on each load. Finish the arena and the city's scripted rifts, then repeat
the trips after reloading before changing generation rules. Never reuse
an actor handle from a previous scene. The ship and boarding nodes must be identified in each scene.

### Independent retest plan

1. Confirm `/ship` rejects a disconnected or stale slot. Try both shortcuts before and after
   completing Nefarious City. Wait at the pad and confirm one ship appears and the cockpit
   stays closed. Jump at the prompt, cancel and jump again. Expect one entry per jump.
   After city completion, confirm the bridge logs no ship activation or boarding signals.
2. Travel to Scarstu. Verify Rivet, Clank, the visit and held coordinates. Check the meeting,
   approach the closed door from the pub side and leave without finishing the cup.
3. Return by ship. Check Ratchet's model, city objective, active missions, level flags and AP receipts.
   Repeat with `/ship` from another planet. Reload and verify fresh handles.
4. Test the shop and recovery checklist. Compare the server's checked locations and indexed
   receipts with the HUD, inventory and save after reconnect. Never synthesize AP completion events
   on the live server for the purpose of declaring a playtest passed.

### Installed bridge retest on Epic, December 13

The 0.4.6 client and bridge reconnected to the existing private two-slot 0.4.5 world. Its server
had one checked location and five receipts. It did not include the new optional location sets.

| Test | Observed result |
|---|---|
| Native menu to Scarstu before the city finale | Rivet landed with Clank automatically. The meeting had already played on this profile. |
| Closed pub exit | Used debug positioning to approach from inside after the meeting. Reverse lookups could omit the door controls for tens of seconds. Following the setter's outgoing edge opened it in about 0.3 seconds on retest. |
| `/ship` from inside the pub | Returned to the native cockpit with Ratchet. The Bazaar and post-meeting objectives were still active. The city level mask was zero. |
| Repeat boarding | On Epic a physical USB DualSense reported L1 + R1 + L2 + R2 + Create together. That build opened the cockpit automatically after 65 frames. The current shortcut stops at the pad. |
| Add Sargasso, reload scripts, remove before visiting | Available state 1 displayed Outpost L51. The bridge reversed its own offer on removal. The native menu went back to Corson V and Scarstu. |
| Add Sargasso again and select it | The game started the mission from Available, played the introduction and reached `CHK_SARG_01_LEGACY_START_POSTCINE`. Rivet carried Clank. After a script reload, `/ship` returned Ratchet to the city without completing a visit. |
| Remove Sargasso after starting its story, then fly to the visible row | The hub refused the visit. The original return could leave the hero falling through the unloaded level. On retest the bridge waited for the landing, returned to the city pad, detected the failed placement and retried once. Ratchet stood on the pad without intervention. The Sargasso story stayed active. |
| Manual gear repairs | Repeated the Box Breaker and Enforcer add/remove cycle. General inventory went 2 → 3 → 2 and equipment went 0 → 1 → 0. The server gained no vendor checks. |

These tests used the actual ship menu to choose destinations. The test harness invoked the
game's cancel action when keyboard input was missed. No synthetic check was sent. Script
reloads do not cover a full restart of the game or a fresh playthrough.
The final audit was clean. The server still had one check and five receipts. The city level mask was zero.
Repeat the locked flight after completing the city and from a different origin. Watch for a delayed
arrival, an incorrect pilot or a second return after the first one succeeded.

### Inventory scan after a character change

Wait for the weapon scan to finish before judging a repair. On Epic, the first audit looked clean,
then a later scan counted an Enforcer in placeholder slot 5027 with zero XP and leftover ammo.
The same hero's equipment inventory held zero entries. The audit now discounts an unused slot
only when the bridge recorded a removal, no delivery or grant is present, the record matches
the weapon and the XP bytes are zero. The underlying record is left untouched. After the
correction, the same placeholder was still present, the audit reported no extra weapon
and the equipment count was zero. A manual grant produced weapon type 1010 and one live
equipment entry. Removing it brought the count back to zero without a vendor check.
During a rescan the audit can still show an older observation until the record is readable.

## Arrival audit across all 14 visits

The December 13 audit compared the active Epic checkpoint catalog with the 14 campaign visits.
All visit IDs, primary mission IDs and the listed checkpoints matched. Run
`python tools/audit_arrivals.py` with the game open and a seed loaded to repeat the read-only
comparison. It does not fly, restart a checkpoint or touch the save.

The distances below are straight lines between rounded checkpoint coordinates from Epic 3.630.1.0
level data. They measure separation in game units. They cannot establish whether a path is open.
The comparison point is a candidate for testing an interrupted visit, including intentional
post-mission pads. A large distance by itself never authorizes a warp.

| Visit | Opening compared with | Separation | What to check on a real flight |
|---|---|---:|---|
| `corson_intro` | Scripted parade | — | Take the wrench before the skip. No ship return during the intro. |
| `nefcity_1` | City start and ship pad | 107 | Early cockpit access is intentional. Verify the Bazaar route after returning. |
| `sargasso_1` | Crash site and factory pad | 691 | Observed mismatch. Verify the restart restores control, combat and the next objective. |
| `scarstu_1` | Default start and ship | 3 | Check the pub exit separately after the meeting. |
| `savali_1` | Start and first landing | 11 | Check the village objective before leaving the pad. |
| `blizar_1` | Destroyed and intact landing pads | Different areas | Confirm the destroyed dimension and first crystal. Similar coordinates can hide a wrong dimension. |
| `torren_1` | Registered start and landing | 0 | Both use the same catalog entry. Verify the first route into town. |
| `cordelion_1` | Landed and start | 0 | Verify the station entrance and first dimension change. |
| `scarstu_2` | Visit 02B landing and ship | 3 | Verify the second meeting is active. |
| `ardolis_1` | After the opening scene and start | 19 | Confirm the route to Pierre. |
| `sargasso_2` | Mining platform and factory pad | 300 | Verify the invasion encounter starts at the platform. Never send this visit to the crash site. |
| `savali_2` | Second start and first landing | 901 | Verify the Archives objective and route after regrouping. |
| `viceron_1` | Prison start and post-mission pad | 1,060 | Verify the first approach to the prison. Preserve the later pad after the rescue. |
| `finale` | Scripted Megalopolis arrival | — | Confirm no ship intervention during the finale. |

For comparison, the [Sargasso map](https://guides4gamers.com/ratchet-and-clank-rift-apart/maps/sargasso/)
marks two pads. The [Viceron collectible guide](https://ratchetandclank.fandom.com/wiki/Rift_Apart_gold_bolt_locations#Viceron)
describes a different landing area on return visits. The [Savali return walkthrough](https://www.gamepressure.com/ratchet-clank-rift-apart/archives-and-starting-the-machinery/z5e952)
starts with the route to the Archives. Confirm the [Blizar Prime dimension](https://ratchetandclank.fandom.com/wiki/Find_Phase_Quartz)
from the environment as well as the checkpoint name.

The [arrival tests](tests/test_arrivals.py) replay the opening, alternate landing and completed
visit for each row. The parade and finale stay scripted in all three cases. The tests supply the
active objective and stub out mission activation. They verify the bridge's recovery decisions,
not actual ship availability or traversal. Only the first Sargasso mismatch is confirmed in play.
The Clank puzzle is a second mission on that visit with no separate ship arrival.

For each unverified route, record `/stuck` at the first playable checkpoint, use `/ship` before
the first objective changes where possible, fly back and compare another snapshot. Verify movement,
enemies and the next objective. Repeat once after the story unlocks the normal ship. Keep each
reference with the observed result so that a correct landing is never treated as a softlock.

## Resuming a first visit

On the Epic debug slot an interrupted Sargasso opening landed at the factory pad near
`(150, 9.4, -330)` with `OBJ_SARG_01_START_POSTCINE` active. The corresponding playable
checkpoint is `CHK_SARG_01_LEGACY_START_POSTCINE` near `(443, 4.7, 296)`. The game can report
that checkpoint as loaded and still leave Rivet on the pad. Combat worked on one direct warp
and enemies ignored Rivet on another. Restarting from the pause menu before the warp reloaded
the factory pad. Restarting after reaching the opening reloaded the opening.

An Epic trace of pressing Yes showed a native reload request followed by the UI event.
Sending the UI event alone failed both during play and with the dialog open. The helper's
direct call at the opening produced a new hero, `CheckpointLoadedEvent` with hash 3018096480
and `SaveDataAppliedEvent`. The test retained one check, five receipts and zero deaths.
On the first flight a warp 0.87 seconds after touchdown followed by a restart while still on
the pad replayed the descent. The revised build waits 2.1 seconds and checks physical placement
again before requesting the restart.

The next Epic flight used the native flight command from the cockpit. That command skipped
the menu callback, so the test supplied its destination to the hub during the tunnel.
From arrival onward recovery ran automatically. The warp fired 2.11 seconds after touchdown.
The bridge saw Rivet clear the pad, then the helper reloaded the opening once. Rivet reached
`(443.1, 4.7, 295.8)`. A bot started a melee attack and hit, followed by the low health HUD.
The local test retained one check, five receipts and zero deaths.

Also verified on Epic after a full restart, the game briefly loaded the city before Sargasso.
The bridge restored the interrupted visit after confirming its active mission and hero.
At the city pad, an in-game scene scan returned no boarding volumes while the client could
list 211. The client supplied the missing candidates and the bridge verified the ship group
and activated the ship. Repeat with an ordinary controller flight and a slow load.

1. During the opening, use `/ship`, then fly back with coordinates. Wait at the pad until
   the descent finishes. Check the actual hero position after the checkpoint event.
2. On Epic, expect one native restart only after Rivet leaves the pad for the verified opening.
   Verify the checkpoint, hero position, controls and enemy behaviour. Save
   `/stuck` before any manual intervention. Check that deaths, receipts and AP checks stay unchanged.
3. Repeat after advancing the objective, after the first visit check and on a later visit.
   None should restart. Also test moving away and choosing another destination.

## Story checks

Use a new slot with the 0.4.8 client and bridge. Run `/story watch` after loading the save.
The first scan shows the full list. Later scans print changes every 20 seconds. Run `/story`
for a fresh list and `/story off` to stop. Only story locations in this slot count toward
the total. The optional Gastropub check, Battleplex wins, side activities and purchases stay separate.

| Test | Expected story checks |
|---|---|
| Let the parade skip finish after the wrench | `planet:corson_v` once. `story2:corson_v` waits for the final battle. |
| Fly to Scarstu early and enter the pub | No story check for landing or meeting Zurkon. Finishing the first mission checks `planet:scarstu`. |
| Reach the Bazaar, find the Science Bots, make the first Hurlshot traversal, drain the flooded room or rescue Pierre | Check only the corresponding `planet:` location. Mission completion independently awards `story2:`. |
| Finish Treasure Hunt, Find the Missing Chef, Help Trudi or a Battleplex cup | Only that activity checks. Visiting the planet, completing its story and winning a single arena challenge cannot substitute for the activity. |
| Complete Sargasso's first mission and the Clank puzzle in either order | Only `MIS_SARG_01_FIRST_VISIT` checks `planet:sargasso`. The puzzle is shown separately. |
| Finish the return visits to Scarstu, Sargasso and Savali | Each checks only its own `story2:` location. |
| Reload a completed visit or receive a duplicate event | The total stays the same. No second reward. |

Look for `complete` and `local + AP` on a finished row. A temporary `local only` can mean
the server has yet to acknowledge the check. An `AP only` row can follow a save rollback.
If `recheck` persists after another scan, record the mission ID, active objective, both check
states and the visit order. A native query failure shows `unverified`. The scan never
replays a completion, edits a mission or resends an item.

**December 13 results.** On Epic, a temporary read-only scan recognized all 15 story mission
IDs, including the Clank puzzle. The game and saved AP server state agreed on the parade
check and 18 open locations. Simulated completion events on an isolated AP server copy
confirmed all 19 story IDs with automatic release and collection disabled. The six legacy
side locations still had their assigned visit fallbacks with arena checks off. A second replay
with independent checks enabled verified 19 story and six side acknowledgements separately.
The installed 0.4.8 world generated a fresh two-player seed. Both slots received independent
triggers directly from slot data. All 22 changed locations across the two slots contained
non-progression items. Replaying the first slot against a local server confirmed all 25 IDs.
Epic recognized all six side mission IDs. The Bazaar objective sequence was seen live.
Confirm the remaining objective sequences and actual mission finishes in gameplay.

### Independent triggers in new slots

| Visit | First check | Second check |
|---|---|---|
| Nefarious City | `OBJ_NEFCITY_BAZAAR` | `MIS_NEFCITY_01` |
| Blizar Prime | `OBJ_BLIZAR_OSHA_DROID_SEARCH` | `MIS_BLIZAR` |
| Torren IV | `OBJ_MOL_SALVAGE_PIRATES_INVASION_SLINGSHOT_FIRST_USE` | `MIS_MOL_01_FIRST_VISIT` |
| Cordelion | `OBJ_CORD_DRAIN` | `MIS_CORD_01_FIRST_VISIT` |
| Ardolis | `OBJ_ARD_SAVE_PIERRE` | `MIS_ARD_01_FIRST_VISIT` |

The objective must report a non-skipped completion or become active, finish and yield to
another objective in the same mission. A reported skip cancels a pending check. Side checks
listen for the finished state of `MIS_ARD_BAR`, `MIS_BLIZAR_OPTIONAL_SURVEYOR`, `MIS_SARG_GEMQUEST`
and the three `MIS_ZURK_ARENA_*_CUP` missions. Optional individual challenge checks stay separate.

## Character by story visit

**Use the visit ID to pick the starting character.** The order below follows the original
story. Shuffled trips can arrive in a different order. Let the game handle switches within a
mission, including puzzles. A companion listed here is someone to look for during the visit,
not an instruction to equip them on landing.

The mission links go to the Ratchet & Clank Wiki. The [game script][script] identifies who
has control after each cutscene. [Glitch locations][glitch] distinguish required consoles from
optional ones.

| AP visit | Story objective | Starts as | Companion and changes of control |
|---|---|---|---|
| `corson_intro` | [Megalopolis parade][parade] | Ratchet | Clank is with Ratchet before they get separated. |
| `nefcity_1` | [Nefarious City][city] | Ratchet | Ratchet is alone. Glitch takes over at the console. |
| `sargasso_1` | [Reach the hideout][hideout] | Rivet | Clank travels with Rivet and is playable in the [factory anomaly][factory]. |
| `scarstu_1` | [Repair Clank's communicator][part] | Rivet | Clank should be present for the pub meeting. Rivet enters the arena. |
| `savali_1` | [Find the blueprints][blueprints] | Ratchet | Starts alone, meets Kit. Glitch handles the temple console. |
| `cordelion_1` | [Use the forge][forge] | Ratchet | With Kit. Glitch handles the station console. |
| `blizar_1` | [Find Phase Quartz][quartz] | Rivet | With Clank. He takes over for the mining hub anomaly. |
| `torren_1` | [Find the Fixer][fixer] | Rivet | With Clank throughout the Fixer mission. |
| `scarstu_2` | [Build the Dimensionator][build] | Rivet | Arrives with Clank. After the meeting, [Rivet teams up with Kit][rivet] against Dr. Nefarious. |
| `ardolis_1` | [Rescue Quantum][quantum] | Ratchet | Reunited with Clank. Optional Glitch console in the pirate trials. |
| `sargasso_2` | [Repel the invasion][invasion] | Rivet | With Kit. Kit handles the anomaly. Rivet flies Trudi. |
| `savali_2` | [Recover the map][map] | Ratchet | Ratchet and Clank at the Archives → Rivet and Kit on the flagship → Ratchet back on Savali → Clank in the anomaly. Optional Glitch console. |
| `viceron_1` | [Zordoom Prison][prison] | Rivet | Starts alone. Clank joins after Rivet frees him. |
| `finale` | [Megalopolis showdown][emperor] | Ratchet | Ratchet and Clank in the streets → Rivet on Trudi and against the suit → Ratchet inside the suit → Rivet against the Emperor. |

### Where order matters

- After the first pub visit, Ratchet follows **Savali → Cordelion** and Rivet follows
  **Blizar Prime → Torren IV**. Either branch can start first. [Both lead to the second
  pub meeting][build]. Then Ardolis and the Sargasso return can happen in either order
  before the [Savali return][map]. These are vanilla story dependencies. See the
  [AP rules](worlds/rac_rift_apart/regions.py) for what a shuffled seed requires.
- After Ardolis and the Sargasso return, [either character can select Scarstu][script] to
  trigger the regroup cutscene. Record who opened the map, then check for **Ratchet** when
  play resumes on Savali. This transition has no separate AP visit.
- After Viceron, **Rivet** talks to Quantum at [Zurkie's][plan]. This scene has no separate
  AP visit. `finale` begins at `CHK_MEGA_FINALE_START` in Megalopolis with **Ratchet**.
  Test both sides of the flight before changing either character.

### Epic verification

The [bridge](lua/20_ap_bridge.lua) corrects `scarstu_1` on the AP seed's copy of RatchetRA's
visit plan. [World generation](tools/build_data.py) reads the same `A.VISIT_HEROES` override.
The [Lua test](tests/test_lua_bridge.py) checks all 14 entry requests against the catalog
and generated data. Only the following visits have live observations so far.

- `corson_intro` — Ratchet in the parade. Repeat the idle test with the new wrench guard.
- `nefcity_1` — Ratchet on return from Scarstu and Sargasso.
- `sargasso_1` — Rivet with Clank after the arrival cinematic.
- `scarstu_1` — Rivet with Clank on a repeat landing. The initial mismatch played Rivet's
  voice from Ratchet with Clank missing. Recheck the first meeting on a fresh slot.

For each first arrival, return and reload, record the visit ID, active objective, visible
character, companion and speaking character. On `savali_2` and `finale`, also reload during
Rivet's section and check that the hub leaves her in control.

[parade]: https://ratchetandclank.fandom.com/wiki/Navigate_the_Parade_Route
[city]: https://ratchetandclank.fandom.com/wiki/Find_Clank
[hideout]: https://ratchetandclank.fandom.com/wiki/Take_Clank_to_Rivet%27s_Hideout
[factory]: https://ratchetandclank.fandom.com/wiki/Investigate_the_Dimensional_Anomaly
[part]: https://ratchetandclank.fandom.com/wiki/Locate_the_Part_to_Repair_Clank
[blueprints]: https://ratchetandclank.fandom.com/wiki/Find_the_Dimensionator_Blueprints
[forge]: https://ratchetandclank.fandom.com/wiki/Forge_the_Dimensionator
[quartz]: https://ratchetandclank.fandom.com/wiki/Find_Phase_Quartz
[fixer]: https://ratchetandclank.fandom.com/wiki/Mend_the_Broken_Phase_Quartz
[build]: https://ratchetandclank.fandom.com/wiki/Build_the_Dimensionator
[rivet]: https://ratchetandclank.fandom.com/wiki/Rivet
[quantum]: https://ratchetandclank.fandom.com/wiki/Rescue_Captain_Quantum
[invasion]: https://ratchetandclank.fandom.com/wiki/Stop_the_Emperor%27s_Invasion
[map]: https://ratchetandclank.fandom.com/wiki/Find_the_Dimensional_Map_Before_the_Emperor
[prison]: https://ratchetandclank.fandom.com/wiki/Rescue_Everyone_from_Zordoom_Prison
[plan]: https://ratchetandclank.fandom.com/wiki/Plan_the_Final_Assault
[emperor]: https://ratchetandclank.fandom.com/wiki/Defeat_the_Emperor
[script]: https://ratchetandclank.fandom.com/wiki/Rift_Apart_script
[glitch]: https://www.powerpyx.com/ratchet-clank-rift-apart-all-glitch-challenge-locations/

## Optional: research for later features

These need rivet_hook's `tools/rivetctl.py` (in its repository), run while the game is open:

- **Trophies:** run `python tools/rivetctl.py event.watch SetTrophyProgressEvent on`, play until a trophy's progress
  moves (or one unlocks), then save the output of `python tools/rivetctl.py event.captures`. Note whether you had
  already unlocked that trophy on your account.

## What to send back

- This checklist with your notes (a copy of the tables is fine).
- Every `RiftApart_report_*.txt` from Archipelago's `logs` folder.
- `rivet.log` from each game session (copied before restarting the game).
- The client's log from Archipelago's `logs` folder.
- The YAMLs, and which store your game is from (Steam or Epic Games Store) with its version, if they differ from the
  ones above.

The logs and reports hold no account details: they name the seed, your slot's number and options, and what the game
reported.
