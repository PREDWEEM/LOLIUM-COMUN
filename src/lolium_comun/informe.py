"""Informe de la semana: PDF de una página para descargar y mensaje para compartir por WhatsApp.

Se arma con el resumen y la serie semanal que ya calcula ``mostrar_alerta_lolmu`` (los mismos datos del Excel). WhatsApp
no permite adjuntar un archivo desde un enlace: el botón abre WhatsApp con el resumen escrito y el enlace a la app, y el PDF
se descarga para mandarlo como archivo si hace falta.
"""
from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

VERDE = (26, 95, 63)
COLOR_NIVEL = {"Alerta": (192, 57, 43), "Atención": (224, 177, 0), "Sin alerta": (21, 128, 61)}
ICONO_NIVEL = {"Alerta": "🔴", "Atención": "🟡", "Sin alerta": "🟢"}
ATENCION, ALERTA = 15.0, 25.0
AVISO = "Guía según el modelo y los datos cargados. Producto y dosis: consultar al asesor y la etiqueta."
# filas del resumen que ya van en el encabezado o en «Qué hacer»
YA_MOSTRADAS = ("Qué hacer esta semana", "Localidad", "Fecha de generación", "Fecha de emisión", "Nivel de alerta",
                "Probabilidad de gran flujo",
                # detalle técnico que queda en el Excel
                "Señal de", "Rango 10", "Origen del inicio")


def _valor(resumen: pd.DataFrame, inicio: str):
    fila = resumen[resumen["Indicador"].astype(str).str.startswith(inicio)]
    return None if fila.empty else fila["Valor"].iloc[0]


def datos(resumen: pd.DataFrame, localidad: str, lote: str | None, emision: pd.Timestamp) -> dict:
    nivel = str(_valor(resumen, "Nivel de alerta") or "")
    p = _valor(resumen, "Probabilidad de gran flujo")
    hacer = resumen[resumen["Indicador"].astype(str).str.startswith("Qué hacer esta semana")]["Valor"].astype(str).tolist()
    extra = resumen[~resumen["Indicador"].astype(str).str.startswith(YA_MOSTRADAS)]
    extra = extra[extra["Valor"].astype(str).str.strip().ne("")]
    emision = pd.Timestamp(emision)
    return {"localidad": str(_valor(resumen, "Localidad") or localidad), "lote": lote or "", "emision": emision,
            "semana": f"{emision:%d/%m} al {emision + pd.Timedelta(days=6):%d/%m/%Y}", "nivel": nivel,
            "probabilidad": None if p is None or pd.isna(p) else float(p), "hacer": hacer,
            "aviso_clima": str(_valor(resumen, "Aviso de clima") or ""),
            "filas": list(zip(extra["Indicador"].astype(str), extra["Valor"].astype(str)))}


def _pct(p: float | None) -> str:
    return "" if p is None else f"{p:.0f} %"


# ---------------------------------------------------------------------------------------------------------------------
# WhatsApp
# ---------------------------------------------------------------------------------------------------------------------
def texto_whatsapp(d: dict, url_app: str | None = None) -> str:
    lineas = [f"*PREDWEEM · Raigrás — {d['localidad']}*"]
    if d["lote"]:
        lineas.append(f"Lote: {d['lote']}")
    lineas.append(f"Semana del {d['semana']}")
    if d["nivel"]:
        prob = f" · probabilidad de gran flujo {_pct(d['probabilidad'])}" if d["probabilidad"] is not None else ""
        lineas.append(f"{ICONO_NIVEL.get(d['nivel'], '•')} *{d['nivel']}*{prob}")
    if d["hacer"]:
        lineas += ["", "*Qué hacer esta semana*"] + [f"• {h}" for h in d["hacer"]]
    if d.get("aviso_clima"):
        lineas += ["", f"⚠️ Clima: {d['aviso_clima']}"]
    lineas += ["", f"_{AVISO}_"]
    if url_app:
        lineas.append(f"Ver en la app: {url_app}")
    return "\n".join(lineas)


def enlace_whatsapp(texto: str, telefono: str | None = None) -> str:
    """Enlace que abre WhatsApp con el texto escrito (con ``telefono``, directo a ese número)."""
    numero = re.sub(r"\D", "", telefono or "")
    return f"https://wa.me/{numero}?text={quote(texto)}"


# ---------------------------------------------------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------------------------------------------------
_REEMPLAZOS = {"≥": ">=", "≤": "<=", "–": "-", "—": "-", "“": '"', "”": '"', "‘": "'", "’": "'", "•": "-", "…": "...",
               "→": "->", "≈": "~", "²": "2", "³": "3", "·": "·", " ": " ", " ": " "}


def _latin1(t) -> str:
    """Las fuentes base del PDF son Latin-1: se reemplazan símbolos y se quitan los emoji."""
    t = "".join(_REEMPLAZOS.get(c, c) for c in str(t))
    return t.encode("latin-1", "ignore").decode("latin-1").strip()


def pdf(d: dict, serie: pd.DataFrame | None = None, url_app: str | None = None) -> bytes:
    from fpdf import FPDF

    doc = FPDF(format="A4")
    doc.set_auto_page_break(True, margin=10)
    doc.set_margins(15, 15, 15)
    doc.add_page()
    ancho = doc.w - 30

    # encabezado
    doc.set_fill_color(*VERDE)
    doc.rect(0, 0, doc.w, 30, "F")
    doc.set_text_color(255, 255, 255)
    doc.set_xy(15, 7)
    doc.set_font("Helvetica", "B", 16)
    doc.cell(ancho, 8, _latin1(f"PREDWEEM · Raigrás — {d['localidad']}"))
    doc.set_xy(15, 16)
    doc.set_font("Helvetica", "", 11)
    sub = f"Informe de la semana del {d['semana']}" + (f" · Lote: {d['lote']}" if d["lote"] else "")
    doc.cell(ancho, 6, _latin1(sub))
    doc.set_text_color(22, 32, 26)
    doc.set_y(36)

    # nivel
    if d["nivel"]:
        color = COLOR_NIVEL.get(d["nivel"], (120, 120, 120))
        y = doc.get_y()
        doc.set_fill_color(*color)
        doc.rect(15, y, 4, 14, "F")
        doc.set_xy(22, y + 1)
        doc.set_font("Helvetica", "B", 15)
        doc.cell(60, 7, _latin1(d["nivel"]))
        doc.set_xy(22, y + 8)
        doc.set_font("Helvetica", "", 10)
        if d["probabilidad"] is not None:
            doc.cell(ancho, 5, _latin1(f"Probabilidad de un gran flujo (>= 5 % de la campaña) en los próximos 7 días: "
                                       f"{_pct(d['probabilidad'])}"))
        doc.set_y(y + 18)

    # qué hacer
    if d["hacer"]:
        y0 = doc.get_y()
        doc.set_fill_color(254, 243, 199)
        doc.set_draw_color(217, 119, 6)
        alto = 9 + sum(5 * max(1, len(_latin1(h)) // 95 + 1) for h in d["hacer"]) + 2
        doc.rect(15, y0, ancho, alto, "DF")
        doc.set_xy(19, y0 + 2)
        doc.set_font("Helvetica", "B", 11)
        doc.cell(ancho - 8, 6, "Qué hacer esta semana")
        doc.set_y(y0 + 9)
        doc.set_font("Helvetica", "", 10)
        for h in d["hacer"]:
            doc.set_x(19)
            doc.multi_cell(ancho - 8, 5, _latin1(f"- {h}"), align="L")
        doc.set_y(y0 + alto + 5)

    # gráfico semanal
    if serie is not None and not serie.empty:
        col_p = "Probabilidad de gran flujo (%)"
        s = serie[["Fecha", col_p]].dropna().copy()
        s["Fecha"] = pd.to_datetime(s["Fecha"])
        if not s.empty:
            doc.set_font("Helvetica", "B", 11)
            doc.cell(ancho, 6, "Probabilidad semanal de gran flujo en la campaña", new_x="LMARGIN", new_y="NEXT")
            y0, alto_g, x0 = doc.get_y() + 2, 36, 25
            iw = ancho - 12
            top = max(60.0, float(s[col_p].max()) + 5)
            Y = lambda v: y0 + alto_g - v / top * alto_g  # noqa: E731
            doc.set_font("Helvetica", "", 7)
            doc.set_text_color(120, 120, 120)
            doc.set_draw_color(225, 225, 220)
            for v in (0, 25, 50):
                if v <= top:
                    doc.line(x0, Y(v), x0 + iw, Y(v))
                    doc.set_xy(x0 - 9, Y(v) - 2)
                    doc.cell(8, 4, f"{v}%", align="R")
            bw = iw / len(s)
            for i, (f, p) in enumerate(zip(s["Fecha"], s[col_p])):
                c = COLOR_NIVEL["Alerta"] if p >= ALERTA else COLOR_NIVEL["Atención"] if p >= ATENCION else (190, 196, 189)
                doc.set_fill_color(*c)
                h = max(0.0, p / top * alto_g)
                doc.rect(x0 + i * bw + 0.4, y0 + alto_g - h, max(0.3, bw - 0.8), h, "F")
                if f.day <= 7:
                    doc.set_xy(x0 + i * bw - 2, y0 + alto_g + 1)
                    doc.cell(10, 4, ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"][f.month - 1])
            em = pd.Timestamp(d["emision"])
            idx = (s["Fecha"] <= em).sum() - 1
            if 0 <= idx < len(s):
                doc.set_draw_color(22, 32, 26)
                xe = x0 + (idx + 0.5) * bw
                doc.dashed_line(xe, y0 - 1, xe, y0 + alto_g, 1, 1)
                doc.set_xy(xe + 1, y0 - 2)
                doc.set_text_color(22, 32, 26)
                doc.cell(20, 4, "esta semana")
            doc.set_draw_color(*COLOR_NIVEL["Alerta"])
            doc.dashed_line(x0, Y(ALERTA), x0 + iw, Y(ALERTA), 1.5, 1)
            doc.set_text_color(120, 120, 120)
            doc.set_xy(x0, y0 + alto_g + 5)
            doc.cell(iw, 4, _latin1("Barras: rojo, Alerta (>= 25 %); amarillo, Atención (15–25 %); gris, sin alerta. "
                                    "Línea roja: umbral de Alerta."))
            doc.set_text_color(22, 32, 26)
            doc.set_y(y0 + alto_g + 12)

    # datos
    if d["filas"]:
        doc.set_font("Helvetica", "B", 11)
        doc.cell(ancho, 6, "Datos de la alerta", new_x="LMARGIN", new_y="NEXT")
        doc.set_font("Helvetica", "", 8)
        doc.set_draw_color(225, 225, 220)
        doc.set_fill_color(255, 255, 255)
        with doc.table(col_widths=(58, 42), line_height=3.9, first_row_as_headings=False, cell_fill_mode="NONE",
                       borders_layout="HORIZONTAL_LINES", padding=0.8) as tabla:
            for ind, val in d["filas"]:
                fila = tabla.row()
                fila.cell(_latin1(ind))
                fila.cell(_latin1(val))

    # pie
    doc.ln(4)
    doc.set_font("Helvetica", "I", 8)
    doc.set_text_color(110, 110, 110)
    ahora = datetime.now(ZoneInfo("America/Argentina/Buenos_Aires"))
    doc.multi_cell(ancho, 4, align="L", text=_latin1(f"{AVISO} Generado el {ahora:%d/%m/%Y %H:%M}."
                                     + (f" App: {url_app}" if url_app else "")))
    return bytes(doc.output())


# ---------------------------------------------------------------------------------------------------------------------
# interfaz
# ---------------------------------------------------------------------------------------------------------------------
def _url_app() -> str | None:
    try:
        return str(st.context.url).split("?")[0] or None
    except Exception:  # noqa: BLE001
        return None


def mostrar(resumen: pd.DataFrame, serie: pd.DataFrame | None, localidad: str, lote: str | None,
            emision: pd.Timestamp) -> None:
    """Recuadro «Informe de la semana»: descarga en PDF y botón para compartir por WhatsApp."""
    d = datos(resumen, localidad, lote, emision)
    url = _url_app()
    with st.container(border=True, key="predweem_informe"):
        st.markdown("**📤 Informe de la semana**" + (f" · lote «{lote}»" if lote else ""))
        st.caption("Descargue el informe en PDF o compártalo por WhatsApp: el mensaje lleva el nivel, qué hacer esta "
                   "semana y el enlace a la app. Para mandar el PDF, descárguelo y adjúntelo en el chat.")
        texto = texto_whatsapp(d, url)
        telefono = st.text_input("Número de WhatsApp (opcional, con código de país, p. ej. 5492914123456)",
                                 key="informe_telefono", placeholder="Vacío: WhatsApp pregunta a quién mandarlo")
        c1, c2 = st.columns(2)
        with c1:
            try:
                archivo = pdf(d, serie, url)
                nombre = re.sub(r"[^A-Za-z0-9_-]+", "_", f"informe_{d['localidad']}_{lote or ''}_{d['emision']:%Y%m%d}").strip("_")
                st.download_button("📄 Descargar informe (PDF)", archivo, file_name=f"{nombre}.pdf",
                                   mime="application/pdf", key="informe_pdf", width="stretch")
            except Exception as e:  # noqa: BLE001
                st.caption(f"No se pudo armar el PDF: {e}")
        with c2:
            st.link_button("💬 Compartir por WhatsApp", enlace_whatsapp(texto, telefono), width="stretch")
        with st.expander("Ver el mensaje"):
            st.text(texto)
