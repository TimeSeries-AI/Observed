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
Count both `#` and `x` when measuring the shape. The advance includes that final column. The space is three
empty columns across all rows. Use periods for all padding and keep the row count fixed.

## How the draft is sampled

The sampler checks the centre and four quarter-offset points of each cell. Three or more hits make a dot.
Only change a dot to `x` where at least three of its four orthogonal neighbours are occupied. Two missing
dots must differ by at least three columns or at least three rows, or both.

Drafts with fewer than 12 dots keep them all. Otherwise the target is 15% rounded to the nearest whole dot,
capped at 14. The sampler prefers positions that block the fewest remaining choices, breaking ties with a
per-character seed. It stops early if no legal position remains.
