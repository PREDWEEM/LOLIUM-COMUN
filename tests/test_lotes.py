import base64
import json
import time

import pandas as pd
import pytest
from conftest import DATOS

from lolium_comun import lotes


def _token(uid="u1", email="a@b.com", exp=None, aud=lotes.PROYECTO):
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")  # noqa: E731
    return f"{enc({'alg': 'RS256'})}.{enc({'user_id': uid, 'email': email, 'aud': aud, 'exp': exp or time.time() + 3600})}.firma"


class Resp:
    def __init__(self, status=200, datos=None):
        self.status_code, self._d = status, datos or {}
        self.headers = {"content-type": "application/json"}

    def json(self):
        return self._d


class Firestore:
    """Firestore en memoria que responde a los pedidos REST de ``lotes``."""

    def __init__(self):
        self.docs, self.pedidos = {}, []

    def request(self, metodo, url, headers=None, json=None, params=None, timeout=None):  # noqa: A002
        self.pedidos.append((metodo, url, headers))
        assert headers["Authorization"].startswith("Bearer ")
        ruta = url.split("/documents/", 1)[1]
        if metodo == "PATCH":
            self.docs[ruta] = {"name": "projects/x/databases/(default)/documents/" + ruta, "fields": json["fields"]}
            return Resp(200, self.docs[ruta])
        if metodo == "DELETE":
            self.docs.pop(ruta, None)
            return Resp(200)
        if metodo == "GET":
            docs = [d for k, d in self.docs.items() if k.startswith(ruta + "/")]
            return Resp(200, {"documents": docs}) if docs else Resp(200, {})
        raise AssertionError(metodo)


@pytest.fixture
def fs(monkeypatch):
    f = Firestore()
    monkeypatch.setattr(lotes.requests, "request", f.request)
    return f


def test_token_del_enlace():
    s = lotes.sesion_desde_token(_token())
    assert s["uid"] == "u1" and s["email"] == "a@b.com" and s["renovar"] is None
    with pytest.raises(lotes.ErrorLotes, match="venció"):
        lotes.sesion_desde_token(_token(exp=time.time() - 10))
    with pytest.raises(lotes.ErrorLotes, match="no corresponde"):
        lotes.sesion_desde_token(_token(aud="otro-proyecto"))


def test_ingreso_con_email(monkeypatch):
    def post(url, params=None, json=None, data=None, timeout=None):  # noqa: A002
        if json["password"] != "bien":
            return Resp(400, {"error": {"message": "INVALID_LOGIN_CREDENTIALS"}})
        return Resp(200, {"localId": "u9", "email": json["email"], "idToken": _token("u9"), "refreshToken": "r",
                          "expiresIn": "3600"})
    monkeypatch.setattr(lotes.requests, "post", post)
    assert lotes.ingresar("x@y.com", "bien")["uid"] == "u9"
    with pytest.raises(lotes.ErrorLotes, match="incorrectos"):
        lotes.ingresar("x@y.com", "mal")


def test_guardar_listar_borrar(fs):
    s = lotes.sesion_desde_token(_token())
    conteos = pd.DataFrame({"Fecha": pd.to_datetime(["2027-03-01", "2027-03-08"]), "PLM2": [0.0, 12.0]})
    ident = lotes.guardar(s, "Tres Arroyos", 2027, "La Esperanza – potrero 3", pd.Timestamp("2027-03-08"),
                          pd.Timestamp("2027-06-10").date(), "Media", conteos)
    assert ident == "tres-arroyos-2027-la-esperanza-potrero-3"
    lotes.guardar(s, "Balcarce", 2027, "Otro", None, None, None, None)
    tt = lotes.listar(s, "Tres Arroyos", 2027)
    assert [x["nombre"] for x in tt] == ["La Esperanza – potrero 3"]
    lote = tt[0]
    assert lote["primeras"] == "2027-03-08" and lote["siembra"] == "2027-06-10" and lote["infestacion"] == "Media"
    assert lotes.conteos_df(lote)["Plántulas"].tolist() == [0.0, 12.0]
    assert all("/usuarios/u1/lotes" in url for _, url, _ in fs.pedidos)  # siempre bajo el usuario de la sesión
    lotes.borrar(s, lote["id"])
    assert lotes.listar(s, "Tres Arroyos", 2027) == []


APP = '''
import pandas as pd
from lolium_comun import visualizacion_alerta_lolmu as vis
vis.mostrar_alerta_lolmu(pd.read_csv(r"{meteo}"), localidad="Bordenave")
'''


def _app(tmp_path):
    from streamlit.testing.v1 import AppTest
    app = tmp_path / "app.py"
    app.write_text(APP.format(meteo=DATOS / "meteo_bordenave_2026.csv"), encoding="utf-8")
    return AppTest.from_file(str(app), default_timeout=120)


def test_app_sin_sesion_muestra_ingreso(tmp_path):
    at = _app(tmp_path)
    at.run()
    assert not at.exception
    assert any(e.label.startswith("📁 Mis lotes") for e in at.expander)
    assert [t.label for t in at.text_input][:2] == ["Email", "Contraseña"]


def test_app_con_sesion_carga_y_guarda_lote(tmp_path, fs):
    s = lotes.sesion_desde_token(_token())
    conteos = pd.DataFrame({"Fecha": pd.to_datetime(["2026-03-02", "2026-03-09"]), "PLM2": [0.0, 7.0]})
    lotes.guardar(s, "Bordenave", 2026, "Potrero 1", pd.Timestamp("2026-03-09"), None, "Alta", conteos)

    at = _app(tmp_path)
    at.query_params["t"] = _token()
    at.run()
    assert not at.exception
    lote = at.selectbox(key="predweem_lote_elegido")
    assert lote.options == [lotes.NUEVO, "Potrero 1"]
    lote.select("Potrero 1").run()
    assert not at.exception and not at.warning
    assert at.date_input(key="alerta_lolmu_primeras").value == pd.Timestamp("2026-03-09").date()
    assert at.selectbox(key="alerta_lolmu_infestacion").value == "Alta"
    assert at.session_state["alerta_lolmu_tabla_base"]["Plántulas"].tolist() == [0.0, 7.0]

    # se cambia la fecha de primeras plántulas, se actualiza la alerta y se guarda
    at.date_input(key="alerta_lolmu_primeras").set_value(pd.Timestamp("2026-03-12").date())
    at.button[[b.label for b in at.button].index("Actualizar alerta")].click().run()
    at.button(key="predweem_lote_guardar").click().run()
    assert not at.exception
    assert any("Datos guardados" in x.value for x in at.success)
    assert lotes.listar(s, "Bordenave", 2026)[0]["primeras"] == "2026-03-12"
