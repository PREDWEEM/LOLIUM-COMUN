# -*- coding: utf-8 -*-
"""Control de acceso de las apps PREDWEEM: ingreso con cuenta de Google y lista de usuarios aprobados.

Dos modos:

- **Registro libre** (``registro_libre = true``): cualquier cuenta de Google entra, sin aprobación. Sirve para saber
  quién usa las apps manteniendo el acceso libre y gratuito. Opcionalmente, cada ingreso se anota en un formulario
  de Google (``[acceso.registro]``), cuyas respuestas quedan en una planilla.
- **Con aprobación** (por defecto): solo entran los administradores y los emails aprobados en la planilla.

Se activa solo cuando los secretos de la app (Streamlit Community Cloud → Settings → Secrets)
incluyen la sección ``[acceso]`` con ``activo = true`` y la sección ``[auth]`` de Google.
Mientras no estén configurados, la app funciona como siempre (sin login).

Secretos esperados::

    [auth]
    redirect_uri = "https://<app>.streamlit.app/oauth2callback"
    cookie_secret = "<texto aleatorio largo>"
    client_id = "<id de cliente OAuth de Google>"
    client_secret = "<secreto de cliente OAuth de Google>"
    server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"

    [acceso]
    activo = true
    administradores = ["chantreguillermo@gmail.com"]      # siempre habilitados
    lista_url = "https://docs.google.com/spreadsheets/d/e/.../pub?output=csv"  # planilla de aprobados
    # (o varias: lista_url = ["<planilla manual>", "<respuestas del formulario>"])
    contacto = "chantreguillermo@gmail.com"               # a quién se pide acceso
    formulario_url = "https://forms.gle/..."              # opcional: formulario de solicitud
    registro_libre = true                                 # cualquier cuenta de Google entra (sin lista)

    [acceso.registro]                                     # opcional, con registro libre: anota cada ingreso
    url = "https://docs.google.com/forms/d/e/<ID>/formResponse"
    email = "entry.1111111111"                            # campo del formulario para el email
    nombre = "entry.2222222222"                           # campo para el nombre
    app = "entry.3333333333"                              # campo para la app (localidad)

La planilla publicada como CSV debe tener una columna ``email``; si además tiene una columna
``estado``, solo se habilitan las filas con ``aprobado`` (o ``sí``/``si``/``ok``).
"""

from __future__ import annotations

import csv
import io
import re
import urllib.parse
import urllib.request

import streamlit as st

_ESTADOS_OK = {"aprobado", "aprobada", "si", "sí", "ok", "habilitado", "habilitada", "1", "true"}
_CONTACTO_POR_DEFECTO = "chantreguillermo@gmail.com"


def _config() -> dict:
    try:
        return dict(st.secrets.get("acceso", {}))
    except Exception:  # noqa: BLE001  (sin archivo de secretos)
        return {}


def emails_aprobados_desde_csv(texto: str) -> set[str]:
    """Emails habilitados en el CSV de la planilla (columna email y, opcional, estado)."""
    filas = list(csv.reader(io.StringIO(texto.lstrip("﻿"))))
    if not filas:
        return set()
    encabezado = [c.strip().lower() for c in filas[0]]
    col_email = next((i for i, c in enumerate(encabezado) if "mail" in c), None)
    col_estado = next((i for i, c in enumerate(encabezado) if c in ("estado", "aprobado", "habilitado")), None)
    datos = filas[1:] if col_email is not None else filas
    col_email = 0 if col_email is None else col_email
    aprobados = set()
    for fila in datos:
        if len(fila) <= col_email:
            continue
        email = fila[col_email].strip().lower()
        if "@" not in email:
            continue
        if col_estado is not None:
            estado = fila[col_estado].strip().lower() if len(fila) > col_estado else ""
            if estado not in _ESTADOS_OK:
                continue
        aprobados.add(email)
    return aprobados


def url_descarga_csv(url: str) -> str:
    """Convierte el enlace normal de una planilla (…/d/<ID>/edit…#gid=N) al CSV de su pestaña.

    Ese CSV se sirve directo desde docs.google.com (sin pasar por googleusercontent.com) y requiere que
    la planilla esté compartida como «Cualquier persona con el enlace: Lector». Los enlaces publicados
    (…/d/e/…/pub?…output=csv) se dejan como están.
    """
    m = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]{20,})", url)
    if not m or "/d/e/" in url:
        return url
    gid = re.search(r"[#&?]gid=(\d+)", url)
    destino = f"https://docs.google.com/spreadsheets/d/{m.group(1)}/gviz/tq?tqx=out:csv"
    return destino + (f"&gid={gid.group(1)}" if gid else "")


@st.cache_data(ttl=300, show_spinner=False)
def _leer_planilla(url: str) -> set[str]:
    url = url_descarga_csv(url)
    pedido = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
        "Accept": "text/csv,text/plain,*/*",
    })
    with urllib.request.urlopen(pedido, timeout=20) as respuesta:  # noqa: S310 (URL fija de los secretos)
        texto = respuesta.read().decode("utf-8", errors="replace")
    if texto.lstrip().lower().startswith(("<!doctype", "<html")):
        raise ValueError("el enlace devolvió una página web, no un CSV (¿falta publicarlo o es el enlace /edit?)")
    return emails_aprobados_desde_csv(texto)


def _aprobados(cfg: dict) -> tuple[set[str], list[int], int]:
    """Devuelve (emails habilitados, números de lista que no se pudieron leer, cantidad de listas)."""
    emails = {str(e).strip().lower() for e in cfg.get("administradores", [])}
    emails |= {str(e).strip().lower() for e in cfg.get("emails", [])}
    urls = cfg.get("lista_url", [])
    urls = [urls] if isinstance(urls, str) else list(urls)
    urls = [str(u).strip() for u in urls if str(u).strip()]
    fallidas = []
    for n, url in enumerate(urls, start=1):
        try:
            emails |= _leer_planilla(url)
        except Exception as error:  # noqa: BLE001
            fallidas.append(f"{n} ({type(error).__name__}: {str(error)[:120]})")
    return emails, fallidas, len(urls)


def _encabezado(nombre_app: str) -> None:
    st.set_page_config(page_title=f"PREDWEEM {nombre_app} · Ingreso", page_icon="🌾", layout="centered")
    st.markdown(
        f"<h2 style='margin-bottom:0'>🌾 PREDWEEM — {nombre_app}</h2>"
        "<p style='color:#4b5563;margin-top:.3rem'>Predicción de emergencia de <i>Lolium multiflorum</i></p>",
        unsafe_allow_html=True,
    )


def _conectado() -> bool:
    try:
        return bool(st.user.get("is_logged_in", False))
    except Exception:  # noqa: BLE001
        return False


def _anotar_ingreso(cfg: dict, nombre_app: str) -> None:
    """Anota el ingreso (email, nombre, app) en el formulario de ``[acceso.registro]``, una vez por sesión.

    Un fallo no impide usar la app."""
    reg = dict(cfg.get("registro", {}) or {})
    url = str(reg.get("url", "")).strip()
    clave = f"_predweem_ingreso_anotado_{nombre_app}"
    if not url or st.session_state.get(clave):
        return
    st.session_state[clave] = True
    datos = {}
    for campo, valor in (("email", st.user.get("email", "")), ("nombre", st.user.get("name", "")), ("app", nombre_app)):
        entrada = str(reg.get(campo, "")).strip()
        if entrada:
            datos[entrada] = str(valor or "")
    if not datos:
        return
    try:
        pedido = urllib.request.Request(url, data=urllib.parse.urlencode(datos).encode("utf-8"),
                                        headers={"User-Agent": "Mozilla/5.0 PREDWEEM"})
        urllib.request.urlopen(pedido, timeout=10).read()  # noqa: S310 (URL fija de los secretos)
    except Exception:  # noqa: BLE001
        pass


def requerir_acceso(nombre_app: str) -> None:
    """Detiene la app hasta que el usuario ingresa con Google y, salvo registro libre, su email está aprobado."""
    cfg = _config()
    if not cfg.get("activo", False):
        return  # control de acceso todavía no configurado: la app sigue abierta
    libre = bool(cfg.get("registro_libre", False))

    contacto = str(cfg.get("contacto", _CONTACTO_POR_DEFECTO))

    if not _conectado():
        _encabezado(nombre_app)
        st.info("El acceso a las aplicaciones PREDWEEM es libre y gratuito, con registro: ingresá con tu cuenta de Google."
                if libre else "El acceso a las aplicaciones PREDWEEM es para usuarios registrados. Ingresá con tu cuenta de Google.")
        st.button("Ingresar con Google", type="primary", icon=":material/login:", on_click=st.login, width="stretch")
        st.caption(
            ("Solo se usa tu nombre y tu email para saber quién usa las apps; no se comparten con terceros."
             if libre else "Si es la primera vez, al ingresar vas a poder solicitar el acceso. "
             "Solo se usa tu nombre y tu email para identificarte.")
        )
        st.stop()

    email = str(st.user.get("email", "")).strip().lower()
    if libre:
        _anotar_ingreso(cfg, nombre_app)
        return
    aprobados, fallidas, total = _aprobados(cfg)
    if email and email in aprobados:
        return
    # Puede haber sido aprobado hace instantes: se vuelve a leer la planilla sin usar la copia guardada.
    _leer_planilla.clear()
    aprobados, fallidas, total = _aprobados(cfg)
    if email and email in aprobados:
        return

    _encabezado(nombre_app)
    nombre = st.user.get("name") or email
    formulario = str(cfg.get("formulario_url", "")).strip()
    if fallidas and len(fallidas) == total:
        st.error("No se pudo verificar la lista de usuarios habilitados. Probá de nuevo en unos minutos.")
        st.caption("Detalle para el administrador: no se pudo leer `lista_url`: " + "; ".join(fallidas))
    elif formulario:
        st.warning(f"Hola {nombre}: tu cuenta **{email}** todavía no está habilitada para usar PREDWEEM.")
        st.link_button("Solicitar acceso", formulario, type="primary", icon=":material/how_to_reg:", width="stretch")
        st.caption(
            f"Completá el formulario con esta misma cuenta de Google ({email}). "
            "Cuando se apruebe tu solicitud vas a poder entrar a todas las apps PREDWEEM; volvé a abrir esta página."
        )
    else:
        st.warning(f"Hola {nombre}: tu cuenta **{email}** todavía no está habilitada para usar PREDWEEM.")
        asunto = f"Solicitud de acceso a PREDWEEM {nombre_app}"
        cuerpo = (
            f"Hola, solicito acceso a la app PREDWEEM {nombre_app}.\n\n"
            f"Nombre: {nombre}\nEmail de la cuenta de Google: {email}\n"
            "Institución / empresa:\nLocalidad:\nUso previsto:\n"
        )
        enlace = f"mailto:{contacto}?subject={urllib.parse.quote(asunto)}&body={urllib.parse.quote(cuerpo)}"
        st.link_button("Solicitar acceso por email", enlace, type="primary", icon=":material/mail:", width="stretch")
        st.caption(f"La solicitud llega a {contacto}. Cuando se apruebe, volvé a abrir esta página.")
    if fallidas and len(fallidas) < total:
        st.caption(
            "Detalle para el administrador: no se pudo leer la lista n.º "
            + "; ".join(fallidas) + f" (de {total} en `lista_url`)."
        )
    st.button("Cerrar sesión", on_click=st.logout)
    st.stop()


def mostrar_sesion() -> None:
    """Muestra al pie de la página el usuario conectado y el botón para cerrar sesión (las apps no tienen barra lateral)."""
    if not _config().get("activo", False) or not _conectado():
        return
    with st.container():
        st.divider()
        st.caption(f"Sesión: {st.user.get('email', '')}")
        st.button("Cerrar sesión", on_click=st.logout, key="predweem_cerrar_sesion")
