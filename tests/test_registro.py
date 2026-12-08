import csv

from conftest import DATOS

from lolium_comun import registro

APP = '''
import pandas as pd
from lolium_comun import visualizacion_alerta_lolmu as vis
meteo = pd.read_csv(r"{meteo}")
vis.mostrar_alerta_lolmu(meteo, localidad="Prueba")
'''


def test_registra_una_fila_y_no_repite(tmp_path):
    app = tmp_path / "app.py"
    app.write_text(APP.format(meteo=DATOS / "meteo_bordenave_2026.csv"), encoding="utf-8")
    carpeta = tmp_path / "registro"

    ruta, agregada, fila = registro.registrar(app, carpeta)
    assert agregada and ruta.name == f"alertas_{fila['emision'][:4]}.csv"
    assert fila["localidad"] == "Prueba" and fila["nivel"] in ("Alerta", "Atención", "Sin alerta")
    assert 0 <= float(fila["probabilidad_pct"]) <= 100 and fila["informacion"] == 1

    _, agregada2, _ = registro.registrar(app, carpeta)  # nada cambió: no se agrega otra fila
    assert not agregada2
    with ruta.open(encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    assert len(filas) == 1 and list(filas[0]) == registro.COLUMNAS
