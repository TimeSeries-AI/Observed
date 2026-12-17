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
    # The binaries come from a UFO generated from the grids under build/, which is never committed.
    assert (project / "build/ufo" / f"{name}.ufo" / "fontinfo.plist").is_file()
    for path in paths:
        with TTFont(path) as font:
            cmap = font.getBestCmap()
            assert set(cmap) == set(map(ord, CHARS))
            assert font["head"].unitsPerEm == source["head"].unitsPerEm
            os2, hhea = font["OS/2"], font["hhea"]
            assert (os2.sCapHeight, os2.sxHeight) == (source["OS/2"].sCapHeight, source["OS/2"].sxHeight)
            # The line spans the grid, from the top of row 1 to the bottom of the last row, with no gap, and
            # the caps sit centred in it.
            top, bottom = GRID["baseline_row"] * pitch, (GRID["rows"] - GRID["baseline_row"]) * pitch
            assert (os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap) == (top, -bottom, 0)
            assert (hhea.ascent, hhea.descent, hhea.lineGap) == (top, -bottom, 0)
            assert (os2.usWinAscent, os2.usWinDescent) == (top, bottom)
            assert top - os2.sCapHeight == bottom and os2.fsSelection & (1 << 7) and os2.fsType == 0
            assert font["head"].yMax <= top and -font["head"].yMin <= bottom
            assert round(font["head"].fontRevision, 3) == 0.3
            get_name = font["name"].getDebugName
            assert get_name(0) == ". ".join((ROOT / "OFL.txt").read_text(encoding="utf-8").splitlines()[:2])
            assert get_name(1) == ("Observed Complete" if complete else "Observed")
            assert get_name(2) == "Regular" and get_name(6) == name
            assert get_name(5) == "Version 0.300" and get_name(8) == get_name(9) == "Time-Series.AI"
            assert get_name(13) == ("This Font Software is licensed under the SIL Open Font License, Version 1.1. "
                                    "This license is available with a FAQ at: https://openfontlicense.org")
            assert get_name(14) == "https://openfontlicense.org"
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
                    r = round(pitch * GRID["radius"])
                    assert (min(xs), max(xs), min(ys), max(ys)) == (cx - r, cx + r, cy - r, cy + r)
                    assert any(not flag & 1 for flag in glyph.flags[start:end + 1])
                    start = end + 1


@pytest.fixture(scope="module")
def builds(tmp_path_factory):
    """Regular built with and without variants, each twice, from one copy of the project."""
    project = tmp_path_factory.mktemp("builds")
    shutil.copytree(ROOT / "scripts", project / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(SOURCES, project / "sources")
    for name in ("OFL.txt", "pyproject.toml"):
        shutil.copy(ROOT / name, project)
    out = {}
    for label, args in (("variants", []), ("plain", ["--no-variants"])):
        first = None
        for _ in range(2):
            run(project, "build", *args)
            data = [(project / f"build/Observed-Regular.{ext}").read_bytes() for ext in ("ttf", "woff2")]
            assert first is None or data == first, f"{label} build is not reproducible"
            first = data
        path = project / f"build/{label}.ttf"
        path.write_bytes(first[0])
        out[label] = path
    return out


def pitch_of(font):
    return font["OS/2"].sCapHeight / GRID["cap_rows"]


def test_side_bearings_and_kerning_are_whole_cells(builds):
    sys.path.insert(0, str(ROOT / "scripts"))
    from observed import glyph_name, read_glyph

    with TTFont(builds["variants"]) as font:
        pitch = pitch_of(font)
        for char in CHARS:
            glyph = read_glyph(char)
            assert glyph.lsb in (0, 1, 2) and glyph.rsb in (0, 1, 2)
            assert font["hmtx"][glyph_name(char)][0] % pitch == 0
        values = []
        for lookup in font["GPOS"].table.LookupList.Lookup:
            for table in lookup.SubTable:
                for record in table.Class1Record:
                    values += [r.Value1.XAdvance for r in record.Class2Record if r.Value1]
        assert values and all(v % pitch == 0 for v in values)
        assert set(v for v in values if v) >= {-pitch, -2 * pitch, -3 * pitch, -4 * pitch, -5 * pitch}


@pytest.mark.parametrize("line", [
    "@T\tT\n@o\to\n@T\t@o\t-1.5\n", "@T\tT\n@o\to\n@T\t@o\t0\n",
    "@T\tT\n@U\tTU\n@o\to\n@T\t@o\t-1\n@U\t@o\t-1\n", "@T\tT\n@T\t@missing\t-1\n",
])
def test_kerning_source_rejects_bad_lines(tmp_path, line):
    sys.path.insert(0, str(ROOT / "scripts"))
    from observed import read_kerning

    path = tmp_path / "kerning.tsv"
    path.write_text(line, encoding="utf-8")
    with pytest.raises(ValueError):
        read_kerning(path)


def test_variants_obey_rules_and_differ(builds):
    sys.path.insert(0, str(ROOT / "scripts"))
    from holes import Shape, holes_of, variants
    from observed import glyph_name, read_glyph

    with TTFont(builds["variants"]) as font:
        order = set(font.getGlyphOrder())
        widths = font["hmtx"]
        counted = 0
        for char in CHARS:
            base = read_glyph(char).rows
            shape, holes = Shape(base), holes_of(base)
            assert not shape.violations(holes), char
            forms = variants(char, base)
            name = glyph_name(char)
            assert (f"{name}.v1" in order) == bool(forms)
            sets = [holes] + [holes_of(rows) for rows in forms]
            for n, rows in enumerate(forms, 1):
                counted += 1
                assert Shape(rows).cells == shape.cells
                assert not Shape(rows).violations(sets[n]), (char, n)
                assert len(sets[n]) == len(holes)
                assert widths[f"{name}.v{n}"][0] == widths[name][0]
                contours = font["glyf"][f"{name}.v{n}"].numberOfContours
                assert contours == font["glyf"][name].numberOfContours
            assert len({frozenset(s) for s in sets}) == len(sets), char
        assert counted >= 2 * 60


def test_calt_cycles_variants_unless_disabled(builds):
    with TTFont(builds["variants"]) as font:
        features = [r.FeatureTag for r in font["GSUB"].table.FeatureList.FeatureRecord]
        assert features == ["calt"]
        order = font.getGlyphOrder()
        assert any(name.endswith(".v2") for name in order)
    with TTFont(builds["plain"]) as font:
        assert "GSUB" not in font
        assert not any(".v" in name for name in font.getGlyphOrder())
        assert "GPOS" in font


def test_build_rejects_holes_that_break_the_rules(project):
    path = project / "sources/glyphs/uni0048.txt"
    head, _, body = path.read_text(encoding="utf-8").partition("\n\n")
    rows = body.splitlines()
    # Put two holes side by side in the middle of the left stem of H.
    rows[15] = "x" + "x" + rows[15][2:]
    path.write_text(head + "\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
    result = run(project, "build", check=False)
    assert result.returncode and "uni0048" in result.stderr
