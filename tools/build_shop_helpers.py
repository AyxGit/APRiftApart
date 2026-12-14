"""Build AP shop helpers from the unmodified RatchetRA v0.75 checkout with LLVM 18.1.8."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SHOP = ROOT / "native" / "ap_shop.h"
CHECKPOINT = ROOT / "native" / "ap_checkpoint.h"
ARENA = ROOT / "native" / "ap_arena.h"
STOCK = {
    "epic": "ad629fa93044af11b309d066d6a769142c992533204cc15934bbdcd99fd2604f",
    "steam": "8055703e7dd7f48e16aa5a081d6795c15d515a52802bd0d70aafe88b54640744",
}


def extend(source: str, store: str) -> str:
    epic = store == "epic"
    for anchor, extra in (
        ('#include "rando_give_core.h"', '\n#include "ap_shop.h"' + ('\n#include "ap_checkpoint.h"' if epic else '')),
        ("rg_resolve(&g_state);", "\n\tap_shop_init(&g_state);" + ("\n\tap_checkpoint_init(&g_state);" if epic else "")),
        ("rg_pump(&g_state, guarded_give, guarded_mission, guarded_vanity, guarded_lookup, guarded_level);",
         "\n\t\tap_shop_pump(&g_state);" + ("\n\t\tap_checkpoint_pump(&g_state);" if epic else "")),
    ):
        if source.count(anchor) != 1:
            raise ValueError(f"Expected the v0.75 platform layer, missing unique {anchor}")
        source = source.replace(anchor, anchor + extra)
    if epic:
        state = "static rg_state g_state;"
        installed = "RG_ARMOR_HOOK_ON : RG_ARMOR_HOOK_OFF;"
        if source.count(state) != 1 or source.count(installed) != 1:
            raise ValueError("Expected the v0.75 armor installation pass")
        source = source.replace(state, state + '\n#define AP_ARENA_EPIC\n#include "ap_arena.h"')
        source = source.replace(installed, installed + "\n\t\tap_arena_init(&g_state);")
    return source


def build(src: Path, llvm: Path, out: Path) -> None:
    def tool(name):
        return shutil.which(name, path=str(llvm))

    linker = [tool("lld-link")] if tool("lld-link") else [tool("ld.lld"), "-flavor", "link"]
    stock_c = (src / "rando_give.c").read_text(encoding="utf-8")
    if hashlib.sha256(stock_c.encode()).hexdigest() != "ca83416cfacf5a9a7b2c27de74f13763f7f6047f7579b2c9271419a7eb010a8e":
        raise ValueError("Use the RatchetRA v0.75 tag (4b0b079)")
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd / "out").mkdir()
        shutil.copy2(SHOP, wd)
        shutil.copy2(CHECKPOINT, wd)
        shutil.copy2(ARENA, wd)
        for lib in ("kernel32", "ntdll"):
            subprocess.run([tool("llvm-dlltool"), "-m", "i386:x86-64", "-d", src / f"{lib}.def",
                            "-l", f"out/{lib}.lib"], cwd=wd, check=True)
        for store in STOCK:
            shutil.copy2((src if store == "steam" else ROOT / "epic") / "rando_give_core.h", wd)
            for vanilla in (True, False):
                (wd / "rando_give.c").write_text(stock_c if vanilla else extend(stock_c, store), encoding="utf-8")
                subprocess.run([tool("clang"), "--target=x86_64-pc-windows-msvc", "-O2", "-ffreestanding",
                                "-fno-stack-protector", "-fms-extensions", "-fno-builtin", "-funwind-tables",
                                "-fasynchronous-unwind-tables", "-Wall", "-Wextra", "-Werror",
                                "-c", "rando_give.c", "-o", "out/rando_give.obj"], cwd=wd, check=True)
                subprocess.run([*linker, "/timestamp:1794438227", "/dll", "/nodefaultlib", "/entry:DllMain",
                                "/machine:x64", "/subsystem:windows", "/opt:ref", "/out:out/rando_give.dll",
                                "out/rando_give.obj", "out/kernel32.lib", "out/ntdll.lib"], cwd=wd, check=True)
                dll = wd / "out" / "rando_give.dll"
                digest = hashlib.sha256(dll.read_bytes()).hexdigest()
                if vanilla:
                    if digest != STOCK[store]:
                        raise ValueError(f"{store} stock build {digest} differs from v0.75. Use LLVM 18.1.8.")
                else:
                    (out / store).mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dll, out / store)
                    print(store, digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ratchetra", type=Path)
    parser.add_argument("--llvm", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "helpers")
    args = parser.parse_args()
    build(args.ratchetra.resolve() / "SOURCE" / "DLL", args.llvm.resolve(), args.out.resolve())
