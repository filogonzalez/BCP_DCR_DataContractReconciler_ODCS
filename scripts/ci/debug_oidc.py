"""Pide un token OIDC de GitHub y muestra solo los reclamos sub, aud e iss.

Nunca imprime el token. Si un valor menciona el espacio de trabajo de Databricks,
se oculta. Requiere permissions: id-token: write.
Variable: AUDIENCIA (opcional; vacia usa la audiencia por defecto).
"""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.parse
import urllib.request

RECLAMOS = ("sub", "aud", "iss")
MARCA_OCULTA = "<valor oculto: menciona el espacio de trabajo>"


def url_con_audiencia(url: str, audiencia: str) -> str:
    if not audiencia:
        return url
    separador = "&" if "?" in url else "?"
    return url + separador + urllib.parse.urlencode({"audience": audiencia})


def solicitar_token(url: str, portador: str, audiencia: str = "") -> str:
    peticion = urllib.request.Request(
        url_con_audiencia(url, audiencia),
        headers={"Authorization": f"Bearer {portador}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(peticion, timeout=30) as respuesta:
        datos = json.loads(respuesta.read().decode("utf-8"))
    valor = datos.get("value")
    if not isinstance(valor, str) or not valor:
        raise ValueError("la respuesta no trae token")
    return valor


def decodificar_jwt(token: str) -> dict:
    partes = token.split(".")
    if len(partes) != 3:
        raise ValueError("el token no tiene forma JWT")
    payload = partes[1] + "=" * (-len(partes[1]) % 4)
    return json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))


def redactar(valor) -> str:
    if valor is None:
        return "(ausente)"
    if isinstance(valor, list):
        valor = ",".join(str(v) for v in valor)
    texto = str(valor)
    if "databricks" in texto.lower():
        return MARCA_OCULTA
    return texto


def reclamos_visibles(reclamos: dict) -> list:
    return [(clave, redactar(reclamos.get(clave))) for clave in RECLAMOS]


def _principal() -> int:
    url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL", "")
    portador = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "")
    if not url or not portador:
        sys.stderr.write("Falta el entorno OIDC. Revise permissions: id-token: write.\n")
        return 2
    try:
        token = solicitar_token(url, portador, os.environ.get("AUDIENCIA", "").strip())
        reclamos = decodificar_jwt(token)
    except (OSError, ValueError, KeyError):
        sys.stderr.write("No se pudo obtener o leer el token OIDC.\n")
        return 1
    for clave, valor in reclamos_visibles(reclamos):
        sys.stdout.write(f"{clave}: {valor}\n")
    return 0


if __name__ == "__main__":
    sys.exit(_principal())
