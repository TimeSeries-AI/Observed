"""Sample the reference into editable grids. Never replace a reviewed glyph."""

import argparse
import math
import random

from fontTools.pens.pointInsidePen import PointInsidePen

import observed
from holes import AXES, components, runs
from observed import CONFIG, GRID, glyph_name, grid_chars, header, reference, space_columns

MISSING = CONFIG["missing"]
SAMPLES = ((0, 0), (-0.25, -0.25), (0.25, -0.25), (-0.25, 0.25), (0.25, 0.25))
NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def sample(font, char):
    """Return the complete grid before any samples are withheld."""
    if char == " ":
        return ["." * space_columns()] * GRID["rows"]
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


def widen(rows):
    """Widen each horizontal stroke that sampled one dot thick to two dots, toward the inside of the shape.

    For lighter weights, where bowl tops and arches can sample one dot thick while the stems are two. A cell
    counts when its longest run is not down and its run down is one cell, leaving out a nub (an end cell with no
    neighbour across, such as the overshoot dot on top of o). The cell above or below it, whichever is nearer
    the middle of its part, is added if it and the cell beyond it are still empty, so no counter closes, not even
    one narrowed from both sides. An added cell with nothing beside it across is dropped, so a short terminal does
    not grow a spur.
    """
    cells = {(x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if c != "."}
    lines = [runs(cells, step) for step in AXES]
    middle = {}
    for part in components(cells):
        mid = (min(y for _, y in part) + max(y for _, y in part)) / 2
        middle.update({cell: mid for cell in part})

    def nub(cell):
        return (cell[0] - 1, cell[1]) not in cells and (cell[0] + 1, cell[1]) not in cells

    added = set()
    for cell in sorted(cells):
        if max(range(4), key=lambda a: (lines[a][cell][1], -a)) == 1:
            continue
        first, length, _ = lines[1][cell]
        column = [(first[0], first[1] + i) for i in range(length)]
        while len(column) > 1 and nub(column[0]):
            column.pop(0)
        while len(column) > 1 and nub(column[-1]):
            column.pop()
        if column != [cell]:
            continue
        x, y = cell
        step = 1 if y < middle[cell] else -1
        if 0 <= y + step < len(rows) and not {(x, y + step), (x, y + 2 * step)} & (cells | added):
            added.add((x, y + step))
    grown = cells | added
    added = {(x, y) for x, y in added if (x - 1, y) in grown or (x + 1, y) in grown}
    return ["".join("#" if (x, y) in added else c for x, c in enumerate(row)) for y, row in enumerate(rows)]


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


def draft_folder(font, glyphs, chars, force, widen_rows):
    """Write drafts of `chars` into `glyphs`, keeping reviewed grids. Return the number written."""
    written = 0
    for char in chars:
        path = glyphs / f"{glyph_name(char)}.txt"
        draft_header = header(char) + "status: draft\n\n"
        if path.exists() and (not force or not path.read_text(encoding="utf-8").startswith(draft_header)):
            continue
        rows = sample(font, char)
        rows = mask(widen(rows) if widen_rows else rows, char)
        path.write_text(draft_header + "\n".join(rows) + "\n", encoding="utf-8")
        written += 1
    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--style", choices=observed.STYLES, action="append",
                        help="draft this style's grids (repeatable; default: every style)")
    parser.add_argument("--force", action="store_true", help="also regenerate existing drafts")
    parser.add_argument("--weight", type=float, help="sample the reference at this wght (default: the style's)")
    parser.add_argument("--out", help="write the grids to this folder instead of the style's")
    parser.add_argument("--chars", help="draft only these characters, even ones that are composed by default")
    parser.add_argument("--widen", action="store_true",
                        help="widen one-dot horizontal strokes to two dots (default: the style's setting)")
    args = parser.parse_args()
    for key in (args.style or list(observed.STYLES))[:1 if args.out else None]:
        settings = observed.use_style(key)
        font = reference(args.weight)
        glyphs = observed.use_glyphs(args.out) if args.out else observed.GLYPHS
        glyphs.mkdir(parents=True, exist_ok=True)
        chars = [c for c in observed.CHARS if c in args.chars] if args.chars else grid_chars()
        written = draft_folder(font, glyphs, chars, args.force, args.widen or settings["widen"])
        print(f"{key}: wrote {written} drafts, kept {len(chars) - written} existing grids.")


if __name__ == "__main__":
    main()
