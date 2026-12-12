"""Pack worlds/rac_rift_apart into dist/rac_rift_apart.apworld, and copy the bridge next to it.

    python tools/build_apworld.py

An .apworld is a zip holding the world's folder. Tests and caches are left out.
"""

from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORLD = ROOT / "worlds" / "rac_rift_apart"
DIST = ROOT / "dist"
SKIP_DIRS = {"__pycache__", "test"}


def main() -> int:
    manifest = json.loads((WORLD / "archipelago.json").read_text(encoding="utf-8"))
    DIST.mkdir(exist_ok=True)
    target = DIST / f"{WORLD.name}.apworld"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as apworld:
        for path in sorted(WORLD.rglob("*")):
            relative = path.relative_to(WORLD)
            if path.is_dir() or SKIP_DIRS & set(relative.parts) or path.suffix in (".pyc", ".pyo"):
                continue
            apworld.write(path, f"{WORLD.name}/{relative.as_posix()}")
    shutil.copy2(ROOT / "lua" / "20_ap_bridge.lua", DIST / "20_ap_bridge.lua")
    print(f"wrote {target.relative_to(ROOT)} (world {manifest['world_version']}) and dist/20_ap_bridge.lua")
    return 0


if __name__ == "__main__":
    sys.exit(main())
