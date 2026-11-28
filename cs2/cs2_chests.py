#!/usr/bin/env python3
"""Trails of Cold Steel II (PC) chest checker.

Reads chest definitions straight from the installed game's map scripts and
checks which ones are opened in your most recent save (or every save).

    python3 cs2_chests.py                 # newest save, per-area report
    python3 cs2_chests.py --all           # one summary line per save
    python3 cs2_chests.py path/to/save012.dat
    python3 cs2_chests.py --game "D:/.../Trails of Cold Steel II" --saves "C:/.../ed8_2"

How it works:
  * Each chest is created in a map script (data/scripts/scena/dat_us/*.dat) by
    opcode 4A 0D: "<tboxNN|kboxNN>\\0 <callback>\\0 <u16 flag> <u16 item>".
    tbox = regular chest, kbox = trial chest.
  * The save is a raw 493,976-byte dump. Scenario flags are a bit array at
    0x692EC: flag N is bit (N & 7) of byte 0x692EC + (N >> 3).
Read-only: never writes to the save or game folders.
"""
import argparse, glob, os, re, struct, sys
from collections import defaultdict

SAVE_SIZE = 493976
FLAG_BASE = 0x692EC
TROPHY_EXCLUDED_PREFIX = ("m50",)  # Geofront E Sector: not needed for "Spoils of War"
TROPHY_WIKI_TARGET = 222           # Kiseki wiki figure (game files give 221; wiki intro is off by one)

# ---------------------------------------------------------------- locating
def _user_dirs():
    if os.name == "nt":
        yield os.environ.get("USERPROFILE", "")
    else:  # WSL: look at every Windows user
        yield from glob.glob("/mnt/c/Users/*")
        yield os.path.expanduser("~")

def find_save_dir():
    for u in _user_dirs():
        d = os.path.join(u, "Saved Games", "Falcom", "ed8_2")
        if os.path.isdir(d) and glob.glob(os.path.join(d, "save*.dat")):
            return d
    sys.exit("Could not find Saved Games/Falcom/ed8_2; pass --saves.")

def find_game_dir():
    roots = (["C:/Program Files (x86)/Steam"] if os.name == "nt"
             else ["/mnt/c/Program Files (x86)/Steam", "/mnt/c/Program Files/Steam"])
    libs = list(roots)
    for r in roots:
        vdf = os.path.join(r, "steamapps", "libraryfolders.vdf")
        if os.path.exists(vdf):
            for p in re.findall(r'"path"\s+"([^"]+)"', open(vdf, encoding="utf8", errors="replace").read()):
                p = p.replace("\\\\", "/").replace("\\", "/")
                if os.name != "nt" and re.match(r"[A-Za-z]:", p):
                    p = "/mnt/" + p[0].lower() + p[2:]
                libs.append(p)
    for lib in libs:
        d = os.path.join(lib, "steamapps", "common", "Trails of Cold Steel II")
        if os.path.isdir(os.path.join(d, "data", "scripts", "scena", "dat_us")):
            return d
    sys.exit("Could not find the Trails of Cold Steel II install; pass --game.")

def list_saves(save_dir):
    fs = [f for f in glob.glob(os.path.join(save_dir, "*.dat"))
          if re.fullmatch(r"(save\d{3}|autosave\d{2})\.dat", os.path.basename(f))
          and os.path.getsize(f) == SAVE_SIZE]
    return sorted(fs, key=os.path.getmtime)

# ---------------------------------------------------------------- game data
def _tbl_entries(path, tag):
    d = open(path, "rb").read(); t = tag.encode() + b"\0"; i = 0
    while (i := d.find(t, i)) != -1:
        n = struct.unpack_from("<H", d, i + len(t))[0]
        yield d[i + len(t) + 2: i + len(t) + 2 + n]
        i += len(t) + 2 + n

def load_game(game_dir):
    text = os.path.join(game_dir, "data", "text", "dat_us")
    places = {}
    for e in _tbl_entries(os.path.join(text, "t_place.tbl"), "PlaceTableData"):
        s = e[4:].split(b"\0")
        if len(s) > 1 and s[0]:
            places.setdefault(s[0].decode(), s[1].decode("utf8", "replace"))
    items = {}
    for e in _tbl_entries(os.path.join(text, "t_item.tbl"), "item"):
        s = e.rstrip(b"\0").split(b"\0")
        if len(s) >= 2:
            items[struct.unpack_from("<H", e)[0]] = s[-2].split(b"\xff\xff")[-1].decode("utf8", "replace")
    chests = {}
    pat = re.compile(rb"\x4a\x0d([tk]box\d+)\x00([\x20-\x7e]*)\x00(....)", re.S)
    for f in sorted(glob.glob(os.path.join(game_dir, "data", "scripts", "scena", "dat_us", "*.dat"))):
        mp = os.path.basename(f)[:-4]
        if mp.startswith("a"):          # debug/test maps
            continue
        for m in pat.finditer(open(f, "rb").read()):
            flag, item = struct.unpack("<HH", m.group(3))
            name, cb = m.group(1).decode(), m.group(2).decode()
            if "mbox" in cb:   what = "monster chest"
            elif item == 9999: what = "random/event"
            else:              what = items.get(item, f"item id {item}")
            chests.setdefault(flag, dict(map=mp, place=places.get(mp, mp), name=name,
                                         trial=name.startswith("k"), contents=what, flag=flag))
    return list(chests.values())

# ---------------------------------------------------------------- save
def read_save(path):
    d = open(path, "rb").read()
    if len(d) != SAVE_SIZE or struct.unpack_from("<I", d)[0] != SAVE_SIZE:
        raise ValueError(f"{path}: not a CS2 PC save (size/header mismatch)")
    loc = re.search(rb"[\x20-\x7e]{3,}", d[0x414:0x460])
    return d, (loc.group().decode() if loc else "?")

def is_open(d, flag):
    return bool(d[FLAG_BASE + (flag >> 3)] >> (flag & 7) & 1)

def summarize(d, chests):
    reg = [c for c in chests if not c["trial"]]
    tro = [c for c in reg if not c["map"].startswith(TROPHY_EXCLUDED_PREFIX)]
    tri = [c for c in chests if c["trial"]]
    n = lambda cs: sum(is_open(d, c["flag"]) for c in cs)
    return dict(reg=(n(reg), len(reg)), trophy=(n(tro), len(tro)), trial=(n(tri), len(tri)))

# ---------------------------------------------------------------- output
def report(path, chests, verbose):
    d, loc = read_save(path)
    s = summarize(d, chests)
    print(f"Save: {path}\nLocation: {loc}\n")
    print(f"  Regular chests:           {s['reg'][0]:3d} / {s['reg'][1]}")
    print(f"  Toward 'Spoils of War':   {s['trophy'][0]:3d} / {s['trophy'][1]}  (excludes Geofront E; wiki says {TROPHY_WIKI_TARGET})")
    print(f"  Trial chests:             {s['trial'][0]:3d} / {s['trial'][1]}\n")
    by = defaultdict(list)
    for c in chests: by[(c["map"], c["place"])].append(c)
    rows = []
    for (mp, place), cs in sorted(by.items()):
        o = sum(is_open(d, c["flag"]) for c in cs)
        rows.append((mp, place, o, len(cs), [c for c in cs if not is_open(d, c["flag"])]))
    partial = [r for r in rows if 0 < r[2] < r[3]]
    untouched = [r for r in rows if r[2] == 0]
    done = [r for r in rows if r[2] == r[3]]
    def line(r, show_missing=True):
        mp, place, o, t, miss = r
        tail = ""
        if show_missing and miss:
            tail = "   missing: " + "; ".join(f"{c['name']}={c['contents']}" for c in miss)
        return f"  {mp:6s} {place[:40]:40s} {o:2d}/{t:<2d}{tail}"
    print(f"PARTIALLY OPENED maps ({len(partial)})  <- check these")
    for r in partial: print(line(r))
    print(f"\nNOT STARTED maps ({len(untouched)})")
    for r in untouched: print(line(r, verbose))
    if verbose:
        print(f"\nCOMPLETE maps ({len(done)})")
        for r in done: print(line(r))
    else:
        print(f"\nCOMPLETE maps: {len(done)}  (use -v to list them and show contents everywhere)")

def all_saves(saves, chests):
    print(f"{'file':16s} {'modified':16s} {'regular':>9s} {'trophy':>9s} {'trial':>7s}  location")
    import time
    for f in saves:
        try: d, loc = read_save(f)
        except ValueError as e: print(e); continue
        s = summarize(d, chests)
        t = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(f)))
        print(f"{os.path.basename(f):16s} {t:16s} {s['reg'][0]:4d}/{s['reg'][1]:<4d} "
              f"{s['trophy'][0]:4d}/{s['trophy'][1]:<4d} {s['trial'][0]:3d}/{s['trial'][1]:<3d}  {loc}")

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("save", nargs="?", help="specific save file (default: newest)")
    ap.add_argument("--all", action="store_true", help="one summary line per save, oldest first")
    ap.add_argument("-v", "--verbose", action="store_true", help="list complete maps and all contents")
    ap.add_argument("--game", help="game install dir")
    ap.add_argument("--saves", help="save dir (Saved Games/Falcom/ed8_2)")
    a = ap.parse_args()
    chests = load_game(a.game or find_game_dir())
    if a.save:
        report(a.save, chests, a.verbose); return
    saves = list_saves(a.saves or find_save_dir())
    if not saves: sys.exit("No saves found.")
    if a.all: all_saves(saves, chests)
    else: report(saves[-1], chests, a.verbose)

if __name__ == "__main__":
    main()
