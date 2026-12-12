# sen save checkers

a vibed save checker for the trails series, designed to save time. per-map chest tracking, enemy notebook tracking, and hidden bonding levels.

## game support

| game | status | command |
|---|---|---|
| Trails of Cold Steel | supported | `uv run cs1-check` |
| Trails of Cold Steel II | supported | `uv run cs2-check` |
| Trails of Cold Steel III | supported | `uv run cs3-check` |
| Trails of Cold Steel IV | supported (early game verified) | `uv run cs4-check` |
| Trails into Reverie | todo | |

## usage

sections: `-c` chests, `-e` enemy notebook, `-b` bonding/links. flags combine (`-bec`); none = all sections, `-v` lists every chest.

    uv run cs3-check -c             # chests only
    uv run cs1-check -be            # enemies + bonding
