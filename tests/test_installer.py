"""Check config preservation with a temporary installer package and no game process."""

from pathlib import Path
import shutil
import subprocess
import sys

import pytest


POWERSHELL = shutil.which("pwsh") or shutil.which("powershell")
pytestmark = pytest.mark.skipif(sys.platform != "win32" or not POWERSHELL, reason="Windows installer")


@pytest.mark.parametrize("quoted,enabled", [(False, True), (True, True), (True, False)])
def test_installer_preserves_compatible_config(tmp_path: Path, quoted: bool, enabled: bool):
    package, game, ap = tmp_path / "package", tmp_path / "game", tmp_path / "ap"
    for folder in (package, game, ap):
        folder.mkdir()
    source = Path(__file__).resolve().parents[1] / "package" / "Install-APRiftApart.ps1"
    installer = package / source.name
    shutil.copy2(source, installer)
    for name in ["GAME_FOLDER/scripts/08_ap_events.lua", "GAME_FOLDER/scripts/20_ap_bridge.lua", "GAME_FOLDER/rivet.toml",
                 "helpers/steam/rando_give.dll", "helpers/epic/rando_give.dll", "rac_rift_apart.apworld"]:
        target = package / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("fixture", encoding="ascii")
    (game / "RiftApart.exe").touch()
    config = game / "rivet.toml"
    q = '"' if quoted else ""
    text = "".join(f"[{q}{section}{q}]\n{q}enabled{q} = true\n" for section in ("overlay", "scripts", "bridge"))
    text += f'{q}pipe_name{q} = "rivet_hook"\n[{q}renderdoc{q}]\n{q}enabled{q} = {str(enabled).lower()}\n'
    text += f'{q}dll_path{q} = "rando_give.dll"\n[custom]\nkeep = true\n'
    config.write_text(text, encoding="ascii")
    result = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-File", str(installer),
                             "-GameFolder", str(game), "-ArchipelagoFolder", str(ap), "-Yes"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert config.read_text() == (text if enabled else "fixture")
    saved = list((game / "APRiftApart_backup").glob("*/rivet.toml"))
    assert [p.read_text() for p in saved] == ([] if enabled else [text])
    assert (ap / "custom_worlds/rac_rift_apart.apworld").read_text() == "fixture"
    assert (game / "scripts/08_ap_events.lua").read_text() == "fixture"
