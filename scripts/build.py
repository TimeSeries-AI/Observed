"""Build Observed: write the grids to a UFO, then compile it with fontmake to TrueType and WOFF2.

The text grids in sources/ stay the true sources. The UFO under build/ufo/ is generated on every run and is
not committed. Builds are byte-reproducible: SOURCE_DATE_EPOCH sets the timestamps, with a fixed default.
"""

import argparse
import os
import subprocess
import sys

from fontTools.otlLib.builder import buildStatTable
from fontTools.ttLib import TTFont

from observed import FONT, ROOT
from ufo import EPOCH, write_ufo


def build(complete=False, with_variants=True):
    os.environ["SOURCE_DATE_EPOCH"] = os.environ.get("SOURCE_DATE_EPOCH") or str(EPOCH)
    name = FONT["family"] + ("-Complete" if complete else f"-{FONT['style']}")
    output = ROOT / "build"
    ufo = write_ufo(output / "ufo" / f"{name}.ufo", complete, with_variants)
    ttf = output / f"{name}.ttf"
    # Overlaps and contour direction are kept as drawn: each dot is its own clockwise quadratic contour.
    subprocess.run(
        [sys.executable, "-m", "fontmake", "-u", str(ufo), "-o", "ttf", "--output-path", str(ttf),
         "--keep-overlaps", "--keep-direction"],
        check=True, capture_output=True, text=True,
    )
    with TTFont(ttf) as font:
        # A STAT table places the single static style on the weight and italic axes, as Google Fonts expects.
        buildStatTable(font, [
            {"tag": "wght", "name": "Weight", "values": [{"value": 400, "name": "Regular", "flags": 0x2}]},
            {"tag": "ital", "name": "Italic", "values": [{"value": 0, "name": "Roman", "flags": 0x2}]},
        ], elidedFallbackName=2)
        font.save(ttf)
    print(ttf)
    with TTFont(ttf) as font:
        font.flavor = "woff2"
        font.save(output / f"{name}.woff2")
    print(output / f"{name}.woff2")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--complete", action="store_true", help="restore x cells for legibility tests")
    parser.add_argument("--no-variants", action="store_true", help="leave out the generated variants and calt")
    args = parser.parse_args()
    try:
        build(args.complete, not args.no_variants)
    except subprocess.CalledProcessError as error:
        sys.exit(error.stderr)
