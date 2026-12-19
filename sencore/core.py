"""Game-independent save checking for the Trails of Cold Steel PC saves.

A game is described by a `Game` profile (offsets, tables, rules); everything
else here is shared. All reading is read-only.

Shared format facts (CS1 and CS2 PC):
  * a save is a raw memory dump: u32 file size, u32 version 8, no checksum
  * 0x414: location / chapter title string
  * scenario flags: a bit array, flag N = bit N&7 of byte base + N>>3
  * chests: map-script opcode <op> "tboxNN|kboxNN\\0 callback\\0 u16 flag u16 item"
  * enemy notebook: fixed-stride records of name[0x20] + u16 info mask;
    high byte = notebook sections revealed (0x40 met, 0x7F all), low byte
    0xFF once analyzed, else what looks like a defeat count. Story bosses
    that can't be beaten normally stop at 0x7Fnn and still show as complete
    in-game, so "fully scanned" = high byte 0x7F
  * link levels: an N x N u8 matrix; link EXP: u32 per character on Rean's row
  * sdslot.dat: 0x2D0-byte save-menu summary per manual slot
  * Reverie: the same kind of dump, but each save file is one zstd frame
"""
import argparse, glob, hashlib, json, logging, os, re, struct, sys, time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple, Union

log = logging.getLogger("sencore")

class _StdoutHandler(logging.StreamHandler):
    """Writes to whatever sys.stdout is at the time (so redirects/pytest capture work)."""
    def __init__(self):
        super().__init__()
    @property
    def stream(self):
        return sys.stdout
    @stream.setter
    def stream(self, _):
        pass
    def handleError(self, record):
        if isinstance(sys.exc_info()[1], BrokenPipeError):   # e.g. piped into `head`
            return
        super().handleError(record)

class _Formatter(logging.Formatter):
    def format(self, r):
        msg = super().format(r)
        if r.levelno >= logging.WARNING:
            return f"{r.levelname.lower()}: {msg}"
        if r.levelno <= logging.DEBUG:
            return f"[debug +{r.relativeCreated:.0f}ms] {msg}"
        return f"> {msg}"

def setup_logging(level="info"):
    """Diagnostics go to stdout ahead of the report: '> ...' lines (info), warnings,
    and with --debug also '[debug +Nms] ...' lines with timings."""
    log.setLevel(level.upper())
    if not any(isinstance(h, _StdoutHandler) for h in log.handlers):
        h = _StdoutHandler()
        h.setFormatter(_Formatter())
        log.addHandler(h)
        log.propagate = False

ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"

def _zstd_decompress(data):
    try:
        from compression import zstd          # Python 3.14+
        return zstd.decompress(data)
    except ImportError:
        pass
    try:
        import zstandard
    except ImportError:
        sys.exit("This game's saves are zstd-compressed: install the 'zstandard' package "
                 "(uv run does this for you) or use Python 3.14+.")
    return zstandard.ZstdDecompressor().decompress(data)

def _zstd_content_size(head):
    """Decompressed size declared in a zstd frame header (None if not declared)."""
    fhd = head[4]
    fcs_flag, single, did_flag = fhd >> 6, fhd >> 5 & 1, fhd & 3
    i = 5 + (not single) + (0, 1, 2, 4)[did_flag]
    n = (1 if single else 0, 2, 4, 8)[fcs_flag]
    if not n or len(head) < i + n:
        return None
    return int.from_bytes(head[i:i + n], "little") + (256 if n == 2 else 0)

def save_size(path):
    """Size of the save once unpacked: the file size, or a zstd frame's declared size."""
    with open(path, "rb") as f:
        head = f.read(18)
    if head[:4] == ZSTD_MAGIC and len(head) >= 6:
        return _zstd_content_size(head)
    return os.path.getsize(path)

def read_bytes(path):
    d = open(path, "rb").read()
    return _zstd_decompress(d) if d[:4] == ZSTD_MAGIC else d

FULL_SCAN = 0x7F   # high byte of the info mask: every notebook section revealed

def fully_scanned(mask):
    return mask is not None and mask >> 8 == FULL_SCAN
SLOT_SIZE = 0x2D0


@dataclass
class Game:
    key: str                         # "cs1"
    title: str                       # "Trails of Cold Steel"
    install_dir: str                 # folder name under steamapps/common
    save_subdir: str                 # folder under Saved Games/Falcom
    save_size: int
    flag_base: int
    flag_bytes: int
    chapter_off: int
    chapters: Dict[int, str]
    chest_opcode: Union[bytes, Tuple[bytes, ...]]   # one opcode, or several (Reverie)
    enemy_base: int
    enemy_stride: int
    ckpt_file: str
    data_file: str                   # bundled chest/notebook tables (gamedata.json)
    # link levels + EXP; link_base None = the game has no bonding section
    link_base: Optional[int] = None
    link_n: int = 0
    exp_base: int = 0
    levels: List[int] = field(default_factory=list)       # total EXP for Lv1, Lv2, ...
    slots: Dict[int, str] = field(default_factory=dict)   # link-matrix index -> name (shown order)
    hidden: set = field(default_factory=set)
    final: Dict[int, int] = field(default_factory=dict)   # slot -> Link EXP needed for the final event
    final_label: str = ""
    final_note: str = ""
    trophy_exclude: Optional[Tuple[str, ...]] = None   # map prefixes outside the chest trophy
    trophy_name: str = ""
    clears_off: Optional[int] = None  # u16 completed-playthrough counter
    notes: List[str] = field(default_factory=list)
    lang: str = "dat_us"             # scena/text subfolder (CS3+: dat_en)
    item_tbl: str = "t_item.tbl"     # CS3+: t_item_en.tbl
    size_off: int = 0                # where the u32 file size sits in the header
    loc_off: int = 0x414             # location string
    notemons_pad: int = 0            # bytes between QSMons id\0 and u16 area (CS3: 1)
    link_title: str = "Bonding (Rean)"
    # CS3+: bonding points (notebook stars), u32 per t_likelv.tbl LikeChara row
    bond_base: Optional[int] = None
    bond_names: List[str] = field(default_factory=list)   # LikeChara order
    bond_step: int = 200                                   # points per star
    bond_max: int = 5
    # link-matrix index -> name, listed after `slots` only once Rean has link EXP with them
    link_extra: Dict[int, str] = field(default_factory=dict)


# ---------------------------------------------------------------- locating
def _user_dirs():
    if os.name == "nt":
        yield os.environ.get("USERPROFILE", "")
    else:  # WSL: every Windows user, then the Linux home
        yield from glob.glob("/mnt/c/Users/*")
        yield os.path.expanduser("~")

def find_save_dir(g: Game):
    for u in _user_dirs():
        d = os.path.join(u, "Saved Games", "Falcom", g.save_subdir)
        if os.path.isdir(d) and glob.glob(os.path.join(d, "save*.dat")):
            log.debug("save dir: %s", d)
            return d
        log.debug("no saves in %s", d)
    log.debug("no %s save dir found", g.key)
    return None

def steam_libraries():
    roots = (["C:/Program Files (x86)/Steam"] if os.name == "nt"
             else ["/mnt/c/Program Files (x86)/Steam", "/mnt/c/Program Files/Steam"])
    libs = list(roots)
    for r in roots:
        vdf = os.path.join(r, "steamapps", "libraryfolders.vdf")
        if os.path.exists(vdf):
            log.debug("steam library list: %s", vdf)
            for p in re.findall(r'"path"\s+"([^"]+)"', open(vdf, encoding="utf8", errors="replace").read()):
                p = p.replace("\\\\", "/").replace("\\", "/")
                if os.name != "nt" and re.match(r"[A-Za-z]:", p):
                    p = "/mnt/" + p[0].lower() + p[2:]
                libs.append(p)
    log.debug("steam libraries: %s", libs)
    return libs

def find_game_dir(g: Game):
    for lib in steam_libraries():
        d = os.path.join(lib, "steamapps", "common", g.install_dir)
        if os.path.isdir(os.path.join(d, "data", "scripts", "scena", g.lang)):
            return d
        log.debug("no install at %s", d)
    return None

def list_saves(g: Game, save_dir):
    fs = []
    for f in glob.glob(os.path.join(save_dir, "*.dat")):
        if not re.fullmatch(r"(save\d{3}|autosave\d{2})\.dat", os.path.basename(f)):
            continue
        size = save_size(f)
        if size == g.save_size:
            fs.append(f)
        else:
            log.debug("skipping %s: %s bytes, not a %s save (%d)", os.path.basename(f), size, g.key, g.save_size)
    log.info("found %d save%s in %s", len(fs), "s" * (len(fs) != 1), save_dir)
    return sorted(fs, key=os.path.getmtime)

# ---------------------------------------------------------------- game data
def load_gamedata(g: Game):
    """The chest and notebook tables, as extracted from the game by extract_gamedata."""
    with open(g.data_file, encoding="utf8") as f:
        data = json.load(f)
    log.debug("loaded %s: %d chests, %d enemies", g.data_file, len(data["chests"]), len(data["notebook"]))
    return data

def extract_gamedata(g: Game, game_dir):
    """Read the chest and notebook tables out of a game install."""
    return dict(chests=extract_chests(g, game_dir), notebook=extract_notebook(g, game_dir))

DATA_KEYS = {"chests": "flag", "notebook": "id"}

def diff_gamedata(bundled, fresh):
    """Lines describing how freshly extracted tables differ from the bundled ones."""
    out = []
    for table, key in DATA_KEYS.items():
        old = {r[key]: r for r in bundled[table]}
        new = {r[key]: r for r in fresh[table]}
        for k in sorted(new.keys() - old.keys(), key=str):
            out.append(f"{table} {k}: only in the game  {new[k]}")
        for k in sorted(old.keys() - new.keys(), key=str):
            out.append(f"{table} {k}: only in gamedata.json  {old[k]}")
        for k in sorted(old.keys() & new.keys(), key=str):
            for f in sorted(old[k].keys() | new[k].keys()):
                if old[k].get(f) != new[k].get(f):
                    out.append(f"{table} {k}: {f} {old[k].get(f)!r} -> {new[k].get(f)!r}")
    return out

def _check_cache(g: Game):
    return os.path.join(os.path.dirname(g.data_file), ".gamedata_checked")

def _fingerprint(g: Game, game_dir):
    """Cheap identity of the install's tables + the bundled JSON: a few stats, no reads
    of the ~350 map scripts (slow on /mnt/c). A game update rewrites these."""
    data = os.path.join(game_dir, "data")
    paths = [os.path.join(data, "scripts", "scena", g.lang), os.path.join(data, "text", g.lang)]
    paths += [os.path.join(data, "text", g.lang, n)
              for n in ("t_place.tbl", g.item_tbl, "t_mons.tbl", "t_notemons.tbl")]
    st = [(os.stat(p).st_mtime_ns, os.stat(p).st_size) if os.path.exists(p) else None for p in paths]
    with open(g.data_file, "rb") as f:
        bundled = hashlib.sha256(f.read()).hexdigest()
    return json.dumps([os.path.abspath(game_dir), st, bundled])

def game_tables(g: Game):
    """The bundled tables, checked against the game install when one is found.
    The check re-extracts only when the install or gamedata.json changed since the
    last good check; on a mismatch it warns and uses the install's tables."""
    bundled = load_gamedata(g)
    game_dir = find_game_dir(g)
    if not game_dir:
        log.info("game install not found; skipping game data validation")
        return bundled
    log.info("found the game in %s", game_dir)
    try:
        fp = _fingerprint(g, game_dir)
        with open(_check_cache(g)) as f:
            if f.read() == fp:
                log.info("game data already validated against this install")
                return bundled
        log.info("install or gamedata.json changed since the last validation; re-validating")
    except FileNotFoundError:
        log.info("validating game data against the install")
    except OSError as e:
        log.info("could not read the validation cache (%s); validating", e)
    t = time.perf_counter()
    try:
        fresh = extract_gamedata(g, game_dir)
    except Exception as e:   # odd install: the bundled tables are still fine
        log.warning("could not read tables from %s (%s); using gamedata.json", game_dir, e)
        log.debug("extract failure", exc_info=True)
        return bundled
    log.debug("extracted tables from the install in %.0fms", (time.perf_counter() - t) * 1000)
    diff = diff_gamedata(bundled, fresh)
    if not diff:
        log.info("game data validated: %d chests, %d enemies match the install",
                 len(fresh["chests"]), len(fresh["notebook"]))
        try:
            with open(_check_cache(g), "w") as f:
                f.write(fp)
        except OSError as e:
            log.debug("could not write %s: %s", _check_cache(g), e)
        return bundled
    more = f"\n    ... {len(diff) - 5} more" if len(diff) > 5 else ""
    log.warning("%s/gamedata.json differs from your install (%d difference%s); using the install's tables.\n"
                "  update it with: uv run python tools/extract_gamedata.py %s\n%s%s",
                g.key, len(diff), "s" * (len(diff) != 1), g.key,
                "\n".join("    " + line for line in diff[:5]), more)
    return fresh

def _tbl_header_end(data: bytes):
    """CS2+ tables start with u16 entry count, u32 tag count, then (name\\0, u32 count)
    per tag. Skip that so a tag name in the header isn't read as an entry. CS1 has none."""
    if len(data) < 6:
        return 0
    n = struct.unpack_from("<I", data, 2)[0]
    if not 1 <= n <= 64:
        return 0
    i = 6
    for _ in range(n):
        j = data.find(b"\0", i)
        if j <= i or j - i > 32 or not data[i:j].isascii() or not data[i:j].isalnum() and b"_" not in data[i:j]:
            return 0
        i = j + 5
    return i

def tbl_entries(data: bytes, tag: bytes):
    t = tag + b"\0"; i = _tbl_header_end(data)
    while (i := data.find(t, i)) != -1:
        n = struct.unpack_from("<H", data, i + len(t))[0]
        yield data[i + len(t) + 2: i + len(t) + 2 + n]
        i += len(t) + 2 + n

def _text(g: Game, game_dir, name):
    return open(os.path.join(game_dir, "data", "text", g.lang, name), "rb").read()

def extract_chests(g: Game, game_dir):
    places = {}
    for e in tbl_entries(_text(g, game_dir, "t_place.tbl"), b"PlaceTableData"):
        s = e[4:].split(b"\0")
        # CS1/2: map\0name ; CS3: map\0 <4 bytes> n\0 name -> first real string after the map id
        name = next((x for x in s[1:] if len(x) > 1), None)
        if s[0] and name:
            places.setdefault(s[0].decode(), name.decode("utf8", "replace"))
    items = {}
    it = _text(g, game_dir, g.item_tbl)
    for e in tbl_entries(it, b"item"):
        s = e.rstrip(b"\0").split(b"\0")
        if len(s) >= 2:
            items[struct.unpack_from("<H", e)[0]] = s[-2].split(b"\xff\xff")[-1].decode("utf8", "replace")
    for e in [*tbl_entries(it, b"item_q"), *tbl_entries(it, b"item_e")]:
        # quartz, and Reverie's item_e equipment: name is the last "\xff\xff<text>\0"
        names = re.findall(rb"\xff\xff([^\x00\xff]{2,})\x00", e)
        if names and len(e) >= 2:
            items.setdefault(struct.unpack_from("<H", e)[0], names[-1].decode("utf8", "replace"))
    ops = g.chest_opcode if isinstance(g.chest_opcode, tuple) else (g.chest_opcode,)
    pat = re.compile(rb"(?:" + b"|".join(map(re.escape, ops)) + rb")" + rb"([tk]box\d+)\x00([\x20-\x7e]*)\x00(....)", re.S)
    chests = {}
    for f in sorted(glob.glob(os.path.join(game_dir, "data", "scripts", "scena", g.lang, "*.dat"))):
        mp = os.path.basename(f)[:-4]
        if mp.startswith("a") or not mp.isalnum():   # debug/test maps; stray copies like "m1310 (1)"
            continue
        for m in pat.finditer(open(f, "rb").read()):
            flag, item = struct.unpack("<HH", m.group(3))
            name, cb = m.group(1).decode(), m.group(2).decode()
            if "mbox" in cb:   what = "monster chest"
            elif item == 9999: what = "random/event"
            else:              what = items.get(item, f"item id {item}")
            chests.setdefault(flag, dict(map=mp, place=places.get(mp, mp), name=name,
                                         trial=name.startswith("k"), contents=what, flag=flag))
    return list(chests.values())

def extract_notebook(g: Game, game_dir):
    """t_notemons.tbl entries as dicts with tab = 'main' | 'extra' (others dropped)."""
    disp = {}
    for e in tbl_entries(_text(g, game_dir, "t_mons.tbl"), b"status"):
        p = e.split(b"\0")
        if len(p) > 4:
            name = e.rstrip(b"\0").split(b"\0")[-2]
            if b"\xff\xff" in name:            # CS4+: \xff\xff<name>
                name = name.split(b"\xff\xff")[-1]
            else:                               # Reverie: some have a binary u16 before the name
                name = re.sub(rb"^.?[\x01-\x1f]", b"", name, flags=re.S)
            disp[p[0].decode("ascii", "replace")] = name.decode("utf8", "replace")
    nm = _text(g, game_dir, "t_notemons.tbl")
    areas = {struct.unpack_from("<H", e)[0]: e[2:].split(b"\0")[0].decode("utf8", "replace")
             for e in tbl_entries(nm, b"QSChapter") if len(e) > 2}
    book = []
    for e in tbl_entries(nm, b"QSMons"):
        mid, _, rest = e.partition(b"\0")
        rest = rest[g.notemons_pad:]
        if not mid or len(rest) < 4:
            continue
        a, idx = struct.unpack_from("<HH", rest)
        kind = struct.unpack_from("<H", rest, 4)[0] if len(rest) >= 6 else None   # CS2 only
        area = areas.get(a, str(a))
        if kind is None:
            tab = "extra" if area == "EXTRA" else "main"
        else:
            tab = {0: "main", 1: "extra"}.get(kind)
        if tab:
            mid = mid.decode("ascii", "replace")
            book.append(dict(id=mid, idx=idx, tab=tab, area=area, name=disp.get(mid, mid)))
    return book

# ---------------------------------------------------------------- save
def read_save(g: Game, path):
    d = read_bytes(path)
    if len(d) != g.save_size or struct.unpack_from("<I", d, g.size_off)[0] != g.save_size:
        raise ValueError(f"{path}: not a {g.title} PC save (size/header mismatch)")
    loc = re.search(rb"[\x20-\x7e][^\x00]{2,}", d[g.loc_off:g.loc_off + 0x4C])
    return d, (loc.group().decode("utf8", "replace") if loc else "?")

def is_set(g: Game, d, flag):
    return bool(d[g.flag_base + (flag >> 3)] >> (flag & 7) & 1)

def flags_set(g: Game, d):
    return {i for i in range(g.flag_bytes * 8) if d[g.flag_base + (i >> 3)] >> (i & 7) & 1}

def chapter(g: Game, d):
    c = d[g.chapter_off]
    return c, g.chapters.get(c, f"chapter byte {c}")

def clears(g: Game, d):
    return struct.unpack_from("<H", d, g.clears_off)[0] if g.clears_off is not None else None

def slot_info(path):
    m = re.fullmatch(r"save(\d{3})\.dat", os.path.basename(path))
    sd = os.path.join(os.path.dirname(path), "sdslot.dat")
    if not m or not os.path.exists(sd):
        return None
    with open(sd, "rb") as f:
        f.seek(int(m.group(1)) * SLOT_SIZE); b = f.read(SLOT_SIZE)
    if not b.strip(b"\0"):
        return None
    lines = re.split(rb"Play ?[Tt]ime", b[0xC0:0x2C0])[0].decode("utf8", "replace").split("\n")
    return dict(title=lines[0].strip("\0 "), objective=(lines[1].strip("\0 \u3000") if len(lines) > 1 else ""))

def enemy_records(g: Game, d):
    out, o = {}, g.enemy_base
    while o + g.enemy_stride <= len(d) and 0x20 < d[o] < 0x7f:
        out[d[o:o + 0x20].split(b"\0")[0].decode("ascii", "replace")] = struct.unpack_from("<H", d, o + 0x20)[0]
        o += g.enemy_stride
    return out

def link_level(g: Game, d, slot):
    return d[g.link_base + slot]                       # Rean's row of the matrix

def link_exp(g: Game, d, slot):
    return struct.unpack_from("<I", d, g.exp_base + 4 * slot)[0]

# ---------------------------------------------------------------- summaries
def chest_summary(g: Game, d, chests):
    reg = [c for c in chests if not c["trial"]]
    tri = [c for c in chests if c["trial"]]
    n = lambda cs: sum(is_set(g, d, c["flag"]) for c in cs)
    s = dict(reg=(n(reg), len(reg)), trial=(n(tri), len(tri)))
    if g.trophy_exclude:
        tro = [c for c in reg if not c["map"].startswith(g.trophy_exclude)]
        s["trophy"] = (n(tro), len(tro))
    return s

def enemy_summary(d, g, book):
    r = enemy_records(g, d)
    out = {}
    for tab in ("main", "extra"):
        bk = [b for b in book if b["tab"] == tab]
        out[tab] = (sum(b["id"] in r for b in bk), sum(fully_scanned(r.get(b["id"])) for b in bk), len(bk))
    return out

# ---------------------------------------------------------------- story checkpoints
MIN_FLAGS, REACHED = 3, 0.8

def calibrate(g: Game, saves, chest_flags, quiet=False):
    """Flags that switch on at a save and stay on in every later save become a
    checkpoint. Uses one playthrough only (lowest clear count), ordered by
    chapter then number of flags set, so reloads and NG+ don't break it."""
    rows = []
    for p in saves:
        d, loc = read_save(g, p)
        rows.append((p, d, loc, flags_set(g, d)))
    if g.clears_off is not None and rows:
        first_run = min(clears(g, r[1]) for r in rows)
        rows = [r for r in rows if clears(g, r[1]) == first_run]
    rows.sort(key=lambda r: (chapter(g, r[1])[0], len(r[3]), os.path.getmtime(r[0])))
    ckpts, seen = [], set()
    for k, (p, d, loc, fs) in enumerate(rows):
        persistent = set.intersection(*[r[3] for r in rows[k:]]) - seen - chest_flags
        seen |= fs
        if k == 0 or len(persistent) >= MIN_FLAGS:
            si = slot_info(p)
            what = si["objective"] if si and si["objective"] else loc
            ckpts.append(dict(n=len(ckpts), chapter=chapter(g, d)[0], label=f"{chapter(g, d)[1]}: {what}",
                              source=os.path.basename(p), flags=sorted(persistent)))
    json.dump(dict(version=1, checkpoints=ckpts), open(g.ckpt_file, "w"), indent=0)
    if not quiet:
        print(f"Wrote {len(ckpts)} checkpoints from {len(rows)} saves -> {g.ckpt_file}")

def load_ckpts(g: Game):
    if not os.path.exists(g.ckpt_file):
        return None
    return json.load(open(g.ckpt_file))["checkpoints"]

def place(fs, ckpts):
    best = ckpts[0]
    for c in ckpts[1:]:
        if c["flags"] and sum(f in fs for f in c["flags"]) / len(c["flags"]) >= REACHED:
            best = c
    i = ckpts.index(best)
    return best, (ckpts[i + 1] if i + 1 < len(ckpts) else None)

# ---------------------------------------------------------------- report sections
def _section(title):
    print(f"\n== {title} " + "=" * max(0, 60 - len(title)))

def _best(rows, key):
    """(value, save name) of the save with the highest key."""
    v, p = max(((key(r), r[0]) for r in rows), key=lambda t: t[0])
    return v, os.path.basename(p)

def section_story(g, path, d, ckpts):
    si = slot_info(path)
    if si and si["objective"]:
        print(f"  {si['title']}: {si['objective']}")
    c = clears(g, d)
    if c is not None:
        print(f"  Playthrough: {'first run' if c == 0 else f'cleared {c} time(s) before this save'}")
    if ckpts:
        best, nxt = place(flags_set(g, d), ckpts)
        print(f"  checkpoint #{best['n']}/{len(ckpts) - 1}: {best['label']}   (from {best['source']})")
        if nxt:
            print(f"  next known:      #{nxt['n']} {nxt['label']}")

def section_chests(g, d, chests, verbose, rows):
    s = chest_summary(g, d, chests)
    parts = []
    if "trophy" in s:
        parts.append(f"{g.trophy_name}: {s['trophy'][0]}/{s['trophy'][1]}")
    parts.append(f"chests: {s['reg'][0]}/{s['reg'][1]}")
    if s["trial"][1]:
        parts.append(f"trial: {s['trial'][0]}/{s['trial'][1]}")
    print("  " + "   ".join(parts))
    if rows:
        v, name = _best(rows, lambda r: chest_summary(g, r[1], chests)["reg"][0])
        if v > s["reg"][0]:
            print(f"  (your best save for chests is {name}: {v}/{s['reg'][1]})")
    section_chest_maps(g, d, chests, verbose)

def section_chest_maps(g, d, chests, verbose):
    """Per-map view: partially opened maps (with what's missing), untouched maps, complete maps."""
    by = {}
    for c in chests:
        by.setdefault((c["map"], c["place"]), []).append(c)
    rows = []
    for (mp, place), cs in sorted(by.items()):
        miss = [c for c in cs if not is_set(g, d, c["flag"])]
        rows.append((mp, place, len(cs) - len(miss), len(cs), miss))
    partial = [r for r in rows if 0 < r[2] < r[3]]
    untouched = [r for r in rows if r[2] == 0]
    done = [r for r in rows if r[2] == r[3]]
    def line(r, show_missing=True):
        mp, place, o, t, miss = r
        tag = " *" if g.trophy_exclude and mp.startswith(g.trophy_exclude) else ""
        tail = ("   missing: " + "; ".join(f"{c['name']}={c['contents']}" for c in miss)) if show_missing and miss else ""
        return f"    {mp:6s} {(place + tag)[:40]:40s} {o:2d}/{t:<2d}{tail}".rstrip()
    print(f"\n  PARTIALLY OPENED maps ({len(partial)})  <- check these")
    for r in partial: print(line(r))
    print(f"\n  NOT STARTED maps ({len(untouched)})")
    for r in untouched: print(line(r, verbose))
    if verbose:
        print(f"\n  COMPLETE maps ({len(done)})")
        for r in done: print(line(r))
    else:
        print(f"\n  COMPLETE maps: {len(done)}  (-v to list them and show contents everywhere)")
    if g.trophy_exclude:
        print(f"  * not counted toward {g.trophy_name}")
    if any(c["trial"] for c in chests):
        print("  kbox = trial chest")

def section_enemies(g, d, book, extra, rows):
    r = enemy_records(g, d)
    for tab, title in (("main", "Main notebook"), ("extra", "EXTRA tab")):
        bk = [b for b in book if b["tab"] == tab]
        if not bk:
            continue
        met = [b for b in bk if b["id"] in r]
        full = [b for b in met if fully_scanned(r[b["id"]])]
        print(f"  {title}: {len(met)}/{len(bk)} met, {len(full)}/{len(bk)} fully scanned")
        if rows:
            v, name = _best(rows, lambda row: enemy_summary(row[1], g, book)[tab][1])
            if v > len(full):
                print(f"    (your best save for this tab is {name}: {v}/{len(bk)} scanned)")
        if tab == "extra" and not extra:
            print("    (use --extra to list)"); continue
        for b in bk:
            if b["id"] not in r:
                if tab == "main":
                    print(f"    never met:     #{b['idx']:<4d} {b['name']:22s} {b['area']}")
            elif not fully_scanned(r[b["id"]]):
                print(f"    not scanned:   #{b['idx']:<4d} {b['name']:22s} {b['area']}")

def bond_points(g: Game, d):
    return list(struct.unpack_from(f"<{len(g.bond_names)}I", d, g.bond_base))

def section_bond_points(g, d):
    print(f"  {'':16s} {'Lv':>2s} {'pts':>5s} {'to next':>8s}")
    for name, pts in zip(g.bond_names, bond_points(g, d)):
        lv = min(g.bond_max, pts // g.bond_step)
        nxt = "     max" if lv == g.bond_max else f"{(lv + 1) * g.bond_step - pts:8d}"
        print(f"  {name:16s} {lv:2d} {pts:5d} {nxt}")
    print(f"  Lv = notebook stars ({g.bond_step} pts each, max {g.bond_max}); "
          "points past the max still count up.")

def section_bonding(g, d):
    head = f"  {'':16s} {'Lv':>2s} {'EXP':>5s}"
    if g.levels:
        head += f" {'to next':>8s}"
    if g.final:
        head += f"   final event ({g.final_label})"
    print(head)
    shown = list(g.slots.items()) + [(i, n) for i, n in g.link_extra.items()
                                     if link_exp(g, d, i) or link_level(g, d, i) > 1]
    for i, name in shown:
        exp = link_exp(g, d, i)
        row = f"  {name + (' *' if i in g.hidden else ''):16s} {link_level(g, d, i):2d} {exp:5d}"
        if g.levels:
            nxt = next((t for t in g.levels if t > exp), None)
            row += f" {nxt - exp:8d}" if nxt else "      max"
        if i in g.final:
            need = g.final[i]
            row += f"   EXP ok ({need})" if exp >= need else f"   short {need - exp} ({need})"
        print(row)
    note = (" * hidden in game." if g.hidden else "") + (f" {g.final_note}" if g.final_note else "")
    if note.strip():
        print(" " + note)

def timeline(g, rows, chests, book):
    print(f"{'file':15s} {'modified':16s} {'chapter':16s} {'clr':>3s} {'chests':>8s} {'enemies':>8s}  where")
    for p, d, loc in rows:
        s = chest_summary(g, d, chests); e = enemy_summary(d, g, book)["main"]
        c = clears(g, d)
        print(f"{os.path.basename(p):15s} {time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(p)))} "
              f"{chapter(g, d)[1][:16]:16s} {'' if c is None else c:>3} {s['reg'][0]:4d}/{s['reg'][1]:<3d} "
              f"{e[1]:4d}/{e[2]:<3d}  {loc}")

# ---------------------------------------------------------------- CLI
def build_parser(desc):
    B = argparse.BooleanOptionalAction
    ap = argparse.ArgumentParser(
        description=desc,
        epilog="Section flags combine (e.g. -bec). With none given, every section is shown; "
               "with some given, only those are. --no-<section> hides one.")
    ap.add_argument("save", nargs="?", help="save file (default: newest)")
    ap.add_argument("-c", "--chests", action=B, help="chest completion")
    ap.add_argument("-e", "--enemies", action=B, help="enemy notebook / scans")
    ap.add_argument("-b", "--bonding", action=B, help="link levels + EXP")
    ap.add_argument("--extra", action="store_true", help="list EXTRA-tab enemies too")
    ap.add_argument("--all", action="store_true", help="one summary line per save")
    ap.add_argument("--calibrate", action="store_true", help="rebuild story checkpoints")
    ap.add_argument("-v", "--verbose", action="store_true", help="list every unopened chest")
    ap.add_argument("--saves", help="save dir")
    ap.add_argument("--log-level", default="info", choices=["debug", "info", "warning", "error"],
                    help="diagnostic lines before the report (default: info)")
    ap.add_argument("-q", "--quiet", action="store_const", dest="log_level", const="warning",
                    help="only warnings, no diagnostic lines")
    ap.add_argument("--debug", action="store_const", dest="log_level", const="debug",
                    help="same as --log-level debug")
    return ap

SECTIONS = ("chests", "enemies", "bonding")

def pick_sections(a, g: Optional[Game] = None):
    """Sections asked for explicitly (-c/-e/-b) win; otherwise all except --no-* ones.
    A game without bonding data never shows that section."""
    no_bonding = g is not None and g.link_base is None and g.bond_base is None
    if no_bonding and a.bonding is True:
        log.warning("%s has no bonding section; ignoring -b", g.title)
    on = [s for s in SECTIONS if getattr(a, s) is True]
    for s in SECTIONS:
        setattr(a, s, s in on if on else getattr(a, s) is not False)
    if no_bonding:
        a.bonding = False
    return a

def run(g: Game, argv=None, args=None):
    a = args or build_parser(f"{g.title} (PC) save checker").parse_args(argv)
    setup_logging(a.log_level)
    a = pick_sections(a, g)
    log.debug("%s, python %s, args %s", g.title, sys.version.split()[0], vars(a))
    save_dir = a.saves or find_save_dir(g)
    saves = list_saves(g, save_dir) if save_dir else []
    path = a.save or (saves[-1] if saves else None)
    if not path:
        sys.exit(f"No {g.title} saves found; pass --saves.")
    data = game_tables(g)
    chests = data["chests"]
    chest_flags = {c["flag"] for c in chests}
    if a.calibrate:
        calibrate(g, saves, chest_flags); return
    t = time.perf_counter()
    rows = [(p,) + read_save(g, p) for p in saves]
    log.debug("read %d saves in %.0fms", len(rows), (time.perf_counter() - t) * 1000)
    if a.all:
        timeline(g, rows, chests, data["notebook"]); return

    log.info("reporting on %s%s", os.path.basename(path), "" if a.save else " (newest)")
    d, loc = read_save(g, path)
    print(f"{g.title}\nSave: {path}\nModified: "
          f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(path)))}"
          f"   Location: {loc}   Chapter: {chapter(g, d)[1]}")
    for n in g.notes:
        print(f"  note: {n}")
    if a.chests:
        _section("Chests")
        section_chests(g, d, chests, a.verbose, rows)
    if a.enemies:
        _section("Enemy notebook")
        section_enemies(g, d, data["notebook"], a.extra, rows)
    if a.bonding:
        if g.bond_base is not None:
            _section("Bonding (Rean)")
            section_bond_points(g, d)
        if g.link_base is not None:
            _section(g.link_title)
            section_bonding(g, d)
