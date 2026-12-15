"""Trails of Cold Steel IV (PC, NISA) save checker: chests, enemy notebook, bonding, links.

    uv run cs4-check                 # newest save, every section
    uv run cs4-check -c              # only chests (-c chests, -e enemies, -b bonding; combine: -bec)
    uv run cs4-check --all           # one line per save
    uv run cs4-check path/to/save.dat

CS4 offsets (1,463,976-byte PC save, Saved Games/Falcom/ed8_psv4):
  header   u32 3, u32 2, u32 file size       0x41C    location string (0x414 = map id)
  0x9058   64x64 u8 link-level matrix (t_name.tbl IDs; Rean = row 0)
  0xC058   64x64 u32 link EXP (matrix + 0x3000)
  0x682BC  scenario flags (0xC00 bytes)      0x68EC8  chapter (0 Prologue .. 4 Act 3) = flags + 0xC0C
  0x6EA58  enemy records, 0x30 bytes each: name[0x20], u16 info mask (high byte 0x7F = fully scanned), u16 level
  0x164E20 bonding points, u32 x 20 in t_likelv.tbl LikeChara order (200 per star, max 5),
           after the same ffff/0cNN run as CS3's
Chests: opcode 54 0D in data/scripts/scena/dat_en (364 unique flags, no trial chests);
pinned with a save pair around opening one chest, and every chest flag stays set
once set across 68 saves. Link EXP thresholds are t_linkab.tbl LinkLevelExp (Lv7
max) and reproduce every stored level (25,180 linked pairs). Chapter bytes match the
save-menu titles; verified against saves from the Prologue through Act 3.
"""
import os

from sencore.core import Game, run

CS4_BASE = os.path.dirname(os.path.abspath(__file__))

GAME = Game(
    key="cs4", title="Trails of Cold Steel IV", install_dir="The Legend of Heroes Trails of Cold Steel IV",
    save_subdir="ed8_psv4", save_size=0x1656A8, size_off=8, loc_off=0x41C,
    lang="dat_en", item_tbl="t_item_en.tbl", notemons_pad=1,
    flag_base=0x682BC, flag_bytes=0xC00, chapter_off=0x68EC8,
    chapters={0: "Prologue", 1: "Act 1", 2: "Fragments", 3: "Act 2", 4: "Act 3"},
    chest_opcode=b"\x54\x0d",
    link_base=0x9058, link_n=64, exp_base=0xC058,
    levels=[0, 400, 1000, 1800, 2800, 4000, 5400],   # t_linkab.tbl LinkLevelExp (Lv7 max)
    # t_name.tbl character IDs; Rean is absent early on, so his row starts empty.
    # Others (e.g. Celine, Duvalie, the Crossbell/Liberl guests) show once linked.
    slots={10: "Juna", 11: "Kurt", 12: "Altina", 13: "Musse", 14: "Ash",
           1: "Alisa", 2: "Elliot", 3: "Laura", 4: "Machias", 5: "Emma", 6: "Jusis", 7: "Fie",
           8: "Gaius", 9: "Millium", 15: "Sara", 23: "Crow"},
    link_extra={16: "Aurelia", 17: "Agate", 18: "Angelica", 19: "Olivier", 20: "Tita", 21: "Tio",
                22: "Sharon", 24: "Vita", 25: "Toval", 26: "Estelle", 27: "Joshua", 28: "Renne",
                29: "Lloyd", 30: "Elie", 31: "Randy", 32: "Roselia", 33: "George", 35: "Duvalie",
                36: "Ines", 37: "Ennea", 38: "Xeno", 39: "Leonidas", 40: "Celine", 44: "Towa",
                45: "Elise", 46: "Alfin", 48: "Patrick", 49: "Scherazard"},
    hidden=set(), final={}, final_label="", final_note="",
    link_title="Combat links (Rean)",
    bond_base=0x164E20,
    bond_names=["Juna", "Kurt", "Altina", "Musse", "Ash", "Towa", "Alisa", "Elliot", "Laura",
                "Machias", "Emma", "Jusis", "Fie", "Gaius", "Duvalie", "Sara", "Celine", "Elise",
                "Alfin", "Crow"],
    enemy_base=0x6EA58, enemy_stride=0x30,
    ckpt_file=os.path.join(CS4_BASE, "checkpoints.json"),
    data_file=os.path.join(CS4_BASE, "gamedata.json"),
)

def main(argv=None):
    run(GAME, argv)
