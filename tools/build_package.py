"""Build the one-download package: RatchetRA's player release, the bridge, both helpers, the apworld and the installer.

    python tools/build_package.py <RatchetRA v0.75 player release: its .zip or its extracted folder>

Writes dist/APRiftApart-<version>.zip. rivet_hook is not included. Every RatchetRA file is checked against the
release's own SHA256SUMS.txt, and its rando_give.dll against the hash epic/README.md gives for RatchetRA's helper, so
the package only ever carries RatchetRA's files as released. RatchetRA's companion window is left out: the
Archipelago client does its job (worlds/rac_rift_apart/companion.py).
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
RELEASE = "v0.75"
STEAM_HELPER_SHA256 = "8055703e7dd7f48e16aa5a081d6795c15d515a52802bd0d70aafe88b54640744"
EPIC_HELPER_SHA256 = "ad629fa93044af11b309d066d6a769142c992533204cc15934bbdcd99fd2604f"
LEFT_OUT = {"GAME_FOLDER/rando_companion/RandoCompanion.ps1", "GAME_FOLDER/rando_companion/Start-Companion.bat"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_release(source: Path) -> dict[str, bytes]:
    """Every file of the release by its path inside the release folder."""
    files: dict[str, bytes] = {}
    if source.is_file():
        with zipfile.ZipFile(source) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            top = {n.split("/", 1)[0] for n in names}
            prefix = (top.pop() + "/") if len(top) == 1 and all("/" in n for n in names) else ""
            for n in names:
                files[n[len(prefix):]] = z.read(n)
    else:
        for p in sorted(source.rglob("*")):
            if p.is_file():
                files[p.relative_to(source).as_posix()] = p.read_bytes()
    return files


def check_release(files: dict[str, bytes]) -> None:
    version = files.get("VERSION.txt", b"").decode("utf-8", "replace")
    if f"Randomizer {RELEASE}" not in version:
        raise SystemExit(f"not RatchetRA's {RELEASE} player release (VERSION.txt: {version.strip()[:80]!r})")
    sums = {}
    for line in files["SHA256SUMS.txt"].decode("utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            digest, name = line.split(None, 1)
            sums[name.strip()] = digest.lower()
    for name, data in files.items():
        if name == "SHA256SUMS.txt":
            continue
        if sums.get(name) != sha256(data):
            raise SystemExit(f"{name} does not match the release's SHA256SUMS.txt")
    for name in sums:
        if name not in files:
            raise SystemExit(f"{name} is missing from the release")
    if sha256(files["GAME_FOLDER/rando_give.dll"]) != STEAM_HELPER_SHA256:
        raise SystemExit("the release's rando_give.dll is not RatchetRA v0.75's helper")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    files = read_release(Path(sys.argv[1]))
    check_release(files)
    subprocess.run([sys.executable, str(ROOT / "tools" / "build_apworld.py")], check=True)
    version = json.loads((ROOT / "worlds" / "rac_rift_apart" / "archipelago.json").read_text(encoding="utf-8"))["world_version"]
    epic = (ROOT / "epic" / "rando_give.dll").read_bytes()
    if sha256(epic) != EPIC_HELPER_SHA256:
        raise SystemExit("epic/rando_give.dll is not the build epic/README.md describes")

    out: dict[str, bytes] = {}
    for name, data in files.items():
        if name.startswith("GAME_FOLDER/") and name not in LEFT_OUT and name != "GAME_FOLDER/rando_give.dll":
            out[name] = data
    out["GAME_FOLDER/scripts/20_ap_bridge.lua"] = (DIST / "20_ap_bridge.lua").read_bytes()
    out["helpers/steam/rando_give.dll"] = files["GAME_FOLDER/rando_give.dll"]
    out["helpers/epic/rando_give.dll"] = epic
    out["helpers/epic/README.md"] = (ROOT / "epic" / "README.md").read_bytes()
    out["rac_rift_apart.apworld"] = (DIST / "rac_rift_apart.apworld").read_bytes()
    for name in ("Install-APRiftApart.ps1", "Install-APRiftApart.bat"):
        out[name] = (ROOT / "package" / name).read_bytes()
    readme = (ROOT / "package" / "README.txt").read_text(encoding="utf-8")
    out["README.txt"] = readme.replace("{version}", version).replace("{ratchetra}", RELEASE).replace("\n", "\r\n").encode("utf-8")
    out["LICENSE.txt"] = (ROOT / "LICENSE").read_bytes()
    out["THIRD_PARTY_NOTICES.md"] = (ROOT / "THIRD_PARTY_NOTICES.md").read_bytes()
    for name in ("LICENSE.txt", "CREDITS_AND_LICENSES.md", "VERSION.txt"):
        out[f"RatchetRA/{name}"] = files[name]

    sums = "".join(f"{sha256(data)}  {name}\n" for name, data in sorted(out.items()))
    out["SHA256SUMS.txt"] = sums.encode("ascii")
    DIST.mkdir(exist_ok=True)
    target = DIST / f"APRiftApart-{version}.zip"
    folder = f"APRiftApart-{version}"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(out.items()):
            info = zipfile.ZipInfo(f"{folder}/{name}", date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    target.write_bytes(buf.getvalue())
    print(f"wrote {target.relative_to(ROOT)}: {len(out)} files, RatchetRA {RELEASE}, world {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
