"""
Builds the fixed brand assets:
  brand/profile-picture.png        1080 x 1080
  brand/highlight-covers/*.png     1080 x 1080 (Instagram crops to a circle)
  brand/day-001-cover.png          1080 x 1920 reel cover for the launch post

Run:  python3 tools/build_assets.py
"""

from penne_brand import (
    CREMA, DISPLAY_FONT, LABEL_FONT, PASSATA, POMODORO, ROOT,
    basil, page, penne_centered, penne_shadow, render, svg_defs,
)

BRAND = ROOT / "brand"
RED_GLOW = f"radial-gradient(circle at 50% 42%, #CC3523 0%, {POMODORO} 45%, #A82418 100%)"


def svg(width: int, height: int, inner: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" style="position:absolute;inset:0">'
        f"{svg_defs()}{inner}</svg>"
    )


def profile_picture() -> None:
    art = penne_shadow(560, 600, -32, 1.02, 0.5) + penne_centered(540, 540, -32, 1.02)
    html = page(svg(1080, 1080, art), 1080, 1080, RED_GLOW)
    render(html, BRAND / "profile-picture.png", 1080, 1080)


def centered_text(text: str, size: int, italic: bool = False, nudge_y: int = 0) -> str:
    style = "italic" if italic else "normal"
    return f"""
    <div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
                transform:translateY({nudge_y}px)">
      <span style="font-family:{DISPLAY_FONT};font-size:{size}px;font-style:{style};
                   line-height:1;color:{CREMA};letter-spacing:-0.01em">{text}</span>
    </div>"""


def highlight_covers() -> None:
    flag = f"""
      <line x1="430" y1="300" x2="430" y2="800" stroke="{CREMA}" stroke-width="30" stroke-linecap="round"/>
      <path d="M445,312 L700,405 L445,498 Z" fill="{CREMA}"/>"""
    covers = {
        "how-it-works": centered_text("1=1", 330, nudge_y=-10),
        "milestones": svg(1080, 1080, flag),
        "real-penne": svg(1080, 1080, penne_shadow(555, 575, -32, 0.78, 0.5) + penne_centered(540, 540, -32, 0.78)),
        "find-the-basil": svg(1080, 1080, basil("translate(560 560) rotate(-35) scale(1.25) translate(-170 0)")),
        "shoutouts": centered_text("@", 520, italic=True, nudge_y=-30),
    }
    for name, body in covers.items():
        render(page(body, 1080, 1080, POMODORO), BRAND / "highlight-covers" / f"{name}.png", 1080, 1080)


def day_one_cover() -> None:
    # Reel is 1080 x 1920; the profile grid shows the middle 1080 x 1440 (y 240-1680).
    plate = f"""<g transform="translate(0 70)">
      <ellipse cx="540" cy="1265" rx="430" ry="128" fill="{PASSATA}" opacity=".55" filter="url(#softShadow)"/>
      <ellipse cx="540" cy="1230" rx="420" ry="132" fill="#A8241A"/>
      <ellipse cx="540" cy="1222" rx="404" ry="122" fill="none" stroke="#D44A35" stroke-opacity=".45" stroke-width="4"/>
      <ellipse cx="540" cy="1236" rx="300" ry="88" fill="#B4291D"/>
      <ellipse cx="540" cy="1240" rx="300" ry="88" fill="none" stroke="{PASSATA}" stroke-opacity=".35" stroke-width="6"/>
      {penne_shadow(552, 1248, -10, 0.46, 0.55)}
      {penne_centered(540, 1222, -10, 0.46)}</g>"""
    html = page(svg(1080, 1920, plate) + day_one_text(), 1080, 1920, RED_GLOW)
    render(html, BRAND / "day-001-cover.png", 1080, 1920)


def day_one_text() -> str:
    """The launch headline, shared by the cover and the 3D reel."""
    return f"""
    <div style="position:absolute;left:0;right:0;top:400px;text-align:center;color:{CREMA}">
      <div style="font-family:{DISPLAY_FONT};font-size:132px;line-height:1.02;letter-spacing:-0.01em">
        1 follower<br><span style="font-style:italic;font-size:110px">=</span><br>1 penne
      </div>
      <div style="margin-top:44px;font-family:{LABEL_FONT};font-weight:500;font-size:36px;
                  letter-spacing:0.22em;opacity:.9">DAY 1</div>
    </div>"""


if __name__ == "__main__":
    profile_picture()
    highlight_covers()
    day_one_cover()
    print(f"Brand assets written to {BRAND}")
