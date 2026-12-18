"""Copy the shipped fonts, one per style (such as Observed-Bold), from build/ into fonts/, where Google Fonts takes
them from.

fonts/ttf/ holds the TrueType fonts and fonts/webfonts/ the WOFF2. Both are committed, and a test checks that they
equal a fresh build. Observed Complete is a development aid and is never shipped.
"""

import shutil

from observed import FONT, ROOT, STYLES

NAMES = [f"{FONT['family']}-{s['name']}" for s in STYLES.values()]
SHIPPED = {"ttf": ROOT / "fonts" / "ttf", "woff2": ROOT / "fonts" / "webfonts"}


def ship():
    for ext, folder in SHIPPED.items():
        folder.mkdir(parents=True, exist_ok=True)
        for name in NAMES:
            target = folder / f"{name}.{ext}"
            shutil.copyfile(ROOT / "build" / f"{name}.{ext}", target)
            print(target)


if __name__ == "__main__":
    ship()
