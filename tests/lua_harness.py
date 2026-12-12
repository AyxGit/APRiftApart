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

STAND_IN = r"""
HARNESS = { logs = {}, frames = {}, events = {}, notices = {}, frame_no = 0, clock = 0 }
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
  on_event = function(class, fn) H.events[class] = fn; return true end,
  notify = function(text) H.notices[#H.notices + 1] = tostring(text) end,
  scene_ready = function() return true end,
  hero = function() return 1 end,
  checkpoints = function() return {} end,
  hash = function() return 0 end,
}, { __index = function() return function() return nil end end })

function HARNESS.run_file(source, name) return assert(load(source, "@" .. name))() end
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

    @property
    def logs(self) -> list[str]:
        return list(self.h.logs.values())

    @property
    def notices(self) -> list[str]:
        return list(self.h.notices.values())
