"""companion.py (RatchetRA's companion in the client) against RatchetRA's real scripts in the Lua harness."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("lupa")

from lua_harness import ROOT, Game, ratchetra_dir  # noqa: E402

sys.path.insert(0, str(ROOT / "worlds" / "rac_rift_apart"))
from companion import Companion, CompanionError, Status, run_of  # noqa: E402

RATCHETRA = ratchetra_dir()
pytestmark = pytest.mark.skipif(RATCHETRA is None, reason="set RATCHETRA_DIR to a RatchetRA checkout")

SEED = "ap-12345678901234567890-1"
OPTIONS = {"armor_pods": True, "collectibles": True, "omega_weapons": True, "arsenal_restored_weapons": False}


def state(game: Game) -> str:
    return dict(p.split("=", 1) for p in game.call("ap_status").split(";") if "=" in p)["state"]


def seeded(seed: str = SEED) -> Game:
    game = Game(RATCHETRA)
    game.call("ap_set_seed", seed, OPTIONS)
    assert game.run_until(lambda: state(game) != "generating")
    assert state(game) == "restoring"
    return game


def companion(game: Game, folder: Path, logs: list[str] | None = None) -> Companion:
    now = [0.0]
    job = Companion(lambda expression: str(game.eval(expression)), game_folder=lambda: str(folder),
                    log=(logs.append if logs is not None else lambda _: None), clock=lambda: now[0])
    job.tick = lambda seconds=10.0: now.__setitem__(0, now[0] + seconds)
    return job


def saves(folder: Path) -> Path:
    return folder / "rando_companion" / "randomizer_saves"


def test_first_session_starts_fresh_and_saves(tmp_path: Path) -> None:
    game = seeded()
    logs: list[str] = []
    job = companion(game, tmp_path, logs)
    job.step()
    assert state(game) == "ready"
    assert "starting fresh" in logs[-1]
    lid = game.eval("RANDO.on_gold_bolt('Sargasso 2')")
    job.tick()
    job.step()
    files = list(saves(tmp_path).glob("rando_*.lua"))
    assert len(files) == 1
    text = files[0].read_text(encoding="utf-8")
    assert text.startswith("return {") and lid in text
    assert job.saves >= 1


def test_progress_comes_back_in_the_next_session(tmp_path: Path) -> None:
    first = seeded()
    job = companion(first, tmp_path)
    job.step()
    lid = first.eval("RANDO.on_gold_bolt('Sargasso 2')")
    job.tick()
    job.step()

    second = seeded()                       # the game restarted
    logs: list[str] = []
    companion(second, tmp_path, logs).step()
    assert state(second) == "ready"
    assert second.eval(f"RANDO.state.collected['{lid}']") is True
    assert "Restored" in logs[-1]


def test_nothing_is_saved_when_nothing_changed(tmp_path: Path) -> None:
    game = seeded()
    job = companion(game, tmp_path)
    job.step()
    job.tick()
    job.step()
    count = job.saves
    job.tick()
    job.step()
    assert job.saves == count


def test_saves_wait_their_turn(tmp_path: Path) -> None:
    game = seeded()
    job = companion(game, tmp_path)
    job.step()
    job.tick()
    job.step()
    game.eval("RANDO.on_gold_bolt('Sargasso 2')")
    job.step()                              # less than two seconds later: not yet
    path = next(saves(tmp_path).glob("rando_*.lua"))
    assert "goldbolt" not in path.read_text(encoding="utf-8")
    job.tick()
    job.step()
    assert "goldbolt" in path.read_text(encoding="utf-8")
    assert path.with_name(path.name + ".bak").is_file()


@pytest.mark.parametrize("damage", ["truncated", "incomplete_table", "missing"])
def test_a_damaged_save_falls_back_to_its_backup(tmp_path: Path, damage: str) -> None:
    first = seeded()
    job = companion(first, tmp_path)
    job.step()
    lid = first.eval("RANDO.on_gold_bolt('Sargasso 2')")
    job.tick()
    job.step()
    first.eval("RANDO.on_gold_bolt('Savali 1')")
    job.tick()
    job.step()
    path = next(saves(tmp_path).glob("rando_*.lua"))
    if damage == "missing":
        path.unlink()
    elif damage == "incomplete_table":
        fingerprint = Status(str(first.eval("rando_bridge_status()"))).fingerprint
        path.write_text('return {["fingerprint"]="' + fingerprint + '",["run"]=1}', encoding="utf-8")
    else:
        path.write_text("return { cut off", encoding="utf-8")

    second = seeded()
    logs: list[str] = []
    recovered = companion(second, tmp_path, logs)
    recovered.step()
    assert any("damaged" in line for line in logs)
    assert second.eval(f"RANDO.state.collected['{lid}']") is True
    backup = Path(str(path) + ".bak")
    good = backup.read_bytes()
    recovered.tick()
    recovered.step()
    assert backup.read_bytes() == good
    assert lid in path.read_text(encoding="utf-8")
    assert recovered.restored_from == str(backup)


@pytest.mark.parametrize("split", [False, True])
def test_save_and_restore_utf8_history(tmp_path: Path, split: bool) -> None:
    game = seeded()
    job = companion(game, tmp_path)
    job.step()
    # Place the first byte of a four-byte code point at the end of RatchetRA's 3000-byte chunk.
    game.lua.execute('RANDO.state.ap_note = ""; RANDO.mark_changed()')
    prefix = game.eval("rando_export_chunk(1)").split('["ap_note"]="')[0] + '["ap_note"]="'
    note = ("a" * (2999 - len(prefix.encode())) if split else "") + "🌌 Café"
    game.lua.globals().test_note = note
    game.lua.execute("RANDO.state.ap_note = test_note; RANDO.history('Café')")
    job.tick()
    job.step()
    second = seeded()
    companion(second, tmp_path).step()
    assert second.eval("RANDO.state.ap_note") == note
    assert "Café" in second.eval("table.concat(RANDO.state.history)")


def test_recover_older_backup_when_latest_two_are_damaged(tmp_path: Path) -> None:
    game = seeded()
    job = companion(game, tmp_path)
    job.step()
    for name in ("Sargasso 2", "Savali 1", "Savali 2", "Savali 3"):
        game.eval(f"RANDO.history('{name}')")
        job.tick()
        job.step()
    path = next(saves(tmp_path).glob("rando_*.lua"))
    path.write_bytes(b"\xff")
    Path(str(path) + ".bak").write_text("return { cut off", encoding="utf-8")
    second = seeded()
    recovered = companion(second, tmp_path)
    recovered.step()
    assert state(second) == "ready"
    history = second.eval("table.concat(RANDO.state.history)")
    assert "Savali 1" in history and "Savali 2" not in history
    recovered.tick()
    recovered.step()
    assert "Savali 1" in path.read_text(encoding="utf-8")


def test_interrupted_primary_replacement_leaves_readable_saves(tmp_path: Path, monkeypatch) -> None:
    import os

    game = seeded()
    job = companion(game, tmp_path)
    job.step()
    job.step()
    path = next(saves(tmp_path).glob("rando_*.lua"))
    before = path.read_bytes()
    game.eval("RANDO.history('next update')")
    job.tick()
    replace = os.replace

    def interrupted(src, dst):
        if Path(dst) == path:
            raise OSError("simulated interrupted replace")
        replace(src, dst)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupted)
        with pytest.raises(OSError, match="interrupted replace"):
            job.step()
    assert path.read_bytes() == before == Path(str(path) + ".bak").read_bytes()
    assert not list(path.parent.glob("*.tmp"))
    job.step()
    assert "next update" in path.read_text(encoding="utf-8")
    assert Path(str(path) + ".bak").read_bytes() == before


def test_blocked_receipt_survives_restart_without_replaying_currency(tmp_path: Path) -> None:
    first = seeded()
    job = companion(first, tmp_path)
    job.step()
    first.call("ap_receive", 1, [["filler:bolts:2500", ""], ["unknown", "Bob"]])
    job.step()
    second = seeded()
    companion(second, tmp_path).step()
    assert second.eval("RANDO.state.ap_received") == 1
    assert second.call("ap_receive", 1, [["filler:bolts:2500", ""], ["access:savali", "Bob"]]) == "2"
    assert second.eval("RANDO.state.access.savali and #RANDO.state.currency_queue == 1")


def test_a_damaged_save_without_backup_is_not_overwritten(tmp_path: Path) -> None:
    game = seeded()
    folder = saves(tmp_path)
    folder.mkdir(parents=True)
    fingerprint = Status(str(game.eval("rando_bridge_status()"))).fingerprint
    (folder / f"rando_{fingerprint}.lua").write_text("return { cut off", encoding="utf-8")
    job = companion(game, tmp_path)
    with pytest.raises(CompanionError):
        job.step()
    assert state(game) == "restoring"
    assert (folder / f"rando_{fingerprint}.lua").read_text(encoding="utf-8") == "return { cut off"


def test_a_save_of_another_seed_is_kept_aside(tmp_path: Path) -> None:
    game = seeded()
    folder = saves(tmp_path)
    folder.mkdir(parents=True)
    fingerprint = Status(str(game.eval("rando_bridge_status()"))).fingerprint
    (folder / f"rando_{fingerprint}.lua").write_text('return {["fingerprint"]="something else"}', encoding="utf-8")
    logs: list[str] = []
    companion(game, tmp_path, logs).step()
    assert state(game) == "ready"
    assert list(folder.glob("*.refused-*"))
    assert "refused" in logs[-1]


def test_a_new_game_keeps_the_finished_run(tmp_path: Path) -> None:
    game = seeded()
    job = companion(game, tmp_path)
    job.step()
    game.eval("RANDO.on_gold_bolt('Sargasso 2')")
    job.tick()
    job.step()
    game.eval("RANDO.reset_for_new_game('the prologue started')")
    job.tick()
    job.step()
    runs = list(saves(tmp_path).glob("rando_*.run*.lua"))
    assert len(runs) == 1 and "goldbolt" in runs[0].read_text(encoding="utf-8")


def test_without_the_game_folder_nothing_is_restored(tmp_path: Path) -> None:
    game = seeded()
    job = Companion(lambda e: str(game.eval(e)), game_folder=lambda: None, log=lambda _: None)
    with pytest.raises(CompanionError):
        job.step()
    assert state(game) == "restoring"


def test_run_number() -> None:
    assert run_of('return {["run"]=3,["x"]=1}') == "3"
    assert run_of("return {}") == ""


def test_run_number_is_the_top_level_one() -> None:
    text = 'return {["history"]={[1]="a {brace} \\"q\\" ["run"]=9"},["previous_run"]={["run"]=1},["run"]=2}'
    assert run_of(text) == "2"
