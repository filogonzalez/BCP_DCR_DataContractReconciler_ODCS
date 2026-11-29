"""Etiquetas de nivel en el PR: nivel-1, nivel-2, nivel-3 o bloqueado (solo una a la vez).

Uso: etiquetas.py fijar --pr N --nivel NIVEL_1|NIVEL_2|NIVEL_3|BLOQUEADO
"""
from __future__ import annotations

import argparse
import sys
import urllib.parse

import _github

ETIQUETAS = {
    "NIVEL_1": "nivel-1",
    "NIVEL_2": "nivel-2",
    "NIVEL_3": "nivel-3",
    "BLOQUEADO": "bloqueado",
}
TODAS = frozenset(ETIQUETAS.values())


def etiqueta_de_nivel(nivel: str) -> str:
    if nivel not in ETIQUETAS:
        raise ValueError(f"nivel desconocido: {nivel}")
    return ETIQUETAS[nivel]


def nivel_desde_etiquetas(actuales) -> str | None:
    for nivel, etiqueta in ETIQUETAS.items():
        if etiqueta in actuales:
            return nivel
    return None


def cambios(actuales, objetivo: str) -> tuple[list, list]:
    """Devuelve (agregar, quitar). Solo toca las etiquetas de nivel, nunca las ajenas."""
    presentes = set(actuales)
    agregar = [objetivo] if objetivo not in presentes else []
    quitar = sorted(e for e in presentes if e in TODAS and e != objetivo)
    return agregar, quitar


def fijar(cliente, numero: int, nivel: str) -> tuple[list, list]:
    objetivo = etiqueta_de_nivel(nivel)
    actuales = [item["name"] for item in cliente.paginar(f"/issues/{numero}/labels")]
    agregar, quitar = cambios(actuales, objetivo)
    for etiqueta in quitar:
        cliente.pedir("DELETE", f"/issues/{numero}/labels/{urllib.parse.quote(etiqueta, safe='')}")
    if agregar:
        cliente.json("POST", f"/issues/{numero}/labels", {"labels": agregar})
    return agregar, quitar


def _principal(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Etiquetas de nivel del PR.")
    sub = parser.add_subparsers(dest="comando", required=True)
    fi = sub.add_parser("fijar")
    fi.add_argument("--pr", type=int, required=True)
    fi.add_argument("--nivel", required=True, choices=sorted(ETIQUETAS))
    args = parser.parse_args(argv)
    cliente = _github.ClienteGitHub.desde_entorno()
    agregar, quitar = fijar(cliente, args.pr, args.nivel)
    sys.stdout.write(f"etiquetas: agregar={agregar} quitar={quitar}\n")
    return 0


if __name__ == "__main__":
    sys.exit(_principal())
