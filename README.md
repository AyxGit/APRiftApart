# APRiftApart

Play **Ratchet & Clank: Rift Apart** on PC with friends in an [Archipelago](https://archipelago.gg)
multiworld. Your Gold Bolt might unlock a friend's next area. Opening a chest in their game could send you
a weapon, a gadget or coordinates for another planet.

**v0.4.10 is playable, but possibly unstable.** Back up your saves and use a fresh profile.
Story events can still send you to a locked planet or grant gear early.

## Quick setup

1. Use **Rift Apart 3.630.1.0** on Steam or Epic. Install [Archipelago 0.6.8+](https://github.com/ArchipelagoMW/Archipelago/releases)
   and [rivet_hook 2.0.1](https://github.com/neptuwunium/rivet_hook/releases) (`rivet_hook-release-vs.zip`).
   Follow the [hook installation steps](worlds/rac_rift_apart/docs/setup_en.md#install) before running the mod installer.
2. Close the game and client, extract **[APRiftApart-0.4.10.zip](https://github.com/AyxGit/APRiftApart/releases/download/v0.4.10/APRiftApart-0.4.10.zip)**
   and run `Install-APRiftApart.bat`. Use the full ZIP when upgrading so the client and Lua bridge match.
3. Send your [player YAML](worlds/rac_rift_apart/docs/setup_en.md#make-your-yaml) to the host.
   The host needs the [matching APWorld](https://github.com/AyxGit/APRiftApart/releases/download/v0.4.10/rac_rift_apart.apworld) to generate the room.
4. Open **Ratchet & Clank: Rift Apart Client** in the Archipelago Launcher, connect to your slot,
   then launch the game and choose **New Game**.

[Full setup and troubleshooting](worlds/rac_rift_apart/docs/setup_en.md) · [Game options](worlds/rac_rift_apart/docs/en_Ratchet%20&%20Clank%20Rift%20Apart.md) · [Release notes](https://github.com/AyxGit/APRiftApart/releases/tag/v0.4.10)

## What to expect

Pick up the wrench to skip the rest of the parade. You'll start in Nefarious City with two
random weapons by default. Use `/ship` in the client to reach the ship early. Finish by
defeating Emperor Nefarious or collecting your chosen number of Gold Bolts.

[Universal Tracker](https://github.com/FarisTheAncient/Archipelago/releases) is supported.
Connect it to the same slot to see reachable checks without your YAML.

## Credits

Built on MegaRay's [RatchetRA](https://github.com/ultramegaray0-lgtm/RatchetRA).

**AI disclosure** — AI tools contributed significantly to code, tests and documentation
alongside human development and hands-on playtesting.

[Playtest results](PLAYTEST.md) · [Development](DEVELOPMENT.md) · [TODO](TODO.md) · [MIT License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
