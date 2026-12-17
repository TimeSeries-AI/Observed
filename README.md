# Observed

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
- **The build** compiles the grids into TTF and WOFF2 with `scripts/build.py`. It is reproducible from the sources.

## Build

Use Python 3.11 or newer and `uv` from the repository root. The checked-in grids cover printable ASCII and
– — ‘ ’ “ ” … · ×. Both scripts verify the SHA-256 of the local Schibsted Grotesk reference before using it.

```sh
uv sync --locked
uv run --locked python scripts/build.py
uv run --locked python scripts/build.py --complete
uv run --locked pytest -q
```

The first build writes `build/Observed-Regular.ttf` and `build/Observed-Regular.woff2`. The second writes
`Observed-Complete` in both formats, restoring the missing dots for legibility checks only. Open
[`specimen/index.html`](specimen/index.html) locally after both builds to compare them at four sizes in light and dark.

### Draft and review

`uv run --locked python scripts/draft.py` samples the weight-760 reference for any missing grid files. Add
`--force` to regenerate existing drafts. Both commands preserve every grid marked `reviewed`. Building reads the
grids directly, so editing a letter only requires rebuilding. See the [grid format](sources/glyphs/README.md)
and [sampling settings](sources/config.toml).

## Status

Work in progress. Not released.

## License

SIL Open Font License 1.1 (see `OFL.txt`). Observed is a modified version of Schibsted Grotesk, which is also under
the OFL; its licence is kept in `sources/reference/`.
