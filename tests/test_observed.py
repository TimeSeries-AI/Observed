import itertools
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
GRID = tomllib.loads((SOURCES / "config.toml").read_text())["grid"]
CHARS = "".join(map(chr, range(32, 127))) + "–—‘’“”…·×"


def run(project, script, *args, check=True):
    return subprocess.run(
        [sys.executable, f"scripts/{script}.py", *args],
        cwd=project, text=True, capture_output=True, check=check,
    )


@pytest.fixture
def project(tmp_path):
    shutil.copytree(ROOT / "scripts", tmp_path / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(SOURCES, tmp_path / "sources")
    for name in ("OFL.txt", "pyproject.toml"):
        shutil.copy(ROOT / name, tmp_path)
    return tmp_path


def test_rejects_changed_skeleton(project):
    path = next((project / "sources/reference").glob("*.ttf"))
    path.write_bytes(path.read_bytes() + b"changed")
    for cmd in ("build", "draft"):
        result = run(project, cmd, check=False)
        assert result.returncode and "SHA-256" in result.stderr
    assert not (project / "build").exists()


def test_grid_coverage_and_spacing():
    files = list((SOURCES / "glyphs").glob("*.txt"))
    assert {p.stem for p in files} == {f"uni{ord(c):04X}" for c in CHARS}
    for path in files:
        char = chr(int(path.stem[3:], 16))
        header, grid = path.read_text(encoding="utf-8").split("\n\n")
        label, code, status, *sides = header.splitlines()
        assert label == f"char: {'space' if char == ' ' else char}"
        assert code == f"unicode: U+{ord(char):04X}"
        assert status in ("status: reviewed", "status: draft")
        assert sides in ([], ["lsb: 1"], ["lsb: 2"], ["rsb: 1"], ["rsb: 2"]) or (
            len(sides) == 2 and sides[0] in ("lsb: 1", "lsb: 2") and sides[1] in ("rsb: 1", "rsb: 2"))
        rows = grid.splitlines()
        assert len(rows) == GRID["rows"]
        assert len(set(map(len, rows))) == 1
        assert set("".join(rows)) <= set(".#x")
        if char == " ":
            assert set(rows) == {"..."}
        else:
            assert any(row[0] == "#" for row in rows)
            assert all(row[-1] == "." for row in rows)
            assert any(row[-2] == "#" for row in rows)
        if char in "ij":
            gap = GRID["baseline_row"] - 12
            assert set(rows[gap]) == {"."}
            assert "#" in rows[gap - 1] and "#" in rows[gap + 1]


def test_draft_dots_match_unmasked_skeleton_and_obey_limits():
    from draft import sample
    from observed import read_grid, reference

    font = reference()
    for char in CHARS:
        status, rows = read_grid(char)
        if status == "reviewed":
            continue
        assert [r.replace("x", "#") for r in rows] == sample(font, char), char
        dots = {(x, y) for y, row in enumerate(rows) for x, cell in enumerate(row) if cell != "."}
        holes = {(x, y) for x, y in dots if rows[y][x] == "x"}
        limit = min(14, round(0.15 * len(dots))) if len(dots) >= 12 else 0
        assert len(holes) <= limit, char
        eligible = {(x, y) for x, y in dots if len(dots & {
            (x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)
        }) >= 3}
        assert holes <= eligible, char
        for (x, y), (u, v) in itertools.combinations(holes, 2):
            assert max(abs(x - u), abs(y - v)) >= 3, char
        if len(holes) < limit:
            for x, y in eligible:
                assert any(max(abs(x - u), abs(y - v)) < 3 for u, v in holes), char


def test_short_stroke_reaches_target_only_at_twelve_dots():
    from draft import mask

    eleven = ["###.", "####", "####"]
    assert mask(eleven, "A") == eleven
    # Only the two ends of the middle row can both fit at distance three.
    assert mask(["####"] * 3, "A") == ["####", "x##x", "####"]


def test_force_restores_drafts_but_protects_reviews(project):
    directory = project / "sources/glyphs"
    a, b = directory / "uni0041.txt", directory / "uni0042.txt"
    reviewed = a.read_bytes().replace(b"status: draft", b"status: reviewed")
    a.write_bytes(reviewed)
    originals = {p: p.read_bytes() for p in directory.glob("*.txt")}
    if b"status: draft" in originals[b]:
        # An older draft can have a different vertical extent.
        b.write_bytes(originals[b].rsplit(b"\n", 2)[0] + b"\n")
    run(project, "draft")
    assert a.read_bytes() == reviewed
    run(project, "draft", "--force")
    for path, original in originals.items():
        assert path.read_bytes() == original, path


@pytest.mark.parametrize("problem", ["width", "header", "cell"])
def test_build_rejects_bad_grid(project, problem):
    path = project / "sources/glyphs/uni0061.txt"
    text = path.read_bytes()
    if problem == "width":
        text = text.rstrip() + b".\n"
    elif problem == "header":
        text = b"draft\n\n" + text.split(b"\n\n")[1]
    else:
        text = text.replace(b".", b"?", 1)
    path.write_bytes(text)
    result = run(project, "build", check=False)
    assert result.returncode and path.name in result.stderr


def test_dash_advances_and_dotted_zero(project):
    from fontTools.pens.pointInsidePen import PointInsidePen

    run(project, "build")
    with TTFont(project / "build/Observed-Regular.ttf") as font:
        cmap = font.getBestCmap()
        hyphen, en, em = [font["hmtx"][cmap[ord(c)]][0] for c in "-–—"]
        assert hyphen < en < em
        zero = cmap[ord("0")]
        glyph = font["glyf"][zero]
        center = ((glyph.xMin + glyph.xMax) / 2, (glyph.yMin + glyph.yMax) / 2)
        glyphs = font.getGlyphSet()
        pen = PointInsidePen(glyphs, center)
        glyphs[zero].draw(pen)
        assert pen.getResult()


@pytest.mark.parametrize("complete", [False, True])
def test_reproducible_font_and_cell_placement(project, complete):
    from observed import read_glyph
    source = instantiateVariableFont(TTFont(next((SOURCES / "reference").glob("*.ttf"))), {"wght": 760})
    pitch = source["OS/2"].sCapHeight / 15
    args = ["--complete"] if complete else []
    name = "Observed-Complete" if complete else "Observed-Regular"
    paths = [project / "build" / f"{name}.{ext}" for ext in ("ttf", "woff2")]
    run(project, "build", *args)
    first = [path.read_bytes() for path in paths]
    run(project, "build", *args)
    assert [path.read_bytes() for path in paths] == first
    for path in paths:
        with TTFont(path) as font:
            cmap = font.getBestCmap()
            assert set(cmap) == set(map(ord, CHARS))
            assert font["head"].unitsPerEm == source["head"].unitsPerEm
            for table, fields in [
                ("hhea", ["ascent", "descent", "lineGap"]),
                ("OS/2", ["sTypoAscender", "sTypoDescender", "sTypoLineGap", "usWinAscent",
                          "usWinDescent", "sCapHeight", "sxHeight"]),
            ]:
                for field in fields:
                    assert getattr(font[table], field) == getattr(source[table], field)
            get_name = font["name"].getDebugName
            assert get_name(1) == ("Observed Complete" if complete else "Observed")
            assert get_name(2) == "Regular" and get_name(6) == name
            assert get_name(5) == "Version 0.1.0" and get_name(8) == "Time-Series.AI"
            assert "SIL Open Font License, Version 1.1" in get_name(13)
            assert get_name(14) == "https://scripts.sil.org/OFL"
            for code, glyph_name in cmap.items():
                source_glyph = read_glyph(chr(code))
                rows, shift = source_glyph.rows, source_glyph.lsb
                width = shift + len(rows[0]) + source_glyph.rsb
                assert font["hmtx"][glyph_name][0] == width * pitch
                glyph = font["glyf"][glyph_name]
                assert font["hmtx"][glyph_name][1] == getattr(glyph, "xMin", 0)
                centers = [((shift + x + 0.5) * pitch, (GRID["baseline_row"] - y - 0.5) * pitch)
                           for y, row in enumerate(rows) for x, cell in enumerate(row)
                           if cell == "#" or (complete and cell == "x")]
                assert glyph.numberOfContours == len(centers)
                start = 0
                for (cx, cy), end in zip(centers, getattr(glyph, "endPtsOfContours", [])):
                    xs, ys = zip(*glyph.coordinates[start:end + 1])
                    assert (min(xs), max(xs), min(ys), max(ys)) == (cx - 40, cx + 40, cy - 40, cy + 40)
                    assert any(not flag & 1 for flag in glyph.flags[start:end + 1])
                    start = end + 1
