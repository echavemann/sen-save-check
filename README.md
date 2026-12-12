# sen save checkers

in the spirit of the zero/azure completion process, some save inspection utilities for chests, enemies, and bonding progress.

supported: cs1, cs2, cs3 — `uv run cs1-check` / `uv run cs2-check` / `uv run cs3-check`.

sections: `-c` chests, `-e` enemy notebook, `-b` bonding/links. flags combine (`-bec`); none = all sections, `-v` lists every chest.

    uv run cs3-check -c             # chests only
    uv run cs1-check -be            # enemies + bonding

## tests

`uv run pytest` checks the reports for two of my saves per game (`tests/fixtures/<game>/saves`) against recorded output; CI runs it on every push/PR. The game tables the checker normally reads from the install are frozen in `gamedata.json`, so no game is needed.

    uv run python tests/make_fixtures.py   # refresh saves + game data (needs the games installed)
    UPDATE_GOLDEN=1 uv run pytest          # re-record expected output after an intended change
