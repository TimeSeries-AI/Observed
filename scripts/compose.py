"""Compose accented letters from a base grid and mark grids, on whole cells.

Each mark is placed by an anchor rule, so the precomposed letters (such as é) and a base followed by a combining
mark (e and U+0301, positioned by the GPOS mark feature) put the mark on the same cells:

- A mark above sits `mark_gap` clear rows above the base: above the cap height for capitals, above the round
  lowercase height (row 10) for lowercase, and above the letter itself where it is taller, as for l. It is centred
  on the columns of the base's top four rows.
- A cedilla or comma below is drawn in place under the baseline and centred on the base's bottom three rows
  above the descender.
- An ogonek hangs from the rightmost dot of the base's last row above the descender: the rightmost dot of its own
  top row sits under it, just below the baseline.

Centres round to the left, so every offset is a whole number of cells.
"""

from observed import GRID, MARKS_ABOVE, MARKS_BELOW, OGONEK, read_glyph

BASELINE = GRID["baseline_row"] - 1                 # Index of the last row on the baseline
CAP_TOP = GRID["baseline_row"] - GRID["cap_rows"]   # Index of the top cap row
X_TOP = GRID["baseline_row"] - GRID["x_rows"]       # Index of the top of the round lowercase


def occupied(rows):
    return {(x, y): c for y, row in enumerate(rows) for x, c in enumerate(row) if c != "."}


def centre(columns):
    return (min(columns) + max(columns)) // 2


def kind(mark):
    return "top" if mark in MARKS_ABOVE else "bottom" if mark in MARKS_BELOW else "ogonek" if mark in OGONEK else None


def base_anchor(char, rows, name):
    """The cell, as (column, row index), that a mark's own anchor cell lands on."""
    cells = occupied(rows)
    if name == "top":
        top = min(y for _, y in cells)
        zone = CAP_TOP if char.isupper() else X_TOP
        return centre([x for x, y in cells if y < top + 4]), min(top, zone) - 1 - GRID["mark_gap"]
    last = max(y for _, y in cells if y <= BASELINE)
    if name == "bottom":
        return centre([x for x, y in cells if last - 3 < y <= last]), BASELINE
    return max(x for x, y in cells if y == last), BASELINE


def mark_anchor(mark, rows):
    cells = occupied(rows)
    name = kind(mark)
    if name == "top":
        bottom = max(y for _, y in cells)
        return centre([x for x, _ in cells]), bottom
    if name == "bottom":
        return centre([x for x, _ in cells]), BASELINE
    top = min(y for _, y in cells)
    return max(x for x, y in cells if y == top), BASELINE


def compose(char, rows, marks):
    """Return (rows, pad): the base rows with each mark added, and the columns added on the left."""
    cells = occupied(rows)
    for mark in marks:
        mark_rows = read_glyph(mark).rows
        bx, by = base_anchor(char, rows, kind(mark))
        mx, my = mark_anchor(mark, mark_rows)
        for (x, y), _ in occupied(mark_rows).items():
            cells[(x + bx - mx, y + by - my)] = "#"
    if any(not 0 <= y < GRID["rows"] for _, y in cells):
        raise ValueError(f"{char!r}: a mark leaves the grid")
    pad = max(0, -min(x for x, _ in cells))
    width = max(len(rows[0]), max(x for x, _ in cells) + 2) + pad
    out = [[cells.get((x - pad, y), ".") for x in range(width)] for y in range(GRID["rows"])]
    return ["".join(row) for row in out], pad
