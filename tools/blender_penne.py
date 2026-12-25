"""
Runs INSIDE Blender. Builds a penne rigate from real measurements and renders
either the profile picture or the frames of the Day 1 reel.

You normally don't run this directly - tools/render_3d.py calls it:
  Blender -b -P tools/blender_penne.py -- profile OUT_DIR [--samples 128] [--scale 1.0] [--blend FILE]
  Blender -b -P tools/blender_penne.py -- reel    OUT_DIR [--samples 64]  [--scale 1.0] [--blend FILE]

Renders have a transparent background (the floor only catches shadows), so the
penne can be placed on the exact brand red afterwards.
"""

import argparse
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

# The scene is built 10x real size: Blender's physics is unreliable for 5 cm objects.
MM = 0.01           # 1 real millimetre in scene units
CM = 10 * MM        # 1 real centimetre in scene units

# Penne rigate, real measurements in mm
PENNE = {
    "line_length": 36.0,   # length of each side line; with 45-degree cuts the tip-to-tip length is about 46 mm
    "outer_radius": 5.0,
    "ridge_depth": 0.14,
    "ridges": 24,
    "inner_radius": 3.9,
    "cut_slope": 1.0,      # tan(cut angle): 1.0 is the classic 45-degree quill cut
}

# Linear-light versions of the brand colours
SEMOLINA = (0.92, 0.47, 0.04)
SEMOLINA_DARK = (0.80, 0.39, 0.03)
POMODORO_GLAZE = (0.56, 0.028, 0.014)
POMODORO_TABLE = (0.515, 0.023, 0.012)


# ---------------------------------------------------------------------------
# Small helpers that work across Blender 4.x and 5.x
# ---------------------------------------------------------------------------
def log(message):
    print(f"[penne] {message}", file=sys.stderr, flush=True)


def set_input(node, names, value):
    """Set the first socket that exists (socket names changed between versions)."""
    for name in names if isinstance(names, (list, tuple)) else [names]:
        if name in node.inputs:
            node.inputs[name].default_value = value
            return True
    return False


def new_material(name):
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = mat.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
        out = mat.node_tree.nodes.get("Material Output") or mat.node_tree.nodes.new("ShaderNodeOutputMaterial")
        mat.node_tree.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return mat, bsdf


def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


# ---------------------------------------------------------------------------
# Scene setup
# ---------------------------------------------------------------------------
def setup_render(width, height, samples):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        try:
            # Background compilation of optimized Metal kernels crashed Blender 5.2 mid-render.
            prefs.kernel_optimization_level = "OFF"
        except Exception:
            pass
        prefs.get_devices()
        for device in prefs.devices:
            device.use = True
        scene.cycles.device = "GPU"
    except Exception as exc:  # falls back to CPU, just slower
        print("GPU setup failed, rendering on CPU:", exc)
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    # AgX rolls highlights off gently, like a camera, instead of clipping to white.
    for transform, look in (("AgX", "AgX - Punchy"), ("AgX", "Punchy"), ("AgX", "None"), ("Filmic", "None")):
        try:
            scene.view_settings.view_transform = transform
            scene.view_settings.look = look
            break
        except Exception:
            continue
    return scene


def setup_world(color=(0.30, 0.06, 0.04), strength=0.55):
    """Hidden from the camera, but bounces warm red light like the real backdrop would."""
    world = bpy.data.worlds.new("Studio")
    bpy.context.scene.world = world
    try:
        world.use_nodes = True
    except Exception:
        pass
    bg = world.node_tree.nodes.get("Background") or world.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (*color, 1)
    bg.inputs["Strength"].default_value = strength


def add_floor(red=False):
    """Only catches shadows. red=True also makes it brand red where the glaze mirrors it (default: pale grey)."""
    mesh = bpy.data.meshes.new("Floor")
    s = 40.0
    mesh.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    floor = link(bpy.data.objects.new("Floor", mesh))
    floor.is_shadow_catcher = True
    if red:
        mat, bsdf = new_material("Red table")
        bsdf.inputs["Base Color"].default_value = (*POMODORO_TABLE, 1)
        set_input(bsdf, "Roughness", 0.9)
        set_input(bsdf, ["Specular IOR Level", "Specular"], 0.0)
        floor.data.materials.append(mat)
    return floor


def add_area_light(name, location, target, size, energy):
    data = bpy.data.lights.new(name, "AREA")
    data.shape = "DISK"
    data.size = size
    data.energy = energy
    light = link(bpy.data.objects.new(name, data))
    light.location = location
    look_at(light, target)
    return light


def studio_lights(target, scale=1.0):
    """Soft key from top-left, gentle fill from the right, rim light from behind for the ridges."""
    t = Vector(target)
    add_area_light("Key", t + Vector((-1.0, -0.8, 2.6)) * scale, t, 2.2 * scale, 150 * scale ** 2)
    add_area_light("Fill", t + Vector((2.2, -1.6, 1.2)) * scale, t, 2.4 * scale, 22 * scale ** 2)
    add_area_light("Rim", t + Vector((0.8, 1.8, 2.4)) * scale, t, 1.4 * scale, 45 * scale ** 2)


def add_camera(location, target, lens, shift_y=0.0):
    data = bpy.data.cameras.new("Camera")
    data.lens = lens
    data.shift_y = shift_y
    cam = link(bpy.data.objects.new("Camera", data))
    cam.location = location
    look_at(cam, target)
    bpy.context.scene.camera = cam
    bpy.context.view_layer.update()   # so cam.matrix_world is current for projections
    return cam


# ---------------------------------------------------------------------------
# The penne
# ---------------------------------------------------------------------------
def semolina_material():
    mat, bsdf = new_material("Semolina")
    nodes, links = mat.node_tree.nodes, mat.node_tree.links

    coords = nodes.new("ShaderNodeTexCoord")
    speckle = nodes.new("ShaderNodeTexNoise")
    speckle.inputs["Scale"].default_value = 90
    set_input(speckle, "Detail", 2.0)
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[0].color = (*SEMOLINA_DARK, 1)
    ramp.color_ramp.elements[1].position = 0.7
    ramp.color_ramp.elements[1].color = (*SEMOLINA, 1)
    links.new(coords.outputs["Object"], speckle.inputs["Vector"])
    links.new(speckle.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 220
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.035
    set_input(bump, "Distance", 0.0015)
    links.new(coords.outputs["Object"], grain.inputs["Vector"])
    links.new(grain.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    set_input(bsdf, "Roughness", 0.46)
    set_input(bsdf, ["Subsurface Weight", "Subsurface"], 0.22)
    set_input(bsdf, "Subsurface Radius", (1.0, 0.55, 0.25))
    set_input(bsdf, "Subsurface Scale", 0.03)
    set_input(bsdf, ["Specular IOR Level", "Specular"], 0.45)
    return mat


def build_penne(name="Penne", proxy=False):
    """A ridged tube with both ends cut on the same 45-degree bias, all quads.

    proxy=True makes a plain 16-sided version with the same outline, used only for
    physics: colliding thousands of ridge vertices is what makes simulation crawl.
    """
    p = PENNE
    R, A, Ri = p["outer_radius"] * MM, p["ridge_depth"] * MM, p["inner_radius"] * MM
    L, k, ridges = p["line_length"] * MM, p["cut_slope"], p["ridges"]
    around, along = ridges * 10, 16
    if proxy:
        R, A, around, along = R + A, 0.0, 16, 1

    bm = bmesh.new()
    outer = [[None] * around for _ in range(along + 1)]
    inner = [[None] * around for _ in range(along + 1)]
    for j in range(along + 1):
        t = j / along
        for i in range(around):
            th = 2 * math.pi * i / around
            for grid, r in ((outer, R + A * math.cos(ridges * th)), (inner, Ri)):
                x, y = r * math.cos(th), r * math.sin(th)
                # Every side line starts and ends on the two parallel cut planes z = +-L/2 + k*x
                grid[j][i] = bm.verts.new((x, y, -L / 2 + k * x + t * L))

    for j in range(along):
        for i in range(around):
            n = (i + 1) % around
            bm.faces.new((outer[j][i], outer[j][n], outer[j + 1][n], outer[j + 1][i]))
            bm.faces.new((inner[j][i], inner[j + 1][i], inner[j + 1][n], inner[j][n]))
    for i in range(around):
        n = (i + 1) % around
        bm.faces.new((outer[0][i], inner[0][i], inner[0][n], outer[0][n]))
        bm.faces.new((outer[along][i], outer[along][n], inner[along][n], inner[along][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True

    obj = link(bpy.data.objects.new(name, mesh))
    if proxy:
        obj.hide_render = True
        return obj
    bevel = obj.modifiers.new("Soft cut edges", "BEVEL")
    bevel.width = 0.22 * MM
    bevel.segments = 3
    bevel.limit_method = "ANGLE"
    bevel.angle_limit = math.radians(35)
    try:
        bevel.harden_normals = True
    except Exception:
        pass
    obj.data.materials.append(semolina_material())
    return obj


def many_penne(count):
    """`count` penne that share one finished mesh, so hundreds render as fast and as small as a few."""
    if not count:
        return []
    first = build_penne("Penne 1")
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(first.evaluated_get(depsgraph), depsgraph=depsgraph)
    first.modifiers.clear()
    first.data = mesh
    return [first] + [link(bpy.data.objects.new(f"Penne {i}", mesh)) for i in range(2, count + 1)]


def many_colliders(count):
    """The low-poly stand-ins for physics, one per penne."""
    if not count:
        return []
    first = build_penne("Penne collider 1", proxy=True)
    others = [link(bpy.data.objects.new(f"Penne collider {i}", first.data)) for i in range(2, count + 1)]
    for body in others:
        body.hide_render = True
    return [first, *others]


def resting_height():
    return (PENNE["outer_radius"] + PENNE["ridge_depth"]) * MM


# ---------------------------------------------------------------------------
# The plate (Day 1 reel)
# ---------------------------------------------------------------------------
PLATE_RADIUS = 9.0   # cm: an 18 cm side plate, so one penne doesn't look lost


def build_plate(proxy=False):
    """A glazed side plate, red like every other prop. proxy=True: low-poly version for physics."""
    rings, around = (14, 48) if proxy else (70, 160)
    radius = PLATE_RADIUS

    def height(r):
        s = min(max((r / radius * 13.5 - 7.5) / 5.8, 0.0), 1.0)
        return 0.38 + 1.0 * s * s * (3 - 2 * s)

    bm = bmesh.new()
    centre = bm.verts.new((0, 0, height(0) * CM))
    grid = []
    for j in range(1, rings + 1):
        r = radius * j / rings
        grid.append([
            bm.verts.new((r * CM * math.cos(a), r * CM * math.sin(a), height(r) * CM))
            for a in (2 * math.pi * i / around for i in range(around))
        ])
    for i in range(around):
        bm.faces.new((centre, grid[0][i], grid[0][(i + 1) % around]))
    for j in range(rings - 1):
        for i in range(around):
            n = (i + 1) % around
            bm.faces.new((grid[j][i], grid[j + 1][i], grid[j + 1][n], grid[j][n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()

    mesh = bpy.data.meshes.new("Plate")
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    plate = link(bpy.data.objects.new("Plate collider" if proxy else "Plate", mesh))
    if proxy:
        plate.hide_render = True
        thick = plate.modifiers.new("Thickness", "SOLIDIFY")   # a thick collider can't be tunnelled through
        thick.thickness = 0.6 * CM
        thick.offset = -1
        return plate
    solid = plate.modifiers.new("Thickness", "SOLIDIFY")
    solid.thickness = 0.38 * CM
    solid.offset = -1
    solid.use_even_offset = True
    rim = plate.modifiers.new("Soft rim", "BEVEL")
    rim.width = 0.12 * CM
    rim.segments = 3
    rim.limit_method = "ANGLE"

    plate.data.materials.append(red_glaze())
    return plate


def red_glaze():
    mat, bsdf = new_material("Red glaze")
    bsdf.inputs["Base Color"].default_value = (*POMODORO_GLAZE, 1)
    set_input(bsdf, "Roughness", 0.16)
    set_input(bsdf, ["Coat Weight", "Clearcoat"], 0.6)
    set_input(bsdf, ["Coat Roughness", "Clearcoat Roughness"], 0.06)
    return mat


def plate_surface_height():
    return 0.38 * CM


def on_plate(pose):
    x, y, z = pose.translation
    return math.hypot(x, y) < 0.72 and 0.06 < z < 0.6


# ---------------------------------------------------------------------------
# The pasta bowl (when the plate is full)
# ---------------------------------------------------------------------------
# The inside of the bowl from the middle to the rim, as (distance from the middle, height) in cm: 30 cm across.
BOWL_CURVE = [(0, 1.1), (5, 1.15), (8.5, 1.7), (11.5, 3.3), (13.6, 5.6), (14.8, 7.6)]
BOWL_WALL = 0.5      # cm
BOWL_FOOT = 6.0      # cm, radius of the ring it stands on
BOWL_RADIUS, BOWL_HEIGHT = BOWL_CURVE[-1]


def bowl_inside(steps=12):
    """BOWL_CURVE as a smooth line (Catmull-Rom) with `steps` points per stretch."""
    pts = [Vector(p) for p in (BOWL_CURVE[0], *BOWL_CURVE, BOWL_CURVE[-1])]
    line = []
    for a, b, c, d in zip(pts, pts[1:], pts[2:], pts[3:]):
        for k in range(steps):
            t = k / steps
            p = 0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3)
            line.append((max(p.x, 0.0), p.y))
    return line + [BOWL_CURVE[-1]]


def bowl_surface_height(distance):
    """Height of the inside surface (scene units) at a distance from the middle (scene units)."""
    r = distance / CM
    line = bowl_inside()
    for (r0, z0), (r1, z1) in zip(line, line[1:]):
        if r <= r1:
            return (z0 + (z1 - z0) * (r - r0) / max(r1 - r0, 1e-9)) * CM
    return line[-1][1] * CM


def in_bowl(pose):
    """Both ends of the penne are inside the rim, and neither has gone through the wall."""
    middle, axis = pose.translation, pose.to_3x3().col[2].normalized()
    for end in (middle + axis * PENNE["line_length"] / 2 * MM, middle - axis * PENNE["line_length"] / 2 * MM):
        r = math.hypot(end.x, end.y)
        if r > BOWL_RADIUS * CM or end.z < bowl_surface_height(r):
            return False
    return True


def spin(name, outline, around):
    """A closed shape made by turning `outline`, a list of (distance, height) in cm, around the middle."""
    bm = bmesh.new()
    rings = []
    for r, z in outline:
        if r < 1e-6:
            rings.append([bm.verts.new((0, 0, z * CM))])
        else:
            rings.append([bm.verts.new((r * CM * math.cos(a), r * CM * math.sin(a), z * CM))
                          for a in (2 * math.pi * i / around for i in range(around))])
    for low, high in zip(rings, rings[1:]):
        for i in range(around):
            n = (i + 1) % around
            corners = (low[i % len(low)], low[n % len(low)], high[n % len(high)], high[i % len(high)])
            corners = list(dict.fromkeys(corners))      # triangles where a ring is just the middle point
            if len(corners) > 2:
                bm.faces.new(corners)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    return link(bpy.data.objects.new(name, mesh))


def build_bowl(proxy=False):
    """A wide glazed pasta bowl, red like the plate. proxy=True: low-poly version for physics."""
    if proxy:       # solid underneath and around, so nothing can be pushed through
        r, z = BOWL_RADIUS, BOWL_HEIGHT
        collider = spin("Bowl collider", bowl_inside(3) + [(r + 1.5, z - 0.2), (r + 1.5, -0.6), (0, -0.6)], 48)
        collider.hide_render = True
        return collider

    inside = [Vector(p) for p in bowl_inside()]
    outside = []
    for i, p in enumerate(inside):
        along = (inside[min(i + 1, len(inside) - 1)] - inside[max(i - 1, 0)]).normalized()
        outside.append(p + Vector((along.y, -along.x)) * BOWL_WALL)
    # A half circle joins the inside to the outside at the rim.
    centre, up = (inside[-1] + outside[-1]) / 2, (inside[-1] - inside[-2]).normalized()
    rim = [centre + (inside[-1] - centre) * math.cos(a) + up * (BOWL_WALL / 2) * math.sin(a)
           for a in (math.pi * k / 6 for k in range(1, 6))]
    f = BOWL_FOOT
    foot = [Vector(p) for p in ((f, 0.5), (f - 0.1, 0.05), (f - 0.7, 0.02), (f - 0.9, 0.4), (0, 0.45))]
    outline = inside + rim + [p for p in reversed(outside) if p.x > f] + foot
    bowl = spin("Bowl", [tuple(p) for p in outline], 200)
    bowl.data.materials.append(red_glaze())
    return bowl


# How each container is filmed: what the camera looks at (cm above the table), from how high and how far,
# and how far down it sits in the frame. The bowl's back rim lands at the same height as the plate's,
# so captions and name tags fit above both.
FRAMING = {
    "plate": {"height": 0.6, "elevation": 34, "distance": 5.7, "shift": 0.17, "lights": 1.6},
    "bowl": {"height": 3.4, "elevation": 44, "distance": 9.9, "shift": 0.215, "lights": 2.8},
}


def frame_container(container):
    """Camera position, the point it looks at, and its shift."""
    f = FRAMING[container]
    target, elevation = Vector((0, 0, f["height"] * CM)), math.radians(f["elevation"])
    return target + Vector((0, -math.cos(elevation), math.sin(elevation))) * f["distance"], target, f["shift"]


# ---------------------------------------------------------------------------
# Profile picture
# ---------------------------------------------------------------------------
def scene_profile(out_dir, samples, scale, blend):
    size = round(1080 * scale)
    setup_render(size, size, samples)
    setup_world()
    add_floor()

    penne = build_penne()
    # Rising left to right; the near (lower-left) end is rolled so its opening faces the camera.
    yaw, roll = math.radians(212), math.radians(-75)
    penne.matrix_world = (
        Matrix.Translation((0, 0, resting_height()))
        @ Matrix.Rotation(yaw, 4, "Z")
        @ Matrix.Rotation(math.radians(90), 4, "Y")
        @ Matrix.Rotation(roll, 4, "Z")
    )

    target = Vector((0, 0, resting_height()))
    elevation, distance = math.radians(52), 1.45
    add_camera(target + Vector((0, -math.cos(elevation), math.sin(elevation))) * distance, target, lens=85)
    studio_lights(target, scale=0.55)

    scene = bpy.context.scene
    scene.render.filepath = str(Path(out_dir) / "profile.png")
    if blend:
        bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Day 1 reel: one penne drops onto the plate
# ---------------------------------------------------------------------------
def simulate(bodies, plate, floor, frames, asleep=(), release=None, damping=(0.15, 0.45),
             rest=(0.0015, 0.01), landed_below=0.3, tray=None):
    """Run Bullet physics on the low-poly stand-ins.

    Returns (poses, settled): poses[k][f] is body k's pose at frame f + 1, and `settled` is the
    frame where everything has come to rest. Indices in `asleep` start resting until something hits them.
    `release` maps a body index to the frame it is let go; until then it is held where it is.
    `rest` is the (movement, rotation) per frame below which a penne counts as still, once all of them are
    lower than `landed_below`. `plate` is whatever they land in; `tray` is an animated plate they slide off.
    """
    release = release or {}
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    world.time_scale = 0.6                      # a touch of slow motion
    world.substeps_per_frame = 40
    world.solver_iterations = 20
    world.point_cache.frame_start = 1
    world.point_cache.frame_end = frames
    scene.gravity = (0, 0, -9.81 * 10)          # 10x scene needs 10x gravity to fall at real speed

    def add_body(obj, kind, shape, friction, bounce, source="BASE"):
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.rigidbody.object_add(type=kind)
        rb = obj.rigid_body
        rb.collision_shape = shape
        rb.friction = friction
        rb.restitution = bounce
        rb.use_margin = True
        rb.collision_margin = 0.002
        rb.mesh_source = source
        return rb

    for k, body in enumerate(bodies):
        rb = add_body(body, "ACTIVE", "CONVEX_HULL", 0.55, 0.28)
        rb.mass = 0.05
        rb.linear_damping, rb.angular_damping = damping
        rb.use_deactivation = True              # let it come fully to rest instead of rocking forever
        rb.deactivate_linear_velocity = 0.04
        rb.deactivate_angular_velocity = 0.12
        rb.use_start_deactivated = k in set(asleep)
        if k in release:
            rb.kinematic = True
            body.keyframe_insert("rigid_body.kinematic", frame=1)
            rb.kinematic = False
            body.keyframe_insert("rigid_body.kinematic", frame=release[k])
    add_body(plate, "PASSIVE", "MESH", 0.5, 0.3, source="FINAL")
    add_body(floor, "PASSIVE", "BOX", 0.6, 0.2)
    if tray:
        add_body(tray, "PASSIVE", "MESH", 0.5, 0.3, source="FINAL").kinematic = True

    def still(i):
        return all((t[i - 1].translation - t[i].translation).length < rest[0]
                   and t[i - 1].to_quaternion().rotation_difference(t[i].to_quaternion()).angle < rest[1]
                   for t in poses)

    log(f"simulating {len(bodies)} penne")
    poses = [[] for _ in bodies]
    settled, landed, calm = frames, False, 0
    for f in range(1, frames + 1):
        scene.frame_set(f)
        for k, body in enumerate(bodies):
            poses[k].append(body.matrix_world.copy())
        if f % 50 == 0:
            log(f"  frame {f}/{frames}, lowest penne z={min(b.matrix_world.translation.z for b in bodies):.3f}")
        # Once everything is barely creeping for 8 frames in a row, freeze it there: the hold reads cleaner.
        landed = landed or all(t[-1].translation.z < landed_below for t in poses)
        calm = calm + 1 if landed and f > 1 and still(f - 1) else 0
        if calm == 8 and f < frames:
            settled = f - 7
            for t in poses:
                t[settled:] = [t[settled - 1].copy() for _ in range(frames - settled)]
            break

    bpy.ops.rigidbody.world_remove()
    for o in (*bodies, plate, floor, *([tray] if tray else [])):
        bpy.context.view_layer.objects.active = o
        for other in bpy.context.view_layer.objects:
            other.select_set(other == o)
        try:
            bpy.ops.rigidbody.object_remove()
        except Exception:
            pass
    return poses, settled


def find_impacts(tracks, first_frame, most=12):
    """Up to `most` frames (counted from first_frame, starting at 1) where a falling penne suddenly stops."""
    impacts = []
    for track in tracks:
        z = [p.translation.z for p in track]
        for i in range(2, len(z)):
            fall, after = z[i - 1] - z[i - 2], z[i] - z[i - 1]
            if fall < -0.05 and after > 0.4 * fall:
                impacts.append((i + 1, min(1.0, -fall / 0.22)))     # i + 1: Blender frames start at 1
    impacts.sort()
    merged = []
    for frame, strength in impacts:
        if merged and frame - merged[-1][0] <= 2:                    # one sound per contact
            merged[-1] = (merged[-1][0], max(merged[-1][1], strength))
        else:
            merged.append((frame, strength))
    return [{"frame": f - first_frame + 1, "strength": round(s, 2)} for f, s in merged if f >= first_frame][:most]


def bake_keyframes(obj, poses, hidden_until=0):
    """Copy the simulated motion onto the detailed penne as plain keyframes, only where it moves.

    `hidden_until`: a penne still waiting above the frame isn't rendered, so the glaze doesn't mirror it."""
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    obj.rotation_mode = "QUATERNION"
    previous = keyed = None
    keyed_at = 0

    def key(f, loc, rot):
        nonlocal keyed, keyed_at
        obj.location, obj.rotation_quaternion = loc, rot
        obj.keyframe_insert("location", frame=f)
        obj.keyframe_insert("rotation_quaternion", frame=f)
        keyed, keyed_at = (loc, rot), f

    for f, pose in enumerate(poses, start=1):
        loc, rot, _ = pose.decompose()
        if previous is not None and previous[1].dot(rot) < 0:
            rot.negate()                         # keep the rotation from flipping between frames
        if keyed is None:
            key(f, loc, rot)
        elif (loc - keyed[0]).length > 0.0002 or rot.rotation_difference(keyed[1]).angle > 0.001:
            if keyed_at < f - 1:
                key(f - 1, *previous)            # it lay still until here
            key(f, loc, rot)
        previous = (loc, rot)
    if keyed_at < len(poses):
        key(len(poses), *previous)               # end exactly where it came to rest
    if hidden_until > 1:
        for f, hidden in ((1, True), (hidden_until, False)):
            obj.hide_render = hidden
            obj.keyframe_insert("hide_render", frame=f)


def scene_reel(out_dir, samples, scale, blend, sim_frames=150):
    width, height = round(1080 * scale), round(1920 * scale)
    scene = setup_render(width, height, samples)
    scene.render.fps = 30
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.5
    setup_world()
    floor = add_floor()
    plate = build_plate()

    # Plate sits in the lower half of the 3:4 grid crop; the Day 1 text sits above it.
    target = Vector((0, 0, 0.6 * CM))
    elevation, distance = math.radians(34), 5.7
    cam = add_camera(target + Vector((0, -math.cos(elevation), math.sin(elevation))) * distance,
                     target, lens=50, shift_y=0.17)
    studio_lights(target, scale=1.6)

    # Start the penne just above the top of the frame, tilted so one end lands first.
    log("scene built")
    penne = build_penne()
    start = Vector((-0.06, 0.0, 2.0))
    while world_to_camera_view(scene, cam, start).y < 1.08 and start.z < 12:
        start.z += 0.25
    log(f"drop height {start.z:.2f}")
    start_pose = (
        Matrix.Translation(start)
        @ Matrix.Rotation(math.radians(24), 4, "Z")
        @ Matrix.Rotation(math.radians(64), 4, "Y")
        @ Matrix.Rotation(math.radians(20), 4, "X")
    )

    # Physics runs on low-poly stand-ins; the detailed penne just follows the result.
    body, collider = build_penne("Penne collider", proxy=True), build_plate(proxy=True)
    body.matrix_world = start_pose
    tracks, settled = simulate([body], collider, floor, sim_frames)
    poses = tracks[0]
    for helper in (body, collider):
        bpy.data.objects.remove(helper, do_unlink=True)
    bake_keyframes(penne, poses)
    first_visible = next(
        (f for f, pose in enumerate(poses, start=1)
         if world_to_camera_view(scene, cam, pose.translation).y < 1.02),
        1,
    )
    scene.frame_start = max(1, first_visible - 2)
    scene.frame_end = min(sim_frames, settled + 4)
    scene.render.filepath = str(Path(out_dir) / "frames" / "####")
    scene.render.use_overwrite = False      # frames already on disk are skipped, so a stopped render resumes
    if blend:
        bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)

    info = {"frame_start": scene.frame_start, "frame_end": scene.frame_end,
            "settled": settled, "fps": scene.render.fps, "start_height": round(start.z, 2)}
    (Path(out_dir) / "reel.json").write_text(json.dumps(info))
    log(f"rendering {json.dumps(info)}")
    bpy.ops.render.render(animation=True)


# ---------------------------------------------------------------------------
# Later days: new penne land beside the ones already there
# ---------------------------------------------------------------------------
def random_pose(rng, z, radius):
    angle, r = rng.uniform(0, 2 * math.pi), radius * math.sqrt(rng.random())
    return (
        Matrix.Translation((r * math.cos(angle), r * math.sin(angle), z))
        @ Matrix.Rotation(rng.uniform(0, 2 * math.pi), 4, "Z")
        @ Matrix.Rotation(math.radians(rng.uniform(40, 80)), 4, "Y")
        @ Matrix.Rotation(math.radians(rng.uniform(-30, 30)), 4, "X")
    )


def load_day(path):
    """(container, poses) as a day was left. A plain list of poses means the plate, as in the first days."""
    if not path or not Path(path).exists():
        return "plate", []
    day = json.loads(Path(path).read_text())
    container, poses = (day["container"], day["penne"]) if isinstance(day, dict) else ("plate", day)
    return container, [Matrix(rows).to_4x4() for rows in poses]


def save_day(path, container, poses):
    if container == "plate":
        data = json.dumps([[list(row) for row in m] for m in poses])
    else:       # hundreds of penne: 0.001 mm is precise enough, and the last row of a pose is always 0 0 0 1
        data = json.dumps({"container": container, "penne": [[[round(v, 5) for v in row] for row in m[:3]] for m in poses]},
                          separators=(",", ":"))
    Path(path).write_text(data)


def ease(f, start, end):
    """0 before `start`, 1 after `end`, smooth in between."""
    t = min(max((f - start) / (end - start), 0.0), 1.0)
    return t * t * (3 - 2 * t)


# The day the plate is tipped into the bowl, in frames (30 per second, shown 1.5 times faster).
TIP = {
    "camera": (4, 42),      # pulls back from the plate's framing to the bowl's
    "lift": (6, 36),        # the plate goes up and back, its penne riding along
    "bowl": (12, 42),       # the bowl slides in from the right
    "tilt": (40, 92),       # it tilts toward the camera, so every penne stays in view while they slide off
    "leave": (98, 122),     # the empty plate leaves through the top of the frame
    "pour": 118,            # the first new penne is let go
}
TIP_ANGLE = 70              # degrees
TIP_LIP = (0.75, 1.4)       # where the plate's front edge hangs over the bowl: how far back, and how high


def tipping_plate(f):
    """Where the plate is at frame `f` of that day."""
    lip = Vector((0, -PLATE_RADIUS * CM, 1.38 * CM))
    angle = Matrix.Rotation(math.radians(TIP_ANGLE) * ease(f, *TIP["tilt"]), 4, "X")
    over = Vector((0, *TIP_LIP)) - angle @ lip
    away = Vector((0, 1.0, 4.0)) * ease(f, *TIP["leave"])
    return Matrix.Translation(over * ease(f, *TIP["lift"]) + away) @ angle


def key_matrix(obj, matrix, frame):
    obj.rotation_mode = "QUATERNION"
    loc, rot, _ = matrix.decompose()
    if frame > 1 and obj.rotation_quaternion.dot(rot) < 0:
        rot.negate()
    obj.location, obj.rotation_quaternion = loc, rot
    obj.keyframe_insert("location", frame=frame)
    obj.keyframe_insert("rotation_quaternion", frame=frame)


def queue_pour(rng, bodies, top, first):
    """New penne: each waits out of the way, moves to just above the frame, and is let go there.

    So they all fall from the same height, however many there are: one after another on a normal day, a pour on a
    big one (120 frames for up to about 190, 220 frames for 350). No two ever touch before they are let go, which
    would knock them sideways. Returns {position in `bodies`: frame let go}.
    """
    # Places to be let go, as (distance from the middle, angle in turns). At least a penne's length apart.
    few = [(None, 2 * k / 5) for k in range(5)]                     # None: a random distance, for a natural spread
    many = [(0.0, 0.0), *((0.48, k / 5) for k in range(5)), *((0.97, k / 10) for k in range(10))]
    clear = 10                                                      # frames until a place is free again
    gap = max(clear / len(many), min(6.0, 120 / max(len(bodies) - 1, 1)))
    places = few if gap * len(few) >= clear else [many[7 * k % len(many)] for k in range(len(many))]
    turn = rng.random()
    release = {}
    for j, body in enumerate(bodies):
        distance, angle = places[j % len(places)]
        distance = rng.uniform(0.26, 0.5) if distance is None else distance
        angle = 2 * math.pi * (angle + turn)
        spot = Vector((distance * math.cos(angle), distance * math.sin(angle), top))
        body.animation_data_clear()
        body.rotation_mode = "XYZ"
        body.matrix_world = Matrix.Translation(spot) @ random_pose(rng, 0, 0).to_3x3().to_4x4()
        release[j] = first + 4 + round(gap * j)
        waiting, arrives = spot + Vector((0, 0, 3)), release[j] - 3
        for f, place in ((1, waiting), (arrives - 1, waiting), (arrives, spot)):    # holds still, then moves in one frame
            if f >= 1:
                body.location = place
                body.keyframe_insert("location", frame=f)
    return release


def scene_drop(out_dir, samples, scale, blend, existing, new, seed, poses_in, poses_out, sim_frames=240,
               scene_only=False, move=False):
    """`existing` penne already rest where the day before left them; `new` ones fall in, one after another.

    move=True: the plate is first tipped into the bowl, and the new ones follow. Later days stay in the bowl.
    With new=0 nothing falls: it makes a single still frame of the penne as they were left.
    """
    before, known = load_day(poses_in)
    known = known[:existing]
    if move and before != "plate":
        raise SystemExit("The penne are already in the bowl, so there's no plate to tip.")
    container = "bowl" if move else before
    if (move or container == "bowl") and len(known) < existing:
        raise SystemExit(f"Need the resting poses of all {existing} penne; found {len(known)}.")
    holds = in_bowl if container == "bowl" else on_plate

    width, height = round(1080 * scale), round(1920 * scale)
    scene = setup_render(width, height, samples)
    scene.render.fps = 30
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.5
    setup_world()
    floor = add_floor(red=container == "bowl")
    plate = build_plate() if container == "plate" or move else None
    bowl = build_bowl() if container == "bowl" else None

    # The same framing every day (Day 1's for the plate), so the container never jumps between posts.
    position, target, shift = frame_container(container)
    cam = add_camera(position, target, lens=50, shift_y=shift)
    studio_lights(target, scale=FRAMING[container]["lights"])

    top = 2.0
    while world_to_camera_view(scene, cam, Vector((0, 0, top))).y < 1.08 and top < 12:
        top += 0.25
    log(f"scene built; penne enter above z={top:.2f}")

    total = existing + new
    penne, bodies = many_penne(total), many_colliders(total)
    collider = build_bowl(proxy=True) if container == "bowl" else build_plate(proxy=True)
    tray = build_plate(proxy=True) if move else None
    if move:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
        for f in range(1, TIP["leave"][1] + 1):
            for obj in (plate, tray):
                key_matrix(obj, tipping_plate(f), f)
            bowl.location.x = 4.6 * (1 - ease(f, *TIP["bowl"]))
            bowl.keyframe_insert("location", frame=f)

    release, queued = {}, container == "bowl" or new > 7     # 8 or more at once wouldn't stay on the plate the old way
    if not new and not move:
        if len(known) < existing:
            raise SystemExit(f"Need the resting poses of all {existing} penne; found {len(known)}.")
        tracks, settled, sim_frames = [[pose] for pose in known], 1, 1
    for attempt in range(40 if new or move else 0):
        rng = random.Random(seed * 1000 + attempt)
        rest = list(known)
        if len(rest) < existing:            # penne we have no resting pose for: drop them gently first
            for body, pose in zip(bodies, rest):
                body.matrix_world = pose
            for i, body in enumerate(bodies[len(rest):existing]):
                body.matrix_world = random_pose(rng, 0.5 + 0.4 * i, 0.3)
            pre, _ = simulate(bodies[:existing], collider, floor, 150, asleep=range(len(rest)),
                              damping=(0.3, 0.7))
            rest = [track[-1] for track in pre]

        for body, pose in zip(bodies[:existing], rest):
            body.matrix_world = pose
        release, landed_below, damping = {}, 0.3, (0.3, 0.7)
        if not queued:
            # New penne wait stacked above the frame and are let go one after another.
            for j, body in enumerate(bodies[existing:]):
                body.animation_data_clear()
                body.matrix_world = random_pose(rng, top + 0.6 * j, 0.25)
                release[existing + j] = 2 + 6 * j
        else:
            poured = queue_pour(rng, bodies[existing:], top, TIP["pour"] if move else 1)
            release = {existing + j: f for j, f in poured.items()}
            sim_frames = max([TIP["leave"][1] if move else 0, *release.values()]) + (100 if container == "bowl" else 150)
        if container == "bowl":
            landed_below, damping = BOWL_HEIGHT * CM + 0.4, (0.3, 0.95)     # they'd roll back and forth in it for long
        if move:                            # the penne ride on the plate until it starts to tilt
            bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
            let_go = TIP["tilt"][0] - rng.randrange(3)
            for i, (body, pose) in enumerate(zip(bodies, rest)):
                body.animation_data_clear()
                for f in range(1, let_go + 1):
                    key_matrix(body, tipping_plate(f) @ pose, f)
                release[i] = let_go
        tracks, settled = simulate(bodies, collider, floor, sim_frames, asleep=() if move else range(existing),
                                   release=release, damping=damping, rest=(0.0025, 0.04),
                                   landed_below=landed_below, tray=tray)
        lost = sum(not holds(track[-1]) for track in tracks)
        if container == "bowl" and settled == sim_frames and not lost:      # each extra second costs 10 minutes of rendering
            log(f"attempt {attempt + 1}: still rolling after {sim_frames} frames, trying again")
            continue
        if not lost:
            log(f"attempt {attempt + 1}: all {total} penne {'in the bowl' if container == 'bowl' else 'on the plate'}")
            break
        log(f"attempt {attempt + 1}: {lost} left the {container}, trying again")
    else:
        if new or move:
            raise SystemExit(f"Could not get every penne to stay {'in the bowl' if container == 'bowl' else 'on the plate'}; "
                             "try another --seed" + ("." if container == "bowl" else ", or --move to tip them into the bowl."))

    if not len(tracks) == len(penne) == total:
        raise SystemExit(f"{len(penne)} penne in the scene instead of {total}.")
    final_poses = [track[-1] for track in tracks]
    if poses_out:
        save_day(poses_out, container, final_poses)
    for helper in (*bodies, collider, *([tray] if tray else [])):
        bpy.data.objects.remove(helper, do_unlink=True)
    for i, (obj, track) in enumerate(zip(penne, tracks)):
        bake_keyframes(obj, track, hidden_until=release[i] - 3 if queued and i >= existing else 0)

    if move:
        far = frame_container("bowl")
        near = frame_container("plate")
        bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
        for f in range(1, TIP["camera"][1] + 1):
            t = ease(f, *TIP["camera"])
            cam.location = near[0].lerp(far[0], t)
            look_at(cam, near[1].lerp(far[1], t))
            cam.data.shift_y = near[2] + (far[2] - near[2]) * t
            for owner, path in ((cam, "location"), (cam, "rotation_euler"), (cam.data, "shift_y")):
                owner.keyframe_insert(path, frame=f)
        first_visible = 1
    else:
        visible = lambda pose: world_to_camera_view(scene, cam, pose.translation).y < 1.02
        first_visible = next((f for f in range(1, sim_frames + 1)
                              if any(visible(t[f - 1]) for t in tracks[existing:])), 1)
    scene.frame_start = max(1, first_visible - 2)
    scene.frame_end = min(sim_frames, settled + 4)
    impacts = find_impacts(tracks if move else tracks[existing:], scene.frame_start, 40 if container == "bowl" else 12)
    frames_dir = Path(out_dir) / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    (frames_dir / "impacts.json").write_text(json.dumps(impacts))
    scene.render.filepath = str(frames_dir / "####")
    scene.render.use_overwrite = False      # frames already on disk are skipped, so a stopped render resumes
    if blend:
        bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)

    info = {"frame_start": scene.frame_start, "frame_end": scene.frame_end, "settled": settled,
            "fps": scene.render.fps, "existing": existing, "new": new, "impacts": impacts}
    if container != "plate":
        info.update(container=container, move=move)
    (Path(out_dir) / "reel.json").write_text(json.dumps(info))
    if scene_only:                          # tools/render_frames.py renders the saved scene, e.g. on several machines
        log(f"scene ready {json.dumps(info)}")
        return
    log(f"rendering {json.dumps(info)}")
    bpy.ops.render.render(animation=True)


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("shot", choices=["profile", "reel", "drop"])
    parser.add_argument("out_dir")
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--scale", type=float, default=1.0, help="resolution multiplier for quick tests")
    parser.add_argument("--blend", default="", help="also save the scene as a .blend file")
    parser.add_argument("--existing", type=int, default=0, help="drop: penne already on the plate")
    parser.add_argument("--new", type=int, default=1, help="drop: penne that fall in")
    parser.add_argument("--seed", type=int, default=1, help="drop: changes where they land")
    parser.add_argument("--poses-in", default="", help="drop: JSON of resting poses from the previous day")
    parser.add_argument("--poses-out", default="", help="drop: where to save the final resting poses")
    parser.add_argument("--move", action="store_true", help="drop: tip the full plate into the bowl first")
    parser.add_argument("--scene-only", action="store_true", help="drop: save the scene and stop before rendering")
    args = parser.parse_args(argv)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    Path(args.out_dir).mkdir(parents=True, exist_ok=True)
    if args.shot == "profile":
        scene_profile(args.out_dir, args.samples, args.scale, args.blend)
    elif args.shot == "reel":
        scene_reel(args.out_dir, args.samples, args.scale, args.blend)
    else:
        scene_drop(args.out_dir, args.samples, args.scale, args.blend, args.existing, args.new,
                   args.seed, args.poses_in, args.poses_out, scene_only=args.scene_only, move=args.move)
