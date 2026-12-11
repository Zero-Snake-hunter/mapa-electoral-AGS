"""
Etapa 1 - GeoJSON simplificado del MUNICIPIO de Aguascalientes (capital).

Filtra el municipio 1, simplifica geometrías en metros (CRS proyectado),
reproyecta a WGS84 y asigna cada colonia a la sección donde cae su centroide.

Salida: datos/salida/geo_ags_capital.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # necesario al correr con `python3 -I`

import json

import geopandas as gpd
import pandas as pd

from comun import SALIDA, anillos, cargar, explotar

MUN_ID = 1  # Aguascalientes capital

# --- Secciones (tolerancia 1.5 m) ---
sec_proj = cargar("SECCION")
sec_proj = sec_proj[sec_proj.municipio == MUN_ID].copy()   # geometría original (para el join)
sec = sec_proj.copy()
sec["geometry"] = sec.geometry.simplify(1.5, preserve_topology=True)
sec = sec.to_crs(4326)

# --- Límite municipal (3 m) ---
mun = cargar("MUNICIPIO")
mun_proj = mun[mun.municipio == MUN_ID].copy()
mun = mun_proj.copy()
mun["geometry"] = mun.geometry.simplify(3, preserve_topology=True)
mun = explotar(mun.to_crs(4326))

# --- Mancha urbana: las que intersectan el municipio (3 m) ---
mancha_all = cargar("MANCHA_URBANA")
union_mun = mun_proj.geometry.union_all()
mancha = mancha_all[mancha_all.geometry.intersects(union_mun)].copy()
mancha["geometry"] = mancha.geometry.simplify(3, preserve_topology=True)
mancha = explotar(mancha.to_crs(4326))

# --- Colonias (1 m). col_proj = copia simplificada en metros, para el join ---
col = cargar("COLONIA")
col = col[col.MUNICIPIO == MUN_ID].copy()
col["geometry"] = col.geometry.simplify(1.0, preserve_topology=True)
col_proj = col.copy()
col = explotar(col.to_crs(4326))

# --- Join espacial: centroide de la colonia -> sección que lo contiene ---
col_proj = col_proj.reset_index(drop=True)
centroides = gpd.GeoDataFrame(
    col_proj[["NOMBRE", "CLASIFICAC"]],
    geometry=col_proj.geometry.centroid, crs=col_proj.crs,
)
unidos = gpd.sjoin(centroides, sec_proj[["seccion", "geometry"]], how="left", predicate="within")

colonias_por_seccion = {}
for _, fila in unidos.iterrows():
    if pd.isna(fila["seccion"]):
        continue
    colonias_por_seccion.setdefault(int(fila["seccion"]), []).append({
        "nombre": str(fila["NOMBRE"]).strip(),
        "clasif": str(fila["CLASIFICAC"]).strip() if pd.notna(fila["CLASIFICAC"]) else "1",
    })

secciones = []
for _, fila in sec.iterrows():
    s = int(fila["seccion"])
    secciones.append({
        "sec": s,
        "df": int(fila["distrito_f"]) if pd.notna(fila["distrito_f"]) else None,
        "dl": int(fila["distrito_l"]) if pd.notna(fila["distrito_l"]) else None,
        "rings": anillos(fila.geometry),
        "colonias": colonias_por_seccion.get(s, []),
    })

GEO = {
    "secciones": secciones,
    "municipio": [{"rings": anillos(f.geometry)} for _, f in mun.iterrows()],
    "mancha": [{"rings": anillos(f.geometry)} for _, f in mancha.iterrows()],
    "colonias": [{"nombre": str(f["NOMBRE"]).strip(), "rings": anillos(f.geometry)}
                 for _, f in col.iterrows()],
    "manzanas": [],   # omitido a propósito: 13,242 manzanas solo en la capital
}

destino = SALIDA / "geo_ags_capital.json"
destino.write_text(json.dumps(GEO, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

sin_col = sum(1 for s in secciones if not s["colonias"])
print(f"Secciones: {len(secciones)} | Mancha: {len(GEO['mancha'])} | Colonias (polígonos): {len(GEO['colonias'])}")
print(f"Secciones sin colonias asignadas (método centroide): {sin_col} de {len(secciones)}")
print(f"-> {destino}")
