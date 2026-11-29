"""Ejecucion de archivos SQL: sustitucion de marcadores, division por sentencias y helper de insercion."""

import pathlib
import re

from contratos import sqlutil

MARCADORES = ("catalogo", "catalogo_gob", "esquema_gobierno", "esquema_collibra", "ambiente")


class ErrorSQLArchivo(ValueError):
    """El archivo SQL tiene un marcador desconocido o no puede dividirse."""


class Expr:
    """Expresion SQL constante de codigo (por ejemplo current_timestamp()). Nunca lleva datos del usuario."""

    def __init__(self, texto):
        self.texto = texto


def _valor(marcador, valor):
    """Valor validado de un marcador: identificador, esquema de dos partes (catalogo.esquema) o el ambiente."""
    if marcador == "ambiente":
        return str(valor)
    if marcador in MARCADORES:
        return sqlutil.ident(valor)
    partes = str(valor).split(".")
    if len(partes) != 2:
        raise ErrorSQLArchivo("El marcador " + marcador + " debe valer catalogo.esquema")
    return sqlutil.ident(partes[0]) + "." + sqlutil.ident(partes[1])


def sustituir(texto, valores):
    """Reemplaza {catalogo}, {core}, ... por sus valores validados (contexto.marcadores())."""
    faltan = [m for m in MARCADORES if m not in valores]
    if faltan:
        raise ErrorSQLArchivo("Faltan valores para los marcadores: " + ", ".join(faltan))
    nombres = sorted(valores, key=len, reverse=True)
    patron = re.compile(r"\{(" + "|".join(re.escape(n) for n in nombres) + r")\}")
    resultado = patron.sub(lambda m: _valor(m.group(1), valores[m.group(1)]), texto)
    _verificar_llaves(resultado)
    return resultado


def _verificar_llaves(texto):
    """Rechaza llaves sueltas fuera de literales (marcadores no reconocidos)."""
    comilla = None
    i = 0
    while i < len(texto):
        c = texto[i]
        if comilla:
            if c == "\\" and comilla == "'":
                i += 2
                continue
            if c == comilla:
                comilla = None
        elif c in "'\"`":
            comilla = c
        elif c in "{}":
            raise ErrorSQLArchivo("Marcador desconocido cerca de: " + texto[max(0, i - 20):i + 20])
        i += 1


def dividir(texto):
    """Divide por ';' fuera de literales e identificadores citados. Quita comentarios '--'."""
    sentencias = []
    actual = []
    comilla = None
    i = 0
    while i < len(texto):
        c = texto[i]
        if comilla:
            actual.append(c)
            if c == "\\" and comilla == "'" and i + 1 < len(texto):
                actual.append(texto[i + 1])
                i += 2
                continue
            if c == comilla:
                if i + 1 < len(texto) and texto[i + 1] == comilla:
                    actual.append(texto[i + 1])
                    i += 2
                    continue
                comilla = None
            i += 1
            continue
        if c in "'\"`":
            comilla = c
            actual.append(c)
            i += 1
            continue
        if c == "-" and texto[i + 1:i + 2] == "-":
            fin = texto.find("\n", i)
            i = len(texto) if fin == -1 else fin
            continue
        if c == ";":
            sentencias.append("".join(actual))
            actual = []
            i += 1
            continue
        actual.append(c)
        i += 1
    sentencias.append("".join(actual))
    if comilla:
        raise ErrorSQLArchivo("Literal o identificador sin cerrar")
    return [s.strip() for s in sentencias if s.strip()]


def _ruta_absoluta(contexto, ruta):
    """Las rutas de SQL son relativas a la raiz del repositorio del contexto."""
    candidata = pathlib.Path(ruta)
    return candidata if candidata.is_absolute() else pathlib.Path(contexto.raiz) / candidata


def sentencias_de_archivo(contexto, ruta):
    """Lee un archivo SQL (ruta relativa a contexto.raiz), sustituye marcadores y devuelve sus sentencias."""
    texto = _ruta_absoluta(contexto, ruta).read_text(encoding="utf-8")
    return dividir(sustituir(texto, contexto.marcadores()))


def ejecutar_archivo(contexto, ejecutor, ruta):
    """Ejecuta en orden las sentencias de un archivo SQL. Devuelve cuantas se ejecutaron."""
    sentencias = sentencias_de_archivo(contexto, ruta)
    for sentencia in sentencias:
        ejecutor.ejecutar(sentencia)
    return len(sentencias)


def sentencia_insertar(tabla, fila, expresiones=None):
    """Arma INSERT con parametros nombrados. Devuelve (sql, parametros).

    expresiones: columna -> plantilla con {p}, que se reemplaza por el marcador del valor
    (por ejemplo "CAST({p} AS INT)"). Las plantillas son constantes del codigo, no datos.
    """
    expresiones = expresiones or {}
    params = {"tabla": sqlutil.tabla(tabla)}
    columnas = []
    valores = []
    for i, (columna, valor) in enumerate(fila.items()):
        columnas.append(sqlutil.ident(columna))
        if isinstance(valor, Expr):
            valores.append(valor.texto)
            continue
        marcador = "p" + str(i)
        params[marcador] = valor
        plantilla = expresiones.get(columna, "{p}")
        valores.append(plantilla.replace("{p}", ":" + marcador))
    sql = ("INSERT INTO IDENTIFIER(:tabla) (" + ", ".join(columnas) + ") VALUES ("
           + ", ".join(valores) + ")")
    return sql, params


def insertar(ejecutor, tabla, fila, expresiones=None):
    sql, params = sentencia_insertar(tabla, fila, expresiones)
    return ejecutor.ejecutar(sql, params)
