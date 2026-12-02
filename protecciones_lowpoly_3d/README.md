# Set de protecciones – low poly

Modelo procedural en Blender a partir de `referencia.webp`, con estilo low poly y sombreado plano.

- 7 objetos independientes: `Casco`, `Rodillera_izq/der`, `Codera_izq/der`, `Munequera_izq/der`
- ~4 000 triángulos en total (casco ≈ 1 100, cada rodillera/codera ≈ 620, cada muñequera ≈ 240)
- Materiales: plástico negro, tela negra, velcro gris, espuma interior, remaches metálicos y detalle rojo en la hebilla
- Unidades: mm (el casco mide ~240 mm de largo; rodilleras ~210 mm de alto)

## Archivos (`output/`)
| Archivo | Uso |
|---|---|
| `protecciones_lowpoly.obj` + `.mtl` | Cada implemento como objeto separado |
| `protecciones_lowpoly.blend` | Escena Blender con cámara y luces |
| `protecciones_lowpoly.glb` | glTF (metros) |
| `protecciones_lowpoly.stl` | Todo junto (mm) |
| `preview*.png` | Renders |

## Regenerar
```
pip install bpy
python3 build_protecciones.py
```
