# Ratchet & Clank: Rift Apart

## Where is the options page?

The [player options page for this game](../player-options) has the options you need to make a YAML.

## What does randomization do to this game?

Weapons, Omega upgrades, gadgets, armor and planet Coordinates are shuffled into the multiworld. The game runs
[RatchetRA](https://github.com/ultramegaray0-lgtm/RatchetRA), the single-player Rift Apart randomizer, in
Archipelago mode: when you find a Gold Bolt, finish a story mission or a side activity, or open an armor pod, it is
sent to the multiworld instead of giving you its usual reward. What you get comes from the other players' worlds.

You start with **Coordinates** for Corson V, Nefarious City and Scarstu Debris Field.
The generator assumes you finish the city first. Early travel to Scarstu is possible using
`/ship`. The Epic playtest filters the ship menu by coordinates. Reopen it after a delivery.
On Steam or an unrecognized game build, the menu may still offer locked routes. Selecting one
can trigger a flight and a return to the hub. The story can also start a trip automatically.
Viceron requires its coordinates, Phantom Dash from Nefarious City and the Hurlshot from Torren IV.

## Which items can be in another player's world?

- Coordinates for the 10 planets
- Weapons (20; 29 with the ARSENAL_RESTORED mod)
- Omega upgrades for each weapon (an Omega upgrade received first brings its weapon with it)
- Or, with `progressive_weapons`, a stack of **Progressive** items per weapon instead of the two above (see below)
- Gadgets include Box Breaker, Glitch, Omniglove, Hoverboots and optionally Map-O-Matic
- Up to 24 armor pieces, including the Robot Mask, Robot Disguise Chest and Robot Disguise Boots
- Bolts (1,000, 2,500, 5,000 or 10,000), Raritanium (5, 10 or 15) and optional weapon XP (2,000, 5,000 or 10,000)

By default `shuffle_hoverboots` is on and `shuffle_map_o_matic` is off. Turn either off to start
with that item. The number of random starting weapons is a separate option.

The experimental `require_omniglove` option treats the Omniglove as the upgrade for
Phantom Dash and wall panels. You keep Swingshot and Rift Tether from the start. You
can reach the Bazaar before receiving the upgrade. City completion requires it. The
normal story grant can still occur if the game helper cannot remove it. Keep this
option off for a first group test.

## What counts as a location?

- The 25 Gold Bolts
- 19 story checks across 14 visits. Nefarious City, Blizar Prime, Torren IV, Cordelion and
  Ardolis each have a check for a specific objective and another for finishing the mission.
- The first Gastropub meeting with `story_objective_checks` and up to 15 different Battleplex wins
  with `arena_checks`. These options default off while being tested.
- 6 side activities with separate mission checks for Treasure Hunt, Find the Missing Chef, Help Trudi
  and the Bronze, Silver and Gold Cups. Individual arena wins remain optional.
- 24 armor locations including pocket dimensions, Zurkie's challenges and the Lorb monk (optional)
- 10 Spybots and 12 Lorbs (option; these only ever hold filler)
- Weapon level-ups, from level 2 up to a level you choose, for every weapon in your slot (option)
- Hero level-ups 2 to 20 (option; these only ever hold filler)
- Buying each of Ms. Zurkon's 16 weapons the first time (option `shop_checks`)

Weapon and hero levels are locations Archipelago adds; RatchetRA has none. Without `progressive_weapons` a weapon's
levels only need the weapon and never hold anything anyone needs, so no seed asks you to grind.

The parade can end before Ratchet receives the Burst Pistol. Archipelago shuffles it like every other weapon.
It can count toward your random starting weapons. With `starting_weapons: 0`, every weapon starts in the pool.

## Progressive weapons

With `progressive_weapons: manual_leveling`, weapons work as in the Ratchet & Clank 3 world. Each weapon has a stack
of **Progressive** items (Progressive Enforcer, Progressive Ricochet, ...):

- The first one gives you the weapon.
- Each one after it lets the weapon reach one more level: with two you can reach level 2, with three level 3, and so
  on to level 5.
- The last one also gives its Omega upgrade (levels 6 to 10) when `omega_weapons` is on.

A weapon at its cap is locked at the start of its level: it gains no XP until its next Progressive item arrives, and
the XP it earns meanwhile is lost. The first Progressive Burst Pistol gives you the weapon, even after the parade skip.

Pair it with `weapon_level_checks: up_to_level_5`: a weapon's level checks then need that many of its Progressive
items, and may hold your other weapons' Progressive items, so leveling one weapon can unlock the next. Nothing you
need to finish ever sits on a weapon level, and weapons are never needed to finish (Rift Apart can be beaten with
the wrench). With fewer locations (no level checks, no armor pods or collectibles) the levels are merged to make
room: the last Progressive item of a weapon then lifts every level left.

| Options | Locations | Progressive items per weapon |
|---|---|---|
| `progressive_weapons` alone | 99 | 3 (the armor pieces are dropped to make room) |
| with `weapon_level_checks: up_to_level_3` | 139 | 5 (armor dropped) |
| with `weapon_level_checks: up_to_level_5` | 179 | 6: the weapon, levels 2-5, and Omega (armor kept) |

## Shop checks

With `shop_checks`, the first purchase of each of 16 weapons spends bolts and checks one location. Archipelago sends
the assigned reward to its recipient. The AP shop helper takes back the game's copy of the weapon. You keep the
weapon if Archipelago sends it to you, even when it comes from that very purchase.

If you receive a weapon before buying it, the game marks it owned and stops selling it. The bridge checks that
location automatically so it stays reachable. A weapon detected as owned by the game also triggers this after
two ownership checks. The one-bolt Burst Pistol that may appear after the parade skip has no shop location.
With shop checks on, the bridge locks that row until you receive the pistol from Archipelago.

Each weapon belongs to the visit whose story puts it on sale, for example the Enforcer and Shatterbomb in the prologue
and the Headhunter on Ardolis. Bolts are not part of the logic, so `shop_progression_max_price` (10,000 by default)
says how dear a weapon may be and still hold an item someone needs to finish; dearer ones only hold items nobody
needs. Raise it if you don't mind gathering Bolts before you can go on. Bolts from other players help pay.

Her weapons' descriptions say what buying each one sends: "Reward: Hookshot → Alice", or "Reward: Gold Bolt
(yours)". On Windows the client writes this into the game's loaded text, in memory only: nothing on disk changes, and
a game restart brings the game's own text back until the client writes it again (a few seconds after it finds the
game). A long reward is cut to fit the description's space. `/shop_text off` puts the game's text back.

Each time you open her shop, the client's window also lists what buying each weapon still for sale (on planets you
can reach) sends, cheapest first. Use `/shop` any time. Checked purchases drop off this list. Reopen the vendor
to see a padlock on checked weapons you haven't received. With shop text on, **AP SENT** distinguishes those
rows from ordinary story locks. **NO AP CHECK** marks the one-bolt Burst Pistol. Receiving the weapon restores
its normal name and shop requirements. These names may also appear on other screens while the weapon is locked.
If a repeat purchase still goes through, the bridge requests removal and queues a refund at the listed base price.

## Raritanium checks

With `raritanium_checks`, collecting Raritanium sends checks: "Raritanium: 25 collected", 50, 75, and so on, up to the
total you set (at most 1,000, which is 40 checks). You keep every crystal, as in the normal game; reaching a total
also sends whatever item the seed put there, for you or for someone else. Raritanium items from Archipelago don't
count toward the totals, and spending Raritanium on upgrades takes nothing off them.

Like every location, each one adds an item to the pool: filler (Bolts, Raritanium or weapon XP, as `bolts_percent`
and `weapon_xp_percent` say). The totals themselves only hold items nobody needs to finish, because how much
Raritanium a whole playthrough gives has not been measured yet; `raritanium_multiplier` makes them quicker.

## DeathLink

With `death_link`, when Ratchet or Rivet dies, everyone else on DeathLink dies too, and the other way around: the
client sets your current HP to 0 in the game's memory (on Windows), and `DeathLink: <name> died` shows. A death that
arrives while you are respawning waits until you are back, and the death it causes is not sent back.

## Multipliers

`bolt_multiplier`, `raritanium_multiplier`, `weapon_xp_multiplier` and `hero_xp_multiplier` set the game's own
economy multipliers (its `LevelEconomyDataConfig`, the setting Challenge Mode raises), outside Challenge Mode too. They
apply to what you pick up and earn in the game; whether they also apply to Bolts and Raritanium received from
Archipelago is not known yet.

## Is there a tracker?

[Universal Tracker](https://github.com/FarisTheAncient/Archipelago/releases) works without your YAML: it rebuilds your
slot from what the server knows about it, and shows the locations you can reach with the items you have.

## What is the goal?

Either defeat **Emperor Nefarious** in the final battle (the default), or collect a set number of **Gold Bolts**.

## What does another player's item look like in the game?

A message on the screen says what you found and who it went to. Items you receive show up the same way, with the
name of the player who found them.

## Options

| Option | Default | |
|---|---|---|
| `goal` | `emperor_nefarious` | `emperor_nefarious` or `gold_bolts` |
| `gold_bolts_required` | 20 | Gold Bolts the `gold_bolts` goal needs (1-25) |
| `omega_weapons` | on | Omega upgrades are items |
| `arsenal_restored_weapons` | off | Add ARSENAL_RESTORED's 9 weapons (that mod must be installed) |
| `armor_pods` | on | Armor pods are locations and their armor pieces are items |
| `collectibles` | on | Spybots and Lorbs are locations |
| `starting_weapons` | 2 | Random weapons to start with (0-4) |
| `extra_starting_coordinates` | 0 | Extra planets open from the start (0-7) |
| `shuffle_hoverboots` | on | Shuffle Hoverboots. Turn off to start with them. |
| `shuffle_map_o_matic` | off | Shuffle Map-O-Matic. Turn off to start with it. |
| `story_objective_checks` | off | Add one check for the first Gastropub meeting. |
| `arena_checks` | off | Add up to 15 distinct Battleplex victories. |
| `bolts_percent` | 60 | Share of filler that is Bolts; the rest is Raritanium |
| `weapon_xp_percent` | 0 | Share of filler that is weapon XP (0-100), taken before Bolts and Raritanium. Ignored with `progressive_weapons` |
| `progressive_weapons` | `off` | `off`, or `manual_leveling`: Progressive items per weapon (see above) |
| `weapon_level_checks` | `off` | `off`, or `up_to_level_2` ... `up_to_level_5`: weapon level-ups are locations |
| `hero_level_checks` | 0 | Hero level-ups that are locations (0-19: levels 2 to this + 1); filler only |
| `bolt_multiplier` | 1 | Multiplies Bolts picked up (1-10) |
| `raritanium_multiplier` | 1 | Multiplies Raritanium picked up (1-10) |
| `weapon_xp_multiplier` | 1 | Multiplies weapon XP (1-10) |
| `hero_xp_multiplier` | 1 | Multiplies hero XP (1-10); hero levels raise your maximum health |
| `shop_checks` | off | Buying each of Ms. Zurkon's 16 weapons is a location (see above) |
| `shop_progression_max_price` | 10000 | With `shop_checks`: her weapons up to this price may hold items someone needs (0-40000; `none`, `cheap`, `all`) |
| `raritanium_checks` | 0 | Collecting Raritanium sends a check every 25, up to this total (0-1000; `some` = 250, `many` = 500, `all` = 1000); never needed to finish |
| `death_link` | off | Deaths are shared with everyone else on DeathLink |

## Is there anything I should know?

This integration is new and has not yet been played through. The game needs rivet_hook and RatchetRA's full release,
and only version 3.630.1.0 is supported. Use APRiftApart's matching helper DLL for Steam or the Epic Games Store. See the
setup guide.

Use `/game` to check multipliers and level caps. After a load or a character change, RatchetRA
can take time to find the current weapon records. While the cap is waiting, XP can still accrue
in the game. The bridge withholds level checks until you have enough Progressive copies.

The Epic playtest confirmed the shop's purchase events. Check `/report` for the helper status and any failed
requests. If the helper is missing, purchases may leave you with the game's weapon. DeathLink's kill was tried by
hand in a running game. The client's `/game` command shows both options' state.

Weapon XP items (`weapon_xp_percent`) are given the way RatchetRA gives its own XP rewards: to an Omega weapon you
hold first, otherwise to the weapon you hold with the least XP. Whether the level shown follows at once or at the
weapon's next kill is not known yet.
