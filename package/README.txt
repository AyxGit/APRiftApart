APRiftApart {version}: Ratchet & Clank: Rift Apart for Archipelago
https://github.com/AyxGit/APRiftApart

This download holds everything except rivet_hook:
  GAME_FOLDER\           RatchetRA {ratchetra} (MegaRay, MIT) with the Archipelago bridge (scripts\20_ap_bridge.lua)
  helpers\steam\         RatchetRA's rando_give.dll, for the Steam version
  helpers\epic\          the same helper built for the Epic Games Store version
  rac_rift_apart.apworld the Archipelago world
  Install-APRiftApart.bat

INSTALL
  1. Install rivet_hook 2.0.1 (not included): https://github.com/neptuwunium/rivet_hook/releases
     Copy hid.dll and rivet_hook.dll into the game folder (the one with RiftApart.exe), make a folder
     named "mods" there, start the game once to the main menu and quit.
  2. Close the game, then double-click Install-APRiftApart.bat. It finds the game (Steam or Epic) and
     Archipelago, backs up every file it replaces into <game folder>\APRiftApart_backup\, picks the
     helper for your store and copies everything in place. It asks when it can't find a folder.
  3. Open "Ratchet & Clank: Rift Apart Client" from the Archipelago Launcher, connect, start the game
     and choose New Game. RatchetRA's companion window is not needed: the client saves its progress.

The setup guide (YAML, options, troubleshooting) is in the apworld's docs and on GitHub:
https://github.com/AyxGit/APRiftApart/blob/main/worlds/rac_rift_apart/docs/setup_en.md

UNINSTALL
  Delete from the game folder: the *_rando_*.lua files, enemy.lua and 20_ap_bridge.lua in scripts,
  rando_give.dll, and rivet.toml (or put back the one in APRiftApart_backup). Delete
  rac_rift_apart.apworld from Archipelago's custom_worlds folder. The game's own files and your saves
  are never changed; RatchetRA's progress is in rando_companion\randomizer_saves.

LICENSES
  LICENSE.txt (APRiftApart), THIRD_PARTY_NOTICES.md, RatchetRA\LICENSE.txt and
  RatchetRA\CREDITS_AND_LICENSES.md. Ratchet & Clank: Rift Apart is (c) Sony Interactive
  Entertainment; this is an unofficial fan project and you need your own copy of the game.
