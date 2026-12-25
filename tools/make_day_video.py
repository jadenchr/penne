"""
Makes one day's Reel with the Remotion project in reels/:
  hook ("1 follower = 1 penne") -> your profile with the follower count -> "+X penne"
  -> the penne shot -> "See you tomorrow!"

Examples:
  python3 tools/make_day_video.py --day 1 --from 0 --to 1
  python3 tools/make_day_video.py --day 2 --from 1 --to 7          # renders the 6 new penne in 3D
  python3 tools/make_day_video.py --day 2 --from 1 --to 7 --footage ~/Movies/day2.mov
  python3 tools/make_day_video.py --day 5 --from 12 --to 14 --names "mia,carl"   # names on the new penne
  python3 tools/make_day_video.py --day 3 --from 6 --to 253 --footage brand/3d/day-003-frames --speed 1.5
  python3 tools/make_day_video.py --day 6 --from 13 --to 13        # nobody new: a short "Still 13 penne" Reel
  python3 tools/make_day_video.py --day 9 --from 28 --to 33 --move # tips the full plate into the bowl, then 5 new

--footage takes a video clip (filmed or rendered) or a folder of PNG frames from Blender.
Without it, the new penne are rendered in 3D, landing beside the ones already there
(Day 1 is already rendered). --move is only for the one day the plate is tipped into the bowl;
the days after that carry on in the bowl by themselves.

Writes posts/day-NNN.mp4 and posts/day-NNN-cover.png.
Needs Node.js, ffmpeg and Google Chrome.
"""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from render_3d import BLENDER, SCENES, drop

ROOT = Path(__file__).resolve().parent.parent
REELS = ROOT / "reels"
PUBLIC = REELS / "public"
POSTS = ROOT / "posts"
FPS = 30
# Day 1's cover is its hook ("1 follower = 1 penne"); later days show the count and the day.
DAY_ONE_COVER = ("DailyPenne", 40)
LATER_COVER = ("Cover", 29)
MAX_NAMES = 8
HOLD_FRAMES = 45  # how long the plate is shown when nothing falls (1 second at 1.5x speed)
ASK_FROM_DAY = 5  # the first day that invites people to get their name on a penne
ASK = "Follow + comment your name\nto get it on a penne"


def has_transparency(png: Path) -> bool:
    im = Image.open(png)
    return im.mode in ("RGBA", "LA") and im.getchannel("A").getextrema()[0] < 255


def find_impacts(frames: list[np.ndarray], first_number: int) -> list[dict]:
    """Track the gold penne against the first frame and return the frames where a fall suddenly stops.

    Works for one or a few penne dropping onto the plate. For a big pour, pass --land-at instead.
    """
    def gold(a: np.ndarray) -> np.ndarray:
        r, g, b = (a[..., i].astype(np.int16) for i in range(3))
        alpha = a[..., 3] if a.shape[-1] == 4 else np.full(r.shape, 255)
        return (alpha > 40) & (r > 120) & (g > 80) & (b < 160) & (g > 0.5 * r)

    base = gold(frames[0])
    heights = []
    for a in frames:
        ys, _ = np.nonzero(gold(a) & ~base)
        heights.append(ys.mean() if len(ys) >= 6 else None)

    impacts = []
    for n in range(2, len(heights)):
        h0, h1, h2 = heights[n - 2], heights[n - 1], heights[n]
        if None in (h0, h1, h2):
            continue
        falling, after = h1 - h0, h2 - h1
        if falling > 12 and after < 0.4 * falling:      # px per frame on a 480 px tall copy
            impacts.append({"frame": first_number + n, "strength": round(min(1.0, falling / 40), 2)})
    if impacts:
        # the smaller tap as it tips onto its side
        impacts.append({"frame": impacts[0]["frame"] + 3, "strength": round(0.45 * impacts[0]["strength"], 2)})
    return impacts[:4]


def small(png: Path) -> np.ndarray:
    return np.asarray(Image.open(png).convert("RGBA").resize((270, 480)))


def video_frames(clip: Path) -> list[np.ndarray]:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-vf", "scale=270:480,fps=30",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], check=True, capture_output=True).stdout
    return list(np.frombuffer(raw, np.uint8).reshape(-1, 480, 270, 3))


def footage_from_frames(folder: Path, tag: str, speed: float) -> dict:
    frames = sorted(folder.glob("*.png"))
    if not frames:
        raise SystemExit(f"No .png frames in {folder}")
    dest = PUBLIC / "footage" / tag
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    if len(frames) == 1:                    # a day with no new penne: hold the still
        frames = frames * HOLD_FRAMES
    for i, frame in enumerate(frames, start=1):
        shutil.copy(frame, dest / f"{i:04d}.png")
    return {
        "footage": {"type": "frames", "src": f"footage/{tag}", "first": 1,
                    "frameCount": len(frames), "speed": speed,
                    "transparent": has_transparency(frames[0])},
        "firstStill": f"footage/{tag}/0001.png",
        "finalStill": f"footage/{tag}/{len(frames):04d}.png",
        "impacts": (json.loads((folder / "impacts.json").read_text()) if (folder / "impacts.json").exists()
                    else find_impacts([small(f) for f in frames], first_number=1)),
    }


def footage_from_video(clip: Path, tag: str, speed: float) -> dict:
    dest_dir = PUBLIC / "footage"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{tag}{clip.suffix.lower()}"
    shutil.copy(clip, dest)
    duration = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(dest)],
        check=True, capture_output=True, text=True).stdout.strip())
    first, last = dest_dir / f"{tag}-first.png", dest_dir / f"{tag}-last.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(dest), "-frames:v", "1", str(first)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.1", "-i", str(dest),
                    "-frames:v", "1", "-update", "1", str(last)], check=True)
    return {
        "footage": {"type": "video", "src": f"footage/{dest.name}", "first": 0,
                    "frameCount": max(1, round(duration * FPS)), "speed": speed, "transparent": False},
        "firstStill": f"footage/{first.name}",
        "finalStill": f"footage/{last.name}",
        "impacts": find_impacts(video_frames(dest), first_number=0),
    }


def name_tags(day: int, previous: int, followers: int, names: list[str], tracks_file: Path | None) -> list[dict]:
    """Match names to the last new penne, in the order they fall, and look up where each one is on screen."""
    if len(names) > followers - previous:
        raise SystemExit(f"{len(names)} names for {followers - previous} new penne.")
    if sum(1 for n in names if n) > MAX_NAMES:
        raise SystemExit(f"At most {MAX_NAMES} names stay readable in one video.")
    if tracks_file is None:
        scene = SCENES / f"day-{day:03d}.blend"
        if not scene.exists():
            raise SystemExit("Names need the 3D version of this day (run without --footage).")
        tracks_file = SCENES / f"day-{day:03d}-render" / "tracks.json"
        subprocess.run([BLENDER, "-b", str(scene), "-P", str(ROOT / "tools" / "blender_tracks.py"), "--",
                        str(tracks_file)], check=True, stdout=subprocess.DEVNULL)
    tracks = json.loads(tracks_file.read_text())
    # The last ones to fall end up on top of the pile, where their tags point at a penne you can see.
    owners = {followers - len(names) + i: name for i, name in enumerate(names, start=1) if name}

    # Remember whose penne is whose, so a name can be found again on a later day.
    POSTS.mkdir(exist_ok=True)
    ledger_file = POSTS / "names.json"
    ledger = json.loads(ledger_file.read_text()) if ledger_file.exists() else {}
    ledger.update({str(number): name for number, name in owners.items()})
    ledger_file.write_text(json.dumps(ledger, indent=2, ensure_ascii=False))
    return [{"name": name, "path": tracks[str(number)]} for number, name in owners.items()]


def main() -> None:
    parser = argparse.ArgumentParser(description="Make one day's Every Penne Counts Reel.")
    parser.add_argument("--day", type=int, required=True)
    parser.add_argument("--from", dest="previous", type=int, required=True, help="followers before")
    parser.add_argument("--to", dest="followers", type=int, required=True, help="followers now")
    parser.add_argument("--footage", type=Path, help="video clip or folder of PNG frames")
    parser.add_argument("--speed", type=float, default=None, help="playback speed of the footage")
    parser.add_argument("--posts", type=int, default=None, help="posts on the profile (default: day - 1)")
    parser.add_argument("--following", type=int, default=0)
    parser.add_argument("--bio", default=None, help='bio lines separated by "|"')
    parser.add_argument("--land-at", default=None,
                        help='seconds into the footage where the penne hit the plate, e.g. "0.45,0.6" '
                             "(otherwise found automatically)")
    parser.add_argument("--names", default="",
                        help='names for the new penne, in the order they fall: "mia,carl" '
                             '(leave one blank to skip it: "mia,,carl")')
    parser.add_argument("--tracks", type=Path, default=None,
                        help="with --names and --footage: where each penne is on screen (from blender_tracks.py)")
    parser.add_argument("--ask", default=None,
                        help=f"line under the sign-off (from day {ASK_FROM_DAY}: how to get a name on a penne)")
    parser.add_argument("--move", action="store_true", help="tip the full plate into the bowl first (one day only)")
    parser.add_argument("--no-sfx", action="store_true", help="render without sound effects")
    args = parser.parse_args()

    tag = f"day-{args.day:03d}"
    props = {
        "day": args.day,
        "previousFollowers": args.previous,
        "followers": args.followers,
        "posts": args.day - 1 if args.posts is None else args.posts,
        "following": args.following,
    }
    if args.bio:
        props["bio"] = args.bio.split("|")

    if args.footage:
        source = args.footage.expanduser().resolve()
        if source.is_dir():
            props.update(footage_from_frames(source, tag, args.speed or 1.5))
        elif source.is_file():
            props.update(footage_from_video(source, tag, args.speed or 1.0))
        else:
            raise SystemExit(f"Footage not found: {source}")
    elif args.day != 1:
        new = args.followers - args.previous
        if new < 0:
            raise SystemExit("Fewer followers than before: penne can't be taken away.")
        if args.move:
            print(f"Tipping {args.previous} penne into the bowl, then {new} new ones (about an hour; safe to stop and rerun)...")
        else:
            print(f"Rendering {new} new penne in 3D (this can take a while; safe to stop and rerun)..." if new
                  else "No new followers: rendering the penne as they were left.")
        frames = drop(args.day, args.previous, new, args.day, preview=False, move=args.move)
        props.update(footage_from_frames(frames, tag, args.speed or 1.5))

    if args.land_at:
        first = props.get("footage", {}).get("first", 4)  # Day 1's built-in frames start at 0004
        seconds = [float(s) for s in args.land_at.split(",") if s.strip()]
        props["impacts"] = [{"frame": first + round(s * FPS), "strength": 1.0 if i == 0 else 0.45}
                            for i, s in enumerate(seconds)]
    if args.names:
        props["nameTags"] = name_tags(args.day, args.previous, args.followers,
                                      [n.strip() for n in args.names.split(",")], args.tracks)
    props["askText"] = args.ask if args.ask is not None else (ASK if args.day >= ASK_FROM_DAY else "")
    if args.no_sfx:
        props["sfx"] = False
    if "impacts" in props:
        print(f"Plate hits at footage frames: {[i['frame'] for i in props['impacts']] or 'none found'}")

    props_file = REELS / "props" / f"{tag}.json"
    props_file.parent.mkdir(exist_ok=True)
    props_file.write_text(json.dumps(props, indent=2, ensure_ascii=False))

    POSTS.mkdir(exist_ok=True)
    video, cover = POSTS / f"{tag}.mp4", POSTS / f"{tag}-cover.png"
    common = [f"--props={props_file}", "--log=error"]
    subprocess.run(["npx", "remotion", "render", "DailyPenne", str(video), *common], cwd=REELS, check=True)
    cover_id, cover_frame = DAY_ONE_COVER if args.day == 1 else LATER_COVER
    subprocess.run(["npx", "remotion", "still", cover_id, str(cover), f"--frame={cover_frame}", *common],
                   cwd=REELS, check=True)
    print(f"Reel:  {video}\nCover: {cover}")


if __name__ == "__main__":
    main()
