"""
Etapa 4 - Calles colindantes de cada sección.

Para localizar una sección sin colonias registradas se calcula qué calles
tocan su perímetro, usando TODA la capa VIALIDAD (principales, secundarias y
locales), no solo las avenidas que se dibujan.

Método:
  1. Perímetro de la sección (boundary) con buffer de 22 m.
  2. Calles cuyo trazo intersecta ese buffer (índice espacial para velocidad).
  3. Se suma, por nombre, la longitud del tramo que cae dentro del buffer.
  4. Se descartan nombres con menos de 15 m de traslape y se conservan los
     8 con más traslape (las más relevantes para ubicar la sección).

Salida: datos/salida/calles_por_seccion.json   {"<mun>_<sec>": [nombres...]}
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # necesario al correr con `python3 -I`

import json

from comun import SALIDA, cargar

BUFFER_M = 22        # ancho de la franja alrededor del perímetro
MIN_TRASLAPE_M = 15  # traslape mínimo para considerar que la calle "colinda"
MAX_CALLES = 8

vial = cargar("VIALIDAD")
vial = vial[vial.NOMBRE.notna() & (vial.NOMBRE.str.strip() != "")].copy()
indice = vial.sindex

sec = cargar("SECCION").reset_index(drop=True)
franjas = sec.geometry.boundary.buffer(BUFFER_M)

resultado = {}
for i, franja in franjas.items():
    llave = f"{int(sec.loc[i, 'municipio'])}_{int(sec.loc[i, 'seccion'])}"
    candidatos = vial.iloc[list(indice.intersection(franja.bounds))]
    candidatos = candidatos[candidatos.geometry.intersects(franja)]
    traslape = {}
    for _, calle in candidatos.iterrows():
        recorte = calle.geometry.intersection(franja)
        largo = 0 if recorte.is_empty else recorte.length
        nombre = calle["NOMBRE"].strip()
        traslape[nombre] = traslape.get(nombre, 0) + largo
    ordenadas = sorted(traslape.items(), key=lambda kv: -kv[1])
    resultado[llave] = [n for n, largo in ordenadas if largo > MIN_TRASLAPE_M][:MAX_CALLES]

destino = SALIDA / "calles_por_seccion.json"
destino.write_text(json.dumps(resultado, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
vacias = sum(1 for v in resultado.values() if not v)
print(f"Secciones procesadas: {len(resultado)} | sin calles detectadas: {vacias}")
print(f"-> {destino}")
