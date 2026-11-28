#!/usr/bin/env python3
"""Trails of Cold Steel II (PC) save checker: story, chests, enemy notebook, bonding.

    uv run cs2-check                 # newest save, every section
    uv run cs2-check --no-chests     # turn a section off
    uv run cs2-check --extra         # also list EXTRA-tab enemies
    uv run cs2-check path/to/save.dat

CS2 offsets (493,976-byte PC save, Saved Games/Falcom/ed8_2):
  0x692EC  scenario flags (0x800 bytes)      0x69AF8  chapter (0 Prologue .. 6 Epilogue)
  0x53A4   48x48 u8 link-level matrix        0x6EA4   Rean's link EXP, u32 per char ID
  0x71210  enemy records, 0x30 bytes each: name[0x20], u16 info mask (0x7FFF = analyzed)
Chests: opcode 4A 0D (237 regular, 221 for Spoils of War excluding Geofront E, 25 trial).
"""
import os, sys

try:
    from sencore.core import Game, run
except ImportError:   # run as a plain script from the repo
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    from sencore.core import Game, run

HERE = os.path.dirname(os.path.abspath(__file__))

GAME = Game(
    key="cs2", title="Trails of Cold Steel II", install_dir="Trails of Cold Steel II",
    save_subdir="ed8_2", save_size=493976,
    flag_base=0x692EC, flag_bytes=0x800, chapter_off=0x69AF8,
    chapters={0: "Prologue", 1: "Act 1", 2: "Intermission", 3: "Act 2", 4: "Finale",
              5: "Divertissement", 6: "Epilogue"},
    chest_opcode=b"\x4a\x0d",
    trophy_exclude=("m50",), trophy_name="Spoils of War",
    link_base=0x53A4, link_n=48, exp_base=0x6EA4,
    levels=[0, 1000, 2000, 3000, 4500, 6000, 7500],
    slots={1: "Alisa", 2: "Elliot", 3: "Laura", 4: "Machias", 5: "Emma", 6: "Jusis", 7: "Fie",
           8: "Gaius", 9: "Millium", 11: "Sara", 12: "Angelica", 13: "Towa", 14: "Sharon",
           15: "Claire", 16: "Toval", 17: "Elise", 18: "Alfin"},
    hidden={12, 13, 17, 18},
    final={**{i: 6000 for i in list(range(1, 10)) + [11]}, 13: 4500, 18: 4500},
    final_label="12/30",
    final_note="Final event also needs the 12/26 bonding event (+ Blade/Mech partner for Class VII & Sara).",
    enemy_base=0x71210, enemy_stride=0x30,
    ckpt_file=os.path.join(HERE, "checkpoints.json"),
)

def main(argv=None):
    run(GAME, argv)

if __name__ == "__main__":
    main()
