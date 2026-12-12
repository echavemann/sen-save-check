# sen save checkers

in the spirit of the zero/azure completion process, some save inspection utilities for chests, enemies, and bonding progress.

supported: cs1, cs2, cs3 — `uv run cs1-check` / `uv run cs2-check` / `uv run cs3-check`.

sections: `-c` chests, `-e` enemy notebook, `-b` bonding/links. flags combine (`-bec`); none = all sections, `-v` lists every chest.

    uv run cs3-check -c             # chests only
    uv run cs1-check -be            # enemies + bonding
