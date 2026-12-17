"""Turn the text grids into UFO sources for fontmake.

The grids, side bearings, kerning and generated variants in sources/ are the true sources. This step writes them
into a UFO with quadratic outlines and feature code, so fontmake compiles the binaries without moving a point.
The UFOs are generated, not committed.
"""

import argparse
import math
import os
import time
import tomllib
from pathlib import Path

import ufoLib2

from holes import Shape, holes_of, variants
from observed import CHARS, CONFIG, FONT, GRID, ROOT, glyph_name, read_glyph, read_kerning, reference

GRID_VARIANTS = CONFIG["holes"]["variants"]

EPOCH = 1797465600  # 2026-12-17 00:00 UTC, used when SOURCE_DATE_EPOCH is not set


def epoch():
    return int(os.environ.get("SOURCE_DATE_EPOCH") or EPOCH)


def circle(radius):
    # Eight clockwise quadratic arcs, with controls at the intersections of endpoint tangents.
    step = math.pi / 8
    offsets = []
    for i in range(16):
        r = radius / math.cos(step) if i % 2 else radius
        offsets.append((round(r * math.cos(i * step)), round(-r * math.sin(i * step))))
    return offsets


def draw(glyph, rows, pitch, dot, complete, shift=0):
    """Add one closed quadratic contour per dot, in TrueType (clockwise) direction."""
    pen = glyph.getPointPen()
    for y, row in enumerate(rows):
        cy = (GRID["baseline_row"] - y - 0.5) * pitch
        for x, cell in enumerate(row):
            if cell == "." or (cell == "x" and not complete):
                continue
            cx = (shift + x + 0.5) * pitch
            points = [(cx + dx, cy + dy) for dx, dy in dot]
            pen.beginPath()
            # Even points are on the curve and odd points are controls; the last control closes the contour.
            for i, point in enumerate(points):
                pen.addPoint(point, segmentType=None if i % 2 else "qcurve")
            pen.endPath()


def kerning(pitch, order):
    """Feature code for the class kerning in sources/kerning.tsv, with each value in whole cells."""
    classes, pairs = read_kerning()
    # A class holds its base glyphs and any generated variants of them, such as uni0054.v1.
    members = {name: [g for c in chars for g in order if g.split(".")[0] == glyph_name(c)]
               for name, chars in classes.items()}
    used = sorted({name for left, right, _ in pairs for name in (left, right)})
    lines = [f"{name} = [{' '.join(members[name])}];" for name in used]
    lines.append("feature kern {")
    lines += [f"    pos {left} {right} {round(cells * pitch)};" for left, right, cells in pairs]
    lines.append("} kern;")
    return "\n".join(lines) + "\n"


def alternates(order):
    """Feature code that cycles the generated variants by context, after the method of Lab DJR.

    Each glyph with variants takes the form after the one before it: a plain glyph (any base form, or any
    glyph without variants) is followed by variant 1, variant 1 by variant 2, and variant 2 by the base. The
    substitution runs left to right, so each step sees the form already chosen for the glyph before it.
    """
    count = GRID_VARIANTS
    bases = [name for name in order if f"{name}.v1" in order]
    if not bases:
        return ""
    plain = [name for name in order if "." not in name.lstrip(".")]
    lines = [f"@calt_plain = [{' '.join(plain)}];", f"@calt_base = [{' '.join(bases)}];"]
    lines += [f"@calt_v{n} = [{' '.join(f'{b}.v{n}' for b in bases)}];" for n in range(1, count + 1)]
    lines.append("lookup calt_cycle {")
    for n in range(count - 1, 0, -1):
        lines.append(f"    sub @calt_v{n} @calt_base' by @calt_v{n + 1};")
    lines.append("    sub @calt_plain @calt_base' by @calt_v1;")
    lines += ["} calt_cycle;", "feature calt {", "    lookup calt_cycle;", "} calt;"]
    return "\n".join(lines) + "\n"


def write_ufo(path, complete=False, with_variants=True):
    """Write the UFO for Regular, or for Complete, and return its path."""
    source = reference()
    os2, hhea, post = source["OS/2"], source["hhea"], source["post"]
    pitch = os2.sCapHeight / GRID["cap_rows"]
    if pitch != int(pitch):
        raise ValueError(f"the dot pitch must be a whole number of units, not {pitch}")
    pitch = int(pitch)
    dot = circle(pitch * GRID["radius"])

    ufo = ufoLib2.Font()
    order = [".notdef"]
    ufo.newGlyph(".notdef").width = GRID["space_columns"] * pitch
    problems, extra = [], []
    for char in sorted(CHARS):
        glyph = read_glyph(char)
        name = glyph_name(char)
        problems += [f"{name} ({char}): {p}" for p in Shape(glyph.rows).violations(holes_of(glyph.rows))]
        target = ufo.newGlyph(name)
        target.unicodes = [ord(char)]
        target.width = (glyph.lsb + len(glyph.rows[0]) + glyph.rsb) * pitch
        draw(target, glyph.rows, pitch, dot, complete, glyph.lsb)
        order.append(name)
        # Complete draws every dot, so its variants would repeat the base.
        if with_variants and not complete:
            for n, rows in enumerate(variants(char, glyph.rows), 1):
                alternate = ufo.newGlyph(f"{name}.v{n}")
                alternate.width = target.width
                draw(alternate, rows, pitch, dot, complete, glyph.lsb)
                extra.append(alternate.name)
    if problems:
        raise ValueError("missing dots break the rules in scripts/holes.py:\n" + "\n".join(problems))
    order += sorted(extra)
    ufo.glyphOrder = order
    ufo.features.text = alternates(order) + kerning(pitch, order)

    family = FONT["family"] + (" Complete" if complete else "")
    style = FONT["style"]
    ps_name = FONT["family"] + ("-Complete" if complete else f"-{style}")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    # MAJOR.MINOR, with the minor part read as three digits: 0.1 is 0.100 and 0.300 is 0.300.
    major, minor = version.split(".")[:2]
    minor = minor.ljust(3, "0")
    license_text = (ROOT / "OFL.txt").read_text(encoding="utf-8").splitlines()
    info = ufo.info
    info.familyName = family
    info.styleName = style
    info.styleMapFamilyName = family
    info.styleMapStyleName = style.lower()
    info.versionMajor = int(major)
    info.versionMinor = int(minor)
    info.copyright = "\n".join(license_text[:2])
    info.unitsPerEm = source["head"].unitsPerEm
    info.capHeight = os2.sCapHeight
    info.xHeight = os2.sxHeight
    info.ascender = os2.sTypoAscender
    info.descender = os2.sTypoDescender
    info.openTypeHeadCreated = time.strftime("%Y/%m/%d %H:%M:%S", time.gmtime(epoch()))
    info.openTypeHheaAscender = hhea.ascent
    info.openTypeHheaDescender = hhea.descent
    info.openTypeHheaLineGap = hhea.lineGap
    info.openTypeNameManufacturer = FONT["vendor"]
    info.openTypeNameLicense = license_text[3]
    info.openTypeNameLicenseURL = license_text[5]
    info.openTypeNameUniqueID = f"{version};TSAI;{ps_name}"
    info.openTypeNameVersion = f"Version {version}"
    info.openTypeOS2VendorID = "TSAI"
    info.openTypeOS2Type = []
    info.openTypeOS2WeightClass = 400
    info.openTypeOS2TypoAscender = os2.sTypoAscender
    info.openTypeOS2TypoDescender = os2.sTypoDescender
    info.openTypeOS2TypoLineGap = os2.sTypoLineGap
    info.openTypeOS2WinAscent = os2.usWinAscent
    info.openTypeOS2WinDescent = os2.usWinDescent
    info.openTypeOS2Selection = [7] if os2.fsSelection & (1 << 7) else []
    info.postscriptFontName = ps_name
    info.postscriptUnderlinePosition = post.underlinePosition
    info.postscriptUnderlineThickness = post.underlineThickness
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ufo.save(path, overwrite=True)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="the .ufo directory to write")
    parser.add_argument("--complete", action="store_true", help="restore x cells for legibility tests")
    parser.add_argument("--no-variants", action="store_true", help="leave out the generated variants and calt")
    args = parser.parse_args()
    print(write_ufo(args.output, args.complete, not args.no_variants))
