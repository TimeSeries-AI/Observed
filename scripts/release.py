"""Build, test and package one release of Observed into dist/Observed-<version>.zip.

The steps, in order: build every font with sources/build.sh, run the tests, check that the committed fonts/ and the
committed UFOs equal the fresh build, and write the archive. The version is read from the fonts themselves (name
ID 5, the same in every shipped style), never typed here. The archive is reproducible: its entries are in a fixed
order with fixed timestamps and permissions, so two runs on the same commit give the same bytes. The FONTLOG
entries for the version are also written to dist/Observed-<version>-notes.md, for the release page.

    uv run --locked python scripts/release.py
"""

import argparse
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

from fontTools.ttLib import TTFont

from observed import FONT, ROOT
from ship import NAMES, SHIPPED
from ufo import epoch

DIST = ROOT / "dist"
# Files and folders in the archive, besides the shipped fonts.
DOCUMENTS = ["OFL.txt", "FONTLOG.txt", "README.md", "AUTHORS.txt", "CONTRIBUTORS.txt"]


def run(*command):
    print("+", " ".join(map(str, command)), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def version():
    """The font version, such as 0.400, read from name ID 5 of every shipped TTF; they must agree."""
    found = set()
    for name in NAMES:
        with TTFont(SHIPPED["ttf"] / f"{name}.ttf") as font:
            match = re.fullmatch(r"Version (\d+\.\d+)", font["name"].getDebugName(5) or "")
            if not match:
                sys.exit(f"{name}.ttf: name ID 5 is not 'Version <major>.<minor>'")
            found.add(match.group(1))
    if len(found) != 1:
        sys.exit(f"the shipped fonts disagree on the version: {sorted(found)}")
    return found.pop()


def check_clean():
    """Fail if the build changed any committed font or UFO, that is, if the commit does not hold a fresh build."""
    paths = ["fonts", "sources"]
    changed = subprocess.run(["git", "status", "--porcelain", "--", *paths], cwd=ROOT, check=True,
                             capture_output=True, text=True).stdout
    if changed:
        sys.exit("the committed fonts or UFOs differ from a fresh build:\n" + changed)
    print("committed fonts and UFOs equal the fresh build")


def notes(release):
    """The FONTLOG entries for this version, joined into one paragraph each."""
    lines = (ROOT / "FONTLOG.txt").read_text(encoding="utf-8").splitlines()
    entries, current = [], None
    for line in lines:
        if re.match(r"\d{4}-\d{2}-\d{2} ", line):
            current = [line] if re.search(rf"\b{re.escape(FONT['family'])} {re.escape(release)}\b", line) else None
            if current is not None:
                entries.append(current)
        elif current is not None and line.startswith(" ") and line.strip():
            current.append(line.strip())
        else:
            current = None
    if not entries:
        sys.exit(f"FONTLOG.txt has no entry for {FONT['family']} {release}")
    return "\n\n".join(" ".join(entry) for entry in entries) + "\n"


def archive(release):
    """Write dist/<Family>-<version>.zip with fixed order, timestamps and permissions."""
    top = f"{FONT['family']}-{release}"
    files = [SHIPPED[kind] / f"{name}.{kind}" for kind in ("ttf", "woff2") for name in NAMES]
    files += [ROOT / name for name in DOCUMENTS]
    stamp = time.gmtime(max(epoch(), 315532800))[:6]  # ZIP timestamps start in 1980
    DIST.mkdir(exist_ok=True)
    path = DIST / f"{top}.zip"
    with zipfile.ZipFile(path, "w") as zip_file:
        for file in sorted(files, key=lambda f: f.relative_to(ROOT).as_posix()):
            info = zipfile.ZipInfo(f"{top}/{file.relative_to(ROOT).as_posix()}", date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            info.create_system = 3  # Unix, so the permissions above apply on every platform
            zip_file.writestr(info, file.read_bytes(), compresslevel=9)
    print(path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.parse_args()
    run("sh", "sources/build.sh")
    run(sys.executable, "-m", "pytest", "-q")
    check_clean()
    release = version()
    archive(release)
    path = DIST / f"{FONT['family']}-{release}-notes.md"
    path.write_text(notes(release), encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
