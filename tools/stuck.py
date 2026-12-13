"""Read a live /stuck incident via the local mod. No AP connection or server commands."""

import argparse
from pathlib import Path
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "worlds" / "rac_rift_apart"))
from bridge import BridgeError, LuaError, RivetBridge, parse_status  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", nargs="?", help="Live eight-character reference. Omit to capture a new one.")
    parser.add_argument("--resume", action="store_true", help="Recheck an eligible landing. May trigger an autosave.")
    args = parser.parse_args()
    if args.resume and not args.reference:
        parser.error("--resume requires an existing /stuck reference")
    bridge = RivetBridge()
    if args.reference:
        print(bridge.call("ap_stuck_info", args.reference.upper(), args.resume))
        return
    status = parse_status(bridge.call("ap_status"))
    if status.get("state") != "ready":
        raise SystemExit("Wait for the game to be ready.")
    ref = secrets.token_hex(4).upper()
    report = bridge.call("ap_stuck", status["seed"], int(status["run"]), ref)
    if not report.startswith(f"Rift Apart stuck {ref}\n"):
        raise SystemExit(report)
    directory = Path(__file__).resolve().parents[1] / "dist" / "playtests"
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / f"RiftApart_stuck_{ref}.txt").open("x", encoding="utf-8") as output:
        output.write(report + "\n")
    print(report)


if __name__ == "__main__":
    try:
        main()
    except (BridgeError, LuaError) as error:
        raise SystemExit(str(error))
