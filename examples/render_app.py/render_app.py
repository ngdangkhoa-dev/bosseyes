"""A tiny fake "app" used to demo BossEye.

It renders a deterministic 640x400 screen to $BOSSEYE_OUT (or to the path
given as the first argument). The render depends on state.txt next to this
script:

    state.txt contains "OK"      -> the car wheel has proper spokes
    state.txt contains "BROKEN"  -> the wheel regresses into a solid black
                                    barrel (the exact bug BossEye was born
                                    to catch — see the README origin story)
"""

import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent


def current_state() -> str:
    state_file = HERE / "state.txt"
    if state_file.is_file():
        return state_file.read_text(encoding="utf-8").strip().upper()
    return "OK"


def render(out_path: str) -> None:
    img = Image.new("RGB", (640, 400), (18, 22, 27))
    d = ImageDraw.Draw(img)

    # Title bar
    d.rectangle([0, 0, 640, 52], fill=(19, 28, 36))
    d.text((18, 18), "DYNO LAB - Workshop", fill=(127, 212, 255))
    d.text((520, 18), "rev 1", fill=(150, 160, 168))

    # Car body (side view)
    d.rounded_rectangle([110, 190, 530, 268], radius=26, fill=(31, 95, 168))
    d.rounded_rectangle([205, 138, 430, 205], radius=22, fill=(31, 95, 168))
    d.rectangle([228, 152, 315, 196], fill=(16, 24, 32))   # window
    d.rectangle([325, 152, 408, 196], fill=(16, 24, 32))   # window

    # Wheels
    for cx in (185, 455):
        cy = 268
        d.ellipse([cx - 42, cy - 42, cx + 42, cy + 42], fill=(10, 10, 10))
        if current_state() == "BROKEN":
            # The regression: a solid black barrel, no spokes at all.
            d.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], fill=(5, 5, 5))
        else:
            # A proper rim: bright disc, spokes, red caliper behind.
            d.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], fill=(178, 184, 190))
            d.ellipse([cx - 20, cy - 8, cx - 6, cy + 8], fill=(200, 40, 40))
            for dx, dy in ((0, -22), (19, -11), (19, 11), (0, 22), (-19, 11), (-19, -11)):
                d.line([cx, cy, cx + dx, cy + dy], fill=(40, 44, 50), width=5)
            d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=(40, 44, 50))

    # Spec strip
    d.rectangle([0, 348, 640, 400], fill=(19, 28, 36))
    d.text((18, 366), "Toyota 2JZ-GTE  -  307 HP  -  229 km/h", fill=(232, 237, 235))

    img.save(out_path)
    print(f"rendered ({current_state()}) -> {out_path}")


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.environ["BOSSEYE_OUT"]
    render(out)
