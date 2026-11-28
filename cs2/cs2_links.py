#!/usr/bin/env python3
"""Trails of Cold Steel II (PC) link levels, including ones the game doesn't show
(e.g. Towa, Alfin, Angelica, Elise).

    python3 cs2_links.py              # Rean's links in the newest save
    python3 cs2_links.py --matrix     # everyone x everyone
    python3 cs2_links.py --all        # Rean's links across every save
    python3 cs2_links.py path/to/save.dat

Save layout: a symmetric 48x48 u8 matrix at 0x53A4 (row = 48 bytes);
entry [a][b] is the link level between character IDs a and b (diagonal = 1).
Character IDs come from data/text/dat_us/t_name.tbl. Read-only.
"""
import argparse, os, re, struct, time
try:  # installed package (uv run ...)
    from . import cs2_chests as cc
except ImportError:  # run as a plain script
    import cs2_chests as cc

LINK_BASE, N = 0x53A4, 48
SHOW = list(range(1, 10)) + [11, 12, 13, 14, 15, 16, 17, 18]   # skip 10 ("---" placeholder)
FALLBACK = {0: "Rean", 1: "Alisa", 2: "Elliot", 3: "Laura", 4: "Machias", 5: "Emma", 6: "Jusis",
            7: "Fie", 8: "Gaius", 9: "Millium", 11: "Sara", 12: "Angelica", 13: "Towa",
            14: "Sharon", 15: "Claire", 16: "Toval", 17: "Elise", 18: "Alfin"}
HIDDEN = {12, 13, 17, 18}   # not normally shown in the link menu

def names(game_dir):
    out = dict(FALLBACK)
    try:
        d = open(os.path.join(game_dir, "data", "text", "dat_us", "t_name.tbl"), "rb").read()
        for m in re.finditer(rb"NameTableData\x00..(..)([^\x00]+)\x00", d, re.S):
            i = struct.unpack("<H", m.group(1))[0]
            if 0 < i < N and i not in (10,) and i not in out:
                out[i] = m.group(2).decode("utf8", "replace")
    except OSError:
        pass
    return out

def matrix(d):
    return [list(d[LINK_BASE + r * N: LINK_BASE + (r + 1) * N]) for r in range(N)]

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("save", nargs="?")
    ap.add_argument("--matrix", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--game"); ap.add_argument("--saves")
    a = ap.parse_args()
    nm = names(a.game or cc.find_game_dir())
    saves = cc.list_saves(a.saves or cc.find_save_dir())
    if a.all:
        print(f"{'file':15s} {'modified':16s} " + " ".join(f"{nm[i][:5]:>5s}" for i in SHOW))
        for p in saves:
            d, _ = cc.read_save(p); m = matrix(d)
            t = time.strftime("%m-%d %H:%M", time.localtime(os.path.getmtime(p)))
            print(f"{os.path.basename(p):15s} {t:16s} " + " ".join(f"{m[0][i]:5d}" for i in SHOW))
        return
    path = a.save or saves[-1]
    d, loc = cc.read_save(path); m = matrix(d)
    assert all(m[r][c] == m[c][r] for r in range(N) for c in range(N)), "link matrix not symmetric?"
    print(f"Save: {path}  ({loc})\n\nRean's link levels:")
    for i in SHOW:
        print(f"  {nm[i]:16s} {m[0][i]}" + ("   (hidden in game)" if i in HIDDEN else ""))
    if a.matrix:
        print("\n" + " " * 9 + " ".join(f"{nm[i][:3]:>3s}" for i in [0] + SHOW))
        for r in [0] + SHOW:
            print(f"{nm[r][:8]:8s} " + " ".join(f"{m[r][c]:3d}" for c in [0] + SHOW))

if __name__ == "__main__":
    main()
