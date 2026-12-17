#!/bin/sh
# Build every Observed binary in one command: Observed-Regular (shipped) and Observed-Complete (a development
# aid with every dot drawn, built but not shipped). Each run writes a UFO from the grids under build/ufo/ and
# compiles it with fontmake. SOURCE_DATE_EPOCH, when set, fixes the timestamps; otherwise a fixed default is used.
set -eu
cd "$(dirname "$0")/.."
uv run --locked python scripts/build.py
uv run --locked python scripts/build.py --complete
