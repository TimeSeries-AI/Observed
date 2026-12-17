# Observed

![Observed set in three sizes, with accented letters, figures and currency signs](documentation/image1.png)

Observed is a dot typeface in which every letter is partially observed. Each glyph is sampled on a regular grid, and
some of its dots are missing on purpose, yet you read it without effort.

## Why

A time series is a sampling of an observable system, and observation is always partial:
- instruments capture only some of a system's variables;
- readings arrive at intervals, which may be regular or irregular;
- sensors fail.

No real-world time series is fully observed. A missing value does not mean the value did not exist; it was not
recorded at that moment. Modelling recovers the observed system from what was observed. These are partially-observed
time series (POTS).

Observed puts that idea into letters. Each glyph is a regular sampling of a letterform, a few samples are missing,
and the reader recovers the letter anyway.

## How it is made

- **The skeleton** is [Schibsted Grotesk](https://github.com/schibsted/schibsted-grotesk), sampled on a grid of 15
  dot rows per cap height.
- **The sources** are plain-text grids, one per glyph, in `sources/glyphs/`:
  - `#` marks a dot;
  - `.` marks an empty cell;
  - `x` marks a dot that is missing by design.

  The grids are drafted automatically from the skeleton, then corrected by hand.
- **The build** writes the grids, side bearings, kerning and variants into a UFO (`scripts/ufo.py`, generated
  under `build/ufo/`, not committed) and compiles it with fontmake into TTF and WOFF2 (`scripts/build.py`). It is
  byte-reproducible from the sources; `SOURCE_DATE_EPOCH` sets the timestamps.

## Build

Use Python 3.11 or newer and `uv` from the repository root. The fonts cover Google Fonts Latin Core (319
characters): accented letters are composed from the letter and mark grids, as `sources/glyphs/README.md` describes. Both scripts verify the SHA-256 of the local Schibsted Grotesk reference before using it.

```sh
uv sync --locked
sources/build.sh
uv run --locked pytest -q
```

`sources/build.sh` copies the shipped font into `fonts/ttf/Observed-Regular.ttf` and
`fonts/webfonts/Observed-Regular.woff2`. Both are committed, and a test checks that they equal a fresh build. Without
`uv`, install the pinned tools with `pip install -r requirements.txt`; the file is exported from `uv.lock` with
`uv export --locked --no-hashes --no-emit-project --all-groups --format requirements-txt -o requirements.txt`, and a
test checks that the two agree.

`sources/build.sh` builds everything: `build/Observed-Regular.ttf` and `.woff2`, and `Observed-Complete` in both
formats, which restores the missing dots for legibility checks only and is not shipped. To build one of them,
run `uv run --locked python scripts/build.py` with or without `--complete`. Open
[`documentation/specimen/index.html`](documentation/specimen/index.html) locally after both builds to compare them at four sizes in light and
dark, with the spacing strings, the kerning pairs and the variants with `calt` on and off.

Every build applies the side bearings from the grids and the class kerning in
[`sources/kerning.tsv`](sources/kerning.tsv), compiled to a GPOS `kern` feature in whole cells. It also checks each
grid's missing dots against the rules in `scripts/holes.py` and stops if one breaks them.

### Missing-dot variants

The Regular build adds two variants of most glyphs, `.v1` and `.v2`. A variant has the same dots, advance and
side bearings as its base glyph and the same number of missing dots, placed elsewhere by the same rules. A glyph
gets variants only when both differ from the base and from each other, so the small marks, the space and a few
narrow glyphs have none. The `calt` feature cycles them (base, v1, v2, base, …), after the pattern of
the Lab DJR fonts, so repeated letters such as the l in "lllll" or "million" do not show the
same gaps.

Browsers apply `calt` by default. To show only the base glyphs, turn it off in CSS:

```css
font-feature-settings: "calt" 0;
```

To build without variants or `calt` at all:

```sh
uv run --locked python scripts/build.py --no-variants
```

The Complete build never has variants, because it has no missing dots.

### Figures

The default figures are proportional: each keeps the width of its grid. The `tnum` feature swaps them for tabular
figures, which share the advance of the widest figure (14 cells) with their dots centred, so columns of numbers
line up. Their missing-dot variants keep the tabular width.

```css
font-variant-numeric: tabular-nums;
```

### Draft and review

`uv run --locked python scripts/draft.py` samples the weight-760 reference for any missing grid files. Add
`--force` to regenerate existing drafts. Both commands preserve every grid marked `reviewed`. Building reads the
grids directly, so editing a letter only requires rebuilding. See the [grid format](sources/glyphs/README.md)
and [sampling settings](sources/config.toml).

`uv run --locked python scripts/holes.py` adds missing dots to the grids up to the `[holes]` level within the rules,
keeping every existing one that obeys them. `--check` only reports grids that break the rules.

## Status

Work in progress. Not released.

## License

SIL Open Font License 1.1 (see `OFL.txt`). Observed is a modified version of Schibsted Grotesk, which is also under
the OFL; its licence is kept in `sources/reference/`.
