"""Compile the editable Observed grids to TrueType and WOFF2."""

import argparse
import math
import tomllib

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

from holes import Shape, holes_of
from observed import CHARS, FONT, GRID, ROOT, glyph_name, read_glyph, read_kerning, reference

TIMESTAMP = 3880310400  # 2026-12-17 00:00 UTC in the OpenType epoch


def circle(radius):
    # Eight clockwise quadratic arcs, with controls at the intersections of endpoint tangents.
    step = math.pi / 8
    offsets = []
    for i in range(16):
        r = radius / math.cos(step) if i % 2 else radius
        offsets.append((round(r * math.cos(i * step)), round(-r * math.sin(i * step))))
    return offsets


def outline(rows, pitch, dot, complete, shift=0):
    pen = TTGlyphPen(None)
    for y, row in enumerate(rows):
        cy = (GRID["baseline_row"] - y - 0.5) * pitch
        for x, cell in enumerate(row):
            if cell == "." or (cell == "x" and not complete):
                continue
            cx = (shift + x + 0.5) * pitch
            points = [(cx + dx, cy + dy) for dx, dy in dot]
            pen.moveTo(points[0])
            for i in range(1, len(points), 2):
                pen.qCurveTo(points[i], points[(i + 1) % len(points)])
            pen.closePath()
    return pen.glyph()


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


def build(complete):
    source = reference()
    os2 = source["OS/2"]
    hhea = source["hhea"]
    pitch = os2.sCapHeight / GRID["cap_rows"]
    dot = circle(pitch * GRID["radius"])
    cmap = {ord(c): glyph_name(c) for c in sorted(CHARS)}
    glyphs = {".notdef": TTGlyphPen(None).glyph()}
    advances = {".notdef": round(GRID["space_columns"] * pitch)}
    problems = []
    for code, name in cmap.items():
        glyph = read_glyph(chr(code))
        problems += [f"{name} ({chr(code)}): {p}" for p in Shape(glyph.rows).violations(holes_of(glyph.rows))]
        glyphs[name] = outline(glyph.rows, pitch, dot, complete, glyph.lsb)
        advances[name] = round((glyph.lsb + len(glyph.rows[0]) + glyph.rsb) * pitch)
    if problems:
        raise ValueError("missing dots break the rules in scripts/holes.py:\n" + "\n".join(problems))

    builder = FontBuilder(source["head"].unitsPerEm)
    builder.updateHead(created=TIMESTAMP, modified=TIMESTAMP, fontRevision=0.1)
    builder.setupGlyphOrder(list(glyphs))
    builder.setupCharacterMap(cmap)
    builder.setupGlyf(glyphs)
    builder.setupHorizontalMetrics({name: (width, glyphs[name].xMin) for name, width in advances.items()})
    builder.setupHorizontalHeader(ascent=hhea.ascent, descent=hhea.descent, lineGap=hhea.lineGap)
    builder.setupOS2(
        sTypoAscender=os2.sTypoAscender, sTypoDescender=os2.sTypoDescender, sTypoLineGap=os2.sTypoLineGap,
        usWinAscent=os2.usWinAscent, usWinDescent=os2.usWinDescent,
        sCapHeight=os2.sCapHeight, sxHeight=os2.sxHeight,
        fsSelection=os2.fsSelection, version=os2.version, achVendID="TSAI", fsType=0,
    )
    builder.setupPost(underlinePosition=source["post"].underlinePosition,
                      underlineThickness=source["post"].underlineThickness)
    addOpenTypeFeaturesFromString(builder.font, kerning(pitch, list(glyphs)))

    family = FONT["family"] + (" Complete" if complete else "")
    style = FONT["style"]
    name = FONT["family"] + ("-Complete" if complete else f"-{style}")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    license_text = (ROOT / "OFL.txt").read_text(encoding="utf-8").splitlines()
    builder.setupNameTable({
        "copyright": "\n".join(license_text[:2]),
        "familyName": family,
        "styleName": style,
        "uniqueFontIdentifier": f"{version};TSAI;{name}",
        "fullName": f"{family} {style}",
        "version": f"Version {version}",
        "psName": name,
        "manufacturer": FONT["vendor"],
        "licenseDescription": license_text[3],
        "licenseInfoURL": license_text[5],
    })
    output = ROOT / "build"
    output.mkdir(exist_ok=True)
    for extension in ("ttf", "woff2"):
        path = output / f"{name}.{extension}"
        builder.font.flavor = None if extension == "ttf" else "woff2"
        builder.save(path)
        print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--complete", action="store_true", help="restore x cells for legibility tests")
    build(parser.parse_args().complete)
