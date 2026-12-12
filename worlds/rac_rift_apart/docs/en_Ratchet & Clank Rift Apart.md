# Ratchet & Clank: Rift Apart

## Where is the options page?

The [player options page for this game](../player-options) has the options you need to make a YAML.

## What does randomization do to this game?

Weapons, Omega upgrades, gadgets, armor and planet Coordinates are shuffled into the multiworld. The game runs
[RatchetRA](https://github.com/ultramegaray0-lgtm/RatchetRA), the single-player Rift Apart randomizer, in
Archipelago mode: when you find a Gold Bolt, finish a story mission or a side activity, or open an armor pod, it is
sent to the multiworld instead of giving you its usual reward. What you get comes from the other players' worlds.

Planets need their **Coordinates** before the ship can fly there, following RatchetRA's planet shuffle. You start with
the Coordinates for Corson V, Nefarious City and Scarstu Debris Field. Nefarious City's story comes first, and after
it the rest of the galaxy opens as you find Coordinates. Phantom Dash (Nefarious City) and the Hurlshot (Torren IV)
come from those planets' stories, as in the base game; Viceron needs both.

## Which items can be in another player's world?

- Coordinates for the 10 planets
- Weapons (20; 29 with the ARSENAL_RESTORED mod)
- Omega upgrades for each weapon (an Omega upgrade received first brings its weapon with it)
- Gadgets: Box Breaker, Glitch, Omniglove
- 21 armor pieces
- Bolts and Raritanium

Hoverboots and the Map-O-Matic are always given at the start, along with a few random weapons (option).

## What counts as a location?

- The 25 Gold Bolts
- Each planet's story missions
- 6 side activities (Zurkie's Battleplex cups and others)
- 27 armor pods: pocket dimensions, Zurkie's challenges, the Lorb monk (option)
- 10 Spybots and 12 Lorbs (option; these only ever hold filler)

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
| `bolts_percent` | 60 | Share of filler that is Bolts; the rest is Raritanium |

## Is there anything I should know?

This integration is new and has not yet been played through. The game needs rivet_hook and RatchetRA's full release,
and only Steam version 3.630.1.0 is supported. See the setup guide.
