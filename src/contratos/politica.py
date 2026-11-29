"""Niveles de aprobacion (highest wins), excepciones vigentes y carga de politicas desde politicas/."""

import datetime
import pathlib

import yaml

from contratos.reglas import Politicas

ORDEN_NIVEL = {"NIVEL_1": 1, "NIVEL_2": 2, "NIVEL_3": 3, "BLOQUEADO": 4}


class ErrorPolitica(ValueError):
    """Falta un archivo de politica o no es valido."""


def _leer(directorio, nombre, obligatorio=True):
    ruta = pathlib.Path(directorio) / nombre
    if not ruta.is_file():
        if obligatorio:
            raise ErrorPolitica("Falta la politica " + str(ruta))
        return None
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    if datos is None:
        return {}
    if not isinstance(datos, dict):
        raise ErrorPolitica("La politica " + str(ruta) + " debe ser un mapa")
    return datos


def cargar_politicas(directorio):
    aprobacion = _leer(directorio, "aprobacion.yaml")
    obligatorios = _leer(directorio, "obligatorios.yaml")
    excepciones = _leer(directorio, "excepciones.yaml", obligatorio=False) or {}
    aprobadores = _leer(directorio, "aprobadores.yaml", obligatorio=False) or {}
    return Politicas(
        aprobacion=aprobacion,
        obligatorios=obligatorios,
        excepciones=list(excepciones.get("excepciones") or []),
        aprobadores=aprobadores,
    )


def _cumple(reglas, disparadores):
    for clave, valor in (reglas or {}).items():
        if clave == "cambia":
            if any("cambia." + item in disparadores for item in (valor or [])):
                return True
        elif clave == "dependientes_afectados":
            if valor == "mayor_que_0" and "dependientes_afectados" in disparadores:
                return True
        elif valor is True and clave in disparadores:
            return True
    return False


def nivel(config, disparadores):
    """Nivel mas alto cuyo disparador se cumple. Sin disparadores de nivel 2 o 3, el cambio es nivel 1."""
    for nombre, etiqueta in (("nivel_3", "NIVEL_3"), ("nivel_2", "NIVEL_2"), ("nivel_1", "NIVEL_1")):
        if _cumple(config.get(nombre), disparadores):
            return etiqueta
    return "NIVEL_1"


def _fecha(valor):
    if isinstance(valor, datetime.date):
        return valor
    return datetime.date.fromisoformat(str(valor))


def excepcion(lista, contrato_id, codigo, hoy):
    """Excepcion activa y no vencida para contrato y regla, o None."""
    for exc in lista:
        if exc.get("contrato_id") != contrato_id or exc.get("regla_codigo") != codigo:
            continue
        if exc.get("activa", True) is not True:
            continue
        if _fecha(exc["vence_en"]) >= hoy:
            return exc
    return None
