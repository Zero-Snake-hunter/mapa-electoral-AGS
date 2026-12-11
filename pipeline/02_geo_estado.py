"""
Etapa 2 - GeoJSON simplificado del ESTADO completo (11 municipios).

Igual que la etapa 1 pero sin filtrar por municipio, con tolerancias algo
mayores (el archivo cubre todo el estado) y con el municipio en cada sección.

Salida: datos/salida/geo_ags_estado.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # necesario al correr con `python3 -I`

import json
from collections import Counter

import geopandas as gpd
import pandas as pd

from comun import SALIDA, anillos, cargar, explotar

# --- Secciones (2 m) ---
sec_proj = cargar("SECCION")                      # original, para el join
sec = sec_proj.copy()
sec["geometry"] = sec.geometry.simplify(2, preserve_topology=True)
sec = sec.to_crs(4326)

# --- Municipios (4 m), estado (5 m), mancha urbana (4 m) ---
mun = cargar("MUNICIPIO")
mun["geometry"] = mun.geometry.simplify(4, preserve_topology=True)
mun = explotar(mun.to_crs(4326))

ent = cargar("ENTIDAD")
ent["geometry"] = ent.geometry.simplify(5, preserve_topology=True)
ent = explotar(ent.to_crs(4326))

mancha = cargar("MANCHA_URBANA")
mancha["geometry"] = mancha.geometry.simplify(4, preserve_topology=True)
mancha = explotar(mancha.to_crs(4326))

# --- Colonias: simplificadas (1.5 m) para dibujar; ORIGINALES para el join ---
col = cargar("COLONIA")
col["geometry"] = col.geometry.simplify(1.5, preserve_topology=True)
col = explotar(col.to_crs(4326))
col_proj = cargar("COLONIA").reset_index(drop=True)

centroides = gpd.GeoDataFrame(
    col_proj[["NOMBRE", "CLASIFICAC", "MUNICIPIO"]],
    geometry=col_proj.geometry.centroid, crs=col_proj.crs,
)
unidos = gpd.sjoin(centroides, sec_proj[["seccion", "municipio", "geometry"]],
                   how="left", predicate="within")

colonias_por_seccion = {}
for _, fila in unidos.iterrows():
    if pd.isna(fila["seccion"]) or pd.isna(fila["municipio"]):
        continue
    llave = (int(fila["municipio"]), int(fila["seccion"]))
    colonias_por_seccion.setdefault(llave, []).append({
        "nombre": str(fila["NOMBRE"]).strip(),
        "clasif": str(fila["CLASIFICAC"]).strip() if pd.notna(fila["CLASIFICAC"]) else "1",
    })

secciones = []
for _, fila in sec.iterrows():
    s, m = int(fila["seccion"]), int(fila["municipio"])
    secciones.append({
        "sec": s,
        "mun": m,
        "df": int(fila["distrito_f"]) if pd.notna(fila["distrito_f"]) else None,
        "dl": int(fila["distrito_l"]) if pd.notna(fila["distrito_l"]) else None,
        "rings": anillos(fila.geometry),
        "colonias": colonias_por_seccion.get((m, s), []),
    })

GEO = {
    "secciones": secciones,
    "municipios": [{"mun": int(f["municipio"]), "nombre": str(f["nombre"]).strip(),
                    "rings": anillos(f.geometry)} for _, f in mun.iterrows()],
    "entidad": [{"rings": anillos(f.geometry)} for _, f in ent.iterrows()],
    "mancha": [{"rings": anillos(f.geometry)} for _, f in mancha.iterrows()],
    "colonias": [{"nombre": str(f["NOMBRE"]).strip(), "mun": int(f["MUNICIPIO"]),
                  "rings": anillos(f.geometry)} for _, f in col.iterrows()],
}

destino = SALIDA / "geo_ags_estado.json"
destino.write_text(json.dumps(GEO, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

print(f"Secciones: {len(secciones)} | Municipios: {len(GEO['municipios'])} | "
      f"Mancha: {len(GEO['mancha'])} | Colonias (polígonos): {len(GEO['colonias'])}")
for m, n in sorted(Counter(s["mun"] for s in secciones).items()):
    print(f"  municipio {m:>2}: {n} secciones")
print(f"-> {destino}")
