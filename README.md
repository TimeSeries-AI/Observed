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
- **The build** writes the grids, side bearings, kerning and variants into a UFO (`scripts/ufo.py`) and compiles
  it with fontmake into TTF and WOFF2 (`scripts/build.py`). It is byte-reproducible from the sources;
  `SOURCE_DATE_EPOCH` sets the timestamps. The Regular UFO is committed as `sources/Observed.ufo`, as Google Fonts
  asks, and a test checks that it equals a fresh conversion of the grids. It draws every dot as a component of
  one `_dot` glyph, which keeps it at about 6 MB; `_dot` is not exported, so the fonts contain plain outlines.
  Edit the grids, not the UFO: the build rewrites it.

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
[`documentation/specimen/index.html`](documentation/specimen/index.html) locally after both builds to compare them at four sizes in
light and dark: the character set, every accented letter, pangrams in nine European languages, punctuation and
symbols, proportional and tabular figures, the spacing strings, the kerning pairs and the variants with `calt` on
and off.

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

## Google Fonts readiness

The repository follows the layout Google Fonts expects: `OFL.txt`, `AUTHORS.txt`, `CONTRIBUTORS.txt`,
`FONTLOG.txt`, `documentation/` with the specimen and `image1.png`, `fonts/ttf/` and `fonts/webfonts/`, the sources
under `sources/` with `sources/build.sh`, and `requirements.txt`.

The fonts carry what the Google Fonts profile checks:

- **Coverage:** Google Fonts Latin Core (319 characters), plus the dotted circle U+25CC that shows a combining
  mark on its own. Combining marks attach through the GPOS `mark` feature, and `ccmp` swaps i and j for their
  dotless forms before a mark above.
- **Metadata:** the licence string and URL of the SIL Open Font License 1.1, `fsType` 0, a STAT table on the
  weight and italic axes, the WWS bit, and a `meta` table for Latin.
- **Vertical metrics:** typo, hhea and win metrics agree: ascender 2016, descender −576, line gap 0, so a line
  is 2592 units (126.6% of the em) on every platform, and every glyph, accents included, fits inside them.
- **Hinting:** none. Autohinting moved dots off their even grid under FreeType and changed nothing under Core Text
  or HarfBuzz, so the fonts ship unhinted. A `gasp` table asks for smoothing at every size, and a `prep` program
  turns on dropout control, as `gftools fix-nonhinting` does.

Fontspector's `googlefonts` profile reports one failure, which is expected until release: Google Fonts wants a
version of at least 1.000, and the font stays at 0.300 until it is released. The warnings it still gives are
expected for this design or wait on onboarding: a dot font has many more
contours than the reference fonts, which also makes the TTF large (about 3.3 MB; the WOFF2 is about 33 KB); the
accents U+02D8 to U+030C sit outside the `latin` subset until a `METADATA.pb` declares `latin-ext`; the vendor ID
`TSAI` is not registered; the carons of ď ľ Ľ ť are drawn by hand, which the caron check cannot read; and the
separators U+2028 and U+2029, the rupee sign and some auxiliary letters of Catalan, Czech and other languages are
outside Latin Core.

## Status

Version 0.300. Not released.

## License

SIL Open Font License 1.1 (see `OFL.txt`). Observed is a modified version of Schibsted Grotesk, which is also under
the OFL; its licence is kept in `sources/reference/`.
