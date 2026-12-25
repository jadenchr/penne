"""
Renders the 3D penne with Blender and places it on the exact brand red.

  python3 tools/render_3d.py profile    -> brand/profile-picture.png
  python3 tools/render_3d.py reel       -> brand/day-001-reel.mp4 and brand/day-001-reel-cover.png
  python3 tools/render_3d.py drop --day 2 --existing 1 --new 6
                                        -> brand/3d/day-002-render/frames (used by make_day_video.py)

Options:
  --preview      fast low-quality test (small size, few samples)
  --out DIR      write the finished files somewhere other than brand/

The Blender scenes are saved to brand/3d/ so you or a 3D artist can open them.
Needs Blender in /Applications, Google Chrome and ffmpeg.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

from build_assets import RED_GLOW, day_one_text
from penne_brand import ROOT, page, render

BLENDER = os.environ.get("PENNE_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
SCRIPT = Path(__file__).with_name("blender_penne.py")
SCENES = ROOT / "brand" / "3d"


def run_blender(shot: str, work: Path, samples: int, scale: float, blend: Path | None,
                extra: tuple = ()) -> None:
    cmd = [BLENDER, "-b", "--factory-startup", "-P", str(SCRIPT), "--",
           shot, str(work), "--samples", str(samples), "--scale", str(scale)]
    if blend:
        blend.parent.mkdir(parents=True, exist_ok=True)
        cmd += ["--blend", str(blend)]
    cmd += [str(x) for x in extra]
    log = work / "blender.log"
    started = time.time()
    with open(log, "w") as fh:
        result = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT)
    if result.returncode != 0:
        print(log.read_text()[-4000:])
        raise SystemExit(f"Blender failed (log: {log})")
    print(f"Blender finished in {time.time() - started:.0f}s")


def brand_background(width: int, height: int, path: Path) -> Image.Image:
    render(page("", width, height, RED_GLOW), path, width, height)
    return Image.open(path).convert("RGBA")


def profile(out: Path, preview: bool) -> None:
    with tempfile.TemporaryDirectory(prefix="penne-3d-") as tmp:
        work = Path(tmp)
        run_blender("profile", work, 24 if preview else 256, 0.5 if preview else 1.0,
                    None if preview else SCENES / "profile-picture.blend")
        bg = brand_background(1080, 1080, work / "bg.png")
        penne = Image.open(work / "profile.png").convert("RGBA").resize(bg.size, Image.LANCZOS)
        result = out / ("profile-picture-preview.png" if preview else "profile-picture.png")
        Image.alpha_composite(bg, penne).convert("RGB").save(result)
    print(f"Profile picture: {result}")


REEL_WORK = SCENES / "reel-render"   # full-quality frames live here, so a stopped render can resume


def reel(out: Path, preview: bool, reuse: bool = False) -> None:
    if preview:
        work = Path(tempfile.mkdtemp(prefix="penne-3d-"))
    else:
        work = REEL_WORK
        work.mkdir(parents=True, exist_ok=True)
    if not reuse:
        # Blender skips frames already in work/frames, so re-running finishes a stopped render.
        run_blender("reel", work, 12 if preview else 48, 0.4 if preview else 1.0,
                    None if preview else SCENES / "day-001-reel.blend")
    assemble_reel(work, out, "day-001-reel-preview" if preview else "day-001-reel")


def assemble_reel(work: Path, out: Path, name: str) -> None:
    """Put the rendered frames on the brand red, add the headline, and write the MP4 and cover."""
    info = json.loads((work / "reel.json").read_text())
    first = info["frame_start"]
    last = first
    while (work / "frames" / f"{last + 1:04d}.png").exists() and last + 1 <= info["frame_end"]:
        last += 1
    if not (work / "frames" / f"{first:04d}.png").exists():
        raise SystemExit(f"No frames found in {work / 'frames'}")
    if last < info["frame_end"]:
        print(f"Note: frames {last + 1}-{info['frame_end']} are missing; the final hold starts at frame {last}.")

    with tempfile.TemporaryDirectory(prefix="penne-reel-") as tmp:
        bg_path = Path(tmp) / "bg.png"
        bg = brand_background(1080, 1920, bg_path)
        text_path = Path(tmp) / "text.png"
        render(page(day_one_text(), 1080, 1920), text_path, 1080, 1920)

        video = out / f"{name}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-loop", "1", "-i", str(bg_path),
            "-framerate", str(info["fps"]), "-start_number", str(first),
            "-i", str(work / "frames" / "%04d.png"),
            "-loop", "1", "-i", str(text_path),
            "-filter_complex",
            f"[1]trim=end_frame={last - first + 1},scale=1080:1920:flags=lanczos[f];"
            "[0][f]overlay=shortest=1[a];"
            "[a][2]overlay=shortest=1,"
            "tpad=start_mode=clone:start_duration=0.8:stop_mode=clone:stop_duration=3.5,"
            "format=yuv420p[v]",
            "-map", "[v]", "-r", str(info["fps"]), "-c:v", "libx264", "-crf", "17",
            "-preset", "slow", "-movflags", "+faststart", str(video),
        ], check=True)

        final = Image.open(work / "frames" / f"{last:04d}.png").convert("RGBA").resize(bg.size, Image.LANCZOS)
        cover = Image.alpha_composite(Image.alpha_composite(bg, final), Image.open(text_path).convert("RGBA"))
        cover_path = out / f"{name}-cover.png"
        cover.convert("RGB").save(cover_path)
    print(f"Reel:  {video}\nCover: {cover_path}\nFrames {first}-{last}")


def drop(day: int, existing: int, new: int, seed: int, preview: bool, move: bool = False) -> Path:
    """Render the frames of `new` penne landing beside the `existing` ones. Returns the frames folder.

    move=True tips the full plate into the bowl first. Every later day stays in the bowl by itself, because
    the saved poses say which container they belong to.
    """
    tag = f"day-{day:03d}"
    work = Path(tempfile.mkdtemp(prefix="penne-3d-")) if preview else SCENES / f"{tag}-render"
    work.mkdir(parents=True, exist_ok=True)

    # Frames on disk are reused when a render resumes, so clear them if the scene itself changed.
    # The start poses count too: the GitHub backup may have posted a day whose penne landed differently.
    before = SCENES / f"day-{day - 1:03d}-poses.json"
    poses = hashlib.sha256(json.dumps(json.loads(before.read_text())).encode()).hexdigest()[:16] if before.exists() else ""
    recipe = {"existing": existing, "new": new, "seed": seed, "poses": poses, **({"move": True} if move else {})}
    recipe_file = work / "recipe.json"
    if recipe_file.exists() and {"poses": poses, **json.loads(recipe_file.read_text())} != recipe:
        shutil.rmtree(work / "frames", ignore_errors=True)
        (work / "reel.json").unlink(missing_ok=True)
    recipe_file.write_text(json.dumps(recipe))

    if frames_done(work):       # nothing left to render
        print(f"Frames: {work / 'frames'} (already rendered)")
        return work / "frames"

    scene = SCENES / f"{tag}.blend"
    if not preview and (work / "reel.json").exists() and scene.exists():
        finish_frames(work, scene)
        print(f"Frames: {work / 'frames'}")
        return work / "frames"

    poses_out = work / "poses.json" if preview else SCENES / f"{tag}-poses.json"
    extra = ["--existing", existing, "--new", new, "--seed", seed,
             "--poses-in", before, "--poses-out", poses_out, *(["--move"] if move else [])]
    run_blender("drop", work, 8 if preview else 32, 0.4 if preview else 1.0,
                None if preview else scene, extra)

    if not frames_done(work):
        raise SystemExit("Some frames are missing; run the same command again to finish.")
    print(f"Frames: {work / 'frames'}")
    return work / "frames"


def missing_frames(work: Path) -> list[int]:
    info = json.loads((work / "reel.json").read_text())
    return [n for n in range(info["frame_start"], info["frame_end"] + 1)
            if not (work / "frames" / f"{n:04d}.png").exists()]


def frames_done(work: Path) -> bool:
    return (work / "reel.json").exists() and not missing_frames(work)


def finish_frames(work: Path, scene: Path) -> None:
    """Render what a stopped run left over, from the scene it saved.

    The fall must not be worked out again: Blender's physics comes out a little different every time, so the
    new frames wouldn't match the ones already there.
    """
    left = missing_frames(work)
    print(f"Carrying on: {len(left)} frames left.")
    with open(work / "blender.log", "a") as fh:
        result = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", str(scene),
                                 "-P", str(SCRIPT.with_name("render_frames.py")), "--", "--out", str(work / "frames"),
                                 "--frames", ",".join(map(str, left)),
                                 "--device", "metal" if sys.platform == "darwin" else "cpu"],
                                stdout=fh, stderr=subprocess.STDOUT)
    if result.returncode or not frames_done(work):
        raise SystemExit(f"Some frames are missing; run the same command again to finish. (Log: {work / 'blender.log'})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render the 3D penne brand assets.")
    parser.add_argument("shot", choices=["profile", "reel", "drop"])
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--out", type=Path, default=ROOT / "brand")
    parser.add_argument("--reuse", action="store_true",
                        help="reel only: skip Blender and build the video from frames already rendered")
    parser.add_argument("--day", type=int, help="drop: day number")
    parser.add_argument("--existing", type=int, default=0, help="drop: penne already there")
    parser.add_argument("--new", type=int, default=1, help="drop: penne that fall in")
    parser.add_argument("--seed", type=int, default=None, help="drop: changes where they land (default: the day)")
    parser.add_argument("--move", action="store_true", help="drop: tip the full plate into the bowl first")
    args = parser.parse_args()
    if args.shot == "drop":
        if not args.day:
            parser.error("drop needs --day")
        drop(args.day, args.existing, args.new, args.seed or args.day, args.preview, args.move)
        raise SystemExit
    args.out.mkdir(parents=True, exist_ok=True)
    if args.shot == "profile":
        profile(args.out, args.preview)
    else:
        reel(args.out, args.preview, args.reuse)
