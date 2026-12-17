# Observed glyph grids

Each UTF-8 file uses its font glyph name, `uniXXXX.txt`, with a four-digit uppercase hexadecimal Unicode value.
For example, `uni0041.txt` holds A and `uni0061.txt` holds a. These filenames also work on case-insensitive disks.

The first three lines identify the glyph. One blank line separates the header from the grid.

```text
char: A
unicode: U+0041
status: draft
```

Use the literal character after `char: `, including for quotes or a backslash. U+0020 uses `char: space`.
The two statuses are `draft` and `reviewed`. To keep an edit, set `status: reviewed` before regenerating drafts.
The draft command creates missing files. With `--force` it also replaces drafts. It always preserves reviewed files.

## Side bearings

Two optional header lines add empty cells beside the glyph, after `status`:

```text
char: H
unicode: U+0048
status: reviewed
lsb: 1
rsb: 1
```

`lsb` adds whole empty columns before column 0 and `rsb` adds them after the trailing empty column. Each takes
0, 1 or 2 and defaults to 0, so omit a side that adds nothing. The grid itself does not change: column 0 is
still the first occupied column. The gap between two glyphs is therefore `rsb` of the left glyph, plus its one
trailing column, plus `lsb` of the right glyph.

Spacing follows the side's shape, not the letter. A straight vertical side, such as the stems of H, n or l,
takes 1. A capital bowl whose side runs flat for most of the cap height, as in O, D and Q, takes 1 as well.
Round lowercase sides, diagonals and open sides, as in o, c, v, A and the right of E, take 0. Tune the values
with HHOHH, HnHoH, nnonn, OOHOO, nonon and minimum; pairs that still collide go in the kerning table.

## Coordinates

The grid has 27 equal-width rows, counted from 1 at the top. The baseline is the **bottom edge of row 21**.
Rows 7–21 span the 15-row cap height and rows 22–27 are below the baseline. Row 10 separates each tittle
from the stem of i or j. Each cell is 96 font units wide and high, with a dot centred in the cell.
The dimensions come from [config.toml](../config.toml) and the reference cap height.

| Cell | Regular | Complete |
| --- | --- | --- |
| `#` | Dot | Dot |
| `.` | Empty | Empty |
| `x` | Withheld dot | Dot |

Column 0 is the first occupied column. Leave exactly one empty column after the last occupied column.
Count both `#` and `x` when measuring the shape. The advance includes that final column and any side bearings. The space is three
empty columns across all rows. Use periods for all padding and keep the row count fixed.

## How the draft is sampled

The sampler checks the centre and four quarter-offset points of each cell. Three or more hits make a dot.
Drafts withhold dots with the stricter `[missing]` settings in `config.toml`. Drafts with fewer than 12 dots
keep them all. Otherwise the target is 15% rounded to the nearest whole dot, capped at 14. The sampler prefers
positions that block the fewest remaining choices, breaking ties with a per-character seed. It stops early if no
legal position remains.

## Missing dots

Reviewed grids follow the rules in [`scripts/holes.py`](../../scripts/holes.py), with the `[holes]` settings, and the
build refuses a grid that breaks them:

- a missing dot sits inside a stroke, where at least three of its four orthogonal neighbours are occupied;
- never on the end cell of a stroke, at a junction (a cell whose runs across and down are both longer than four
  cells), or on a separate mark of fewer than 24 dots, such as a tittle, a period, a comma or a quote mark;
- two missing dots are never adjacent, even diagonally, and a stroke loses at most one dot per cross-section;
- two missing dots in a row along one stroke never sit on the same side of it (left or right of a stem, top or
  bottom of a bar).

`uv run --locked python scripts/holes.py` keeps every `x` that obeys the rules and adds missing dots until each glyph
reaches 15% of its dots or no cell can take one. `--check` only reports grids that break the rules.

Under these rules most glyphs cannot reach 15%: the strokes are narrow, and the end cells and junctions take no
missing dot. The reviewed grids average about 13%.

## Variants

The build draws two variants of each glyph from its grid, `.v1` and `.v2`, with the same occupied cells, side
bearings and number of missing dots. Each variant places its missing dots by the rules above with its own seed.
A glyph whose variants would repeat the base or each other gets none. Edit only the base grid; the variants
follow it at the next build.

## Kerning

[`../kerning.tsv`](../kerning.tsv) holds the kerning in whole cells, as tab-separated lines. `@name` followed by
characters defines a class; `@left`, `@right` and a nonzero value up to ±8 kern every pair of the two classes.
A character joins at most one left class and one right class, and the build adds its variants to the same
classes. Add a pair only when the spacing strings and side bearings cannot fix the gap.
