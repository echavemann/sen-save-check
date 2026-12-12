# sen save checkers

a vibed save checker for the trails series, in the spirit of the zero/azure completion process: per-map chest tracking, enemy notebook tracking, and the hidden bonding levels the games don't show you.

## game support

| game | status | command |
|---|---|---|
| Trails of Cold Steel | supported | `uv run cs1-check` |
| Trails of Cold Steel II | supported | `uv run cs2-check` |
| Trails of Cold Steel III | supported | `uv run cs3-check` |
| Trails of Cold Steel IV | todo | |
| Trails into Reverie | todo | |

## usage

sections: `-c` chests, `-e` enemy notebook, `-b` bonding/links. flags combine (`-bec`); none = all sections, `-v` lists every chest.

    uv run cs3-check -c             # chests only
    uv run cs1-check -be            # enemies + bonding
