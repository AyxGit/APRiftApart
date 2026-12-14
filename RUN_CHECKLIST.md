# December 12 multiworld checklist

The run used bridge 0.4.0. I compared its client log, generated slot options and saved RatchetRA state with the
current project and the [December 13 Epic tests](PLAYTEST.md#epic-shop-results-on-2026-12-13). Checked boxes
cover only the result stated. An open box can mean a live retest is still needed.
For the shorter first-session checklist, see [First playtest with friends](TODO.md#first-playtest-with-friends).

## Planet shuffle · highest priority

- [x] Map the current 10 destinations and 14 visits. The [world rules](worlds/rac_rift_apart/regions.py)
  and [visit data](worlds/rac_rift_apart/data.py) define which trips can open.
- [x] Force planet shuffle on for AP seeds. The old save was on Sargasso with no Sargasso coordinates.
  The current bridge enforces shuffle, including after restore. The Epic test reached the hub after the wrench.
- [x] Start a fresh two-slot Epic run with zero extra coordinates on December 13 (0.4.5). Corson V's first
  check sent Sargasso to the other slot. The local hub offered Nefarious City and Scarstu, with no Sargasso.
- [x] [Reach Scarstu before finishing Nefarious City on Epic](PLAYTEST.md#early-ship-test-on-epic).
  The ship and boarding fix ran in memory on a test profile. Activating Scarstu's first mission put it on
  the native menu with Sargasso still locked. The flight reached playable Scarstu with one AP check and
  five receipts. The generated world's rules still require the city.
- [x] Trigger the pub meeting, switch to Rivet with Clank, open the blocked exit once and fly back.
  Ratchet returned with Find Club Nefarious. Both missions stayed active. See the [visit table](PLAYTEST.md#character-by-story-visit).
- [x] Repeat on the installed bridge. Native flight from Corson V landed with Rivet and Clank.
  With debug positioning inside the pub, the installed fix moved the closed door to its open
  target. That build of `/ship` returned to Ratchet in the cockpit with the Bazaar still active and
  level bits zero. The [current shortcuts](#ship-and-landing-recovery) stop at the pad.
- [x] Compare all 14 starting characters with the [mission catalog](PLAYTEST.md#character-by-story-visit)
  and test each hero request in the Lua harness against the generated AP world.
- [x] Compare all 14 visits with the live Epic checkpoint catalog and replay 42 landing
  scenarios. See the [arrival audit](PLAYTEST.md#arrival-audit-across-all-14-visits).
- [ ] Test Viceron's first return before the rescue, Sargasso's invasion platform, the
  Savali return and Blizar's destroyed dimension. Verify the next objective and combat.
- [x] Walk through the automatic exit after the first meeting without an arena win.
  The [Epic 0.4.8 test](PLAYTEST.md#epic-048-city-round-trip) sent one pub check.
- [ ] Check the dialogue against the normal first Scarstu landing.
- [ ] Verify the remaining ten visits on Epic. Prioritize the partner change at the second pub visit,
  Rivet's solo arrival on Viceron and reloads during the character switches on Savali and in the finale.
- [ ] Complete the early Scarstu visit, finish the city and verify both stories
  after a reload. Check the Phantom Dash requirement and the player's ability to leave each planet
  before changing the generation rules.
- [x] Replay the ship and automatic story arrivals in the [Lua tests](tests/test_repairs.py) after loading
  saves with absent, manually added, removed and AP-delivered coordinates. The hub scheduled a return
  without access and selected the first Sargasso visit with access. On a separate server copy, checking
  the real placement twice gave one receipt. The unlock survived a companion reload in the test harness.
- [x] [Hide Savali and Blizar Prime for one Epic boarding](PLAYTEST.md#epic-cockpit-after-scarstu).
  The other three rows remained. Restoring the flags preserved both objectives and AP counts.
- [x] Confirm the automatic Epic filter after the first Scarstu mission. With only
  starting coordinates, both the player and the on-screen list confirmed two rows.
- [ ] Retest the automatic Epic filter after a coordinate delivery, a reload and a reconnect.
  Check the route selected by controller and mouse. Verify the fallback on Steam.
- [x] [Finish the city without Sargasso coordinates](PLAYTEST.md#epic-city-finale-and-locked-sargasso).
  The automatic trip returned Ratchet to the city after a fall. No death or Sargasso check.
- [ ] Verify the revised return after the intro with no fall. Receive the coordinates, fly back,
  save, reload and reconnect. Repeat with access before the city finale. Record the menu and `/game`.
- [ ] Decide whether Scarstu should also be shuffled. The current design always gives three coordinate items.
  Randomizing the opening sequence further would change the world rules.

| Stage | What should open |
|---|---|
| Opening | Corson V and Nefarious City. The parade can end after the wrench. |
| After Nefarious City | Scarstu Debris Field is the third starting coordinate. It is distinct from Sargasso. |
| As coordinates arrive | Sargasso, Savali, Blizar Prime, Torren IV, Cordelion and Ardolis. New worlds expect Hoverboots for Torren IV and Ardolis in logic. |
| Return visits | Scarstu, Sargasso and Savali each require their first visit. |
| Viceron | Its coordinates plus Phantom Dash from Nefarious City and Hurlshot from Torren IV. |
| Final battle on Corson V | Complete the other 13 visits for the Emperor Nefarious goal. |

## Ship and landing recovery

- [x] Confirm a physical USB DualSense triggers the ship shortcut with L1 + R1 + L2 + R2 + Create.
- [x] Make both shortcuts stop at the city pad. [Automated tests](tests/test_travel.py) cover a
  delayed boarding trigger, a fresh jump, a story unlock during the warp and a late client reply.
  After city completion the shortcut sends no ship activation or boarding signal.
- [x] Reload the updated scripts on Epic beside the early city ship. The client supplied the scene
  data and the bridge logged one activation with no automatic boarding. Ratchet's position, the
  Bazaar objective, one check and five receipts stayed unchanged. No shortcut was pressed in this test.
- [x] **Before the city finale**, try `/ship` and the controller shortcut on Epic. Both stopped at
  one ship with a closed cockpit. A jump, cancel and second jump worked after each shortcut.
- [ ] Retest courtyard combat after returning early. A native checkpoint restart restored attacks
  in the first 0.4.8 run. Confirm the cause before automating a reload.
- [ ] **After the natural ship unlock**, repeat both shortcuts. Confirm one ship, normal boarding
  and no bridge activation or boarding signals. Repeat after a save reload.
- [x] Capture a live Sargasso incident with `tools/stuck.py` and read the same reference back.
  The harness also rejected stale references, movement and ambiguous checkpoint matches.
- [x] After a full Epic restart, restore the interrupted Sargasso visit despite the city loading first.
  Recover the city ship when the in-game scan returns no boarding triggers.
- [x] Verify the [Sargasso checkpoint restart](PLAYTEST.md#resuming-a-first-visit) on Epic. The test
  supplied the destination during the flight. Recovery then ran automatically, starting 2.11 seconds
  after touchdown. An enemy attacked and hit Rivet. Deaths, checks and receipts stayed unchanged.
- [ ] Repeat the Sargasso flight using the controller and native menu throughout. Verify one restart
  at the opening and working combat. Advance the objective and return again without a correction.
- [ ] Verify the manual checkpoint restart on Steam.

## Collectibles and softlocks

- [x] Keep progression off the left and right Blizon Crystals on Blizar Prime's three parallel rails.
  Neither crystal is a location in 0.4.5. The workbook's row labels are reference notes only.
- [ ] Before adding either rail crystal to progression, verify both sides can be revisited on PC after
  the checkpoint advances, after leaving the planet and after reloading the save. Record each pickup
  event separately and match it to the physical rail.

## Weapons and levels

- [x] Make the Burst Pistol a shuffled item. The first Progressive copy now grants it even after the parade skip.
  Automated tests cover ordinary and progressive copies. The first copy unlocks the weapon. Level checks start at 2.
- [x] Prevent the 5,400-frame parade timeout from skipping the wrench in AP. The bridge test waits
  5,700 frames before the real pickup objective and confirms the hub still starts after release.
- [ ] Repeat the idle test on a fresh profile. The earlier live run needed a manual Wrench grant.
- [x] Start with zero random weapons and a Progressive Burst Pistol. The local server reconnect
  retained one usable pistol, level 1 and one receipt. A stale shop label followed a script reload.
- [x] On a full Epic restart the player saw Burst Pistol on the wheel. The client retained
  15 shop previews and the stale lock warning cleared.
- [ ] Verify the full multiworld shop preview text in both players' game menus.
- [x] Change the XP cap to hold XP at the start of the capped level. The old save recorded one Progressive
  Burst Pistol, level 2 seen, level 1 allowed and no weapon level check.
- [x] Verify the mixed loadout on Epic. The capped pistol returned to zero and the Enforcer
  kept its XP. The Enforcer's one level 2 check awarded Progressive RYNO 8.
- [ ] Verify the cap during a reload. One copy accumulated 12,846 XP during the courtyard
  reload before the lock restored zero. Try to reach level 2 before and after a load.
  See [A5–A7](PLAYTEST.md#session-a-progressive-weapons-level-checks-multipliers).
- [x] Confirm Hero Level 2 sent. The December 12 client log at 23:22:59 records 1,000 Bolts from that
  location. The save contains `herolevel:2`.
- [x] Confirm Hero Level 3 during the Epic arena test. The bridge recorded `herolevel:3` once.
  The server went from 10 to 11 checks and sent 5,000 Bolts to Relay. Arena wins stayed at zero.
- [x] Confirm Hero Levels 4 and 5 on Ardolis. Level 4 sent Robot Pirate Chest to Ayxia.
  Level 5 sent 10,000 Bolts to Relay, independently of the first Ardolis story check.
- [ ] Repeat for Hero Level 6 and higher. The slot enabled 19 hero checks and weapon checks through level 5.
  Compare the HUD, `/report` and server list when a check seems missing.

## Story, gadgets and DeathLink

- [x] The December 12 run sent four story checks from the first two destinations. The old bridge could
  award the second Corson V check early. In 0.4.7 that check requires the finale.
- [x] [Isolate the story checks](PLAYTEST.md#story-checks) and compare the game, local save and AP.
  Epic recognized 15 mission IDs. A replay with simulated events confirmed 19 story checks across 14 visits.
- [x] Replay the five independent objectives and six side missions on an isolated server. All 25
  story and side checks agreed across the bridge, client and server with automatic collection disabled.
- [x] Generate a fresh two-player 0.4.8 seed. Both slots used independent triggers and all 22 changed
  locations held non-progression items. Epic recognized the six side mission IDs and reported the
  Bazaar objective sequence. See [story checks](PLAYTEST.md#story-checks).
- [ ] Use `/story watch` as visits come up in play. Confirm both Sargasso visits, five early objectives,
  all six side activities and the finale. Investigate any mismatch that persists across scans.
- [ ] Identify missing bosses and story objectives from `/report` and map them to their visits. See
  [objective tracking](TODO.md#boss-fights-and-story-objectives-about-8-or-dozens).
- [x] Identify the Glitch message. At 23:50:01 the server awarded Glitch from Corson V's second story mission.
  The saved delivery was still queued. The message alone does not prove which copy the mission used.
- [x] On December 13 the 0.4.5 slot started with both gadget receipts. Both deliveries were pending
  after the parade. After the round trip the game reported both Hoverboots and Map-O-Matic owned.
- [x] Test all four combinations of starting or shuffling the two gadgets and restore older tracker slots.
- [x] Land on [early Ardolis](PLAYTEST.md#epic-early-ardolis) as Ratchet with neither gadget.
  No arrival check fired. The route through the pirate caves to the barracks opened.
- [x] Cross the barracks boost ramp without Hoverboots using precise movement. Confirm the
  rescue objective starts on the docks with both Ardolis story locations still open.
- [x] Confirm the first Ardolis story check after clearing the docks and before using
  the crank. Hero Level 5 and this check each sent 10,000 Bolts to Relay.
- [x] After freeing Pierre, use `/ship`, fly back to Ardolis and take the landing
  area's warp pad to the docks without Hoverboots. Verify the active objective,
  checks, receipts and death count stay unchanged.
- [ ] Verify glide and partner interactions on this route. The active Clank actor stayed behind.
- [ ] On a fresh seed with the gadgets shuffled, test the physical pickups on Savali and Ardolis before
  AP delivery. Verify each item stays usable after AP delivery and after changing character.
- [x] Identify the Phantom's free Omniglove upgrade with no AP receipt. Confirm wall panels work.
- [x] Confirm Dash disappeared after assisted removal. One AP receipt restored Dash and wall-running
  and the upgrade survived a checkpoint reload.
- [ ] Test automatic removal with `require_omniglove` on. Check Dash and wall panels before
  delivery, Swingshot, Rift Tether, the early ship, reloads and the rest of the city.
- [x] Replay the pub meeting and 15 distinct arena wins in automated tests. Replays, incomplete attempts
  and opening the menu give no extra checks. Verify the two settings independently.
- [x] With both options enabled on Epic, the Gastropub meeting paid 50 Raritanium once.
  Losing A1 changed deaths from two to three and left totals at 10 checks and 13 receipts.
- [x] Win A1 after the loss on Epic. The server awarded 1,000 Bolts for Distinct Win 1.
  The separate Robot Pirate Boots location paid 5,000 Bolts first. A2 started automatically.
  No cup or Scarstu completion check fired. Totals reached 13 checks and 15 receipts.
- [x] A2 paid 2,500 Bolts for Distinct Win 2 on Epic. Totals reached 14 checks and 16 receipts.
- [x] Replay A2 successfully on Epic. The game reported `IsReplay=true` and `EndReason=0`.
  A1 and A2 remained the only wins. Totals stayed at 14 checks and 16 receipts.
- [ ] Confirm each cup. Compare `/report` and the server after reconnecting.
- [x] Confirm the A1 armor bug on Epic. The player kept Robot Pirate Boots. The game reported
  ownership without a receipt. The helper was on and recorded zero armor grant calls.
- [x] Simulate the Epic APB1 pickup guard offline and check the installed build against the Epic game files.
- [x] Confirm Hero Level 4 paid Robot Pirate Chest in the live room. Native ownership
  persisted after a reload and did not check the chest's location.
- [x] Verify the [Robot Mask](PLAYTEST.md#robot-disguise-pickup-test) on a fresh Epic profile.
  It stayed locked until the simulated Relay check and survived a checkpoint restart afterward.
- [ ] Retest the automatic payout with weapon retries paused. Repeat with the Robot Disguise
  chest and boots and with a delivery before the pickup.
- [x] [Verify APB1 on a fresh A1 win](PLAYTEST.md#epic-arena-and-armor). The counter rose
  once, the boots stayed locked and the server accepted both checks.
- [x] Receive the boots after A2. The helper disarmed and the local check count stayed at 13.
- [ ] Test AP delivery before A1, a loss with APB1, a replay and a checkpoint reload.
- [ ] Prevent free story gadgets and other standard pickups. Test Glitch with its AP item withheld, finish
  the required hack, then check inventory after leaving and reloading. Verify that a later AP copy works once.
  Repeat per gadget and for non-shop weapons. Preserve required story abilities.
- [x] Confirm ordinary DeathLink traffic in both directions in the old client log.
- [x] Enter the first Glitch hack without the item. Compare internal health to the HUD and
  verify Skip Puzzle left the death count unchanged. A full clear still needs a test.
- [ ] Fail a Glitch hacking minigame with another DeathLink player connected. Verify one outgoing death,
  one remote death and no echo. Also check a puzzle reset without dying.

## Shop and payout

- [x] Prevent the shop from also granting the purchased weapon with `shop_checks` on. Epic tests confirmed
  Enforcer removal, a repeat refund, later AP delivery and Shatterbomb's **AP SENT** padlock.
  The one-bolt Burst Pistol showed **NO AP CHECK** and a padlock.
- [ ] Verify those locks after a planet transition, a save reload and a server reconnect.
- [ ] Retest the 2,500 Bolts awarded at Topiary Sprinkler at 23:53:33. Receipt 15 remained in the saved
  currency queue. Record the balance before purchase, after paying, after closing and reopening, and after
  reconnecting. Expect the starting balance minus the price plus 2,500 exactly once. A display delay is possible.
- [x] Include outstanding currency payouts in `/report`. The helper waits for pending equipment deliveries
  before paying currency. Check for `ap:15` on that old run. Do not issue extra bolts just for a stale display.

## Multiworld messages and softlock recovery · 0.4.5

- [x] Show **Sent [item] to [player]** and **Received [item] from [player]**. Tests simulate seven slots
  with different item names, aliases, a self-found item, a duplicate packet and a shop visit.
- [x] Keep the **Omega ready – 20 weapons found** inventory diagnostic in the log. An upgrade still
  gets its own notification. The diagnostic did not mean that the run unlocked 20 weapons.
- [x] Add `/audit`, single-item receipt matching and manual grants/removals for coordinates, gadgets and
  base weapons. The [recovery guide](worlds/rac_rift_apart/docs/setup_en.md#local-save-repairs) lists limits.
  Automated tests cover backup, cancellation, reconnect, stale previews, a refused removal and a later AP reward.
- [x] Test `/repair add Sargasso`, `/repair remove Sargasso` and preview cancellation in Nefarious City.
  The live hub gained and lost the visit, the HUD announced the unlock and each apply created a backup.
  The server and client restarted with the same one check and five receipts. Sargasso stayed closed.
- [x] On Epic, add Sargasso, reload scripts, verify its native cockpit entry, remove the
  coordinates before flying and verify the entry disappears. Both actions made local backups.
- [x] Start Sargasso before the city finale and return via `/ship`. Remove its coordinates and select
  its still-visible row. The hub rejected the flight and recovered Ratchet on the city pad with
  the original one check and five receipts. See the [installed bridge test](PLAYTEST.md#installed-bridge-retest-on-epic-december-13).
- [ ] Repeat the locked Sargasso flight after a full game restart. Confirm the return to the city pad
  with the same active mission, checks and receipts.
- [x] Add and remove Box Breaker and Enforcer in the city twice. The native counts returned to
  two general items and zero weapons. The audit was clean and the server gained no vendor checks.
- [x] [Verify the Enforcer audit after a character change](PLAYTEST.md#inventory-scan-after-a-character-change).
  Leftover ammo in a confirmed empty slot no longer counts as ownership. Granting the Enforcer
  produced one live entry and removing it returned the count to zero.
- [ ] Check the wheel and inventory screens visually after each change.
- [ ] Confirm the real HUD timing, payout and backup recovery with another player.

## Setup

- [x] Integrate the save companion into the AP client. `/companion` shows its state. The native helper
  loads with the game. The separate companion window is no longer needed.
- [ ] During the group session, verify a cross-game send, a receipt,
  a self-found item and a reconnect. Keep the client log, `/report` and `rivet.log` before restarting.
