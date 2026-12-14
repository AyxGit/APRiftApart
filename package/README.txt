APRiftApart {version}: Ratchet & Clank: Rift Apart for Archipelago
https://github.com/AyxGit/APRiftApart

Playable, but possibly unstable.
Back up your saves and use a fresh profile. A full shuffled campaign remains
unverified. Story events may still grant gadgets early or trigger a locked trip.
New rooms give 5, 10 or 15 Raritanium per filler reward. Older rooms keep their rewards.

UPGRADING
  Close the game and the Archipelago client. Run the installer from this ZIP to
  update the client and Lua bridge together. Existing rooms keep their placements.
  If delivery pauses, check /game for the item number and any version warning.
  The client retries automatically. Items skipped by older versions still need
  review with /audit. Do not send a duplicate reward from the server.
  The client keeps up to three previous copies of your randomizer progress.
  Back up your game's own saves separately.

This download holds everything except rivet_hook:
  GAME_FOLDER\           RatchetRA {ratchetra} (MegaRay, MIT) with 08_ap_events.lua and 20_ap_bridge.lua in scripts
  helpers\steam\         RatchetRA's rando_give.dll with AP shop support for Steam
  helpers\epic\          the same helper built for the Epic Games Store version
  rac_rift_apart.apworld the Archipelago world
  Install-APRiftApart.bat

With shop_checks enabled, look for "shop helper ready" in /report before buying.
Reopen the shop after buying. Checked, unowned rows should show a padlock and
AP SENT with shop text enabled. NO AP CHECK marks the one-bolt pistol.

TRAVEL
  Once the hub starts, use /ship in the connected client or hold LB + RB + LT + RT +
  Back/View on one XInput controller with the game in focus. Use during normal play.
  On a USB DualSense hold L1 + R1 + L2 + R2 + Create. Release before repeating.
  This loads the city ship checkpoint and can autosave. Jump at the ship prompt if needed.
  You can leave the Gastropub through the weapons-check door after the first meeting.
  On Epic the experimental cockpit filter hides routes without coordinates. Reopen the
  menu after a delivery. Steam can still show locked routes. If the city finale takes
  you to a locked Sargasso, wait for the story scene and the return to the city.
  For a wrong landing, stay still and use /stuck with an optional note. Keep the
  game open. The client prints the local log path and a reference to share with Codex.
  If a confirmed opening checkpoint leaves you on the pad, the bridge requests
  Restart from Last Checkpoint once. Unsaved progress since that checkpoint can be lost.

STORY CHECKS
  New slots separate five early objectives from their mission completions.
  All six side activities have independent triggers. Older slots keep their rules.
  Run /story in the connected client to compare each mission with its local and AP
  checks. Use /story watch to see changes every 20 seconds and /story off to stop.
  The scan is read-only. If a row still says "recheck" after the next scan, save a
  /report and include the affected row when reporting the issue.

MULTIWORLD RECOVERY
  In the connected Rift Apart client, /audit compares your slot to local progress.
  Use /repair list for names, then preview one change such as /repair match Glitch,
  /repair add Sargasso or /repair remove Burst Pistol. Use /repair cancel to discard it.
  /repair apply backs up local progress before applying it. Check the game afterward.
  See Local save repairs in the setup guide for limits and rollback instructions.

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
  Delete from the game folder: the *_rando_*.lua files, enemy.lua, 08_ap_events.lua and 20_ap_bridge.lua in scripts,
  rando_give.dll, and rivet.toml (or put back the one in APRiftApart_backup). Delete
  rac_rift_apart.apworld from Archipelago's custom_worlds folder. RatchetRA's progress and repair
  backups are in rando_companion\randomizer_saves. Uninstalling does not reverse in-game changes.

LICENSES
  LICENSE.txt (APRiftApart), THIRD_PARTY_NOTICES.md, RatchetRA\LICENSE.txt and
  RatchetRA\CREDITS_AND_LICENSES.md. Ratchet & Clank: Rift Apart is (c) Sony Interactive
  Entertainment; this is an unofficial fan project and you need your own copy of the game.
