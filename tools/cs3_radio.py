"""Trails of Cold Steel III: which radio material for Munk (Radio Trista) a save has.

    uv run python tools/cs3_radio.py                 # newest save
    uv run python tools/cs3_radio.py path/to/save.dat

There are 10 pieces of material. Each is a conversation that ends with "Rean got
new material for the radio." and sets one scenario flag (opcode 10 <u16 flag>
right after that line in the map/talk script). Handing all 10 to Munk earns the
Abend Medal; each one handed in adds an Abend Sticker, so the sticker count is
how many were delivered. Pieces missed in a chapter can't be picked up later.
"""
import os, struct, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sencore import core
from cs3.save_check import GAME

# flag, chapter, where (script)
MATERIAL = [
    (0xFAE, 1, "Hotel Augusta, Saint-Arkh (t1030)"),
    (0xFAF, 1, "Parm - Private Home: a resident on life without orbal energy (t2060)"),
    (0xFB0, 2, "character conversation (talk script tk_sansan)"),
    (0xFB1, 2, "a department store employee (talk script tk_common)"),
    (0xFB2, 3, "Ordis - Private Home (t3240)"),
    (0xFB3, 3, "Alisha Casino: someone who lost big (t4060)"),
    (0xFB4, 3, "Lamare: a sweet story (t3400)"),
    (0xFB5, 4, "Lakelord Company (c2820)"),
    (0xFB6, 4, "Heimdallr Cathedral: a wild Sister (c3010)"),
    (0xFB7, 4, "Racecourse Premises (c3210)"),
]
# chapter = when each flag first turned on in a full first playthrough (CS3 saves)

INVENTORY, INV_STRIDE, INV_SLOTS = 0x365A0, 0x20, 4000   # u16 id, u16 qty; 9999 = empty
ABEND_STICKER, ABEND_MEDAL = 2320, 686

def item_count(d, item):
    n = 0
    for k in range(INV_SLOTS):
        iid, q = struct.unpack_from("<HH", d, INVENTORY + k * INV_STRIDE)
        if iid == item:
            n += q
    return n

def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:
        path = args[0]
    else:
        save_dir = core.find_save_dir(GAME)
        saves = core.list_saves(GAME, save_dir) if save_dir else []
        if not saves:
            sys.exit("No Trails of Cold Steel III saves found; pass a save path.")
        path = saves[-1]
    d, loc = core.read_save(GAME, path)
    found = [m for m in MATERIAL if core.is_set(GAME, d, m[0])]
    print(f"{os.path.basename(path)}   {core.chapter(GAME, d)[1]}   {loc}")
    print(f"Radio material: {len(found)}/{len(MATERIAL)} found, "
          f"{item_count(d, ABEND_STICKER)} delivered (Abend Stickers), "
          f"Abend Medal: {'yes' if item_count(d, ABEND_MEDAL) else 'no'}")
    for flag, ch, where in MATERIAL:
        mark = "x" if core.is_set(GAME, d, flag) else " "
        print(f"  [{mark}] Ch.{ch}  {where}")

if __name__ == "__main__":
    main()
