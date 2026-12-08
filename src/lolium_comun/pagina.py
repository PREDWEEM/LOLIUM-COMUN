# -*- coding: utf-8 -*-
"""Página común de las apps de Lolium: encabezado, barra lateral, clima del repositorio y descarga en Excel.

Reemplaza al motor PREDWEEM (red neuronal y balance hídrico), que las apps ya no ejecutan: la página muestra solo
la alerta de grandes flujos (``visualizacion_alerta_lolmu.mostrar_alerta_lolmu``) con el clima diario del
repositorio (``meteo_daily.csv``, actualizado por el workflow de cada app).
"""
from __future__ import annotations

import html
import io
import re
from pathlib import Path

import pandas as pd
import streamlit as st

FONDO_CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, .stApp, [data-testid="stSidebar"], button, input, select, textarea { font-family: Inter, system-ui, sans-serif; }
.stApp { background: #f4f5f1; }
[data-testid="stAppViewContainer"] > .main, [data-testid="stMain"] { background: transparent; }
[data-testid="stMainBlockContainer"], .block-container { padding-top: 1.2rem !important; max-width: 1240px; }
header[data-testid="stHeader"]:not(:has([data-testid="stTopNav"])) { visibility: hidden; height: 0; }
/* con menú de páginas arriba (app de localidades): se ve solo el menú, sin botones de Streamlit */
header[data-testid="stHeader"]:has([data-testid="stTopNav"]) { background: #f4f5f1; }
[data-testid="stToolbarActions"], [data-testid="stAppDeployButton"], [data-testid="stMainMenu"] { display: none !important; }
[data-testid="stTopNavLink"] { border-radius: 10px; font-weight: 600; }
.stApp:has([data-testid="stTopNav"]) [data-testid="stMainBlockContainer"] { padding-top: 4.2rem !important; }
#MainMenu, footer { visibility: hidden; }
/* sin barra lateral: los ajustes van en la página */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stExpandSidebarButton"],
[data-testid="stSidebarCollapseButton"] { display: none !important; }
/* títulos y textos */
h1, h2, h3, h4 { color: #17201b; letter-spacing: -0.01em; }
h2, h3 { font-weight: 650 !important; }
[data-testid="stCaptionContainer"], .stCaption { color: #56615a !important; }
/* tarjetas: recuadros con borde, formularios, desplegables, métricas y gráficos */
.st-key-predweem_informe, [data-testid="stForm"], [data-testid="stExpander"] details {
  background: #ffffff; border: 1px solid #e1e4dc !important; border-radius: 14px !important;
  box-shadow: 0 1px 2px rgba(23, 32, 27, 0.05);
}
[data-testid="stExpander"] summary { font-weight: 600; }
[data-testid="stMetric"] {
  background: #ffffff; border: 1px solid #e1e4dc; border-radius: 14px; padding: 12px 16px;
  box-shadow: 0 1px 2px rgba(23, 32, 27, 0.05);
}
[data-testid="stMetricLabel"] p { color: #4a554e !important; font-weight: 600; font-size: 0.85rem; }
[data-testid="stMetricValue"] { font-weight: 700; color: #17201b; font-size: 1.65rem !important; line-height: 1.25; }
[data-testid="stPlotlyChart"] {
  background: #ffffff; border: 1px solid #e1e4dc; border-radius: 14px;
  box-shadow: 0 1px 2px rgba(23, 32, 27, 0.05);
}
/* botones */
.stButton button, .stDownloadButton button, .stLinkButton a, [data-testid="stFormSubmitButton"] button {
  border-radius: 10px !important; font-weight: 600 !important; min-height: 2.75rem;
}
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"], .stLinkButton a {
  border-color: #b9c8bd !important; color: #1a5f3f !important;
}
/* encabezado del sitio */
.predweem-cabecera { background: #1a5f3f; color: #ffffff; border-radius: 16px; padding: 18px 24px; margin: 0 0 18px;
  display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 6px 24px; }
.predweem-cabecera .marca { font-size: 0.8rem; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: #bfe3cc; }
.predweem-cabecera .sitio { font-size: 1.9rem; font-weight: 700; line-height: 1.15; color: #ffffff; margin: 2px 0 0; }
.predweem-cabecera .coords { font-size: 0.85rem; color: #cfe6d8; }
/* celular */
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"], .block-container { padding-left: 0.8rem !important; padding-right: 0.8rem !important; }
  .predweem-cabecera { padding: 14px 16px; border-radius: 12px; }
  .predweem-cabecera .sitio { font-size: 1.45rem; }
  [data-testid="stMetric"] { padding: 10px 12px; }
}
</style>"""


def encabezado(titulo: str, titulo_pestana: str) -> None:
    """Configuración de la página, fondo liso claro y título."""
    try:
        st.set_page_config(page_title=titulo_pestana, layout="wide", page_icon="🌾", initial_sidebar_state="collapsed")
    except Exception:  # noqa: BLE001  (ya configurada en esta ejecución)
        pass
    st.markdown(FONDO_CSS, unsafe_allow_html=True)
    st.markdown(_cabecera_html(titulo), unsafe_allow_html=True)


def _cabecera_html(titulo: str) -> str:
    """Banda verde con el sitio. Acepta los títulos de las apps, p. ej. «🌾 PREDWEEM LOLIUM — BORDENAVE (BA) lat=… lon=…»,
    «… — LARTIGAU (BA, lat=…; lon=…)» o «… — CHASCOMÚS · prueba»."""
    lat = re.search(r"lat=(-?[\d.]+)", titulo)
    lon = re.search(r"lon=(-?[\d.]+)", titulo)
    sitio = titulo.split("—", 1)[1] if "—" in titulo else re.sub(r"^[^\w(]+", "", titulo)
    sitio = re.sub(r"[,;]?\s*lat=-?[\d.]+[;,]?\s*lon=-?[\d.]+", "", sitio).strip()
    if sitio.count("(") > sitio.count(")"):
        sitio += ")"
    # mayúsculas sostenidas → nombre propio («SAN PEDRO (BA)» → «San Pedro (BA)»); siglas cortas quedan igual
    sitio = " ".join(w.capitalize() if w.isupper() and len(w.strip("(),")) > 2 else w for w in sitio.split())
    coords = (f"<div class='coords'>lat {float(lat.group(1)):.3f} · lon {float(lon.group(1)):.3f}</div>"
              if lat and lon else "")
    return ("<div class='predweem-cabecera'><div><div class='marca'>PREDWEEM · Raigrás (Lolium multiflorum)</div>"
            f"<h1 class='sitio'>{html.escape(sitio)}</h1></div>{coords}</div>")


def barra_lateral(base: Path, localidad: str) -> dict:  # noqa: ARG001  (se conserva la firma de las apps)
    """Parámetros del tiempo térmico y de la ventana del graminicida de barbecho.

    Antes iban en la barra lateral; ahora van en un desplegable cerrado debajo de la cabecera y la app no tiene barra
    lateral. Mismos valores por defecto (2, 20 y 30 °C; 600–800 °Cd)."""
    with st.expander("⚙️ Ajustes del graminicida de barbecho (avanzado)", expanded=False):
        st.caption("Tiempo térmico sobre la temperatura media del aire y ventana del graminicida de barbecho "
                   "(600–800 °Cd: raigrás de 4 a 6 macollos). Cambiarlos solo si se conoce el ajuste del sitio.")
        c1, c2, c3, c4, c5 = st.columns(5)
        with c1:
            t_base = st.number_input("T Base", value=2.0, step=0.5)
        with c2:
            t_opt = st.number_input("T Óptima Max", value=20.0, step=1.0)
        with c3:
            t_crit = st.number_input("T Crítica (Stop)", min_value=26.0, max_value=42.0, value=30.0, step=0.5)
        with c4:
            tt_control = st.number_input("TT inicio de la ventana (4 macollos, °Cd)", min_value=0, value=600, step=10)
        with c5:
            tt_limite = st.number_input("TT fin de la ventana (6 macollos, °Cd)", min_value=0, value=800, step=10)
    return dict(t_base=float(t_base), t_opt=float(t_opt), t_crit=float(t_crit),
                tt_control=float(tt_control), tt_limite=float(tt_limite))


@st.cache_data(ttl=900, show_spinner=False)
def _leer_meteo(ruta: str, modificado: float) -> pd.DataFrame:  # noqa: ARG001  (``modificado`` invalida el caché)
    return pd.read_csv(ruta)


def cargar_meteo(base: Path, url_respaldo: str | None = None) -> pd.DataFrame | None:
    """Clima diario de la campaña (registrado y pronóstico) desde ``meteo_daily.csv`` del repositorio; si falta y
    hay ``url_respaldo``, desde esa dirección."""
    ruta = Path(base) / "meteo_daily.csv"
    try:
        if ruta.is_file():
            return _leer_meteo(str(ruta), ruta.stat().st_mtime)
        if url_respaldo:
            return pd.read_csv(url_respaldo)
    except Exception as e:  # noqa: BLE001
        st.error(f"No se pudo leer el clima: {e}")
        return None
    st.warning("No se encontró `meteo_daily.csv` en el repositorio.")
    return None


def _escribir_hoja(writer, tabla, nombre):
    if not isinstance(tabla, pd.DataFrame) or tabla.empty:
        return
    tabla.to_excel(writer, sheet_name=nombre, index=False)
    hoja = writer.sheets[nombre]
    ult = max(0, len(tabla.columns) - 1)
    hoja.freeze_panes(1, 0)
    hoja.autofilter(0, 0, len(tabla), ult)
    hoja.set_column(0, ult, 18)


def descarga_excel(resultados: dict | None, nombre: str, clave: str) -> None:
    """Botón de descarga con los resultados que muestra la app (hojas de ``mostrar_alerta_lolmu``)."""
    if not isinstance(resultados, dict) or not resultados:
        return
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter", datetime_format="dd/mm/yyyy", date_format="dd/mm/yyyy") as writer:
        for hoja, tabla in resultados.items():
            _escribir_hoja(writer, tabla, hoja)
    emision = resultados["Resumen"].set_index("Indicador")["Valor"].get("Fecha de emisión", "") if "Resumen" in resultados else ""
    st.divider()
    st.subheader("📥 Descarga de resultados")
    st.caption("Excel con los resultados que muestra la app para la fecha de emisión elegida: qué hacer esta semana, nivel y "
               "probabilidad de gran flujo, ventana del graminicida de barbecho (600–800 °Cd), residual a la siembra, "
               "emergencia acumulada esperada, alerta semanal, tiempo térmico, conteos usados, clima, parámetros y validación.")
    st.download_button(label="📊 Descargar resultados en Excel", data=buf.getvalue(),
                       file_name=f"PREDWEEM_Lolium_{nombre}_alerta_{str(emision).replace('/', '-') or 'resultados'}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch", key=clave)
