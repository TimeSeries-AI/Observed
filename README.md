# Observed

![Observed set in three sizes, with accented letters, figures and currency signs](documentation/image1.png)

Observed is a dot typeface in which almost every letter is partially observed. Each glyph is sampled on a regular
grid, and in most glyphs some dots are missing on purpose, yet you read it without effort.

The family has two styles, a style-linked pair: **Regular** (weight 400), with strokes two dots wide, and **Bold**
(weight 700), with strokes four dots wide.

## Install

On the web, install the npm package:

```sh
npm install @timeseries-ai/observed
```

It holds both styles as WOFF2 and a stylesheet, `observed.css`, that declares them as the family `Observed`
(weights 400 and 700). In CSS, import the package and set the family:

```css
@import "@timeseries-ai/observed";

body {
  font-family: "Observed", sans-serif;
}
```

With a bundler such as Vite or webpack, import the package once in your entry file:

```js
import "@timeseries-ai/observed";
```

For desktop use, download the TTF files from the [latest release](https://github.com/TimeSeries-AI/Observed/releases/latest).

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
- **The sources** are plain-text grids, one per glyph and style, in `sources/glyphs/regular/` and
  `sources/glyphs/bold/`:
  - `#` marks a dot;
  - `.` marks an empty cell;
  - `x` marks a dot that is missing by design.

  The grids are drafted automatically from the skeleton, then corrected by hand. Regular is drafted from the
  skeleton at weight 520 with one-dot bars grown to two dots (`--widen`), Bold at weight 760. The grid geometry,
  the missing-dot rules, the vertical metrics, the composition rules and the kerning are shared by both styles.
- **The build** writes the grids, side bearings, kerning and variants into a UFO (`scripts/ufo.py`) and compiles
  it with fontmake into TTF and WOFF2 (`scripts/build.py`). It is byte-reproducible from the sources;
  `SOURCE_DATE_EPOCH` sets the timestamps. Each style's UFO is committed, as `sources/Observed-Regular.ufo` and
  `sources/Observed-Bold.ufo`, as Google Fonts asks, and a test checks that each equals a fresh conversion of the
  grids. A UFO draws every dot as a component of one `_dot` glyph; `_dot` is not exported, so the fonts contain
  plain outlines.
  Edit the grids, not the UFO: the build rewrites it.

## Build

Use Python 3.11 or newer and `uv` from the repository root. The fonts cover Google Fonts Latin Core (319
characters): accented letters are composed from the letter and mark grids, as `sources/glyphs/README.md` describes. Both scripts verify the SHA-256 of the local Schibsted Grotesk reference before using it.

```sh
uv sync --locked
sources/build.sh
uv run --locked pytest -q
```

`sources/build.sh` is the one command: it writes both UFOs, compiles both styles and copies the shipped fonts
into `fonts/ttf/Observed-Regular.ttf`, `fonts/ttf/Observed-Bold.ttf`, `fonts/webfonts/Observed-Regular.woff2` and
`fonts/webfonts/Observed-Bold.woff2`. All four are committed, and a test checks that they equal a fresh build. Without
`uv`, install the pinned tools with `pip install -r requirements.txt`; the file is exported from `uv.lock` with
`uv export --locked --no-hashes --no-emit-project --all-groups --format requirements-txt -o requirements.txt`, and a
test checks that the two agree.

`uv run --locked python scripts/release.py` builds, runs the tests, checks that the committed fonts and UFOs equal
the build and writes `dist/Observed-<version>.zip`, with the version read from the fonts, and the FONTLOG entries
for that version beside it as `dist/Observed-<version>-notes.md`. Two runs on one commit give the same bytes.
[`RELEASING.md`](RELEASING.md) lists the release-day steps.

`sources/build.sh` builds everything into `build/`: `Observed-Regular` and `Observed-Bold`, and
`ObservedComplete-Regular` and `ObservedComplete-Bold`, which restore the missing dots for legibility checks only
and are not shipped. To build one style, run `uv run --locked python scripts/build.py --style regular` (or `bold`),
with or without `--complete`. Open [`documentation/specimen/index.html`](documentation/specimen/index.html) locally
after a build to see Regular over Bold, each beside its Complete, at four sizes in light and dark: a line that mixes
the two styles, the character set, every accented letter, pangrams in nine European languages, punctuation and
symbols, proportional and tabular figures, the spacing strings, the kerning pairs and the variants with `calt` on
and off.

Every build applies the side bearings from the grids and the class kerning in
[`sources/kerning.tsv`](sources/kerning.tsv), compiled to a GPOS `kern` feature in whole cells. It also checks each
grid's missing dots against the rules in `scripts/holes.py` and stops if one breaks them.

### Missing-dot variants

Every build adds two variants of most glyphs, `.v1` and `.v2`. A variant has the same dots, advance and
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
figures, which share the advance of the widest figure in the family (14 cells, in both styles) with their dots
centred, so columns of numbers line up, also when a table mixes Regular and Bold. Their missing-dot variants keep the
tabular width.

```css
font-variant-numeric: tabular-nums;
```

### Draft and review

`uv run --locked python scripts/draft.py --style regular` (or `bold`) samples the reference at the style's weight
from `sources/config.toml` for any missing grid files. Add
`--force` to regenerate existing drafts. Both commands preserve every grid marked `reviewed`. Building reads the
grids directly, so editing a letter only requires rebuilding. See the [grid format](sources/glyphs/README.md)
and [sampling settings](sources/config.toml).

`uv run --locked python scripts/holes.py --style regular` (or `bold`) adds missing dots to the grids up to the
`[holes]` level within the rules, keeping every existing one that obeys them, and repeats until nothing changes.
`--check` only reports grids that break the rules.

## Google Fonts readiness

The repository follows the layout Google Fonts expects: `OFL.txt`, `AUTHORS.txt`, `CONTRIBUTORS.txt`,
`FONTLOG.txt`, `documentation/` with the specimen and `image1.png`, `fonts/ttf/` and `fonts/webfonts/`, the sources
under `sources/` with `sources/build.sh`, and `requirements.txt`.

The fonts carry what the Google Fonts profile checks:

- **Coverage:** Google Fonts Latin Core (319 characters), plus the dotted circle U+25CC that shows a combining
  mark on its own. Combining marks attach through the GPOS `mark` feature, and `ccmp` swaps i and j for their
  dotless forms before a mark above.
- **Naming:** family `Observed`, styles `Regular` and `Bold`, linked through the RIBBI bits (`fsSelection` and
  `macStyle`), with `usWeightClass` 400 and 700. Both fonts share the cmap, the vertical metrics and the default
  glyphs; the `.v1` and `.v2` alternates exist only where a style's glyph has missing dots.
- **Metadata:** the licence string and URL of the SIL Open Font License 1.1, `fsType` 0, the WWS bit, a `meta`
  table for Latin, and a STAT table on the weight and italic axes. Each font lists only its own weight, as Google
  Fonts asks of static fonts: Regular at 400, elidable and linked to 700, and Bold at 700.
- **Vertical metrics:** typo, hhea and win metrics agree: ascender 2016, descender −576, line gap 0, so a line
  is 2592 units (126.6% of the em) on every platform, and every glyph, accents included, fits inside them.
- **Hinting:** none. Autohinting moved dots off their even grid under FreeType and changed nothing under Core Text
  or HarfBuzz, so the fonts ship unhinted. A `gasp` table asks for smoothing at every size, and a `prep` program
  turns on dropout control, as `gftools fix-nonhinting` does.

Fontspector's `googlefonts` profile, run on both fonts as a family, reports one failure per font, which is
expected until release: Google Fonts wants a version of at least 1.000, and the fonts stay at 0.400 until they are
released. Run from `fonts/ttf/`, it also fails the directory-name check, which expects the `ofl/observed/` folder
of the google/fonts repository; on copies in a folder named `observed/` that check passes. The warnings it still
gives are expected for this design or wait on onboarding: a dot font has many more contours than the reference
fonts, which also makes the TTFs large (Regular about 2.3 MB and Bold about 3.3 MB; the WOFF2 files are about 30
and 34 KB); the
accents U+02D8 to U+030C sit outside the `latin` subset until a `METADATA.pb` declares `latin-ext`; the vendor ID
`TSAI` is not registered; the carons of ď ľ Ľ ť are drawn by hand, which the caron check cannot read; and the
separators U+2028 and U+2029, the rupee sign and some auxiliary letters of Catalan, Czech and other languages are
outside Latin Core.

## Status

Version 0.400. Not released.

## License

SIL Open Font License 1.1 (see `OFL.txt`). Observed is a modified version of Schibsted Grotesk, which is also under
the OFL; its licence is kept in `sources/reference/`.
