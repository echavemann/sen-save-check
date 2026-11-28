#!/usr/bin/env python3
"""Trails of Cold Steel II (PC) story-progress checker.

    python3 cs2_progress.py               # newest save: chapter, objective, checkpoint, chests
    python3 cs2_progress.py --all         # timeline of every save
    python3 cs2_progress.py --calibrate   # (re)build checkpoints.json from your saves
    python3 cs2_progress.py path/to/save.dat

What it reads (all offsets in the 493,976-byte PC save):
  0x69AF8  u8 chapter: 0 Prologue, 1 Act 1, 2 Intermission, 3 Act 2, 4 Finale,
           5 Divertissement, 6 Epilogue  (matches the game's own save menu on all
           39 test saves). "Act N complete" == chapter has moved past it.
  0x692EC  scenario-flag bit array (0x800 bytes): flag N = bit N&7 of byte N>>3.
           Story events set flags permanently, so the flags that first turn on
           between two of your saves act as a checkpoint for that point in the
           story. --calibrate learns these from your save history; a later save
           is placed at the furthest checkpoint whose flags are >=80% set.
  sdslot.dat  the game's save-menu summary per manual slot (chapter, objective).
Read-only.
"""
import argparse, json, os, re, struct, sys, time
try:  # installed package (uv run ...)
    from . import cs2_chests as cc
except ImportError:  # run as a plain script
    import cs2_chests as cc

CHAPTER_OFF = 0x69AF8
FLAG_BASE, FLAG_BYTES = cc.FLAG_BASE, 0x800
CHAPTERS = ["Prologue", "Act 1", "Intermission", "Act 2", "Finale", "Divertissement", "Epilogue"]
SLOT_SIZE = 0x2D0
HERE = os.path.dirname(os.path.abspath(__file__))
CKPT_FILE = os.path.join(HERE, "checkpoints.json")
MIN_FLAGS, REACHED = 3, 0.8

def chapter(d):
    c = d[CHAPTER_OFF]
    return c, (CHAPTERS[c] if c < len(CHAPTERS) else f"chapter {c}")

def flags_set(d):
    return {i for i in range(FLAG_BYTES * 8) if d[FLAG_BASE + (i >> 3)] >> (i & 7) & 1}

def slot_info(save_path):
    """Chapter title + objective from sdslot.dat for saveNNN.dat (manual saves only)."""
    m = re.fullmatch(r"save(\d{3})\.dat", os.path.basename(save_path))
    sd = os.path.join(os.path.dirname(save_path), "sdslot.dat")
    if not m or not os.path.exists(sd):
        return None
    with open(sd, "rb") as f:
        f.seek(int(m.group(1)) * SLOT_SIZE); b = f.read(SLOT_SIZE)
    if not b.strip(b"\0"):
        return None
    lines = b[0xC0:0x2C0].split(b"Playtime")[0].decode("utf8", "replace").split("\n")
    return dict(title=lines[0].strip("\0 "), objective=(lines[1].strip("\0 　") if len(lines) > 1 else ""))

def label(path, d, loc):
    _, ch = chapter(d)
    si = slot_info(path)
    if si and si["objective"]:
        return f"{ch}: {si['objective']}"
    return f"{ch}: {loc}"

# ---------------------------------------------------------------- calibration
def calibrate(saves, chest_flags):
    rows = []
    for p in saves:
        d, loc = cc.read_save(p)
        rows.append((p, d, loc, flags_set(d)))
    rows.sort(key=lambda r: (chapter(r[1])[0], os.path.getmtime(r[0])))
    ckpts, seen_any = [], set()
    for k, (p, d, loc, fs) in enumerate(rows):
        later = [r[3] for r in rows[k:]]
        persistent = set.intersection(*later) - seen_any - chest_flags
        seen_any |= fs
        if k == 0 or len(persistent) >= MIN_FLAGS:
            ckpts.append(dict(n=len(ckpts), chapter=chapter(d)[0], label=label(p, d, loc),
                              source=os.path.basename(p), flags=sorted(persistent)))
    json.dump(dict(version=1, checkpoints=ckpts), open(CKPT_FILE, "w"), indent=0)
    print(f"Wrote {len(ckpts)} checkpoints from {len(rows)} saves -> {CKPT_FILE}")

def load_ckpts():
    if not os.path.exists(CKPT_FILE):
        return None
    return json.load(open(CKPT_FILE))["checkpoints"]

def place(fs, ckpts):
    """Furthest checkpoint with >=80% of its flags set (first checkpoint is the baseline)."""
    best, nxt = ckpts[0], None
    for c in ckpts[1:]:
        if not c["flags"]:
            continue
        frac = sum(f in fs for f in c["flags"]) / len(c["flags"])
        if frac >= REACHED:
            best = c
    i = ckpts.index(best)
    nxt = ckpts[i + 1] if i + 1 < len(ckpts) else None
    return best, nxt

# ---------------------------------------------------------------- output
def report(path, chests, ckpts):
    d, loc = cc.read_save(path)
    c, ch = chapter(d)
    print(f"Save:     {path}")
    print(f"Modified: {time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(path)))}")
    print(f"Location: {loc}")
    si = slot_info(path)
    print(f"Chapter:  {ch}" + (f"  ({si['title']})" if si else ""))
    if si and si["objective"]:
        print(f"Objective: {si['objective']}")
    print("\nChapters complete:")
    for i, name in enumerate(CHAPTERS[:5]):
        mark = "done" if c > i else ("in progress" if c == i else "-")
        print(f"  {name:14s} {mark}")
    if ckpts:
        best, nxt = place(flags_set(d), ckpts)
        print(f"\nStory checkpoint: #{best['n']} of {len(ckpts) - 1}  {best['label']}   (from {best['source']})")
        if nxt:
            print(f"  next known:     #{nxt['n']}  {nxt['label']}")
        else:
            print("  (furthest point in your calibration saves; re-run --calibrate after playing further)")
    s = cc.summarize(d, chests)
    print(f"\nChests: {s['trophy'][0]}/{s['trophy'][1]} toward Spoils of War, "
          f"{s['reg'][0]}/{s['reg'][1]} regular, {s['trial'][0]}/{s['trial'][1]} trial"
          f"   (details: python3 cs2_chests.py)")

def timeline(saves, chests, ckpts):
    print(f"{'file':15s} {'modified':16s} {'chapter':13s} {'ckpt':>4s} {'trophy':>8s} {'trial':>6s}  where / objective")
    for p in saves:
        d, loc = cc.read_save(p)
        s = cc.summarize(d, chests)
        cp = f"{place(flags_set(d), ckpts)[0]['n']:4d}" if ckpts else "   -"
        si = slot_info(p)
        what = si["objective"] if si and si["objective"] else loc
        print(f"{os.path.basename(p):15s} {time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(p)))} "
              f"{chapter(d)[1]:13s} {cp} {s['trophy'][0]:4d}/{s['trophy'][1]:<3d} {s['trial'][0]:2d}/{s['trial'][1]:<3d}  {what}")

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("save", nargs="?")
    ap.add_argument("--all", action="store_true", help="timeline of every save")
    ap.add_argument("--calibrate", action="store_true", help="rebuild checkpoints.json from all saves")
    ap.add_argument("--game"); ap.add_argument("--saves")
    a = ap.parse_args()
    chests = cc.load_game(a.game or cc.find_game_dir())
    saves = cc.list_saves(a.saves or cc.find_save_dir())
    if a.calibrate:
        calibrate(saves, {c["flag"] for c in chests}); return
    ckpts = load_ckpts()
    if ckpts is None:
        print("(no checkpoints.json yet: building it from your saves)\n")
        calibrate(saves, {c["flag"] for c in chests}); ckpts = load_ckpts(); print()
    if a.all:
        timeline(saves, chests, ckpts)
    else:
        report(a.save or saves[-1], chests, ckpts)

if __name__ == "__main__":
    main()
