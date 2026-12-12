"""Talking to rivet_hook's pipe bridge, and through it to lua/20_ap_bridge.lua.

rivet_hook serves one request per connection on ``\\\\.\\pipe\\<name>``: a 4-byte little-endian length, then that many
bytes of UTF-8. The request is one command line; the answer is JSON (``{"ok": true, "result": {...}}``). The command
used here is ``script.exec <lua chunk>``, whose result is ``{"value": "<what the chunk returned, as text>"}``.
The answer is cut at 4095 characters, so every bridge function returns short text.

RatchetRA's companion uses the same pipe. rivet_hook serves one client at a time and rebuilds the pipe between
connections, so a refused connection is retried.
"""

from __future__ import annotations

import json
import struct
import time
from typing import Any

HEADER = struct.Struct("<I")
DEFAULT_PIPE = "rivet_hook"


class BridgeError(Exception):
    """The game, rivet_hook or its pipe bridge cannot be reached."""


class LuaError(Exception):
    """The game answered, but the Lua chunk failed."""


def lua_quote(text: str) -> str:
    """A Lua string literal for any text (bytes outside printable ASCII are written as \\ddd escapes)."""
    out = ['"']
    for byte in text.encode("utf-8"):
        char = chr(byte)
        if char in '"\\':
            out.append("\\" + char)
        elif 32 <= byte < 127:
            out.append(char)
        else:
            out.append(f"\\{byte:03d}")
    out.append('"')
    return "".join(out)


def to_lua(value: Any) -> str:
    """A Lua constructor for plain Python data (None, bool, int, float, str, list, tuple, dict with str keys)."""
    if value is None:
        return "nil"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        return lua_quote(value)
    if isinstance(value, (list, tuple)):
        return "{" + ",".join(to_lua(v) for v in value) + "}"
    if isinstance(value, dict):
        return "{" + ",".join(f"[{lua_quote(str(k))}]={to_lua(v)}" for k, v in value.items()) + "}"
    raise TypeError(f"cannot pass {type(value).__name__} to Lua")


def lua_call(function: str, *args: Any) -> str:
    """``return function(args...)``"""
    return f"return {function}({','.join(to_lua(a) for a in args)})"


class RivetBridge:
    def __init__(self, pipe_name: str = DEFAULT_PIPE, retries: int = 3) -> None:
        self.path = rf"\\.\pipe\{pipe_name}"
        self.retries = retries

    def request(self, line: str) -> dict:
        last: Exception | None = None
        payload = line.encode("utf-8")
        for attempt in range(self.retries):
            try:
                with open(self.path, "r+b", buffering=0) as pipe:
                    pipe.write(HEADER.pack(len(payload)) + payload)
                    (length,) = HEADER.unpack(self._read(pipe, HEADER.size))
                    return json.loads(self._read(pipe, length).decode("utf-8", "replace"))
            except OSError as error:
                last = error
                time.sleep(0.2 * (attempt + 1))
        raise BridgeError(f"cannot reach {self.path} ({last}): is the game running with rivet_hook's "
                          f"[bridge] enabled = true?")

    def lua(self, chunk: str) -> str:
        answer = self.request("script.exec " + chunk)
        if not answer.get("ok"):
            raise LuaError(str(answer.get("error")))
        return str((answer.get("result") or {}).get("value", ""))

    def call(self, function: str, *args: Any) -> str:
        return self.lua(lua_call(function, *args))

    @staticmethod
    def _read(pipe, count: int) -> bytes:
        chunks, remaining = [], count
        while remaining:
            chunk = pipe.read(remaining)
            if not chunk:
                raise OSError("the pipe closed mid-message")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)


def parse_status(text: str) -> dict[str, str]:
    """``ap_status()``'s ``key=value;key=value`` text."""
    fields = {}
    for part in text.split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            fields[key] = value
    return fields
