"""Transporte HTTP falso y datos sinteticos para las pruebas de CI."""
import json
import os
import sys
from urllib.parse import parse_qs, urlsplit

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_CARPETA_CI = os.path.join(RAIZ, "scripts", "ci")
if _CARPETA_CI not in sys.path:
    sys.path.insert(0, _CARPETA_CI)

import _github  # noqa: E402

REPO = "dueno/repo-prueba"


class Transporte:
    """Responde por (metodo, ruta relativa al repo). Registra cada llamada."""

    def __init__(self, rutas=None):
        self.rutas = dict(rutas or {})
        self.llamadas = []

    def __call__(self, metodo, url, cabeceras, cuerpo):
        partes = urlsplit(url)
        ruta = "/" + "/".join(partes.path.split("/")[4:])
        query = {k: v[0] for k, v in parse_qs(partes.query).items()}
        datos = json.loads(cuerpo.decode("utf-8")) if cuerpo else None
        self.llamadas.append({"metodo": metodo, "ruta": ruta, "query": query, "cuerpo": datos,
                              "cabeceras": cabeceras})
        clave = (metodo, ruta)
        if clave not in self.rutas:
            return 404, json.dumps({"message": "Not Found"})
        respuesta = self.rutas[clave]
        if callable(respuesta):
            respuesta = respuesta(query)
        estado, payload = respuesta
        return estado, ("" if payload is None else json.dumps(payload))

    def llamadas_a(self, metodo, ruta):
        return [c for c in self.llamadas if c["metodo"] == metodo and c["ruta"] == ruta]


def pagina_unica(lista):
    """Devuelve la lista en la pagina 1 y vacio despues (para paginar_ con un solo lote)."""
    return lambda query: (200, lista if int(query.get("page", "1")) == 1 else [])


def cliente(rutas=None):
    transporte = Transporte(rutas)
    return _github.ClienteGitHub(REPO, "token-falso-no-real", transporte=transporte), transporte


def comentario(cuerpo, login="filogonzalez", creado="2026-11-20T10:00:00Z", bot=False, cid=1):
    tipo = "Bot" if bot else "User"
    usuario_login = "github-actions[bot]" if bot else login
    return {"id": cid, "body": cuerpo, "created_at": creado,
            "user": {"login": usuario_login, "type": tipo}}


POLITICA_PRUEBA = {
    "permitir_autoaprobacion": True,
    "roles": {
        "responsable_producto": {"cuentas_saldos": ["filogonzalez"], "tarjetas_consumos": ["otra.persona"]},
        "coe": ["filogonzalez"],
        "gobierno": ["gob.persona"],
    },
    "niveles": {"NIVEL_1": ["responsable_producto"], "NIVEL_2": ["coe"], "NIVEL_3": ["coe", "gobierno"]},
    "promocion_pre": ["coe"],
}


def politica_sin_autoaprobacion():
    pol = json_copia(POLITICA_PRUEBA)
    pol["permitir_autoaprobacion"] = False
    return pol


def json_copia(obj):
    return json.loads(json.dumps(obj))
