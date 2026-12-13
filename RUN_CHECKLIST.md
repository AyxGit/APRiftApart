# December 12 multiworld checklist

The run used bridge 0.4.0. I compared its client log, generated slot options and saved RatchetRA state with the
current project and the [December 13 Epic tests](PLAYTEST.md#epic-shop-results-on-2026-12-13). Checked boxes
cover only the result stated. An open box can mean a live retest is still needed.

## Planet shuffle · highest priority

- [x] Map the current 10 destinations and 14 visits. The [world rules](worlds/rac_rift_apart/regions.py)
  and [visit data](worlds/rac_rift_apart/data.py) define which trips can open.
- [x] Force planet shuffle on for AP seeds. The old save was on Sargasso with no Sargasso coordinates.
  The current bridge enforces shuffle, including after restore. The Epic test reached the hub after the wrench.
- [ ] Verify travel on a fresh hosted seed. Use zero extra starting coordinates. Before receiving Sargasso,
  try flying there. Then receive its coordinates, fly there, save, reconnect and confirm the same access.
  Repeat with an out-of-order destination. Record the ship menu and `/game` at each step.
- [ ] Decide whether Scarstu should also be shuffled. The current design always gives three coordinate items.
  Randomizing the opening sequence further would change the world rules.

| Stage | What should open |
|---|---|
| Opening | Corson V and Nefarious City. The parade can end after the wrench. |
| After Nefarious City | Scarstu Debris Field is the third starting coordinate. It is distinct from Sargasso. |
| As coordinates arrive | Sargasso, Savali, Blizar Prime, Torren IV, Cordelion and Ardolis. Hoverboots and Map-O-Matic start in the slot. |
| Return visits | Scarstu, Sargasso and Savali each require their first visit. |
| Viceron | Its coordinates plus Phantom Dash from Nefarious City and Hurlshot from Torren IV. |
| Final battle on Corson V | Complete the other 13 visits for the Emperor Nefarious goal. |

## Weapons and levels

- [x] Make the Burst Pistol a shuffled item. The first Progressive copy now grants it even after the parade skip.
  Automated tests cover ordinary and progressive copies. The first copy unlocks the weapon. Level checks start at 2.
- [ ] Retest the first gun in a hosted seed. Start with zero weapons, receive one Progressive Burst Pistol,
  then reconnect. Expect one usable pistol, level 1 and no duplicate. See [the pistol test](PLAYTEST.md#burst-pistol-after-the-parade-skip).
- [x] Change the XP cap to hold XP at the start of the capped level. The old save recorded one Progressive
  Burst Pistol, level 2 seen, level 1 allowed and no weapon level check.
- [ ] Verify the cap in combat. With one copy, try to reach level 2 before and after a load. With a second
  copy, earn XP again. Confirm exactly one weapon level 2 check on the server. See [A5–A7](PLAYTEST.md#session-a-progressive-weapons-level-checks-multipliers).
- [x] Confirm Hero Level 2 sent. The December 12 client log at 23:22:59 records 1,000 Bolts from that
  location. The save contains `herolevel:2`.
- [ ] Repeat for Hero Level 3 and higher. The slot enabled 19 hero checks and weapon checks through level 5.
  Compare the HUD, `/report` and server list when a check seems missing.

## Story, gadgets and DeathLink

- [x] Confirm four story checks from the first two destinations. The current pool has 19 story locations,
  ten first missions and nine second missions. A recorded objective does not automatically send a check.
- [ ] Identify missing bosses and story objectives from `/report` and map them to their visits. See
  [objective tracking](TODO.md#boss-fights-and-story-objectives-about-8-or-dozens).
- [x] Identify the Glitch message. At 23:50:01 the server awarded Glitch from Corson V's second story mission.
  The saved delivery was still queued. The message alone does not prove which copy the mission used.
- [ ] Prevent free story gadgets and other standard pickups. Test Glitch with its AP item withheld, finish
  the required hack, then check inventory after leaving and reloading. Verify that a later AP copy works once.
  Repeat per gadget and for non-shop weapons. Preserve required story abilities.
- [x] Confirm ordinary DeathLink traffic in both directions in the old client log.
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
- [ ] On a disposable save, preview and cancel once. Then add Sargasso, open the ship menu and remove it
  from another planet. Confirm unrelated locations and AP receipts stay unchanged after reloading.
- [ ] Away from a required mission, try a gadget and an unowned base weapon. Verify the wheel and inventory
  after each change, then restore the original state. Confirm no automatic vendor checks in the server log.
- [ ] Confirm the real HUD timing, payout and backup recovery with another player before the group run.

## Setup

- [x] Integrate the save companion into the AP client. `/companion` shows its state. The native helper
  loads with the game. The separate companion window is no longer needed.
- [ ] Test the final build with another player before the group run. Verify a cross-game send, a receipt,
  a self-found item and a reconnect. Keep the client log, `/report` and `rivet.log` before restarting.
