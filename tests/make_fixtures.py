"""Rebuild the test fixtures from a local install + your saves (needs the games).

    uv run python tests/make_fixtures.py            # copy saves + game data, then
    UPDATE_GOLDEN=1 uv run pytest                   # re-record expected output

CI has no game install, so the chest/notebook tables the checker reads from the
game files are frozen into tests/fixtures/<game>/gamedata.json.
"""
import gzip, json, os, shutil, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sencore import core
from cs1.save_check import GAME as CS1
from cs2.save_check import GAME as CS2
from cs3.save_check import GAME as CS3

# a mid-game save and a late one per game (different chapters / chest counts)
PICKS = [(CS1, ["save036.dat", "save056.dat"]),
         (CS2, ["save030.dat", "save061.dat"]),
         (CS3, ["save030.dat", "save070.dat"])]

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

def main():
    for g, names in PICKS:
        out = os.path.join(FIX, g.key)
        shutil.rmtree(os.path.join(out, "saves"), ignore_errors=True)
        os.makedirs(os.path.join(out, "saves"))
        game, saves = core.find_game_dir(g), core.find_save_dir(g)
        for n in names:
            with open(os.path.join(saves, n), "rb") as src, \
                 gzip.GzipFile(os.path.join(out, "saves", n + ".gz"), "wb", 9, mtime=0) as dst:
                dst.write(src.read())
        data = dict(chests=core.load_chests(g, game), notebook=core.load_notebook(g, game))
        with open(os.path.join(out, "gamedata.json"), "w", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False, indent=0)
        print(f"{g.key}: {len(names)} saves, {len(data['chests'])} chests, {len(data['notebook'])} enemies")

if __name__ == "__main__":
    main()
