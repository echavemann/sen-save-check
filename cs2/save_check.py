#!/usr/bin/env python3
"""Trails of Cold Steel II (PC) save checker: chests, enemy notebook, bonding, story.

    python3 save_check.py                 # newest save, every section
    python3 save_check.py --no-chests     # turn a section off
    python3 save_check.py --extra         # also list EXTRA-tab enemies
    python3 save_check.py path/to/save.dat

Read-only. Offsets (493,976-byte PC save):
  0x692EC  scenario flags (chests)          0x69AF8  chapter
  0x53A4   48x48 link-level matrix          0x6EA4   Rean's link EXP, u32 per char ID
  0x71210  enemy records, 0x30 bytes each: name[0x20], u16 info mask, u16 level;
           0x7FFF = fully analyzed (lower = partly revealed, not scanned)
"""
import argparse, os, struct, time
try:  # installed package (uv run ...)
    from . import cs2_chests as cc
    from . import cs2_progress as cp
    from . import cs2_links as cl
except ImportError:  # run as a plain script
    import cs2_chests as cc
    import cs2_progress as cp
    import cs2_links as cl

# ---------------------------------------------------------------- enemies
ENEMY_BASE, ENEMY_REC, FULL = 0x71210, 0x30, 0x7FFF

def _ents(d, tag):
    t = tag + b"\0"; i = 0
    while (i := d.find(t, i)) != -1:
        n = struct.unpack_from("<H", d, i + len(t))[0]
        yield d[i + len(t) + 2: i + len(t) + 2 + n]
        i += len(t) + 2 + n

def load_notebook(game_dir):
    """Notebook entries from t_notemons.tbl. kind 0 = main tab, 1 = EXTRA, 3 = unlisted."""
    txt = os.path.join(game_dir, "data", "text", "dat_us")
    disp = {}
    for e in _ents(open(os.path.join(txt, "t_mons.tbl"), "rb").read(), b"status"):
        p = e.split(b"\0")
        if len(p) > 4:
            disp[p[0].decode()] = e.rstrip(b"\0").split(b"\0")[-2].decode("utf8", "replace")
    nm = open(os.path.join(txt, "t_notemons.tbl"), "rb").read()
    areas = {struct.unpack_from("<H", e)[0]: e[2:].split(b"\0")[0].decode()
             for e in _ents(nm, b"QSChapter") if len(e) > 2}
    book = []
    for e in _ents(nm, b"QSMons"):
        mid, rest = e.split(b"\0", 1)
        if mid and len(rest) >= 6:
            a, idx, kind = struct.unpack_from("<HHH", rest)
            mid = mid.decode()
            book.append(dict(id=mid, idx=idx, kind=kind, area=areas.get(a, str(a)), name=disp.get(mid, mid)))
    return book

def enemy_records(d):
    out, o = {}, ENEMY_BASE
    while o + ENEMY_REC <= len(d) and d[o]:
        out[d[o:o + 0x20].split(b"\0")[0].decode("ascii", "replace")] = struct.unpack_from("<H", d, o + 0x20)[0]
        o += ENEMY_REC
    return out

def section_enemies(d, book, extra):
    r = enemy_records(d)
    for kind, title in ((0, "Main notebook"), (1, "EXTRA tab")):
        bk = [b for b in book if b["kind"] == kind]
        met = [b for b in bk if b["id"] in r]
        full = [b for b in met if r[b["id"]] == FULL]
        print(f"  {title}: {len(met)}/{len(bk)} met, {len(full)}/{len(bk)} fully scanned")
        if kind == 1 and not extra:
            print("    (use --extra to list)"); continue
        for b in bk:
            if b["id"] not in r:
                if kind == 0: print(f"    never met:     #{b['idx']:<4d} {b['name']:22s} {b['area']}")
            elif r[b["id"]] != FULL:
                print(f"    not scanned:   #{b['idx']:<4d} {b['name']:22s} {b['area']}")

# ---------------------------------------------------------------- bonding
LINK_EXP = 0x6EA4
LEVELS = [0, 1000, 2000, 3000, 4500, 6000, 7500]          # Lv1..Lv7
FINAL_EXP = {13: 4500, 18: 4500}                          # Towa, Alfin; others need 6000
FINAL_ELIGIBLE = set(range(1, 10)) | {11, 13, 18}         # Class VII, Sara, Towa, Alfin

def section_bonding(d, nm):
    m = cl.matrix(d)
    print(f"  {'':16s} {'Lv':>2s} {'EXP':>5s} {'to next':>8s}   final event (12/30)")
    for i in cl.SHOW:
        exp = struct.unpack_from("<I", d, LINK_EXP + 4 * i)[0]
        nxt = next((t for t in LEVELS if t > exp), None)
        tn = f"{nxt - exp:8d}" if nxt else "     max"
        fe = ""
        if i in FINAL_ELIGIBLE:
            need = FINAL_EXP.get(i, 6000)
            fe = f"EXP ok ({need})" if exp >= need else f"short {need - exp} ({need})"
        hid = " *" if i in cl.HIDDEN else ""
        print(f"  {nm[i] + hid:16s} {m[0][i]:2d} {exp:5d} {tn}   {fe}")
    print("  * hidden in game. Final event also needs the 12/26 bonding event"
          " (+ Blade/Mech partner for Class VII & Sara).")

# ---------------------------------------------------------------- main
def section(title):
    print(f"\n== {title} " + "=" * (60 - len(title)))

def main():
    B = argparse.BooleanOptionalAction
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("save", nargs="?", help="save file (default: newest)")
    ap.add_argument("--progress", action=B, default=True, help="story chapter/checkpoint")
    ap.add_argument("--chests", action=B, default=True, help="chest completion")
    ap.add_argument("--enemies", action=B, default=True, help="enemy notebook / scans")
    ap.add_argument("--bonding", action=B, default=True, help="link levels + EXP")
    ap.add_argument("--extra", action="store_true", help="list EXTRA-tab enemies too")
    ap.add_argument("-v", "--verbose", action="store_true", help="full per-map chest list")
    ap.add_argument("--game"); ap.add_argument("--saves")
    a = ap.parse_args()

    game = a.game or cc.find_game_dir()
    saves = cc.list_saves(a.saves or cc.find_save_dir())
    path = a.save or (saves[-1] if saves else None)
    if not path:
        raise SystemExit("No saves found.")
    d, loc = cc.read_save(path)
    print(f"Save: {path}\nModified: {time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(path)))}"
          f"   Location: {loc}   Chapter: {cp.chapter(d)[1]}")
    chests = cc.load_game(game) if (a.chests or a.progress) else None

    if a.progress:
        section("Story")
        si = cp.slot_info(path)
        if si and si["objective"]:
            print(f"  {si['title']}: {si['objective']}")
        ck = cp.load_ckpts()
        if ck:
            best, nxt = cp.place(cp.flags_set(d), ck)
            print(f"  checkpoint #{best['n']}/{len(ck) - 1}: {best['label']}")
            if not nxt:
                print("  (past your calibration data: run cs2_progress.py --calibrate)")
    if a.chests:
        section("Chests")
        s = cc.summarize(d, chests)
        print(f"  Spoils of War: {s['trophy'][0]}/{s['trophy'][1]}   regular: {s['reg'][0]}/{s['reg'][1]}"
              f"   trial: {s['trial'][0]}/{s['trial'][1]}")
        if a.verbose:
            cc.report(path, chests, True)
        else:
            missing = [c for c in chests if not c["trial"] and not cc.is_open(d, c["flag"])
                       and not c["map"].startswith(cc.TROPHY_EXCLUDED_PREFIX)]
            for c in missing[:40]:
                print(f"    unopened: {c['map']:6s} {c['place'][:34]:34s} {c['name']}  {c['contents']}")
            if len(missing) > 40:
                print(f"    ... {len(missing) - 40} more (-v for full list)")
    if a.enemies:
        section("Enemy notebook")
        section_enemies(d, load_notebook(game), a.extra)
    if a.bonding:
        section("Bonding (Rean)")
        section_bonding(d, cl.names(game))

if __name__ == "__main__":
    main()
