"""
Illustrated stand-ins for the first grid posts, used in the brand guide to
show how the feed will look. Real posts use your own footage + make_overlay.py.

Run:  python3 tools/build_mockups.py
"""

import random

from make_overlay import overlay_text
from penne_brand import PASSATA, POMODORO, ROOT, page, penne_centered, penne_shadow, render, svg_defs

OUT = ROOT / "brand" / "mockups"
RED_GLOW = f"radial-gradient(circle at 50% 42%, #CC3523 0%, {POMODORO} 45%, #A82418 100%)"
W, H = 1080, 1920


def plate(cy: int) -> str:
    return f"""
      <ellipse cx="540" cy="{cy + 40}" rx="430" ry="128" fill="{PASSATA}" opacity=".55" filter="url(#softShadow)"/>
      <ellipse cx="540" cy="{cy}" rx="420" ry="132" fill="#A8241A"/>
      <ellipse cx="540" cy="{cy - 8}" rx="404" ry="122" fill="none" stroke="#D44A35" stroke-opacity=".45" stroke-width="4"/>
      <ellipse cx="540" cy="{cy + 6}" rx="300" ry="88" fill="#B4291D"/>"""


def scattered(n: int, cx: int, cy: int, rx: int, ry: int, scale: float, seed: int) -> str:
    """n penne dropped inside an ellipse, drawn back to front."""
    rng = random.Random(seed)
    pieces = []
    for _ in range(n):
        while True:
            x, y = rng.uniform(-1, 1), rng.uniform(-1, 1)
            if x * x + y * y <= 1:
                break
        pieces.append((cy + y * ry, cx + x * rx, rng.uniform(-180, 180), scale * rng.uniform(0.9, 1.1)))
    pieces.sort()
    return "".join(
        penne_shadow(px + 8, py + 10, a, s, 0.35) + penne_centered(px, py, a, s)
        for py, px, a, s in pieces
    )


def mound(n: int, cx: int, base_y: int, width: int, height: int, scale: float, seed: int) -> str:
    """A heap: more penne low and in the middle, drawn back to front."""
    rng = random.Random(seed)
    pieces = []
    for _ in range(n):
        x = rng.uniform(-1, 1)
        top = height * (1 - x * x) ** 0.8
        y = base_y - rng.uniform(0, 1) ** 1.6 * top
        pieces.append((y + rng.uniform(-6, 6), cx + x * width / 2, rng.uniform(-180, 180), scale * rng.uniform(0.85, 1.1)))
    # Seen from the front, pieces lower on screen are nearer, so draw top to bottom.
    pieces.sort(key=lambda p: p[0])
    return "".join(penne_centered(px, py, a, s) for py, px, a, s in pieces)


def tile(name: str, scene: str, count: int, day: int) -> None:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'style="position:absolute;inset:0">{svg_defs()}{scene}</svg>'
    )
    render(page(svg + overlay_text(count, day, False, 330), W, H, RED_GLOW), OUT / f"{name}.png", W, H)


if __name__ == "__main__":
    tile("day-002", plate(1300) + scattered(6, 540, 1290, 230, 55, 0.3, seed=2), 6, 2)
    shadow = f'<ellipse cx="540" cy="1420" rx="470" ry="90" fill="{PASSATA}" opacity=".6" filter="url(#softShadow)"/>'
    tile("day-003", shadow + mound(260, 540, 1420, 900, 430, 0.27, seed=3), 253, 3)
    print(f"Mockups written to {OUT}")
