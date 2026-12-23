"""Re-extract each game's bundled chest/notebook tables (csN/gamedata.json) from
the installed game. Only needed if a game update changes them.

    uv run python tools/extract_gamedata.py              # every game found
    uv run python tools/extract_gamedata.py cs2 --game "D:/.../Trails of Cold Steel II"
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sencore import core
from cs1.save_check import GAME as CS1
from cs2.save_check import GAME as CS2
from cs3.save_check import GAME as CS3
from cs4.save_check import GAME as CS4
from reverie.save_check import GAME as REVERIE

GAMES = {g.key: g for g in (CS1, CS2, CS3, CS4, REVERIE)}

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("games", nargs="*", metavar="|".join(GAMES), help="default: all")
    ap.add_argument("--game", help="install dir (with a single game)")
    a = ap.parse_args()
    keys = a.games or list(GAMES)
    if set(keys) - set(GAMES):
        ap.error(f"unknown game(s): {', '.join(sorted(set(keys) - set(GAMES)))}")
    if a.game and len(keys) != 1:
        ap.error("--game needs exactly one game")
    for k in keys:
        g = GAMES[k]
        game_dir = a.game or core.find_game_dir(g)
        if not game_dir:
            print(f"{k}: install not found, skipped (pass --game)"); continue
        data = core.extract_gamedata(g, game_dir)
        with open(g.data_file, "w", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False, indent=0)
        print(f"{k}: {len(data['chests'])} chests, {len(data['notebook'])} enemies -> {g.data_file}")

if __name__ == "__main__":
    main()
