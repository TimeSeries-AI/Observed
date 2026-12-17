"""Copy the shipped font, Observed-Regular, from build/ into fonts/, where Google Fonts takes it from.

fonts/ttf/ holds the TrueType font and fonts/webfonts/ the WOFF2. Both are committed, and a test checks that they
equal a fresh build. Observed-Complete is a development aid and is never shipped.
"""

import shutil

from observed import FONT, ROOT

NAME = f"{FONT['family']}-{FONT['style']}"
SHIPPED = {"ttf": ROOT / "fonts" / "ttf", "woff2": ROOT / "fonts" / "webfonts"}


def ship():
    for ext, folder in SHIPPED.items():
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{NAME}.{ext}"
        shutil.copyfile(ROOT / "build" / f"{NAME}.{ext}", target)
        print(target)


if __name__ == "__main__":
    ship()
