"""Sample the reference into editable grids. Never replace a reviewed glyph."""

import argparse
import math
import random

from fontTools.pens.pointInsidePen import PointInsidePen

import observed
from observed import CONFIG, GRID, glyph_name, grid_chars, header, reference

MISSING = CONFIG["missing"]
SAMPLES = ((0, 0), (-0.25, -0.25), (0.25, -0.25), (-0.25, 0.25), (0.25, 0.25))
NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def sample(font, char):
    """Return the complete grid before any samples are withheld."""
    if char == " ":
        return ["." * GRID["space_columns"]] * GRID["rows"]
    pitch = font["OS/2"].sCapHeight / GRID["cap_rows"]
    glyphs = font.getGlyphSet()
    name = font.getBestCmap()[ord(char)]
    bounds = font["glyf"][name]
    x_height = math.floor(font["OS/2"].sxHeight / pitch)
    cells = set()
    for y in range(math.floor(bounds.yMin / pitch), math.ceil(bounds.yMax / pitch)):
        if char in "ij" and x_height <= y < x_height + GRID["tittle_gap"]:
            continue
        for x in range(math.floor(bounds.xMin / pitch), math.ceil(bounds.xMax / pitch)):
            hits = 0
            for dx, dy in SAMPLES:
                pen = PointInsidePen(glyphs, ((x + 0.5 + dx) * pitch, (y + 0.5 + dy) * pitch))
                glyphs[name].draw(pen)
                hits += pen.getResult()
            if hits >= 3:
                cells.add((x, GRID["baseline_row"] - 1 - y))
    if not cells or any(not 0 <= row < GRID["rows"] for _, row in cells):
        raise ValueError(f"{char!r} is empty or outside the grid")
    left = min(x for x, _ in cells)
    right = max(x for x, _ in cells) + GRID["trailing_columns"]
    return ["".join("#" if (x, row) in cells else "." for x in range(left, right + 1))
            for row in range(GRID["rows"])]


def mask(rows, char):
    # Keep the prototype's bottom-to-top, left-to-right order before shuffling.
    dots = [(x, y) for y in reversed(range(len(rows))) for x, cell in enumerate(rows[y]) if cell == "#"]
    if len(dots) < MISSING["min_dots"]:
        return rows
    occupied = set(dots)
    eligible = [(x, y) for x, y in dots if sum(
        (x + dx, y + dy) in occupied for dx, dy in NEIGHBOURS
    ) >= MISSING["min_neighbours"]]
    random.Random(ord(char) * 7919 + GRID["cap_rows"]).shuffle(eligible)
    target = min(MISSING["cap"], round(len(dots) * MISSING["ratio"]))
    conflicts = {
        (x, y): {(u, v) for u, v in eligible if max(abs(x - u), abs(y - v)) < MISSING["min_distance"]}
        for x, y in eligible
    }
    holes = set()
    while conflicts and len(holes) < target:
        # Block as few remaining choices as possible. The seeded order breaks ties.
        cell = min(conflicts, key=lambda c: len(conflicts[c] & conflicts.keys()))
        holes.add(cell)
        for blocked in conflicts[cell]:
            conflicts.pop(blocked, None)
    return ["".join("x" if (x, y) in holes else cell for x, cell in enumerate(row))
            for y, row in enumerate(rows)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="also regenerate existing drafts")
    parser.add_argument("--weight", type=float, help="sample the reference at this wght (default: config.toml)")
    parser.add_argument("--out", help="write the grids to this folder instead of sources/glyphs/")
    parser.add_argument("--chars", help="draft only these characters")
    args = parser.parse_args()
    font = reference(args.weight)
    glyphs = observed.use_glyphs(args.out) if args.out else observed.GLYPHS
    glyphs.mkdir(parents=bool(args.out), exist_ok=True)
    written = 0
    chars = grid_chars()
    if args.chars:
        chars = [c for c in chars if c in args.chars]
    for char in chars:
        path = glyphs / f"{glyph_name(char)}.txt"
        draft_header = header(char) + "status: draft\n\n"
        if path.exists() and (not args.force or not path.read_text(encoding="utf-8").startswith(draft_header)):
            continue
        rows = mask(sample(font, char), char)
        path.write_text(draft_header + "\n".join(rows) + "\n", encoding="utf-8")
        written += 1
    print(f"Wrote {written} drafts, kept {len(chars) - written} existing grids.")


if __name__ == "__main__":
    main()
