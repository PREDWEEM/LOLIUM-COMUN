"""Control de los datos de clima que usa la alerta.

Clasifica cada día de ``meteo_daily.csv`` según su origen y arma un diagnóstico para la fecha de emisión:

* ``observado``: estación meteorológica (``TipoDato`` = Observado, o fuente SIGA sin columna de tipo);
* ``provisorio``: valor de modelo que se reemplaza cuando llega el dato de la estación (``Provisional``);
* ``estimado``: sitio sin estación (reanálisis ERA5, pronósticos archivados);
* ``pronostico``: pronóstico vigente, días posteriores al último dato;
* ``faltante``: fecha ausente o con temperatura o lluvia vacías.

Los archivos de las apps usan columnas ``TipoDato``/``CalidadDato``/``Fuente`` o ``TIPO``/``FUENTE``; se aceptan ambas.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

VENTANA_DIAS = 30           # días previos a la emisión que se revisan
ATRASO_TOLERADO = 3         # durante la campaña, el último dato puede tener hasta 3 días de atraso
PROVISORIOS_AVISO = 7       # con más días provisorios en la ventana, se avisa que la estación no informa
CAMPANIA = ((1, 1), (10, 1))
COLUMNAS_CLIMA = ("TMAX", "TMIN", "Prec")


def _hoy() -> pd.Timestamp:
    return pd.Timestamp(datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date())


def _col(m: pd.DataFrame, *nombres: str) -> str | None:
    bajas = {c.lower(): c for c in m.columns}
    return next((bajas[n.lower()] for n in nombres if n.lower() in bajas), None)


def clasificar(meteo: pd.DataFrame) -> pd.DataFrame:
    """Una fila por día (sin huecos) con ``Fecha``, ``clase`` y ``fuente``."""
    m = meteo.copy()
    m["Fecha"] = pd.to_datetime(m["Fecha"], errors="coerce").dt.normalize()
    m = m.dropna(subset=["Fecha"]).drop_duplicates("Fecha", keep="last").set_index("Fecha").sort_index()
    c_tipo, c_cal, c_fte = _col(m, "TipoDato", "TIPO"), _col(m, "CalidadDato"), _col(m, "Fuente", "FUENTE")
    tipo = m[c_tipo].astype(str).str.strip().str.lower() if c_tipo else pd.Series("", index=m.index)
    cal = m[c_cal].astype(str).str.strip().str.lower() if c_cal else pd.Series("", index=m.index)
    fte = m[c_fte].astype(str).str.strip() if c_fte else pd.Series("", index=m.index)
    clase = pd.Series("estimado", index=m.index)
    clase[tipo.str.contains("observ") | (tipo.eq("") & fte.str.upper().str.startswith("SIGA"))] = "observado"
    clase[tipo.str.contains("provis") | cal.str.contains("provis")] = "provisorio"
    clase[tipo.eq("pronostico")] = "pronostico"
    vacias = [c for c in COLUMNAS_CLIMA if c in m.columns]
    if vacias:
        clase[m[vacias].apply(pd.to_numeric, errors="coerce").isna().any(axis=1)] = "faltante"
    dias = pd.date_range(m.index.min(), m.index.max(), freq="D")
    out = pd.DataFrame({"clase": clase, "fuente": fte}).reindex(dias)
    out["clase"] = out["clase"].fillna("faltante")
    out["fuente"] = out["fuente"].fillna("")
    return out.rename_axis("Fecha").reset_index()


def describir_fuente(fuente: str) -> str:
    f = str(fuente).upper()
    if f.startswith("SIGA"):
        return "estación SIGA–INTA"
    if "ERA5" in f:
        return "reanálisis ERA5"
    if "METEOBAHIA" in f:
        return "pronósticos MeteoBahía archivados"
    if "ECMWF" in f:
        return "modelo ECMWF"
    return fuente or "sin dato"


def _f(d) -> str:
    return pd.Timestamp(d).strftime("%d/%m/%Y")


def diagnostico(meteo: pd.DataFrame, emision: pd.Timestamp, hoy: pd.Timestamp | None = None) -> dict:
    """Estado del clima para la emisión: ``nivel`` (ok, info, aviso, problema), ``resumen`` y ``avisos``."""
    c = clasificar(meteo)
    emision = pd.Timestamp(emision).normalize()
    hoy = pd.Timestamp(hoy).normalize() if hoy is not None else _hoy()
    datos = c[c["clase"] != "pronostico"]
    ultima = datos["Fecha"].max() if not datos.empty else None
    obs = c[c["clase"] == "observado"]
    ultima_est = obs["Fecha"].max() if not obs.empty else None
    con_estacion = ultima_est is not None
    v = c[(c["Fecha"] > emision - pd.Timedelta(days=VENTANA_DIAS)) & (c["Fecha"] <= emision)]
    cuenta = v["clase"].value_counts().to_dict()
    n_prov, n_falt = cuenta.get("provisorio", 0), cuenta.get("faltante", 0)
    pron = c[(c["clase"] == "pronostico") & (c["Fecha"] > emision)]
    fuentes = c.loc[c["clase"].isin(["observado", "estimado"]), "fuente"]
    principal = describir_fuente(fuentes.mode().iloc[0]) if not fuentes.empty else "sin dato"
    fuentes_prov = c.loc[c["clase"] == "provisorio", "fuente"]
    modelo_prov = describir_fuente(fuentes_prov.mode().iloc[0]) if not fuentes_prov.empty else "un modelo"
    modelo_prov = f"del {modelo_prov}" if modelo_prov.startswith("modelo") else f"de {modelo_prov}"

    avisos, nivel = [], "ok" if con_estacion else "info"
    en_campania = pd.Timestamp(hoy.year, *CAMPANIA[0]) <= hoy < pd.Timestamp(hoy.year, *CAMPANIA[1])
    if n_falt:
        nivel = "problema"
        avisos.append(f"Faltan datos de {n_falt} día(s) en los {VENTANA_DIAS} días previos a la emisión: la alerta puede "
                      "subestimar la lluvia o el tiempo térmico.")
    if ultima is not None and en_campania and emision >= hoy - pd.Timedelta(days=VENTANA_DIAS) \
            and (hoy - ultima).days > ATRASO_TOLERADO:
        nivel = "problema"
        avisos.append(f"El clima está atrasado: el último dato es del {_f(ultima)} ({(hoy - ultima).days} días).")
    if con_estacion and n_prov >= PROVISORIOS_AVISO:
        nivel = "aviso" if nivel in ("ok", "info") else nivel
        desde = c[(c["clase"] == "provisorio") & (c["Fecha"] > ultima_est)]["Fecha"].min()
        avisos.append(f"La estación no informa desde el {_f(ultima_est)}: "
                      + (f"desde el {_f(desde)} " if pd.notna(desde) else "")
                      + f"se usan datos provisorios {modelo_prov} ({n_prov} de los últimos {VENTANA_DIAS} días), "
                        "que se reemplazan cuando llega el dato de la estación.")
    elif n_prov:
        avisos.append(f"{n_prov} día(s) reciente(s) con datos provisorios {modelo_prov}, hasta que llegue el dato de la estación.")

    pasada = ultima is not None and emision < ultima
    if ultima is None:
        # campaña recién iniciada: todavía no hay días registrados, solo el pronóstico
        partes = ["campaña recién iniciada: todavía no hay días registrados"]
        n_pron = int((c["clase"] == "pronostico").sum())
        partes.append(f"pronóstico: {n_pron} día(s)" if n_pron else "sin pronóstico cargado")
        return {"nivel": "info", "resumen": " · ".join(partes), "avisos": [], "ultima": None, "ultima_estacion": None,
                "fuente": principal, "conteo": cuenta, "dias_pronostico": n_pron}
    elif pasada:
        partes = [f"emisión del {_f(emision)} con el clima registrado hasta ese día (archivo hasta el {_f(ultima)})"]
    else:
        partes = [f"datos hasta el {_f(ultima)}"]
    hasta = min(emision, ultima) if ultima is not None else emision
    if not con_estacion:
        partes.append(f"sitio sin estación: {principal}")
    elif ultima_est < hasta:
        partes.append(f"estación hasta el {_f(ultima_est)}, después datos provisorios")
    else:
        partes.append(principal)
    if not pasada:
        partes.append(f"pronóstico: {len(pron)} día(s)" if len(pron) else "sin pronóstico cargado")
    return {"nivel": nivel, "resumen": " · ".join(partes), "avisos": avisos, "ultima": ultima, "ultima_estacion": ultima_est,
            "fuente": principal, "conteo": cuenta, "dias_pronostico": int(len(pron))}


def texto_plano(d: dict) -> str:
    """Una línea para el Excel, el PDF y el mensaje de WhatsApp."""
    return d["resumen"] + (". " + " ".join(d["avisos"]) if d["avisos"] else "")


def mostrar(meteo: pd.DataFrame, emision: pd.Timestamp) -> dict | None:
    try:
        d = diagnostico(meteo, emision)
    except Exception as e:  # noqa: BLE001
        st.caption(f"🌦️ No se pudo revisar el clima: {e}")
        return None
    linea = f"🌦️ **Clima:** {d['resumen']}"
    if d["nivel"] in ("aviso", "problema"):
        st.warning(linea + "\n\n" + "\n\n".join(f"⚠️ {a}" for a in d["avisos"]))
    else:
        st.caption(linea + ("" if not d["avisos"] else " · " + " ".join(d["avisos"])))
    return d
