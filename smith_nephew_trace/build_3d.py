"""Logo Smith+Nephew en 3D: cada letra como pieza separada, con bisel.

Uso:  python3 build_3d.py   (requiere `pip install bpy shapely`)
Entrada: smith_nephew.svg (trazo). Salida en output/ (unidades: mm).
"""
import os

import bpy
from mathutils import Vector
from shapely.geometry import Polygon

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
WIDTH = 300.0     # ancho total del logo (mm)
THICKNESS = 5.0   # grosor (mm)
BEVEL = 0.4       # bisel (mm)
COLOR = (1.0, 0.62, 0.09)  # #FF9E17
os.makedirs(os.path.join(OUT, "stl"), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = "MILLIMETERS"

bpy.ops.import_curve.svg(filepath=os.path.join(HERE, "smith_nephew.svg"))
src = [o for o in scene.objects if o.type == "CURVE"][0]
mw = src.matrix_world.copy()

# Contornos en coordenadas de mundo
splines = []
for s in src.data.splines:
    pts = [(mw @ p.co, mw @ p.handle_left, mw @ p.handle_right,
            p.handle_left_type, p.handle_right_type) for p in s.bezier_points]
    splines.append((pts, Polygon([(p[0].x, p[0].y) for p in pts])))

allx = [p[0].x for sp, _ in splines for p in sp]
ally = [p[0].y for sp, _ in splines for p in sp]
k = WIDTH / (max(allx) - min(allx))
center = Vector(((max(allx) + min(allx)) / 2, (max(ally) + min(ally)) / 2, 0))

# Agrupar: cada contorno exterior + los huecos que contiene = una letra
outers = [i for i, (_, poly) in enumerate(splines)
          if not any(j != i and splines[j][1].contains(poly) for j in range(len(splines)))]
groups = {i: [i] for i in outers}
for i, (_, poly) in enumerate(splines):
    if i not in outers:
        parent = min((o for o in outers if splines[o][1].contains(poly)),
                     key=lambda o: splines[o][1].area)
        groups[parent].append(i)
order = sorted(outers, key=lambda o: splines[o][1].bounds[0])
# Nombres por orden de izquierda a derecha (el punto de la "i" va aparte)
NAMES = ["S", "m", "i", "i_punto", "t", "h", "mas", "N", "e", "p", "h", "e", "w"]
if len(order) != len(NAMES):
    NAMES = [f"pieza{n}" for n in range(len(order))]
else:
    # el punto de la i y el trazo comparten x: el punto está más arriba
    a, b = order[2], order[3]
    if splines[a][1].bounds[1] > splines[b][1].bounds[1]:
        order[2], order[3] = b, a
    # "+" y "N": el "+" está más a la izquierda
bpy.data.objects.remove(src)

mat = bpy.data.materials.new("Naranja_SmithNephew")
bsdf = mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (*[c ** 2.2 for c in COLOR], 1)
bsdf.inputs["Roughness"].default_value = 0.35

root = bpy.data.objects.new("SMITH_NEPHEW", None)
scene.collection.objects.link(root)
curves = []
for n, (o, name) in enumerate(zip(order, NAMES)):
    cu = bpy.data.curves.new(f"{n:02d}_{name}_curva", "CURVE")
    cu.dimensions = "2D"
    cu.fill_mode = "BOTH"
    cu.extrude = THICKNESS / 2 - BEVEL
    cu.bevel_depth = BEVEL
    cu.bevel_resolution = 3
    cu.offset = -BEVEL
    cu.resolution_u = 24
    cu.materials.append(mat)
    for idx in groups[o]:
        pts = splines[idx][0]
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(len(pts) - 1)
        sp.use_cyclic_u = True
        for bp, (co, hl, hr, tl, tr) in zip(sp.bezier_points, pts):
            bp.co = (co - center) * k
            bp.handle_left = (hl - center) * k
            bp.handle_right = (hr - center) * k
            bp.handle_left_type, bp.handle_right_type = tl, tr
    ob = bpy.data.objects.new(cu.name, cu)
    ob.location.z = THICKNESS / 2
    scene.collection.objects.link(ob)
    ob.parent = root
    curves.append(ob)
for c in list(bpy.data.collections):
    if not c.objects:
        bpy.data.collections.remove(c)

# Mallas para exportar
bpy.context.view_layer.update()
deps = bpy.context.evaluated_depsgraph_get()
mesh_col = bpy.data.collections.new("Mallas")
scene.collection.children.link(mesh_col)
meshes = []
for ob in curves:
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(deps))
    me.name = ob.name.replace("_curva", "")
    mo = bpy.data.objects.new(me.name, me)
    mo.matrix_world = ob.matrix_world
    mesh_col.objects.link(mo)
    bpy.context.view_layer.objects.active = mo
    for o in scene.objects:
        o.select_set(False)
    mo.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.0005)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    meshes.append(mo)


def select(objs):
    for o in scene.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


for mo in meshes:
    select([mo])
    bpy.ops.wm.stl_export(filepath=os.path.join(OUT, "stl", mo.name + ".stl"),
                          export_selected_objects=True)
select(meshes)
bpy.ops.wm.obj_export(filepath=os.path.join(OUT, "SMITH_NEPHEW.obj"),
                      export_selected_objects=True, export_materials=True)
bpy.ops.wm.stl_export(filepath=os.path.join(OUT, "SMITH_NEPHEW_completo.stl"),
                      export_selected_objects=True)
mesh_col.hide_viewport = True
mesh_col.hide_render = True

# Vista previa
cam = bpy.data.objects.new("Camara", bpy.data.cameras.new("Camara"))
cam.data.lens = 85
cam.data.clip_start = 1
cam.data.clip_end = 10000
scene.collection.objects.link(cam)
cam.location = (0, -700, 430)
cam.rotation_euler = (Vector((0, -10, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = cam
for name, loc, energy in [("Key", (-300, -400, 500), 1.6e6), ("Fill", (400, -300, 200), 3e5),
                          ("Rim", (0, 400, 250), 8e5)]:
    lo = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
    lo.data.energy = energy
    lo.data.size = 250
    lo.location = loc
    lo.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(lo)
scene.world = bpy.data.worlds.new("Mundo")
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.02, 0.02, 0.025, 1)
gme = bpy.data.meshes.new("Suelo")
gme.from_pydata([(-2000, -2000, 0), (2000, -2000, 0), (2000, 2000, 0), (-2000, 2000, 0)], [], [(0, 1, 2, 3)])
gmat = bpy.data.materials.new("Suelo")
gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.03, 0.03, 0.035, 1)
gme.materials.append(gmat)
scene.collection.objects.link(bpy.data.objects.new("Suelo", gme))
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = int(os.environ.get("SAMPLES", 96))
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.filepath = os.path.join(OUT, "preview.png")
scene.view_settings.view_transform = "Standard"
bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "SMITH_NEPHEW_3D.blend"))
print("PIEZAS:", [m.name for m in meshes])
