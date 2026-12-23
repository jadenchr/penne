"""
Runs INSIDE Blender. Reads a saved day-NNN.blend and writes where every penne is on screen
in each rendered frame, so Remotion can hang a name tag on it. Nothing is rendered.

  Blender -b brand/3d/day-005.blend -P tools/blender_tracks.py -- OUT.json

OUT.json: {"13": [[x, y], ...]}: penne number -> one point per frame, 0-1 from the top left.
"""

import json
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view

scene = bpy.context.scene
penne = {}
for obj in bpy.data.objects:
    kind, _, number = obj.name.partition(" ")
    if kind == "Penne" and number.isdigit():
        penne[int(number)] = obj

tracks = {n: [] for n in sorted(penne)}
for frame in range(scene.frame_start, scene.frame_end + 1):
    scene.frame_set(frame)
    for n, points in tracks.items():
        p = world_to_camera_view(scene, scene.camera, penne[n].matrix_world.translation)
        points.append([round(p.x, 4), round(1 - p.y, 4)])

with open(sys.argv[sys.argv.index("--") + 1], "w") as f:
    json.dump(tracks, f)
print(f"TRACKS {len(tracks)} penne, {scene.frame_end - scene.frame_start + 1} frames")
