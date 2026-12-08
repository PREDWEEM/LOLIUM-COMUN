from urllib.parse import unquote

import pandas as pd
from conftest import DATOS

from lolium_comun import informe

RESUMEN = pd.DataFrame({"Indicador": ["Qué hacer esta semana (1)", "Localidad", "Fecha de emisión", "Nivel de alerta",
                                      "Probabilidad de gran flujo (≥ 5 %) en 7 días (%)", "Información usada",
                                      "Señal de lluvia (respuesta relativa, %)", "Infestación (pl/m²)"],
                        "Valor": ["Recorrer el lote y preparar el control.", "Bordenave (Buenos Aires)", "20/04/2026",
                                  "Alerta", 52.0, "clima + fecha de primeras plántulas", 18.4, "1.017 pl/m²"]})
SERIE = pd.DataFrame({"Fecha": pd.date_range("2026-03-02", periods=8, freq="7D"),
                      "Probabilidad de gran flujo (%)": [5, 12, 18, 30, 52, 40, 20, 8]})


def test_datos_y_mensaje():
    d = informe.datos(RESUMEN, "Bordenave", "Potrero 1", pd.Timestamp("2026-04-20"))
    assert d["nivel"] == "Alerta" and d["probabilidad"] == 52.0 and d["semana"] == "20/04 al 26/04/2026"
    assert [i for i, _ in d["filas"]] == ["Información usada", "Infestación (pl/m²)"]  # sin lo ya mostrado ni el detalle técnico
    t = informe.texto_whatsapp(d, "https://x.streamlit.app/")
    assert "Lote: Potrero 1" in t and "🔴 *Alerta*" in t and "• Recorrer el lote" in t and t.endswith("https://x.streamlit.app/")
    enlace = informe.enlace_whatsapp(t, "+54 9 291 412-3456")
    assert enlace.startswith("https://wa.me/5492914123456?text=") and unquote(enlace.split("text=")[1]) == t
    assert informe.enlace_whatsapp(t).startswith("https://wa.me/?text=")


def test_pdf_una_pagina():
    d = informe.datos(RESUMEN, "Bordenave", None, pd.Timestamp("2026-04-20"))
    b = informe.pdf(d, SERIE, "https://x.streamlit.app/")
    assert b.startswith(b"%PDF") and b.count(b"/Type /Page\n") + b.count(b"/Type /Page ") + b.count(b"/Type /Page>") >= 1


APP = '''
import pandas as pd
from lolium_comun import visualizacion_alerta_lolmu as vis
vis.mostrar_alerta_lolmu(pd.read_csv(r"{meteo}"), localidad="Bordenave")
'''


def test_app_muestra_informe(tmp_path):
    from streamlit.testing.v1 import AppTest
    app = tmp_path / "app.py"
    app.write_text(APP.format(meteo=DATOS / "meteo_bordenave_2026.csv"), encoding="utf-8")
    at = AppTest.from_file(str(app), default_timeout=120)
    at.run()
    assert not at.exception
    assert [b.label for b in at.get("link_button")] == ["💬 Compartir por WhatsApp"]
    assert at.get("link_button")[0].proto.url.startswith("https://wa.me/?text=")
