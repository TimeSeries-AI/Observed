#!/bin/sh
# Build every Observed binary in one command. For each style in sources/config.toml, Observed-<Style> is copied
# into fonts/ to ship, and ObservedComplete-<Style> (a development aid with every dot drawn) is built but not
# shipped. Each run converts a style's grids to a UFO and compiles it with fontmake: the style's UFO is regenerated
# as sources/Observed-<Style>.ufo, which is committed, and Complete's is written under build/ufo/.
# SOURCE_DATE_EPOCH, when set, fixes the timestamps; otherwise a fixed default is used.
set -eu
cd "$(dirname "$0")/.."
uv run --locked python scripts/build.py
uv run --locked python scripts/build.py --complete
uv run --locked python scripts/ship.py
