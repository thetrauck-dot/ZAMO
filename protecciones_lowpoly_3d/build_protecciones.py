"""Set de protecciones (casco, rodilleras, coderas, muñequeras) en low poly.

Uso:  python3 build_protecciones.py   (requiere `pip install bpy`)
Unidades: mm. Ejes: X = derecha, Y = fondo (la cámara mira hacia +Y), Z = arriba.
Cada implemento es un objeto independiente con sombreado plano.
"""
import math
import os

import bpy
import bmesh  # noqa: E402  (bmesh solo existe tras importar bpy)
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
os.makedirs(OUT, exist_ok=True)


def srgb(c):
    return tuple(x / 255 if x / 255 <= 0.04045 else ((x / 255 + 0.055) / 1.055) ** 2.4 for x in c)


def material(name, rgb, rough, metallic=0.0):
    m = bpy.data.materials.new(name)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*srgb(rgb), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    m.diffuse_color = (*srgb(rgb), 1)
    return m


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = "MILLIMETERS"

M_PLASTIC = material("Plastico_negro", (28, 28, 30), 0.45)
M_FABRIC = material("Tela_negra", (36, 36, 39), 0.95)
M_VELCRO = material("Velcro_gris", (52, 52, 56), 1.0)
M_FOAM = material("Espuma_interior", (70, 70, 72), 0.9)
M_METAL = material("Remaches_metal", (180, 180, 185), 0.3, 1.0)
M_RED = material("Detalle_rojo", (210, 35, 25), 0.5)
M_PANEL = material("Panel_gris", (60, 62, 66), 0.35)


# --- utilidades ---------------------------------------------------------------
def link(name, bm, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def apply_all(ob):
    bpy.context.view_layer.objects.active = ob
    for o in scene.objects:
        o.select_set(o == ob)
    for m in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)


def solidify(ob, t, inner_mat=None):
    m = ob.modifiers.new("Grosor", "SOLIDIFY")
    m.thickness = t
    m.offset = -1
    if inner_mat:
        ob.data.materials.append(inner_mat)
        m.material_offset = 1
        m.material_offset_rim = 1
    apply_all(ob)


def sphere(name, segs, rings, scale, loc, mat):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    bmesh.ops.translate(bm, vec=loc, verts=bm.verts)
    return bm


def cylinder(name, verts, r, depth, mat, loc=(0, 0, 0), scale=(1, 1, 1), rot=None, taper=1.0, wall=0):
    """wall > 0 crea un tubo abierto con ese grosor y espuma por dentro."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=wall == 0, segments=verts, radius1=r, radius2=r * taper, depth=depth)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    if rot:
        bmesh.ops.rotate(bm, matrix=rot, verts=bm.verts)
    bmesh.ops.translate(bm, vec=loc, verts=bm.verts)
    ob = link(name, bm, mat)
    if wall:
        solidify(ob, wall, M_FOAM)
    return ob


def box(name, size, loc, mat, rot=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if rot:
        bmesh.ops.rotate(bm, matrix=rot, verts=bm.verts)
    bmesh.ops.translate(bm, vec=loc, verts=bm.verts)
    return link(name, bm, mat)


def ribbon(name, pts, width, thick, center, mat):
    """Cinta plana de pocos segmentos que sigue los puntos, orientada respecto a `center`."""
    pts = [Vector(p) for p in pts]
    c = Vector(center)
    verts, faces = [], []
    for i, p in enumerate(pts):
        T = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        R = p - c
        R = (R - T * R.dot(T)).normalized()
        W = T.cross(R)
        for sw, sr in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            verts.append(p + W * sw * width / 2 + R * sr * thick / 2)
    n = len(pts)
    for i in range(n - 1):
        for k in range(4):
            a, b = i * 4 + k, i * 4 + (k + 1) % 4
            faces.append((a, b, b + 4, a + 4))
    faces += [(3, 2, 1, 0), tuple((n - 1) * 4 + k for k in range(4))]
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def join(name, parts):
    for o in scene.objects:
        o.select_set(o in parts)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = ob.data.name = name
    # sombreado plano (estética low poly)
    for p in ob.data.polygons:
        p.use_smooth = False
    bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
    return ob


def place(ob, x, y):
    """Mueve el objeto para que su base quede en Z = 0 en (x, y)."""
    zmin = min((ob.matrix_world @ v.co).z for v in ob.data.vertices)
    ob.location += Vector((x - ob.location.x, y - ob.location.y, -zmin))


ROT_X90 = Matrix.Rotation(math.radians(90), 3, "X")   # cilindro mirando hacia -Y


# --- Casco ----------------------------------------------------------------------
def casco():
    A, B, C = 118.0, 100.0, 110.0
    bm = sphere("Casco", 16, 10, (A, B, C), (0, 0, 0), M_PLASTIC)
    # corte inferior inclinado: borde más alto al frente (+X)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                           plane_co=(0, 0, -12), plane_no=(-0.22, 0, 1), clear_inner=True)
    shell = link("Casco_carcasa", bm, M_PLASTIC)
    solidify(shell, 16, M_FOAM)

    # ventilaciones octogonales radiales
    cut_bm = bmesh.new()
    vents = [(0, 58), (25, 52), (-25, 52), (65, 46), (-65, 46), (130, 50), (-130, 50),
             (180, 40), (12, 25), (-12, 25)]
    for az, el in vents:
        d = Vector((math.cos(math.radians(el)) * math.cos(math.radians(az)),
                    math.cos(math.radians(el)) * math.sin(math.radians(az)),
                    math.sin(math.radians(el))))
        p = Vector((d.x * A, d.y * B, d.z * C))
        tmp = bmesh.new()
        bmesh.ops.create_cone(tmp, cap_ends=True, segments=8, radius1=8, radius2=8, depth=70)
        q = Vector((0, 0, 1)).rotation_difference(d)
        bmesh.ops.rotate(tmp, matrix=q.to_matrix(), verts=tmp.verts)
        bmesh.ops.translate(tmp, vec=p, verts=tmp.verts)
        me = bpy.data.meshes.new("tmp")
        tmp.to_mesh(me)
        tmp.free()
        cut_bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    cutter = link("cut", cut_bm, M_PLASTIC)
    mod = shell.modifiers.new("Ventilaciones", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    apply_all(shell)
    bpy.data.objects.remove(cutter)

    parts = [shell]
    center = (0, 0, -60)
    for side in (1, -1):
        s = "I" if side > 0 else "D"
        # remaches en el lateral
        for az, el in ((side * 72, 4), (side * 125, -14)):
            d = Vector((math.cos(math.radians(el)) * math.cos(math.radians(az)),
                        math.cos(math.radians(el)) * math.sin(math.radians(az)),
                        math.sin(math.radians(el))))
            p = Vector((d.x * A, d.y * B, d.z * C)) * 1.005
            rot = Vector((0, 0, 1)).rotation_difference(d).to_matrix()
            parts.append(cylinder(f"Remache_{s}_{az}", 6, 5, 4, M_METAL, loc=p, rot=rot))
        # correas: delantera y trasera hasta un divisor bajo la oreja, y mentonera
        front = (30, side * 92, -6)
        rear = (-62, side * 82, -30)
        junction = (-8, side * 78, -105)
        chin = (45, side * 20, -175)
        parts.append(ribbon(f"Correa_del_{s}", [front, (14, side * 86, -55), junction], 13, 2, center, M_FABRIC))
        parts.append(ribbon(f"Correa_tras_{s}", [rear, (-36, side * 82, -68), junction], 13, 2, center, M_FABRIC))
        parts.append(ribbon(f"Mentonera_{s}", [junction, (10, side * 60, -150), chin], 13, 2, center, M_FABRIC))
        parts.append(box(f"Divisor_{s}", (16, 4, 22), (junction[0] + 3, junction[1] * 1.01, junction[2] - 4),
                         M_PLASTIC))
    # hebilla (negra con detalle rojo)
    parts.append(box("Hebilla", (24, 22, 9), (46, 0, -178), M_PLASTIC))
    parts.append(box("Hebilla_roja", (8, 10, 10), (59, 0, -178), M_RED))
    return join("Casco", parts)


# --- Rodilleras / coderas ------------------------------------------------------------
def rodillera(name, side, k=1.0, hk=1.0):
    """k escala el ancho/fondo y hk la altura (las coderas son más pequeñas)."""
    H = 210 * hk
    R = 58 * k
    parts = []
    parts.append(cylinder(f"{name}_manga", 10, R, H * 0.86, M_FABRIC, loc=(0, 0, H * 0.45),
                          scale=(1, 0.78, 1), taper=1.08, wall=9))
    parts.append(cylinder(f"{name}_borde", 10, R * 1.01, H * 0.07, M_FOAM, loc=(0, 0, H * 0.035),
                          scale=(1, 0.8, 1), wall=10))
    # banda de velcro superior (con solapa delantera)
    parts.append(cylinder(f"{name}_banda", 10, R * 1.14, H * 0.2, M_VELCRO, loc=(0, 0, H * 0.86),
                          scale=(1, 0.8, 1), wall=8))
    parts.append(box(f"{name}_solapa", (R * 1.75, 10, H * 0.17), (0, -R * 0.9, H * 0.85), M_VELCRO))
    # copa rígida: media elipsoide hacia el frente (-Y)
    cz = H * 0.47
    bm = sphere("copa", 12, 8, (R * 0.92, R * 0.62, H * 0.37), (0, -R * 0.55, cz), M_PLASTIC)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                           plane_co=(0, -R * 0.55, cz), plane_no=(0, 1, 0), clear_outer=True)
    for v in bm.verts:  # parte baja más estrecha
        if v.co.z < cz:
            v.co.x *= 1 - 0.18 * (cz - v.co.z) / (H * 0.36)
    copa = link(f"{name}_copa", bm, M_PLASTIC)
    solidify(copa, 5)
    parts.append(copa)
    # remaches de la copa
    front_y = -R * 0.55 - R * 0.62
    for z in (cz + H * 0.15, cz - H * 0.15):
        parts.append(cylinder(f"{name}_remache_{z:.0f}", 8, 9 * k, 6, M_PLASTIC,
                              loc=(R * 0.12, front_y * 0.96, z), rot=ROT_X90))
    # pestaña lateral de velcro
    parts.append(box(f"{name}_pestana", (12, R * 0.55, H * 0.32), (side * R * 1.02, 0, H * 0.32), M_VELCRO))
    return join(name, parts)


# --- Muñequeras ------------------------------------------------------------------------
def munequera(name, side):
    H = 170
    parts = []
    parts.append(cylinder(f"{name}_cuerpo", 8, 46, H, M_FABRIC, loc=(0, 0, H / 2), scale=(1, 0.62, 1),
                          taper=0.92, wall=7))
    # férula rígida en la palma (frente)
    parts.append(box(f"{name}_ferula", (30, 12, H * 0.78), (0, -31, H * 0.55), M_PLASTIC))
    parts.append(box(f"{name}_ferula_punta", (34, 18, 22), (0, -33, H * 0.93), M_PLASTIC))
    # correas
    parts.append(cylinder(f"{name}_correa_ancha", 8, 50, 42, M_VELCRO, loc=(0, 0, H * 0.45), scale=(1, 0.66, 1),
                          wall=5))
    parts.append(cylinder(f"{name}_correa_alta", 8, 48, 22, M_VELCRO, loc=(0, 0, H * 0.8), scale=(1, 0.64, 1),
                          wall=5))
    parts.append(box(f"{name}_solapa", (24, 30, 34), (side * 49, -6, H * 0.8), M_VELCRO))
    # panel inferior
    parts.append(box(f"{name}_panel", (62, 6, 44), (0, -30, H * 0.17), M_PANEL))
    return join(name, parts)


items = [casco()]
items += [rodillera("Rodillera_izq", -1), rodillera("Rodillera_der", 1)]
items += [rodillera("Codera_izq", -1, 0.88, 0.82), rodillera("Codera_der", 1, 0.88, 0.82)]
items += [munequera("Munequera_izq", -1), munequera("Munequera_der", 1)]

# Disposición como en la foto: atrás casco + rodilleras, delante muñequeras + coderas
layout = {"Casco": (-560, 0), "Rodillera_izq": (-280, 0), "Rodillera_der": (-120, 0),
          "Codera_izq": (60, 0), "Codera_der": (205, 0),
          "Munequera_izq": (380, 0), "Munequera_der": (500, 0)}
for ob in items:
    place(ob, *layout[ob.name])
items[0].rotation_euler.z = math.radians(-160)  # casco de perfil, frente a la izquierda
place(items[0], *layout["Casco"])

tris = sum(sum(len(p.vertices) - 2 for p in ob.data.polygons) for ob in items)
print("TRIANGULOS:", tris, {ob.name: len(ob.data.polygons) for ob in items})


def select(objs):
    for o in scene.objects:
        o.select_set(o in objs)
    bpy.context.view_layer.objects.active = objs[0]


select(items)
bpy.ops.wm.obj_export(filepath=os.path.join(OUT, "protecciones_lowpoly.obj"),
                      export_selected_objects=True, export_materials=True, export_smooth_groups=False)
bpy.ops.wm.stl_export(filepath=os.path.join(OUT, "protecciones_lowpoly.stl"), export_selected_objects=True)
root = bpy.data.objects.new("Protecciones", None)
scene.collection.objects.link(root)
for ob in items:
    ob.parent = root
root.scale = (0.001,) * 3
select(items + [root])
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "protecciones_lowpoly.glb"),
                          use_selection=True, export_format="GLB")
root.scale = (1,) * 3

# --- Render ---------------------------------------------------------------------------
scene.world = bpy.data.worlds.new("Mundo")
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (1, 1, 1, 1)
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
for name, loc, energy, size in [("Key", (-500, -900, 900), 1.2e6, 700),
                                ("Fill", (800, -600, 400), 4.0e5, 900),
                                ("Rim", (0, 800, 700), 5.0e5, 800)]:
    lo = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
    lo.data.energy = energy
    lo.data.size = size
    lo.location = loc
    lo.rotation_euler = (Vector((0, 0, 100)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(lo)
floor = bpy.data.meshes.new("Suelo")
floor.from_pydata([(-3000, -3000, 0), (3000, -3000, 0), (3000, 3000, 0), (-3000, 3000, 0)], [], [(0, 1, 2, 3)])
floor.materials.append(material("Suelo", (245, 245, 245), 0.8))
fo = bpy.data.objects.new("Suelo", floor)
fo.is_shadow_catcher = True
scene.collection.objects.link(fo)

cam = bpy.data.objects.new("Camara", bpy.data.cameras.new("Camara"))
cam.data.lens = 60
cam.data.clip_start = 10
cam.data.clip_end = 20000
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = int(os.environ.get("SAMPLES", 96))
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 2000, 900
scene.view_settings.view_transform = "Standard"
target = Vector((-70, 0, 160))
for fname, loc in [("preview.png", (-70, -2650, 760)), ("preview_lateral.png", (-1500, -2150, 900))]:
    cam.location = loc
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(OUT, fname)
    bpy.ops.render.render(write_still=True)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "protecciones_lowpoly.blend"))
print("OK")
