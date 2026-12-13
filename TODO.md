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

## Raritanium

Read in the game on 2026-12-12 (two pickups):

- `GainRaritaniumEvent` (broadcast) has `NewRaritanium` (1, then 2) and `TotalRaritanium` (9, then 10), no position
  and nothing about where it came from. It arrives about 100 frames after the pickup, as the crystal flies to you.
- `PickupEvent` comes first, with `ItemConfig` (Raritanium was 10808538780173758249; the other pickups around it,
  10699924995821514084, were most likely Bolts), the pickup's position in the level, and `Pickup`, a handle that
  changes every game session.

So two kinds of check are possible:

- **Totals, buildable now:** "Raritanium: 25 collected", "50", ... The bridge can add up `NewRaritanium` itself, so it
  doesn't matter whether `TotalRaritanium` is what you hold or what you ever collected. Grindy, so an option.
- **Each deposit, a big job:** a deposit is a fixed place, so planet + position of the Raritanium `PickupEvent` could
  name it, but enemies drop Raritanium too, at random places. Needed: whether something tells a deposit's crystals
  from an enemy's (what broke just before), and a recording of every deposit on every planet.

## DeathLink: receiving a death

Not a check, but it needs readings too. A `DamageRequest` of 1,000,000 queued to the hero arrives and does nothing,
and a real hit (an explosive crate, 2026-12-12) sent no `DamageRequest`, `DamagePacket`, `DamageEvent` or
`HealthChangedEvent` for the hero at all, so the game's damage can't be imitated with events.

- Next: find the hero's health in memory, as the shop descriptions were found: scan for a value that drops with each
  hit and comes back with a health pickup (the hero configs, `SharedHeroConfig` / `UniqueHeroConfig`, may give the
  maximum), then have the client write 0 there. Or try `HeroRequestRespawnEvent` / `HeroFallingRespawnEvent`, which
  might send Ratchet back to a checkpoint as a fall does: not a death, but a penalty.

## Spybots and Lorbs: let them hold progression

They are locations already, but only ever hold filler, because RatchetRA has not confirmed their pickup events.
There is no Spybot or Lorb event class, only the generic `Pickup*` and `SceneObjectCollect*` ones.

- Needed: pick up one Spybot and one Lorb with `event.tail 200` saved right after, to find which event fires and
  what tells them apart.

## Hero levels past 20

Hero level checks stop at 20 (`HERO_MAX_LEVEL` in `tools/build_data.py`) because the normal-mode level cap
(`HeroLevelConfig.NormalModeLevelCap`) has not been read. Needed: that config field (`config.get`), or the level at
which Ratchet stops levelling.
