"""
Etapa 5 - Integrar capas y generar los HTML finales autocontenidos.

1. Agrega 'vialidad' (etapa 3) y 'calles' por sección (etapa 4) a cada GeoJSON.
2. Incrusta el JSON en la plantilla (marcador __GEO_JSON__) -> un solo .html
   sin backend, listo para publicar en cualquier hosting estático.

Salida: docs/mapas/mapa_electoral_aguascalientes_capital.html  y  ..._estado.html
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # necesario al correr con `python3 -I`

import json

from comun import ROOT, SALIDA

PLANTILLAS = ROOT / "plantillas"
MAPAS = ROOT / "docs" / "mapas"
MAPAS.mkdir(parents=True, exist_ok=True)

calles = json.loads((SALIDA / "calles_por_seccion.json").read_text(encoding="utf-8"))

for alcance in ("capital", "estado"):
    geo = json.loads((SALIDA / f"geo_ags_{alcance}.json").read_text(encoding="utf-8"))
    geo["vialidad"] = json.loads((SALIDA / f"vialidad_{alcance}.json").read_text(encoding="utf-8"))

    for s in geo["secciones"]:
        mun = 1 if alcance == "capital" else s["mun"]
        s["calles"] = calles.get(f"{mun}_{s['sec']}", [])

    geo_json = json.dumps(geo, ensure_ascii=False, separators=(",", ":"))
    plantilla = (PLANTILLAS / f"mapa_{alcance}.template.html").read_text(encoding="utf-8")
    html = plantilla.replace("__GEO_JSON__", geo_json)

    destino = MAPAS / f"mapa_electoral_aguascalientes_{alcance}.html"
    destino.write_text(html, encoding="utf-8")

    con_calles = sum(1 for s in geo["secciones"] if s["calles"])
    print(f"{alcance}: {len(geo['secciones'])} secciones ({con_calles} con calles), "
          f"{len(geo['vialidad'])} tramos de vialidad, {destino.stat().st_size/1024/1024:.2f} MB")
