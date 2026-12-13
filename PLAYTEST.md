# Playtest checklist

APRiftApart has not been played in the game yet. This checklist covers everything the automated tests cannot reach,
in about an hour of play. You don't need a multiworld: a single slot on a local server is enough, and the server's
`/send` command stands in for the other players.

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
| A2 | Play into the prologue | Your starting items arrive from the server: Coordinates, Hoverboots, Map-O-Matic, and your starting weapons as their first Progressive copy | |
| A3 | Pick up a Gold Bolt (or finish a story mission) | The HUD says `Archipelago: <location>`, nothing is paid out, and the client says `Sent 1 location check(s)` | |
| A4 | In the server window: `/send Tester Progressive Enforcer` | The HUD says you got the Enforcer. A second `/send` says `Progressive Enforcer: up to level 2` (if the Enforcer was a starting weapon, the first `/send` already says so) | |
| A5 | Fight with a weapon until it levels up (before its cap allows) | The HUD says the weapon `is capped at level N until its next Progressive item`. **Watch the weapon's level and XP bar:** does it drop back at once, at the next kill, or not at all? | |
| A6 | `/send Tester Progressive <that weapon>` | The held XP comes back over a few seconds and the level-ups it allows happen one at a time, each a level check | |
| A7 | Level a weapon that is not capped | `Archipelago: <weapon> level 2`, and a check is sent | |
| A8 | Level Ratchet up (hero level) | `Archipelago: Hero level N`, and a check is sent | |
| A9 | Note the Bolts from a crate before and after `/game` says the multipliers are `set in the game` | About 3× as many Bolts. Weapon XP should also come about twice as fast | |
| A10 | Type `/report` in the client | A report is printed and saved to Archipelago's `logs` folder | |
| A11 | Quit the game, **copy `rivet.log`**, start it again and continue | Nothing is given twice, the checks are still checked, the caps still hold, and `/game` says the multipliers are set again | |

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

Session C needs its own seed, and DeathLink needs a second player on DeathLink (a second slot of any game, with its
own client) or the server's admin tools. Change the YAML to:

```yaml
"Ratchet & Clank: Rift Apart":
  shop_checks: true
  death_link: true
```

| # | Do | Should happen | Note |
|---|---|---|---|
| C1 | Open Ms. Zurkon's shop in the prologue | Her weapon slots are open (Enforcer, Shatterbomb), not closed | |
| C2 | Select each weapon in her shop | Its description reads `Reward: <item> → <player>` (or `(yours)`). The client's window also lists them each time her shop opens; `/shop` lists them too | |
| C3 | Buy the Enforcer | You get the Enforcer, `Archipelago: Ms. Zurkon's Enforcer`, and the client sends a check | |
| C3b | Receive one of her weapons you haven't bought (its item, or a first Progressive copy) | Her shop shows it with a tick, and the client has already sent its check (`/game` counts it) | |
| C4 | Die (fall off a ledge) | The client says `DeathLink: Sending death to your friends...` once | |
| C5 | Kill the other DeathLink player | Ratchet dies (after respawning, if he had just died), `DeathLink: <name> died` shows, and the client says `Ratchet's HP is set to 0`. It does **not** send that death back | |
| C6 | `/report` | The `shop checks and DeathLink` section lists the purchase, your deaths and the DeathLink kill | |
| C7 | With `raritanium_checks`, collect Raritanium until `/game` passes 25 | `Archipelago: 25 Raritanium collected`, and the client sends a check. A Raritanium item from Archipelago doesn't move `/game`'s count | |

## Optional: Universal Tracker

Install [Universal Tracker](https://github.com/FarisTheAncient/Archipelago/releases), open it from the Launcher and
connect to the same slot. It should show the locations in logic, without needing your YAML. Note anything it shows
as in logic that you couldn't reach.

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
