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
from cs4.save_check import GAME as CS4
from reverie.save_check import GAME as REVERIE

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
GAMES = {g.key: g for g in (CS1, CS2, CS3, CS4, REVERIE)}
UPDATE = bool(os.environ.get("UPDATE_GOLDEN"))
CASES = {"all": [], "c": ["-c"], "e": ["-e"], "b": ["-b"], "bec-v-extra": ["-bec", "-v", "--extra"]}


@pytest.fixture(autouse=True)
def no_install(monkeypatch):
    """Report tests use the bundled tables even on a machine with the games installed."""
    monkeypatch.setattr(core, "find_game_dir", lambda g: None)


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
        core.run(g, argv + ["-q", "--saves", str(save_dir)])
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
    links = ((["Bonding (Rean)"] if g.bond_base is not None else []) +
             ([g.link_title] if g.link_base is not None else []))
    assert shown == [x for w in want for x in (links if w == "links" else [w])]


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


@pytest.fixture
def fake_install(monkeypatch, tmp_path):
    """A stand-in install dir for game g whose extracted tables are `tables`."""
    calls = []
    def make(g, tables):
        d = tmp_path / "install"
        (d / "data" / "scripts" / "scena" / g.lang).mkdir(parents=True, exist_ok=True)
        (d / "data" / "text" / g.lang).mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(core, "find_game_dir", lambda g_: str(d))
        monkeypatch.setattr(core, "_check_cache", lambda g_: str(tmp_path / "checked"))
        monkeypatch.setattr(core, "extract_gamedata", lambda g_, _d: calls.append(1) or tables)
        return calls
    return make


@pytest.mark.parametrize("key", GAMES)
def test_tables_without_install(key):
    assert core.game_tables(GAMES[key]) == core.load_gamedata(GAMES[key])


@pytest.mark.parametrize("key", GAMES)
def test_tables_match_install_is_cached(key, fake_install, capsys):
    g = GAMES[key]
    bundled = core.load_gamedata(g)
    calls = fake_install(g, bundled)
    assert core.game_tables(g) == bundled
    assert core.game_tables(g) == bundled
    assert len(calls) == 1                      # second run skipped the re-extract
    assert "warning" not in capsys.readouterr().out


@pytest.mark.parametrize("key", GAMES)
def test_tables_mismatch_warns_and_uses_install(key, fake_install, capsys):
    g = GAMES[key]
    bundled = core.load_gamedata(g)
    fresh = {**bundled, "chests": bundled["chests"][1:]}
    calls = fake_install(g, fresh)
    core.setup_logging()
    assert core.game_tables(g) == fresh
    assert core.game_tables(g) == fresh
    assert len(calls) == 2                      # mismatch is not cached
    out = capsys.readouterr().out
    assert "warning: " in out and "differs from your install" in out and "only in gamedata.json" in out


@pytest.mark.parametrize("argv,want", [
    ([], {">"}),
    (["-q"], set()),
    (["--log-level", "warning"], set()),
    (["--debug"], {">", "[debug"}),
])
def test_log_levels(argv, want, save_dir, capsys):
    d = save_dir("cs1")
    core.run(CS1, ["-c", "--saves", str(d)] + argv)
    out = capsys.readouterr().out
    head = out[:out.index("Trails of Cold Steel\n")]       # diagnostics come before the report
    assert {l.split()[0] for l in head.splitlines()} == want
    if ">" in want:
        assert "> found 2 saves in" in head
        assert "> game install not found; skipping game data validation" in head
        assert "> reporting on save056.dat (newest)" in head
