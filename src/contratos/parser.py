"""Lectura de contratos ODCS: YAML, validacion contra el esquema vendorizado y modelo."""

import json
import pathlib
import re

import jsonschema
import yaml

from contratos import modelo

RUTA_ESQUEMA = pathlib.Path(__file__).resolve().parents[2] / "vendor" / "odcs" / "odcs-json-schema-v3.1.0.json"

_TRADUCCION = {
    "required": "falta la propiedad requerida",
    "additionalProperties": "propiedad no permitida",
    "type": "tipo de dato no valido",
    "enum": "valor no permitido",
    "const": "valor no permitido",
    "pattern": "formato no valido",
    "format": "formato no valido",
    "minItems": "lista vacia o incompleta",
    "minLength": "texto vacio",
    "minimum": "valor menor al minimo",
    "maximum": "valor mayor al maximo",
}

_validador = None


def validador(ruta=None):
    """Validador jsonschema del esquema ODCS (cacheado para la ruta por defecto)."""
    global _validador
    if ruta is None and _validador is not None:
        return _validador
    esquema = json.loads(pathlib.Path(ruta or RUTA_ESQUEMA).read_text(encoding="utf-8"))
    clase = jsonschema.validators.validator_for(esquema)
    clase.check_schema(esquema)
    instancia = clase(esquema)
    if ruta is None:
        _validador = instancia
    return instancia


def _mensaje(error):
    ruta = "/".join(str(p) for p in error.absolute_path) or "raiz"
    texto = _TRADUCCION.get(error.validator, "no cumple la regla del esquema")
    if error.validator in ("required", "additionalProperties"):
        m = re.search(r"'([^']+)'", error.message)
        if m:
            texto += " " + m.group(1)
    return ruta + ": " + texto


def errores_esquema(datos, ruta=None):
    """Lista de mensajes en Espanol con la ruta del error, ordenada para ser determinista."""
    errores = sorted(validador(ruta).iter_errors(datos), key=lambda e: [str(p) for p in e.absolute_path])
    return [_mensaje(e) for e in errores]


def cargar_texto(texto):
    """Devuelve (Contrato, errores_de_esquema). Lanza ErrorContrato si el YAML no es un mapa."""
    try:
        datos = yaml.safe_load(texto)
    except yaml.YAMLError as exc:
        raise modelo.ErrorContrato("YAML invalido: " + str(exc).splitlines()[0]) from exc
    contrato = modelo.desde_dict(datos)
    return contrato, errores_esquema(datos)


def cargar_archivo(ruta):
    return cargar_texto(pathlib.Path(ruta).read_text(encoding="utf-8"))
