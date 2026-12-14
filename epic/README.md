# Epic Games Store version

RatchetRA's helper, `rando_give.dll`, gives items straight into your inventory on every planet. It only works with
the **Steam** build of Rift Apart: before doing anything it compares the game's code, byte for byte, at 41 fixed
addresses, and on any other exe it does nothing. Without the helper, RatchetRA and APRiftApart can only hand items
over on Nefarious City.

The Epic Games Store sells the **same game version, 3.630.1.0**, but built separately: its code sits about 17 KB
further on and its data about 168 KB earlier. The functions themselves are identical. This folder has a build of the
helper with the Epic addresses:

| File | What it is |
|---|---|
| `rando_give.dll` | RatchetRA v0.75's helper (v7) with the shop, checkpoint and arena extensions for Epic. |
| `rando_give_core.h` | RatchetRA's `SOURCE/DLL/rando_give_core.h` with the Epic addresses and expected bytes. Nothing else differs. |

Everything else is the same on Epic: rivet_hook finds its own addresses by pattern (all 68 of its patterns are in
the Epic exe), and RatchetRA's scripts and APRiftApart's bridge use no fixed addresses.

## Scarstu arena armor

In the original Epic A1 test, the player kept Robot Pirate Boots even though AP sent only Bolts.
The scripted armor handler saw zero calls. The arena data includes a physical `PickupVanity`
component, which calls the vanity manager directly. The experimental [APB1 guard](../native/ap_arena.h)
checks that component's collection method and its original class entry during helper startup.
It handles the boots for the current hero on Scarstu when the AP bridge requests it.
The standard AP grant through `rg_vanity` remains available.

The mailbox at `0x174` through `0x17f` holds the APB1 identifier, active hero and pickup counter.
The bridge records the armor source once per run. A1 completion still records the distinct win.
Use `/report` to check the guard status and counter. On a [fresh Epic win](../PLAYTEST.md#epic-arena-and-armor)
the counter rose once, the boots stayed locked and both checks reached the server.
Existing boots stay owned.

For other physical armor pickups, the handler checks the current actor and looks
up the bundle in the active armor table. Listed pieces use the normal armor event
ring independently of the Scarstu counter. The AP grant goes directly through
`rg_vanity`. The native simulation passed for the three Robot Disguise pieces
and Robot Pirate Chest. The [live Robot Mask pickup](../PLAYTEST.md#robot-disguise-pickup-test)
withheld the mask until AP delivery. The first test needed a manual resume of the
armor reader after weapon retries paused. The automatic fix still needs a live retest.

## Checkpoint restart

On Epic 3.630.1.0 both menu paths call the native checkpoint routine before emitting
`UIOptionsRestartCheckpointEvent`. A trace of Yes on the Sargasso opening recorded the
current save manager, the last checkpoint hash and zero as the final argument. Replaying
the event alone did nothing, even while the confirmation dialog was open.

[`ap_checkpoint.h`](../native/ap_checkpoint.h) checks the two menu paths and the functions
it calls at startup. It uses the existing helper's game thread and the unused mailbox
space from `0x15C` through `0x173`. The expected checkpoint is only a comparison.
The helper reads the destination from the game, checks that reloading is available,
and consumes each request once. A mismatch leaves the current session alone. There is
no automatic restart on Steam or older helpers.

## Install

1. Install everything as the [setup guide](../worlds/rac_rift_apart/docs/setup_en.md) says. The Epic game folder is
   `C:\Program Files\Epic Games\RatchetClank` by default (or wherever you chose in the Epic launcher).
2. Copy `epic/rando_give.dll` into the game folder, **replacing** RatchetRA's `rando_give.dll`.
3. Start the game and open `rivet.log` in the game folder. It should contain:

   ```
   RANDO-REAL	direct delivery: helper at 7FEF00000000: ready
   RANDO-CAMPAIGN mission helper:	ready (rando_give.dll v4, mission code matches this exe)
   ```

   `refused this exe (nothing patched)` means your exe is not the one this DLL was made for (Steam, or an Epic update):
   see [Check an exe](#check-an-exe-without-starting-the-game).

## What was tested

The exe: `RiftApart.exe` from the Epic Games Store, file version 3.630.1.0, 106,232,784 bytes, SHA-256
`2feb464bbbbb8205a1de07e79e26a5c686f021d6840c219980d834967ade3133`.

- **Without the game** (`tools/helper_check.py`): the helper's own check code, compiled from `rando_give_core.h`,
  accepts this exe for everything it does: items, story missions, armor pieces, mission state, planet unlocks and
  planetary travel. Its two pattern searches each match once. The shop extension also verifies the complete
  removal handler. The unchanged Steam helper refuses the same exe.
- **AP shop helper** (Epic 3.630.1.0, 2026-12-13) took back the purchased Enforcer, refunded a repeat buy,
  and allowed a later delivery through bridge 0.4.4. See [playtest results](../PLAYTEST.md).
  The Steam build still needs a test with the Steam exe.
- **In the game** (2026-12-12, rivet_hook 2.0.1, RatchetRA v0.75 kit 10.0.39, New Game): the helper reported
  `ready` and the same checks as above. It had replaced the armor handler and ran on every frame, and it completed a
  real call into the game's mission code during the intro. All 16 RatchetRA scripts loaded.
- **Not yet tested on Epic:** a full multiworld session, the same as on Steam (see the
  [playtest checklist](../PLAYTEST.md)).

## Check an exe without starting the game

```powershell
python tools/helper_check.py "C:\Program Files\Epic Games\RatchetClank\RiftApart.exe" epic\rando_give_core.h --llvm "C:\Program Files\LLVM\bin"
```

This compiles the helper's own checks from the header (it needs [LLVM](https://github.com/llvm/llvm-project/releases))
and runs them on a copy of the exe laid out in memory. Nothing in the exe runs. With RatchetRA's own header it tells
you whether the Steam helper would accept the exe.

## Rebuild the DLL

Use a RatchetRA v0.75 checkout (4b0b079) and LLVM 18.1.8 with `clang`, `lld-link` and `llvm-dlltool`.
From the APRiftApart repository root, run

```powershell
python tools/build_shop_helpers.py C:\path\to\RatchetRA --llvm C:\path\to\llvm\bin
Get-FileHash -Path dist\helpers\*\rando_give.dll
```

The script first reproduces both stock DLLs byte for byte. It then builds the AP versions with
`native/ap_shop.h` and, on Epic only, `native/ap_checkpoint.h` and `native/ap_arena.h`
in a temporary copy of the platform layer.
The shop extension checks the removal handler on startup
and limits shop removals to the 16 vendor items and Burst Pistol. The separate APR1 request for a confirmed
local repair also allows five gadgets, Bouncer, Pixelizer and RYNO 8. Both use the same checked handler.
The package builder checks the following SHA-256 digests
of the shipped copies in `epic/` and `steam/`.

| Store | AP shop helper SHA-256 |
|---|---|
| Epic | `aab6a6d7252b0ebe566f0a75b23f2a5ea27d25a45298ddb36e22b44dfbab3ace` |
| Steam | `a54e906ad37592e4309a4ce14899fae58df445010b4413b5f7e1dee2b570df83` |

## If the game is updated

`tools/rg_port.py` finds where the helper's functions went in a different exe and writes a new header:

```powershell
python tools/rg_port.py "<game folder>\RiftApart.exe" RatchetRA\SOURCE\DLL\rando_give_core.h --signatures rivet_hook\src\signature.hpp --json check.json --header-out rando_give_core.h
```

It reads the exe from disk only. It looks for each function the helper checks, with the 4-byte offsets of calls and
RIP-relative operands left open (those change when code moves), and works out every other address from the calls
and operands of the functions it found. It writes the header only when every address is accounted for. Then rebuild
as above, and check the result with `tools/helper_check.py` before starting the game. A real update that changes the
functions themselves needs RatchetRA's author: the checker only follows code that moved.

## The addresses

"Found" means the function's bytes occur once in the Epic exe. "Chosen" means they occur more than once, and the copy
whose calls and globals moved by the same amount as their neighbours was taken: the item handler and the armor
handler each have a look-alike neighbour (one sends a different message, the other calls a different function).
"Reached" means worked out from a call or operand in a function that was found.

| Address (`RVA_...`) | Steam | Epic | Shift | Found by |
|---|---|---|---|---|
| `PLANETARY_TRAVEL_HANDLER` | `0x607500` | `0x60b950` | +0x4450 | found |
| `ADD_TO_INVENTORY_HANDLER` | `0x86cb90` | `0x870fe0` | +0x4450 | chosen |
| `VANITY_GIVE_BUNDLE` | `0x87b4c0` | `0x87f910` | +0x4450 | found and reached |
| `VANITY_GIVE_HANDLER` | `0x880720` | `0x884b70` | +0x4450 | chosen |
| `IS_LEVEL_UNLOCKED` | `0x89c140` | `0x8a0590` | +0x4450 | found |
| `LEVEL_SET_BIT` | `0x89c1e0` | `0x8a0630` | +0x4450 | found and reached |
| `UNLOCK_LEVEL_HANDLER` | `0x89da00` | `0x8a1e50` | +0x4450 | found |
| `RESOLVE_HANDLE` | `0xf1a520` | `0xf1e970` | +0x4450 | chosen and reached |
| `FIND_COMPONENT_A` | `0xffb860` | `0xfffcb0` | +0x4450 | found and reached |
| `FIND_COMPONENT_B` | `0xffca00` | `0x1000e50` | +0x4450 | reached |
| `MS2_COMPONENT` | `0x1184b50` | `0x1188fa0` | +0x4450 | reached |
| `MS2_RESOLVE` | `0x1185da0` | `0x118a1f0` | +0x4450 | chosen and reached |
| `GET_PLAYER_ACTORS` | `0x12ab160` | `0x12af550` | +0x43f0 | chosen and reached |
| `FIRE_OUTPUT` | `0x12be510` | `0x12c2900` | +0x43f0 | found and reached |
| `SIGNAL_PUMP` | `0x12be970` | `0x12c2d60` | +0x43f0 | found |
| `MS_FIND` | `0x19c71a0` | `0x19cb5d0` | +0x4430 | found and reached |
| `MS_STATE_BY_INDEX` | `0x19c75e0` | `0x19cba10` | +0x4430 | found and reached |
| `MS_STATE_BY_NAME` | `0x19c7750` | `0x19cbb80` | +0x4430 | reached |
| `MS_READY` | `0x19c98b0` | `0x19cdce0` | +0x4430 | reached |
| `MS_MAKE_A` | `0x19ca530` | `0x19ce960` | +0x4430 | found and reached |
| `MS_MAKE_B` | `0x19cc7c0` | `0x19d0bf0` | +0x4430 | found and reached |
| `MS_SET_STATE` | `0x19cd250` | `0x19d1680` | +0x4430 | reached |
| `MAKE_HANDLER` | `0x19d25f0` | `0x19d6a20` | +0x4430 | found |
| `START_HANDLER` | `0x19d28c0` | `0x19d6cf0` | +0x4430 | found |
| `COMPLETE_HANDLER` | `0x19d2d20` | `0x19d7150` | +0x4430 | found |
| `SET_ACTIVE_HANDLER` | `0x1a3e100` | `0x1a42530` | +0x4430 | found |
| `REPLAY_HANDLER` | `0x1a3f520` | `0x1a43950` | +0x4430 | found |
| `MS2_LOOKUP` | `0x1a44cb0` | `0x1a490e0` | +0x4430 | reached |
| `MS2_STATE` | `0x1a44e70` | `0x1a492a0` | +0x4430 | found and reached |
| `SEND_MESSAGE` | `0x1b7b850` | `0x1b7fc80` | +0x4430 | reached |
| `MS2_TABLE_FIND` | `0x1bdafd0` | `0x1bdf400` | +0x4430 | reached |
| `MS2_ENTRY_FIND` | `0x1bdb000` | `0x1bdf430` | +0x4430 | reached |
| `LEVELS_GLOBAL` | `0x5161238` | `0x51381b8` | -0x29080 | reached |
| `PLANETARY_TRAVEL_BYTE` | `0x5ffd3c0` | `0x5fd4370` | -0x29050 | reached |
| `HERO_HANDLE` | `0x6003e88` | `0x5fdae38` | -0x29050 | reached |
| `ADD_TO_INVENTORY_MSG` | `0x60315b8` | `0x6008568` | -0x29050 | reached |
| `VANITY_MANAGER_TYPE` | `0x6032570` | `0x6009520` | -0x29050 | reached |
| `PLAYERS_GLOBAL` | `0x6747580` | `0x671e500` | -0x29080 | reached |
| `MS_MANAGER` | `0x68dd510` | `0x68b4490` | -0x29080 | reached |
| `MS2_MANAGER` | `0x68ea390` | `0x68c1310` | -0x29080 | reached |
| `MS_ALT_FLAG` | `0x6925fa8` | `0x68fcf28` | -0x29080 | reached |

An independent cross-check: rivet_hook's own pattern for the scene manager, which knows nothing of these tables, lands
on `0x671e500` in the Epic exe, the `PLAYERS_GLOBAL` address the checker worked out on its own.

## License

These builds use RatchetRA's helper (MIT License, copyright 2026 MegaRay) with APRiftApart's shop extension,
Epic checkpoint support and Epic address changes. See [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
