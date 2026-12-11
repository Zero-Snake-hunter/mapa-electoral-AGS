# Mapa Electoral AGS

> **Uso exclusivo Distrito Digital.** Herramientas internas de análisis territorial electoral para el estado y el municipio de Aguascalientes.

Este repositorio contiene tres cosas que trabajan juntas:

| Pieza | Qué es | Dónde vive |
|---|---|---|
| **Mapa del municipio de Aguascalientes** | 552 secciones electorales clicables, con colonias, avenidas y calles colindantes | `docs/mapas/mapa_electoral_aguascalientes_capital.html` |
| **Mapa del estado de Aguascalientes** | 736 secciones, 11 municipios, selector municipio → sección | `docs/mapas/mapa_electoral_aguascalientes_estado.html` |
| **App de captura de afiliados** | Backend privado (login) para capturar credenciales de elector por sección | `captura_app/` |

Los mapas son **archivos HTML autocontenidos** (sin backend): se abren con doble clic o se suben a cualquier hosting estático. La app de captura es un servicio aparte, porque maneja datos personales.

---

## Contenido del repositorio

```
mapa-electoral-AGS/
├── docs/                   Sitio publicado en GitHub Pages (index, mapas/, demo/)
│   └── mapas/              HTML finales (generados por el pipeline)
├── plantillas/             HTML + CSS + JS de cada mapa, con el marcador __GEO_JSON__
├── pipeline/               Scripts que convierten el shapefile del INE en los mapas
│   ├── 00_extraer_capas.py
│   ├── 01_geo_capital.py
│   ├── 02_geo_estado.py
│   ├── 03_vialidad.py
│   ├── 04_calles_colindantes.py
│   ├── 05_ensamblar_html.py
│   ├── comun.py
│   └── requirements.txt
├── captura_app/            App FastAPI + MongoDB (ver su propio README)
└── datos/                  (ignorado por git) shapefile extraído y JSON intermedios
```

---

## Cómo se hizo

### 1. Origen de los datos

La fuente es el **Marco Geográfico Seccional (MGS) del INE**, que es público y se descarga desde <https://cartografia.ine.mx/sige8/productosCartograficos/bases> eligiendo la entidad **Aguascalientes**. El archivo que se usó fue `bgd_1_Shapefile.zip`.

Detalles que conviene saber del archivo:

- El `.zip` contiene a su vez un **`.7z`** (`01 AGUASCALIENTES.7z`) con unas 45 capas en formato shapefile.
- Las capas vienen en **CRS proyectado (metros)**, no en latitud/longitud. Esto importa: las tolerancias de simplificación y los buffers se expresan en metros, y solo al final se reproyecta a WGS84 (EPSG:4326), que es lo que espera Leaflet.
- Las extensiones mezclan mayúsculas y minúsculas (`.DBF` en unas capas, `.dbf` en otras), por eso el extractor prueba ambas variantes.

Capas que se usan:

| Capa | Para qué |
|---|---|
| `SECCION` | Polígonos de las secciones (atributos: sección, municipio, distrito federal y local) |
| `MUNICIPIO` | Límite y nombre de los 11 municipios |
| `ENTIDAD` | Límite estatal |
| `MANCHA_URBANA` | Zonas urbanas (contexto visual) |
| `COLONIA` | Colonias, fraccionamientos, etc. (nombre y clasificación) |
| `VIALIDAD` | Calles (se usan todas para "calles colindantes"; solo las principales se dibujan) |
| `AUTOPISTA` | Autopistas |

No se incluyen en el repositorio: el shapefile es público pero pesa varios MB y se regenera descargándolo del INE.

### 2. Pipeline de procesamiento

Cada etapa es un script independiente en `pipeline/`. Todas leen de `datos/shp/` y escriben en `datos/salida/`.

**Etapa 0 — Extraer capas** (`00_extraer_capas.py`)
Abre el `.zip`, saca el `.7z` y extrae solo las 7 capas necesarias con `py7zr`.

**Etapa 1 — GeoJSON del municipio capital** (`01_geo_capital.py`)
1. Filtra `municipio == 1` (Aguascalientes) → **552 secciones**.
2. **Simplifica** cada geometría con `shapely.simplify(tolerancia, preserve_topology=True)` *antes* de reproyectar, para que la tolerancia sea en metros (secciones 1.5 m, límite municipal 3 m, mancha 3 m, colonias 1 m). Así el HTML pesa ~1 MB en vez de decenas.
3. Reproyecta a WGS84 y convierte cada polígono a "anillos" `[[lng, lat], …]` redondeados a 6 decimales (~10 cm).
4. Los `MultiPolygon` se "explotan" a polígonos simples.
5. **Colonias → secciones**: para cada colonia se calcula su **centroide** y se busca (`geopandas.sjoin`, predicado `within`) en qué sección cae. Así cada sección lista "sus" colonias.
6. Cada sección se guarda con su distrito federal (`df`) y local (`dl`).

**Etapa 2 — GeoJSON del estado** (`02_geo_estado.py`)
Igual que la etapa 1 sin filtrar por municipio y con tolerancias algo mayores (secciones 2 m, municipios 4 m, estado 5 m, mancha 4 m, colonias 1.5 m). Cada sección lleva además su municipio (`mun`). El número de sección es **único a nivel estatal** (736 de 736 distintos), pero el mapa del estado igual identifica por `(municipio, sección)`.

**Etapa 3 — Avenidas principales** (`03_vialidad.py`)
`VIALIDAD` trae ~21,400 tramos con `CATEGORIA` 1/2/3. Dibujarlos todos saturaría el mapa, así que solo se dibujan:
- `CATEGORIA = 1` (principales), y
- las `AUTOPISTA` (línea punteada dorada distinta).

Resultado: 190 tramos en la capital y 258 en el estado (≈55–62 KB de JSON).

**Etapa 4 — Calles colindantes** (`04_calles_colindantes.py`)
Sirve para ubicar una sección aunque no tenga colonias registradas. Para cada una de las 736 secciones:
1. Se toma su **perímetro** y se le aplica un **buffer de 22 m**.
2. Se buscan las calles (de **toda** la capa `VIALIDAD`, no solo las principales; con índice espacial `sindex` por velocidad) que cruzan esa franja.
3. Por nombre, se suma la **longitud del tramo que cae dentro de la franja**.
4. Se descartan nombres con **menos de 15 m** de traslape y se conservan las **8** con más traslape.

En el HTML solo se incrusta la lista de nombres ya resuelta, no las 21,000 geometrías, por eso el archivo no crece. Ejemplo (sección 57): *General Miguel Francisco Barragán, Independencia, Convención de 1914 Norte, …*. Quedan 16 secciones (rurales) sin calles detectadas.

**Etapa 5 — Ensamblar los HTML** (`05_ensamblar_html.py`)
Agrega `vialidad` y `calles` a cada GeoJSON e incrusta el JSON completo dentro de la plantilla HTML (reemplazando `__GEO_JSON__`). El resultado es un único `.html` de ~1.1 MB (capital) y ~2.3 MB (estado).

### 3. Los mapas (frontend)

Stack: **Leaflet 1.9.4** (CDN) + mapa base oscuro de **CARTO** + CSS/JS a mano, sin framework. Estilo (colores, tipografías Syne / DM Sans / DM Mono, ribbon "Uso exclusivo Distrito Digital") heredado del dashboard de Huejutla de Reyes que sirvió de modelo.

Lo que hace cada mapa:
- Secciones clicables; al seleccionar una, se resalta y se hace zoom.
- Selector de sección (en el estado: municipio → sección en cascada; las secciones se colorean por municipio).
- Tooltip con sección, distrito federal y distrito local.
- Panel lateral con **colonias** de la sección (cada una abre Google Maps) y, debajo, **calles colindantes** como chips clicables con área táctil amplia para móvil.
- Capas activables: mancha urbana, avenidas principales, límites de colonias.
- **Nombres de avenidas sobre el mapa** en texto semitransparente, que aparecen solo desde el zoom 14 para no saturar.
- Botón "🗂️ Ver capturas de esta sección" hacia la app de captura (ver más abajo; está apagado hasta configurar la URL).

Las manzanas (13,242 solo en la capital) **no** se incluyeron: hubieran disparado el tamaño del archivo y por ahora el objetivo son secciones.

### 4. Regenerar todo desde cero

```bash
pip install -r pipeline/requirements.txt

# 1) descargar el shapefile de Aguascalientes desde cartografia.ine.mx
# 2) correr el pipeline
python3 -I pipeline/00_extraer_capas.py /ruta/a/bgd_1_Shapefile.zip
python3 -I pipeline/01_geo_capital.py
python3 -I pipeline/02_geo_estado.py
python3 -I pipeline/03_vialidad.py
python3 -I pipeline/04_calles_colindantes.py
python3 -I pipeline/05_ensamblar_html.py
```

Los HTML quedan en `docs/mapas/`. Regenerarlos desde el zip original produce archivos **idénticos byte a byte** a los publicados (verificado al armar este repositorio).

Para cambiar el diseño o la lógica de un mapa se edita la plantilla en `plantillas/` y se corre la etapa 5. El GeoJSON no hace falta regenerarlo.

---

## App de captura de afiliados (`captura_app/`)

Servicio **separado** de los mapas porque guarda datos personales sensibles (credencial de elector + afiliación política). **Nunca debe publicarse como sitio estático ni sin login.**

- **Stack:** FastAPI + MongoDB (pymongo) + plantillas Jinja2.
- **Captura manual** (sin IA): nombre, apellidos, sexo, fecha de nacimiento, domicilio, CURP y clave de elector son **obligatorios**; las fotos de frente y reverso son **opcionales**. Se valida en el navegador (`required`) y de nuevo en el servidor.
- Valida que la sección **pertenezca al municipio** elegido, usando el mismo catálogo de 736 secciones (`secciones_ref.json`, exportado del GeoJSON del estado).
- **Detección de duplicados** por clave de elector (índice único en Mongo) y por CURP, con aviso en vivo mientras se escribe. Esto ataca el problema original de copias repetidas de una misma credencial en varias carpetas físicas.
- Al guardar, el formulario se limpia pero **conserva municipio y sección** para capturar de corrido.
- Vista por sección (`/seccion/{municipio}/{seccion}`): el "stack digital" que reemplaza las carpetas.
- Login con una contraseña compartida y cookie de sesión firmada (`itsdangerous`, 12 h).
- Las fotos se guardan en base64 dentro del documento de Mongo. Sirve para volúmenes pequeños; con miles de fotos conviene migrar a GridFS o a un bucket S3-compatible.

Despliegue paso a paso (Railway + MongoDB Atlas): ver [`captura_app/README.md`](captura_app/README.md).

### Conexión mapa ↔ captura

En cada plantilla hay una constante vacía:

```js
const CAPTURA_APP_URL = "";   // ej. "https://captura.tudominio.com"
```

Con la URL real, el botón "Ver capturas de esta sección" aparece en el panel lateral y abre `/seccion/{municipio}/{seccion}`. Después de editar la plantilla, se vuelve a correr la etapa 5 (o se edita el HTML final directamente).

---

## Privacidad y seguridad

- Este repositorio **no contiene datos personales**: ni capturas, ni credenciales, ni fotos. El `.gitignore` excluye `.env`, `datos/`, y archivos `*.csv` / `*.xlsx` para evitar subirlos por accidente.
- Los datos del shapefile (INE) son **agregados y públicos**. Los mapas muestran secciones, colonias y calles; **no** muestran personas.
- Los datos capturados con la app (nombre, CURP, clave de elector, domicilio, fotografía + afiliación política) son **datos personales sensibles** bajo la LFPDPPP. Requieren aviso de privacidad, consentimiento por escrito y medidas de seguridad. Hoy el único respaldo es una cláusula de confidencialidad firmada al entregar la copia de la credencial; **no existe un proceso formal de afiliación** y conviene definirlo antes de operar con volumen.
- La contraseña compartida es un punto de partida para un equipo pequeño. Si el equipo crece: usuarios individuales, roles por municipio/sección y bitácora de accesos.
- Cualquier HTML publicado (GitHub Pages, hosting) es público para quien tenga el enlace; que no esté enlazado en un menú **no** lo protege.

---

## Limitaciones conocidas

1. **Cobertura de colonias por centroide.** Cada colonia se asigna a *una sola* sección: la que contiene su centroide. Una colonia grande que abarca varias secciones aparece solo en una; el resto muestra "Sin colonias registradas". Resultado actual: **255 de 552 secciones de la capital (46%) y 269 de 736 del estado (37%) no listan colonias**. Para esas secciones las **calles colindantes** son la referencia útil.
   *Mejora posible:* asignar por intersección de polígonos con un umbral de área mínima (una colonia aparece en toda sección que cubra, digamos, más de X% de su superficie).
2. **Calles colindantes.** Dependen del buffer de 22 m y del umbral de 15 m; en secciones muy irregulares pueden faltar calles cortas o incluirse alguna paralela cercana. El tope es 8 por sección.
3. **Simplificación geométrica.** Los límites están simplificados 1–5 m; sirven para ubicar y analizar, no como cartografía oficial.
4. **Vigencia.** La demarcación es la del MGS descargado. Si el INE redistrita, hay que volver a descargar y regenerar.
5. **KPIs de las plantillas.** Los totales de las tarjetas (552 secciones, 690 colonias, 1,221 km², etc.) están escritos en la plantilla, no calculados; si se actualizan los datos hay que revisarlos.

## Pendientes / siguientes pasos

- [ ] Capa de **Lista Nominal / Padrón por sección** (conteo agregado, sin nombres), como la hoja de padrón del dashboard de Huejutla.
- [ ] Desplegar la app de captura y fijar `CAPTURA_APP_URL` en los mapas.
- [ ] Mejorar la asignación de colonias (limitación 1).
- [ ] Capa opcional de manzanas con carga diferida.
- [ ] Enlace cruzado entre el mapa de la capital y el del estado.
- [ ] Usuarios individuales y roles en la app de captura.

---

## Créditos y fuentes

- Cartografía: **INE** — Marco Geográfico Seccional, Aguascalientes.
- Mapa base: © CARTO, © colaboradores de OpenStreetMap.
- Librerías: Leaflet, GeoPandas, Shapely, py7zr, FastAPI, pymongo.
- Diseño de referencia: dashboard electoral de Huejutla de Reyes, Hidalgo (Distrito Digital).

Distrito Digital · distrito.digital · contacto@distrito.digital
