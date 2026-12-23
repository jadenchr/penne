"""
Runs INSIDE Blender. Renders chosen frames of a saved scene, so one Reel can be split over several machines.

  Blender -b --factory-startup brand/3d/day-004.blend -P tools/render_frames.py -- \
      --out OUT_DIR --frames 4,5,6 [--device cpu|metal]

  --shard 2/12   instead of --frames: this machine's share when 12 machines split the work

Writes OUT_DIR/0004.png and so on, plus OUT_DIR/timings-*.json with the seconds each frame took.
"""

import argparse
import json
import platform
import sys
import time
from pathlib import Path

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
parser = argparse.ArgumentParser()
parser.add_argument("--out", type=Path, required=True)
which = parser.add_mutually_exclusive_group(required=True)
which.add_argument("--frames", help="frame numbers, e.g. 4,5,6")
which.add_argument("--shard", help="K/N: every Nth frame, starting at the Kth")
parser.add_argument("--device", choices=["cpu", "metal"], default="cpu")
args = parser.parse_args(argv)

scene = bpy.context.scene
if args.frames:
    frames = [int(n) for n in args.frames.split(",")]
else:
    # Every Nth frame, not a block: the frames with a falling penne are spread evenly over the machines.
    k, n = (int(x) for x in args.shard.split("/"))
    frames = list(range(scene.frame_start + k - 1, scene.frame_end + 1, n))

if args.device == "metal":
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.kernel_optimization_level = "OFF"
    prefs.get_devices()
    found = [d for d in prefs.devices if d.type == "METAL"]
    print("[penne] Metal devices:", [d.name for d in found], flush=True)
    if not found:
        raise SystemExit("[penne] No graphics card that Blender can use")
    for device in prefs.devices:
        device.use = device.type == "METAL"
    scene.cycles.device = "GPU"
else:
    scene.cycles.device = "CPU"

args.out.mkdir(parents=True, exist_ok=True)
timings = {}
for frame in frames:
    started = time.time()
    scene.frame_set(frame)
    target = args.out / f"{frame:04d}.png"
    scene.render.use_overwrite = True
    scene.render.filepath = str(target)
    bpy.ops.render.render(write_still=True)
    if not target.exists():
        raise SystemExit(f"[penne] Frame {frame} was not written")
    timings[frame] = round(time.time() - started, 1)
    print(f"[penne] frame {frame}: {timings[frame]}s", flush=True)

report = {"machine": platform.platform(), "device": args.device, "seconds": timings}
name = f"timings-{frames[0]:04d}.json" if frames else "timings-none.json"
(args.out / name).write_text(json.dumps(report))
