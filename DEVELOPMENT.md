# Developing APRiftApart

## Build from source

The world generates item placements and access rules. The client connects to the AP server over WebSocket
and talks to the game through rivet_hook's local pipe. The Lua bridge records checks, applies deliveries and
coordinates the helper with RatchetRA.

```powershell
python tools/build_apworld.py
python tools/build_package.py "C:\path\to\Ratchet_Rift_Apart_Randomizer_v0.75_Player_Release.zip"
```

The first command builds the apworld and bridge. The second verifies the upstream release and bundled helper
hashes, then writes the complete installer to `dist/`. See [helper build notes](epic/README.md) to rebuild
the Steam and Epic DLLs.

## Repository layout

| Path | Contents |
|---|---|
| `worlds/rac_rift_apart/` | The Archipelago world (becomes `rac_rift_apart.apworld`), its client and its docs |
| `worlds/rac_rift_apart/progress.py` | Reconciles local checks with the AP slot, tracks unconfirmed sends and counts confirmed Gold Bolts |
| `worlds/rac_rift_apart/companion.py` | Validates game exports for autosaves and repair backups, rotates saves and restores progress |
| `worlds/rac_rift_apart/test/` | Archipelago world tests (logic, pool, options) |
| `lua/08_ap_events.lua` | Shares the four pickup and purchase event types across scripts during startup |
| `lua/20_ap_bridge.lua` | The game-side bridge for RatchetRA. Restores the native subscription API after registering listeners |
| `epic/`, `steam/` | Store-specific helper DLLs and the Epic port notes |
| `worlds/rac_rift_apart/repairs.py` | Receipt audit, local repair previews and backups |
| `tools/build_data.py` | Regenerates `data.py` from a RatchetRA checkout; IDs stay fixed in `tools/ids.json` |
| `tools/build_apworld.py` | Packs the world into `rac_rift_apart.apworld` |
| `native/ap_shop.h`, `native/ap_checkpoint.h`, `tools/build_shop_helpers.py` | Shop and repair support, the Epic checkpoint restart and reproducible helper builds |
| `tools/rg_port.py` | Checks whether RatchetRA's helper fits a `RiftApart.exe`, finds where its code moved, writes a new header |
| `tools/helper_check.py` | Runs the helper's own exe checks on a `RiftApart.exe` without starting the game (needs LLVM) |
| `tests/` | Runs RatchetRA's Lua scripts with the bridge in an embedded Lua 5.4 and drives them with the client; tests `rg_port.py` and `epic/` |
| `PLAYTEST.md` | What to check in the game, step by step, and what to send back |
| `RUN_CHECKLIST.md` | December playtest results and unfinished checks |
| `TODO.md` | Checks still to add, and what each needs read from the game first |

## Testing

World tests (from an Archipelago source checkout, with this world copied or linked into its `worlds` folder):

```powershell
python -m pytest worlds/rac_rift_apart
```

Bridge and client tests (needs `pip install lupa pytest`, a RatchetRA checkout, and an Archipelago checkout):

```powershell
$env:RATCHETRA_DIR = "C:\path\to\RatchetRA"
$env:AP_DIR = "C:\path\to\Archipelago"
python -m pytest tests
```

The bridge tests load RatchetRA's real Lua scripts with a stand-in for rivet_hook. They cover seed generation,
item delivery, duplicate protection, save recovery and HUD messages across seven simulated slots. Use a running game to verify menu behavior, mission events and inventory changes.

`tests/test_rg_port.py` needs only pytest. It runs the address checker on made-up exes laid out from the helper's
header (one as it is, one with its code and data moved), and checks that `epic/rando_give.dll` holds the byte tables
of `epic/rando_give_core.h`. With `RATCHETRA_DIR` set it also uses RatchetRA's header and checks that the Epic header
differs from it only in numbers.

## Updating for a new RatchetRA release

```powershell
python tools/build_data.py C:\path\to\RatchetRA
```

This rewrites `worlds/rac_rift_apart/data.py`. Existing item and location IDs never change; new ones are added to
`tools/ids.json`. Then check `lua/20_ap_bridge.lua` against RatchetRA's changes (`A.WRITTEN_FOR_KIT`), and run the
tests.
