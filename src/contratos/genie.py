"""Espacio de Genie: convierte genie/espacio.yaml en el recurso genie_spaces del bundle (INTERFAZ 8).

El catalogo y el esquema quedan como ${var.catalogo} y ${var.esquema_gobierno}; el bundle los resuelve en
cada target, asi que el archivo generado no lleva el nombre del catalogo fisico. Los ids son el md5 del
contenido: el mismo espacio.yaml produce siempre el mismo archivo.
"""

from __future__ import annotations

import hashlib
import pathlib
import re

import yaml

ESPEC = pathlib.Path("genie") / "espacio.yaml"
ARCHIVO = "genie_contratos.yml"
CLAVE = "contratos_preguntas"
PREFIJO = "${var.catalogo}.${var.esquema_gobierno}."
MARCADORES = (("{catalogo}", "${var.catalogo}"), ("{esquema_gobierno}", "${var.esquema_gobierno}"))
RELACIONES = frozenset({"ONE_TO_MANY", "MANY_TO_ONE", "ONE_TO_ONE", "MANY_TO_MANY"})
ENCABEZADO = "# Generado desde genie/espacio.yaml por contratos generar. No editar.\n"

_NOMBRE = re.compile(r"^[a-z][a-z0-9_]*$")
_REFERENCIA = re.compile(r"\{catalogo\}\.\{esquema_gobierno\}\.([A-Za-z0-9_]+)")
_VISTA_SUELTA = re.compile(r"\b(?:FROM|JOIN)\s+(v_[A-Za-z0-9_]+)\b", re.IGNORECASE)


class ErrorGenie(ValueError):
    """La especificacion del espacio de Genie no es valida."""


def _id(*partes) -> str:
    return hashlib.md5("\x1f".join(str(p) for p in partes).encode("utf-8")).hexdigest()


def _resolver(texto: str) -> str:
    for marcador, variable in MARCADORES:
        texto = texto.replace(marcador, variable)
    return texto


def _lineas(texto) -> list:
    """Texto de varias lineas a la lista de lineas que guarda Genie (cada una con su salto, salvo la ultima)."""
    lineas = str(texto).strip("\n").split("\n")
    return [linea + "\n" for linea in lineas[:-1]] + [lineas[-1]]


def _texto(valor) -> str:
    return " ".join(str(valor or "").split())


def _nombre(valor, donde: str) -> str:
    nombre = str(valor or "")
    if not _NOMBRE.match(nombre):
        raise ErrorGenie("Nombre no valido en " + donde + ": " + repr(nombre))
    return nombre


def cargar(raiz) -> dict:
    ruta = pathlib.Path(raiz) / ESPEC
    try:
        datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ErrorGenie("No se pudo leer " + str(ESPEC) + ": " + exc.__class__.__name__) from exc
    if not isinstance(datos, dict):
        raise ErrorGenie(str(ESPEC) + " debe ser un mapa YAML")
    return datos


def _columna(columna: dict, vista: str) -> dict:
    config = {"column_name": _nombre(columna.get("nombre"), vista)}
    if columna.get("descripcion"):
        config["description"] = [_texto(columna["descripcion"])]
    if columna.get("sinonimos"):
        config["synonyms"] = [_texto(s) for s in columna["sinonimos"]]
    if columna.get("coincidencia"):
        config["enable_format_assistance"] = True
        config["enable_entity_matching"] = True
    if columna.get("ocultar"):
        config["exclude"] = True
    return config


def _tablas(espec: dict) -> tuple[list, list]:
    tablas, vistas = [], []
    for tabla in espec.get("tablas") or []:
        vista = _nombre(tabla.get("nombre"), "tablas")
        if vista in vistas:
            raise ErrorGenie("Vista repetida en tablas: " + vista)
        vistas.append(vista)
        entrada = {"identifier": PREFIJO + vista}
        if tabla.get("descripcion"):
            entrada["description"] = [_texto(tabla["descripcion"])]
        columnas = [_columna(c, vista) for c in tabla.get("columnas") or []]
        nombres = [c["column_name"] for c in columnas]
        if len(set(nombres)) != len(nombres):
            raise ErrorGenie("Columna repetida en " + vista)
        if columnas:
            entrada["column_configs"] = sorted(columnas, key=lambda c: c["column_name"])
        tablas.append(entrada)
    if not tablas:
        raise ErrorGenie("El espacio necesita al menos una vista en tablas")
    if len(tablas) > 30:
        raise ErrorGenie("Genie admite hasta 30 tablas por espacio")
    return sorted(tablas, key=lambda t: t["identifier"]), vistas


def _ejemplos(espec: dict, vistas: list) -> list:
    ejemplos = []
    for ejemplo in espec.get("sql_ejemplo") or []:
        pregunta = _texto(ejemplo.get("pregunta"))
        sql = str(ejemplo.get("sql") or "").strip()
        if not pregunta or not sql:
            raise ErrorGenie("Cada sql_ejemplo necesita pregunta y sql")
        sueltas = sorted(set(_VISTA_SUELTA.findall(sql)))
        if sueltas:
            raise ErrorGenie("Use {catalogo}.{esquema_gobierno}.<vista> en el sql de ejemplo: " + ", ".join(sueltas))
        usadas = set(_REFERENCIA.findall(sql))
        desconocidas = sorted(usadas - set(vistas))
        if not usadas or desconocidas:
            raise ErrorGenie("El sql de ejemplo usa vistas fuera del espacio: " + ", ".join(desconocidas or ["ninguna"]))
        ejemplos.append({"id": _id("sql", pregunta, sql), "question": [pregunta], "sql": _lineas(_resolver(sql))})
    return ejemplos


def _uniones(espec: dict, vistas: list) -> list:
    uniones = []
    for union in espec.get("uniones") or []:
        izquierda = _nombre(union.get("izquierda"), "uniones")
        derecha = _nombre(union.get("derecha"), "uniones")
        columna = _nombre(union.get("columna"), "uniones")
        relacion = str(union.get("relacion") or "")
        if izquierda not in vistas or derecha not in vistas:
            raise ErrorGenie("La union usa una vista fuera del espacio: " + izquierda + " o " + derecha)
        if relacion not in RELACIONES:
            raise ErrorGenie("Relacion no valida en uniones: " + relacion)
        uniones.append({
            "id": _id("union", izquierda, derecha, columna),
            "left": {"identifier": PREFIJO + izquierda, "alias": izquierda},
            "right": {"identifier": PREFIJO + derecha, "alias": derecha},
            "sql": ["`" + izquierda + "`.`" + columna + "` = `" + derecha + "`.`" + columna + "`",
                    "--rt=FROM_RELATIONSHIP_TYPE_" + relacion + "--"],
        })
    return uniones


def _unicos(elementos: list, que: str) -> None:
    ids = [e["id"] for e in elementos]
    if len(set(ids)) != len(ids):
        raise ErrorGenie("Hay " + que + " repetidas")


def espacio(espec: dict) -> dict:
    """serialized_space (version 2) a partir de la especificacion."""
    origen = espec.get("origen") or {}
    if origen.get("catalogo") != "{catalogo}" or origen.get("esquema") != "{esquema_gobierno}":
        raise ErrorGenie("origen debe usar los marcadores {catalogo} y {esquema_gobierno}")
    tablas, vistas = _tablas(espec)
    preguntas = [{"id": _id("pregunta", _texto(p)), "question": [_texto(p)]}
                 for p in espec.get("preguntas_ejemplo") or []]
    _unicos(preguntas, "preguntas de ejemplo")
    instrucciones = {}
    ejemplos = _ejemplos(espec, vistas)
    uniones = _uniones(espec, vistas)
    texto = str(espec.get("instrucciones") or "").strip()
    textos = [{"id": _id("instrucciones", texto), "content": _lineas(texto)}] if texto else []
    _unicos(ejemplos + uniones + textos, "instrucciones o ejemplos")
    if ejemplos:
        instrucciones["example_question_sqls"] = sorted(ejemplos, key=lambda e: e["id"])
    if uniones:
        instrucciones["join_specs"] = sorted(uniones, key=lambda u: u["id"])
    if textos:
        instrucciones["text_instructions"] = textos
    resultado = {"version": 2, "data_sources": {"tables": tablas}}
    if preguntas:
        resultado["config"] = {"sample_questions": sorted(preguntas, key=lambda p: p["id"])}
    if instrucciones:
        resultado["instructions"] = instrucciones
    return resultado


def documento(espec: dict) -> dict:
    titulo = _texto(espec.get("title"))
    if not titulo:
        raise ErrorGenie("El espacio necesita title")
    recurso = {
        "title": titulo,
        "description": _texto(espec.get("description")),
        "warehouse_id": "${var.warehouse_id}",
        "parent_path": "${var.carpeta_raiz}/tableros",
        "serialized_space": espacio(espec),
    }
    return {"resources": {"genie_spaces": {CLAVE: recurso}}}


def texto_yaml(espec: dict) -> str:
    return ENCABEZADO + yaml.safe_dump(documento(espec), sort_keys=True, allow_unicode=True,
                                       default_flow_style=False, width=120)


def generar(raiz, salida) -> pathlib.Path | None:
    """Escribe resources/generados/genie_contratos.yml si existe genie/espacio.yaml. Devuelve la ruta."""
    if not (pathlib.Path(raiz) / ESPEC).is_file():
        return None
    carpeta = pathlib.Path(salida)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / ARCHIVO
    ruta.write_text(texto_yaml(cargar(raiz)), encoding="utf-8")
    return ruta
