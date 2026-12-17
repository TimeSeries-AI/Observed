"""Prototype: a dot typeface sampled from Schibsted Grotesk on a regular grid, with some dots missing.

Usage: python dense_font.py SRC.ttf OUT_DIR WGHT ROWS NAME
- WGHT: weight of the source instance that is sampled.
- ROWS: dot rows across the cap height (Doto has 7).
Writes OUT_DIR/NAME-full.woff2 and OUT_DIR/NAME-partial.woff2.

Sampling: a grid with pitch = cap height / ROWS, anchored at the glyph origin and baseline; a cell gets a dot when at
least 3 of 5 sample points (centre and four quarter points) fall inside the outline. Advance widths snap to the pitch,
so every line of text shares one global dot grid.

Missing dots: about 8 % of a glyph's dots (at least 2, at most 7), chosen deterministically per character, only where
the dot has at least 3 of its 4 orthogonal neighbours (inside a stroke, never on a lone tip), and at least 3 cells
apart, so no stroke is cut through.
"""
import math
import os
import random
import sys
from pathlib import Path

from fontTools.pens.pointInsidePen import PointInsidePen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

src, out, wght, rows, name = sys.argv[1], Path(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789&.,:;!?'-()/"


def build(partial):
    font = instantiateVariableFont(TTFont(src), {"wght": wght})
    gs, cmap = font.getGlyphSet(), font.getBestCmap()
    cap = font["OS/2"].sCapHeight
    pitch = cap / rows
    radius = pitch * 0.42
    glyf, hmtx = font["glyf"], font["hmtx"]
    keep = {cmap[ord(c)] for c in CHARS if ord(c) in cmap} | {cmap.get(32), ".notdef"}
    hmtx[cmap[32]] = (round(3 * pitch), 0)  # a word space of three cells
    for ch in CHARS:
        gname = cmap.get(ord(ch))
        if not gname:
            continue
        adv, _ = hmtx[gname]
        cols = max(1, round(adv / pitch))
        cells = []
        for gy in range(math.floor(font['hhea'].descent / pitch), math.ceil(font['hhea'].ascent / pitch)):
            for gx in range(cols + 2):
                cx, cy = (gx + 0.5) * pitch, (gy + 0.5) * pitch
                hits = 0
                for dx, dy in ((0, 0), (-.25, -.25), (.25, -.25), (-.25, .25), (.25, .25)):
                    pen = PointInsidePen(gs, (cx + dx * pitch, cy + dy * pitch))
                    gs[gname].draw(pen)
                    hits += pen.getResult()
                if hits >= 3:
                    cells.append((gx, gy))
        # Grid rules a dot face needs (outline fonts rely on gaps finer than one cell):
        # 1. The tittle of i and j stands one clear row above the stem.
        if ch in "ij" and cells:
            xrow = math.floor(font["OS/2"].sxHeight / pitch)
            cells = [c for c in cells if c[1] != xrow]
        # 2. Spacing in whole cells: the dots start at column 0 and one empty column follows, so nothing overhangs
        #    into the next letter (the f's arm no longer reaches the i).
        if cells:
            left = min(c[0] for c in cells)
            cells = [(c[0] - left, c[1]) for c in cells]
            cols = max(c[0] for c in cells) + 2
        cellset = set(cells)
        missing = set()
        if partial and len(cells) >= 12:
            rng = random.Random(ord(ch) * 7919 + rows)
            inner = [c for c in cells
                     if sum((c[0] + dx, c[1] + dy) in cellset for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))) >= 3]
            rng.shuffle(inner)
            want = max(2, min(int(os.environ.get('MISS_CAP', 7)), round(len(cells) * float(os.environ.get('MISS_RATIO', 0.08)))))
            for c in inner:
                if len(missing) >= want:
                    break
                if all(max(abs(c[0] - m[0]), abs(c[1] - m[1])) >= 3 for m in missing):
                    missing.add(c)
        pen = TTGlyphPen(None)
        for gx, gy in cells:
            if (gx, gy) in missing:
                continue
            cx, cy = (gx + 0.5) * pitch, (gy + 0.5) * pitch
            pts = [(round(cx + radius * math.cos(2 * math.pi * k / 16)), round(cy + radius * math.sin(2 * math.pi * k / 16)))
                   for k in range(16)]
            pen.moveTo(pts[0])
            for p in pts[1:]:
                pen.lineTo(p)
            pen.closePath()
        glyf[gname] = pen.glyph()
        hmtx[gname] = (round(cols * pitch), 0)
    # Keep only what the prototype uses, and drop layout and variation leftovers.
    from fontTools.subset import Options, Subsetter
    opts = Options()
    opts.layout_features = []
    opts.name_IDs = ["*"]
    sub = Subsetter(opts)
    sub.populate(glyphs=sorted(g for g in keep if g))
    sub.subset(font)
    label = f"{name} {'Partial' if partial else 'Full'}"
    for record in font["name"].names:
        if record.nameID in (1, 4, 16):
            record.string = label
        elif record.nameID == 6:
            record.string = label.replace(" ", "")
    font.flavor = "woff2"
    font.save(out / f"{name}-{'partial' if partial else 'full'}.woff2")
    return cap, pitch


cap, pitch = build(False)
build(True)
print(f"{name}: cap {cap}, pitch {pitch:.1f}, rows {rows}")
