"""Compile the editable Observed grids to TrueType and WOFF2."""

import argparse
import math
import tomllib

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

from holes import Shape, holes_of, variants
from observed import CHARS, CONFIG, FONT, GRID, ROOT, glyph_name, read_glyph, read_kerning, reference

GRID_VARIANTS = CONFIG["holes"]["variants"]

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


def build(complete, with_variants=True):
    source = reference()
    os2 = source["OS/2"]
    hhea = source["hhea"]
    pitch = os2.sCapHeight / GRID["cap_rows"]
    dot = circle(pitch * GRID["radius"])
    cmap = {ord(c): glyph_name(c) for c in sorted(CHARS)}
    glyphs = {".notdef": TTGlyphPen(None).glyph()}
    advances = {".notdef": round(GRID["space_columns"] * pitch)}
    problems, extra, extra_advances = [], {}, {}
    for code, name in cmap.items():
        glyph = read_glyph(chr(code))
        problems += [f"{name} ({chr(code)}): {p}" for p in Shape(glyph.rows).violations(holes_of(glyph.rows))]
        glyphs[name] = outline(glyph.rows, pitch, dot, complete, glyph.lsb)
        advances[name] = round((glyph.lsb + len(glyph.rows[0]) + glyph.rsb) * pitch)
        # Complete draws every dot, so its variants would repeat the base.
        if with_variants and not complete:
            for n, rows in enumerate(variants(chr(code), glyph.rows), 1):
                extra[f"{name}.v{n}"] = outline(rows, pitch, dot, complete, glyph.lsb)
                extra_advances[f"{name}.v{n}"] = advances[name]
    if problems:
        raise ValueError("missing dots break the rules in scripts/holes.py:\n" + "\n".join(problems))
    glyphs.update(sorted(extra.items()))
    advances.update(extra_advances)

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
    addOpenTypeFeaturesFromString(builder.font, alternates(list(glyphs)) + kerning(pitch, list(glyphs)))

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
    parser.add_argument("--no-variants", action="store_true", help="leave out the generated variants and calt")
    args = parser.parse_args()
    build(args.complete, not args.no_variants)
