"""
Every Penne Counts - shared brand constants, drawings and the PNG renderer.

Everything visual is built as a small HTML page and screenshotted with
headless Google Chrome, so the fonts and colours match exactly across
the profile picture, highlight covers and the daily count overlays.
"""

import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# ---------------------------------------------------------------------------
# Brand tokens
# ---------------------------------------------------------------------------
POMODORO = "#BE2A1C"      # background + every prop
PASSATA = "#8E1B12"       # shadows, darker prop tones
SEMOLINA = "#E7B556"      # the penne (the only gold thing in frame)
CREMA = "#FFF3E0"         # all text
BASILICO = "#3E8E4A"      # the one hidden basil leaf

# Bodoni was cut in Parma, the same region Italian pasta comes from.
# Bodoni Moda (Google Fonts) and Bodoni 72 (built into macOS) are the same design.
DISPLAY_FONT = "'Bodoni 72', 'Bodoni Moda', 'Didot', serif"
LABEL_FONT = "'Futura', 'Jost', 'Avenir Next', sans-serif"

PENNE_LENGTH_M = 0.05     # a penne is roughly 5 cm long; used for distance stats

ROOT = Path(__file__).resolve().parent.parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


# ---------------------------------------------------------------------------
# Drawings (SVG)
# ---------------------------------------------------------------------------
def svg_defs() -> str:
    """Gradients and clip paths shared by every penne and basil leaf."""
    # Ridge lines follow a cylinder: closer together near the edges.
    return f"""
    <defs>
      <linearGradient id="penneBody" gradientUnits="userSpaceOnUse" x1="0" y1="-8" x2="0" y2="158">
        <stop offset="0" stop-color="#B8781F"/>
        <stop offset="0.16" stop-color="#F9E0A0"/>
        <stop offset="0.40" stop-color="{SEMOLINA}"/>
        <stop offset="0.78" stop-color="#C98A2E"/>
        <stop offset="1" stop-color="#8A5513"/>
      </linearGradient>
      <linearGradient id="penneRim" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#F8DE9C"/>
        <stop offset="1" stop-color="#DDA84F"/>
      </linearGradient>
      <linearGradient id="penneInner" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#4E2B08"/>
        <stop offset="0.7" stop-color="#7A4813"/>
        <stop offset="1" stop-color="#B07425"/>
      </linearGradient>
      <clipPath id="penneClip">
        <polygon points="110,0 710,0 600,150 0,150"/>
        <ellipse cx="55" cy="75" rx="93" ry="34" transform="rotate(126.25 55 75)"/>
      </clipPath>
      <linearGradient id="basilLeaf" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#6CC077"/>
        <stop offset="1" stop-color="#2F7A3B"/>
      </linearGradient>
      <filter id="softShadow" x="-50%" y="-50%" width="200%" height="200%">
        <feGaussianBlur stdDeviation="22"/>
      </filter>
    </defs>"""


def penne(transform: str = "") -> str:
    """One penne rigate, drawn lying left-to-right in a 750 x 150 local box."""
    ridges = []
    for i in range(-5, 6):
        y = 75 + 75 * math.sin(math.radians(i * 15))
        ridges.append(
            f'<line x1="-60" y1="{y:.1f}" x2="780" y2="{y:.1f}" '
            f'stroke="#8F5A14" stroke-opacity="0.32" stroke-width="3.2"/>'
        )
    return f"""
    <g transform="{transform}">
      <g clip-path="url(#penneClip)">
        <rect x="-60" y="-40" width="840" height="230" fill="url(#penneBody)"/>
        {''.join(ridges)}
      </g>
      <ellipse cx="655" cy="75" rx="93" ry="34" transform="rotate(126.25 655 75)" fill="url(#penneRim)"/>
      <ellipse cx="650" cy="78" rx="77" ry="23" transform="rotate(126.25 650 78)" fill="url(#penneInner)"/>
    </g>"""


def penne_centered(cx: float, cy: float, angle: float, scale: float) -> str:
    """Place a penne so its middle sits at (cx, cy)."""
    return penne(f"translate({cx} {cy}) rotate({angle}) scale({scale}) translate(-355 -75)")


def penne_shadow(cx: float, cy: float, angle: float, scale: float, opacity: float = 0.45) -> str:
    return (
        f'<ellipse cx="{cx}" cy="{cy}" rx="{360 * scale}" ry="{58 * scale}" '
        f'transform="rotate({angle} {cx} {cy})" fill="{PASSATA}" '
        f'opacity="{opacity}" filter="url(#softShadow)"/>'
    )


def basil(transform: str = "") -> str:
    """A single basil leaf pointing right, about 400 x 260 local units."""
    veins = "".join(
        f'<path d="M{x},{-2 * s} Q{x + 40},{-50 * s} {x + 90},{-70 * s}" stroke="#2C6334" '
        f'stroke-opacity=".55" stroke-width="5" fill="none" stroke-linecap="round"/>'
        for x in (70, 150, 230)
        for s in (1, -1)
    )
    return f"""
    <g transform="{transform}">
      <path d="M0,0 L-70,14" stroke="#2F7A3B" stroke-width="14" stroke-linecap="round"/>
      <path d="M0,0 C60,-125 270,-150 400,0 C270,150 60,125 0,0 Z" fill="url(#basilLeaf)"/>
      <path d="M8,0 C150,-6 290,-4 392,0" stroke="#2C6334" stroke-width="8" fill="none" stroke-linecap="round"/>
      {veins}
    </g>"""


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def page(body: str, width: int, height: int, background: str = "transparent") -> str:
    """Wrap content in a fixed-size HTML page."""
    return f"""<!doctype html>
<html><head><meta charset="utf-8">
<style>
  html, body {{ margin: 0; padding: 0; width: {width}px; height: {height}px;
               background: {background}; overflow: hidden; }}
  body {{ position: relative; font-family: {DISPLAY_FONT}; color: {CREMA};
          -webkit-font-smoothing: antialiased; }}
</style></head>
<body>{body}</body></html>"""


def render(html: str, out_path: Path, width: int, height: int) -> Path:
    """Screenshot an HTML string to a PNG of exactly width x height pixels."""
    if not os.path.exists(CHROME):
        raise SystemExit("Google Chrome was not found in /Applications - install it to render images.")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="penne-render-"))
    try:
        src = work / "page.html"
        src.write_text(html, encoding="utf-8")
        shot = work / "shot.png"
        subprocess.run(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                f"--user-data-dir={work / 'profile'}",
                f"--window-size={width},{height}",
                "--default-background-color=00000000",
                "--virtual-time-budget=1500",
                f"--screenshot={shot}",
                src.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
        shutil.move(str(shot), out_path)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out_path


def format_count(n: int) -> str:
    return f"{n:,}"


def distance_label(n: int) -> str:
    """How far the penne would reach laid end to end."""
    metres = n * PENNE_LENGTH_M
    if metres < 1000:
        return f"{metres:,.0f} m"
    return f"{metres / 1000:,.1f} km"
