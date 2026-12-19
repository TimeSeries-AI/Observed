"""Turn the text grids into UFO sources for fontmake.

The grids, side bearings, kerning and generated variants in sources/ are the true sources. This step writes them
into a UFO with quadratic outlines and feature code, so fontmake compiles the binaries without moving a point.
Each style of the family gets its own UFO from its own grids; see observed.use_style.

Each dot is a component of one glyph, _dot, which holds the single dot contour and is listed in
public.skipExportGlyphs. At build, ufo2ft decomposes every component of a skipped glyph into a contour and drops
_dot itself, so the binaries hold one contour per dot, exactly as if each dot had been drawn in place. The UFO
stays small enough to commit: each style's is committed as sources/Observed-<style>.ufo, and Complete's stays
under build/.
"""

import argparse
import math
import os
import time
import tomllib
import unicodedata
from pathlib import Path

import ufoLib2

import observed

from compose import BASELINE, base_anchor, compose, kind, mark_anchor
from holes import Shape, holes_of, variants
from observed import (CARRIERS, CHARS, CONFIG, COPIES, DOTLESS, FIGURES, FONT, GRID, MARKS_ABOVE, ROOT, SOFT_DOTTED,
                      SPACING, available, composition, glyph_name, read_glyph, read_kerning, reference, tabular_cells)

GRID_VARIANTS = CONFIG["holes"]["variants"]

EPOCH = 1797465600  # 2026-12-17 00:00 UTC, used when SOURCE_DATE_EPOCH is not set

# The licence string and URL that Google Fonts requires in name IDs 13 and 14.
LICENSE = ("This Font Software is licensed under the SIL Open Font License, Version 1.1. "
           "This license is available with a FAQ at: https://openfontlicense.org")
LICENSE_URL = "https://openfontlicense.org"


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


DOT = "_dot"


def dot_glyph(ufo, dot):
    """Add the _dot glyph: one closed quadratic contour, in TrueType (clockwise) direction, centred on the origin."""
    glyph = ufo.newGlyph(DOT)
    pen = glyph.getPointPen()
    pen.beginPath()
    # Even points are on the curve and odd points are controls; the last control closes the contour.
    for i, point in enumerate(dot):
        pen.addPoint(point, segmentType=None if i % 2 else "qcurve")
    pen.endPath()
    ufo.lib["public.skipExportGlyphs"] = [DOT]


def whole(value):
    if value != int(value):
        raise ValueError(f"a dot must sit on whole units, not {value}")
    return int(value)


def draw(glyph, rows, pitch, complete, shift=0):
    """Place one _dot component per dot, at whole-number offsets."""
    pen = glyph.getPointPen()
    for y, row in enumerate(rows):
        cy = (GRID["baseline_row"] - y - 0.5) * pitch
        for x, cell in enumerate(row):
            if cell == "." or (cell == "x" and not complete):
                continue
            cx = (shift + x + 0.5) * pitch
            pen.addComponent(DOT, (1, 0, 0, 1, whole(cx), whole(cy)))


def kerning(pitch, order):
    """Feature code for the class kerning in sources/kerning.tsv, with each value in whole cells."""
    classes, pairs = read_kerning()
    undotted = {v: k for k, v in DOTLESS.items()}
    # A class holds its characters, the letters composed on them (such as é with e), and the generated variants
    # of both, such as uni0054.v1.
    members = {}
    for name, chars in classes.items():
        composed = [c for c in CHARS if (found := composition(c)) and undotted.get(found[0], found[0]) in chars]
        # Tabular figures keep their fixed advance, so they are never kerned.
        members[name] = [g for c in [*chars, *composed] for g in order
                         if g.split(".")[0] == glyph_name(c) and not g.endswith(".tnum")]
    # A font drawn from part of the character set (a study) leaves out the pairs it has no glyphs for.
    pairs = [(left, right, cells) for left, right, cells in pairs if members[left] and members[right]]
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


def tabular(pairs):
    """Feature code that swaps each figure, and each of its variants, for its tabular form."""
    lines = [f"    sub {name} by {tnum};" for name, tnum in pairs]
    if not lines:  # a study font drawn without figures
        return ""
    return "feature tnum {\n" + "\n".join(lines) + "\n} tnum;\n"


def dotless(order):
    """Feature code that drops the dot of i, j and į before a combining mark above, as in i and U+0301."""
    above = [glyph_name(m) for m in MARKS_ABOVE]
    if any(name not in order for name in above):
        return ""
    dotted = " ".join([*(glyph_name(c) for c in DOTLESS), *(glyph_name(c) for c in SOFT_DOTTED)])
    plain = " ".join([*(glyph_name(c) for c in DOTLESS.values()), *(f"{glyph_name(c)}.dotless" for c in SOFT_DOTTED)])
    return ("lookup soft_dotted {\n"
            f"    sub [{dotted}]' [{' '.join(above)}] by [{plain}];\n"
            "} soft_dotted;\nfeature ccmp {\n    lookup soft_dotted;\n} ccmp;\n")


def write_ufo(path, complete=False, with_variants=True, family=None, style=None, weight_class=None):
    """Write the UFO of the current style, or of its Complete, and return its path.

    `family`, `style` and `weight_class` rename a study font drawn from another grid folder (see
    observed.use_glyphs); such a font holds only the characters its grids can draw.
    """
    source = reference()
    os2, post = source["OS/2"], source["post"]
    pitch = os2.sCapHeight / GRID["cap_rows"]
    if pitch != int(pitch):
        raise ValueError(f"the dot pitch must be a whole number of units, not {pitch}")
    pitch = int(pitch)
    dot = circle(pitch * GRID["radius"])

    ufo = ufoLib2.Font()
    dot_glyph(ufo, dot)
    order = [".notdef"]
    problems, extra, marks, bases = [], [], [], []

    def anchor(glyph, name, cell, shift):
        x, y = cell
        glyph.appendAnchor({"name": name, "x": whole((shift + x + 0.5) * pitch),
                            "y": whole((BASELINE - y + 0.5) * pitch)})

    def anchors(glyph, char, rows, shift):
        """Give a letter (or the dotted circle) the anchors that the mark feature attaches marks to."""
        if unicodedata.category(char).startswith("L") or char in CARRIERS:
            for anchor_name in ("top", "bottom", "ogonek"):
                anchor(glyph, anchor_name, base_anchor(char, rows, anchor_name), shift)

    def add(name, rows, width, shift, unicode=None):
        glyph = ufo.newGlyph(name)
        if unicode is not None:
            glyph.unicodes = [unicode]
        glyph.width = width
        draw(glyph, rows, pitch, complete, shift)
        return glyph

    # The .notdef glyph is a plain box the height of a capital, one cell thick, so a missing character shows as
    # a box that no dot pattern can be mistaken for.
    notdef = ufo.newGlyph(".notdef")
    notdef.width = 8 * pitch
    pen = notdef.getPen()
    cap = GRID["cap_rows"] * pitch
    for (x0, y0, x1, y1), clockwise in (((pitch // 2, 0, 7 * pitch - pitch // 2, cap), True),
                                        ((pitch // 2 + pitch, pitch, 6 * pitch - pitch // 2, cap - pitch), False)):
        corners = [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]
        for i, point in enumerate(corners if clockwise else corners[::-1]):
            (pen.lineTo if i else pen.moveTo)(point)
        pen.closePath()

    for char in sorted(c for c in CHARS if available(c)):
        name = glyph_name(char)
        order.append(name)
        if char in COPIES:
            copy = read_glyph(COPIES[char])
            add(name, copy.rows, (copy.lsb + len(copy.rows[0]) + copy.rsb) * pitch, copy.lsb, ord(char))
            continue
        if char in SPACING:
            # A spacing accent is its combining mark with one empty cell on each side.
            mark = read_glyph(SPACING[char])
            add(name, mark.rows, (1 + len(mark.rows[0])) * pitch, 1, ord(char))
            continue
        found = composition(char)
        if found:
            base_char, mark_chars = found
            base = read_glyph(base_char)
            forms = [base.rows]
            if with_variants and not complete:
                forms += variants(base_char, base.rows)
            width = (base.lsb + len(base.rows[0]) + base.rsb) * pitch
            for n, rows in enumerate(forms):
                composed, pad = compose(base_char, rows, mark_chars)
                form = f"{name}.v{n}" if n else name
                anchors(add(form, composed, width, base.lsb - pad, None if n else ord(char)),
                        base_char, composed, base.lsb - pad)
                bases.append(form)
                if n:
                    extra.append(form)
            if char in SOFT_DOTTED:
                # The soft-dotted letter (such as i with ogonek) loses its dot under a mark above, as i and j do.
                plain_base = DOTLESS[base_char]
                composed, pad = compose(plain_base, read_glyph(plain_base).rows, mark_chars)
                form = f"{name}.dotless"
                anchors(add(form, composed, width, base.lsb - pad), plain_base, composed, base.lsb - pad)
                bases.append(form)
                extra.append(form)
            continue
        glyph = read_glyph(char)
        problems += [f"{name} ({char}): {p}" for p in Shape(glyph.rows).violations(holes_of(glyph.rows))]
        if unicodedata.category(char) == "Mn":
            # A combining mark has no advance, and its anchor sits half a cell left of the origin, so the mark
            # feature always moves it onto the letter before it.
            shift = -(mark_anchor(char, glyph.rows)[0] + 1)
            target = add(name, glyph.rows, 0, shift, ord(char))
            anchor(target, "_" + kind(char), mark_anchor(char, glyph.rows), shift)
            marks.append(name)
            continue
        target = add(name, glyph.rows, (glyph.lsb + len(glyph.rows[0]) + glyph.rsb) * pitch, glyph.lsb, ord(char))
        anchors(target, char, glyph.rows, glyph.lsb)
        bases.append(name)
        # Complete draws every dot, so its variants would repeat the base. A variant takes its base's anchors.
        if with_variants and not complete:
            for n, rows in enumerate(variants(char, glyph.rows), 1):
                alternate = add(f"{name}.v{n}", rows, target.width, glyph.lsb)
                anchors(alternate, char, rows, glyph.lsb)
                bases.append(alternate.name)
                extra.append(alternate.name)
    # The default figures are proportional, each with its own advance. The tabular figures (tnum) share the advance
    # of the widest figure in the family, in whole cells, with each figure's dots centred in it (rounded to the left),
    # so that a variant, and every style, keeps the tabular width too.
    digits = {char: read_glyph(char) for char in FIGURES if available(char)}
    columns = tabular_cells()
    pairs = []
    for char, glyph in digits.items():
        name = glyph_name(char)
        shift = (columns + 1 - len(glyph.rows[0])) // 2
        forms = [glyph.rows]
        if with_variants and not complete:
            forms += variants(char, glyph.rows)
        for n, rows in enumerate(forms):
            form = f"{name}.v{n}" if n else name
            add(f"{form}.tnum", rows, columns * pitch, shift)
            extra.append(f"{form}.tnum")
            bases.append(f"{form}.tnum")
            pairs.append((form, f"{form}.tnum"))
    if problems:
        raise ValueError("missing dots break the rules in scripts/holes.py:\n" + "\n".join(problems))
    order += sorted(extra)
    ufo.glyphOrder = order
    ufo.features.text = dotless(order) + alternates(order) + tabular(pairs) + kerning(pitch, order)
    categories = {name: "base" for name in bases}
    categories.update({name: "mark" for name in marks})
    ufo.lib["public.openTypeCategories"] = categories
    # Glyph names stay as generated (uniXXXX), except that Google Fonts asks for the space to be named "space".
    ufo.lib["public.postscriptNames"] = {name: "space" if name == "uni0020" else name for name in order}
    ufo.lib["public.openTypeMeta"] = {"dlng": ["Latn"], "slng": ["Latn"]}

    base_family = family or FONT["family"]
    family = base_family + (" Complete" if complete else "")
    style = style or observed.style()["name"]
    weight_class = weight_class or observed.style()["weight_class"]
    ps_name = base_family.replace(" ", "") + ("Complete" if complete else "") + f"-{style}"
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    # MAJOR.MINOR, with the minor part read as three digits: 0.1 is 0.100 and 0.300 is 0.300.
    major, minor = version.split(".")[:2]
    minor = minor.ljust(3, "0")
    version = f"{major}.{minor}"
    # The font's vertical extent is the grid's: the top of row 1 and the bottom of the last row. Accents sit in
    # rows 1-6 and descenders reach the last row, so both are covered. Caps sit centred in the line: the space
    # above the cap height equals the space below the baseline.
    ascender = GRID["baseline_row"] * pitch
    descender = -(GRID["rows"] - GRID["baseline_row"]) * pitch
    license_text = (ROOT / "OFL.txt").read_text(encoding="utf-8").splitlines()
    info = ufo.info
    info.familyName = family
    info.styleName = style
    # Only Regular and Bold link in the style map; another weight, such as SemiBold, is the Regular of its own
    # style-map family.
    linked = style in ("Regular", "Bold")
    info.styleMapFamilyName = family if linked else f"{family} {style}"
    info.styleMapStyleName = style.lower() if linked else "regular"
    info.versionMajor = int(major)
    info.versionMinor = int(minor)
    # Name ID 0 is one line, so the two copyright lines of OFL.txt are joined.
    info.copyright = ". ".join(license_text[:2])
    info.unitsPerEm = source["head"].unitsPerEm
    info.capHeight = os2.sCapHeight
    info.xHeight = os2.sxHeight
    info.ascender = ascender
    info.descender = descender
    info.openTypeHeadCreated = time.strftime("%Y/%m/%d %H:%M:%S", time.gmtime(epoch()))
    info.openTypeHheaAscender = ascender
    info.openTypeHheaDescender = descender
    info.openTypeHheaLineGap = 0
    info.openTypeNameManufacturer = FONT["vendor"]
    info.openTypeNameDesigner = FONT["designer"]
    info.openTypeNameManufacturerURL = FONT["url"]
    info.openTypeNameDesignerURL = FONT["url"]
    info.openTypeNameLicense = LICENSE
    info.openTypeNameLicenseURL = LICENSE_URL
    info.openTypeNameUniqueID = f"{version};TSAI;{ps_name}"
    info.openTypeNameVersion = f"Version {version}"
    info.openTypeOS2VendorID = "TSAI"
    info.openTypeOS2Type = []
    info.openTypeOS2WeightClass = weight_class
    info.openTypeOS2TypoAscender = ascender
    info.openTypeOS2TypoDescender = descender
    info.openTypeOS2TypoLineGap = 0
    info.openTypeOS2WinAscent = ascender
    info.openTypeOS2WinDescent = -descender
    info.openTypeOS2Selection = [7, 8]  # USE_TYPO_METRICS, WWS (the naming is weight-width-slope)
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
    parser.add_argument("--style", choices=observed.STYLES, default=observed.STYLE, help="the style to convert")
    args = parser.parse_args()
    observed.use_style(args.style)
    print(write_ufo(args.output, args.complete, not args.no_variants))
