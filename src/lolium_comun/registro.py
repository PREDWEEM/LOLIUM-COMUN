"""Registro de las alertas que emite cada app.

Corre la app de Streamlit sin navegador (``streamlit.testing.v1.AppTest``), con los datos que tiene el repositorio en ese
momento (clima del día y conteos del sitio), y agrega una fila con la alerta que muestra por defecto: la del último día con
clima observado. Sirve para saber después qué indicó la app cada día, con la información que había entonces (validación
prospectiva).

Uso, desde la carpeta de la app:

    python -m lolium_comun.registro app_emergencia.py                  # escribe en data/registro_alertas/
    python -m lolium_comun.registro app_emergencia.py --carpeta otra/

Se escribe un archivo por año de emisión (``alertas_<año>.csv``). Si nada cambió desde la última fila (misma emisión,
mismo clima y misma alerta), no se agrega otra.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import __version__

COLUMNAS = [
    "registrado_utc", "localidad", "emision", "nivel", "probabilidad_pct", "informacion", "probabilidad_clima_pct",
    "probabilidad_tardia_pct", "recorrida_tardia", "primeras_plantulas", "primeras_observadas", "inicio_estimado",
    "conteos_hasta_emision", "ultimo_conteo_fecha", "ultimo_conteo_valor", "senal_calendario", "senal_lluvia",
    "tt_desde_inicio", "senal_conteo", "primer_conteo", "que_hacer", "clima_huella", "clima_ultima_fecha",
    "lolium_comun",
]
# columnas que no cuentan para decidir si la alerta cambió
VOLATILES = {"registrado_utc"}
NOMBRE = {"alerta": "Alerta", "atencion": "Atención", "baja": "Sin alerta"}


def _fecha(v) -> str:
    return "" if v is None or pd.isna(v) else pd.Timestamp(v).strftime("%Y-%m-%d")


def _num(v, nd: int = 4) -> str:
    return "" if v is None or pd.isna(v) else f"{float(v):.{nd}f}"


def emitir(app: str | Path, timeout: int = 300) -> dict:
    """Corre la app y devuelve lo que dejó ``visualizacion_alerta_lolmu.ULTIMA_EMISION``."""
    from streamlit.testing.v1 import AppTest

    app = Path(app).resolve()
    sys.path.insert(0, str(app.parent))  # los archivos puente y los parámetros de la app
    at = AppTest.from_file(str(app), default_timeout=timeout)
    at.run()
    if at.exception:
        raise RuntimeError(f"La app falló: {at.exception[0].value}")
    vis = sys.modules.get("lolium_comun.visualizacion_alerta_lolmu")
    emision = getattr(vis, "ULTIMA_EMISION", None) if vis else None
    if not emision:
        avisos = "; ".join(w.value for w in at.warning) or "sin avisos"
        raise RuntimeError(f"La app no calculó la alerta ({avisos}).")
    return emision


def fila(e: dict, ahora: datetime | None = None) -> dict:
    r, s = e["resultado"], e["resultado"].get("senales", {})
    clima = e["clima"]
    huella = hashlib.sha256(clima.to_csv(index=False).encode("utf-8")).hexdigest()[:12]
    fechas = pd.to_datetime(clima["Fecha"], errors="coerce") if "Fecha" in clima else pd.Series(dtype="datetime64[ns]")
    ult = e.get("ultimo_conteo") or (None, None)
    tardia = r.get("probabilidad_tardia")
    return {
        "registrado_utc": (ahora or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "localidad": e["localidad"],
        "emision": _fecha(e["emision"]),
        "nivel": NOMBRE.get(r["nivel"], r["nivel"]),
        "probabilidad_pct": _num(100 * r["probabilidad"], 1),
        "informacion": r["nivel_info"],
        "probabilidad_clima_pct": _num(100 * r["probabilidad_clima"], 1),
        "probabilidad_tardia_pct": "" if tardia is None else _num(100 * tardia, 1),
        "recorrida_tardia": "si" if r.get("recorrida_tardia") else "",
        "primeras_plantulas": _fecha(r.get("primeras_plantulas")),
        "primeras_observadas": _fecha(r.get("primeras_observadas")),
        "inicio_estimado": _fecha(r.get("inicio_estimado")),
        "conteos_hasta_emision": e.get("conteos_hasta_emision", 0),
        "ultimo_conteo_fecha": _fecha(ult[0]),
        "ultimo_conteo_valor": _num(ult[1], 1),
        "senal_calendario": _num(s.get("cal")),
        "senal_lluvia": _num(s.get("lluvia")),
        "tt_desde_inicio": _num(s.get("tt_inicio"), 1),
        "senal_conteo": _num(s.get("g1")),
        "primer_conteo": "" if s.get("primer") is None else int(s["primer"]),
        "que_hacer": " | ".join(e.get("que_hacer") or []),
        "clima_huella": huella,
        "clima_ultima_fecha": _fecha(fechas.max()) if len(fechas) else "",
        "lolium_comun": __version__,
    }


def _ultima_fila(ruta: Path) -> dict | None:
    if not ruta.is_file():
        return None
    with ruta.open(encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    return filas[-1] if filas else None


def registrar(app: str | Path, carpeta: str | Path = "data/registro_alertas") -> tuple[Path, bool, dict]:
    """Agrega la alerta actual al registro del año. Devuelve (archivo, si se agregó, fila)."""
    nueva = fila(emitir(app))
    ruta = Path(carpeta) / f"alertas_{nueva['emision'][:4]}.csv"
    previa = _ultima_fila(ruta)
    igual = previa is not None and all(str(previa.get(k, "")) == str(nueva[k]) for k in COLUMNAS if k not in VOLATILES)
    if igual:
        return ruta, False, nueva
    ruta.parent.mkdir(parents=True, exist_ok=True)
    nuevo_archivo = not ruta.is_file()
    with ruta.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS)
        if nuevo_archivo:
            w.writeheader()
        w.writerow(nueva)
    return ruta, True, nueva


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("app", help="archivo principal de la app de Streamlit")
    ap.add_argument("--carpeta", default="data/registro_alertas", help="carpeta del registro (por defecto, %(default)s)")
    a = ap.parse_args(argv)
    ruta, agregada, f = registrar(a.app, a.carpeta)
    estado = "agregada" if agregada else "sin cambios, no se agregó"
    print(f"{f['localidad']} · emisión {f['emision']} · {f['nivel']} ({f['probabilidad_pct']} %) · {estado} · {ruta}")


if __name__ == "__main__":
    main()
