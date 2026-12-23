"""Trails into Reverie (PC, NISA) save checker: chests, enemy notebook.

    uv run rev-check                 # newest save, every section
    uv run rev-check -c              # only chests (-c chests, -e enemies; combine: -ec)
    uv run rev-check --all           # one line per save
    uv run rev-check path/to/save.dat

Reverie saves (Saved Games/Falcom/ed8_psv5) are one zstd frame each, unpacking to a
1,720,032-byte dump laid out like CS3/CS4:
  header   u32 8, u32 3, u32 file size       0x41C    location string (0x414 = map id)
  0x80C3C  scenario flags (0xC00 bytes)
  0x81EC8  act (0 Prologue .. 4 Act IV, 5 Finale and after)
  0x81F24  chapter: route + act (0 Prologue, 1-3 Act I Rean/Lloyd/C, ..., 13 Finale, 15/17 Coda)
  0x87AB0  enemy records, 0x30 bytes each: name[0x20], u16 info mask (high byte 0x7F = fully scanned)
sdslot.dat: 0x2D0-byte slots as in CS1-4 (autosaves from slot 260).
Chests: opcodes 12 0D (item id in the script) and 1B 0D (contents set by an LP_tboxNN
callback, item 9999) in data/scripts/scena/dat_en, 209 unique flags. The flag base is
pinned with a save pair around opening Orchis Tower 36F tbox02 (flag 5120).
Chapter bytes match the save-menu titles in 68 saves from the Prologue through the Coda
(14 and 16 never seen; the Daydreams side stories keep the Coda value).
No bonding section: Reverie has no bonding events (bonding levels are only picked once,
at the start of Rean's route), and combat-link offsets aren't mapped yet.
"""
import os

from sencore.core import Game, run

REVERIE_BASE = os.path.dirname(os.path.abspath(__file__))

GAME = Game(
    key="reverie", title="Trails into Reverie", install_dir="The Legend of Heroes Trails into Reverie",
    save_subdir="ed8_psv5", save_size=0x1A3EE0, size_off=8, loc_off=0x41C,
    lang="dat_en", item_tbl="t_item.tbl", notemons_pad=1,
    flag_base=0x80C3C, flag_bytes=0xC00, chapter_off=0x81F24,
    chapters={0: "Prologue",
              1: "Rean: Act I", 2: "Lloyd: Act I", 3: "C: Act I",
              4: "Rean: Act II", 5: "Lloyd: Act II", 6: "C: Act II",
              7: "Rean: Act III", 8: "Lloyd: Act III", 9: "Rufus: Act III",
              10: "Rean: Act IV", 11: "Lloyd: Act IV", 12: "Rufus: Act IV",
              13: "Finale", 15: "Coda", 17: "Coda (Garden)"},
    chest_opcode=(b"\x12\x0d", b"\x1b\x0d"),
    enemy_base=0x87AB0, enemy_stride=0x30,
    ckpt_file=os.path.join(REVERIE_BASE, "checkpoints.json"),
    data_file=os.path.join(REVERIE_BASE, "gamedata.json"),
)

def main(argv=None):
    run(GAME, argv)
