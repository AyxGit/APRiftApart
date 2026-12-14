"""Will rando_give.dll accept this RiftApart.exe? Runs the helper's own checks on the exe without starting the game.

    python tools/helper_check.py <RiftApart.exe> <rando_give_core.h> [--llvm <folder with clang.exe and lld-link.exe>]

Compiles tools/helper_check.c with the given rando_give_core.h (RatchetRA's for Steam, epic/rando_give_core.h for
Epic), using clang and lld-link from LLVM, the toolchain RatchetRA's build.sh uses. Then it lays the exe's sections
out in memory at their RVAs, as Windows would load them, and calls the helper's own rg_verify, rg_verify_missions,
rg_verify_vanity and rg_verify_v6 and its two signature searches on that copy. Nothing in the exe runs, and nothing
is written to the game folder.

Exit code 0 when the helper would accept the exe (items work), 1 when it would refuse it.
"""
import argparse
import ctypes
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def find_tool(name, llvm):
    for folder in ([llvm] if llvm else []) + [os.environ.get("LLVM_BIN", ""), r"C:\Program Files\LLVM\bin"]:
        if folder and os.path.isfile(os.path.join(folder, name + ".exe")):
            return os.path.join(folder, name + ".exe")
    found = shutil.which(name)
    if not found:
        raise SystemExit(f"{name} not found: install LLVM (18.1.8 is what RatchetRA's build uses) and pass --llvm")
    return found


def build(header, llvm, out_dir):
    shutil.copyfile(header, os.path.join(out_dir, "rando_give_core.h"))
    obj, dll = os.path.join(out_dir, "helper_check.obj"), os.path.join(out_dir, "helper_check.dll")
    subprocess.run([find_tool("clang", llvm), "--target=x86_64-pc-windows-msvc", "-O2", "-ffreestanding",
                    "-fno-stack-protector", "-fms-extensions", "-fno-builtin", "-w", "-I", out_dir, "-c",
                    os.path.join(HERE, "helper_check.c"), "-o", obj], check=True)
    subprocess.run([find_tool("lld-link", llvm), "/dll", "/noentry", "/nodefaultlib", "/machine:x64",
                    "/out:" + dll, obj], check=True, stdout=subprocess.DEVNULL)
    return dll


def map_image(path):
    """the exe as loaded: headers and every section's file bytes at its RVA; and its executable sections"""
    with open(path, "rb") as f:
        raw = f.read()
    pe = struct.unpack_from("<I", raw, 0x3C)[0]
    if raw[:2] != b"MZ" or raw[pe:pe + 4] != b"PE\0\0":
        raise SystemExit(f"{path} is not a Windows exe")
    sections, opt_size = struct.unpack_from("<H", raw, pe + 6)[0], struct.unpack_from("<H", raw, pe + 20)[0]
    opt = pe + 24
    size_image, size_headers = struct.unpack_from("<II", raw, opt + 56)
    image = bytearray(size_image)
    image[:size_headers] = raw[:size_headers]
    code = []
    for i in range(sections):
        s = opt + opt_size + 40 * i
        name = raw[s:s + 8].rstrip(b"\0").decode("ascii", "replace")
        vsize, rva, rsize, rptr = struct.unpack_from("<IIII", raw, s + 8)
        n = min(vsize, rsize)
        image[rva:rva + n] = raw[rptr:rptr + n]
        if struct.unpack_from("<I", raw, s + 36)[0] & 0x20000000:  # IMAGE_SCN_MEM_EXECUTE
            code.append((name, rva, vsize))
    return image, code


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("exe")
    ap.add_argument("header", help="the rando_give_core.h the helper was (or will be) built from")
    ap.add_argument("--llvm", help="LLVM's bin folder, if clang is not on PATH")
    a = ap.parse_args(argv)

    image, code = map_image(a.exe)
    with tempfile.TemporaryDirectory() as tmp:
        lib = ctypes.CDLL(build(a.header, a.llvm, tmp))
        lib.hc_verify.restype = ctypes.c_uint32
        lib.hc_verify.argtypes = [ctypes.c_void_p]
        lib.hc_scan.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_void_p]
        buf = (ctypes.c_ubyte * len(image)).from_buffer(image)
        base = ctypes.addressof(buf)
        r = lib.hc_verify(base)
        scans = []
        for name, rva, vsize in code:
            out = (ctypes.c_uint64 * 4)()
            lib.hc_scan(base + rva, vsize, out)
            scans.append((name, rva, list(out)))
        del buf
        handle = lib._handle
        if os.name == "nt":
            ctypes.windll.kernel32.FreeLibrary(ctypes.c_void_p(handle))

    yes = lambda bit: "yes" if r & bit else "NO"
    print(f"{a.exe}")
    print(f"  items (the helper starts at all)  : {'accepted' if r & 1 else 'REFUSED: the helper does nothing'}")
    print(f"  story missions                    : {yes(2)}")
    print(f"  armor pieces                      : {yes(4)}")
    print(f"  AP shop removal handler           : {yes(8)}")
    print(f"  AP armor pickup handler (Epic)    : {yes(16)}")
    print(f"  mission state / levels / travel   : {yes(0x100)} / {yes(0x200)} / {yes(0x400)}")
    config = sum(s[2][0] for s in scans)
    scene = sum(s[2][2] for s in scans)
    for name, rva, out in scans:
        if out[0]:
            print(f"  config manager signature          : {out[0]} in {name}, at RVA {rva + out[1]:#x}")
        if out[2]:
            print(f"  scene manager signature           : {out[2]} in {name}, at RVA {rva + out[3]:#x}")
    print(f"  signature matches                 : config {config}, scene {scene} (the helper needs scene == 1)")
    return 0 if r & 1 else 1


if __name__ == "__main__":
    sys.exit(main())
