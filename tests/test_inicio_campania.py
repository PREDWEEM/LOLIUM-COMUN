import pandas as pd

from lolium_comun.visualizacion_alerta_lolmu import _ultima_observada


def test_emision_el_primer_dia_si_solo_hay_pronostico():
    m = pd.DataFrame({"Fecha": pd.date_range("2027-01-01", periods=7).strftime("%Y-%m-%d"), "TipoDato": "Pronostico"})
    assert _ultima_observada(m) == pd.Timestamp("2027-01-01")
    m.loc[:1, "TipoDato"] = "Observado"
    assert _ultima_observada(m) == pd.Timestamp("2027-01-02")
