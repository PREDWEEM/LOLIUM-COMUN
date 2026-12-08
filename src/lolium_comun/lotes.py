"""Lotes del usuario: guarda y recupera la fecha de primeras plántulas, la siembra prevista, la infestación y los conteos
de cada lote, por usuario, localidad y campaña.

El usuario se identifica con su cuenta de la web PREDWEEM (Firebase Authentication, email y contraseña):

* al abrir la app desde la web con la sesión iniciada, el enlace trae el token de la sesión (parámetro ``t``, vale una
  hora); la app lo toma y lo quita de la dirección;
* si se entra directo a la app, se puede ingresar ahí con el mismo email y contraseña.

Los datos se guardan en Cloud Firestore con el token del propio usuario (API REST), en
``usuarios/{uid}/lotes/{lote}``. No hace falta ninguna clave secreta en la app: la regla de seguridad de Firestore deja
leer y escribir a cada usuario solo sus lotes::

    rules_version = '2';
    service cloud.firestore {
      match /databases/{database}/documents {
        match /usuarios/{uid}/lotes/{lote} {
          allow read, write: if request.auth != null && request.auth.uid == uid;
        }
      }
    }

La configuración (pública, la misma de ``acceso-config.js`` de la web) se puede cambiar con las variables de entorno
``PREDWEEM_FIREBASE_API_KEY`` y ``PREDWEEM_FIREBASE_PROYECTO``.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
import unicodedata
from datetime import datetime, timezone

import pandas as pd
import requests
import streamlit as st

API_KEY = os.environ.get("PREDWEEM_FIREBASE_API_KEY", "AIzaSyDYSHnN-eRPtifZBlamYM3Xg8Nsc3oCASc")
PROYECTO = os.environ.get("PREDWEEM_FIREBASE_PROYECTO", "predweem-2db5d")
URL_INGRESO = "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"
URL_RENOVAR = "https://securetoken.googleapis.com/v1/token"
URL_DOCS = f"https://firestore.googleapis.com/v1/projects/{PROYECTO}/databases/(default)/documents"
CLAVE = "predweem_usuario"  # sesión en st.session_state: {uid, email, token, renovar, vence}
TIEMPO = 15  # segundos de espera de cada pedido


class ErrorLotes(Exception):
    """Error al ingresar o al leer o guardar lotes, con un mensaje para mostrar."""


# ---------------------------------------------------------------------------------------------------------------------
# sesión
# ---------------------------------------------------------------------------------------------------------------------
def _payload(token: str) -> dict:
    """Contenido del token (sin verificar la firma: la verifica Firestore en cada pedido)."""
    try:
        parte = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(parte + "=" * (-len(parte) % 4)))
    except Exception as e:  # noqa: BLE001
        raise ErrorLotes("El enlace de ingreso no es válido.") from e


def sesion_desde_token(token: str) -> dict:
    p = _payload(token)
    if p.get("aud") != PROYECTO or not p.get("user_id"):
        raise ErrorLotes("El enlace de ingreso no corresponde a PREDWEEM.")
    if float(p.get("exp", 0)) < time.time():
        raise ErrorLotes("El enlace de ingreso venció: vuelva a abrir la app desde la web o ingrese acá.")
    return {"uid": p["user_id"], "email": p.get("email", ""), "token": token, "renovar": None, "vence": float(p["exp"])}


def ingresar(email: str, clave: str) -> dict:
    """Ingreso con email y contraseña de la cuenta PREDWEEM."""
    try:
        r = requests.post(URL_INGRESO, params={"key": API_KEY}, timeout=TIEMPO,
                          json={"email": email.strip(), "password": clave, "returnSecureToken": True})
    except requests.RequestException as e:
        raise ErrorLotes("No se pudo conectar con el servicio de ingreso.") from e
    if r.status_code != 200:
        codigo = r.json().get("error", {}).get("message", "") if r.headers.get("content-type", "").startswith("application/json") else ""
        if codigo.startswith(("INVALID_LOGIN_CREDENTIALS", "INVALID_PASSWORD", "EMAIL_NOT_FOUND", "INVALID_EMAIL")):
            raise ErrorLotes("Email o contraseña incorrectos.")
        if codigo.startswith("USER_DISABLED"):
            raise ErrorLotes("La cuenta está deshabilitada.")
        if codigo.startswith("TOO_MANY_ATTEMPTS"):
            raise ErrorLotes("Demasiados intentos: espere unos minutos.")
        raise ErrorLotes(f"No se pudo ingresar ({codigo or r.status_code}).")
    d = r.json()
    return {"uid": d["localId"], "email": d.get("email", email), "token": d["idToken"], "renovar": d.get("refreshToken"),
            "vence": time.time() + float(d.get("expiresIn", 3600))}


def _renovar(s: dict) -> dict:
    try:
        r = requests.post(URL_RENOVAR, params={"key": API_KEY}, timeout=TIEMPO,
                          data={"grant_type": "refresh_token", "refresh_token": s["renovar"]})
    except requests.RequestException as e:
        raise ErrorLotes("No se pudo renovar la sesión.") from e
    if r.status_code != 200:
        raise ErrorLotes("La sesión venció: vuelva a ingresar.")
    d = r.json()
    return {**s, "token": d["id_token"], "renovar": d.get("refresh_token", s["renovar"]),
            "vence": time.time() + float(d.get("expires_in", 3600))}


def sesion() -> dict | None:
    """Sesión actual: toma el token del enlace si lo hay y renueva el token si está por vencer."""
    t = st.query_params.get("t")
    if t:
        try:
            st.session_state[CLAVE] = sesion_desde_token(t)
        except ErrorLotes as e:
            st.session_state["predweem_usuario_error"] = str(e)
        del st.query_params["t"]  # el token no queda en la dirección
    s = st.session_state.get(CLAVE)
    if s and s["vence"] - time.time() < 300:
        if s.get("renovar"):
            try:
                s = st.session_state[CLAVE] = _renovar(s)
            except ErrorLotes as e:
                st.session_state.pop(CLAVE, None)
                st.session_state["predweem_usuario_error"] = str(e)
                return None
        elif s["vence"] < time.time():
            st.session_state.pop(CLAVE, None)
            st.session_state["predweem_usuario_error"] = "La sesión venció: vuelva a ingresar."
            return None
    return s


# ---------------------------------------------------------------------------------------------------------------------
# Firestore
# ---------------------------------------------------------------------------------------------------------------------
def id_lote(localidad: str, anio: int, nombre: str) -> str:
    base = unicodedata.normalize("NFKD", f"{localidad}-{anio}-{nombre}".lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:120]


def _a_firestore(lote: dict) -> dict:
    def valor(v):
        if v is None:
            return {"nullValue": None}
        if isinstance(v, bool):
            return {"booleanValue": v}
        if isinstance(v, int):
            return {"integerValue": str(v)}
        if isinstance(v, float):
            return {"doubleValue": v}
        if isinstance(v, list):
            return {"arrayValue": {"values": [valor(x) for x in v]}}
        if isinstance(v, dict):
            return {"mapValue": {"fields": {k: valor(x) for k, x in v.items()}}}
        return {"stringValue": str(v)}
    return {"fields": {k: valor(v) for k, v in lote.items()}}


def _de_firestore(doc: dict) -> dict:
    def valor(v):
        if "nullValue" in v:
            return None
        if "booleanValue" in v:
            return v["booleanValue"]
        if "integerValue" in v:
            return int(v["integerValue"])
        if "doubleValue" in v:
            return float(v["doubleValue"])
        if "arrayValue" in v:
            return [valor(x) for x in v["arrayValue"].get("values", [])]
        if "mapValue" in v:
            return {k: valor(x) for k, x in v["mapValue"].get("fields", {}).items()}
        return v.get("stringValue", v.get("timestampValue"))
    return {k: valor(v) for k, v in doc.get("fields", {}).items()}


def _pedido(s: dict, metodo: str, ruta: str, **kw) -> requests.Response:
    try:
        r = requests.request(metodo, f"{URL_DOCS}/usuarios/{s['uid']}/{ruta}", timeout=TIEMPO,
                             headers={"Authorization": f"Bearer {s['token']}"}, **kw)
    except requests.RequestException as e:
        raise ErrorLotes("No se pudo conectar con el servicio de lotes.") from e
    if r.status_code in (401, 403):
        raise ErrorLotes("Sin permiso para leer o guardar lotes: vuelva a ingresar.")
    if r.status_code >= 400 and not (metodo == "GET" and r.status_code == 404):
        raise ErrorLotes(f"El servicio de lotes respondió con un error ({r.status_code}).")
    return r


def listar(s: dict, localidad: str, anio: int) -> list[dict]:
    """Lotes del usuario para la localidad y la campaña, ordenados por nombre."""
    lotes, pagina = [], None
    while True:
        r = _pedido(s, "GET", "lotes", params={"pageSize": 300, **({"pageToken": pagina} if pagina else {})})
        if r.status_code == 404:
            break
        d = r.json()
        for doc in d.get("documents", []):
            lote = _de_firestore(doc)
            if lote.get("localidad") == localidad and lote.get("campania") == anio:
                lotes.append({**lote, "id": doc["name"].rsplit("/", 1)[-1]})
        pagina = d.get("nextPageToken")
        if not pagina:
            break
    return sorted(lotes, key=lambda x: str(x.get("nombre", "")).lower())


def guardar(s: dict, localidad: str, anio: int, nombre: str, primeras=None, siembra=None, infestacion=None,
            conteos: pd.DataFrame | None = None) -> str:
    fmt = lambda d: None if d is None or pd.isna(d) else pd.Timestamp(d).strftime("%Y-%m-%d")  # noqa: E731
    cc = [] if conteos is None else [{"fecha": fmt(f), "plantulas": float(p)}
                                     for f, p in zip(conteos["Fecha"], conteos["PLM2"]) if not pd.isna(f) and not pd.isna(p)]
    lote = {"nombre": nombre.strip(), "localidad": localidad, "campania": int(anio), "primeras": fmt(primeras),
            "siembra": fmt(siembra), "infestacion": infestacion, "conteos": cc,
            "actualizado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    ident = id_lote(localidad, anio, nombre)
    _pedido(s, "PATCH", f"lotes/{ident}", json=_a_firestore(lote))
    return ident


def borrar(s: dict, ident: str) -> None:
    _pedido(s, "DELETE", f"lotes/{ident}")


def conteos_df(lote: dict) -> pd.DataFrame:
    cc = lote.get("conteos") or []
    return pd.DataFrame({"Fecha": pd.to_datetime([c.get("fecha") for c in cc], errors="coerce"),
                         "Plántulas": pd.Series([c.get("plantulas") for c in cc], dtype="float")})


# ---------------------------------------------------------------------------------------------------------------------
# interfaz
# ---------------------------------------------------------------------------------------------------------------------
NUEVO = "➕ Lote nuevo"


def _cargar_en_formulario(lote: dict | None, claves: dict, anio: int) -> None:
    """Pone los datos del lote (o los vacía) en los campos del formulario de la alerta."""
    ss = st.session_state
    d = lambda v: pd.Timestamp(v).date() if v else None  # noqa: E731
    ss[claves["primeras"]] = d(lote.get("primeras")) if lote else None
    ss[claves["siembra"]] = d(lote.get("siembra")) if lote else None
    ss[claves["infestacion"]] = (lote.get("infestacion") if lote and lote.get("infestacion") else claves["sin_infestacion"])
    tabla = conteos_df(lote) if lote and lote.get("conteos") else None
    if tabla is None or tabla.empty:
        tabla = pd.DataFrame({"Fecha": pd.Series([pd.NaT] * 4, dtype="datetime64[ns]"),
                              "Plántulas": pd.Series([float("nan")] * 4, dtype="float")})
    ss[claves["tabla_base"]] = tabla
    ss.pop(claves["tabla"], None)  # descarta las ediciones de la tabla anterior


def panel(localidad: str, anio: int, claves: dict) -> dict | None:
    """Recuadro «Mis lotes»: ingreso, elección del lote y carga de sus datos en el formulario.

    ``claves``: claves de los campos del formulario (``primeras``, ``siembra``, ``infestacion``, ``sin_infestacion``,
    ``tabla``, ``tabla_base``). Devuelve ``{"sesion", "nombre", "lote"}`` o None si no hay sesión."""
    s = sesion()
    with st.expander("📁 Mis lotes: guardar y recuperar los datos del lote", expanded=bool(s)):
        error = st.session_state.pop("predweem_usuario_error", None)
        if error:
            st.warning(error)
        if not s:
            st.caption("Ingrese con su cuenta PREDWEEM para guardar la fecha de primeras plántulas, la siembra y los "
                       "conteos de cada lote y recuperarlos en la próxima visita. Si abrió la app desde la web con la "
                       "sesión iniciada, ya está adentro.")
            with st.form("predweem_ingreso_lotes", border=False):
                c1, c2, c3 = st.columns([2, 2, 1])
                email = c1.text_input("Email", key="predweem_ingreso_email")
                clave = c2.text_input("Contraseña", type="password", key="predweem_ingreso_clave")
                c3.markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)
                if c3.form_submit_button("Ingresar"):
                    try:
                        st.session_state[CLAVE] = ingresar(email, clave)
                        st.rerun()
                    except ErrorLotes as e:
                        st.error(str(e))
            return None
        c1, c2 = st.columns([4, 1])
        c1.caption(f"Sesión: **{s['email']}** · lotes de {localidad}, campaña {anio}")
        if c2.button("Salir", key="predweem_lotes_salir"):
            for k in (CLAVE, "predweem_lote_actual"):
                st.session_state.pop(k, None)
            _cargar_en_formulario(None, claves, anio)
            st.rerun()
        try:
            lotes = listar(s, localidad, anio)
        except ErrorLotes as e:
            st.error(str(e))
            return None
        por_nombre = {x["nombre"]: x for x in lotes}
        opciones = [NUEVO] + list(por_nombre)
        elegido = st.selectbox("Lote", opciones, key="predweem_lote_elegido",
                               index=opciones.index(st.session_state.get("predweem_lote_actual"))
                               if st.session_state.get("predweem_lote_actual") in opciones else 0)
        nombre = elegido
        if elegido == NUEVO:
            nombre = st.text_input("Nombre del lote nuevo", key="predweem_lote_nuevo",
                                   placeholder="Por ejemplo: La Esperanza – potrero 3").strip()
        # al cambiar de lote, sus datos pasan al formulario (al entrar con «Lote nuevo» se deja lo que ya estaba cargado)
        previo = st.session_state.get("predweem_lote_cargado")
        if previo != elegido:
            st.session_state["predweem_lote_cargado"] = elegido
            st.session_state["predweem_lote_actual"] = elegido if elegido != NUEVO else None
            if not (previo is None and elegido == NUEVO):
                _cargar_en_formulario(por_nombre.get(elegido), claves, anio)
                st.rerun()
        aviso = st.session_state.pop("predweem_lote_aviso", None)
        if aviso:
            st.success(aviso)
        lote = por_nombre.get(elegido)
        if lote:
            st.caption(f"Guardado el {pd.Timestamp(lote['actualizado']).tz_convert('America/Argentina/Buenos_Aires'):%d/%m/%Y %H:%M}"
                       if lote.get("actualizado") else "")
            if st.button("🗑️ Borrar este lote", key="predweem_lote_borrar"):
                try:
                    borrar(s, lote["id"])
                    st.session_state["predweem_lote_actual"] = None
                    st.session_state.pop("predweem_lote_elegido", None)
                    st.session_state["predweem_lote_cargado"] = NUEVO
                    st.session_state["predweem_lote_aviso"] = f"Se borró el lote «{lote['nombre']}»."
                    _cargar_en_formulario(None, claves, anio)
                    st.rerun()
                except ErrorLotes as e:
                    st.error(str(e))
        return {"sesion": s, "nombre": nombre, "lote": lote}


def boton_guardar(estado: dict | None, localidad: str, anio: int, primeras, siembra, infestacion,
                  conteos: pd.DataFrame | None) -> None:
    """Botón para guardar los datos actuales del formulario en el lote elegido."""
    if not estado:
        return
    nombre = estado["nombre"]
    if not nombre or nombre == NUEVO:
        st.caption("📁 Para guardar estos datos, elija un lote o escriba el nombre de un lote nuevo en «Mis lotes».")
        return
    if st.button(f"💾 Guardar en el lote «{nombre}»", key="predweem_lote_guardar"):
        try:
            guardar(estado["sesion"], localidad, anio, nombre, primeras, siembra, infestacion, conteos)
            # el lote queda elegido en la próxima ejecución (los campos de «Mis lotes» ya se dibujaron en esta)
            st.session_state["predweem_lote_actual"] = nombre
            st.session_state["predweem_lote_cargado"] = nombre
            for k in ("predweem_lote_elegido", "predweem_lote_nuevo"):
                st.session_state.pop(k, None)
            st.session_state["predweem_lote_aviso"] = f"Datos guardados en «{nombre}»."
            st.rerun()
        except ErrorLotes as e:
            st.error(str(e))
