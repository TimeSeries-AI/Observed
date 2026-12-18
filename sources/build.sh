#!/bin/sh
# Build every Observed binary in one command: Observed-Regular, which is copied into fonts/ to ship, and
# Observed-Complete (a development aid with every dot drawn, built but not shipped). Each run converts the grids to
# a UFO and compiles it with fontmake: Regular's UFO is regenerated as sources/Observed.ufo, which is committed,
# and Complete's is written under build/ufo/. SOURCE_DATE_EPOCH, when set, fixes the timestamps; otherwise a fixed
# default is used.
set -eu
cd "$(dirname "$0")/.."
uv run --locked python scripts/build.py
uv run --locked python scripts/build.py --complete
uv run --locked python scripts/ship.py
