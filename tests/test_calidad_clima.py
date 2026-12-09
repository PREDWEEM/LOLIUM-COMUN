import numpy as np
import pandas as pd
from conftest import DATOS

from lolium_comun import calidad_clima as cc


def _meteo(n_obs=60, n_prov=0, n_pron=7, desde="2027-03-01", tipo_col="TipoDato"):
    fechas = pd.date_range(desde, periods=n_obs + n_prov + n_pron, freq="D")
    tipos = ["Observado"] * n_obs + ["Provisional"] * n_prov + ["Pronostico"] * n_pron
    fuentes = ["SIGA_INTA_X"] * n_obs + ["ECMWF_IFS_HISTORICO"] * n_prov + ["ECMWF_ENS"] * n_pron
    return pd.DataFrame({"Fecha": fechas.strftime("%Y-%m-%d"), "TMAX": 20.0, "TMIN": 8.0, "Prec": 0.0,
                         tipo_col: tipos, "Fuente": fuentes})


def test_estacion_al_dia():
    m = _meteo()
    ult = pd.Timestamp("2027-03-01") + pd.Timedelta(days=59)
    d = cc.diagnostico(m, ult, hoy=ult + pd.Timedelta(days=1))
    assert d["nivel"] == "ok" and not d["avisos"] and d["dias_pronostico"] == 7
    assert d["resumen"] == f"datos hasta el {ult:%d/%m/%Y} · estación SIGA–INTA · pronóstico: 7 día(s)"


def test_estacion_que_no_informa():
    m = _meteo(n_obs=40, n_prov=20)
    ult = pd.Timestamp("2027-03-01") + pd.Timedelta(days=59)
    d = cc.diagnostico(m, ult, hoy=ult)
    assert d["nivel"] == "aviso" and "estación hasta el" in d["resumen"]
    assert d["avisos"][0].startswith("La estación no informa desde el 09/04/2027: desde el 10/04/2027 se usan datos "
                                     "provisorios del modelo ECMWF (20 de los últimos 30 días)")


def test_faltantes_y_atraso():
    m = _meteo(n_pron=0)
    m.loc[50, "Prec"] = np.nan          # un día sin lluvia cargada
    m = m.drop(index=52)                # y un día que no está
    ult = pd.Timestamp("2027-03-01") + pd.Timedelta(days=59)
    d = cc.diagnostico(m, ult, hoy=ult + pd.Timedelta(days=10))
    assert d["nivel"] == "problema"
    assert any(a.startswith("Faltan datos de 2 día(s)") for a in d["avisos"])
    assert any(a.startswith("El clima está atrasado") and "(10 días)" in a for a in d["avisos"])


def test_sitio_sin_estacion_y_columnas_en_mayusculas():
    m = pd.DataFrame({"Fecha": pd.date_range("2027-02-01", periods=30).strftime("%Y-%m-%d"), "TMAX": 25.0, "TMIN": 10.0,
                      "Prec": 1.0, "FUENTE": "ERA5", "TIPO": "REANALISIS_FALLBACK"})
    d = cc.diagnostico(m, pd.Timestamp("2027-03-02"), hoy=pd.Timestamp("2027-03-03"))
    assert d["nivel"] == "info" and "sitio sin estación: reanálisis ERA5" in d["resumen"]


def test_emision_pasada_no_mira_el_archivo_posterior():
    m = _meteo(n_obs=40, n_prov=20)
    d = cc.diagnostico(m, pd.Timestamp("2027-03-25"), hoy=pd.Timestamp("2027-05-01"))
    assert d["nivel"] == "ok" and d["resumen"].startswith("emisión del 25/03/2027 con el clima registrado hasta ese día")


def test_archivo_real_de_bordenave():
    d = cc.diagnostico(pd.read_csv(DATOS / "meteo_bordenave_2026.csv"), pd.Timestamp("2026-04-20"),
                       hoy=pd.Timestamp("2026-04-21"))
    assert d["nivel"] in ("ok", "aviso", "info") and d["resumen"]


def test_campania_recien_iniciada_solo_pronostico():
    m = _meteo(n_obs=0, n_pron=7, desde="2027-01-01")
    d = cc.diagnostico(m, pd.Timestamp("2027-01-01"), hoy=pd.Timestamp("2027-01-01"))
    assert d["nivel"] == "info" and not d["avisos"]
    assert d["resumen"] == "campaña recién iniciada: todavía no hay días registrados · pronóstico: 7 día(s)"
