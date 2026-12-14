"""The Archipelago client for Ratchet & Clank: Rift Apart.

It connects to the Archipelago server like any other client, and to the game through rivet_hook's pipe bridge, where
lua/20_ap_bridge.lua (installed next to RatchetRA's scripts) answers. Every second it:

1. asks the game for its state (ap_status);
2. once connected to a slot, names the slot's seed so RatchetRA can make it (ap_set_seed);
3. reads the locations the game has checked (ap_checks) and sends the new ones to the server;
4. hands over the items the server sent that the game has not given yet (ap_receive);
5. reports the goal once it is reached, and shows item messages on the game's HUD (ap_say).

Level-up checks, progressive weapon caps and the slot's multipliers (world 0.2.0) live in the bridge: the client passes
the slot's options with ap_set_seed, Progressive items go through ap_receive like any other item, and the level-ups
come back with the other checks.

For playtests (world 0.3.0): /debug turns the bridge's trace on (every action it takes goes to rivet.log), and /report
saves what the bridge sees and reads from the game, with this client's side, to a file in Archipelago's logs folder.

World 0.4.0: with shop_checks the client scouts Ms. Zurkon's locations and tells the game what buying each weapon
sends (ap_shop_info), and lists what those still for sale send each time her shop opens (and on /shop); on
Windows it also writes it into her weapons' descriptions in the game's memory (vendor_text.py, /shop_text). With
death_link it tags its connection, sends a death when the game's count of them goes up (ap_status deaths=), and for a
death from someone else sets Ratchet's HP to 0 where ap_kill says it is (hero_health.py, Windows), then ap_killed.

World 0.4.1: the client does RatchetRA's companion's job (companion.py): it restores RatchetRA's progress for the seed
when the game starts and saves it whenever it changes, to the companion's own files, so Start-Companion.bat is no
longer needed (/companion off leaves the job to it).
"""

from __future__ import annotations

import asyncio
import os
import secrets
import time
from typing import Any

import Utils
from CommonClient import (ClientCommandProcessor, CommonContext, get_base_parser, gui_enabled, handle_url_arg, logger,
                          server_loop)
from NetUtils import ClientStatus, NetworkItem

from .bridge import DEFAULT_PIPE, BridgeError, LuaError, RivetBridge, parse_status, read_report
from .companion import Companion, CompanionError
from .items import GAME_NAME, ITEMS, ITEM_ID_TO_KEY
from .locations import LOCATION_ID_TO_KEY, LOCATION_KEY_TO_ID, LOCATIONS
from .hero_health import parse_answer, zero_health
from .progress import ProgressSync
from .repairs import Repairs, expected_items
from .ship import ShipShortcut
from .story import StoryAudit
from .vendor_text import ProcessMemory, VendorText, lock_labels, reward_text

PROTOCOL = "4"
MULTIPLIERS = ("bolt_multiplier", "raritanium_multiplier", "weapon_xp_multiplier", "hero_xp_multiplier")
POLL_SECONDS = 1.0
ITEMS_PER_CALL = 20
MESSAGES_PER_POLL = 3
COMPANION_WARNING_SECONDS = 30
COMPANION_SECONDS = 2.0               # how often RatchetRA's progress is looked at for a save

STATE_HELP = {
    "no_ratchetra": "RatchetRA's scripts are not loaded. Install RatchetRA's full release in the game's scripts folder.",
    "waiting": "the game is waiting for this client to connect to the Archipelago server.",
    "generating": "RatchetRA is preparing the seed.",
    "restoring": "waiting for this seed's saved progress to be restored. The client does that itself once it finds "
                 "the game's folder; with /companion off, RatchetRA's Start-Companion.bat does. To play without "
                 "saving, type /unsaved (progress is then not saved between game sessions).",
    "wrong_seed": "the game has a different seed loaded. Make sure 04_rando_settings.lua says seed = \"random\", "
                  "then restart the game.",
    "failed": "RatchetRA could not make the seed.",
    "ready": "connected.",
}


ECONOMY_HELP = {
    "off": "not set in the game yet",
    "waiting": "waiting for a level to load the game's economy settings",
    "on": "set in the game",
    "error": "the game refused them",
}


SHUFFLE_HELP = {
    "on": "on: planets open with their Coordinates, Nefarious City is the hub",
    "waiting": "on, starting with your next New Game (the hub starts once the opening parade is over)",
    "off": "OFF for a moment: the bridge switches it back on (it starts with your next New Game)",
    "unknown": "not reported by the game",
}


CAPS_HELP = {
    "off": "off",
    "waiting": "waiting for RatchetRA to find your weapons (until then weapons level as normal; "
               "their level checks still wait for the Progressive items)",
    "on": "held in the game",
    "error": "the game refused an XP write",
}


class RiftApartCommandProcessor(ClientCommandProcessor):
    ctx: RiftApartContext

    def _cmd_game(self) -> bool:
        """Show what the game side reports."""
        status = self.ctx.game_status
        if not status:
            logger.info("The game is not connected.")
            return True
        logger.info(f"Game: {STATE_HELP.get(status.get('state', ''), status.get('state'))}")
        logger.info(f"RatchetRA {status.get('release')} (kit {status.get('kit')}), bridge {status.get('bridge')}, "
                    f"seed {status.get('seed') or '-'}, items given {status.get('received')}, "
                    f"locations checked {status.get('checked')} (level-ups {status.get('levels', '0')}), "
                    f"Gold Bolts {status.get('bolts')}")
        if self.ctx.delivery_problem:
            logger.warning(self.ctx.delivery_problem)
        if self.ctx.slot_data.get("goal") == "gold_bolts":
            logger.info("Gold Bolts confirmed by Archipelago: %d of %d required.",
                        self.ctx.progress.gold_bolts(self.ctx), self.ctx.slot_data.get("gold_bolts_required", 25))
        if "shuffle" in status:
            logger.info(f"Planet shuffle: {SHUFFLE_HELP.get(status['shuffle'], status['shuffle'])}")
        wanted = {k: self.ctx.slot_data.get(k, 1) for k in MULTIPLIERS if self.ctx.slot_data.get(k, 1) != 1}
        econ = status.get("econ", "off")
        if wanted:
            text = ", ".join(f"{k.replace('_multiplier', '').replace('_', ' ')} x{v}" for k, v in wanted.items())
            logger.info(f"Multipliers {text}: {ECONOMY_HELP.get(econ, econ)}"
                        + (f" ({status['econ_error']})" if status.get("econ_error") else ""))
        if self.ctx.slot_data.get("progressive_weapons"):
            caps = status.get("caps", "off")
            logger.info(f"Progressive weapon level caps: {CAPS_HELP.get(caps, caps)}"
                        + (f" ({status['caps_error']})" if status.get("caps_error") else ""))
        if self.ctx.slot_data.get("shop_checks"):
            owned = status.get("shop_owned", "0")
            logger.info(f"Shop checks: {status.get('shop', '0')} of Ms. Zurkon's weapons checked"
                        + (f" ({owned} this session because you had them already)" if owned != "0" else "")
                        + f"; the game knows what {status.get('shop_info', '0')} of them send")
            logger.info("Shop helper %s, %s pending, %s removals dispatched",
                        status.get("shop_helper", "missing"), status.get("shop_pending", "0"), status.get("shop_sent", "0"))
            if status.get("shop_error"):
                logger.warning("Last shop problem was %s", status["shop_error"])
            text = self.ctx.vendor_text
            logger.info("Her weapon descriptions: " + ("off (/shop_text on)" if self.ctx.vendor_text_off else
                        f"{len(text.mine)} say what they send" + (f" ({text.problem})" if text.problem else "")))
        limit = int(self.ctx.slot_data.get("raritanium_checks") or 0)
        if limit:
            logger.info(f"Raritanium checks: {status.get('raritanium', '0')} collected of {limit} (one every 25; "
                        f"Raritanium from Archipelago isn't counted)")
        if self.ctx.slot_data.get("death_link"):
            logger.info(f"DeathLink on: {status.get('deaths', '0')} deaths in this game session"
                        + (f"; a death from {self.ctx.pending_kill} is waiting to be passed on" if self.ctx.pending_kill
                           else ""))
        return True

    def _cmd_companion(self, setting: str = "") -> bool:
        """Save and restore RatchetRA's progress in this client (/companion on, the default), or leave it to
        RatchetRA's Start-Companion.bat (/companion off)."""
        setting = setting.lower()
        if setting not in ("", "on", "off"):
            logger.info("Usage: /companion on, or /companion off")
            return False
        if setting:
            self.ctx.companion_on = setting == "on"
        job = self.ctx.companion
        if not self.ctx.companion_on:
            logger.info("RatchetRA's progress: saved by RatchetRA's Start-Companion.bat (/companion on: by this client).")
        else:
            where = job.save_dir or "the game's folder (not found yet)"
            logger.info(f"RatchetRA's progress: saved by this client to {where}; {job.saves} saves this session"
                        + (f"; restored from {job.restored_from}" if job.restored_from else "")
                        + (f" ({job.problem})" if job.problem else ""))
        return True

    def _cmd_unsaved(self) -> bool:
        """Start without RatchetRA's companion. RatchetRA's progress is then NOT saved between game sessions."""
        self.ctx.want_unsaved = True
        logger.info("Starting without the companion as soon as the seed is ready.")
        return True

    def _cmd_debug(self, setting: str = "") -> bool:
        """Turn the game's debug trace on or off (/debug on, /debug off): every action of the bridge goes to rivet.log."""
        setting = setting.lower()
        if setting not in ("", "on", "off"):
            logger.info("Usage: /debug on, or /debug off")
            return False
        self.ctx.want_debug = (setting == "on") if setting else not self.ctx.want_debug
        logger.info(f"Debug trace {'on: every action of the game bridge goes to rivet.log' if self.ctx.want_debug else 'off'}.")
        return True

    def _cmd_report(self) -> bool:
        """Save a playtest report: what the game bridge sees, reads from the game and did last."""
        self.ctx.want_report = True
        logger.info("Asking the game for a report.")
        return True

    def _cmd_story(self, mode: str = "") -> bool:
        """Compare story checks with live missions. /story watch follows changes, /story off stops."""
        return self.ctx.story.request(self.ctx, mode.lower())

    def _cmd_stuck(self, *note: str) -> bool:
        """Save a local travel snapshot and print a reference to share with Codex. Optional short note."""
        status = self.ctx.game_status
        if not self.ctx.seed_text or status.get("state") != "ready" or status.get("seed") != self.ctx.seed_text:
            logger.warning("Connect the matching game and slot before using /stuck.")
            return False
        self.ctx.stuck_request = (self.ctx.seed_text, int(status["run"]), " ".join(note)[:300])
        return True

    def _cmd_ship(self) -> bool:
        """Return to the city ship. Jump at the prompt to board. The game may autosave."""
        status = self.ctx.game_status
        if not self.ctx.seed_text or status.get("state") != "ready" or status.get("seed") != self.ctx.seed_text:
            logger.warning("Connect the matching game and Archipelago slot before using /ship.")
            return False
        self.ctx.ship_request = (self.ctx.seed_text, int(status.get("run", 0)))
        return True

    def _cmd_audit(self) -> bool:
        """Compare your local planets, gadgets and base weapons with this slot's AP receipts."""
        return self.ctx.repairs.queue(self.ctx, "audit")

    def _cmd_repair(self, action: str = "", *item: str) -> bool:
        """Preview local match/add/remove <item>, then apply or cancel. Use list for names."""
        return self.ctx.repairs.queue(self.ctx, action, *item)

    def _cmd_shop(self) -> bool:
        """List what buying each of Ms. Zurkon's weapons still for sale sends (with shop_checks)."""
        if not self.ctx.slot_data.get("shop_checks"):
            logger.info("This slot has no shop checks.")
            return False
        self.ctx.want_shop_list = True
        return True

    def _cmd_shop_text(self, setting: str = "") -> bool:
        """Ms. Zurkon's weapon descriptions say what buying each one sends: /shop_text on or /shop_text off."""
        if setting.lower() not in ("on", "off"):
            text = self.ctx.vendor_text
            state = "off" if self.ctx.vendor_text_off else (
                f"on, {len(text.mine)} descriptions changed" + (f" ({text.problem})" if text.problem else ""))
            logger.info(f"Weapon descriptions: {state}. Use /shop_text on or /shop_text off.")
            return setting == ""
        self.ctx.vendor_text_off = setting.lower() == "off"
        self.ctx.vendor_text_next = 0.0
        if self.ctx.vendor_text_off:
            logger.info(f"Weapon descriptions: back to the game's own ({self.ctx.vendor_text.restore()} changed back).")
        return True

    def _cmd_resync(self) -> bool:
        """Read this run's checks again and retry any the server hasn't confirmed."""
        self.ctx.reset_progress()
        logger.info("Unconfirmed location checks will be retried.")
        return True


class RiftApartContext(CommonContext):
    game = GAME_NAME
    items_handling = 0b111          # our own items too: the game never pays its own locations
    command_processor = RiftApartCommandProcessor

    def __init__(self, server_address: str | None, password: str | None, pipe_name: str = DEFAULT_PIPE) -> None:
        super().__init__(server_address, password)
        self.bridge = RivetBridge(pipe_name)
        self.game_status: dict[str, str] = {}
        self.last_problem = ""
        self.slot_data: dict[str, Any] = {}
        self.reset_progress()
        self.hud_messages: list[str] = []
        self.message_seed: str | None = None
        self.announced_sends: set[tuple[int, int]] = set()
        self.want_unsaved = False
        self.restoring_since: float | None = None
        self.options_sent = False         # the slot's options reached the game's bridge (ap_set_seed)
        self.last_econ_error = ""
        self.want_debug = False           # /debug: the bridge's trace (ap_status says whether it is on)
        self.want_report = False          # /report: asked for, answered at the next poll
        self.ship_request: tuple[str, int] | None = None
        self.stuck_request: tuple[str, int, str] | None = None
        self.report_dir: str | None = None    # where reports go (default: Archipelago's logs folder)
        self.deaths_seen: int | None = None   # the game's death count last seen (None: not looked at yet)
        self.pending_kill: str | None = None  # a DeathLink from someone else, until the game has passed it on
        self.open_game_memory = ProcessMemory  # () -> the game's memory (tests put a stand-in here)
        self.kill_next = 0.0                  # when to try a kill that failed again
        self.kill_problem: str | None = None
        self.want_scout = False               # shop_checks: ask the server what Ms. Zurkon's weapons send
        self.shop_lines: list[list[str]] = [] # [location key, what buying it sends, its planet], for ap_shop_info
        self.shop_info_sent = False
        self.shop_problem = ""
        self.displayed_shop_checks: set[str] = set()
        self.locked_rows: set[str] = set()
        self.shop_run: tuple[str, int, str] | None = None
        self.shop_opens: int | None = None    # her shop's open count last seen (None: not looked at yet)
        self.want_shop_list = False
        self.shop_rewards: dict[str, str] = {}     # location key -> her weapon's description ("Reward: ...")
        self.vendor_text = VendorText(ProcessMemory)
        self.vendor_text_off = False
        self.vendor_text_busy = False
        self.vendor_text_next = 0.0
        self.shuffle_seen = ""                # planet shuffle as last told (ap_status shuffle=)
        self.companion = Companion(lambda expression: self.bridge.lua("return " + expression), log=logger.info)
        self.companion_on = True              # /companion: this client saves RatchetRA's progress
        self.companion_next = 0.0
        self.repairs = Repairs(logger.info)
        self.story = StoryAudit(logger.info)

    # ------------------------------------------------------------------ server
    async def server_auth(self, password_requested: bool = False) -> None:
        if password_requested and not self.password:
            await super().server_auth(password_requested)
        await self.get_username()
        await self.send_connect()

    def reset_progress(self) -> None:
        # Replacing the object also invalidates any poll still awaiting a reply.
        self.progress = ProgressSync(logger.info)
        self.delivery_problem = ""

    def on_package(self, cmd: str, args: dict) -> None:
        if cmd == "Connected":
            self.repairs.reset()
            self.story.reset()
            if self.message_seed != self.seed_text:
                self.hud_messages.clear()
                self.announced_sends.clear()
                self.message_seed = self.seed_text
            self.slot_data = args.get("slot_data") or {}
            self.options_sent = False
            self.reset_progress()
            self.deaths_seen = None
            self.pending_kill = None
            self.want_scout = bool(self.slot_data.get("shop_checks"))
            self.shop_lines = []
            self.shop_rewards = {}
            self.shop_info_sent = False
            self.shop_problem = ""
            self.displayed_shop_checks.clear()
            self.locked_rows.clear()
            self.shop_run = None
            self.vendor_text_next = 0.0
            if self.slot_data.get("ratchetra_kit") and self.game_status.get("kit") and \
                    self.slot_data["ratchetra_kit"] != self.game_status["kit"]:
                logger.warning(f"This slot was made for RatchetRA kit {self.slot_data['ratchetra_kit']}, the game "
                               f"runs kit {self.game_status['kit']}.")
        elif cmd == "PrintJSON" and args.get("type") == "ItemSend":
            self.queue_item_message(args)
        elif cmd == "LocationInfo":
            self.read_shop_scout(args.get("locations") or [])

    def read_shop_scout(self, locations: list) -> None:
        """What buying each of Ms. Zurkon's weapons sends, from the server's answer to our LocationScouts."""
        lines = []
        for entry in locations:
            item = NetworkItem(*entry)
            key = LOCATION_ID_TO_KEY.get(item.location)
            if not key or not key.startswith("vendor:"):
                continue
            try:
                name = self.item_names.lookup_in_slot(item.item, item.player)
            except KeyError:
                name = "an item"
            receiver = None if item.player == self.slot else str(self.player_names.get(item.player, item.player))
            text = f"sends {name} to {receiver}" if receiver else f"gives you {name}"
            lines.append([key, text, LOCATIONS[key].planet])
            self.shop_rewards[key] = reward_text(name, receiver)
        if lines:
            self.shop_lines = sorted(lines, key=lambda line: (LOCATIONS[line[0]].price, line[0]))    # cheapest first
            self.shop_info_sent = False

    def on_deathlink(self, data: dict[str, Any]) -> None:
        super().on_deathlink(data)
        self.pending_kill = str(data.get("source") or "someone")

    def queue_item_message(self, args: dict) -> None:
        item = NetworkItem(*args["item"])
        receiver = args.get("receiving")
        if item.player == self.slot and receiver is not None and receiver != self.slot:
            identity = (item.location, receiver)
            if item.location > 0 and identity in self.announced_sends:
                return
            try:
                name = self.item_names.lookup_in_slot(item.item, receiver)
            except KeyError:
                name = "an item"
            if item.location > 0:
                self.announced_sends.add(identity)
            self.hud_messages.append(f"Sent {name} to {self.player_names.get(receiver, f'Player {receiver}')}")

    def make_gui(self):
        ui = super().make_gui()
        ui.base_title = "Archipelago Ratchet & Clank: Rift Apart Client"
        return ui

    async def disconnect(self, allow_autoreconnect: bool = False) -> None:
        self.reset_progress()
        self.ship_request = None
        self.stuck_request = None
        self.repairs.reset()
        self.slot_data = {}
        if not self.vendor_text_busy:
            self.vendor_text.restore()
        await super().disconnect(allow_autoreconnect)

    # ------------------------------------------------------------------ game
    def problem(self, text: str) -> None:
        if text != self.last_problem:
            self.last_problem = text
            if text:
                logger.warning(text)

    async def game_call(self, function: str, *args: Any) -> str:
        return await asyncio.to_thread(self.bridge.call, function, *args)

    def supply_ship_nodes(self, seed: str, run: int, ticket: int) -> None:
        """The pipe can finish a city scan that exceeded the in-frame Lua budget."""
        def components(name: str, limit: int) -> list[int]:
            response = self.bridge.request(f"script.nodes {name} {limit}")
            nodes = response.get("result", {}).get("nodes", []) if response.get("ok") else []
            return [n["component"] for n in nodes if n.get("class") == name and isinstance(n.get("component"), int)]

        checks = components("CheckPlanetaryTravelAction", 8)
        volumes = components("OnEnterVolumeAction", 512) if checks else []
        self.bridge.call("ap_ship_nodes", seed, run, ticket, checks, volumes)

    @property
    def seed_text(self) -> str | None:
        # the server's seed name (RoomInfo): Archipelago 0.6.8 and later keep it in server_seed_name, and seed_name
        # stays empty unless a patch file set it
        seed = getattr(self, "server_seed_name", None) or self.seed_name
        if self.slot is None or not seed:
            return None
        return f"ap-{seed}-{self.slot}"

    async def tick(self) -> None:
        ship, self.ship_request = self.ship_request, None
        try:
            status = parse_status(await self.game_call("ap_status"))
        except LuaError as error:
            if "ap_status" in str(error):
                self.problem("The game answers, but lua/20_ap_bridge.lua is not loaded. Copy it into the game's "
                             "scripts folder next to RatchetRA's scripts and restart the game.")
            else:
                self.problem(f"Game error: {error}")
            return
        if status != self.game_status:
            if not self.game_status:
                logger.info(f"Game connected: RatchetRA {status.get('release')}, bridge {status.get('bridge')}")
            self.game_status = status
        if status.get("protocol") != PROTOCOL:
            self.problem(f"The game's bridge speaks protocol {status.get('protocol')}, this client {PROTOCOL}: "
                         f"install the matching lua/20_ap_bridge.lua.")
            return
        if self.slot_data.get("robot_disguise"):
            if "robot_disguise" not in status:
                self.problem("This slot needs the matching Lua bridge with Robot Disguise armor support.")
                return
            if (status.get("state") == "ready" and status.get("seed") == self.seed_text
                    and status["robot_disguise"] != "on"):
                self.problem("Robot Disguise armor checks are missing. Restart with the matching bridge and slot.")
                return
        if self.slot_data.get("independent_checks"):
            if "independent_checks" not in status:
                self.problem("This slot needs the 0.4.8 or newer Lua bridge for independent checks.")
                return
            if status["independent_checks"] != "on":
                self.options_sent = False
        if self.slot_data.get("require_omniglove"):
            if "glove" not in status:
                self.problem("This slot needs the Lua bridge with AP Omniglove support.")
                return
            if status["glove"] == "off":
                self.options_sent = False
        await self.playtest_requests(status)
        await self.story.tick(self, status)
        if (status.get("ship_scan") and not ship and status.get("state") == "ready"
                and self.seed_text and status.get("seed") == self.seed_text):
            try:
                await asyncio.to_thread(self.supply_ship_nodes, self.seed_text,
                                        int(status["run"]), int(status["ship_scan"]))
            except (BridgeError, LuaError, ValueError) as error:
                logger.debug("Could not finish the city ship scan: %s", error)
        if ship:
            seed, run = ship
            if (status.get("state") == "ready" and status.get("seed") == seed == self.seed_text
                    and status.get("run") == str(run)):
                try:
                    logger.info("%s", await self.game_call("ap_ship", seed, run))
                except LuaError as error:
                    logger.warning("Ship unavailable. Check the bridge installation. %s", error)
            else:
                logger.warning("Ship request cancelled because the active game or slot changed.")

        state = status.get("state", "")
        if state != "ready" or status.get("seed") != self.seed_text:
            self.repairs.reset()
            if self.progress.target:
                self.reset_progress()
        if self.companion_on and (state == "restoring" or (state == "ready" and time.monotonic() >= self.companion_next)):
            self.companion_next = time.monotonic() + COMPANION_SECONDS
            await self.run_companion()
        if self.seed_text is None:
            self.problem("Game found. Connect to the Archipelago server to start.")
            return
        if state == "waiting":
            state = await self.game_call("ap_set_seed", self.seed_text, self.slot_data)
            self.options_sent = True
            logger.info(f"Asked the game for seed {self.seed_text}.")
        elif status.get("seed") == self.seed_text:
            if self.wants_economy() and status.get("econ") == "off":
                self.options_sent = False     # the bridge lost the options (its scripts were loaded again)
            if not self.options_sent:
                await self.game_call("ap_set_seed", self.seed_text, self.slot_data)
                self.options_sent = True
        if state == "failed":
            self.problem(f"RatchetRA could not make the seed: {status.get('error', 'see rivet.log')}")
            return
        if state == "wrong_seed" or (status.get("seed") and status.get("seed") != self.seed_text):
            self.problem(STATE_HELP["wrong_seed"] + f" (the game has {status.get('seed')}, this slot is "
                                                    f"{self.seed_text})")
            return
        if state == "restoring":
            self.restoring_since = self.restoring_since or time.monotonic()
            if self.want_unsaved:
                await self.game_call("ap_start_unsaved")
                self.want_unsaved = False
            elif time.monotonic() - self.restoring_since > COMPANION_WARNING_SECONDS:
                self.problem("Waiting for " + STATE_HELP["restoring"])
            return
        if state != "ready":
            self.problem("")
            return
        self.restoring_since = None
        self.problem("")
        econ_error = status.get("econ_error", "") if status.get("econ") == "error" else ""
        if econ_error != self.last_econ_error:
            self.last_econ_error = econ_error
            if econ_error:
                logger.warning(f"The game refused the multipliers: {econ_error}")

        self.tell_shuffle(status.get("shuffle", ""))
        progress = self.progress
        if not await progress.sync(self, status):
            return
        await self.give_items(status)
        if progress is not self.progress or self.seed_text != status["seed"]:
            return
        await self.repairs.tick(self, status)
        await self.check_goal(status)
        await self.death_link(status)
        await self.shop(status)
        await self.show_messages()

    async def run_companion(self) -> None:
        """RatchetRA's companion's job: restore the seed's progress once, then save it whenever it changes."""
        try:
            await asyncio.to_thread(self.companion.step)
            problem = ""
        except (CompanionError, OSError, ValueError) as error:
            problem = str(error)
        except LuaError as error:
            problem = f"RatchetRA refused: {error}"
        if problem != self.companion.problem:
            self.companion.problem = problem
            if problem:
                logger.warning(f"Saving RatchetRA's progress: {problem}")

    def tell_shuffle(self, shuffle: str) -> None:
        """Planet shuffle, once per change: the seed's logic expects it on."""
        if shuffle == self.shuffle_seen or shuffle in ("", "unknown"):
            return
        self.shuffle_seen = shuffle
        if shuffle == "on":
            logger.info("Planet shuffle is on: planets open with their Coordinates, Nefarious City is your hub.")
        elif shuffle == "waiting":
            logger.warning("Planet shuffle is on and starts with your next New Game: this save is past the opening "
                           "parade, so it keeps the game's own story order. Start a New Game for this slot to play "
                           "the planets in any order (your items come again, checks already sent stay sent).")
        else:
            logger.warning("Planet shuffle reads OFF: the bridge switches it back on (an Archipelago seed always "
                           "plays with it). If this stays, send a /report.")

    async def playtest_requests(self, status: dict[str, str]) -> None:
        """/debug and /report, whatever state the game is in (a report is most useful when something is stuck)."""
        if self.stuck_request:
            seed, run, note = self.stuck_request
            self.stuck_request = None
            if (status.get("seed") == self.seed_text == seed and status.get("state") == "ready"
                    and status.get("run") == str(run)):
                await self.save_stuck(seed, run, note)
            else:
                logger.warning("Cancelled /stuck because the game or slot changed.")
        if status.get("state") == "no_ratchetra":
            if self.want_report:
                self.want_report = False
                logger.warning("No report: RatchetRA's scripts are not loaded in the game.")
            return
        if (status.get("debug") == "on") != self.want_debug:
            answer = await self.game_call("ap_debug", "on" if self.want_debug else "off")
            self.game_status["debug"] = answer
        if self.want_report:
            self.want_report = False
            try:
                report = await asyncio.to_thread(read_report, self.bridge)
            except LuaError as error:
                logger.warning("Could not read /report. %s", error)
                return
            objectives = await self.read_objectives()
            if objectives:
                report += f"\n\n== story objectives seen done ({len(objectives)}, in order)\n" + \
                          "\n".join(f"  {key}" for key in objectives)
            self.save_report(report)

    async def save_stuck(self, seed: str, run: int, note: str) -> None:
        ref = secrets.token_hex(4).upper()
        try:
            report = await self.game_call("ap_stuck", seed, run, ref)
            if not report.startswith(f"Rift Apart stuck {ref}\n"):
                logger.warning("Travel report unavailable (%s).", report)
                return
            folder = self.report_dir or Utils.user_path("logs")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"RiftApart_stuck_{ref}.txt")
            with open(path, "x", encoding="utf-8") as file:
                file.write(f"{report}\n{time.strftime('%Y-%m-%d %H:%M:%S')} | {note}\n")
        except (LuaError, BridgeError, OSError) as error:
            logger.warning("Could not save /stuck. Check the game connection, bridge and logs folder. %s", error)
            return
        logger.info("Local report saved to %s. Stay put and tell Codex “Rift stuck %s”.", path, ref)

    async def read_objectives(self) -> list[str]:
        """The story objectives the game reported done (ap_objectives, paged), for future objective checks."""
        keys: list[str] = []
        try:
            for page in range(1, 200):
                total, _, text = (await self.game_call("ap_objectives", page)).partition("|")
                keys += [key for key in text.split(",") if key]
                if not text or len(keys) >= int(total or 0):
                    break
        except (LuaError, ValueError):
            pass                # a bridge older than 0.4.1
        return keys

    def save_report(self, game_report: str) -> str:
        """Write the game's report, with this client's side, to a file; returns its path."""
        from . import WORLD_VERSION
        connected = bool(self.server and self.server.socket and not self.server.socket.closed)
        lines = [
            f"Ratchet & Clank: Rift Apart client {WORLD_VERSION} (protocol {PROTOCOL}), Archipelago "
            f"{Utils.__version__}, report of {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"server {'connected' if connected else 'not connected'}; slot made by world "
            f"{self.slot_data.get('world_version', '-')} for RatchetRA kit {self.slot_data.get('ratchetra_kit', '-')}",
            f"items from the server {len(self.items_received)}; locations checked on the server "
            f"{len(self.checked_locations)} of {len(self.server_locations)}; awaiting confirmation {len(self.progress.pending)}",
            f"delivery problem: {self.delivery_problem or 'none'}",
            "slot options: " + ", ".join(f"{k}={v}" for k, v in sorted(self.slot_data.items())
                                         if not isinstance(v, (dict, list))),
            "game status: " + ";".join(f"{k}={v}" for k, v in self.game_status.items()),
            "",
            game_report,
        ]
        folder = self.report_dir or Utils.user_path("logs")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"RiftApart_report_{time.strftime('%Y%m%d_%H%M%S')}.txt")
        with open(path, "w", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")
        for line in game_report.splitlines():
            logger.info(line)
        logger.info(f"Report saved to {path}. Send it with rivet.log from the game folder.")
        return path

    def wants_economy(self) -> bool:
        return any(self.slot_data.get(k, 1) != 1 for k in MULTIPLIERS)

    def delivery_status(self, problem: str) -> None:
        if problem == self.delivery_problem:
            return
        self.delivery_problem = problem
        if problem:
            logger.error(problem)
        else:
            logger.info("Item delivery resumed.")

    async def give_items(self, status: dict[str, str]) -> None:
        """Only send a contiguous prefix of recognized items for this poll's run."""
        progress, received = self.progress, self.items_received
        given = int(status["received"])
        if progress.target is None:
            return
        if given < len(received) and status.get("receipt_ack") != "1":
            self.delivery_status("Delivery paused. Install the matching Lua bridge to retry rejected items safely.")
            return
        while given < len(received):
            batch = []
            for index in range(given, min(len(received), given + ITEMS_PER_CALL)):
                item = received[index]
                key = ITEM_ID_TO_KEY.get(item.item)
                if key is None:
                    if batch:
                        break  # deliver the valid prefix first
                    self.delivery_status(f"Delivery paused at item {index + 1}: unknown ID {item.item}. "
                                         "Check the installed APWorld version. No later items have been given.")
                    return
                if item.location == -2 and item.player == 0:
                    sender = ""  # starting inventory
                elif item.player == self.slot:
                    sender = "your own world"
                elif item.player == 0:
                    sender = "Archipelago"
                else:
                    sender = str(self.player_names.get(item.player, f"Player {item.player}"))
                batch.append([key, sender, ITEMS[key].name])
            answer = await self.game_call("ap_receive", given + 1, batch, *progress.target)
            if progress is not self.progress or received is not self.items_received or self.seed_text != status["seed"]:
                return
            if answer == "wait":
                return
            if not answer.isdigit() or not given <= int(answer) <= given + len(batch):
                self.delivery_status(f"Unexpected delivery acknowledgment {answer!r}. Waiting for fresh game status.")
                return
            accepted = int(answer)
            if accepted < given + len(batch):
                reason = status.get("delivery_error") or f"Item {accepted + 1} ({batch[accepted - given][0]})"
                self.delivery_status(f"Delivery paused. {reason}. Retrying automatically. Check the bridge and kit.")
                return
            given = accepted
        self.delivery_status("")

    async def check_goal(self, status: dict[str, str]) -> None:
        # CommonClient retains this flag on reconnect and clears it on a slot change.
        if self.finished_game or self.slot_data.get("goal") is None:
            return
        if self.slot_data["goal"] == "gold_bolts":
            bolts = self.progress.gold_bolts(self)
            done = bolts >= int(self.slot_data.get("gold_bolts_required", 25))
        else:
            done = status.get("complete") == "1"
        if done:
            progress = self.progress
            await self.send_msgs([{"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL}])
            if self.progress is not progress:
                return
            self.finished_game = True
            logger.info("Goal complete!")

    async def death_link(self, status: dict[str, str]) -> None:
        """DeathLink: tag the connection, send the game's new deaths, pass on the ones from others."""
        wanted = bool(self.slot_data.get("death_link"))
        if wanted != ("DeathLink" in self.tags):
            await self.update_death_link(wanted)
        if not wanted:
            return
        deaths = int(status.get("deaths", "0"))
        if self.deaths_seen is None or deaths < self.deaths_seen:
            self.deaths_seen = deaths       # first look, or the game was started again: nothing new
        elif deaths > self.deaths_seen:
            self.deaths_seen = deaths
            await self.send_death(f"{self.player_names.get(self.slot, 'A player')} was defeated in Rift Apart.")
        if self.pending_kill is not None and time.monotonic() >= self.kill_next:
            await self.pass_on_death(self.pending_kill)

    KILL_RETRY = 5.0                 # seconds before a kill that failed is tried again

    async def pass_on_death(self, source: str) -> None:
        """Someone else's death: Ratchet's HP to 0 where the bridge says it is (it may say wait: a respawn)."""
        answer = await self.game_call("ap_kill", source)
        if answer == "ok":                         # a bridge that kills by itself
            self.pending_kill = None
            return
        target = parse_answer(answer)
        if target is None:
            return                                 # "wait:...": asked again next time
        result = await asyncio.to_thread(self.kill_hero, target)
        if result == "ok":
            await self.game_call("ap_killed", source)
            self.pending_kill, self.kill_problem = None, None
            logger.info(f"DeathLink from {source}: Ratchet's HP is set to 0.")
            return
        if os.name != "nt":
            self.pending_kill = None
            logger.warning(f"DeathLink from {source}: {result}.")
            return
        self.kill_next = time.monotonic() + self.KILL_RETRY
        if result != self.kill_problem:
            logger.warning(f"DeathLink from {source}: Ratchet could not be killed ({result}); trying again.")
        self.kill_problem = result

    def kill_hero(self, target: tuple[int, int, int]) -> str:
        try:
            memory = self.open_game_memory()
        except OSError as error:
            return str(error) or type(error).__name__
        try:
            return zero_health(memory, *target)
        except OSError as error:
            return str(error) or type(error).__name__
        finally:
            close = getattr(memory, "close", None)
            if close:
                close()

    async def shop(self, status: dict[str, str]) -> None:
        """Shop checks: find out what buying each of Ms. Zurkon's weapons sends, and tell the game."""
        if not self.slot_data.get("shop_checks"):
            return
        problem = status.get("shop_error") or status.get("lock_error", "")
        if status.get("shop_helper") != "ready":
            problem = "Install the matching AP shop helper and bridge. Purchases may keep the vanilla weapon."
        if problem and problem != self.shop_problem:
            logger.warning("Ms. Zurkon: %s", problem)
        self.shop_problem = problem
        locks = set(filter(None, status.get("shop_locked", "").split(",")))
        # The vendor and weapon wheel share a name. A stale vendor lock can
        # outlive the Lua session, or lag behind a starting item by a poll.
        # Never rename gear this slot has already received, even on reconnect.
        if locks:
            try:
                owned = expected_items(self.items_received)
            except ValueError:
                locks.clear()  # Unknown receipt. Leave the native names alone.
            else:
                locks = {weapon for weapon in locks if "weapon:" + weapon not in owned}
        if self.locked_rows != locks:
            self.locked_rows = locks
            self.vendor_text_next = 0.0
        checked = {LOCATION_ID_TO_KEY[lid] for lid in self.progress.pending
                   if LOCATION_ID_TO_KEY[lid].startswith("vendor:")}
        # A second client or earlier session may already have sent these checks.
        restored = sorted(key for key in self.shop_rewards if LOCATION_KEY_TO_ID[key] in self.checked_locations)
        checked.update(restored)
        if self.progress.target != self.shop_run:
            self.shop_run = self.progress.target
            self.shop_info_sent = False
        if checked != self.displayed_shop_checks:
            self.displayed_shop_checks = checked
            self.shop_info_sent = False
            self.vendor_text_next = 0.0
        if self.want_scout:
            self.want_scout = False
            ids = [LOCATION_KEY_TO_ID[key] for key in LOCATIONS if key.startswith("vendor:")]
            ids = [i for i in ids if i in self.server_locations]
            if ids:
                await self.send_msgs([{"cmd": "LocationScouts", "locations": ids, "create_as_hint": 0}])
        # again when the game lost it (its scripts were loaded again)
        remaining = [line for line in self.shop_lines if line[0] not in checked]
        if self.shop_lines and (not self.shop_info_sent or (remaining and status.get("shop_info") == "0")):
            await self.game_call("ap_shop_info", remaining, restored)
            self.shop_info_sent = True
        # her shop opened (the HUD cannot show anything over it): the list goes to this window
        opens = int(status.get("shop_opens", "0"))
        if self.shop_opens is not None and opens > self.shop_opens:
            self.want_shop_list = True
        self.shop_opens = opens
        if self.want_shop_list:
            self.want_shop_list = False
            await self.show_shop_list()
        await self.update_vendor_text()

    VENDOR_TEXT_EVERY = 10.0         # seconds between looks at her descriptions (a game restart loses them)
    VENDOR_TEXT_RETRY = 60.0         # after the game's text was not found (a search reads the game's whole memory)

    async def update_vendor_text(self) -> None:
        """Write what buying each weapon sends into her descriptions, and again after a game restart."""
        if not self.shop_rewards or self.vendor_text_off or self.vendor_text_busy:
            return
        if time.monotonic() < self.vendor_text_next:
            return
        self.vendor_text_busy = True
        try:
            labels = {key: "Done - already checked" if key in self.displayed_shop_checks else reward
                      for key, reward in self.shop_rewards.items()}
            labels.update(lock_labels(self.locked_rows, self.displayed_shop_checks))
            written = await asyncio.to_thread(self.vendor_text.apply, labels)
        finally:
            self.vendor_text_busy = False
        problem = self.vendor_text.problem
        self.vendor_text_next = time.monotonic() + (self.VENDOR_TEXT_RETRY if problem else self.VENDOR_TEXT_EVERY)
        if written:
            logger.info("Updated %d shop labels and descriptions.", written)

    async def show_shop_list(self) -> None:
        if not self.shop_lines:
            logger.info("Ms. Zurkon: the server has not said yet what her weapons send.")
            return
        text = await self.game_call("ap_shop_lines")
        lines = [line for line in (text or "").split("\n") if line]
        if not lines:
            logger.info("Ms. Zurkon: every weapon on the planets you can reach is bought.")
            return
        logger.info("Ms. Zurkon's weapons (planets you can reach, cheapest first):")
        for line in lines:
            logger.info(f"  {line}")

    async def show_messages(self) -> None:
        for _ in range(min(MESSAGES_PER_POLL, len(self.hud_messages))):
            if await self.game_call("ap_say", self.hud_messages[0]) != "ok":
                break
            self.hud_messages.pop(0)


async def game_loop(ctx: RiftApartContext) -> None:
    shortcut = ShipShortcut()
    next_press = 0.0
    while not ctx.exit_event.is_set():
        try:
            await ctx.tick()
        except BridgeError as error:
            ctx.reset_progress()
            ctx.repairs.reset()
            ctx.story.reset()
            if ctx.game_status:
                logger.info("Lost the game connection.")
                ctx.game_status = {}
                ctx.options_sent = False
            ctx.problem(str(error))
        except Exception as error:      # keep the client alive whatever the game answers
            logger.exception(f"Unexpected error talking to the game: {error}")
        deadline = time.monotonic() + POLL_SECONDS
        while not ctx.exit_event.is_set() and time.monotonic() < deadline:
            status = ctx.game_status
            active = (shortcut.available and ctx.seed_text and status.get("state") == "ready"
                      and status.get("seed") == ctx.seed_text and status.get("shuffle") == "on")
            if active and shortcut.pressed() and time.monotonic() >= next_press:
                next_press = time.monotonic() + 2  # some native pads briefly drop input on a warp
                ctx.ship_request = (ctx.seed_text, int(status.get("run", 0)))
                break
            try:
                await asyncio.wait_for(ctx.exit_event.wait(), min(0.05 if active else POLL_SECONDS,
                                                                  deadline - time.monotonic()))
            except asyncio.TimeoutError:
                pass


def launch(*args: str) -> None:
    async def main(parsed) -> None:
        ctx = RiftApartContext(parsed.connect, parsed.password, parsed.pipe)
        ctx.auth = parsed.name
        ctx.server_task = asyncio.create_task(server_loop(ctx), name="server loop")
        if gui_enabled:
            ctx.run_gui()
        ctx.run_cli()
        game_task = asyncio.create_task(game_loop(ctx), name="game loop")
        await ctx.exit_event.wait()
        ctx.server_address = None
        await game_task
        ctx.vendor_text.restore()
        ctx.vendor_text.close()
        await ctx.shutdown()

    import colorama

    Utils.init_logging("RiftApartClient", exception_logger="Client")
    parser = get_base_parser(description="Ratchet & Clank: Rift Apart Client, for RatchetRA with rivet_hook.")
    parser.add_argument("--name", default=None, help="Slot name to connect as.")
    parser.add_argument("--pipe", default=DEFAULT_PIPE, help="rivet_hook's pipe name ([bridge] pipe_name).")
    parser.add_argument("url", nargs="?", help="Archipelago connection url")
    parsed = handle_url_arg(parser.parse_args(args), parser=parser)

    colorama.just_fix_windows_console()
    asyncio.run(main(parsed))
    colorama.deinit()


if __name__ == "__main__":
    launch()
