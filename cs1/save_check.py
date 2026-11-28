#!/usr/bin/env python3
"""Trails of Cold Steel (PC) save checker: story, chests, enemy notebook, bonding.

    uv run cs1-check                 # newest save, every section
    uv run cs1-check --no-chests     # turn a section off
    uv run cs1-check --all           # one line per save (chests / enemies / clears)
    uv run cs1-check path/to/save.dat

CS1 offsets (460,992-byte PC save, Saved Games/Falcom/ed8):
  0x67418  scenario flags (0x400 bytes)      0x67828  chapter (3 = Prologue .. 10 = Final)
  0x678C0  u16 completed-playthrough count
  0x20C0   16x16 u8 link-level matrix        0x23C0   16x16 u32 link EXP (Rean = row 0)
  0x6B750  enemy records, 0x42 bytes each: name[0x20], u16 info mask (0x7FFF = analyzed)
Chests: opcode 49 0D in data/scripts/scena/dat_us (199 total, matches the Kiseki wiki).
"""
import os, sys

try:
    from sencore.core import Game, run
except ImportError:   # run as a plain script from the repo
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    from sencore.core import Game, run

HERE = os.path.dirname(os.path.abspath(__file__))

GAME = Game(
    key="cs1", title="Trails of Cold Steel", install_dir="Trails of Cold Steel",
    save_subdir="ed8", save_size=460992,
    flag_base=0x67418, flag_bytes=0x400, chapter_off=0x67828,
    chapters={3: "Prologue", 4: "Chapter 1", 5: "Chapter 2", 6: "Chapter 3", 7: "Chapter 4",
              8: "Chapter 5", 9: "Chapter 6", 10: "Final Chapter"},
    clears_off=0x678C0,
    chest_opcode=b"\x49\x0d",
    link_base=0x20C0, link_n=16, exp_base=0x23C0,
    levels=[0, 1000, 2000, 3500, 5250],
    slots={1: "Alisa", 2: "Elliot", 3: "Laura", 4: "Machias", 5: "Emma", 6: "Jusis", 7: "Fie",
           8: "Gaius", 9: "Millium", 10: "Crow", 11: "Sara", 12: "Angelica", 15: "Towa"},
    hidden={15},
    final={**{i: 5250 for i in range(1, 9)}, 9: 3500, 10: 3500, 11: 4400, 15: 2000},
    final_label="10/24",
    final_note=("Final event also needs the Chapter 6 bonding event (9/19; Towa: Ch.5, 8/22), or for "
                "Class VII: partner on 10/21 / two tickets on 10/23. Towa = link slot 15 (inferred)."),
    enemy_base=0x6B750, enemy_stride=0x42,
    ckpt_file=os.path.join(HERE, "checkpoints.json"),
)

def main(argv=None):
    run(GAME, argv)

if __name__ == "__main__":
    main()
