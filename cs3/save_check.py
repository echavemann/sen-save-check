"""Trails of Cold Steel III (PC, NISA) save checker: chests, enemy notebook, links.

    uv run cs3-check                 # newest save, every section
    uv run cs3-check -c              # only chests (-c chests, -e enemies, -b bonding; combine: -bec)
    uv run cs3-check --all           # one line per save
    uv run cs3-check path/to/save.dat

CS3 offsets (1,311,424-byte PC save, Saved Games/Falcom/ed8_psv3):
  header   u32 2, u32 1, u32 file size       0x41C    location string (0x414 = map id)
  0x365A0  inventory, 32-byte records (u16 id, u16 qty; 9999 = empty)
  0x676B8  scenario flags (0x800 bytes)      0x67EC4  chapter (0 Prologue .. 5 Final Chapter)
  0x6C7C   48x48 u8 combat-link matrix       0x877C   Rean's link EXP, u32 per char ID
  0x6D444  enemy records, 0x30 bytes each: name[0x20], u16 info mask (high byte 0x7F = fully scanned), u16 level
  0x13FF28 bonding points, u32 x 21 in t_likelv.tbl LikeChara order (200 per star, max 5)
Same relative layout as CS2 (chapter = flags + 0x80C, link EXP = matrix + 0x1B00).
Chests: opcode 54 0D in data/scripts/scena/dat_en (224 unique flags, no trial chests).
Chapter bytes match the save-menu titles; link EXP thresholds are t_linkab.tbl
LinkLevelExp and reproduce every stored link level.
"""
import os

from sencore.core import Game, run

CS3_BASE = os.path.dirname(os.path.abspath(__file__))

GAME = Game(
    key="cs3", title="Trails of Cold Steel III", install_dir="The Legend of Heroes Trails of Cold Steel III",
    save_subdir="ed8_psv3", save_size=0x1402C0, size_off=8, loc_off=0x41C,
    lang="dat_en", item_tbl="t_item_en.tbl", notemons_pad=1,
    flag_base=0x676B8, flag_bytes=0x800, chapter_off=0x67EC4,
    chapters={0: "Prologue", 1: "Chapter 1", 2: "Chapter 2", 3: "Chapter 3", 4: "Chapter 4",
              5: "Final Chapter"},
    chest_opcode=b"\x54\x0d",
    link_base=0x6C7C, link_n=48, exp_base=0x877C,
    levels=[0, 800, 2000, 3400, 5000],   # t_linkab.tbl LinkLevelExp (Lv5 max)
    # t_name.tbl character IDs (combat links are with party members)
    slots={10: "Juna", 11: "Kurt", 12: "Altina", 13: "Musse", 14: "Ash",
           1: "Alisa", 2: "Elliot", 3: "Laura", 4: "Machias", 5: "Emma", 6: "Jusis", 7: "Fie",
           8: "Gaius", 9: "Millium", 15: "Sara", 16: "Aurelia", 17: "Agate", 18: "Angelica",
           19: "Olivier", 20: "Tita", 21: "Tio", 22: "Sharon", 23: "Claire", 24: "Lechter"},
    hidden=set(), final={}, final_label="", final_note="",
    link_title="Combat links (Rean)",
    bond_base=0x13FF28,
    bond_names=["Juna", "Kurt", "Altina", "Musse", "Ash", "Towa", "Alisa", "Elliot", "Laura",
                "Machias", "Emma", "Jusis", "Fie", "Gaius", "Millium", "Sara", "Claire", "Sharon",
                "Celine", "Elise", "Alfin"],
    enemy_base=0x6D444, enemy_stride=0x30,
    ckpt_file=os.path.join(CS3_BASE, "checkpoints.json"),
    data_file=os.path.join(CS3_BASE, "gamedata.json"),
)

def main(argv=None):
    run(GAME, argv)
