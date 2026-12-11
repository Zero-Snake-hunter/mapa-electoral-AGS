"""
Etapa 3 - Avenidas principales para orientarse en el mapa.

La capa VIALIDAD trae ~21,400 tramos con CATEGORIA 1/2/3. Solo se dibujan
los de CATEGORIA = 1 (principales) más las AUTOPISTAS; las secundarias y
locales saturarían el mapa (miles solo en la capital).

Salida: datos/salida/vialidad_capital.json y vialidad_estado.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # necesario al correr con `python3 -I`

import json

from comun import SALIDA, cargar, coords_linea, explotar


def procesar(gdf, tolerancia):
    g = gdf.copy()
    g["geometry"] = g.geometry.simplify(tolerancia, preserve_topology=True)
    return explotar(g.to_crs(4326))


def a_lista(gdf, tipo):
    return [{"nombre": str(f["NOMBRE"]).strip() if f["NOMBRE"] else "",
             "tipo": tipo, "path": coords_linea(f.geometry)} for _, f in gdf.iterrows()]


vial = cargar("VIALIDAD")
principales = vial[vial.CATEGORIA == 1]
autopista = cargar("AUTOPISTA")

# --- Capital: solo lo que toca el municipio 1 (3 m) ---
mun = cargar("MUNICIPIO")
union1 = mun[mun.municipio == 1].geometry.union_all()
cap = (a_lista(procesar(principales[principales.geometry.intersects(union1)], 3), "principal")
       + a_lista(procesar(autopista[autopista.geometry.intersects(union1)], 3), "autopista"))

# --- Estado: todo (5 m) ---
edo = (a_lista(procesar(principales, 5), "principal")
       + a_lista(procesar(autopista, 5), "autopista"))

for nombre, datos in [("capital", cap), ("estado", edo)]:
    destino = SALIDA / f"vialidad_{nombre}.json"
    destino.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"vialidad {nombre}: {len(datos)} tramos -> {destino}")
