"""Lectura de politicas/aprobadores.yaml sin PyYAML (solo biblioteca estandar).

Soporta el subconjunto que usan las politicas: mapas por sangria, listas de bloque
("- item"), listas de flujo ("[a, b]"), escalares, booleanos, enteros y comentarios.
Cualquier otra construccion lanza ValueError para no interpretarla mal.
"""
from __future__ import annotations

import re

_NULOS = ("null", "\x7e", "")
_NO_SOPORTADOS = "|>&*!{%@`"


def _quitar_comentario(linea: str) -> str:
    comillas = None
    for indice, caracter in enumerate(linea):
        if comillas:
            if caracter == comillas:
                comillas = None
        elif caracter in "\"'":
            comillas = caracter
        elif caracter == "#" and (indice == 0 or linea[indice - 1] in " \t"):
            return linea[:indice]
    return linea


def _escalar(texto: str):
    t = texto.strip()
    if not t:
        return None
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        return t[1:-1]
    if t[0] in _NO_SOPORTADOS:
        raise ValueError(f"construcción YAML no soportada: {t[0]}")
    minusculas = t.lower()
    if minusculas in ("true", "yes"):
        return True
    if minusculas in ("false", "no"):
        return False
    if minusculas in _NULOS:
        return None
    if re.fullmatch(r"-?\d+", t):
        return int(t)
    return t


def _valor(texto: str):
    t = texto.strip()
    if t.startswith("[") and t.endswith("]"):
        interior = t[1:-1]
        return [_escalar(parte) for parte in interior.split(",") if parte.strip()]
    return _escalar(t)


def _bloque(lineas, pos, sangria):
    if lineas[pos][1].startswith("- "):
        salida = []
        while pos < len(lineas) and lineas[pos][0] == sangria and lineas[pos][1].startswith("- "):
            salida.append(_escalar(lineas[pos][1][2:]))
            pos += 1
        return salida, pos
    salida = {}
    while pos < len(lineas) and lineas[pos][0] == sangria:
        contenido = lineas[pos][1]
        if ":" not in contenido:
            raise ValueError(f"linea sin dos puntos en la linea {lineas[pos][2]}")
        clave, _, resto = contenido.partition(":")
        clave = clave.strip()
        resto = resto.strip()
        pos += 1
        if resto:
            salida[clave] = _valor(resto)
        elif pos < len(lineas) and lineas[pos][0] > sangria:
            hijo, pos = _bloque(lineas, pos, lineas[pos][0])
            salida[clave] = hijo
        else:
            salida[clave] = None
    if pos < len(lineas) and lineas[pos][0] > sangria:
        raise ValueError(f"sangría inesperada en la linea {lineas[pos][2]}")
    return salida, pos


def cargar(texto: str) -> dict:
    lineas = []
    for numero, crudo in enumerate(texto.splitlines(), 1):
        sangria_cruda = crudo[: len(crudo) - len(crudo.lstrip())]
        if "\t" in sangria_cruda:
            raise ValueError(f"tabulacion en la linea {numero}; use espacios")
        sin_comentario = _quitar_comentario(crudo).rstrip()
        if not sin_comentario.strip():
            continue
        sangria = len(sin_comentario) - len(sin_comentario.lstrip(" "))
        lineas.append((sangria, sin_comentario.strip(), numero))
    if not lineas:
        return {}
    valor, pos = _bloque(lineas, 0, lineas[0][0])
    if pos != len(lineas):
        raise ValueError(f"contenido sin procesar desde la linea {lineas[pos][2]}")
    return valor if isinstance(valor, dict) else {}


def cargar_archivo(ruta: str) -> dict:
    with open(ruta, encoding="utf-8") as archivo:
        return cargar(archivo.read())


def permitir_autoaprobacion(pol: dict) -> bool:
    return bool(pol.get("permitir_autoaprobacion", False))


def usuarios_rol(pol: dict, rol: str, producto: str | None = None):
    """Lista de usuarios del rol. None si el rol no existe. Para responsable_producto exige producto."""
    roles = pol.get("roles") or {}
    if rol not in roles:
        return None
    valor = roles[rol]
    if isinstance(valor, dict):
        if producto is None:
            return None
        return list(valor.get(producto) or [])
    return list(valor or [])


def roles_del_nivel(pol: dict, nivel: str):
    niveles = pol.get("niveles") or {}
    valor = niveles.get(nivel)
    return None if valor is None else list(valor)


def usuarios_promocion(pol: dict) -> list:
    """promocion_pre lista roles (cuyos usuarios pueden promover) o usuarios sueltos."""
    roles = pol.get("roles") or {}
    usuarios: set = set()
    for entrada in pol.get("promocion_pre") or []:
        valor = roles.get(entrada)
        if isinstance(valor, dict):
            for lista in valor.values():
                usuarios.update(lista or [])
        elif isinstance(valor, list):
            usuarios.update(valor)
        elif entrada is not None:
            usuarios.add(str(entrada))
    return sorted(usuarios)
