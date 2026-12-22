"""Build the film's set in Blender and render its shots.

Run: blender -b --factory-startup -P scene.py -- --tex DIR --out DIR --shots all|a,b [--preview] [--still]
One Blender unit is 100 mm of the set, and the camera is scaled to match, so
focus falls off as it would on a real table top.
"""

import argparse
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

MM = 0.01
STRIP_W, PITCH = 35 * MM, 14.25 * MM
FPS = 24
FILM_Z = 0.0215


def args():
    p = argparse.ArgumentParser()
    p.add_argument("--tex", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--shots", default="all")
    p.add_argument("--preview", action="store_true")
    p.add_argument(
        "--still", action="store_true", help="render only the middle frame of each shot"
    )
    p.add_argument("--frames", default="", help="frame numbers to render, for one shot")
    p.add_argument("--size", default="")
    p.add_argument("--samples", type=int, default=0)
    p.add_argument(
        "--tweak",
        default="",
        help="name=value pairs, comma separated, to try a setting",
    )
    return p.parse_args(sys.argv[sys.argv.index("--") + 1 :])


A = args()
TW = {k: float(v) for k, v in (kv.split("=") for kv in A.tweak.split(",") if kv)}
S = bpy.context.scene


# ---------- materials ----------


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, m.node_tree.nodes, m.node_tree.links


def image(path, colorspace="sRGB"):
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


_film = {}
REVEAL = []


def film_mat(tex, reveal=None):
    """Film seen against light: the picture tints what shines through; holes are clear."""
    key = (tex, reveal is not None)
    if key in _film:
        return _film[key]
    m, n, links = new_mat("film-" + Path(tex).stem + ("-reveal" if reveal else ""))
    out = n.new("ShaderNodeOutputMaterial")
    t = n.new("ShaderNodeTexImage")
    t.image = image(A.tex / tex)
    t.extension = "EXTEND"
    colour = t.outputs["Color"]
    alpha = t.outputs["Alpha"]
    if reveal:
        # Frames past the reveal value keep the blank strip's picture.
        t2 = n.new("ShaderNodeTexImage")
        t2.image = image(A.tex / reveal)
        t2.extension = "EXTEND"
        uv = n.new("ShaderNodeTexCoord")
        sep = n.new("ShaderNodeSeparateXYZ")
        links.new(uv.outputs["UV"], sep.inputs[0])
        val = n.new("ShaderNodeValue")
        val.name = "reveal"
        val.outputs[0].default_value = 1
        REVEAL.append(val)
        # v runs up the strip; frame 0 is at the top.
        inv = n.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1
        links.new(sep.outputs["Y"], inv.inputs[1])
        cmp_ = n.new("ShaderNodeMath")
        cmp_.operation = "LESS_THAN"
        links.new(inv.outputs[0], cmp_.inputs[0])
        links.new(val.outputs[0], cmp_.inputs[1])
        mix = n.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        links.new(cmp_.outputs[0], mix.inputs[0])
        links.new(t2.outputs["Color"], mix.inputs[6])
        links.new(t.outputs["Color"], mix.inputs[7])
        colour = mix.outputs[2]
    tr = n.new("ShaderNodeBsdfTransparent")
    links.new(colour, tr.inputs["Color"])
    gl = n.new("ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = 0.14
    gl.inputs["Color"].default_value = (0.9, 0.9, 0.9, 1)
    # A diffuse layer so film off the light still reads as a dark picture.
    df = n.new("ShaderNodeBsdfDiffuse")
    dim = n.new("ShaderNodeMix")
    dim.data_type = "RGBA"
    dim.blend_type = "MULTIPLY"
    dim.inputs[0].default_value = 1
    links.new(colour, dim.inputs[6])
    dim.inputs[7].default_value = (0.5, 0.5, 0.5, 1)
    links.new(dim.outputs[2], df.inputs["Color"])
    body = n.new("ShaderNodeMixShader")
    body.inputs[0].default_value = 0.22
    links.new(tr.outputs[0], body.inputs[1])
    links.new(df.outputs[0], body.inputs[2])
    fres = n.new("ShaderNodeLayerWeight")
    fres.inputs["Blend"].default_value = 0.12
    surf = n.new("ShaderNodeMixShader")
    links.new(fres.outputs["Fresnel"], surf.inputs[0])
    links.new(body.outputs[0], surf.inputs[1])
    links.new(gl.outputs[0], surf.inputs[2])
    clear = n.new("ShaderNodeBsdfTransparent")
    hole = n.new("ShaderNodeMixShader")
    links.new(alpha, hole.inputs[0])
    links.new(clear.outputs[0], hole.inputs[1])
    links.new(surf.outputs[0], hole.inputs[2])
    links.new(hole.outputs[0], out.inputs["Surface"])
    _film[key] = m
    return m


def principled(name, colour, rough=0.5, metal=0.0, coat=0.0):
    m, n, links = new_mat(name)
    out = n.new("ShaderNodeOutputMaterial")
    b = n.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    links.new(b.outputs[0], out.inputs["Surface"])
    return m, n, links, b


def paper_mat(name, colour, tex=None, bump=None, grain=0.012, rough=0.82):
    m, n, links, b = principled(name, colour, rough)
    b.inputs["Sheen Weight"].default_value = 0.2
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 900
    noise.inputs["Detail"].default_value = 6
    fibre = n.new("ShaderNodeBump")
    fibre.inputs["Strength"].default_value = 0.12
    fibre.inputs["Distance"].default_value = grain
    links.new(noise.outputs["Fac"], fibre.inputs["Height"])
    normal = fibre.outputs[0]
    # Slow mottling so a sheet is not one even tone.
    cloud = n.new("ShaderNodeTexNoise")
    cloud.inputs["Scale"].default_value = 2.2
    cloud.inputs["Detail"].default_value = 4
    ramp = n.new("ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value = 0.9
    ramp.inputs["To Max"].default_value = 1.04
    links.new(cloud.outputs["Fac"], ramp.inputs["Value"])
    mul = n.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs[0].default_value = 1
    if tex:
        t = n.new("ShaderNodeTexImage")
        t.image = image(A.tex / tex)
        links.new(t.outputs["Color"], mul.inputs[6])
    else:
        mul.inputs[6].default_value = (*colour, 1)
    links.new(ramp.outputs[0], mul.inputs[7])
    links.new(mul.outputs[2], b.inputs["Base Color"])
    if bump:
        t2 = n.new("ShaderNodeTexImage")
        t2.image = image(A.tex / bump, "Non-Color")
        press = n.new("ShaderNodeBump")
        press.inputs["Strength"].default_value = 0.6
        press.inputs["Distance"].default_value = 0.004
        links.new(t2.outputs["Color"], press.inputs["Height"])
        links.new(fibre.outputs[0], press.inputs["Normal"])
        normal = press.outputs[0]
    links.new(normal, b.inputs["Normal"])
    return m


def desk_mat():
    m, n, links, b = principled("desk", (0.014, 0.014, 0.016), 0.45)
    grain = n.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 60
    grain.inputs["Detail"].default_value = 8
    rr = n.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value = 0.34
    rr.inputs["To Max"].default_value = 0.6
    links.new(grain.outputs["Fac"], rr.inputs["Value"])
    links.new(rr.outputs[0], b.inputs["Roughness"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.01
    links.new(grain.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs[0], b.inputs["Normal"])
    return m


def rule_mat():
    m, n, links, b = principled("steel", (0.62, 0.63, 0.65), 0.3, 1.0)
    t = n.new("ShaderNodeTexImage")
    t.image = image(A.tex / "rule.png", "Non-Color")
    mix = n.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    links.new(t.outputs["Color"], mix.inputs[0])
    mix.inputs[6].default_value = (0.62, 0.63, 0.65, 1)
    mix.inputs[7].default_value = (0.02, 0.02, 0.02, 1)
    links.new(mix.outputs[2], b.inputs["Base Color"])
    # Fine streaks along the rule's length, as brushed steel has.
    streak = n.new("ShaderNodeTexNoise")
    streak.inputs["Scale"].default_value = 3
    coord = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1, 300, 300)
    links.new(coord.outputs["Object"], mp.inputs[0])
    links.new(mp.outputs[0], streak.inputs[0])
    rr = n.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value = 0.22
    rr.inputs["To Max"].default_value = 0.42
    links.new(streak.outputs["Fac"], rr.inputs["Value"])
    links.new(rr.outputs[0], b.inputs["Roughness"])
    return m


def glow_mat(name, strength):
    """A light table: brightest in the middle, falling off toward its edges."""
    m, n, links = new_mat(name)
    out = n.new("ShaderNodeOutputMaterial")
    e = n.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (1.0, 0.955, 0.89, 1)
    coord = n.new("ShaderNodeTexCoord")
    length = n.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    links.new(coord.outputs["Object"], length.inputs[0])
    fall = n.new("ShaderNodeMapRange")
    fall.inputs["From Max"].default_value = 2.6
    fall.inputs["To Min"].default_value = strength
    fall.inputs["To Max"].default_value = strength * 0.55
    links.new(length.outputs["Value"], fall.inputs["Value"])
    links.new(fall.outputs[0], e.inputs["Strength"])
    links.new(e.outputs[0], out.inputs["Surface"])
    return m


def glass_mat(name, ior=1.5, rough=0.0, colour=(1, 1, 1)):
    m, n, links = new_mat(name)
    out = n.new("ShaderNodeOutputMaterial")
    g = n.new("ShaderNodeBsdfGlass")
    g.inputs["IOR"].default_value = ior
    g.inputs["Roughness"].default_value = rough
    g.inputs["Color"].default_value = (*colour, 1)
    links.new(g.outputs[0], out.inputs["Surface"])
    return m


# ---------- objects ----------


def into(o, coll):
    for c in list(o.users_collection):
        c.objects.unlink(o)
    coll.objects.link(o)
    return o


def sheet(name, w, h, loc, mat, coll, rot=0.0, curl=0.0, lift=0.0, nx=1, ny=1):
    """A w by h sheet lying on the desk; curl raises its long edges, lift its ends."""
    mesh = bpy.data.meshes.new(name)
    verts, faces, uvs = [], [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            u, v = i / nx, j / ny
            a, b = 2 * u - 1, 2 * v - 1
            z = curl * a * a + lift * (max(0.0, abs(b) - 0.75) * 4) ** 2
            verts.append(((u - 0.5) * w, (v - 0.5) * h, z))
            uvs.append((u, v))
    for j in range(ny):
        for i in range(nx):
            k = j * (nx + 1) + i
            faces.append((k, k + 1, k + nx + 2, k + nx + 1))
    mesh.from_pydata(verts, [], faces)
    layer = mesh.uv_layers.new()
    for loop in mesh.loops:
        layer.data[loop.index].uv = uvs[loop.vertex_index]
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.materials.append(mat)
    o = bpy.data.objects.new(name, mesh)
    o.location = loc
    o.rotation_euler = (0, 0, rot)
    coll.objects.link(o)
    return o


def strip(
    name,
    tex,
    frames,
    xy,
    coll,
    rot=0.0,
    z=FILM_Z,
    reveal=None,
    curl=None,
    lift=None,
    width=STRIP_W,
    length=None,
):
    curl = random.uniform(0.002, 0.005) if curl is None else curl
    lift = random.uniform(0.0, 0.012) if lift is None else lift
    return sheet(
        name,
        width,
        length or PITCH * frames,
        (xy[0], xy[1], z),
        film_mat(tex, reveal),
        coll,
        rot,
        curl,
        lift,
        8,
        frames * 6,
    )


def box(name, size, loc, mat, coll, bevel=0.0, rot=(0, 0, 0), uv_top=False):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    o.location = loc
    o.rotation_euler = rot
    if uv_top:
        # Map the top face to the whole image; the cube's own map would repeat it.
        uv = o.data.uv_layers.active.data
        for poly in o.data.polygons:
            for li in poly.loop_indices:
                v = o.data.vertices[o.data.loops[li].vertex_index].co
                uv[li].uv = (
                    (v.x / size[0] + 0.5, v.y / size[1] + 0.5)
                    if poly.normal.z > 0.9
                    else (0.5, 0.02)
                )
    if bevel:
        mod = o.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 4
        mod.limit_method = "ANGLE"
        for p in o.data.polygons:
            p.use_smooth = True
    o.data.materials.append(mat)
    return into(o, coll)


def card(
    name,
    tex,
    bump,
    loc,
    coll,
    rot=0.0,
    colour=(0.9, 0.87, 0.8),
    size=(100 * MM, 62 * MM),
):
    """A card of thick stock with rounded corners."""
    mat = paper_mat("stock-" + name, colour, tex, bump, grain=0.006, rough=0.7)
    bpy.ops.mesh.primitive_plane_add(size=1)
    o = bpy.context.object
    o.name = name
    o.scale = (size[0], size[1], 1)
    bpy.ops.object.transform_apply(scale=True)
    # Round the corners in the flat, then give the stock its thickness.
    bev = o.modifiers.new("corner", "BEVEL")
    bev.affect = "VERTICES"
    bev.width = 3.2 * MM
    bev.segments = 8
    sol = o.modifiers.new("thick", "SOLIDIFY")
    sol.thickness = 0.9 * MM
    sol.offset = 1
    o.location = loc
    o.rotation_euler = (0, 0, rot)
    o.data.materials.append(mat)
    return into(o, coll)


def tube(
    name,
    r,
    depth,
    loc,
    mat,
    coll,
    verts=64,
    rot=(0, 0, 0),
    r2=None,
    caps=False,
    wall=0.0,
):
    fill = "NGON" if caps else "NOTHING"
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=verts, radius=r, depth=depth, end_fill_type=fill
        )
    else:
        bpy.ops.mesh.primitive_cone_add(
            vertices=verts, radius1=r, radius2=r2, depth=depth, end_fill_type=fill
        )
    o = bpy.context.object
    o.name = name
    o.location = loc
    o.rotation_euler = rot
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = len(p.vertices) == 4 and verts > 8
    if wall:
        sol = o.modifiers.new("thick", "SOLIDIFY")
        sol.thickness = wall
    return into(o, coll)


def group(name, loc, coll, parts, rot=0.0):
    """Parent parts, built around the origin, to one handle placed at loc."""
    e = bpy.data.objects.new(name, None)
    coll.objects.link(e)
    for p in parts:
        p.parent = e
    e.location = loc
    e.rotation_euler = (0, 0, rot)
    return e


def loupe(name, loc, coll):
    """A stand loupe: a clear skirt, a black barrel and one thick lens."""
    black = principled("loupe-black", (0.012, 0.012, 0.014), 0.36, 1.0)[0]
    parts = [
        tube(
            name + "-skirt",
            0.25,
            0.26,
            (0, 0, 0.13),
            glass_mat("acrylic", 1.49, 0.04, (0.95, 0.98, 1.0)),
            coll,
            wall=0.018,
        ),
        tube(
            name + "-barrel", 0.25, 0.2, (0, 0, 0.36), black, coll, r2=0.215, wall=0.03
        ),
        tube(name + "-ring", 0.232, 0.045, (0, 0, 0.47), black, coll, wall=0.03),
    ]
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=0.205)
    lens = bpy.context.object
    lens.name = name + "-lens"
    lens.scale = (1, 1, 0.34)
    lens.location = (0, 0, 0.4)
    lens.data.materials.append(glass_mat("lens", 1.52))
    for p in lens.data.polygons:
        p.use_smooth = True
    parts.append(into(lens, coll))
    return group(name, loc, coll, parts)


def pencil(name, tip, heading, coll):
    """A pencil lying on the desk with its point at tip, aimed along heading (degrees)."""
    r = 0.036
    lacquer = principled("lacquer", (0.62, 0.075, 0.03), 0.22, 0.0, 0.6)[0]
    wood = principled("wood", (0.72, 0.52, 0.34), 0.7)[0]
    lead = principled("lead", (0.03, 0.03, 0.035), 0.35, 0.6)[0]
    side = (0, math.pi / 2, 0)
    parts = [
        tube(
            name + "-body",
            r,
            1.5,
            (-0.935, 0, 0),
            lacquer,
            coll,
            verts=6,
            rot=side,
            caps=True,
        ),
        tube(
            name + "-cone",
            r,
            0.14,
            (-0.115, 0, 0),
            wood,
            coll,
            verts=32,
            rot=side,
            r2=0.011,
            caps=True,
        ),
        tube(
            name + "-tip",
            0.011,
            0.045,
            (-0.0225, 0, 0),
            lead,
            coll,
            verts=24,
            rot=side,
            r2=0.002,
            caps=True,
        ),
    ]
    return group(name, (tip[0], tip[1], tip[2] + r), coll, parts, math.radians(heading))


def steel_rule(name, loc, coll, rot=0.0):
    return box(
        name,
        (150 * MM, 15 * MM, 0.6 * MM),
        (loc[0], loc[1], loc[2] + 0.3 * MM),
        RULE,
        coll,
        rot=(0, 0, rot),
        uv_top=True,
    )


def area(name, size, colour, spread=None):
    d = bpy.data.lights.new(name, "AREA")
    d.shape = "RECTANGLE"
    d.size, d.size_y = size
    d.color = colour
    d.energy = 0
    if spread:
        d.spread = spread
    o = bpy.data.objects.new(name, d)
    C["common"].objects.link(o)
    return o


def aim(o, loc, target):
    o.location = loc
    o.rotation_euler = (
        (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    )


# ---------- the set ----------

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)

C = {}
for name in ["common", "light", "paper", "draw", "cards", "newlight", "mask", "build"]:
    C[name] = bpy.data.collections.new(name)
    S.collection.children.link(C[name])

random.seed(4)
RULE = rule_mat()
sheet("desk", 80, 80, (0, 0, -0.001), desk_mat(), C["common"])
OLD = ["strip-old-a.png", "strip-old-b.png", "strip-old-c.png"]
COL = STRIP_W + 0.035


def lightbox(cx, cy, w, h, coll, strength=7.0):
    o = sheet(
        "glow-" + coll.name,
        w,
        h,
        (cx, cy, 0.02),
        glow_mat("glow-" + coll.name, strength),
        coll,
    )
    bezel = principled("bezel-" + coll.name, (0.03, 0.03, 0.032), 0.35, 1.0)[0]
    t = 0.14
    for dx, dy, sx, sy in [
        (0, h / 2 + t / 2, w + 2 * t, t),
        (0, -h / 2 - t / 2, w + 2 * t, t),
        (w / 2 + t / 2, 0, t, h),
        (-w / 2 - t / 2, 0, t, h),
    ]:
        box(
            "bezel", (sx, sy, 0.05), (cx + dx, cy + dy, 0.016), bezel, coll, bevel=0.008
        )
    return o


# Stage A: the old film on a light table. The hero frame sits at the origin.
lightbox(0, 0, 4.3, 3.06, C["light"])
HERO_Y = 0.5 * PITCH  # puts frame 5 of 10, counted from the top, on the origin
strip("hero", "strip-hero.png", 10, (0, HERO_Y), C["light"], curl=0.0012, lift=0.003)
strip(
    "hero-above",
    "strip-old-b.png",
    3,
    (0.004, 1.06),
    C["light"],
    rot=0.01,
    length=PITCH * 3,
)
strip(
    "hero-below",
    "strip-old-a.png",
    3,
    (-0.003, -0.92),
    C["light"],
    rot=-0.012,
    length=PITCH * 3,
)
k = 0
for c in range(-5, 6):
    if c == 0:
        continue
    for row in (1, -1):
        k += 1
        if (c, row) == (2, -1):
            # Two optical sound tracks take this place.
            for s_ in (-1, 1):
                strip(
                    f"sound-a{s_}",
                    "sound-old.png",
                    10,
                    (c * COL + s_ * 0.095, -0.755),
                    C["light"],
                    width=16 * MM,
                    length=1.5,
                    curl=0.001,
                    lift=0.002,
                )
            continue
        strip(
            f"old-{k}",
            OLD[k % 3],
            10,
            (
                c * COL + random.uniform(-0.008, 0.008),
                row * 0.755 + random.uniform(-0.02, 0.02),
            ),
            C["light"],
            rot=random.uniform(-0.007, 0.007),
            z=FILM_Z + 0.0002 * (k % 3),
        )
LOUPE_A = loupe("loupe-a", (4 * COL, -0.62, FILM_Z + 0.004), C["light"])
RULE_A = steel_rule(
    "rule-a", (-2 * COL + COL / 2, 0.62, FILM_Z + 0.006), C["light"], rot=math.pi / 2
)
pencil("pencil-a", (1.6, -1.95, 0.0), 8, C["light"])

# Stage B: the parts laid out on pale paper.
PX, PY = 14.0, 0.0
CREAM = paper_mat("cream", (0.80, 0.765, 0.67))


def flat_lay(cx, cy, coll):
    """The old film cut into its shots and laid out in rows, with its sound and its colours."""
    pics = ["hero", "lamp", "waves", "desk"]
    objs = []
    k = 0
    for r in range(2):
        for c in range(4):
            o = strip(
                f"old-piece-{k}",
                f"piece-old-{pics[(k + r) % len(pics)]}.png",
                3,
                (cx - 1.9 + c * 0.52, cy + 0.42 - r * 0.62),
                coll,
                z=0.003,
                curl=0.004,
                lift=0.005,
            )
            objs.append(o)
            k += 1
    snd = strip(
        "old-sound",
        "sound-old.png",
        10,
        (cx - 1.12, cy - 0.98),
        coll,
        rot=math.pi / 2,
        z=0.003,
        width=16 * MM,
        length=1.5,
        curl=0.002,
        lift=0.004,
    )
    objs.append(snd)
    chips = [
        (0.07, 0.19, 0.21),
        (0.75, 0.38, 0.1),
        (0.02, 0.05, 0.07),
        (0.78, 0.72, 0.6),
        (0.3, 0.42, 0.42),
        (0.5, 0.2, 0.08),
    ]
    for i, col in enumerate(chips):
        m = principled(f"chip-old-{i}", col, 0.55)[0]
        objs.append(
            box(
                f"old-chip-{i}",
                (0.2, 0.2, 0.012),
                (cx + 0.5 + (i % 3) * 0.27, cy + 0.36 - (i // 3) * 0.27, 0.008),
                m,
                coll,
                bevel=0.004,
            )
        )
    return objs


sheet("mat", 9.0, 6.0, (PX, PY, 0.001), CREAM, C["paper"])
LAY = flat_lay(PX, PY, C["paper"])
steel_rule("rule-b", (PX - 1.12, PY - 1.2, 0.002), C["paper"])
loupe("loupe-b", (PX + 1.78, PY + 0.28, 0.002), C["paper"])
pencil("pencil-b", (PX + 0.42, PY - 0.62, 0.002), 158, C["paper"])

# Stage C: the measured drawing.
DX, DY = 28.0, 0.0
sheet("mat-draw", 9.0, 6.0, (DX, DY, 0.001), CREAM, C["draw"])
sheet(
    "drawing",
    4.2,
    2.97,
    (DX, DY, 0.003),
    paper_mat("sheet", (0.93, 0.92, 0.88), "drawing.png", grain=0.008),
    C["draw"],
)
steel_rule("rule-c", (DX - 0.9, DY - 1.66, 0.002), C["draw"])
PENCIL_TIP = (DX - 0.48, DY + 0.9, 0.003)
pencil("pencil-c", PENCIL_TIP, 150, C["draw"])
strip(
    "draw-piece",
    "piece-old-hero.png",
    3,
    (DX - 2.42, DY + 1.1),
    C["draw"],
    rot=math.radians(4),
    z=0.004,
    curl=0.004,
    lift=0.005,
)

# Stage D: the cards in a dark studio.
KX, KY = -14.0, 0.0
STOCK_COL = {
    "cream": (0.84, 0.80, 0.70),
    "graphite": (0.05, 0.052, 0.058),
    "sage": (0.38, 0.45, 0.35),
    "vermilion": (0.60, 0.09, 0.04),
}
CARDS = {
    s_: card(
        "card-" + s_,
        f"card-{s_}.png",
        f"card-{s_}-bump.png",
        (KX, KY, 0.002),
        C["cards"],
        colour=c_,
    )
    for s_, c_ in STOCK_COL.items()
}
VERSIONS = [
    card(f"version-{k}", f"version-{k}.png", None, (KX, KY, 0.002), C["cards"])
    for k in range(8)
]
SLIP_D = card(
    "slip-alone",
    "slip.png",
    "slip-bump.png",
    (KX, KY, 0.002),
    C["cards"],
    colour=STOCK_COL["cream"],
    size=(62 * MM, 100 * MM),
)
DESK = [*CARDS.values(), *VERSIONS, SLIP_D]
SLOTS = [
    (KX - 0.57, KY + 0.345),
    (KX + 0.57, KY + 0.345),
    (KX - 0.57, KY - 0.345),
    (KX + 0.57, KY - 0.345),
]

# Stage E: the new film on a small light table, with the recipe beside it.
NX, NY = 0.0, 14.0
lightbox(NX, NY, 1.26, 1.56, C["newlight"])
strip(
    "new",
    "strip-new.png",
    10,
    (NX, NY),
    C["newlight"],
    reveal="strip-blank.png",
    curl=0.0012,
    lift=0.003,
)
strip(
    "new-l",
    "strip-blank.png",
    10,
    (NX - COL, NY + 0.01),
    C["newlight"],
    rot=0.006,
    curl=0.002,
    lift=0.004,
)
strip(
    "new-r",
    "strip-blank.png",
    10,
    (NX + COL, NY - 0.012),
    C["newlight"],
    rot=-0.005,
    curl=0.002,
    lift=0.004,
)
card(
    "card-beside",
    "card-cream.png",
    "card-cream-bump.png",
    (NX - 1.36, NY + 0.12, 0.002),
    C["newlight"],
    rot=math.radians(-3),
    colour=STOCK_COL["cream"],
)
SLIP_XY = (NX + 1.17, NY + 0.1)
card(
    "slip",
    "slip.png",
    "slip-bump.png",
    (SLIP_XY[0], SLIP_XY[1], 0.002),
    C["newlight"],
    rot=math.radians(2.5),
    colour=STOCK_COL["cream"],
    size=(62 * MM, 100 * MM),
)
LOUPE_E = loupe("loupe-e", (NX + 1.1, NY + 1.0, 0.002), C["newlight"])
RULE_E = steel_rule(
    "rule-e", (NX - 1.36, NY - 0.5, 0.002), C["newlight"], rot=math.radians(-3)
)
# A black card with one window, laid over the film to show a single frame alone.
PIC_W, PIC_H = 22 * MM, 9.2 * MM
MASK_Y = NY - 0.5 * PITCH
card_black = principled("mask-card", (0.012, 0.012, 0.013), 0.85)[0]
for dx, dy, sx, sy in [
    (0, PIC_H / 2 + 0.25, 1.6, 0.5),
    (0, -PIC_H / 2 - 0.25, 1.6, 0.5),
    (PIC_W / 2 + 0.345, 0, 0.69, PIC_H),
    (-PIC_W / 2 - 0.345, 0, 0.69, PIC_H),
]:
    box(
        "mask",
        (sx, sy, 0.0008),
        (NX + dx, MASK_Y + dy, FILM_Z + 0.0042),
        card_black,
        C["mask"],
    )
pencil("pencil-e", (NX + 0.86, NY - 0.72, 0.002), 196, C["newlight"])

# Stage F: a second light table, where the new film comes together from three
# pieces and its sound.
BX, BY = 14.0, 14.0
lightbox(BX, BY, 0.95, 1.7, C["build"])
FX = BX - 0.09
BUILD = [
    strip(
        "build-dome",
        "piece-new-dome.png",
        3,
        (FX, BY + 3 * PITCH),
        C["build"],
        curl=0.0012,
        lift=0.002,
    ),
    strip(
        "build-dunes",
        "piece-new-dunes.png",
        3,
        (FX, BY - 3 * PITCH),
        C["build"],
        curl=0.0012,
        lift=0.002,
    ),
    strip(
        "build-scope",
        "piece-new-scope.png",
        3,
        (FX, BY),
        C["build"],
        curl=0.0012,
        lift=0.002,
    ),
    strip(
        "build-sound",
        "sound-new.png",
        10,
        (FX + 0.3, BY),
        C["build"],
        width=16 * MM,
        length=9 * PITCH,
        curl=0.001,
        lift=0.002,
    ),
]
card(
    "card-build",
    "card-cream.png",
    "card-cream-bump.png",
    (BX - 1.22, BY + 0.2, 0.002),
    C["build"],
    rot=math.radians(-6),
    colour=STOCK_COL["cream"],
)
steel_rule("rule-f", (BX + 0.92, BY - 0.12, 0.002), C["build"], rot=math.radians(87))
pencil("pencil-f", (BX - 0.74, BY - 0.52, 0.002), 24, C["build"])

# ---------- lights ----------

L = {
    "soft": area("soft", (7, 5), (1.0, 0.975, 0.94)),
    "key": area("key", (2.2, 2.2), (1.0, 0.94, 0.86)),
    "fill": area("fill", (6, 4), (0.72, 0.82, 1.0)),
    "rim": area("rim", (1.6, 0.5), (1.0, 0.8, 0.6)),
    "sweep": area("sweep", (0.16, 3.0), (1.0, 0.97, 0.92), spread=math.radians(60)),
}


PALE_EXPOSURE = TW.get("pale", -1.6)


def pale_light(cx, cy, soft=500, key=1500):
    aim(L["soft"], (cx - 0.6, cy + 0.8, 7.0), (cx, cy, 0))
    aim(L["key"], (cx - 6.5, cy + 3.6, TW.get("keyz", 2.4)), (cx, cy, 0))
    L["soft"].data.energy, L["key"].data.energy = (
        TW.get("soft", soft),
        TW.get("key", key),
    )
    VIEW["exposure"] = PALE_EXPOSURE


def dark_light(cx, cy, fill=30, rim=60):
    aim(L["fill"], (cx, cy - 3, 6), (cx, cy, 0))
    aim(L["rim"], (cx + 3.5, cy + 4.5, 1.4), (cx, cy, 0))
    L["fill"].data.energy, L["rim"].data.energy = fill, rim


def mirror_light(v, energy, size=(3.0, 2.0)):
    """Put the rim light where a flat, shiny thing in view v reflects it into the lens."""
    t, a = math.radians(v["tilt"]), math.radians(v["turn"])
    tgt = Vector((v["cx"], v["cy"], v["z"]))
    aim(
        L["rim"],
        tgt
        + 4.0
        * Vector((-math.sin(t) * math.sin(a), math.sin(t) * math.cos(a), math.cos(t))),
        tgt,
    )
    L["rim"].data.size, L["rim"].data.size_y = size
    L["rim"].data.energy = energy


def card_light(cx, cy, key=420, fill=50, rim=0):
    aim(L["key"], (cx - 3.0, cy + 2.4, 3.2), (cx, cy, 0))
    aim(L["fill"], (cx + 3, cy - 2.5, 3.4), (cx, cy, 0))
    aim(L["rim"], (cx + 2.5, cy + 3.5, 1.0), (cx, cy, 0))
    L["key"].data.energy, L["fill"].data.energy, L["rim"].data.energy = key, fill, rim


world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (
    0.004,
    0.0045,
    0.005,
    1,
)
S.world = world

# ---------- camera ----------

cam_d = bpy.data.cameras.new("cam")
# Ten times a 36 mm sensor and its lens, to match the set's ten-times scale.
cam_d.sensor_width = 360
cam_d.lens = 500
cam_d.clip_start = 0.01
cam_d.clip_end = 300
cam_d.dof.use_dof = True
CAM = bpy.data.objects.new("cam", cam_d)
S.collection.objects.link(CAM)
CAM.rotation_mode = "QUATERNION"
S.camera = CAM
HALF = 18 / 50  # tangent of half the horizontal view


def ease(t, kind="inout"):
    t = max(0.0, min(1.0, t))
    if kind == "linear":
        return t
    if kind == "out":
        return 1 - (1 - t) ** 3
    if kind == "in":
        return t**3
    return t * t * t * (t * (6 * t - 15) + 10)


def view(cx, cy, w, tilt=0.0, turn=0.0, z=FILM_Z, roll=0.0, f=4.0, deep=0.0):
    """A framing: w units of desk across, centred on (cx, cy, z); deep focuses that far past it."""
    return {
        "cx": cx,
        "cy": cy,
        "w": w,
        "tilt": tilt,
        "turn": turn,
        "z": z,
        "roll": roll,
        "f": f,
        "deep": deep,
    }


def blend(a, b, u):
    v = {k: a[k] + (b[k] - a[k]) * u for k in a}
    # Width in ratio, so a pull-back keeps one rate to the eye.
    v["w"] = a["w"] * (b["w"] / a["w"]) ** u
    return v


_last_q = [None]


def place(v, frame):
    d = v["w"] / (2 * HALF)
    t, a = math.radians(v["tilt"]), math.radians(v["turn"])
    tgt = Vector((v["cx"], v["cy"], v["z"]))
    loc = tgt + d * Vector(
        (math.sin(t) * math.sin(a), -math.sin(t) * math.cos(a), math.cos(t))
    )
    fwd = (tgt - loc).normalized()
    right = fwd.cross(Vector((-math.sin(a), math.cos(a), 0.0))).normalized()
    up = right.cross(fwd)
    q = Matrix((right, up, -fwd)).transposed().to_quaternion()
    if v["roll"]:
        q = Quaternion(fwd, math.radians(v["roll"])) @ q
    if _last_q[0] is not None and q.dot(_last_q[0]) < 0:
        q.negate()
    _last_q[0] = q.copy()
    CAM.location, CAM.rotation_quaternion = loc, q
    CAM.keyframe_insert("location", frame=frame)
    CAM.keyframe_insert("rotation_quaternion", frame=frame)
    cam_d.dof.focus_distance = d + v["deep"]
    cam_d.dof.aperture_fstop = v["f"]
    cam_d.dof.keyframe_insert("focus_distance", frame=frame)
    cam_d.dof.keyframe_insert("aperture_fstop", frame=frame)


def fcurves(action):
    """Blender 5 keeps curves in layers, strips and channel bags; 4.x on the action."""
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    return [
        fc
        for layer in action.layers
        for st in layer.strips
        for bag in st.channelbags
        for fc in bag.fcurves
    ]


def linear_keys(idblock):
    ad = idblock.animation_data
    if ad and ad.action:
        for fc in fcurves(ad.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"


def shoot(n, fn):
    """Key the camera on every frame, and one either side so blur is whole at the ends."""
    _last_q[0] = None
    for f in range(-1, n + 1):
        place(fn(f), f)
    linear_keys(CAM)
    linear_keys(cam_d)
    return n


def glide(n, a, b, kind="linear"):
    return shoot(
        n,
        lambda f: blend(
            a,
            b,
            ease(f / max(1, n - 1), kind) if kind != "linear" else f / max(1, n - 1),
        ),
    )


def animate(o, n, fn):
    """Key an object's place and turn on every frame from fn(frame) -> (loc, rot_z)."""
    for f in range(-1, n + 1):
        loc, rz = fn(f)
        o.location = loc
        o.rotation_euler = (o.rotation_euler[0], o.rotation_euler[1], rz)
        o.keyframe_insert("location", frame=f)
        o.keyframe_insert("rotation_euler", frame=f)
    linear_keys(o)


REST = {}


def save_rest():
    for o in bpy.data.objects:
        REST[o.name] = (o.location.copy(), o.rotation_euler.copy())


def reset():
    for o in bpy.data.objects:
        o.animation_data_clear()
        o.location, o.rotation_euler = REST[o.name]
        o.hide_render = False
    cam_d.animation_data_clear()
    for val in REVEAL:
        val.id_data.animation_data_clear()
        val.outputs[0].default_value = 1
    for o in L.values():
        o.data.energy = 0
    L["rim"].data.size, L["rim"].data.size_y = 1.6, 0.5


def show(name):
    for cname, coll in C.items():
        coll.hide_render = cname not in (name, "common")


def only(objs, keep):
    for o in objs:
        o.hide_render = o not in keep


VIEW = {"exposure": 0.0}

# ---------- shots ----------


def hook(n=144):
    show("light")
    dark_light(0, 0)
    VIEW["exposure"] = -1.05
    slow = TW.get(
        "slow", 84
    )  # frames of slow drift across the hero frame before the pull-back
    start = math.log(0.168)
    rate = (math.log(0.222) - start) / slow
    total = math.log(5.5) - start

    def at(f):
        v = ease((f - slow) / (n - 1 - slow)) if f > slow else 0.0
        w = math.exp(start + rate * f + (total - rate * (n - 1)) * v)
        d = 1 - ease(min(1.0, max(0.0, f / slow)), "out")
        return view(
            0.021 * d + 0.05 * v,
            0.011 * d - 0.05 * v,
            w,
            tilt=36 * v**1.4,
            turn=-11 * v**1.4,
            f=11 - 8.2 * v,
        )

    return shoot(n, at)


def td_wide(n=24):
    show("paper")
    pale_light(PX, PY)
    return glide(
        n,
        view(PX - 0.02, PY - 0.32, 4.9, f=5.6),
        view(PX - 0.02, PY - 0.32, 4.7, f=5.6),
    )


def td_close(n=24):
    show("paper")
    pale_light(PX, PY)
    return glide(
        n,
        view(PX - 1.25, PY + 0.2, 1.7, tilt=52, turn=24, f=2.8),
        view(PX - 1.0, PY + 0.16, 1.62, tilt=52, turn=20, f=2.8),
    )


def b01(n=16):
    show("light")
    dark_light(0, 0, fill=60, rim=120)
    VIEW["exposure"] = -1.05
    x = -2 * COL + COL / 2
    a, b = (
        view(x + 0.02, 0.52, 0.62, tilt=48, turn=24, z=0.028, f=8),
        view(x + 0.02, 0.66, 0.62, tilt=48, turn=21, z=0.028, f=8),
    )
    mirror_light(blend(a, b, 0.5), TW.get("mirror", 110))
    return glide(n, a, b)


def b02(n=8):
    show("draw")
    pale_light(DX, DY)
    x, y = PENCIL_TIP[0], PENCIL_TIP[1]
    return glide(
        n,
        view(x + 0.1, y - 0.05, 0.95, tilt=46, turn=-28, f=2.8),
        view(x + 0.06, y - 0.03, 0.9, tilt=46, turn=-26, f=2.8),
    )


def b03(n=8):
    show("light")
    dark_light(0, 0, fill=60, rim=120)
    VIEW["exposure"] = -1.05
    x, y = 4 * COL, -0.62
    return glide(
        n,
        view(x, y, 1.0, tilt=14, turn=-20, z=0.3, f=5.6, deep=TW.get("deep", 0.9)),
        view(x, y, 0.92, tilt=11, turn=-17, z=0.3, f=5.6, deep=TW.get("deep", 0.9)),
    )


def b04(n=16):
    show("draw")
    pale_light(DX, DY)
    return glide(
        n,
        view(DX + 0.1, DY - 0.05, 4.2, tilt=20, turn=6, f=4),
        view(DX + 0.05, DY - 0.02, 3.9, tilt=18, turn=4, f=4),
    )


def b05(n=8):
    show("light")
    dark_light(0, 0, fill=60, rim=160)
    VIEW["exposure"] = -1.05
    return glide(
        n,
        view(-3 * COL - 0.15, 0.5, 0.5, tilt=60, turn=-32, f=11),
        view(-3 * COL - 0.15, 0.62, 0.5, tilt=60, turn=-32, f=11),
    )


def b06(n=8):
    show("paper")
    pale_light(PX, PY)
    return glide(
        n,
        view(PX - 1.2, PY + 0.4, 1.25, tilt=58, turn=-38, f=2.8),
        view(PX - 1.08, PY + 0.4, 1.25, tilt=58, turn=-38, f=2.8),
    )


def b07(n=16):
    show("light")
    dark_light(0, 0)
    VIEW["exposure"] = -1.05
    y = HERO_Y + (4.5 - 8) * PITCH
    return glide(
        n,
        view(0.01, y, 0.42, tilt=22, turn=-18, f=8),
        view(0.0, y, 0.33, tilt=16, turn=-13, f=8),
    )


def b08(n=8):
    show("paper")
    pale_light(PX, PY)
    return glide(
        n,
        view(PX + 0.74, PY + 0.2, 1.15, tilt=48, turn=32, f=2.8),
        view(PX + 0.8, PY + 0.2, 1.1, tilt=48, turn=30, f=2.8),
    )


def b09(n=8):
    show("light")
    dark_light(0, 0)
    VIEW["exposure"] = -1.05
    y = HERO_Y + (4.5 - 1) * PITCH
    return glide(
        n,
        view(-0.04, y, 0.4, tilt=34, turn=30, f=8),
        view(0.02, y, 0.4, tilt=34, turn=28, f=8),
    )


def b10(n=16):
    show("paper")
    pale_light(PX, PY)
    return glide(
        n,
        view(PX - 1.5, PY - 1.06, 1.15, tilt=50, turn=14, f=2.8),
        view(PX - 1.15, PY - 1.06, 1.15, tilt=50, turn=10, f=2.8),
    )


def b11(n=8):
    show("light")
    dark_light(0, 0)
    VIEW["exposure"] = -1.05
    return glide(
        n,
        view(2 * COL, -0.95, 0.46, tilt=38, turn=64, f=16),
        view(2 * COL, -0.78, 0.46, tilt=38, turn=64, f=16),
    )


def b12(n=8):
    show("draw")
    pale_light(DX, DY)
    return glide(
        n,
        view(DX + 0.1, DY - 0.84, 1.7, tilt=44, turn=-16, f=5.6),
        view(DX + 0.25, DY - 0.84, 1.7, tilt=44, turn=-16, f=5.6),
    )


def b13(n=8):
    show("light")
    dark_light(0, 0, fill=60, rim=160)
    VIEW["exposure"] = -1.05
    x, y = 4 * COL, -0.62
    return glide(
        n,
        view(x - 0.07, y + 0.1, 1.46, tilt=62, turn=-32.5, z=0.2, f=2.8),
        view(x - 0.04, y + 0.1, 1.42, tilt=62, turn=-31, z=0.2, f=2.8),
    )


BURST_VIEW = view(KX, KY, 2.42, f=5.6, z=0.003)
# One version in each of the eight states, stepping round four
# places: every step clears one place and fills the next, which is enough
# change for a cut detector, and no place fills more than twice in the second,
# which keeps every part of the picture under three flashes a second.
BURST = [{1: 0}, {0: 2}, {2: 1}, {3: 4}, {1: 3}, {0: 5}, {2: 6}, {3: 7}]


def burst(state):
    def run(n=1):
        show("cards")
        card_light(KX, KY)
        VIEW["exposure"] = -0.3
        keep = []
        rng = random.Random(11)
        for place_, k in BURST[state].items():
            o = VERSIONS[k]
            x, y = SLOTS[place_]
            o.location = (x, y, 0.002)
            o.rotation_euler = (0, 0, math.radians(rng.uniform(-3, 3)))
            keep.append(o)
        only(DESK, keep)
        return glide(n, BURST_VIEW, BURST_VIEW)

    return run


def hold(n=56):
    show("cards")
    card_light(KX, KY, key=TW.get("holdkey", 250), fill=40)
    VIEW["exposure"] = -0.3
    only(DESK, [CARDS["cream"]])
    L["sweep"].data.energy = TW.get("sweep", 9)
    for f in range(-1, n + 1):
        x = KX - 1.3 + 2.6 * ease(f / (n - 1))
        aim(L["sweep"], (x, KY - 0.2, 0.7), (x + 0.3, KY, 0))
        L["sweep"].keyframe_insert("location", frame=f)
        L["sweep"].keyframe_insert("rotation_euler", frame=f)
    linear_keys(L["sweep"])
    return glide(
        n,
        view(KX, KY - 0.02, 1.5, tilt=20, f=4, z=0.003),
        view(KX, KY - 0.01, 1.36, tilt=17, f=4, z=0.003),
        "out",
    )


def ex1(n=88):
    show("cards")
    card_light(KX, KY, key=260, fill=30, rim=140)
    VIEW["exposure"] = -0.3
    only(DESK, [CARDS["cream"]])
    return glide(
        n,
        view(KX - 0.2, KY + 0.16, 0.5, tilt=56, turn=-26, f=4, z=0.003),
        view(KX + 0.06, KY - 0.1, 0.56, tilt=50, turn=-12, f=4, z=0.003),
        "inout",
    )


def new_stage(reveal=1.0, loupe_on=None):
    show("newlight")
    dark_light(NX, NY, fill=46, rim=90)
    aim(L["key"], (NX - 3.4, NY + 2.2, 3.0), (NX - 0.4, NY, 0))
    L["key"].data.energy = 190
    VIEW["exposure"] = -1.05
    for val in REVEAL:
        val.outputs[0].default_value = reveal
    if loupe_on is not None:
        LOUPE_E.location = (NX, NY + (4.5 - loupe_on) * PITCH, FILM_Z + 0.003)


def ex2(n=88):
    new_stage(0.0)
    # One frame of the new film appears every six frames of ours.
    for val in REVEAL:
        for f in range(-1, n + 1):
            val.outputs[0].default_value = (
                max(0, min(10, (f - 18) // 6 + 1)) / 10 + 0.001
            )
            val.outputs[0].keyframe_insert("default_value", frame=f)
        for fc in fcurves(val.id_data.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
    return glide(
        n,
        view(NX - 1.2, NY + 0.1, 1.5, tilt=34, turn=14, f=5.6),
        view(NX + 0.0, NY - 0.02, 2.1, tilt=38, turn=-8, f=5.6),
        "inout",
    )


def pr1(n=48):
    new_stage(loupe_on=5)
    deep = TW.get("deep", 0.9)
    return glide(
        n,
        view(NX + 0.04, MASK_Y - 0.04, 1.25, tilt=22, turn=18, z=0.3, f=5.6, deep=deep),
        view(NX, MASK_Y, 0.92, tilt=5, turn=4, z=0.3, f=5.6, deep=deep),
        "out",
    )


def pr2(n=36):
    new_stage()
    C["mask"].hide_render = False
    return glide(
        n,
        view(NX, MASK_Y, 0.4, turn=2.5, f=8),
        view(NX, MASK_Y, 0.35, turn=0.5, f=8),
        "out",
    )


def pr3(n=48):
    new_stage()
    x = NX + COL / 2
    RULE_E.location = (x, NY + 0.1, FILM_Z + 0.0063)
    RULE_E.rotation_euler = (0, 0, math.pi / 2)
    a, b = (
        view(x - 0.02, NY - 0.1, 0.62, tilt=48, turn=-23, z=0.028, f=8),
        view(x - 0.02, NY + 0.13, 0.6, tilt=46, turn=-18, z=0.028, f=8),
    )
    mirror_light(blend(a, b, 0.5), TW.get("mirror", 110))
    return glide(n, a, b)


def pr4(n=36):
    show("cards")
    card_light(KX, KY, key=380, fill=40, rim=90)
    VIEW["exposure"] = -0.3
    only(DESK, [SLIP_D])
    return glide(
        n,
        view(KX, KY, 2.24, tilt=10, turn=4, f=5.6, z=0.003),
        view(KX, KY, 2.08, tilt=6, turn=1.5, f=5.6, z=0.003),
        "out",
    )


def rebuild(n=80):
    show("build")
    dark_light(BX, BY, fill=46, rim=90)
    aim(L["key"], (BX - 3.4, BY + 2.2, 3.0), (BX - 0.5, BY, 0))
    L["key"].data.energy = 190
    VIEW["exposure"] = -1.05
    # Where each part comes from, how far it turns on the way, and the frame it locks on.
    ways = [
        ((0.16, 1.95), 0.22, 16),
        ((-0.2, -1.95), -0.26, 32),
        ((1.7, 0.34), 0.6, 48),
        ((1.5, -0.3), -0.2, 64),
    ]
    for o, (off, spin, lock) in zip(BUILD, ways):
        rest, rz = REST[o.name][0].copy(), REST[o.name][1][2]
        off = Vector((off[0], off[1], 0.0))

        def at(f, rest=rest, rz=rz, off=off, spin=spin, lock=lock):
            u = 1 - ease((f - (lock - 13)) / 13, "out")
            return rest + off * u + Vector((0, 0, 0.1 * u)), rz + spin * u

        animate(o, n, at)
    return glide(
        n,
        view(BX + 0.1, BY - 0.04, 2.4, tilt=42, turn=32, f=4),
        view(BX + 0.02, BY - 0.07, 2.02, tilt=35, turn=24, f=4),
        "out",
    )


def lineup(stock, side, n):
    def run(n=n):
        show("cards")
        card_light(KX, KY, key=420, fill=60, rim=120)
        VIEW["exposure"] = -0.3
        only(DESK, [CARDS[stock]])
        a = view(
            KX - side * 0.1, KY - 0.02, 1.74, tilt=26, turn=side * 22, f=4, z=0.003
        )
        b = view(
            KX - side * 0.085, KY - 0.02, 1.68, tilt=25, turn=side * 20, f=4, z=0.003
        )
        return glide(n, a, b)

    return run


SHOTS = [
    ("s01-hook", hook),
    ("s02-td-wide", td_wide),
    ("s03-td-close", td_close),
    ("s04-b01", b01),
    ("s05-b02", b02),
    ("s06-b03", b03),
    ("s07-b04", b04),
    ("s08-b05", b05),
    ("s09-b06", b06),
    ("s10-b07", b07),
    ("s11-b08", b08),
    ("s12-b09", b09),
    ("s13-b10", b10),
    ("s14-b11", b11),
    ("s15-b12", b12),
    ("s16-b13", b13),
    *[(f"s{17 + k}-burst{k}", burst(k)) for k in range(8)],
    ("s25-hold", hold),
    ("s26-ex1", ex1),
    ("s27-ex2", ex2),
    ("s28-pr1", pr1),
    ("s29-pr2", pr2),
    ("s30-pr3", pr3),
    ("s31-pr4", pr4),
    ("s32-rebuild", rebuild),
    ("s33-line-cream", lineup("cream", 1, 8)),
    ("s34-line-graphite", lineup("graphite", -1, 8)),
    ("s35-line-sage", lineup("sage", 1, 8)),
    ("s36-line-vermilion", lineup("vermilion", -1, 24)),
]

# ---------- render ----------

S.render.engine = "CYCLES"
S.render.fps = FPS
size = (
    tuple(int(x) for x in A.size.split("x"))
    if A.size
    else ((960, 540) if A.preview else (1920, 1080))
)
S.render.resolution_x, S.render.resolution_y = size
S.render.resolution_percentage = 100
S.cycles.samples = A.samples or (40 if A.preview else 144)
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = 0.04 if A.preview else 0.02
S.cycles.use_denoising = True
S.cycles.max_bounces = 8
S.cycles.transparent_max_bounces = 12
S.cycles.transmission_bounces = 8
S.cycles.caustics_reflective = False
S.cycles.caustics_refractive = False
S.cycles.seed = 16
S.render.use_motion_blur = True
S.render.motion_blur_shutter = 0.5
S.render.use_persistent_data = True
S.render.image_settings.file_format = "PNG"
S.render.image_settings.color_mode = "RGB"
S.render.image_settings.color_depth = "8"
S.view_settings.view_transform = "AgX"
S.view_settings.look = "AgX - Medium High Contrast"

prefs = bpy.context.preferences.addons["cycles"].preferences
S.cycles.device = "CPU"
for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
    try:
        prefs.compute_device_type = kind
    except TypeError:  # this build has no such backend
        continue
    prefs.get_devices()
    if any(d.type == kind for d in prefs.devices):
        for d in prefs.devices:
            d.use = d.type == kind
        S.cycles.device = "GPU"
        break
print("rendering on", S.cycles.device, prefs.compute_device_type, flush=True)

# Bloom from the light table and bright edges, as a lens gives.
if hasattr(S, "compositing_node_group"):  # Blender 5
    nt = bpy.data.node_groups.new("finish", "CompositorNodeTree")
    nt.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    S.compositing_node_group = nt
    comp = nt.nodes.new("NodeGroupOutput")
else:
    S.use_nodes = True
    nt = S.node_tree
    nt.nodes.clear()
    comp = nt.nodes.new("CompositorNodeComposite")
rl = nt.nodes.new("CompositorNodeRLayers")
glare = nt.nodes.new("CompositorNodeGlare")
if "Type" in glare.inputs:
    glare.inputs["Type"].default_value = "Bloom"
else:
    glare.glare_type = "BLOOM"
for name, value in (
    ("Threshold", 1.4),
    ("Strength", 0.55),
    ("Size", 0.55),
    ("Saturation", 0.9),
):
    if name in glare.inputs:
        glare.inputs[name].default_value = value
nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
nt.links.new(glare.outputs["Image"], comp.inputs["Image"])

save_rest()
wanted = None if A.shots == "all" else A.shots.split(",")
done = {}
for name, fn in SHOTS:
    if wanted and not any(
        name == w or name.startswith(w + "-") or name.split("-", 1)[1] == w
        for w in wanted
    ):
        continue
    reset()
    n = fn()
    S.frame_start, S.frame_end = 0, n - 1
    S.view_settings.exposure = VIEW["exposure"]
    out = A.out / name
    out.mkdir(parents=True, exist_ok=True)
    frames = [int(x) for x in A.frames.split(",") if x] or (
        [n // 2] if A.still else list(range(n))
    )
    for f in frames:
        target = out / f"f{f:04d}.png"
        if target.exists() and not A.frames and not A.still:
            continue
        S.frame_set(f)
        S.render.filepath = str(target)
        bpy.ops.render.render(write_still=True)
    done[name] = n
    print("rendered", name, len(frames), "of", n, "frames", flush=True)
(A.out / "shots.json").write_text(json.dumps(done, indent=1))
