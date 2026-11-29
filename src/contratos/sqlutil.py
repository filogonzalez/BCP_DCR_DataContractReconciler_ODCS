"""Helpers para SQL seguro: identificadores validados, literales escapados y tipos permitidos."""

import re

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
_GRUPO = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_\-]{0,254}$")
_TIPO = re.compile(
    r"^(STRING|DATE|TIMESTAMP|BIGINT|INT|INTEGER|SMALLINT|TINYINT|DOUBLE|FLOAT|BOOLEAN|"
    r"DECIMAL\(\s*\d{1,2}\s*,\s*\d{1,2}\s*\)|DECIMAL)$"
)


class ErrorSQL(ValueError):
    """Un identificador, literal o tipo no es aceptable para SQL."""


def ident(nombre):
    """Valida un identificador simple (catalogo, esquema, tabla o columna)."""
    if not isinstance(nombre, str) or not _IDENT.match(nombre):
        raise ErrorSQL("Identificador no valido: " + repr(nombre))
    return nombre


def tabla(nombre_completo):
    """Valida un nombre de tabla de 1 a 3 partes separadas por punto."""
    partes = str(nombre_completo).split(".")
    if not 1 <= len(partes) <= 3:
        raise ErrorSQL("Nombre de tabla no valido: " + repr(nombre_completo))
    return ".".join(ident(p) for p in partes)


def grupo(nombre):
    """Nombre de grupo de cuenta, citado con acento invertido."""
    if not isinstance(nombre, str) or not _GRUPO.match(nombre):
        raise ErrorSQL("Nombre de grupo no valido: " + repr(nombre))
    return "`" + nombre + "`"


def literal(valor):
    """Literal SQL de cadena (o numero, booleano, NULL) con escape de comillas y barras."""
    if valor is None:
        return "NULL"
    if isinstance(valor, bool):
        return "TRUE" if valor else "FALSE"
    if isinstance(valor, (int, float)):
        return str(valor)
    texto = str(valor)
    if "\x00" in texto:
        raise ErrorSQL("Literal con caracter nulo")
    return "'" + texto.replace("\\", "\\\\").replace("'", "''") + "'"


def tipo_columna(texto):
    """Devuelve el tipo SQL normalizado si esta en la lista permitida; si no, falla."""
    limpio = " ".join(str(texto or "").split()).upper()
    if not _TIPO.match(limpio):
        raise ErrorSQL("Tipo de columna no permitido: " + repr(texto))
    return limpio.replace(" ,", ",").replace(", ", ",")
