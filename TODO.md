# TODO: checks that need more readings from the game

The [run checklist](RUN_CHECKLIST.md) tracks playtest results on PC 3.630.1.0. Checked items here
cover the stated implementation or test. Live verification has its own boxes.

## First playtest with friends

Focus on two Epic armor rewards. Local repairs cannot remove an armor piece once the game grants it.

- [x] [Robot Mask](PLAYTEST.md#robot-disguise-pickup-test) — Confirm the pod withholds
  the mask across a checkpoint restart. Verify a single check and the shuffled helmet,
  then receive the mask from the other slot and keep it across another restart.
- [ ] Repeat a physical pickup on the updated bridge. The first live pod needed a manual
  resume after starting weapon retries paused the armor reader.
- [x] [Robot Pirate Boots](PLAYTEST.md#epic-arena-and-armor) — Win A1 with the boots withheld.
  Confirm one intercepted pickup, one armor check and one distinct win. Verify A2 starts.
- [x] Verify the boots stay locked through A2 and that delivery from Relay unlocks
  them without another check.
- [ ] Verify the delivered boots survive a reload. Check that replaying A1 duplicates neither reward.

If either original reward leaks through, use `armor_pods: false` when generating the friends' room.

### If someone gets stuck

For a bad landing, run `/stuck` before moving and save the reference. For a blocked route in
normal gameplay, try `/ship` once the hub is available. For missing gear, check `/audit` and
wait for pending deliveries. Follow the [local repair guide](worlds/rac_rift_apart/docs/setup_en.md#local-save-repairs)
to preview a single change and verify the backup. Repairs cannot rewind missions. An extra
server grant can leave a duplicate when the placed item arrives.

## Follow-up testing

- [ ] Add a `skip_parade` option. Keep the current skip as the default. With it off,
  let the prologue reach Nefarious City naturally, keep the Burst Pistol shuffled and
  start the hub once. Record the first Nefarious fight and other opening objectives
  before adding checks. Exclude any skipped objectives from generation.
- [ ] Add optional traps with a configurable share of filler. Keep traps off by default.
  Try short, reversible effects and defer them during menus, cutscenes, travel and loads.
  Test that a reconnect cannot trigger a trap twice.

Use the group session to check sends in both directions, reconnects, shop previews and the
selected goal as they come up. A full practice campaign is optional. Record any missing
checks with `/report`. Glitch DeathLink and Steam armor pickups still need live testing.

### Implementation and playtest status

- [x] Separate the [player setup guide](worlds/rac_rift_apart/docs/setup_en.md) and
  [development notes](DEVELOPMENT.md) from the README. Include an AI disclosure and test the example YAML.
- [x] Verify the configured Bolt, weapon XP and hero XP multipliers on the loaded Epic economy records.
- [x] Observe a capped pistol and an uncapped Enforcer in one fight. Confirm the Enforcer
  kept its XP and sent exactly one level 2 check. See the [Epic retest](PLAYTEST.md#epic-mixed-weapon-retest).
- [x] Recover the [padded Enforcer slot on Ardolis](PLAYTEST.md#epic-early-ardolis). Verify
  the actual XP correction, then distinguish the clean slot after a reload.
- [ ] Compare actual earnings at normal and boosted rates. Close the XP gap while the
  inventory rebuilds after a load. Setting both weapon rates to zero still allowed gains.
- [x] Observe the [locked automatic trip](PLAYTEST.md#epic-city-finale-and-locked-sargasso).
  The hub recovered after a fall. Keep the return out of the opening cinematic in Lua tests.
- [ ] Retest the return in game, then repeat with coordinates. Test reconnects, character
  changes and a resumed city mission before relying on early travel in generation.
- [x] Trigger one Omniglove removal manually and restore Dash and wall-running with a real AP delivery.
- [x] Add a guard for the physical Robot Pirate Boots pickup on Epic. Exercise the helper
  offline and verify independent armor and arena checks in Lua.
- [ ] Repeat the armor tests with the Robot Disguise chest and boots, an early AP receipt
  and the Steam pickup path.
- [ ] Verify automatic removal at the Phantom scene. Withhold Glitch, Hoverboots and Map-O-Matic in separate live tests.
  Check for early grants, a usable exit, delivery and successful reload.

Later work includes pause-menu controls for DeathLink, ship travel and multipliers, additional
arena unlocks and separate tracking for buying a Raritanium upgrade and receiving its effect.

## Ship and planet shuffle

- [x] Make the early city ship and Gastropub exit available on the installed Epic bridge.
  Reach Scarstu and return as Ratchet with the city story still active.
- [x] [Hide the extra routes after Scarstu](PLAYTEST.md#epic-cockpit-after-scarstu) in a temporary
  Epic test. Verify the automatic filter and coordinate changes in the Lua harness.
- [x] Confirm automatic filtering after the Epic Scarstu story. With only starting
  coordinates, the cockpit showed Corson V and Scarstu.
- [ ] Test a new coordinate delivery on Epic. Check the Steam layout.
- [x] Change `/ship` and the controller shortcut to stop at the pad. Validate the ship separately
  from the boarding trigger. [Tests](tests/test_travel.py) cover manual boarding before the unlock
  and leaving the story ship alone afterward.
- [x] Audit [all 14 arrivals](PLAYTEST.md#arrival-audit-across-all-14-visits) and replay 42 scenarios.
  Confirm the interrupted Sargasso opening on Epic, including enemy attacks after recovery.
- [ ] Run the [before and after unlock tests](RUN_CHECKLIST.md#ship-and-landing-recovery) on Epic,
  then verify the Sargasso controller flight and Steam fallback.
- [ ] Finish the [out-of-order travel tests](RUN_CHECKLIST.md#planet-shuffle--highest-priority)
  before changing generation rules. Check the first Scarstu meeting, the pub exit, both stories
  after reload and the unverified return routes.

## Capturing evidence

For a wrong landing, use `/stuck` and keep the reference. For story progress, use `/story watch`.
For a new event, run rivet_hook's `tools/rivetctl.py event.watch <EventClass> on` with the game open.
Perform the action and save the output of `tools/rivetctl.py event.captures <EventClass>`. Note what you did and when.
`event.info <EventClass>` lists a class's fields.

## Zurkie's Battleplex challenges (15)

- [x] Add optional `arena_checks` for each challenge's first victory. Simulate all 15 wins and
  verify that replays give no extra checks. New 0.4.8 slots check the three full cups separately
  with individual challenge checks on or off.

- Seen so far: `ZurkieArenaSelectAcceptEvent` has a `ChallengeMissionName` field, so each challenge is its own
  mission. `HUDMessageArenaWaveCompletedEvent` and the `UIArenaMenu*` events have no fields.
- On December 13 Epic showed Bronze 0/5. Read-only mission queries recognized the suffixes
  A1–A6, B1–B3, B6, C1–C3, C5 and C6 under `MIS_ZURK_ARENA_CHALLENGE_`. The scene graph also
  mentioned B4, B5 and C4, which the mission queries rejected. Do not infer menu order from suffixes.
- [ ] Match each suffix to a challenge in game and verify `MissionCompleteEvent` or mission state 4
  on a victory. Record loss, replay, abandonment and cup completion separately.
- [ ] Check Silver after Torren IV and Cordelion and Gold after Viceron in a shuffled game.

## Weapon upgrades (Raritanium), 3 to 5 per weapon (60 to 100)

Buying upgrades on a weapon's grid, counted per weapon ("Enforcer: upgrade 1", "upgrade 2", ...) so the grid's
layout doesn't matter. Raritanium is already filler in the pool.

- Seen so far: `UpgradeWeaponEvent` has `WeaponName` and `UpgradeName` fields.
- Needed: buy one upgrade with it watched, to see the fields as they arrive (and that it fires once per purchase).
  How many upgrades each weapon has: the grid (`WeaponGridConfig`) keeps its nodes in an array of structs, which
  rivet_hook cannot read, so count them in the game or find them in memory. Upgrades open with weapon levels, so
  with `progressive_weapons` an upgrade check needs that weapon's Progressive items.

## Boss fights and story objectives (about 8, or dozens)

- [x] Give five early objectives and six side activities [independent triggers](PLAYTEST.md#independent-triggers-in-new-slots)
  in new 0.4.8 slots. Replay all 19 story and six side checks on an isolated server.
- [x] Record the first Gastropub meeting on Epic and use its sequence for the optional
  `story_objective_checks` location. Test the sequence in the Lua harness.
- [ ] Compare a normal meeting and a skipped scene against a new server.
- [ ] Record live completions with `/story watch` before allowing progression at the 11 changed
  locations. The Bazaar sequence was observed live. The other four objectives and six side
  mission finishes still need confirmation.

Bosses sit inside story-mission locations today. Separate checks for the fights (Seekerpede, Francois, the Fixer,
the Cordelion boss, the Zordoom warden; Emperor Nefarious is the goal), or for every objective of the story.

- Seen so far: `MissionObjectiveCompleteEvent` has `MissionName`, `ObjectiveName`, `ObjectiveInstanceID` and
  `IsSkipping`. `BossPhaseChangeEvent` has no fields. There is no general "boss defeated" event.
- [x] Record completed objectives in order from `ObjectiveStateChangedEvent` state 2 and list them in `/report`.
- [ ] Match each boss to its mission, objective and visit using `/report` and
  `MissionObjectiveCompleteEvent`. Confirm `IsSkipping` is false for each real defeat.

## Raritanium

Read in the game on 2026-12-12 (two pickups):

- `GainRaritaniumEvent` (broadcast) has `NewRaritanium` (1, then 2) and `TotalRaritanium` (9, then 10), no position
  and nothing about where it came from. It arrives about 100 frames after the pickup, as the crystal flies to you.
- `PickupEvent` comes first, with `ItemConfig` (Raritanium was 10808538780173758249; the other pickups around it,
  10699924995821514084, were most likely Bolts), the pickup's position in the level, and `Pickup`, a handle that
  changes every game session.

So two kinds of check are possible:

- [x] Replay the [Epic subtotal bug](PLAYTEST.md#epic-nefarious-city-collectibles). Count
  increases in `TotalRaritanium` for milestones every 25 up to 1,000.
- [ ] Test with `raritanium_checks` enabled on a fresh slot. Compare pickups, AP payouts,
  spending, loads and reconnects before allowing progression at these locations.
- **Each deposit, a big job:** a deposit is a fixed place, so planet + position of the Raritanium `PickupEvent` could
  name it, but enemies drop Raritanium too, at random places. Needed: whether something tells a deposit's crystals
  from an enemy's (what broke just before), and a recording of every deposit on every planet.

## Spybots and Lorbs: let them hold progression

Keep these locations filler-only while testing the remaining pickups.

- [x] Verify the Nefarious City factory Spybot. Both `RYNOPlayPickedUpEvent` and
  `RYNOScriptPickupEvent` reported ID zero and paid one check.
- [ ] Check the same pickup after reloading and other Spybots in different orders.
  Zero uses RatchetRA's short duplicate window. Verify each Lorb pickup and its Ruin ID.

## Hero levels past 20

Hero level checks stop at 20 (`HERO_MAX_LEVEL` in `tools/build_data.py`) because the normal-mode level cap
(`HeroLevelConfig.NormalModeLevelCap`) has not been read. Needed: that config field (`config.get`), or the level at
which Ratchet stops levelling.

# TODO: the game's own copies of items

The first playtest found vanilla grants from Ms. Zurkon and story missions. The shop helper now
handles purchases. Story gadgets and non-shop pickups still need individual rules.

## Shop weapons

- [x] Handle the 16 vendor locations and the one-bolt Burst Pistol. Request removal only when
  the slot lacks the weapon. See [the helper](native/ap_shop.h) and [shop tests](tests/test_shop_returns.py).
- [x] Verify [Enforcer removal, repeat refund and later delivery](PLAYTEST.md#epic-shop-results-on-2026-12-13)
  on a local Epic seed. Confirm the Shatterbomb **AP SENT** and Burst Pistol **NO AP CHECK** padlocks.
  Checked locations disappear from `/shop`. The game keeps the rows visible and locks them by
  updating both unlock strings and their hashes together.
- [ ] Test the remaining weapons, Steam, real server rewards and lock persistence after travel,
  save reload, reconnect and in Challenge Mode.

## Manual recovery

- [x] Add [local repairs](worlds/rac_rift_apart/docs/setup_en.md#local-save-repairs). On Epic, add
  and remove Sargasso, Box Breaker and the Enforcer without changing the server's checks or receipts.
- [x] Verify [the audit after a character change](PLAYTEST.md#inventory-scan-after-a-character-change).
  A confirmed empty weapon slot with leftover ammo no longer causes a false positive.
- [ ] Check the wheel and inventory after each change, then verify XP and upgrades on a leveled
  weapon before and after removal, restoration and save reload.

## Inventory actions on 3.630.1.0

The game has a script action `RemoveFromInventoryAction`, the mirror of the `AddToInventoryAction` RatchetRA's helper
DLL imitates. Found through RTTI on 3.630.1.0 (Epic RVAs; Steam = Epic + 0x29050 for data, per `epic/README.md`):

| | handler (vtable slot 10) | message global (`SendMessage`'s type) |
|---|---|---|
| `AddToInventoryAction` | 0x870FE0 (Steam 0x86CB90) | 0x6008568 (Steam 0x60315B8) |
| `RemoveFromInventoryAction` | 0x871260 | 0x6008840 (Steam 0x6031890) |

The two handlers are the same 0xA3 bytes except their rel32 operands: both build `{ u64 item config id, u32 count }`
(0xC bytes) and call the same `SendMessage` (Epic 0x1B7FC80) to the same player actors. The message types are named
`AddToInventoryHandle` and `RemoveFromInventoryHandle`. So a "take back" request in `rando_give.dll` is `rg_give`
with the remove message global, checked against the remove handler's bytes like the add handler is.

Tested live on 3.630.1.0 (Epic, 2026-12-13): one request through the helper with the add message global swapped for
the remove one (put back right after), and the hero's inventories read before and after:

- **Gadgets:** the count in the hero's `GameGeneralInventory` (+0x2114) drops by one and comes back with a give.
  Removing an item the hero doesn't hold does nothing.
- **Weapons:** the count in `GameEquipInventory` (+0x2114) drops by one and the weapon's entry in the list after it
  is cleared. Giving it back raises `WeaponAddedEvent` again (a give of a weapon the hero holds raises nothing).
- **Armor:** unchanged (`rivet.vanity_owns` stays true): armor is in the vanity inventory, not reached by this.
- **Gadgets duplicate:** a give of a gadget the hero already holds adds a SECOND copy (count +1, new item handle).
  RatchetRA's direct delivery must never send a gadget the hero holds.
- A weapon given back after removal came back as a new entry (`WeaponType` 1004, then 1005).
  The [manual recovery test](#manual-recovery) tracks whether XP and upgrades survive.

The helper uses a separate message and verifies the removal handler.

- [x] [Simulate manual removal and a later AP delivery](tests/test_repairs.py) for Glitch, Box Breaker,
  Omniglove, Map-O-Matic and Hoverboots with shop checks off. The later receipt enters the queue once.
- [ ] Identify vanilla pickups using `GadgetItemAddedEvent` and `WeaponAddedEvent`. Check the slot's
  receipts and pending deliveries before acting.
- [ ] Test each story gadget with its AP item withheld, starting with Glitch's first hack. Determine
  when removal is safe, then verify the next objective, save reload and later AP delivery. Preserve
  required abilities and coordinates.
