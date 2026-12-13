# TODO: checks that need more readings from the game

With every option on, a slot has 217 locations (253 with ARSENAL_RESTORED). The aim is about 300. The checks below
have a game event that could drive them, found with rivet_hook on 3.630.1.0, but each needs more readings from the
game before it can be built: what the event's fields hold when it fires, and how many there are.

How to take a reading: with the game open, run rivet_hook's `tools/rivetctl.py event.watch <EventClass> on`, do the
thing in the game, then save the output of `tools/rivetctl.py event.captures <EventClass>`. Note what you did and when.
`event.info <EventClass>` lists a class's fields.

## Zurkie's Battleplex challenges (about 15)

Each challenge, not only each cup (the three cups are already locations, from RatchetRA). The game's own Bolt reward
stays; the location adds an item, and other players can send Bolts back as filler.

- Seen so far: `ZurkieArenaSelectAcceptEvent` has a `ChallengeMissionName` field, so each challenge is its own
  mission. `HUDMessageArenaWaveCompletedEvent` and the `UIArenaMenu*` events have no fields.
- Needed: the mission names of every challenge, and which event says a challenge was won (probably
  `MissionCompleteEvent`, whose `MissionName` RatchetRA already reads). Play one challenge to the end with
  `ZurkieArenaSelectAcceptEvent`, `MissionCompleteEvent` and `MissionObjectiveCompleteEvent` watched.
- Count: 5 Silver and 5 Gold challenges according to guides; the Bronze count is unknown. Silver opens after the
  Torren IV and Cordelion stories, Gold late in the game, so the logic needs those visits.

## Weapon upgrades (Raritanium), 3 to 5 per weapon (60 to 100)

Buying upgrades on a weapon's grid, counted per weapon ("Enforcer: upgrade 1", "upgrade 2", ...) so the grid's
layout doesn't matter. Raritanium is already filler in the pool.

- Seen so far: `UpgradeWeaponEvent` has `WeaponName` and `UpgradeName` fields.
- Needed: buy one upgrade with it watched, to see the fields as they arrive (and that it fires once per purchase).
  How many upgrades each weapon has: the grid (`WeaponGridConfig`) keeps its nodes in an array of structs, which
  rivet_hook cannot read, so count them in the game or find them in memory. Upgrades open with weapon levels, so
  with `progressive_weapons` an upgrade check needs that weapon's Progressive items.

## Boss fights and story objectives (about 8, or dozens)

Bosses sit inside story-mission locations today. Separate checks for the fights (Seekerpede, Francois, the Fixer,
the Cordelion boss, the Zordoom warden; Emperor Nefarious is the goal), or for every objective of the story.

- Seen so far: `MissionObjectiveCompleteEvent` has `MissionName`, `ObjectiveName`, `ObjectiveInstanceID` and
  `IsSkipping`. `BossPhaseChangeEvent` has no fields. There is no general "boss defeated" event.
- Needed: the mission and objective names of each boss fight: watch `MissionObjectiveCompleteEvent` through a
  playthrough (or at least each boss). `IsSkipping` must be false for a check.
- Being gathered (0.4.1): the bridge records every objective the game reports done (`ObjectiveStateChangedEvent`,
  state 2) in the save, in order, and `/report` lists them. One playthrough's report gives the list objective checks
  need, with the visit each belongs to.

## Raritanium

Read in the game on 2026-12-12 (two pickups):

- `GainRaritaniumEvent` (broadcast) has `NewRaritanium` (1, then 2) and `TotalRaritanium` (9, then 10), no position
  and nothing about where it came from. It arrives about 100 frames after the pickup, as the crystal flies to you.
- `PickupEvent` comes first, with `ItemConfig` (Raritanium was 10808538780173758249; the other pickups around it,
  10699924995821514084, were most likely Bolts), the pickup's position in the level, and `Pickup`, a handle that
  changes every game session.

So two kinds of check are possible:

- **Totals: done** (option `raritanium_checks`, every 25 up to 1,000). The bridge adds up `NewRaritanium` itself,
  without Archipelago's own Raritanium. Still to measure: how much a whole playthrough gives, so the totals could
  hold items someone needs.
- **Each deposit, a big job:** a deposit is a fixed place, so planet + position of the Raritanium `PickupEvent` could
  name it, but enemies drop Raritanium too, at random places. Needed: whether something tells a deposit's crystals
  from an enemy's (what broke just before), and a recording of every deposit on every planet.

## Spybots and Lorbs: let them hold progression

They are locations already, but only ever hold filler, because RatchetRA has not confirmed their pickup events.
There is no Spybot or Lorb event class, only the generic `Pickup*` and `SceneObjectCollect*` ones.

- Needed: pick up one Spybot and one Lorb with `event.tail 200` saved right after, to find which event fires and
  what tells them apart.

## Hero levels past 20

Hero level checks stop at 20 (`HERO_MAX_LEVEL` in `tools/build_data.py`) because the normal-mode level cap
(`HeroLevelConfig.NormalModeLevelCap`) has not been read. Needed: that config field (`config.get`), or the level at
which Ratchet stops levelling.

# TODO: the game's own copies of items

The first playtest found the game still giving its own items: the story's gadgets (Glitch on Nefarious City), and
with `shop_checks` Ms. Zurkon's weapons as bought. RatchetRA gives randomized items but never takes the game's own
copies away (its logic counts only the items it gave), so the player owns both.

## Shop weapons in 0.4.4

The AP helper now handles the 16 vendor locations and the one-bolt Burst Pistol. The normal grant path stays
separate. A purchase requests removal only when the slot has no entitlement to that weapon. See
`native/ap_shop.h`, `tests/test_shop_returns.py` and the C tests in `PLAYTEST.md`. The helper acknowledges
dispatch. A live Epic test confirmed the Enforcer left the inventory, its repeat purchase was refunded and
the later AP delivery was accepted. Check the remaining weapons and save persistence during playtests.

Checked locations disappear from `/shop`. On Epic, changing only the Omega flag or objective hashes left the
rows visible. Keeping the show conditions intact and updating the two unlock strings and their hashes together
produced a padlock. Verify the lock after a planet transition, save reload and in Challenge Mode.

## Manual recovery in 0.4.5

The [repair commands](worlds/rac_rift_apart/docs/setup_en.md#local-save-repairs) can correct one local
item at a time. They leave the server history intact. The [run checklist](RUN_CHECKLIST.md) tracks live
verification and the separate work of preventing unwanted story pickups automatically.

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
- **Not checked yet:** a weapon given back after a remove comes back as a new entry (`WeaponType` 1004, then 1005):
  its XP and level are probably reset. Test on a weapon whose level is known before using removal on weapons.

The helper uses a separate message and verifies the removal handler. The following questions remain.

- **Which items.** A story gadget is often needed inside the very mission that gives it (Glitch's first hack), so
  taking it back can block that mission. Each item needs a rule: take back at once, take back when its mission ends,
  or never. Coordinates and Phantom Dash-type abilities stay.
- **Telling the game's copy from Archipelago's.** `GadgetItemAddedEvent` / `WeaponAddedEvent` for an item the slot
  hasn't received, with no RatchetRA delivery of it in flight.
- **Weapons from Ms. Zurkon** (`shop_checks`) need live tests on Steam and with AP rewards from a real server.
- **In the game:** that the message removes the item from the menus and the weapon wheel and keeps it out of the save,
  and what happens to a weapon's XP and upgrades.
