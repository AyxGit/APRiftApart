"""Run RatchetRA's scripts and lua/20_ap_bridge.lua in an embedded Lua 5.4, without the game.

rivet_hook's API is replaced by a small stand-in: nothing reaches a game, item deliveries stay in RatchetRA's state,
and frames are run by hand. That is enough to drive the bridge the way the client does (the same Lua chunks the
client sends through script.exec) and to watch what RatchetRA's runtime does with it.

Needs the ``lupa`` package and a RatchetRA checkout (RATCHETRA_DIR, or a RatchetRA folder next to this repository).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "worlds" / "rac_rift_apart"))
from bridge import lua_call  # noqa: E402  (the client's own chunk builder)

RATCHETRA_SCRIPTS = ["01_rando_data", "02_rando_generator", "03_rando_campaign", "04_rando_settings",
                     "05_rando_bindings", "06_rando_capabilities", "09_rando_real", "10_rando_runtime",
                     "11_rando_campaign", "12_rando_shop", "13_rando_armor", "14_rando_travel", "15_rando_hub"]
BRIDGE = ROOT / "lua" / "20_ap_bridge.lua"
EVENTS = ROOT / "lua" / "08_ap_events.lua"

STAND_IN = r"""
HARNESS = { logs = {}, frames = {}, events = {}, notices = {}, queued = {}, frame_no = 0, clock = 0, configs = {},
            components = { HeroHealth = "0000000060000000" },
            authored = {} }
local H = HARNESS
local function words(...)
  local t = {}
  for i = 1, select("#", ...) do t[#t + 1] = tostring((select(i, ...))) end
  return table.concat(t, " ")
end
rivet = setmetatable({
  log = function(...) H.logs[#H.logs + 1] = words(...) end,
  time = function() return H.clock end,
  frame = function() return H.frame_no end,
  on_frame = function(fn) H.frames[#H.frames + 1] = fn end,
  on_event = function(class, fn)
    H.events[class] = H.events[class] or {}
    table.insert(H.events[class], fn)
    return true
  end,
  -- configs: HARNESS.configs[id] = { _type = ..., field = value } (authored values in HARNESS.authored)
  configs = function(kind)
    local out = {}
    for id, cfg in pairs(H.configs) do
      if not kind or tostring(cfg._type):find(kind, 1, true) then out[#out + 1] = { id = id, type = cfg._type } end
    end
    table.sort(out, function(a, b) return a.id < b.id end)
    return out
  end,
  config = function(id)
    local cfg = H.configs[id]
    if not cfg then error("no config " .. tostring(id)) end
    local copy = {}
    for k, v in pairs(cfg) do copy[k] = v end
    return copy
  end,
  config_set = function(id, field, value)
    local cfg = H.configs[id]
    if not cfg then error("no config " .. tostring(id)) end
    if type(cfg[field]) ~= "number" then error("not a numeric field: " .. tostring(field)) end
    local before = cfg[field]
    cfg[field] = value
    H.config_writes = (H.config_writes or 0) + 1
    return before
  end,
  notify = function(text) H.notices[#H.notices + 1] = tostring(text) end,
  -- queued events: HARNESS.queued[i] = { name = ..., options = ... }; nothing is delivered (set HARNESS.queue_refused
  -- to make it fail as rivet_hook does for a path it cannot write)
  queue_event = function(name, options)
    if H.queue_refused then error(H.queue_refused) end
    H.queued[#H.queued + 1] = { name = name, options = options }
    return string.format("%016X", #H.queued)
  end,
  scene_ready = function() return true end,
  hero = function() return 1 end,
  -- the hero's components: HARNESS.components[name] = address (hex text), as rivet.component gives it
  component = function(handle, name)
    local address = H.components and H.components[name]
    if address then return { address = address, size = 248, handle = handle } end
    return nil
  end,
  checkpoints = function() return {} end,
  hash = function() return 0 end,
}, { __index = function() return function() return nil end end })

H.api = rivet.on_event
function HARNESS.run_file(source, name) return assert(load(source, "@" .. name))() end
-- a game event: every subscriber gets { class, fields }
function HARNESS.fire(class, fields)
  for _, fn in ipairs(H.events[class] or {}) do fn({ class = class, fields = fields or {} }) end
end
-- a config as a level load brings it: its authored values
function HARNESS.load_config(id, cfg)
  H.authored[id] = cfg
  local copy = {}
  for k, v in pairs(cfg) do copy[k] = v end
  H.configs[id] = copy
end
function HARNESS.frame(n)
  for _ = 1, n or 1 do
    H.frame_no = H.frame_no + 1
    H.clock = H.clock + 1 / 60
    for _, fn in ipairs(H.frames) do fn(1 / 60) end
  end
end
"""


def ratchetra_dir() -> Path | None:
    for candidate in (os.environ.get("RATCHETRA_DIR"), ROOT.parent / "RatchetRA"):
        if candidate and (Path(candidate) / "SOURCE" / "Lua" / "10_rando_runtime.lua").is_file():
            return Path(candidate)
    return None


class Game:
    """One game session: RatchetRA plus the bridge, loaded into a fresh Lua state."""

    def __init__(self, ratchetra: Path, settings: str | None = None, bridge: bool = True) -> None:
        import lupa.lua54 as lupa

        self.lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(STAND_IN)
        self.h = self.lua.globals().HARNESS
        lua_dir = ratchetra / "SOURCE" / "Lua"
        for name in RATCHETRA_SCRIPTS:
            if bridge and name == "09_rando_real":
                self.h.run_file(EVENTS.read_text(encoding="utf-8"), EVENTS.name)
            source = (lua_dir / f"{name}.lua").read_text(encoding="utf-8")
            if name == "04_rando_settings" and settings is not None:
                source = settings
            self.h.run_file(source, f"{name}.lua")
        self.lua.execute("RANDO.GEN_BUDGET = 1000")      # no need to slice generation over frames here
        if bridge:
            self.h.run_file(BRIDGE.read_text(encoding="utf-8"), BRIDGE.name)

    # what the client sends through script.exec
    def call(self, function: str, *args) -> str:
        value = self.lua.execute(lua_call(function, *args))
        return "ok" if value is None else str(value)

    def frame(self, n: int = 1) -> None:
        self.h.frame(n)

    def run_until(self, check, frames: int = 600) -> bool:
        for _ in range(frames):
            if check():
                return True
            self.frame()
        return check()

    def eval(self, expression: str):
        return self.lua.eval(expression)

    def fire(self, event: str, **fields) -> None:
        """A game event, as rivet_hook delivers it to its subscribers."""
        self.h.fire(event, self.lua.table_from(fields))

    def load_config(self, config_id: str, kind: str, **fields) -> None:
        """A config as a level load brings it, with its authored values."""
        self.h.load_config(config_id, self.lua.table_from({"_type": kind, **fields}))

    def config(self, config_id: str) -> dict:
        return dict(self.h.configs[config_id].items())

    def weapon_records(self, **xp: int) -> None:
        """A stand-in for RatchetRA's Omega module once it found the weapon records (its XP read and write)."""
        self.lua.execute("""
            HARNESS.xp = {}
            RANDO_OMEGA = RANDO_OMEGA or {}
            RANDO_OMEGA.inv = { records = {} }
            RANDO_OMEGA.offset = function() return 136 end
            RANDO_OMEGA.xp_holder = function(w)
              if HARNESS.xp[w] then return { w = w, xp = HARNESS.xp[w] } end
            end
            RANDO_OMEGA.xp_write = function(h, amount)
              HARNESS.xp[h.w] = h.xp + amount
              return HARNESS.xp[h.w]
            end
        """)
        for weapon, value in xp.items():
            self.set_xp(weapon, value)

    def set_xp(self, weapon: str, value: int) -> None:
        self.h.xp[weapon] = value
        self.lua.execute(f"RANDO_OMEGA.inv.records['{weapon}'] = RANDO_OMEGA.inv.records['{weapon}'] or {{}}")

    def xp(self, weapon: str) -> int:
        return self.h.xp[weapon]

    @property
    def logs(self) -> list[str]:
        return list(self.h.logs.values())

    @property
    def notices(self) -> list[str]:
        return list(self.h.notices.values())
