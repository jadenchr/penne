"""
Makes the count overlay for one post: a transparent PNG you drop on top of
your footage in CapCut / Instagram's editor, plus a preview on the brand red.

Examples:
  python3 tools/make_overlay.py 253 3
  python3 tools/make_overlay.py 152713 21 --stat         # adds "= 7.6 km of penne"
  python3 tools/make_overlay.py 2188 4 --format post     # 1080 x 1350 photo post

Files land in overlays/  as  day-003.png  and  day-003-preview.png
"""

import argparse

from penne_brand import (
    CREMA, DISPLAY_FONT, LABEL_FONT, POMODORO, ROOT,
    distance_label, format_count, page, render,
)

FORMATS = {
    # Reels are 1080 x 1920, but the profile grid only shows y 240-1680,
    # so the text sits just inside that window.
    "reel": {"size": (1080, 1920), "top": 330},
    "post": {"size": (1080, 1350), "top": 110},
}


def overlay_html(count: int, day: int, stat: bool, width: int, height: int, top: int, background: str) -> str:
    return page(overlay_text(count, day, stat, top), width, height, background)


def overlay_text(count: int, day: int, stat: bool, top: int) -> str:
    """The count block on its own, so mockups can place it over a scene."""
    stat_line = ""
    if stat:
        stat_line = (
            f'<div style="font-family:{DISPLAY_FONT};font-style:italic;font-size:54px;'
            f'line-height:1.2;margin-top:6px">= {distance_label(count)} of penne</div>'
        )
    body = f"""
    <div style="position:absolute;left:0;right:0;top:{top}px;text-align:center;color:{CREMA};
                text-shadow:0 2px 22px rgba(70,8,4,.35)">
      <div style="font-family:{DISPLAY_FONT};font-size:104px;line-height:1.05;letter-spacing:-0.01em">
        {format_count(count)} <span style="font-style:italic;font-size:94px">penne</span>
      </div>
      {stat_line}
      <div style="margin-top:20px;font-family:{LABEL_FONT};font-weight:500;font-size:36px;
                  letter-spacing:0.22em;opacity:.92">DAY {day}</div>
    </div>"""
    return body


def main() -> None:
    parser = argparse.ArgumentParser(description="Make the follower-count overlay for a post.")
    parser.add_argument("count", type=int, help="follower count = number of penne in the shot")
    parser.add_argument("day", type=int, help="post number shown as DAY N")
    parser.add_argument("--stat", action="store_true", help="add how far the penne reach end to end")
    parser.add_argument("--format", choices=FORMATS, default="reel")
    args = parser.parse_args()

    fmt = FORMATS[args.format]
    width, height = fmt["size"]
    name = f"day-{args.day:03d}" + ("" if args.format == "reel" else "-post")
    out_dir = ROOT / "overlays"

    overlay = render(
        overlay_html(args.count, args.day, args.stat, width, height, fmt["top"], "transparent"),
        out_dir / f"{name}.png", width, height,
    )
    preview = render(
        overlay_html(args.count, args.day, args.stat, width, height, fmt["top"], POMODORO),
        out_dir / f"{name}-preview.png", width, height,
    )
    print(f"Overlay:  {overlay}\nPreview:  {preview}")


if __name__ == "__main__":
    main()
