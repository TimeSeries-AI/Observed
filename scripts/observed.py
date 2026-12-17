"""Source format and pinned reference shared by drafting and building."""

import hashlib
import tomllib
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
GLYPHS = SOURCES / "glyphs"
CONFIG = tomllib.loads((SOURCES / "config.toml").read_text(encoding="utf-8"))
FONT = CONFIG["font"]
GRID = CONFIG["grid"]
CHARS = "".join(map(chr, range(32, 127))) + "–—‘’“”…·×"
SIDES = ("lsb", "rsb")
MAX_SIDE = 2


@dataclass(frozen=True)
class Glyph:
    status: str
    rows: list
    lsb: int = 0  # Extra empty cells before column 0
    rsb: int = 0  # Extra empty cells after the trailing column


def reference():
    path = SOURCES / "reference" / FONT["source"]
    pin = path.with_name("SchibstedGrotesk.sha256").read_text().strip()
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != pin:
        raise ValueError(f"{path}: SHA-256 mismatch")
    return instantiateVariableFont(TTFont(BytesIO(data)), {"wght": FONT["weight"]}, inplace=True)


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
        if set(rows) != {"." * GRID["space_columns"]}:
            raise ValueError(f"{path}: invalid word space")
    else:
        last = max(len(r.rstrip(".")) for r in rows)
        if not any(r[0] != "." for r in rows) or len(rows[0]) - last != GRID["trailing_columns"]:
            raise ValueError(f"{path}: invalid side bearings")
    return Glyph(status, rows, **sides)


def read_grid(char):
    glyph = read_glyph(char)
    return glyph.status, glyph.rows
