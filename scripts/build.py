"""Build Observed: write the grids to a UFO, then compile it with fontmake to TrueType and WOFF2.

The text grids in sources/glyphs/<style>/ stay the true sources. Every run converts them to a UFO first. Each
style's UFO is sources/Observed-<style>.ufo, which is committed, as Google Fonts asks, and a test checks that it
equals a fresh conversion. The UFOs of Complete and of a style without variants are development aids under
build/ufo/, never committed. Builds are byte-reproducible: SOURCE_DATE_EPOCH sets the timestamps, with a fixed
default.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from fontTools.otlLib.builder import buildStatTable
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables import ttProgram

import observed
from observed import FONT, ROOT, STYLES
from ufo import EPOCH, write_ufo


def stat_values(style, weight_class, family_font):
    """The wght axis values of a font's STAT table.

    A font of the family lists every style of the family, so each font describes the whole family; Regular is
    elidable and linked to Bold. A study font lists only its own style.
    """
    if not family_font:
        return [{"value": weight_class, "name": style, "flags": 0x2 if style == "Regular" else 0}]
    classes = {s["name"]: s["weight_class"] for s in STYLES.values()}
    values = []
    for name, value in classes.items():
        entry = {"value": value, "name": name}
        if name == "Regular":
            entry["flags"] = 0x2
            if "Bold" in classes:
                entry["linkedValue"] = classes["Bold"]
        values.append(entry)
    return values


def build(complete=False, with_variants=True, family=None, style=None, weight_class=None, output=None):
    """Build the current style, or its Complete, into build/. A study passes its own names and output folder."""
    os.environ["SOURCE_DATE_EPOCH"] = os.environ.get("SOURCE_DATE_EPOCH") or str(EPOCH)
    family_font = family is None and style is None
    style = style or observed.style()["name"]
    weight_class = weight_class or observed.style()["weight_class"]
    name = (family or FONT["family"]).replace(" ", "") + ("Complete" if complete else "") + f"-{style}"
    if output:
        output = Path(output)
        ufo = output / "ufo" / f"{name}.ufo"
    else:
        output = ROOT / "build"
        if complete or not with_variants:
            ufo = output / "ufo" / f"{name}.ufo"
        else:
            ufo = ROOT / "sources" / f"{name}.ufo"
    ufo = write_ufo(ufo, complete, with_variants, family, style, weight_class)
    ttf = output / f"{name}.ttf"
    # Overlaps and contour direction are kept as drawn: each dot is its own clockwise quadratic contour.
    subprocess.run(
        [sys.executable, "-m", "fontmake", "-u", str(ufo), "-o", "ttf", "--output-path", str(ttf),
         "--keep-overlaps", "--keep-direction"],
        check=True, capture_output=True, text=True,
    )
    with TTFont(ttf) as font:
        # A STAT table places the static style on the weight and italic axes, as Google Fonts expects.
        buildStatTable(font, [
            {"tag": "wght", "name": "Weight", "values": stat_values(style, weight_class, family_font)},
            {"tag": "ital", "name": "Italic", "values": [{"value": 0, "name": "Roman", "flags": 0x2}]},
        ], elidedFallbackName=2)
        # The font ships unhinted: hinting moved the dots off their even grid under FreeType and changed nothing
        # under Core Text or HarfBuzz. A gasp table asks for smoothing at every size, and the prep program turns on
        # dropout control so that a dot smaller than a pixel still shows, as gftools fix-nonhinting does.
        font["gasp"] = newTable("gasp")
        font["gasp"].gaspRange = {0xFFFF: 0x000F}
        font["prep"] = newTable("prep")
        font["prep"].program = ttProgram.Program()
        font["prep"].program.fromAssembly(["PUSHW[]", "511", "SCANCTRL[]", "PUSHB[]", "4", "SCANTYPE[]"])
        font.save(ttf)
    print(ttf)
    with TTFont(ttf) as font:
        font.flavor = "woff2"
        font.save(output / f"{name}.woff2")
    print(output / f"{name}.woff2")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--style", choices=STYLES, action="append",
                        help="build this style (repeatable; default: every style)")
    parser.add_argument("--complete", action="store_true", help="restore x cells for legibility tests")
    parser.add_argument("--no-variants", action="store_true", help="leave out the generated variants and calt")
    parser.add_argument("--glyphs", help="build a study font from the grids in this folder")
    parser.add_argument("--family", help="family name of a study font")
    parser.add_argument("--name", help="style name of a study font, such as SemiBold")
    parser.add_argument("--weight-class", type=int, help="usWeightClass of a study font")
    parser.add_argument("--output", help="write the study font and its UFO to this folder instead of build/")
    args = parser.parse_args()
    keys = args.style or list(STYLES)
    if args.glyphs:
        keys = keys[:1]  # A study builds one font from its own folder
    try:
        for key in keys:
            observed.use_style(key)
            if args.glyphs:
                observed.use_glyphs(args.glyphs)
            build(args.complete, not args.no_variants, args.family, args.name, args.weight_class, args.output)
    except subprocess.CalledProcessError as error:
        sys.exit(error.stderr)
