# Observed glyph grids

Each style has a folder of its own: `regular/` for Observed Regular and `bold/` for Observed Bold. The two folders
hold the same file names, one grid per character that is not composed, and the rules on this page hold in both.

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

## Styles

The grid geometry, the missing-dot rules, the vertical metrics, the composition rules and the kerning are shared.
Each style sets its own sampling weight, whether one-dot bars are widened, its weight class, its word space and its
grids, in `[styles.<key>]` of [`config.toml`](../config.toml):

| Style | Folder | Sampled at | `--widen` | Stems | Word space | Weight class |
| --- | --- | --- | --- | --- | --- | --- |
| Regular | `regular/` | wght 520 | yes | 2 dots | 4 cells | 400 |
| Bold | `bold/` | wght 760 | no | 4 dots | 4 cells | 700 |

Regular was drafted with `draft.py --style regular` (wght 520, `--widen`, which grows each one-dot bar by one dot
toward the inside of its part unless that would close a counter or touch another stroke), then reviewed glyph by
glyph. It copies Bold's side bearings, its combining marks and the dotted circle, which already use two-dot strokes,
and Bold's conventions: the tail of l, the nubs on row 10 of m, n, r, æ and œ, and the dotted zero. Its hyphen, en
dash and em dash are one row, on row 15; Bold's are two rows, on rows 15 and 16, to match its strokes. Its round bowls
(O, Q, Ø, 0, o, ø, the upper bowl of e and the lower bowl of 8) are symmetric left to right; draw the right side as
the mirror of the left. Regular keeps the 2×2 tittle and 2×2 marks; Bold's dots are larger (see Marks).

A third style is not built. If a SemiBold is wanted later, the weight study recorded its settings: wght 670, no
`--widen`, weight class 600, and four hand fixes to stems that sampled one dot narrow: b, h and k take a third
stem column (column 2, rows 6 to 21), and i takes a third stem column (column 3, rows 11 to 21).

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

| Cell | Shipped fonts | Complete |
| --- | --- | --- |
| `#` | Dot | Dot |
| `.` | Empty | Empty |
| `x` | Withheld dot | Dot |

In the committed UFOs, `sources/Observed-Regular.ufo` and `sources/Observed-Bold.ufo`, each dot is a component of the `_dot` glyph placed at the centre of its
cell. `_dot` holds the one circle and is listed in `public.skipExportGlyphs`, so the compiled fonts contain plain
circles and no `_dot` glyph. The UFO is generated from these grids; edit the grids, never the UFO.

Letters and figures share these rows, and a test checks them:

- **Capitals and figures:** rows 7–21. Q hangs its tail to row 25, and the slash of Ø runs from row 6 to row 22.
- **Round lowercase** (a c e m n o p q r s æ œ): the top starts on row 10.
- **Flat lowercase** (u v w x y z ı ȷ): the top starts on row 11.
- **Baseline:** these lowercase letters end on row 21, except the descenders p q y ȷ. g starts on row 9, where
  its ear sits.
- **Descenders** (g j p q y ȷ): end on row 25, four rows below the baseline.
- **Math operators** (+ − × ÷ = < > ~): centred on row 14, within half a row.

Column 0 is the first occupied column. Leave exactly one empty column after the last occupied column.
Count both `#` and `x` when measuring the shape. The advance includes that final column and any side bearings. The space is empty
across all rows: four columns wide by default (`space_columns` in `[grid]`), or the style's own `space_columns`. Use periods for all padding and keep the row count fixed.

## Marks

The fourteen combining marks have grids of their own, `uni0300.txt` to `uni0328.txt`: grave, acute, circumflex,
tilde, macron, breve, dot above, diaeresis, ring, double acute and caron above the letter; comma below and cedilla
below it; and the ogonek. Draw a mark above in the rows above the cap height and a mark below in the rows under
the baseline: the spacing accents use the grid as drawn, and the build moves the mark into place for each letter.

In Bold, the tittle of i and j and the dot above are the 4×4 round dot of the period (`.##.`, `####`, `####`,
`.##.`): the tittle on rows 6–9, aligned with the ascenders and centred on the stem, with row 10 clear. The
diaeresis is two 3×3 squares two columns apart (`###..###`). Regular keeps a 2×2 tittle and 2×2 dots.

A combining mark has no advance. The build places its anchor half a cell left of its origin, so the GPOS `mark`
feature always moves it onto the letter before it. The spacing accents (´ ¨ ˆ ˇ and the others) are drawn from the
same mark grids with an advance, and the no-break space copies the space. The dotted circle U+25CC has its own
grid and carries a mark shown alone.

## Composition

A character with a canonical Unicode decomposition, such as é (e and U+0301), has no grid file. The build composes
it from the base grid and the mark grids, on whole cells, by the anchor rules in
[`scripts/compose.py`](../../scripts/compose.py):

- **Above:** a mark above keeps one clear row (`mark_gap`) above the base: above the cap height for capitals,
  above the round lowercase height (row 10) for lowercase, and above the letter itself where it is taller, as for
  l. It is centred on the columns of the base's top four rows.
- **Below:** a cedilla or a comma below is centred on the base's three lowest rows above the descender.
- **Ogonek:** the ogonek hangs from the rightmost dot of the base's last row above the descender.
- **Dotless bases:** i and j lose their tittle under a mark above, so í is composed from ı. Latvian cedilla
  letters (Ģ Ķ ķ Ļ ļ Ņ ņ) take the comma below.

Centres round to the left, so every offset is a whole number of cells. The same anchors go into the GPOS `mark`
feature, so a base followed by a combining mark puts the mark on the same cells as the precomposed letter, and a
test checks that they match. A composed letter takes its base's side bearings, kerning classes and missing dots,
and its variants follow the base's. Editing the base or the mark changes every letter built from it at the next
build.

## Overrides

A grid file for a composable character overrides the rule. Five do: ď ľ Ľ ť take a short comma right of the stem
in place of a caron over a tall letter, and ģ takes a turned comma above. Mark an override `reviewed`, as for any
grid. Other accented-looking letters have no canonical decomposition and always have their own grids: Ð Đ đ Ħ ħ
Ł ł Ø ø Æ æ Œ œ Þ þ ß ẞ ı ȷ.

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

`uv run --locked python scripts/holes.py --style regular` (or `bold`) keeps every `x` that obeys the rules and adds
missing dots until each glyph reaches 15% of its dots or no cell can take one. It repeats the fill until nothing
changes, so one call settles a fresh grid. `--check` only reports grids that break the rules.

Under these rules most glyphs cannot reach 15%: the strokes are narrow, and the end cells and junctions take no
missing dot. Regular's grids are at about 13.5% of their dots and Bold's at about 12.9%.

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
