"""Rules for missing dots, shared by the base grids and the generated variants.

A hole is an occupied cell (`#` or `x`) drawn as missing. In every glyph:

- a hole sits inside a stroke: at least three of its four orthogonal neighbours are occupied;
- it never sits on a tip (the last cell of a stroke), at a junction (a cell whose runs across and down
  are both longer than four cells), or on a separate mark of fewer than 24 dots, such as a tittle, a
  period, a comma or a quote mark;
- two holes are never adjacent, even diagonally;
- two holes in a row along the same stroke never sit on the same side of it.

Run this script to fill the base grids up to the target level. It repeats the fill until a pass changes nothing
and the rules hold, and fails with the glyph names if a glyph has not settled after a few passes; `--check` only
reports violations.
"""

import argparse
import random

import observed
from observed import CONFIG, glyph_name, grid_chars, read_glyph

HOLES = CONFIG["holes"]
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
AXES = ((1, 0), (0, 1), (1, 1), (1, -1))  # Across, down and the two diagonals
MAX_STROKE = 4  # Widest stroke, in cells; longer runs are lengths, not widths
TIP = 1         # Cells at each end of a stroke that stay whole
RING = 0        # Cells around a junction that stay whole, besides the junction itself
ATTEMPTS = 64   # Seeded orders tried when placing holes


def runs(cells, step):
    """Map each cell to (first cell, length, index) of its run of occupied cells along `step`."""
    out = {}
    for cell in cells:
        if cell in out:
            continue
        first = cell
        while (first[0] - step[0], first[1] - step[1]) in cells:
            first = (first[0] - step[0], first[1] - step[1])
        line, here = [], first
        while here in cells:
            line.append(here)
            here = (here[0] + step[0], here[1] + step[1])
        for i, member in enumerate(line):
            out[member] = (first, len(line), i)
    return out


def components(cells):
    """Connected parts of the shape, with diagonal contact counting as connected."""
    seen, parts = set(), []
    for cell in sorted(cells):
        if cell in seen:
            continue
        part, stack = set(), [cell]
        while stack:
            x, y = stack.pop()
            if (x, y) in part:
                continue
            part.add((x, y))
            stack += [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (x + dx, y + dy) in cells]
        seen |= part
        parts.append(part)
    return parts


class Shape:
    """The occupied cells of one grid, the cells that may hold a hole, and the stroke and side of each.

    A stroke runs along the axis (across, down or diagonal) with the longest run through the cell. Its cross-
    section is the run down a horizontal stroke, or across any other stroke, and is at most MAX_STROKE cells.
    Cross-sections that overlap in neighbouring rows (or columns) form one stroke. A hole's side is the half of
    its cross-section it falls in: low (left or top), mid or high (right or bottom).
    """

    def __init__(self, rows):
        self.rows = rows
        self.cells = {(x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if c != "."}
        lines = [runs(self.cells, step) for step in AXES]
        across, down = lines[0], lines[1]
        small = set().union(*[p for p in components(self.cells) if len(p) < HOLES["min_part"]] or [set()])
        junctions = {c for c in self.cells if across[c][1] > MAX_STROKE and down[c][1] > MAX_STROKE}
        reach = range(-RING, RING + 1)
        near = {(x + dx, y + dy) for x, y in junctions for dx in reach for dy in reach}
        self.eligible, self.section, self.side, self.order = set(), {}, {}, {}
        for cell in sorted(self.cells - small - near):
            x, y = cell
            if sum((x + dx, y + dy) in self.cells for dx, dy in ORTHOGONAL) < HOLES["min_neighbours"]:
                continue
            axis = max(range(4), key=lambda a: (lines[a][cell][1], -a))
            _, length, index = lines[axis][cell]
            if index < TIP or length - 1 - index < TIP:
                continue
            horizontal = axis == 0
            first, width, offset = (down if horizontal else across)[cell]
            if width > MAX_STROKE:
                continue
            self.eligible.add(cell)
            self.section[cell] = (horizontal, first)
            self.order[cell] = x if horizontal else y
            twice = 2 * offset + 1
            self.side[cell] = "low" if twice < width else "high" if twice > width else "mid"
        self.stroke = self._strokes(across, down)

    def _strokes(self, across, down):
        # Join cross-sections of the same kind that overlap in the next row (or column).
        parent = {}

        def find(key):
            while parent.setdefault(key, key) != key:
                parent[key] = parent[parent[key]]
                key = parent[key]
            return key

        sections = {}
        for cell in self.cells:
            for horizontal, line in ((False, across), (True, down)):
                first, width, _ = line[cell]
                if width <= MAX_STROKE:
                    sections.setdefault((horizontal, first), set()).add(cell)
        for (horizontal, first), members in sections.items():
            find((horizontal, first))
            for x, y in members:
                for d in (-1, 1):
                    other = (x + d, y) if horizontal else (x, y + d)
                    if other in self.cells:
                        key = (horizontal, (down if horizontal else across)[other][0])
                        if key in sections:
                            parent[find((horizontal, first))] = find(key)
        return {cell: find(section) for cell, section in self.section.items()}

    def _conflicts(self, cell, holes):
        """Holes that `cell` may not join: too close, in its cross-section, or next along its stroke on its side."""
        x, y = cell
        found = [h for h in holes if max(abs(x - h[0]), abs(y - h[1])) < HOLES["min_distance"]]
        same = [h for h in holes if self.stroke.get(h) == self.stroke[cell]]
        found += [h for h in same if self.section[h] == self.section[cell]]
        before = [h for h in same if self.order[h] < self.order[cell]]
        after = [h for h in same if self.order[h] > self.order[cell]]
        for nearest in (max(before, key=self.order.get, default=None), min(after, key=self.order.get, default=None)):
            if nearest is not None and self.side[nearest] == self.side[cell]:
                found.append(nearest)
        return found

    def compatible(self, cell, holes):
        """Whether `cell` may join `holes` without breaking a rule, seen from `cell` and from every hole it joins.

        The side rule looks at the nearest hole each way along a stroke, and two holes level with each other along
        it tie, so a hole that `cell` does not see as nearest may still see `cell` as its own nearest. Checking both
        ways keeps a filled set free of violations, so one fill settles.
        """
        if cell not in self.eligible or self._conflicts(cell, holes):
            return False
        joined = holes | {cell}
        stroke = self.stroke[cell]
        return not any(cell in self._conflicts(h, joined - {h}) for h in holes if self.stroke.get(h) == stroke)

    def violations(self, holes):
        """Describe every rule that a set of holes breaks."""
        problems = []
        for cell in sorted(holes, key=lambda c: (c[1], c[0])):
            x, y = cell
            if cell not in self.eligible:
                kind = "not a dot" if cell not in self.cells else "on an edge, tip, junction or small mark"
                problems.append(f"row {y + 1}, column {x}: {kind}")
                continue
            for u, v in self._conflicts(cell, holes - {cell}):
                if (v, u) > (y, x):
                    problems.append(f"row {y + 1}, column {x} and row {v + 1}, column {u}: too close or on "
                                    "the same side of one stroke")
        return problems

    def target(self):
        return round(len(self.cells) * HOLES["ratio"]) if self.eligible else 0

    def place(self, seed, keep=(), avoid=(), count=None):
        """Choose holes deterministically: keep `keep`, never use `avoid`, and fill up to `count` or the target.

        Each attempt shuffles the candidates with a seeded generator and adds them greedily. The attempt
        that places the most holes wins; the earliest wins a tie.
        """
        keep, best = set(keep), None
        target = self.target() if count is None else count
        candidates = sorted(self.eligible - keep - set(avoid), key=lambda c: (c[1], c[0]))
        for attempt in range(ATTEMPTS):
            order = candidates[:]
            random.Random(seed * 1000 + attempt).shuffle(order)
            holes = set(keep)
            for cell in order:
                if len(holes) >= target:
                    break
                if self.compatible(cell, holes):
                    holes.add(cell)
            if best is None or len(holes) > len(best):
                best = holes
            if len(best) >= target:
                break
        return best

    def draw(self, holes):
        return ["".join("x" if (x, y) in holes else "#" if c != "." else "."
                        for x, c in enumerate(row)) for y, row in enumerate(self.rows)]


def holes_of(rows):
    return {(x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if c == "x"}


def seed(char, variant=0, retry=0):
    return ord(char) * 7919 + variant * 104729 + retry * 1299709


VARIANT_RETRIES = 8  # Further seeds tried when a variant repeats an earlier hole set


def variants(char, rows):
    """Rows for each generated variant of a base grid, or [] when the glyph has none.

    Variant n draws the same occupied cells with a different set of holes, chosen by the same rules and the
    same count as the base. A glyph gets variants only when every one can be distinct from the base and
    from the others.
    """
    shape, base = Shape(rows), holes_of(rows)
    if not base:
        return []
    found = [base]
    for variant in range(1, HOLES["variants"] + 1):
        for retry in range(VARIANT_RETRIES):
            holes = shape.place(seed(char, variant, retry), count=len(base))
            if len(holes) == len(base) and holes not in found:
                found.append(holes)
                break
        else:
            return []
    return [shape.draw(holes) for holes in found[1:]]


PASSES = 8  # Fill passes before a glyph that never settles is reported


def fill(char, shape, current):
    """One pass: keep the current holes, then fill up to the target.

    Holes that together obey the rules are kept whole. Otherwise conflicts are resolved in reading order, which can
    drop a hole that only conflicts with the holes before it, so a set that already obeys the rules is never
    resolved that way.
    """
    if shape.violations(current):
        kept = set()
        for cell in sorted(current & shape.eligible, key=lambda c: (c[1], c[0])):
            if shape.compatible(cell, kept):
                kept.add(cell)
    else:
        kept = set(current)
    return shape.place(seed(char), keep=kept)


def settle(char, rows):
    """Fill until a pass changes nothing and the rules hold. Return the holes, or None if it never settles."""
    shape, current = Shape(rows), holes_of(rows)
    for _ in range(PASSES):
        holes = fill(char, shape, current)
        if holes == current and not shape.violations(holes):
            return holes
        current = holes
    return None


def fill_folder(check):
    """Fill (or with `check`, check) the grids of the current folder. Return (missing, total, problems)."""
    chars = [c for c in grid_chars() if (observed.GLYPHS / f"{glyph_name(c)}.txt").exists()]
    total = missing = 0
    problems = []
    for char in chars:
        glyph = read_glyph(char)
        shape = Shape(glyph.rows)
        current = holes_of(glyph.rows)
        if check:
            problems += [f"{glyph_name(char)} ({char}): {p}" for p in shape.violations(current)]
            holes = current
        else:
            holes = settle(char, glyph.rows)
            if holes is None:
                problems.append(f"{glyph_name(char)} ({char}): the holes did not settle in {PASSES} passes")
                holes = current
            elif holes != current:
                path = observed.GLYPHS / f"{glyph_name(char)}.txt"
                head, _, _ = path.read_text(encoding="utf-8").partition("\n\n")
                path.write_text(head + "\n\n" + "\n".join(shape.draw(holes)) + "\n", encoding="utf-8")
        total += len(shape.cells)
        missing += len(holes)
    return missing, total, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only report grids that break the rules")
    parser.add_argument("--style", choices=observed.STYLES, action="append",
                        help="work on this style's grids (repeatable; default: every style)")
    parser.add_argument("--glyphs", help="work on the grids in this folder instead; characters without a grid "
                        "there are skipped")
    args = parser.parse_args()
    problems = []
    for key in (args.style or list(observed.STYLES))[:1 if args.glyphs else None]:
        observed.use_style(key)
        label = key
        if args.glyphs:
            observed.use_glyphs(args.glyphs)
            label = args.glyphs
        missing, total, found = fill_folder(args.check)
        print(f"{label}: {missing} of {total} dots missing ({100 * missing / total:.2f}%)")
        problems += found
    if problems:
        raise SystemExit("\n".join(problems))


if __name__ == "__main__":
    main()
