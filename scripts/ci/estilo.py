"""Linter de estilo para archivos de texto del repositorio (solo biblioteca estandar).

Reglas (todas fallan el job):
- guion largo y guion medio: no se permiten en ningun archivo de texto.
- tilde usada como signo de aproximacion en .md, .yaml, .yml, .sql, .py, .json y .txt.
- nombres no permitidos: se leen de la variable de entorno NOMBRES_PROHIBIDOS (separados por coma;
  en el CI viene de un secreto, nunca del repositorio). Se buscan sin acentos, sin distinguir
  mayusculas y como palabra completa. Un nombre con el sufijo :propio solo se marca con mayuscula
  inicial o todo en mayusculas, para no marcar palabras comunes del espanol. El mensaje no repite el nombre.
  Sin la variable, la revision de nombres se omite y se avisa por stderr.
Se omiten vendor/, .base/, .git/ y archivos binarios.

Uso:
  estilo.py ARCHIVO...
  estilo.py --cambiados BASE..HEAD        (archivos ACMR entre dos refs, via git)
Codigos de salida: 0 sin hallazgos, 1 con hallazgos, 2 error de uso o de lectura.
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import re
import subprocess
import sys
import unicodedata

GUION_LARGO = "\u2014"
GUION_MEDIO = "\u2013"
TILDE = "\x7e"
EXTENSIONES_CON_TILDE = frozenset({".md", ".yaml", ".yml", ".sql", ".py", ".json", ".txt"})
PREFIJOS_IGNORADOS = ("vendor/", ".base/", ".git/")
EXTENSIONES_BINARIAS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".pdf", ".xlsx", ".xls", ".zip", ".gz", ".tar",
    ".whl", ".parquet", ".ico", ".woff", ".woff2", ".so", ".pyc",
})
PATRON_TILDE = re.compile(r"(?<=\d)\x7e|(?<![\w\x7e])\x7e\s?(?=\d)")


@dataclasses.dataclass(frozen=True)
class Hallazgo:
    ruta: str
    linea: int
    regla: str
    mensaje: str


def _entradas() -> list:
    """Pares (nombre, solo_propio) desde NOMBRES_PROHIBIDOS."""
    crudo = os.environ.get("NOMBRES_PROHIBIDOS", "")
    pares = []
    for parte in crudo.split(","):
        parte = parte.strip()
        if not parte:
            continue
        nombre, _, marca = parte.partition(":")
        pares.append((nombre.strip().lower(), marca.strip().lower() == "propio"))
    return pares


def nombres_prohibidos() -> list:
    return [n for n, _ in _entradas()]


def _patrones_nombres() -> list:
    return [re.compile(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])")
            for n, propio in _entradas() if not propio]


def _patrones_propios() -> list:
    patrones = []
    for n, propio in _entradas():
        if propio:
            formas = "|".join(re.escape(f) for f in (n.capitalize(), n.upper()))
            patrones.append(re.compile(r"(?<![A-Za-z0-9])(?:" + formas + r")(?![A-Za-z0-9])"))
    return patrones


def quitar_acentos(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c)).lower()


def ignorada(ruta: str) -> bool:
    normal = ruta.replace("\\", "/")
    if normal.startswith(PREFIJOS_IGNORADOS):
        return True
    return os.path.splitext(normal)[1].lower() in EXTENSIONES_BINARIAS


def es_binario(datos: bytes) -> bool:
    return b"\x00" in datos[:8000]


def leer_texto(ruta: str) -> str | None:
    with open(ruta, "rb") as archivo:
        datos = archivo.read()
    if es_binario(datos):
        return None
    try:
        return datos.decode("utf-8")
    except UnicodeDecodeError:
        return None


def revisar_texto(ruta: str, texto: str) -> list:
    extension = os.path.splitext(ruta)[1].lower()
    patrones = _patrones_nombres()
    hallazgos = []
    for numero, linea in enumerate(texto.splitlines(), 1):
        if GUION_LARGO in linea:
            hallazgos.append(Hallazgo(ruta, numero, "guion_largo",
                                      "Reemplace el guion largo por coma, dos puntos o parentesis."))
        if GUION_MEDIO in linea:
            hallazgos.append(Hallazgo(ruta, numero, "guion_medio",
                                      "Reemplace el guion medio por guion simple o por la palabra a."))
        if extension in EXTENSIONES_CON_TILDE and PATRON_TILDE.search(linea):
            hallazgos.append(Hallazgo(ruta, numero, "tilde_aproximacion",
                                      "No use el signo tilde como aproximacion. Escriba aproximadamente."))
        limpia = quitar_acentos(linea)
        sin_acentos_con_mayusculas = "".join(
            c for c in unicodedata.normalize("NFKD", linea) if not unicodedata.combining(c))
        if any(p.search(limpia) for p in patrones) or any(
                p.search(sin_acentos_con_mayusculas) for p in _patrones_propios()):
            hallazgos.append(Hallazgo(ruta, numero, "nombre_no_permitido",
                                      "Nombre de un cliente no permitido en este repositorio."))
    return hallazgos


def revisar_archivos(rutas) -> tuple[list, int]:
    hallazgos, revisados = [], 0
    for ruta in rutas:
        if ignorada(ruta):
            continue
        texto = leer_texto(ruta)
        if texto is None:
            continue
        revisados += 1
        hallazgos.extend(revisar_texto(ruta, texto))
    return hallazgos, revisados


def cambiados(rango: str) -> list:
    salida = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=ACMR", rango],
        capture_output=True, text=True, check=True,
    ).stdout
    return [linea for linea in salida.splitlines() if linea.strip()]


def _principal(argv=None) -> int:
    if not os.environ.get("NOMBRES_PROHIBIDOS"):
        sys.stderr.write("Aviso: NOMBRES_PROHIBIDOS no definido; se omite la revision de nombres.\n")
    parser = argparse.ArgumentParser(description="Linter de estilo del repositorio.")
    parser.add_argument("--cambiados", help="Rango de git, por ejemplo origin/main...HEAD")
    parser.add_argument("archivos", nargs="*")
    args = parser.parse_args(argv)
    try:
        rutas = cambiados(args.cambiados) if args.cambiados else list(args.archivos)
        hallazgos, revisados = revisar_archivos(rutas)
    except (OSError, subprocess.CalledProcessError) as error:
        sys.stderr.write(f"Error al leer los archivos: {error.__class__.__name__}\n")
        return 2
    for hallazgo in hallazgos:
        sys.stdout.write(f"{hallazgo.ruta}:{hallazgo.linea}: {hallazgo.regla}: {hallazgo.mensaje}\n")
    sys.stdout.write(f"archivos revisados: {revisados}; hallazgos: {len(hallazgos)}\n")
    return 1 if hallazgos else 0


if __name__ == "__main__":
    sys.exit(_principal())
