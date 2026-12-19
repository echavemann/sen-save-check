"""Re-copy the test saves from your local save folders (tests/fixtures/<game>/saves).

    uv run python tests/make_fixtures.py            # copy saves (or: ... make_fixtures.py reverie), then
    UPDATE_GOLDEN=1 uv run pytest                   # re-record expected output
"""
import gzip, os, shutil, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sencore import core
from cs1.save_check import GAME as CS1
from cs2.save_check import GAME as CS2
from cs3.save_check import GAME as CS3
from cs4.save_check import GAME as CS4
from reverie.save_check import GAME as REVERIE

# a mid-game save and a late one per game (different chapters / chest counts)
PICKS = [(CS1, ["save036.dat", "save056.dat"]),
         (CS2, ["save030.dat", "save061.dat"]),
         (CS3, ["save030.dat", "save070.dat"]),
         (CS4, ["save001.dat", "save048.dat"]),
         (REVERIE, ["save000.dat", "save001.dat"])]   # before/after opening Orchis 36F tbox02

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

def main():
    only = set(sys.argv[1:])
    for g, names in PICKS:
        if only and g.key not in only:
            continue
        out = os.path.join(FIX, g.key)
        shutil.rmtree(os.path.join(out, "saves"), ignore_errors=True)
        os.makedirs(os.path.join(out, "saves"))
        saves = core.find_save_dir(g)
        for n in names:
            with open(os.path.join(saves, n), "rb") as src, \
                 gzip.GzipFile(os.path.join(out, "saves", n + ".gz"), "wb", 9, mtime=0) as dst:
                dst.write(src.read())
        print(f"{g.key}: {len(names)} saves")

if __name__ == "__main__":
    main()
