# Distrito Digital · App de Captura de Afiliados

App privada (con login) para digitalizar la captura de credenciales de
elector por sección electoral, reemplazando el proceso en papel.
Contiene datos personales sensibles — **nunca la despliegues sin
contraseña ni la subas a un sitio estático/público (GitHub Pages, etc.)**.

## Qué hace

- Formulario de captura manual: nombre, apellidos, sexo, fecha de
  nacimiento, domicilio, CURP y clave de elector son **obligatorios**.
  Las fotos (frente/reverso de la credencial) son **opcionales**.
- Verifica automáticamente que la sección pertenezca al municipio
  correcto (usa el mismo catálogo de 736 secciones del mapa electoral).
- Detecta duplicados por clave de elector / CURP antes de guardar
  (con aviso en vivo mientras escribes, sin recargar la página).
- Al guardar, limpia el formulario para seguir capturando en la misma
  sección sin tener que reseleccionar municipio/sección cada vez.
- Vista de "stack digital" por sección (`/seccion/{municipio}/{seccion}`)
  — la versión digital de las carpetas físicas.

## 1. Requisitos previos

- Una base de datos MongoDB. Opciones rápidas:
  - **MongoDB Atlas** (gratis para empezar): https://www.mongodb.com/cloud/atlas/register
  - Un plugin de MongoDB dentro de tu proyecto de **Railway**
- Python 3.11+ si quieres probarlo local antes de subirlo

## 2. Configurar variables de entorno

Copia `.env.example` a `.env` y llena tus valores:

```
cp .env.example .env
```

- `MONGO_URI`: tu cadena de conexión de MongoDB
- `APP_PASSWORD`: la contraseña para entrar a la app (compártela solo
  con tu equipo de captura)
- `SECRET_KEY`: genera una con:
  ```
  python3 -c "import secrets; print(secrets.token_hex(32))"
  ```

## 3. Probarlo en tu computadora (opcional, antes de subirlo)

```bash
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Abre http://localhost:8000 — te pedirá la contraseña de `APP_PASSWORD`.

## 4. Desplegar en Railway

1. Crea un nuevo proyecto en Railway y conéctalo a un repo de GitHub
   con esta carpeta (o sube el código directo con la CLI de Railway).
2. En **Variables**, agrega `MONGO_URI`, `APP_PASSWORD`, `SECRET_KEY`,
   `APP_TITLE` (los mismos valores de tu `.env`, nunca subas el `.env`
   real a GitHub — agrégalo a tu `.gitignore`).
3. Railway detecta Python automáticamente. Como comando de arranque usa:
   ```
   uvicorn main:app --host 0.0.0.0 --port $PORT
   ```
4. Genera un dominio (Railway te da uno gratis tipo
   `tu-proyecto.up.railway.app`, o puedes conectar un subdominio tuyo
   como `captura.distrito.digital` desde la pestaña de Networking).

## 5. Conectar con el mapa electoral

Una vez que tengas tu URL real (ej. `https://captura.distrito.digital`),
en los archivos `mapa_electoral_aguascalientes_capital.html` y
`mapa_electoral_aguascalientes_estado.html` busca esta línea cerca del
inicio del `<script>` y reemplázala con tu URL real:

```js
const CAPTURA_APP_URL = ""; // <- pon aquí tu URL, ej: "https://captura.distrito.digital"
```

Con eso aparecerá un botón "🗂️ Ver capturas de esta sección" en el
panel lateral del mapa, que abre esta app ya filtrada en la sección
que seleccionaste.

## Notas de seguridad

- Esta app usa una sola contraseña compartida para todo el equipo.
  Es un punto de partida razonable para un equipo pequeño; si crece,
  lo siguiente sería agregar usuarios individuales con su propia
  contraseña (te puedo ayudar a extenderlo cuando llegue ese momento).
- Las fotos se guardan codificadas dentro del mismo documento de
  MongoDB (no requiere configurar almacenamiento de archivos aparte).
  Si el volumen de fotos crece mucho (varios miles), lo ideal sería
  migrar a GridFS o a un bucket S3-compatible — aviso cuando se acerque
  ese momento.
- Cambia `APP_PASSWORD` y `SECRET_KEY` por valores fuertes y únicos
  antes de usarla con datos reales; los del `.env.example` son solo
  ejemplo.
