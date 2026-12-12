"""End-to-end report tests against real saves (tests/fixtures/<game>/saves).

Expected output lives in tests/fixtures/<game>/expected/. After an intended
output change, re-record it with:  UPDATE_GOLDEN=1 uv run pytest
"""
import contextlib, gzip, io, json, os, re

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


@pytest.fixture(scope="module")
def gamedata():
    out = {}
    for key in GAMES:
        with open(os.path.join(FIX, key, "gamedata.json"), encoding="utf8") as f:
            out[key] = json.load(f)
    return out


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


def report(g, gamedata, monkeypatch, argv, save_dir):
    monkeypatch.setattr(core, "load_chests", lambda g_, _dir: gamedata[g_.key]["chests"])
    monkeypatch.setattr(core, "load_notebook", lambda g_, _dir: gamedata[g_.key]["notebook"])
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        core.run(g, argv + ["--game", "unused", "--saves", str(save_dir)])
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
def test_report(key, save, case, gamedata, monkeypatch, save_dir):
    d = save_dir(key)
    text = report(GAMES[key], gamedata, monkeypatch, [str(d / save)] + CASES[case], d)
    check_golden(text, key, "expected", f"{save[:-4]}__{case}.txt")


@pytest.mark.parametrize("key", GAMES)
def test_timeline(key, gamedata, monkeypatch, save_dir):
    d = save_dir(key)
    check_golden(report(GAMES[key], gamedata, monkeypatch, ["--all"], d), key, "expected", "timeline.txt")


SECTION_TITLES = ("Chests", "Enemy notebook", "Bonding (Rean)", "Combat links (Rean)")

@pytest.mark.parametrize("argv,want", [
    ([], ["Chests", "Enemy notebook", "links"]),
    (["-c"], ["Chests"]),
    (["-be"], ["Enemy notebook", "links"]),
    (["-bec"], ["Chests", "Enemy notebook", "links"]),
    (["--no-chests"], ["Enemy notebook", "links"]),
])
@pytest.mark.parametrize("key", GAMES)
def test_section_flags(key, argv, want, gamedata, monkeypatch, save_dir):
    d = save_dir(key)
    g = GAMES[key]
    text = report(g, gamedata, monkeypatch, argv, d)
    shown = re.findall(r"^== (.+?) =+$", text, re.M)
    assert shown == [g.link_title if w == "links" else w for w in want]


@pytest.mark.parametrize("key", GAMES)
def test_default_is_not_verbose(key, gamedata, monkeypatch, save_dir):
    d = save_dir(key)
    g = GAMES[key]
    quiet = report(g, gamedata, monkeypatch, ["-c"], d)
    loud = report(g, gamedata, monkeypatch, ["-c", "-v"], d)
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
