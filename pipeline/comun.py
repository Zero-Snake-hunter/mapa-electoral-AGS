"""Utilidades compartidas por las etapas del pipeline."""
from pathlib import Path

import geopandas as gpd

ROOT = Path(__file__).resolve().parent.parent
SHP_DIR = ROOT / "datos" / "shp" / "01 AGUASCALIENTES"
SALIDA = ROOT / "datos" / "salida"
SALIDA.mkdir(parents=True, exist_ok=True)


def cargar(capa: str) -> gpd.GeoDataFrame:
    """Lee una capa del shapefile del INE (CRS proyectado, metros)."""
    return gpd.read_file(SHP_DIR / f"{capa}.shp")


def explotar(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """MultiPolygon/MultiLineString -> una fila por parte."""
    return gdf.explode(index_parts=False).reset_index(drop=True)


def anillos(geom):
    """Polygon -> [[ [lng,lat], ... ], ...] (exterior + huecos), 6 decimales."""
    r = [[[round(x, 6), round(y, 6)] for x, y in geom.exterior.coords]]
    for hueco in geom.interiors:
        r.append([[round(x, 6), round(y, 6)] for x, y in hueco.coords])
    return r


def coords_linea(geom):
    return [[round(x, 6), round(y, 6)] for x, y in geom.coords]
