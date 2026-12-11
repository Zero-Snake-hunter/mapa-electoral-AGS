"""
Etapa 0 - Extraer las capas necesarias del Marco Geográfico Seccional (INE).

Entrada : el .zip descargado de cartografia.ine.mx (contiene un .7z por entidad).
Salida  : datos/shp/01 AGUASCALIENTES/<CAPA>.shp|.shx|.dbf|.prj|.cpg

Uso:
    python3 -I pipeline/00_extraer_capas.py /ruta/bgd_1_Shapefile.zip
"""
import sys
import zipfile
from pathlib import Path

import py7zr

ROOT = Path(__file__).resolve().parent.parent
DESTINO = ROOT / "datos" / "shp"
TMP_ZIP = ROOT / "datos" / "_zip"

# Capas que usa el pipeline (el .7z trae ~45; solo extraemos estas)
CAPAS = [
    "SECCION", "MUNICIPIO", "ENTIDAD", "MANCHA_URBANA", "COLONIA",
    "VIALIDAD", "AUTOPISTA",
]
# El INE mezcla mayúsculas/minúsculas en las extensiones (.DBF vs .dbf)
EXTENSIONES = [".shp", ".shx", ".dbf", ".DBF", ".prj", ".cpg", ".CPG"]


def main(zip_path: str) -> None:
    TMP_ZIP.mkdir(parents=True, exist_ok=True)
    DESTINO.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path) as z:
        sietez = [n for n in z.namelist() if n.lower().endswith(".7z")]
        if not sietez:
            sys.exit("El zip no contiene ningún .7z; ¿es el shapefile del INE?")
        z.extract(sietez[0], TMP_ZIP)
    archivo_7z = TMP_ZIP / sietez[0]

    quiero = {c + e for c in CAPAS for e in EXTENSIONES}
    with py7zr.SevenZipFile(archivo_7z, mode="r") as z7:
        objetivos = [n for n in z7.getnames() if n.split("/")[-1] in quiero]
        z7.extract(path=DESTINO, targets=objetivos)

    print(f"Extraídos {len(objetivos)} archivos en {DESTINO}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
