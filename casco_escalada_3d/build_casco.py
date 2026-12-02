"""Casco de escalada en 3D (modelo procedural inspirado en la foto de referencia).

Uso:  python3 build_casco.py   (requiere `pip install bpy numpy`)
Unidades: mm. Ejes: X = frente, Y = izquierda, Z = arriba.
Piezas: carcasa (amarilla), espuma EPS (gris), correas, hebillas, regulador trasero.
"""
import math
import os

import bpy
import bmesh  # noqa: E402  (bmesh solo existe tras importar bpy)
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
os.makedirs(OUT, exist_ok=True)

# Forma general (semiejes del elipsoide exterior, mm)
A, B, C = 132.0, 106.0, 128.0
SHELL_T = 2.2     # grosor de la carcasa
EPS_T = 22.0      # grosor de la espuma
N_PHI, N_ROW = 288, 90


def srgb(c):
    return tuple(x / 255 if x / 255 <= 0.04045 else ((x / 255 + 0.055) / 1.055) ** 2.4 for x in c)


def rim_elev(phi):
    """Elevación (grados) del borde inferior de la espuma según el azimut (0 = frente)."""
    back = (1 - math.cos(phi)) / 2
    return 0 - 30 * back


def shell_elev(phi):
    """Borde de la carcasa amarilla: deja visible una banda gris de EPS debajo."""
    back = (1 - math.cos(phi)) / 2
    return rim_elev(phi) + 7 + 5 * back


def surf(phi, e, scale=1.0):
    """Punto de la superficie exterior (phi azimut, e elevación, en radianes)."""
    back = max(0.0, -math.cos(phi))
    low = max(0.0, 1 - (e + math.radians(25)) / math.radians(60))
    k = scale * (1 + 0.035 * back * low)          # ligero ensanche trasero bajo
    top = 1 - 0.06 * max(0.0, math.sin(e)) ** 4   # coronilla algo más plana
    return Vector((A * math.cos(e) * math.cos(phi) * k,
                   B * math.cos(e) * math.sin(phi) * k,
                   C * math.sin(e) * top * k))


def dome(name, edge_fn, scale, thickness):
    """Cúpula desde la coronilla hasta el borde edge_fn(phi), sólida (solidify hacia dentro)."""
    verts, faces = [], []
    phis = [2 * math.pi * j / N_PHI for j in range(N_PHI)]
    for i in range(1, N_ROW + 1):
        t = i / N_ROW
        for p in phis:
            e = math.radians(90 - (90 - edge_fn(p)) * t)
            verts.append(tuple(surf(p, e, scale)))
    pole = len(verts)
    verts.append(tuple(surf(0, math.radians(90), scale)))
    for i in range(N_ROW - 1):
        for j in range(N_PHI):
            a = i * N_PHI + j
            b = i * N_PHI + (j + 1) % N_PHI
            faces.append((a, a + N_PHI, b + N_PHI, b))
    for j in range(N_PHI):
        faces.append((pole, j, (j + 1) % N_PHI))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    mod = ob.modifiers.new("Grosor", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = -1
    mod.use_even_offset = True
    apply_all(ob)
    return ob


def apply_all(ob):
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    for m in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)


def prism(poly_deg, r_in=0.45, r_out=1.4):
    """Cortador radial: polígono (azimut, elevación) en grados proyectado desde el centro."""
    pts = [surf(math.radians(p), math.radians(e)) for p, e in poly_deg]
    bm = bmesh.new()
    inner = [bm.verts.new(p * r_in) for p in pts]
    outer = [bm.verts.new(p * r_out) for p in pts]
    n = len(pts)
    bm.faces.new(inner[::-1])
    bm.faces.new(outer)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((inner[i], inner[j], outer[j], outer[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def inset(poly, f):
    cx = sum(p for p, _ in poly) / len(poly)
    cy = sum(e for _, e in poly) / len(poly)
    return [(cx + (p - cx) * f, cy + (e - cy) * f) for p, e in poly]


def hexagon(cp, ce, r, rot=15):
    return [(cp + r * math.cos(math.radians(rot + 60 * k)) / max(math.cos(math.radians(ce)), 0.3),
             ce + r * math.sin(math.radians(rot + 60 * k))) for k in range(6)]


def mirror(poly):
    return [(-p, e) for p, e in poly][::-1]


def cutter(name, polys):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    for poly in polys:
        sub = prism(poly)
        tmp = bpy.data.meshes.new("tmp")
        sub.to_mesh(tmp)
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
        sub.free()
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def boolean_cut(target, cut):
    mod = target.modifiers.new("Ventilaciones", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cut
    apply_all(target)


def material(name, rgb, rough, metallic=0.0):
    m = bpy.data.materials.new(name)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*srgb(rgb), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    return m


def smooth(ob, angle=38):
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle))


# ---------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = "MILLIMETERS"

M_SHELL = material("Carcasa_amarilla", (196, 160, 52), 0.55)
M_EPS = material("Espuma_EPS_gris", (168, 170, 170), 0.85)
M_STRAP = material("Correas_gris", (128, 130, 133), 0.9)
M_PLASTIC = material("Hebillas_plastico", (70, 72, 76), 0.45)

shell = dome("Carcasa", shell_elev, 1.0, SHELL_T)
eps = dome("Espuma_EPS", rim_elev, 0.992, EPS_T)

# Ventilaciones: (polígono en la carcasa, factor de la abertura en la espuma)
# Un factor < 1 deja ver un marco gris de EPS alrededor del hueco.
VENTS = [
    ([(38, 6), (55, 9), (57, 40), (42, 43)], 0.42),        # frontal con marco gris
    ([(62, 16), (75, 21), (71, 58), (60, 52)], 0.80),      # ranura alta delantera
    ([(90, 47), (104, 53), (100, 65), (86, 59)], 0.78),    # rombo superior
    (hexagon(113, 18, 10.5), 0.58),                        # hexágono lateral
    ([(137, 6), (151, 9), (150, 31), (136, 28)], 0.78),    # lateral trasera
    ([(150, 45), (166, 44), (170, 57), (153, 60)], 0.78),  # superior trasera
]
shell_polys, eps_polys = [], []
for poly, f in VENTS:
    for pp in (poly, mirror(poly)):
        shell_polys.append(pp)
        eps_polys.append(inset(pp, f))
# Ventilación trasera central
rear = [(168, 18), (192, 18), (189, 32), (171, 32)]
shell_polys.append(rear)
eps_polys.append(inset(rear, 0.7))

c_shell = cutter("cut_carcasa", shell_polys)
c_eps = cutter("cut_eps", eps_polys)
boolean_cut(shell, c_shell)
boolean_cut(eps, c_eps)
bpy.data.objects.remove(c_shell)
bpy.data.objects.remove(c_eps)

bev = shell.modifiers.new("Bisel", "BEVEL")
bev.width = 0.7
bev.segments = 2
bev.limit_method = "ANGLE"
bev.angle_limit = math.radians(40)
apply_all(shell)
for ob, mat in ((shell, M_SHELL), (eps, M_EPS)):
    ob.data.materials.clear()  # el booleano deja un hueco de material vacío
    ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.material_index = 0
smooth(shell)
smooth(eps)


# --- Correas -----------------------------------------------------------------
def catmull(points, n=24):
    P = [np.array(p, float) for p in points]
    P = [2 * P[0] - P[1]] + P + [2 * P[-1] - P[-2]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2])
    return out


HEAD = np.array((0.0, 0.0, -40.0))  # centro aproximado de la cabeza para orientar las cintas


def frame(pts, i):
    a = pts[max(i - 1, 0)]
    b = pts[min(i + 1, len(pts) - 1)]
    T = (b - a) / np.linalg.norm(b - a)
    R = pts[i] - HEAD
    R = R - T * R.dot(T)
    R /= np.linalg.norm(R)
    W = np.cross(T, R)
    return T, W, R


def strap(name, points, width=16.0, thick=1.6):
    pts = catmull(points)
    verts, faces = [], []
    for i, p in enumerate(pts):
        _, W, R = frame(pts, i)
        for sw, sr in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            verts.append(tuple(p + W * sw * width / 2 + R * sr * thick / 2))
    n = len(pts)
    for i in range(n - 1):
        for k in range(4):
            a, b = i * 4 + k, i * 4 + (k + 1) % 4
            faces.append((a, b, b + 4, a + 4))
    faces.append((3, 2, 1, 0))
    faces.append(tuple((n - 1) * 4 + k for k in range(4)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    me.materials.append(M_STRAP)
    return ob, pts


def box(name, center, axes, size, mat, bevel=1.2):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    T, W, R = axes
    rot = Matrix(((T[0], W[0], R[0]), (T[1], W[1], R[1]), (T[2], W[2], R[2]))).to_4x4()
    ob.matrix_world = Matrix.Translation(Vector(center)) @ rot @ Matrix.Diagonal((*size, 1))
    m = ob.modifiers.new("Bisel", "BEVEL")
    m.width = bevel
    m.segments = 3
    m.affect = "EDGES"
    me.materials.append(mat)
    return ob


def inner_point(phi_deg, depth=0.86, e_off=4):
    p = math.radians(phi_deg)
    return tuple(surf(p, math.radians(rim_elev(p) + e_off)) * depth)


straps, hardware = [], []
for side in (1, -1):
    s = "I" if side > 0 else "D"
    junction = (6, side * 80, -128)
    front = inner_point(side * 52)
    rearp = inner_point(side * 148)
    ob, pf = strap(f"Correa_delantera_{s}", [front, (front[0] - 4, front[1] * 1.04, front[2] - 30),
                                           (22, side * 86, -95), junction])
    straps.append(ob)
    ob, pr = strap(f"Correa_trasera_{s}", [rearp, (rearp[0] + 6, rearp[1] * 1.05, rearp[2] - 25),
                                         (-14, side * 88, -100), junction])
    straps.append(ob)
    # Mentonera: del divisor en Y hasta debajo de la barbilla
    chin = [junction, (22, side * 70, -160), (48, side * 38, -186), (58, 0, -192)]
    ob, pc = strap(f"Mentonera_{s}", chin, width=18)
    straps.append(ob)
    # Divisor en Y (pieza plástica bajo la oreja)
    i = len(pc) // 12
    hardware.append(box(f"Divisor_Y_{s}", pc[i], frame(pc, i), (16, 24, 5), M_PLASTIC))
    if side < 0:
        i = int(len(pc) * 0.7)
        hardware.append(box("Hebilla_barbilla", pc[i], frame(pc, i), (30, 24, 8), M_PLASTIC, 2.0))
    # Anclajes a la espuma
    for pts, nm in ((pf, "delantero"), (pr, "trasero")):
        hardware.append(box(f"Anclaje_{nm}_{s}", pts[2], frame(pts, 2), (12, 20, 4), M_PLASTIC))

# Cinta trasera (sistema de ajuste) y rueda de regulación
cradle_pts = [inner_point(a, 0.84, 10 - 6 * (1 - math.cos(math.radians(a))) / 2) for a in range(105, 256, 15)]
cradle_pts = [(x, y, z - 18) for x, y, z in cradle_pts]
ob, pcr = strap("Cinta_regulacion", cradle_pts, width=18, thick=2.4)
ob.data.materials.clear()
ob.data.materials.append(M_PLASTIC)
straps.append(ob)
mid = len(pcr) // 2
T, W, R = frame(pcr, mid)
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=17, depth=10)
dial = bpy.context.active_object
dial.name = "Rueda_regulacion"
rot = Matrix(((T[0], W[0], R[0]), (T[1], W[1], R[1]), (T[2], W[2], R[2]))).to_4x4()
dial.matrix_world = Matrix.Translation(Vector(pcr[mid] + R * 5)) @ rot
dial.data.materials.append(M_PLASTIC)
m = dial.modifiers.new("Bisel", "BEVEL")
m.width = 2
m.segments = 3
hardware.append(dial)

for ob in straps + hardware:
    apply_all(ob)
    smooth(ob, 50)

# Agrupar bajo un vacío
root = bpy.data.objects.new("Casco_escalada", None)
scene.collection.objects.link(root)
parts = [shell, eps] + straps + hardware
for ob in parts:
    ob.parent = root
# Apoyar el casco: el punto más bajo de la mentonera en Z = 0
zmin = min((ob.matrix_world @ v.co).z for ob in parts for v in ob.data.vertices)
root.location.z = -zmin


def select(objs):
    for o in scene.objects:
        o.select_set(o in objs)
    bpy.context.view_layer.objects.active = objs[0]


select(parts)
bpy.ops.wm.obj_export(filepath=os.path.join(OUT, "casco_escalada.obj"),
                      export_selected_objects=True, export_materials=True)
bpy.ops.wm.stl_export(filepath=os.path.join(OUT, "casco_escalada.stl"), export_selected_objects=True)
root.scale = (0.001,) * 3
select(parts + [root])
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "casco_escalada.glb"),
                          use_selection=True, export_format="GLB")
root.scale = (1,) * 3

# --- Render -------------------------------------------------------------------
scene.world = bpy.data.worlds.new("Mundo")
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (1, 1, 1, 1)
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
for name, loc, energy, size in [("Key", (500, 600, 700), 5.0e5, 500),
                                ("Fill", (-600, 300, 300), 1.0e5, 800),
                                ("Rim", (-300, -600, 600), 2.5e5, 600)]:
    lo = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
    lo.data.energy = energy
    lo.data.size = size
    lo.location = loc
    lo.rotation_euler = (Vector((0, 0, 150)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(lo)

cam = bpy.data.objects.new("Camara", bpy.data.cameras.new("Camara"))
cam.data.lens = 70
cam.data.clip_start = 10
cam.data.clip_end = 20000
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = int(os.environ.get("SAMPLES", 96))
scene.cycles.use_denoising = True
scene.render.resolution_x = scene.render.resolution_y = 1200
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
target = Vector((0, 0, root.location.z - 75))
for fname, loc in [("preview_lateral.png", (170, 760, 230)),
                   ("preview_frontal.png", (700, 330, 330)),
                   ("preview_trasera.png", (-560, -470, 400))]:
    cam.location = Vector(loc) + Vector((0, 0, target.z))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(OUT, fname)
    bpy.ops.render.render(write_still=True)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "casco_escalada.blend"))
print("PIEZAS:", [o.name for o in parts])
