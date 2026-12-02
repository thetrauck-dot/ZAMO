# Casco de escalada – modelo 3D

Modelo procedural en Blender a partir de una foto de referencia (`referencia.webp`). No incluye logotipos de marca.

- Medidas aprox.: 266 mm (largo) × 212 mm (ancho); 316 mm de alto con las correas
- 17 piezas separadas: carcasa amarilla, espuma EPS gris (con marcos grises en las ventilaciones), correas delanteras/traseras, mentoneras, divisores en Y, hebilla, anclajes, cinta y rueda de regulación
- 13 ventilaciones (frontales con marco, ranura alta, rombo, hexágono, laterales y traseras)

## Archivos (`output/`)
| Archivo | Uso |
|---|---|
| `casco_escalada.obj` + `.mtl` | Malla con cada pieza como objeto (mm) |
| `casco_escalada.blend` | Escena Blender con cámara y luces |
| `casco_escalada.glb` | glTF (metros) |
| `casco_escalada.stl` | Todo junto, en mm |
| `preview_*.png` | Renders lateral, frontal y trasero |

## Regenerar
```
pip install bpy numpy
python3 build_casco.py
```
Las medidas, el grosor y las ventilaciones (`VENTS`) se ajustan al inicio del script.
