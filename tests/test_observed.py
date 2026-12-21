import itertools
import json
import re
import shutil
import subprocess
import sys
import tomllib
import unicodedata
from pathlib import Path

import pytest
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import ttProgram
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
CONFIG = tomllib.loads((SOURCES / "config.toml").read_text())
GRID = CONFIG["grid"]
FAMILY = CONFIG["font"]["family"]
STYLES = CONFIG["styles"]
sys.path.insert(0, str(ROOT / "scripts"))
import observed  # noqa: E402
from compose import BASELINE, CAP_TOP, X_TOP, compose, kind, mark_anchor  # noqa: E402
from observed import (CARRIERS, CHARS, COMMA_CEDILLA, COPIES, DOTLESS, SPACING, composition, glyph_name, grid_chars,  # noqa: E402
                      read_glyph)


@pytest.fixture(params=list(STYLES))
def style(request):
    """Run a test once for every style of the family, with that style's grids current."""
    observed.use_style(request.param)
    yield request.param
    observed.use_style(next(iter(STYLES)))


def composed():
    """The characters the current style draws by composing a base with marks."""
    return [c for c in CHARS if composition(c)]


def font_name(key, complete=False):
    return FAMILY.replace(" ", "") + ("Complete" if complete else "") + "-" + STYLES[key]["name"]


def expected(char):
    """Return (rows, shift, advance in cells) of a character as the build should draw it."""
    if char in COPIES:
        char = COPIES[char]
    if char in SPACING:
        rows = read_glyph(SPACING[char]).rows
        return rows, 1, 1 + len(rows[0])
    found = composition(char)
    glyph = read_glyph(found[0] if found else char)
    width = glyph.lsb + len(glyph.rows[0]) + glyph.rsb
    if found:
        rows, pad = compose(found[0], glyph.rows, found[1])
        return rows, glyph.lsb - pad, width
    if unicodedata.category(char) == "Mn":
        return glyph.rows, -(mark_anchor(char, glyph.rows)[0] + 1), 0
    return glyph.rows, glyph.lsb, width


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


def test_characters_are_google_fonts_latin_core():
    from glyphsets import unicodes_per_glyphset

    assert len(CHARS) == len(set(CHARS)) == 319 + len(CARRIERS)
    assert set(map(ord, CHARS)) - set(map(ord, CARRIERS)) == set(unicodes_per_glyphset("GF_Latin_Core"))


def test_grid_coverage_and_spacing(style):
    files = list((SOURCES / "glyphs" / style).glob("*.txt"))
    grids = grid_chars()
    assert {p.stem for p in files} == {f"uni{ord(c):04X}" for c in grids}
    # Every grid of every style is reviewed; only a composed letter has none.
    assert all(read_glyph(c).status == "reviewed" for c in grids)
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
            assert set(rows) == {"." * STYLES[style].get("space_columns", GRID["space_columns"])}
        else:
            assert any(row[0] == "#" for row in rows)
            assert all(row[-1] == "." for row in rows)
            assert any(row[-2] == "#" for row in rows)
        if char in "ij":
            gap = GRID["baseline_row"] - 12
            assert set(rows[gap]) == {"."}
            assert "#" in rows[gap - 1] and "#" in rows[gap + 1]


def test_draft_dots_match_unmasked_skeleton_and_obey_limits(style):
    from draft import sample, widen
    from observed import read_grid, reference

    font = reference()
    for char in grid_chars():
        status, rows = read_grid(char)
        if status == "reviewed":
            continue
        drawn = sample(font, char)
        assert [r.replace("x", "#") for r in rows] == (widen(drawn) if STYLES[style]["widen"] else drawn), char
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


def test_force_restores_drafts_but_protects_reviews(project, style):
    directory = project / "sources/glyphs" / style
    a, b = directory / "uni0041.txt", directory / "uni0042.txt"
    reviewed = a.read_bytes().replace(b"status: draft", b"status: reviewed")
    a.write_bytes(reviewed)
    originals = {p: p.read_bytes() for p in directory.glob("*.txt")}
    if b"status: draft" in originals[b]:
        # An older draft can have a different vertical extent.
        b.write_bytes(originals[b].rsplit(b"\n", 2)[0] + b"\n")
    run(project, "draft", "--style", style)
    assert a.read_bytes() == reviewed
    run(project, "draft", "--style", style, "--force")
    for path, original in originals.items():
        assert path.read_bytes() == original, path


@pytest.mark.parametrize("problem", ["width", "header", "cell"])
def test_build_rejects_bad_grid(project, style, problem):
    path = project / "sources/glyphs" / style / "uni0061.txt"
    text = path.read_bytes()
    if problem == "width":
        text = text.rstrip() + b".\n"
    elif problem == "header":
        text = b"draft\n\n" + text.split(b"\n\n")[1]
    else:
        text = text.replace(b".", b"?", 1)
    path.write_bytes(text)
    result = run(project, "build", "--style", style, check=False)
    assert result.returncode and path.name in result.stderr


def test_dash_advances_and_dotted_zero(project, style):
    from fontTools.pens.pointInsidePen import PointInsidePen

    run(project, "build", "--style", style)
    with TTFont(project / f"build/{font_name(style)}.ttf") as font:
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
def test_reproducible_font_and_cell_placement(project, style, complete):
    settings = STYLES[style]
    source = instantiateVariableFont(TTFont(next((SOURCES / "reference").glob("*.ttf"))),
                                     {"wght": settings["weight"]})
    pitch = source["OS/2"].sCapHeight / 15
    args = ["--style", style] + (["--complete"] if complete else [])
    name = font_name(style, complete)
    paths = [project / "build" / f"{name}.{ext}" for ext in ("ttf", "woff2")]
    run(project, "build", *args)
    first = [path.read_bytes() for path in paths]
    run(project, "build", *args)
    assert [path.read_bytes() for path in paths] == first
    # The binaries come from a UFO converted from the grids: a style's is committed as sources/Observed-<Style>.ufo,
    # and Complete's stays under build/.
    ufo = project / (f"build/ufo/{name}.ufo" if complete else f"sources/{name}.ufo")
    assert (ufo / "fontinfo.plist").is_file()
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
            assert round(font["head"].fontRevision, 3) == 0.4
            get_name = font["name"].getDebugName
            assert get_name(0) == ". ".join((ROOT / "OFL.txt").read_text(encoding="utf-8").splitlines()[:2])
            assert get_name(1) == ("Observed Complete" if complete else "Observed")
            assert get_name(2) == settings["name"] and get_name(6) == name
            # Regular and Bold are a style-linked pair: the RIBBI bits say which is which.
            bold = settings["name"] == "Bold"
            assert os2.usWeightClass == settings["weight_class"]
            assert bool(os2.fsSelection & (1 << 5)) == bold and bool(os2.fsSelection & (1 << 6)) == (not bold)
            assert font["head"].macStyle & 1 == bold
            assert get_name(5) == "Version 0.400" and get_name(8) == get_name(9) == "Time-Series.AI"
            assert get_name(13) == ("This Font Software is licensed under the SIL Open Font License, Version 1.1. "
                                    "This license is available with a FAQ at: https://openfontlicense.org")
            assert get_name(14) == "https://openfontlicense.org"
            for code, glyph_id in cmap.items():
                rows, shift, width = expected(chr(code))
                assert font["hmtx"][glyph_id][0] == width * pitch
                glyph = font["glyf"][glyph_id]
                assert font["hmtx"][glyph_id][1] == getattr(glyph, "xMin", 0)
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
    """Every style built with and without variants, each twice, from one copy of the project."""
    project = tmp_path_factory.mktemp("builds")
    shutil.copytree(ROOT / "scripts", project / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(SOURCES, project / "sources")
    for name in ("OFL.txt", "pyproject.toml"):
        shutil.copy(ROOT / name, project)
    out = {key: {} for key in STYLES}
    for label, args in (("variants", []), ("plain", ["--no-variants"])):
        first = {}
        for _ in range(2):
            run(project, "build", *args)
            for key in STYLES:
                data = [(project / f"build/{font_name(key)}.{ext}").read_bytes() for ext in ("ttf", "woff2")]
                assert first.get(key, data) == data, f"{key} {label} build is not reproducible"
                first[key] = data
        for key in STYLES:
            path = project / f"build/{key}-{label}.ttf"
            path.write_bytes(first[key][0])
            out[key][label] = path
    return out


def pitch_of(font):
    return font["OS/2"].sCapHeight / GRID["cap_rows"]


def test_side_bearings_and_kerning_are_whole_cells(builds, style):
    with TTFont(builds[style]["variants"]) as font:
        pitch = pitch_of(font)
        for char in grid_chars():
            glyph = read_glyph(char)
            assert glyph.lsb in (0, 1, 2) and glyph.rsb in (0, 1, 2)
            assert font["hmtx"][font.getBestCmap()[ord(char)]][0] % pitch == 0
        values = []
        for lookup in font["GPOS"].table.LookupList.Lookup:
            for table in lookup.SubTable if lookup.LookupType == 2 else []:
                for record in getattr(table, "Class1Record", []):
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


def test_variants_obey_rules_and_differ(builds, style):
    sys.path.insert(0, str(ROOT / "scripts"))
    from holes import Shape, holes_of, variants

    with TTFont(builds[style]["variants"]) as font:
        order = set(font.getGlyphOrder())
        widths = font["hmtx"]
        counted = 0
        for char in grid_chars():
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
        # A composed letter takes its base's holes and variants: é cycles like e.
        for char in composed():
            base = composition(char)[0]
            name, base_name = glyph_name(char), glyph_name(base)
            for n in range(1, 3):
                assert (f"{name}.v{n}" in order) == (f"{base_name}.v{n}" in order), char


def test_calt_cycles_variants_unless_disabled(builds, style):
    with TTFont(builds[style]["variants"]) as font:
        features = [r.FeatureTag for r in font["GSUB"].table.FeatureList.FeatureRecord]
        assert features == ["calt", "ccmp", "tnum"]
        order = font.getGlyphOrder()
        assert any(name.endswith(".v2") for name in order)
    with TTFont(builds[style]["plain"]) as font:
        features = [r.FeatureTag for r in font["GSUB"].table.FeatureList.FeatureRecord]
        assert features == ["ccmp", "tnum"]
        assert not any(".v" in name for name in font.getGlyphOrder())
        assert {r.FeatureTag for r in font["GPOS"].table.FeatureList.FeatureRecord} == {"kern", "mark"}


def test_build_rejects_holes_that_break_the_rules(project, style):
    path = project / "sources/glyphs" / style / "uni0048.txt"
    head, _, body = path.read_text(encoding="utf-8").partition("\n\n")
    rows = body.splitlines()
    # Put two holes side by side in the middle of the left stem of H.
    rows[15] = "x" + "x" + rows[15][2:]
    path.write_text(head + "\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
    result = run(project, "build", "--style", style, check=False)
    assert result.returncode and "uni0048" in result.stderr


def ink(rows):
    return {(x, y) for y, row in enumerate(rows) for x, cell in enumerate(row) if cell != "."}


def test_accents_keep_a_clear_row(style):
    """Marks above sit in rows 1-6 over capitals and above the x-height over lowercase, with an empty row
    between mark and letter; marks below sit under the baseline."""
    for char in composed():
        base, marks = composition(char)
        base_rows = read_glyph(base).rows
        rows, pad = compose(base, base_rows, marks)
        letter = {(x + pad, y) for x, y in ink(base_rows)}
        added = ink(rows) - letter
        assert added, char
        above = [y for _, y in added if y < min(y for _, y in letter)]
        below = [y for _, y in added if y > BASELINE]
        assert len(above) + len(below) == len(added), char
        if any(kind(m) == "top" for m in marks):
            assert max(above) <= min(y for _, y in letter) - 2, char
            assert max(above) <= (CAP_TOP if base.isupper() else X_TOP) - 2, char
        else:
            assert not above, char


def test_combining_marks_match_precomposed_letters(builds, style, tmp_path):
    """A base followed by combining marks (as in NFD text) puts the dots where the precomposed letter has them.

    HarfBuzz would recompose such a sequence into the precomposed glyph, so the sequences are shaped with a copy of
    the font that has no composed letters: the GPOS mark feature and the ccmp dotless i and j do the work.
    """
    import uharfbuzz as hb
    from fontTools import subset

    full = builds[style]["plain"]
    letters = composed()
    bare = tmp_path / "bare.ttf"
    options = subset.Options(layout_features=["*"], glyph_names=True, notdef_outline=True, name_IDs=["*"])
    with TTFont(full) as font:
        subsetter = subset.Subsetter(options)
        subsetter.populate(unicodes=[ord(c) for c in CHARS if c not in letters])
        subsetter.subset(font)
        font.save(bare)

    def dots(path, text):
        with TTFont(path) as font:
            glyf, order = font["glyf"], font.getGlyphOrder()
            buf = hb.Buffer()
            buf.add_str(text)
            buf.guess_segment_properties()
            hb.shape(hb.Font(hb.Face(hb.Blob.from_file_path(str(path)))), buf, {"calt": False})
            out, x = set(), 0
            for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
                glyph = glyf[order[info.codepoint]]
                assert order[info.codepoint] != ".notdef", text
                start = 0
                for end in getattr(glyph, "endPtsOfContours", []):
                    xs, ys = zip(*glyph.coordinates[start:end + 1])
                    out.add((x + pos.x_offset + (min(xs) + max(xs)) // 2,
                             pos.y_offset + (min(ys) + max(ys)) // 2))
                    start = end + 1
                x += pos.x_advance
            return out

    assert len(letters) >= 130
    wrong = []
    for char in letters:
        text = unicodedata.normalize("NFD", char)
        if text[0] in COMMA_CEDILLA:
            # The precomposed Latvian and Livonian letters take a comma below; U+0327 itself stays a cedilla.
            text = text.replace("\u0327", "\u0326")
        if dots(bare, text) != dots(full, char):
            wrong.append(char)
    assert not wrong


def test_kerning_classes_include_composed_letters(builds, style):
    with TTFont(builds[style]["variants"]) as font:
        pairs = [t for lookup in font["GPOS"].table.LookupList.Lookup if lookup.LookupType == 2
                 for t in lookup.SubTable if t.Format == 2]
        assert pairs
        undotted = {v: k for k, v in DOTLESS.items()}
        for table in pairs:
            first, second = table.ClassDef1.classDefs, table.ClassDef2.classDefs
            covered = set(table.Coverage.glyphs)
            for char in composed():
                base = glyph_name(undotted.get(composition(char)[0], composition(char)[0]))
                name = glyph_name(char)
                assert (base in covered) == (name in covered), char
                assert first.get(base, 0) == first.get(name, 0), char
                assert second.get(base, 0) == second.get(name, 0), char


def test_figures_are_proportional_with_tabular_forms(builds, style):
    import uharfbuzz as hb

    from observed import FIGURES

    path = builds[style]["variants"]
    font = hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))
    with TTFont(path) as tt:
        pitch, order, hmtx = pitch_of(tt), tt.getGlyphOrder(), tt["hmtx"]
        assert len({hmtx[glyph_name(c)][0] for c in FIGURES}) > 1
        widths = {hmtx[name][0] for name in order if name.endswith(".tnum")}
        # The tabular width is the widest figure of the whole family, so tables line up in every style.
        widest = 0
        for key in STYLES:
            with TTFont(builds[key]["variants"]) as other:
                widest = max(widest, *(other["hmtx"][glyph_name(c)][0] for c in FIGURES))
        assert len(widths) == 1 and widths.pop() == widest
        for char in FIGURES:
            glyph = tt["glyf"][f"{glyph_name(char)}.tnum"]
            left, right = glyph.xMin, hmtx[f"{glyph_name(char)}.tnum"][0] - glyph.xMax
            # Whole cells, centred: the two sides differ by at most one cell, the extra cell on the right.
            assert left % pitch == round(pitch * (0.5 - GRID["radius"])) % pitch
            assert 0 <= (right - left) <= pitch, char

        def shape(text, features):
            buf = hb.Buffer()
            buf.add_str(text)
            buf.guess_segment_properties()
            hb.shape(font, buf, features)
            return [order[i.codepoint] for i in buf.glyph_infos], [p.x_advance for p in buf.glyph_positions]

        text = "0000111" + FIGURES
        names, advances = shape(text, {"tnum": True})
        assert all(n.endswith(".tnum") for n in names) and len(set(advances)) == 1
        # The variants still cycle under tnum.
        assert len(set(names[:4])) == 3
        names, advances = shape(text, {})
        assert not any(n.endswith(".tnum") for n in names) and len(set(advances)) > 1


def test_committed_fonts_equal_a_fresh_build(project):
    run(project, "build")
    run(project, "ship")
    # Hidden files, such as the .DS_Store that Finder leaves, are not shipped.
    shipped = sorted(p.relative_to(ROOT) for p in (ROOT / "fonts").rglob("*")
                     if p.is_file() and not p.name.startswith("."))
    assert shipped == sorted(Path(f"fonts/{kind}/{font_name(key)}.{ext}") for key in STYLES
                             for kind, ext in (("ttf", "ttf"), ("webfonts", "woff2")))
    for path in shipped:
        assert (project / path).read_bytes() == (ROOT / path).read_bytes(), path


def test_committed_ufo_equals_a_fresh_conversion(project, style):
    import ufoLib2
    committed = SOURCES / f"{font_name(style)}.ufo"
    run(project, "build", "--style", style)
    fresh = project / f"sources/{font_name(style)}.ufo"
    files = sorted(p.relative_to(committed) for p in committed.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(fresh) for p in fresh.rglob("*") if p.is_file())
    for path in files:
        assert (committed / path).read_bytes() == (fresh / path).read_bytes(), path
    # Every dot is a component of _dot at whole units; _dot holds the one contour and is not exported.
    ufo = ufoLib2.Font.open(committed)
    assert ufo.lib["public.skipExportGlyphs"] == ["_dot"] and len(ufo["_dot"].contours) == 1
    for glyph in ufo:
        if glyph.name in (".notdef", "_dot"):
            continue
        assert not glyph.contours, glyph.name
        for component in glyph.components:
            assert component.baseGlyph == "_dot" and component.transformation[:4] == (1, 0, 0, 1)
            assert all(isinstance(v, int) for v in component.transformation[4:]), glyph.name
    with TTFont(ROOT / f"fonts/ttf/{font_name(style)}.ttf") as font:
        assert "_dot" not in font.getGlyphOrder()
        assert not any(font["glyf"][name].isComposite() for name in font.getGlyphOrder())


def test_requirements_match_the_lock_file():
    def norm(name):
        return name.lower().replace("_", "-").replace(".", "-")

    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["name"]
    locked = {norm(p["name"]): p["version"] for p in lock["package"] if norm(p["name"]) != norm(project)}
    pinned = {}
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = line.split(";")[0].strip()
        if line and not line.startswith("#"):
            name, _, version = line.partition("==")
            pinned[norm(name)] = version.strip()
    assert pinned == locked


def test_google_fonts_tables(builds, style):
    with TTFont(builds[style]["variants"]) as font:
        assert [a.AxisTag for a in font["STAT"].table.DesignAxisRecord.Axis] == ["wght", "ital"]
        assert font["meta"].data == {"dlng": "Latn", "slng": "Latn"}
        assert font.getBestCmap()[0x20] == "space"
        assert font["OS/2"].fsSelection & (1 << 8)
        assert font["glyf"][".notdef"].numberOfContours == 2
        # The dotted circle carries marks shown alone.
        assert font.getBestCmap()[0x25CC] == "uni25CC"
        # Unhinted, with smoothing at every size and dropout control on.
        assert "fpgm" not in font and font["gasp"].gaspRange == {0xFFFF: 0x000F}
        expected = ttProgram.Program()
        expected.fromAssembly(["PUSHW[]", "511", "SCANCTRL[]", "PUSHB[]", "4", "SCANTYPE[]"])
        assert font["prep"].program.getBytecode() == expected.getBytecode()


def test_holes_pass_the_check(project, style):
    """Every style's committed grids pass holes.py --check, and the check leaves the sources as they are."""
    sources = snapshot(project / "sources")
    run(project, "holes", "--style", style, "--check")
    assert snapshot(project / "sources") == sources


def shipped(key):
    return TTFont(ROOT / f"fonts/ttf/{font_name(key)}.ttf")


def test_family_shares_cmap_metrics_and_default_glyphs():
    fonts = {key: shipped(key) for key in STYLES}
    regular, bold = fonts["regular"], fonts["bold"]
    assert regular.getBestCmap() == bold.getBestCmap()
    for table, fields in (("hhea", ("ascent", "descent", "lineGap")), ("head", ("unitsPerEm",)),
                          ("OS/2", ("sTypoAscender", "sTypoDescender", "sTypoLineGap", "usWinAscent",
                                    "usWinDescent", "sCapHeight", "sxHeight"))):
        for field in fields:
            assert getattr(regular[table], field) == getattr(bold[table], field), (table, field)
    # The tabular figures share one advance across the family.
    tabular = [{font["hmtx"][n][0] for n in font.getGlyphOrder() if n.endswith(".tnum")} for font in fonts.values()]
    assert len(tabular[0] | tabular[1]) == 1
    # Alternates with holes exist only where a style's glyph has holes; every other glyph is in both.
    base = [{n for n in font.getGlyphOrder() if ".v" not in n} for font in fonts.values()]
    assert base[0] == base[1]
    for font in fonts.values():
        font.close()


def test_family_names_weights_and_stat():
    for key, settings in STYLES.items():
        with shipped(key) as font:
            names = {n.nameID: n.toUnicode() for n in font["name"].names if n.platformID == 3}
            assert (names[1], names[2]) == ("Observed", settings["name"]) and 16 not in names and 17 not in names
            # The manufacturer and designer, with their URLs.
            assert (names[8], names[9], names[11], names[12]) == (
                "Time-Series.AI", "Time-Series.AI", "https://time-series.ai", "https://time-series.ai")
            assert font["OS/2"].usWeightClass == {"Regular": 400, "Bold": 700}[settings["name"]]
            values = [(v.Format, v.AxisIndex, v.Value, names[v.ValueNameID], v.Flags, getattr(v, "LinkedValue", None))
                      for v in font["STAT"].table.AxisValueArray.AxisValue]
            # Each static font lists only its own weight: Regular is elidable and linked to Bold.
            own = {"Regular": (3, 0, 400, "Regular", 2, 700), "Bold": (1, 0, 700, "Bold", 0, None)}
            assert values == [own[settings["name"]], (1, 1, 0, "Roman", 2, None)]


def test_word_space_is_four_cells_in_both_styles():
    for key in STYLES:
        with shipped(key) as font:
            pitch = font["OS/2"].sCapHeight / GRID["cap_rows"]
            assert pitch == 96
            assert font["hmtx"]["space"][0] == 4 * pitch
            # The no-break space copies the space.
            assert font["hmtx"][font.getBestCmap()[0xA0]][0] == 4 * pitch


def stem(rows):
    """The width in dots of the stem that starts in column 0, read on a row that has no hole there."""
    for row in rows:
        run_ = len(row) - len(row.lstrip("#"))
        if run_ and "x" not in row[:run_ + 1]:
            return run_


def test_regular_stems_are_two_dots_and_bold_four(style):
    rows = read_glyph("H").rows
    expected_stem = {"regular": 2, "bold": 4}[style]
    assert stem(rows[CAP_TOP:CAP_TOP + 3]) == expected_stem
    assert stem([row[::-1].lstrip(".") for row in rows[CAP_TOP:CAP_TOP + 3]]) == expected_stem


def span(char):
    """The first and last inked rows of a character's own grid, as 0-based row indices."""
    rows = sorted(y for _, y in ink(read_glyph(char).rows))
    return rows[0], rows[-1]


# Capitals that leave the cap height by design, with the rows they span.
CAP_EXCEPTIONS = {
    "Q": (CAP_TOP, BASELINE + 4),      # the tail hangs below the baseline
    "Ø": (CAP_TOP - 1, BASELINE + 1),  # the slash runs one row past the bowl at both ends
}
# Lowercase letters with a round top reach the overshoot nub on the X_TOP row; flat tops start one row lower. m, n
# and r count as round, because their arches carry the nub. The depth of a descender is left to its own grid.
ROUND = "acemnopqrsæœ"
FLAT = "uvwxyzıȷ"
DESCENDERS = "pqyȷ"


def test_letters_and_figures_keep_their_rows(style):
    capitals = [c for c in grid_chars() if unicodedata.category(c) == "Lu"]
    assert len(capitals) > 26
    for char in capitals:
        assert span(char) == CAP_EXCEPTIONS.get(char, (CAP_TOP, BASELINE)), char
    for char in "0123456789":
        assert span(char) == (CAP_TOP, BASELINE), char
    for chars, top in ((ROUND, X_TOP), (FLAT, X_TOP + 1)):
        for char in chars:
            first, last = span(char)
            assert first == top, char
            assert char in DESCENDERS or last == BASELINE, char
    for char in "gj" + DESCENDERS:  # Descenders end on row 25, four rows below the baseline
        assert span(char)[1] == BASELINE + 4, char


def test_math_operators_share_a_centre(style):
    """The operators centre on the middle row of the cap height; one of even height sits half a row off it."""
    middle = (CAP_TOP + BASELINE) / 2
    for char in "+<=>~×÷−":
        assert abs(sum(span(char)) / 2 - middle) <= 0.5, char


def snapshot(directory):
    return {p.relative_to(directory): p.read_bytes() for p in sorted(directory.rglob("*")) if p.is_file()}


def test_widen_thickens_one_dot_bars_without_closing_counters():
    from draft import widen

    box = ["#######", "##...##", "##...##", "##...##", "#######"]
    assert widen(box) == ["#######", "#######", "##...##", "#######", "#######"]
    # Two empty rows inside: the bar on top takes one, and the bar below leaves the other open.
    low = ["#######", "##...##", "##...##", "#######"]
    assert widen(low) == ["#######", "#######", "##...##", "#######"]
    # A bar already two dots thick, and a lone stem, stay as they are.
    thick = ["#######", "#######", "##...##", "#######", "#######"]
    assert widen(thick) == thick
    assert widen(["##", "##", "##"]) == ["##", "##", "##"]


def test_draft_study_options_write_elsewhere(project):
    from draft import mask, sample, widen
    from observed import reference

    sources = snapshot(project / "sources")
    # A weight that no style uses, so the study cannot match the default style's drafts.
    run(project, "draft", "--weight", "670", "--out", "study/grids", "--chars", "Ho", "--widen")
    assert snapshot(project / "sources") == sources
    written = sorted(p.name for p in (project / "study/grids").iterdir())
    assert written == ["uni0048.txt", "uni006F.txt"]
    font = reference(670)
    for char in "Ho":
        text = (project / f"study/grids/{glyph_name(char)}.txt").read_text(encoding="utf-8")
        rows = text.partition("\n\n")[2].splitlines()
        assert [r.replace("x", "#") for r in rows] != sample(reference(), char)
        assert rows == mask(widen(sample(font, char)), char)


def test_holes_and_build_study_fonts_from_another_folder(project):
    study = project / "study"
    study.mkdir()
    for char in " Hnoa":
        source = project / f"sources/glyphs/{next(iter(STYLES))}/{glyph_name(char)}.txt"
        (study / source.name).write_text(source.read_text(encoding="utf-8").replace("x", "#"), encoding="utf-8")
    sources = snapshot(project / "sources")
    run(project, "holes", "--glyphs", "study")
    run(project, "holes", "--glyphs", "study", "--check")
    assert "x" in (study / "uni006E.txt").read_text(encoding="utf-8")
    run(project, "build", "--glyphs", "study", "--family", "Observed Study", "--name", "SemiBold",
        "--weight-class", "600", "--output", "out")
    assert snapshot(project / "sources") == sources
    assert not (project / "build").exists()
    with TTFont(project / "out/ObservedStudy-SemiBold.ttf") as font:
        names = {n.nameID: n.toUnicode() for n in font["name"].names if n.platformID == 3}
        assert (names[1], names[2], names[16], names[17]) == (
            "Observed Study SemiBold", "Regular", "Observed Study", "SemiBold")
        assert font["OS/2"].usWeightClass == 600
        # Only what the folder can draw, with the no-break space copied from the space.
        assert set(font.getBestCmap()) == {ord(c) for c in " Hnoa\u00a0"}
        assert font["STAT"].table.AxisValueArray.AxisValue[0].Value == 600


def test_holes_settle_in_one_call(project):
    """Fresh drafts whose withheld dots break the hole rules settle in one call: in the weight study, one fill of
    the wght 520 drafts of v and w kept pairs that --check reports. A second call changes nothing."""
    study = project / "study"
    run(project, "draft", "--weight", "520", "--widen", "--out", "study", "--chars", "vw")
    run(project, "holes", "--glyphs", "study")
    run(project, "holes", "--glyphs", "study", "--check")
    filled = snapshot(study)
    run(project, "holes", "--glyphs", "study")
    assert snapshot(study) == filled


def test_npm_package_matches_the_fonts():
    """package.json carries the font version, ships every web font and TTF, and observed.css declares each style."""
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    major, minor = version.split(".")
    assert package["version"] == f"{major}.{int(minor)}.0"  # npm allows no leading zeros: 1.001 is 1.1.0
    assert (package["name"], package["license"]) == ("@timeseries-ai/observed", "OFL-1.1")
    assert package["publishConfig"] == {"access": "public"}
    assert package["style"] == package["main"] == package["exports"]["."]["style"].removeprefix("./")
    fonts = [f"fonts/{folder}/{font_name(key)}.{ext}" for key in STYLES
             for folder, ext in (("webfonts", "woff2"), ("ttf", "ttf"))]
    assert set(package["files"]) == {package["style"], *fonts, "OFL.txt", "FONTLOG.txt", "README.md", "AUTHORS.txt"}
    assert all((ROOT / path).is_file() for path in package["files"])
    css = (ROOT / package["style"]).read_text(encoding="utf-8")
    rules = re.findall(r"@font-face\s*\{([^}]*)\}", css)
    declared = {}
    for rule in rules:
        fields = dict(re.findall(r"([\w-]+)\s*:\s*([^;]+);", rule))
        assert fields["font-family"] == '"Observed"'
        assert (fields["font-style"], fields["font-display"]) == ("normal", "swap")
        url = re.fullmatch(r'url\("\./([^"]+)"\) format\("woff2"\)', fields["src"]).group(1)
        assert (ROOT / url).is_file()
        declared[int(fields["font-weight"])] = url
    assert declared == {s["weight_class"]: f"fonts/webfonts/{font_name(k)}.woff2" for k, s in STYLES.items()}
