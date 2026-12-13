"""Does RatchetRA's rando_give.dll fit this RiftApart.exe, and if not, where did its code move?

    python tools/rg_port.py <RiftApart.exe> <rando_give_core.h> [--signatures <rivet_hook signature.hpp>]
                            [--json out.json] [--header-out out.h]

<rando_give_core.h> is RatchetRA's SOURCE/DLL/rando_give_core.h (the Steam build's). Reads the exe from disk only
(nothing runs, nothing is written to the game folder). epic/rando_give_core.h was made with --header-out.

1. Exact check: every byte rando_give.dll compares (rg_verify*, read from the header's own source) at the Steam
   RVAs. If they all match, the helper accepts this exe as it is.
2. Otherwise each checked function is looked for in the exe's code, with the 4-byte displacements of calls and
   RIP-relative operands left open (they change when code moves). A function found once gives its new RVA.
3. Every address the header names that one of those functions reaches (a call target, a global it reads) is
   worked out again from the new displacements, so the globals follow their code.
   When a function is found more than once (the Epic exe has look-alike neighbours of two handlers), the
   candidate whose reached addresses agree with the ones already settled, or moved by the same amount as their
   neighbours, is chosen; the report says why.
4. With --header-out, a copy of rando_give_core.h with the new RVAs and the new expected bytes is written.
"""
import argparse
import json
import re
import struct
import sys

# ---------------------------------------------------------------------------------------------------------------
# the header


def strip_comments(text):
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", " ", text)


def parse_header(text):
    """{name: rva}, {array name: bytes}, [(group, rva name, array name)]"""
    rvas = {m.group(1): int(m.group(2), 16)
            for m in re.finditer(r"#define\s+RVA_(\w+)\s+0x([0-9A-Fa-f]+)u?\b", text)}
    arrays = {}
    for m in re.finditer(r"static\s+const\s+u8\s+RG_(\w+)\[(0x[0-9A-Fa-f]+|\d+)\]\s*=\s*\{(.*?)\};", text, re.S):
        size = int(m.group(2), 0)
        values = [int(v, 0) for v in re.findall(r"0x[0-9A-Fa-f]+|\b\d+\b", strip_comments(m.group(3)))]
        if len(values) != size:
            raise ValueError(f"RG_{m.group(1)}: {len(values)} bytes, declared {size}")
        arrays[m.group(1)] = bytes(values)
    checks = []
    for fn in re.finditer(r"static\s+\w+\s+(rg_verify\w*)\s*\([^)]*\)\s*\{(.*?)\n\}", text, re.S):
        for c in re.finditer(r"rg_bytes_equal\(\s*base\s*\+\s*RVA_(\w+)\s*,\s*RG_(\w+)\s*,", fn.group(2)):
            checks.append((fn.group(1), c.group(1), c.group(2)))
    return rvas, arrays, checks


# ---------------------------------------------------------------------------------------------------------------
# the exe


class PE:
    def __init__(self, data):
        self.data = data
        if data[:2] != b"MZ":
            raise ValueError("not an exe (no MZ)")
        e = struct.unpack_from("<I", data, 0x3C)[0]
        if data[e:e + 4] != b"PE\0\0":
            raise ValueError("not a PE file")
        nsec, = struct.unpack_from("<H", data, e + 6)
        self.timestamp, = struct.unpack_from("<I", data, e + 8)
        optsize, = struct.unpack_from("<H", data, e + 20)
        opt = e + 24
        self.image_base, = struct.unpack_from("<Q", data, opt + 24)
        self.sections = []
        at = opt + optsize
        for _ in range(nsec):
            name = data[at:at + 8].rstrip(b"\0").decode("latin1")
            vsize, va, rawsize, rawptr = struct.unpack_from("<IIII", data, at + 8)
            flags, = struct.unpack_from("<I", data, at + 36)
            self.sections.append({"name": name, "va": va, "vsize": vsize, "rawsize": rawsize, "rawptr": rawptr,
                                  "exec": bool(flags & 0x20000000)})
            at += 40

    def offset(self, rva):
        for s in self.sections:
            if s["va"] <= rva < s["va"] + max(s["vsize"], s["rawsize"]):
                if rva - s["va"] >= s["rawsize"]:
                    return None  # in the section, but not in the file (zero-filled data)
                return s["rawptr"] + rva - s["va"]
        return None

    def section_of(self, rva):
        for s in self.sections:
            if s["va"] <= rva < s["va"] + max(s["vsize"], s["rawsize"]):
                return s["name"]
        return None

    def read(self, rva, n):
        off = self.offset(rva)
        if off is None or off + n > len(self.data):
            return None
        return self.data[off:off + n]

    def code(self):
        """(rva, bytes) of every executable section"""
        for s in self.sections:
            if s["exec"]:
                yield s["va"], self.data[s["rawptr"]:s["rawptr"] + s["rawsize"]]

    def version(self):
        """FileVersion from VS_FIXEDFILEINFO, or None"""
        at = self.data.find(b"\xbd\x04\xef\xfe")
        if at < 0:
            return None
        ms, ls = struct.unpack_from("<II", self.data, at + 8)
        return f"{ms >> 16}.{ms & 0xffff}.{ls >> 16}.{ls & 0xffff}"

    def version_string(self):
        key = "FileVersion".encode("utf-16-le")
        at = self.data.find(key)
        if at < 0:
            return None
        at += len(key)
        while self.data[at:at + 2] == b"\0\0":
            at += 2
        end = self.data.find(b"\0\0", at)
        while end > 0 and (end - at) % 2:
            end = self.data.find(b"\0\0", end + 1)
        try:
            return self.data[at:end].decode("utf-16-le")
        except UnicodeDecodeError:
            return None


# ---------------------------------------------------------------------------------------------------------------
# displacements: which 4-byte windows of a function point outside it

def i32(b, k):
    return struct.unpack_from("<i", b, k)[0]


# opcodes whose ModRM may be RIP-relative (mod 00, r/m 101): a disp32 follows the ModRM
RIP_OPS = {0x01, 0x03, 0x09, 0x0B, 0x21, 0x23, 0x29, 0x2B, 0x31, 0x33, 0x38, 0x39, 0x3A, 0x3B, 0x63, 0x69, 0x80,
           0x81, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89, 0x8A, 0x8B, 0x8D, 0xC6, 0xC7, 0xF6, 0xF7, 0xFE, 0xFF}
RIP_OPS_0F = {0x10, 0x11, 0x28, 0x29, 0x2E, 0x2F, 0x54, 0x57, 0x58, 0x59, 0x5C, 0x5E, 0x6F, 0x7F, 0xB6, 0xB7, 0xBE,
              0xBF, 0x18, 0x1F, 0x5A, 0x51, 0xC6, 0x14, 0x15, 0x16, 0x17, 0x12, 0x13}
# bytes of immediate after the disp32, by opcode
IMM_AFTER = {0x80: 1, 0x83: 1, 0xC6: 1, 0x81: 4, 0xC7: 4, 0x69: 4}


def guessed_windows(b):
    """{k: imm} of displacements the encoding suggests: calls/jumps rel32, RIP-relative operands.
    Over-guessing only leaves more bytes open; the search still needs one match."""
    out = {}
    n = len(b)
    for k in range(1, n - 3):
        op = b[k - 1]
        if op in (0xE8, 0xE9):
            out[k] = 0
        elif k >= 2 and b[k - 2] == 0x0F and 0x80 <= op <= 0x8F:
            out[k] = 0
        elif (op & 0xC7) == 0x05 and k >= 2:
            p = b[k - 2]
            if p in RIP_OPS or (k >= 3 and b[k - 3] == 0x0F and p in RIP_OPS_0F):
                out[k] = IMM_AFTER.get(p, 0)
    return out


def references(arrays, checks, rvas):
    """For each checked function, the windows that point at an address the header names:
    [(array, k, imm, rva name)]. Worked out from the Steam bytes and RVAs alone."""
    targets = {}
    for name, v in rvas.items():
        targets.setdefault(v, []).append(name)
    out = []
    seen = set()
    for _, rname, aname in checks:
        if aname in seen:
            continue
        seen.add(aname)
        b, base = arrays[aname], rvas[rname]
        for k in range(len(b) - 3):
            d = i32(b, k)
            for imm in (0, 1, 2, 4):
                t = base + k + 4 + imm + d
                if t in targets and t != base:
                    for tname in targets[t]:
                        out.append((aname, k, imm, tname))
                    break
    return out


def mask_for(b, refs_k):
    """1 = the byte must match. Displacements (guessed or known references) are open."""
    m = [1] * len(b)
    for k in set(guessed_windows(b)) | set(refs_k):
        for j in range(k, min(k + 4, len(b))):
            m[j] = 0
    return m


def anchor(b, m):
    """the longest run of fixed bytes: (start, length)"""
    best, run_start, run = (0, 0), 0, 0
    for i, v in enumerate(m + [0]):
        if v:
            if run == 0:
                run_start = i
            run += 1
        else:
            if run > best[1]:
                best = (run_start, run)
            run = 0
    return best


def search(pe, b, m, limit=64, min_anchor=4):
    """RVAs where b matches under mask m, up to limit"""
    a0, alen = anchor(b, m)
    if alen < min_anchor:
        return None  # too little fixed to look for
    key = b[a0:a0 + alen]
    hits = []
    for va, code in pe.code():
        at = code.find(key)
        while at >= 0:
            start = at - a0
            if 0 <= start and start + len(b) <= len(code):
                window = code[start:start + len(b)]
                if all(window[i] == b[i] for i in range(len(b)) if m[i]):
                    hits.append(va + start)
                    if len(hits) >= limit:
                        return hits
            at = code.find(key, at + 1)
    return hits


def count_signature(pe, pattern, limit=16):
    """rivet_hook style "48 8D ?? ..." pattern: how many places in code match (up to limit)"""
    toks = pattern.split()
    b = bytes(0 if t == "??" else int(t, 16) for t in toks)
    m = [0 if t == "??" else 1 for t in toks]
    return search(pe, b, m, limit, min_anchor=2)


# ---------------------------------------------------------------------------------------------------------------


def port(pe, rvas, arrays, checks):
    report = {"exact": {}, "found": {}, "derived": {}, "rvas": {}, "problems": []}
    # 1. exact
    groups = {}
    for group, rname, aname in checks:
        got = pe.read(rvas[rname], len(arrays[aname]))
        ok = got == arrays[aname]
        report["exact"][f"{rname}:{aname}"] = ok
        groups.setdefault(group, []).append(ok)
    report["groups_exact"] = {g: all(v) for g, v in groups.items()}
    if all(report["exact"].values()):
        report["rvas"] = {n: {"steam": v, "here": v, "how": "same"} for n, v in rvas.items()}
        report["identical"] = True
        return report
    report["identical"] = False

    # 2. find each checked function
    refs = references(arrays, checks, rvas)
    refs_by_array = {}
    for aname, k, imm, tname in refs:
        refs_by_array.setdefault(aname, []).append((k, imm, tname))
    located = {}  # array -> rva here
    rname_of = {}
    all_hits = {}
    for _, rname, aname in checks:
        rname_of.setdefault(aname, rname)
        if aname in located or aname in report["found"]:
            continue
        b = arrays[aname]
        m = mask_for(b, [k for k, _, _ in refs_by_array.get(aname, [])])
        hits = search(pe, b, m)
        all_hits[aname] = hits or []
        report["found"][aname] = {"steam": rvas[rname], "hits": hits[:8] if hits else hits,
                                  "count": None if hits is None else len(hits), "fixed": sum(m), "size": len(b)}
        if hits and len(hits) == 1:
            located[aname] = hits[0]

    def reached_from(aname, here):
        """[(rva name, steam, here)] of the function's own place and every address it reaches"""
        b_here = pe.read(here, len(arrays[aname]))
        out = [(rname_of[aname], rvas[rname_of[aname]], here)]
        for k, imm, tname in refs_by_array.get(aname, []):
            out.append((tname, rvas[tname], here + k + 4 + imm + i32(b_here, k)))
        return out

    def settled_now():
        """rva name -> here, where everything located so far agrees"""
        seen = {}
        for aname, here in located.items():
            for name, _, h in reached_from(aname, here):
                seen.setdefault(name, set()).add(h)
        return {n: next(iter(v)) for n, v in seen.items() if len(v) == 1}

    # 2b. a function that matched in a few places: the candidate that agrees with what is settled. Each address it
    # reaches (and its own place) must equal a settled address, or else have moved by the same amount as the
    # settled address nearest to it in the Steam exe (a relink moves neighbours together).
    report["chosen"] = {}
    changed = True
    while changed:
        changed = False
        settled = settled_now()
        if not settled:
            break
        pairs = sorted((rvas[n], h) for n, h in settled.items())
        for aname, hits in all_hits.items():
            if aname in located or not 2 <= len(hits) <= 8:
                continue
            scored = []
            for cand in hits:
                score, notes = 0, []
                for name, steam, here in reached_from(aname, cand):
                    if name in settled:
                        ok = settled[name] == here
                        score += 2 if ok else -100
                        notes.append(f"{name} {'=' if ok else '!='} settled {settled[name]:#x}")
                    else:
                        near = min(pairs, key=lambda p: abs(p[0] - steam))
                        shift = near[1] - near[0]
                        ok = here - steam == shift
                        score += 1 if ok else -1
                        notes.append(f"{name} {here:#x} moved {here - steam:+#x}"
                                     f" ({'same as' if ok else 'unlike'} its neighbour {near[0]:#x}: {shift:+#x})")
                scored.append((score, cand, notes))
            scored.sort(key=lambda s: -s[0])
            best = scored[0]
            if best[0] > 0 and best[0] - scored[1][0] >= 2:
                located[aname] = best[1]
                report["chosen"][aname] = [{"rva": c, "score": s, "why": n} for s, c, n in scored]
                changed = True

    # 3. addresses reached from the functions found
    for aname, here in located.items():
        for name, _, t in reached_from(aname, here)[1:]:
            report["derived"].setdefault(name, []).append({"from": aname, "rva": t})

    # 4. one answer per RVA name
    array_of = {}
    for _, rname, aname in checks:
        array_of.setdefault(rname, aname)
    for name, steam in rvas.items():
        direct = located.get(array_of.get(name))
        derived = sorted({d["rva"] for d in report["derived"].get(name, [])})
        entry = {"steam": steam, "here": None, "how": None}
        if direct is not None and (not derived or derived == [direct]):
            how = "chosen" if array_of.get(name) in report["chosen"] else "found"
            entry.update(here=direct, how=how + (" and reached" if derived else ""))
        elif direct is None and len(derived) == 1:
            entry.update(here=derived[0], how="reached")
        elif direct is not None or derived:
            entry.update(how="conflict", candidates=sorted({direct} | set(derived) - {None}))
            report["problems"].append(f"RVA_{name}: found {direct} but reached {derived}")
        else:
            entry["how"] = "missing"
            report["problems"].append(f"RVA_{name}: not found")
        report["rvas"][name] = entry
    return report


def patched_header(text, pe, report, arrays, checks, rvas):
    """the header with this exe's RVAs and expected bytes"""
    new = {n: e["here"] for n, e in report["rvas"].items() if e["here"] is not None}

    def rva_sub(m):
        n = m.group(1)
        return f"#define RVA_{n} 0x{new[n]:X}u" if n in new else m.group(0)
    text = re.sub(r"#define\s+RVA_(\w+)\s+0x[0-9A-Fa-f]+u?\b", rva_sub, text)
    rva_of_array = {}
    for _, rname, aname in checks:
        rva_of_array.setdefault(aname, rname)
    for aname, rname in rva_of_array.items():
        if rname not in new:
            continue
        b = pe.read(new[rname], len(arrays[aname]))
        rows = ",\n".join("\t" + ", ".join(f"0x{x:02x}" for x in b[i:i + 16]) for i in range(0, len(b), 16))
        text = re.sub(r"(static\s+const\s+u8\s+RG_" + aname + r"\[[^\]]+\]\s*=\s*\{)(.*?)(\};)",
                      lambda m: m.group(1) + "\n" + rows + ",\n" + m.group(3), text, count=1, flags=re.S)
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exe")
    ap.add_argument("header")
    ap.add_argument("--signatures", help="rivet_hook's src/signature.hpp: count each of its signatures too")
    ap.add_argument("--json")
    ap.add_argument("--header-out")
    a = ap.parse_args(argv)

    with open(a.exe, "rb") as f:
        pe = PE(f.read())
    with open(a.header, encoding="utf-8") as f:
        text = f.read()
    rvas, arrays, checks = parse_header(text)
    print(f"exe: {a.exe}")
    print(f"  file version {pe.version()} ({pe.version_string()}), link time {pe.timestamp:#x}, "
          f"image base {pe.image_base:#x}, size {len(pe.data):,} bytes")
    print("  sections: " + ", ".join(f"{s['name']} {s['va']:#x}+{s['vsize']:#x}{' x' if s['exec'] else ''}"
                                     for s in pe.sections))
    print(f"header: {len(rvas)} RVAs, {len(arrays)} byte arrays, {len(checks)} checks")

    r = port(pe, rvas, arrays, checks)
    print()
    print("1. rando_give.dll's own checks at the Steam addresses:")
    for g, ok in r["groups_exact"].items():
        print(f"   {g:22} {'match' if ok else 'DIFFERENT'}")
    if r["identical"]:
        print("\n=> every byte matches: rando_give.dll accepts this exe as it is.")
    else:
        print("\n2. the checked functions, looked for with call/RIP displacements left open:")
        for aname, f in r["found"].items():
            c = f["count"]
            state = ("ONE match" if c == 1 else "not found" if c == 0 else "too short to look for" if c is None
                     else f"{c}{'+' if c >= 64 else ''} matches")
            hits = ", ".join(f"{h:#x}" for h in (f["hits"] or [])[:3])
            print(f"   {aname:28} steam {f['steam']:#9x}  {state:14} {hits}  ({f['fixed']}/{f['size']} bytes fixed)")
        if r["chosen"]:
            print("\n2b. chosen among several matches (each candidate checked against the addresses already settled):")
            for aname, cands in r["chosen"].items():
                print(f"   {aname}:")
                for i, c in enumerate(cands):
                    print(f"     {'CHOSEN' if i == 0 else 'not   '} {c['rva']:#x} score {c['score']:+d}")
                    for n in c["why"]:
                        print(f"            {n}")
        print("\n3. every RVA the helper uses:")
        for name, e in r["rvas"].items():
            here = f"{e['here']:#x}" if e["here"] is not None else "-"
            moved = "" if e["here"] is None else f"{e['here'] - e['steam']:+#x}"
            print(f"   RVA_{name:28} steam {e['steam']:#9x}  here {here:>10} {moved:>10}  {e['how']}")
        print()
        if r["problems"]:
            print("=> not every address was found:")
            for p in r["problems"]:
                print("   " + p)
        else:
            print("=> every address was found once: a rando_give.dll built with these RVAs would pass its own checks here.")

    if a.signatures:
        with open(a.signatures, encoding="utf-8") as f:
            sigs = re.findall(r'MAKE_SIGNATURE\((\w+),\s*"([^"]+)"\)', f.read())
        print(f"\n4. rivet_hook's {len(sigs)} code signatures in this exe:")
        counts = {}
        for name, pat in sigs:
            hits = count_signature(pe, pat)
            counts[name] = None if hits is None else len(hits)
            c = counts[name]
            print(f"   {name:32} {'?' if c is None else c}{'+' if c and c >= 16 else ''}")
        r["rivet_hook_signatures"] = counts
        missing = [n for n, c in counts.items() if c == 0]
        print("=> " + ("all of them are there" if not missing else "missing: " + ", ".join(missing)))

    if a.json:
        r["exe"] = {"path": a.exe, "version": pe.version(), "version_string": pe.version_string(),
                    "timestamp": pe.timestamp, "size": len(pe.data)}
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(r, f, indent=1)
    if a.header_out and not r["identical"] and not r["problems"]:
        with open(a.header, "rb") as f:
            crlf = b"\r\n" in f.read()
        with open(a.header_out, "w", encoding="utf-8", newline="\r\n" if crlf else "\n") as f:
            f.write(patched_header(text, pe, r, arrays, checks, rvas))
        print(f"\nwrote {a.header_out}")
    return 0 if r["identical"] or not r["problems"] else 1


if __name__ == "__main__":
    sys.exit(main())
