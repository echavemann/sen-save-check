"""`save-check`: run the right game's checker.

    uv run save-check            # game whose newest save is most recent
    uv run save-check --cs3      # force a game (--cs1/--cs2/--cs3)
    uv run save-check path.dat   # game picked from the save's size
All other options are passed through (see `save-check --cs2 --help`).
"""
import os, sys

from . import core

def _games():
    from cs1.save_check import GAME as CS1
    from cs2.save_check import GAME as CS2
    from cs3.save_check import GAME as CS3
    return {"cs1": CS1, "cs2": CS2, "cs3": CS3}

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    games = _games()
    forced = [k for k in games if f"--{k}" in argv]
    argv = [x for x in argv if x.lstrip("-") not in games]
    if forced:
        g = games[forced[0]]
    else:
        save = next((x for x in argv if not x.startswith("-") and os.path.isfile(x)), None)
        if save:
            size = os.path.getsize(save)
            g = next((g for g in games.values() if g.save_size == size), None)
            if not g:
                sys.exit(f"{save}: size {size} doesn't match any supported game")
        else:
            newest = []
            for g in games.values():
                d = core.find_save_dir(g)
                s = core.list_saves(g, d) if d else []
                if s:
                    newest.append((os.path.getmtime(s[-1]), g))
            if not newest:
                sys.exit("No Cold Steel saves found.")
            g = max(newest, key=lambda t: t[0])[1]
    core.run(g, argv)

if __name__ == "__main__":
    main()
