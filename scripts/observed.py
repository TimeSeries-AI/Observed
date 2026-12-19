"""Source format and pinned reference shared by drafting and building."""

import hashlib
import tomllib
import unicodedata
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
CONFIG = tomllib.loads((SOURCES / "config.toml").read_text(encoding="utf-8"))
FONT = CONFIG["font"]
GRID = CONFIG["grid"]
# The styles of the family, in the order of config.toml. Each has its own grids in sources/glyphs/<key>/; the
# functions here read the grids of the current style, which use_style() sets (the first style by default).
STYLES = CONFIG["styles"]
STYLE = next(iter(STYLES))
GLYPHS = SOURCES / "glyphs" / STYLE
# Google Fonts Latin Core (the GF_Latin_Core set of the glyphsets package, 319 characters), plus the dotted
# circle. A test checks this list against the package.
CHARS = "".join(map(chr, range(32, 127))) + (
    "\u00a0¡¢£¥§¨©ª«®¯°´¶·¸º»¿ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖ×ØÙÚÛÜÝÞßàáâãäåæçèéêëìíîïðñòóôõö÷øùúûüýþÿ"
    "ĀāĂăĄąĆćĊċČčĎďĐđĒēĖėĘęĚěĞğĠġĢģĦħĪīĮįİıĶķĹĺĻļĽľŁłŃńŅņŇňŐőŒœŔŕŘřŚśŞşŠšŤťŪūŮůŰűŲųŴŵŶŷŸŹźŻżŽž"
    "ȘșȚțȷˆˇ˘˙˚˛˜˝\u0300\u0301\u0302\u0303\u0304\u0306\u0307\u0308\u030a\u030b\u030c\u0326\u0327\u0328"
    "ẀẁẂẃẄẅẞỲỳ–—‘’‚“”„•…‹›€™−"
)
# Beyond Latin Core: the dotted circle, which shows a combining mark on its own.
CARRIERS = "\u25cc"
CHARS += CARRIERS
FIGURES = "0123456789"
SIDES = ("lsb", "rsb")
MAX_SIDE = 2


@dataclass(frozen=True)
class Glyph:
    status: str
    rows: list
    lsb: int = 0  # Extra empty cells before column 0
    rsb: int = 0  # Extra empty cells after the trailing column


def use_style(key):
    """Read and write the grids of style `key`, and sample the reference at its weight. Return its settings."""
    global STYLE, GLYPHS
    STYLE, GLYPHS = key, SOURCES / "glyphs" / key
    return STYLES[key]


def style():
    """The settings of the current style: name, weight, widen, weight_class and optional space_columns."""
    return STYLES[STYLE]


def space_columns():
    """The width of the current style's word space in cells: its own `space_columns`, or the [grid] default."""
    return style().get("space_columns", GRID["space_columns"])


def reference(weight=None):
    """The pinned Schibsted Grotesk reference, instanced at `weight` (the current style's weight by default)."""
    path = SOURCES / "reference" / FONT["source"]
    pin = path.with_name("SchibstedGrotesk.sha256").read_text().strip()
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != pin:
        raise ValueError(f"{path}: SHA-256 mismatch")
    return instantiateVariableFont(TTFont(BytesIO(data)), {"wght": weight or style()["weight"]}, inplace=True)


def use_glyphs(path):
    """Read and write grids in `path` instead of the current style's, for studies outside the shipped fonts."""
    global GLYPHS
    GLYPHS = Path(path).resolve()
    return GLYPHS


def tabular_cells():
    """The advance of the tabular figures in cells: the widest figure of the family, so that a table keeps its columns
    in every style. A study folder outside the family uses its own figures."""
    global GLYPHS
    current = GLYPHS
    folders = [SOURCES / "glyphs" / key for key in STYLES]
    widths = []
    try:
        for folder in folders if current in folders else [current]:
            GLYPHS = folder
            widths += [g.lsb + len(g.rows[0]) + g.rsb for g in map(read_glyph, filter(available, FIGURES))]
    finally:
        GLYPHS = current
    return max(widths, default=0)


def glyph_name(char):
    return f"uni{ord(char):04X}"


def header(char):
    return f"char: {'space' if char == ' ' else char}\nunicode: U+{ord(char):04X}\n"


def read_glyph(char):
    path = GLYPHS / f"{glyph_name(char)}.txt"
    text = path.read_text(encoding="utf-8")
    metadata, _, body = text.partition("\n\n")
    lines = metadata.split("\n")
    prefix, _, status = "\n".join(lines[:3]).partition("status: ")
    if prefix != header(char) or status not in ("draft", "reviewed"):
        raise ValueError(f"{path}: invalid character, Unicode or status header")
    sides = {}
    for line in lines[3:]:
        key, _, value = line.partition(": ")
        if key not in SIDES or key in sides or value not in map(str, range(MAX_SIDE + 1)):
            sides = None
            break
        sides[key] = int(value)
    if sides is None or list(sides) != [k for k in SIDES if k in sides]:
        raise ValueError(f"{path}: expected optional 'lsb: N' then 'rsb: N' with N from 0 to {MAX_SIDE}")
    if char == " " and sides:
        raise ValueError(f"{path}: the word space takes no side bearings")
    rows = body.splitlines()
    if len(rows) != GRID["rows"] or not rows[0] or any(len(r) != len(rows[0]) for r in rows):
        raise ValueError(f"{path}: expected {GRID['rows']} equal, nonempty rows")
    if set("".join(rows)) - set(".#x"):
        raise ValueError(f"{path}: expected only #, . and x")
    if char == " ":
        if set(rows) != {"." * space_columns()}:
            raise ValueError(f"{path}: invalid word space")
    else:
        last = max(len(r.rstrip(".")) for r in rows)
        if not any(r[0] != "." for r in rows) or len(rows[0]) - last != GRID["trailing_columns"]:
            raise ValueError(f"{path}: invalid side bearings")
    return Glyph(status, rows, **sides)


def read_grid(char):
    glyph = read_glyph(char)
    return glyph.status, glyph.rows


MAX_KERN = 8  # Largest kerning value in cells, either way


def read_kerning(path=SOURCES / "kerning.tsv"):
    """Return ({class: characters}, [(left, right, cells)]) from the tab-separated kerning source."""
    classes, pairs, sides = {}, [], {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        where = f"{path}:{number}"
        if len(fields) == 2 and fields[0].startswith("@"):
            name, members = fields
            if name in classes or not name[1:].replace("_", "").isalnum():
                raise ValueError(f"{where}: invalid or repeated class name {name!r}")
            if not members or len(set(members)) != len(members) or set(members) - set(CHARS) or " " in members:
                raise ValueError(f"{where}: class {name} needs distinct characters from the font")
            classes[name] = members
        elif len(fields) == 3:
            left, right, value = fields
            if left not in classes or right not in classes:
                raise ValueError(f"{where}: pairs must name two defined classes")
            try:
                cells = int(value)
            except ValueError:
                cells = 0
            if not cells or abs(cells) > MAX_KERN or value != str(cells):
                raise ValueError(f"{where}: kerning is a nonzero whole number of cells up to {MAX_KERN}")
            if any((l, r) == (left, right) for l, r, _ in pairs):
                raise ValueError(f"{where}: repeated pair {left} {right}")
            for side, name in (("left", left), ("right", right)):
                for char in classes[name]:
                    other = sides.setdefault((side, char), name)
                    if other != name:
                        raise ValueError(f"{where}: {char!r} is in two {side} classes, {other} and {name}")
            pairs.append((left, right, cells))
        else:
            raise ValueError(f"{where}: expected a class or a pair line")
    return classes, pairs


# Composition. A character with a canonical Unicode decomposition (such as é, e and U+0301) is composed in the
# build from its base grid and its mark grids, on whole cells, unless it has a grid of its own that overrides the
# rule. The spacing accents (such as ´) are drawn from their combining marks, and the no-break space copies the
# space. Every other character has its own grid.
MARKS_ABOVE = "\u0300\u0301\u0302\u0303\u0304\u0306\u0307\u0308\u030a\u030b\u030c"
MARKS_BELOW = "\u0326\u0327"  # Comma below and cedilla, centred under the base
OGONEK = "\u0328"              # Hangs from the right end of the base's last row
SPACING = {"¨": "\u0308", "¯": "\u0304", "´": "\u0301", "¸": "\u0327", "ˆ": "\u0302", "ˇ": "\u030c",
           "˘": "\u0306", "˙": "\u0307", "˚": "\u030a", "˛": "\u0328", "˜": "\u0303", "˝": "\u030b"}
COPIES = {"\u00a0": " "}
DOTLESS = {"i": "ı", "j": "ȷ"}  # Soft-dotted bases lose their dot under a mark above
SOFT_DOTTED = "į"               # Composed soft-dotted letters that also get a dotless form for a mark above
COMMA_CEDILLA = "GKLNgklnr"     # Latvian and Livonian cedilla letters take a comma below


def composition(char):
    """Return (base, marks) for a composed character, or None when it is drawn from its own grid."""
    if (GLYPHS / f"{glyph_name(char)}.txt").exists() or char in SPACING or char in COPIES:
        return None
    fields = unicodedata.decomposition(char).split()
    if not fields or fields[0].startswith("<"):
        return None
    base, *marks = (chr(int(f, 16)) for f in fields)
    while (inner := unicodedata.decomposition(base).split()) and not inner[0].startswith("<"):
        base, marks = chr(int(inner[0], 16)), [chr(int(f, 16)) for f in inner[1:]] + marks
    if any(m in MARKS_ABOVE for m in marks):
        base = DOTLESS.get(base, base)
    if base in COMMA_CEDILLA:
        marks = ["\u0326" if m == "\u0327" else m for m in marks]
    return base, marks


def grid_chars():
    """The characters drawn from a grid of their own, marks included."""
    return [c for c in CHARS if composition(c) is None and c not in SPACING and c not in COPIES]


def available(char):
    """Whether the grid folder can draw `char`: from its own grid, or from the grids it is composed or copied from."""
    if char in COPIES:
        return available(COPIES[char])
    found = composition(char)
    needed = [SPACING[char]] if char in SPACING else [found[0], *found[1]] if found else [char]
    return all((GLYPHS / f"{glyph_name(c)}.txt").exists() for c in needed)
