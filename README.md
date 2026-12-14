# APRiftApart

Play **Ratchet & Clank: Rift Apart** on PC in an [Archipelago](https://archipelago.gg) multiworld.
A Gold Bolt you find can unlock something in a friend's game. Their next check might send you
the coordinates for Sargasso. APRiftApart builds on [MegaRay's RatchetRA](https://github.com/ultramegaray0-lgtm/RatchetRA).

**[Setup guide and example YAML](worlds/rac_rift_apart/docs/setup_en.md)** · [Game rules and options](worlds/rac_rift_apart/docs/en_Ratchet%20&%20Clank%20Rift%20Apart.md) · [Releases](https://github.com/AyxGit/APRiftApart/releases)

## What changes in a multiworld?

- **Travel** through 10 destinations across 14 story visits. You start with Corson V, Nefarious City
  and Scarstu. Other planets require their own coordinates. Viceron also needs Phantom Dash and the Hurlshot.
- **Send items** by finding Gold Bolts and completing missions. Optional checks include armor pods,
  shop purchases, Battleplex wins, level-ups and Raritanium milestones.
- **Receive equipment** from your world and other players. Options include progressive weapons,
  shuffled gadgets, Bolt and XP multipliers, and DeathLink.
- **Finish** by defeating Emperor Nefarious after the other 13 visits or by collecting the number
  of Gold Bolts chosen for your slot.

## Before a group run

**0.4.8 is a playtest build** for the Steam and Epic versions of Rift Apart 3.630.1.0.
Use a matching client, bridge and store helper. Generate a new seed for the independent story checks
and Robot Disguise armor pods. Older slots keep their original triggers. The
[physical armor pickup test](PLAYTEST.md#robot-disguise-pickup-test) is still pending on Epic.

The early ship lets you leave the city before the story unlock. The generator still assumes you
finish Nefarious City first. On Epic, an experimental cockpit filter hides destinations missing
their coordinates. Reopen the menu after a delivery. Steam and unrecognized layouts can still
show locked routes. Story travel can start a flight before the hub sends you back. The
[first automatic Sargasso trip](PLAYTEST.md#epic-city-finale-and-locked-sargasso) needs another
live test. Some missions can still give gadgets early, and a full shuffled campaign remains unverified.

Keep `require_omniglove` off for a first group run. In the [Epic retest](PLAYTEST.md#epic-mixed-weapon-retest),
manually triggering removal took away Dash. One Archipelago delivery restored Dash and wall-running.
Automatic removal at the Phantom scene still needs a fresh test.

If you use the early ship, **turn the bolt crank on the opening path** before going to Ms. Zurkon.
If enemies ignore you after returning, wait for the combat checkpoint to save, then pause and
choose **Restart Last Checkpoint**. See the [Epic test results](PLAYTEST.md#epic-048-city-round-trip).

For a first group test, consider starting with Hoverboots and Map-O-Matic, leaving DeathLink
and progressive weapons off, and setting `shop_progression_max_price` to `0` if shop checks are on.
That keeps other players' progression out of the shop. See the [run checklist](RUN_CHECKLIST.md)
for the evidence behind these recommendations.

## During a run

| In the Rift Apart client | When to use it |
|---|---|
| `/game` | Check the connection, seed, receipts, checks, multipliers and level caps. |
| `/ship` | Return to the city pad during normal gameplay. Jump at the prompt to board. |
| `/story watch` | Compare the game's missions with local checks and server acknowledgements. |
| `/audit` | Compare your inventory and coordinates with the slot's receipts. |
| `/stuck` | Record a bad landing while standing still. Save the reference. |
| `/report` | Save details for a bug report. Copy `rivet.log` before restarting the game. |

See [travel and recovery](worlds/rac_rift_apart/docs/setup_en.md#travel-and-recovery)
and [local save repairs](worlds/rac_rift_apart/docs/setup_en.md#local-save-repairs) before changing a save.

## Development

[Build and test instructions](DEVELOPMENT.md) · [Live playtest steps](PLAYTEST.md) · [TODO](TODO.md)

### AI disclosure

AI tools have contributed significantly to APRiftApart's development, including code, tests,
debugging and documentation. The project also includes human design decisions, development and
hands-on playtesting. This disclosure concerns APRiftApart's work on the Archipelago integration.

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
