"""
Distrito Digital · App de Captura de Afiliados (INE)
-----------------------------------------------------
App privada (requiere login) para digitalizar el proceso que antes se
hacía en papel: capturar copia de la credencial de elector de cada
afiliado, organizada por sección electoral, con detección de duplicados
por clave de elector / CURP.

Uso exclusivo interno de Distrito Digital. Contiene datos personales
sensibles (dato personal + opinión/afiliación política) - NO exponer
sin autenticación, NO desplegar como sitio estático público.
"""

import base64
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request, Form, UploadFile, File, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from itsdangerous import URLSafeSerializer, BadSignature
from pymongo import MongoClient, ASCENDING
from pymongo.errors import DuplicateKeyError

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

APP_TITLE = os.getenv("APP_TITLE", "Distrito Digital · Captura de Afiliados")
APP_PASSWORD = os.getenv("APP_PASSWORD", "cambia-esta-contrasena")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "distrito_digital_captura")

signer = URLSafeSerializer(SECRET_KEY, salt="captura-session")

# ---------------------------------------------------------------------------
# Datos de referencia de secciones (para validar / poblar el formulario)
# ---------------------------------------------------------------------------
with open(BASE_DIR / "secciones_ref.json", encoding="utf-8") as f:
    SECCIONES_REF = json.load(f)

SECCIONES_SET = {(s["sec"], s["mun"]) for s in SECCIONES_REF["secciones"]}
MUNICIPIOS = SECCIONES_REF["municipios"]  # {"1": "AGUASCALIENTES", ...}
SECCIONES_POR_MUN = {}
for s in SECCIONES_REF["secciones"]:
    SECCIONES_POR_MUN.setdefault(s["mun"], []).append(s["sec"])
for mun in SECCIONES_POR_MUN:
    SECCIONES_POR_MUN[mun].sort()

# ---------------------------------------------------------------------------
# Mongo
# ---------------------------------------------------------------------------
client = MongoClient(MONGO_URI)
db = client[MONGO_DB_NAME]
afiliados = db["afiliados"]

# Índices: clave de elector única (evita duplicados exactos), y por sección
# para listar rápido. CURP con índice simple (no único: dos personas nunca
# comparten CURP en teoría, pero preferimos no romper la captura si hay un
# error de dedo - solo advertir, no bloquear duro por CURP).
afiliados.create_index([("clave_elector", ASCENDING)], unique=True, sparse=True)
afiliados.create_index([("municipio", ASCENDING), ("seccion", ASCENDING)])
afiliados.create_index([("curp", ASCENDING)])

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(title=APP_TITLE)
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
if (BASE_DIR / "static").exists():
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


def get_session(request: Request) -> dict:
    cookie = request.cookies.get("dd_session")
    if not cookie:
        return {}
    try:
        return signer.loads(cookie)
    except BadSignature:
        return {}


def require_login(request: Request):
    session = get_session(request)
    if not session.get("logged_in"):
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return session


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------
@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    session = get_session(request)
    if session.get("logged_in"):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        "login.html", {"request": request, "app_title": APP_TITLE, "error": None}
    )


@app.post("/login")
def login_submit(request: Request, password: str = Form(...)):
    if password != APP_PASSWORD:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "app_title": APP_TITLE, "error": "Contraseña incorrecta"},
            status_code=401,
        )
    resp = RedirectResponse("/", status_code=303)
    cookie_value = signer.dumps({"logged_in": True, "ts": datetime.now(timezone.utc).isoformat()})
    resp.set_cookie("dd_session", cookie_value, httponly=True, samesite="lax", max_age=60 * 60 * 12)
    return resp


@app.get("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie("dd_session")
    return resp


# ---------------------------------------------------------------------------
# Helper: convierte UploadFile -> data URL base64 (para guardar en Mongo)
# ---------------------------------------------------------------------------
async def file_to_b64(upload: UploadFile | None) -> str | None:
    if upload is None or not upload.filename:
        return None
    content = await upload.read()
    if not content:
        return None
    mime = upload.content_type or "image/jpeg"
    encoded = base64.b64encode(content).decode("ascii")
    return f"data:{mime};base64,{encoded}"


# ---------------------------------------------------------------------------
# Home -> formulario de captura
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def home(request: Request, seccion: int | None = None, municipio: int | None = None):
    session = get_session(request)
    if not session.get("logged_in"):
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(
        "capture.html",
        {
            "request": request,
            "app_title": APP_TITLE,
            "municipios": MUNICIPIOS,
            "secciones_por_mun": SECCIONES_POR_MUN,
            "preselect_seccion": seccion,
            "preselect_municipio": municipio,
            "mensaje": None,
            "duplicado": None,
        },
    )


# ---------------------------------------------------------------------------
# Guardar captura
# ---------------------------------------------------------------------------
@app.post("/capturar")
async def capturar(
    request: Request,
    nombre: str = Form(...),
    apellidos: str = Form(...),
    sexo: str = Form(...),
    fecha_nacimiento: str = Form(...),
    direccion: str = Form(...),
    curp: str = Form(...),
    clave_elector: str = Form(...),
    municipio: int = Form(...),
    seccion: int = Form(...),
    foto_frente: UploadFile | None = File(None),
    foto_reverso: UploadFile | None = File(None),
):
    session = get_session(request)
    if not session.get("logged_in"):
        return RedirectResponse("/login", status_code=303)

    # Validación server-side: ningún campo de datos puede llegar vacío
    # (la foto sí es opcional). Esto respalda el "required" del formulario
    # por si alguien manda la petición sin pasar por el navegador.
    campos = {
        "Nombre": nombre, "Apellidos": apellidos, "Sexo": sexo,
        "Fecha de nacimiento": fecha_nacimiento, "Dirección": direccion,
        "CURP": curp, "Clave de elector": clave_elector,
    }
    faltantes = [k for k, v in campos.items() if not v or not v.strip()]
    if faltantes:
        return templates.TemplateResponse(
            "capture.html",
            {
                "request": request,
                "app_title": APP_TITLE,
                "municipios": MUNICIPIOS,
                "secciones_por_mun": SECCIONES_POR_MUN,
                "preselect_seccion": seccion,
                "preselect_municipio": municipio,
                "mensaje": None,
                "duplicado": None,
                "error": "Faltan campos obligatorios: " + ", ".join(faltantes),
            },
            status_code=400,
        )

    if (seccion, municipio) not in SECCIONES_SET:
        return templates.TemplateResponse(
            "capture.html",
            {
                "request": request,
                "app_title": APP_TITLE,
                "municipios": MUNICIPIOS,
                "secciones_por_mun": SECCIONES_POR_MUN,
                "preselect_seccion": seccion,
                "preselect_municipio": municipio,
                "mensaje": None,
                "duplicado": None,
                "error": "Esa sección no pertenece a ese municipio. Verifica los datos.",
            },
            status_code=400,
        )

    clave_elector_norm = clave_elector.strip().upper()
    curp_norm = curp.strip().upper()

    # --- Chequeo de duplicado antes de guardar ---
    existente = None
    if clave_elector_norm:
        existente = afiliados.find_one({"clave_elector": clave_elector_norm})
    if not existente and curp_norm:
        existente = afiliados.find_one({"curp": curp_norm})

    if existente:
        return templates.TemplateResponse(
            "capture.html",
            {
                "request": request,
                "app_title": APP_TITLE,
                "municipios": MUNICIPIOS,
                "secciones_por_mun": SECCIONES_POR_MUN,
                "preselect_seccion": seccion,
                "preselect_municipio": municipio,
                "mensaje": None,
                "error": None,
                "duplicado": {
                    "nombre": f"{existente.get('nombre','')} {existente.get('apellidos','')}",
                    "seccion": existente.get("seccion"),
                    "municipio": MUNICIPIOS.get(str(existente.get("municipio")), ""),
                    "fecha_captura": existente.get("fecha_captura"),
                },
            },
        )

    frente_b64 = await file_to_b64(foto_frente)
    reverso_b64 = await file_to_b64(foto_reverso)

    doc = {
        "_id": str(uuid.uuid4()),
        "nombre": nombre.strip(),
        "apellidos": apellidos.strip(),
        "sexo": sexo,
        "fecha_nacimiento": fecha_nacimiento.strip(),
        "direccion": direccion.strip(),
        "curp": curp_norm,
        "clave_elector": clave_elector_norm or None,
        "municipio": municipio,
        "seccion": seccion,
        "foto_frente_b64": frente_b64,
        "foto_reverso_b64": reverso_b64,
        "fecha_captura": datetime.now(timezone.utc).isoformat(),
    }

    try:
        afiliados.insert_one(doc)
    except DuplicateKeyError:
        return templates.TemplateResponse(
            "capture.html",
            {
                "request": request,
                "app_title": APP_TITLE,
                "municipios": MUNICIPIOS,
                "secciones_por_mun": SECCIONES_POR_MUN,
                "preselect_seccion": seccion,
                "preselect_municipio": municipio,
                "mensaje": None,
                "error": "Esa clave de elector ya estaba registrada (guardado justo antes por alguien más).",
                "duplicado": None,
            },
            status_code=409,
        )

    return templates.TemplateResponse(
        "capture.html",
        {
            "request": request,
            "app_title": APP_TITLE,
            "municipios": MUNICIPIOS,
            "secciones_por_mun": SECCIONES_POR_MUN,
            "preselect_seccion": seccion,
            "preselect_municipio": municipio,
            "mensaje": f"Guardado correctamente: {nombre} {apellidos} · Sección {seccion}",
            "error": None,
            "duplicado": None,
        },
    )


# ---------------------------------------------------------------------------
# Listado / "stack digital" por sección
# ---------------------------------------------------------------------------
@app.get("/seccion/{municipio}/{seccion}", response_class=HTMLResponse)
def ver_seccion(request: Request, municipio: int, seccion: int):
    session = get_session(request)
    if not session.get("logged_in"):
        return RedirectResponse("/login", status_code=303)

    registros = list(
        afiliados.find({"municipio": municipio, "seccion": seccion}).sort("fecha_captura", -1)
    )
    return templates.TemplateResponse(
        "list.html",
        {
            "request": request,
            "app_title": APP_TITLE,
            "municipio_nombre": MUNICIPIOS.get(str(municipio), municipio),
            "municipio": municipio,
            "seccion": seccion,
            "registros": registros,
            "total": len(registros),
        },
    )


@app.get("/api/existe")
def existe_afiliado(clave_elector: str = "", curp: str = "", session: dict = Depends(require_login)):
    """Chequeo rápido en vivo (AJAX) mientras se escribe, sin recargar la página."""
    q = []
    if clave_elector.strip():
        q.append({"clave_elector": clave_elector.strip().upper()})
    if curp.strip():
        q.append({"curp": curp.strip().upper()})
    if not q:
        return JSONResponse({"existe": False})
    doc = afiliados.find_one({"$or": q})
    if not doc:
        return JSONResponse({"existe": False})
    return JSONResponse(
        {
            "existe": True,
            "nombre": f"{doc.get('nombre','')} {doc.get('apellidos','')}",
            "seccion": doc.get("seccion"),
            "municipio": MUNICIOS_SAFE(doc.get("municipio")),
        }
    )


def MUNICIOS_SAFE(mun):
    return MUNICIPIOS.get(str(mun), mun)
