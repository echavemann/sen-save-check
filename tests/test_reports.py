"""End-to-end report tests against real saves (tests/fixtures/<game>/saves).

Expected output lives in tests/fixtures/<game>/expected/. After an intended
output change, re-record it with:  UPDATE_GOLDEN=1 uv run pytest
"""
import contextlib, gzip, io, os, re

import pytest

from sencore import core
from cs1.save_check import GAME as CS1
from cs2.save_check import GAME as CS2
from cs3.save_check import GAME as CS3

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
GAMES = {g.key: g for g in (CS1, CS2, CS3)}
UPDATE = bool(os.environ.get("UPDATE_GOLDEN"))
CASES = {"all": [], "c": ["-c"], "e": ["-e"], "b": ["-b"], "bec-v-extra": ["-bec", "-v", "--extra"]}


def saves_of(key):
    return sorted(f[:-3] for f in os.listdir(os.path.join(FIX, key, "saves")))


@pytest.fixture
def save_dir(tmp_path):
    """Unpack one game's fixture saves into a temp dir, oldest-first mtimes."""
    def make(key):
        d = tmp_path / key
        d.mkdir()
        for i, name in enumerate(saves_of(key)):
            with gzip.open(os.path.join(FIX, key, "saves", name + ".gz")) as src:
                (d / name).write_bytes(src.read())
            os.utime(d / name, (1_700_000_000 + i * 3600,) * 2)
        return d
    return make


def report(g, argv, save_dir):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        core.run(g, argv + ["--saves", str(save_dir)])
    out = buf.getvalue().replace(str(save_dir), "<saves>")
    return re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d", "<time>", out)


def check_golden(text, *parts):
    path = os.path.join(FIX, *parts)
    if UPDATE or not os.path.exists(path):
        if not UPDATE:
            pytest.fail(f"no expected output at {path}; run with UPDATE_GOLDEN=1")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf8", newline="\n") as f:
            f.write(text)
        return
    with open(path, encoding="utf8") as f:
        assert text == f.read()


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("key,save", [(k, s) for k in GAMES for s in saves_of(k)])
def test_report(key, save, case, save_dir):
    d = save_dir(key)
    text = report(GAMES[key], [str(d / save)] + CASES[case], d)
    check_golden(text, key, "expected", f"{save[:-4]}__{case}.txt")


@pytest.mark.parametrize("key", GAMES)
def test_timeline(key, save_dir):
    d = save_dir(key)
    check_golden(report(GAMES[key], ["--all"], d), key, "expected", "timeline.txt")


SECTION_TITLES = ("Chests", "Enemy notebook", "Bonding (Rean)", "Combat links (Rean)")

@pytest.mark.parametrize("argv,want", [
    ([], ["Chests", "Enemy notebook", "links"]),
    (["-c"], ["Chests"]),
    (["-be"], ["Enemy notebook", "links"]),
    (["-bec"], ["Chests", "Enemy notebook", "links"]),
    (["--no-chests"], ["Enemy notebook", "links"]),
])
@pytest.mark.parametrize("key", GAMES)
def test_section_flags(key, argv, want, save_dir):
    d = save_dir(key)
    g = GAMES[key]
    text = report(g, argv, d)
    shown = re.findall(r"^== (.+?) =+$", text, re.M)
    assert shown == [g.link_title if w == "links" else w for w in want]


@pytest.mark.parametrize("key", GAMES)
def test_default_is_not_verbose(key, save_dir):
    d = save_dir(key)
    g = GAMES[key]
    quiet = report(g, ["-c"], d)
    loud = report(g, ["-c", "-v"], d)
    assert "(-v to list them" in quiet and "COMPLETE maps (" not in quiet
    assert "COMPLETE maps (" in loud


@pytest.mark.parametrize("key", GAMES)
def test_saves_parse(key, save_dir):
    g = GAMES[key]
    d = save_dir(key)
    for name in saves_of(key):
        data, loc = core.read_save(g, str(d / name))
        assert loc != "?"
        assert core.chapter(g, data)[0] in g.chapters


def test_diff_gamedata():
    base = {"chests": [{"flag": 1, "contents": "A"}, {"flag": 2, "contents": "B"}],
            "notebook": [{"id": "mon1", "name": "X"}]}
    assert core.diff_gamedata(base, base) == []
    fresh = {"chests": [{"flag": 1, "contents": "Z"}, {"flag": 3, "contents": "C"}],
             "notebook": [{"id": "mon1", "name": "X"}, {"id": "mon2", "name": "Y"}]}
    diff = core.diff_gamedata(base, fresh)
    assert "chests 1: contents 'A' -> 'Z'" in diff
    assert any(l.startswith("chests 3: only in the game") for l in diff)
    assert any(l.startswith("chests 2: only in gamedata.json") for l in diff)
    assert any(l.startswith("notebook mon2: only in the game") for l in diff)
    assert len(diff) == 4


@pytest.mark.parametrize("key", GAMES)
def test_check_data(key, monkeypatch, tmp_path, capsys):
    g = GAMES[key]
    monkeypatch.setattr(core, "find_game_dir", lambda g_: None)
    assert core.check_gamedata(g) == 0                      # no install: nothing to check
    assert core.check_gamedata(g, str(tmp_path)) == 2       # not an install
    (tmp_path / "data" / "scripts" / "scena" / g.lang).mkdir(parents=True)
    bundled = core.load_gamedata(g)
    monkeypatch.setattr(core, "extract_gamedata", lambda g_, d: bundled)
    assert core.check_gamedata(g, str(tmp_path)) == 0
    changed = {**bundled, "chests": bundled["chests"][1:]}
    monkeypatch.setattr(core, "extract_gamedata", lambda g_, d: changed)
    assert core.check_gamedata(g, str(tmp_path)) == 1
    assert "only in gamedata.json" in capsys.readouterr().out
