"""Estado de commit aprobacion-nivel y guardia de despliegue.

Uso:
  estado.py publicar --sha S --estado exito|pendiente|fallo|error --descripcion D
  estado.py guardia --sha S
"""
from __future__ import annotations

import argparse
import sys

import _github

CONTEXTO = "aprobacion-nivel"
ESTADOS = {"exito": "success", "pendiente": "pending", "fallo": "failure", "error": "error"}
LIMITE_DESCRIPCION = 140


class GuardiaRechazada(RuntimeError):
    """El commit no tiene aprobacion-nivel en success. El despliegue se detiene."""


def recortar(texto: str, limite: int = LIMITE_DESCRIPCION) -> str:
    compacto = " ".join(str(texto).split())
    if len(compacto) <= limite:
        return compacto
    return compacto[: limite - 1].rstrip() + "."


def publicar(cliente, sha: str, estado: str, descripcion: str, contexto: str = CONTEXTO) -> dict:
    if estado not in ESTADOS:
        raise ValueError(f"estado desconocido: {estado}")
    cuerpo = {
        "state": ESTADOS[estado],
        "context": contexto,
        "description": recortar(descripcion),
    }
    cliente.json("POST", f"/statuses/{sha}", cuerpo)
    return cuerpo


def ultimo_estado(cliente, sha: str, contexto: str = CONTEXTO) -> dict | None:
    """La API devuelve los estados del mas reciente al mas antiguo; gana el primero del contexto."""
    for item in cliente.paginar(f"/commits/{sha}/statuses"):
        if item.get("context") == contexto:
            return item
    return None


def exigir_aprobacion(cliente, sha: str) -> bool:
    ultimo = ultimo_estado(cliente, sha)
    if ultimo is None:
        raise GuardiaRechazada(f"El commit {sha[:7]} no tiene estado {CONTEXTO}.")
    if ultimo.get("state") != "success":
        raise GuardiaRechazada(
            f"El estado {CONTEXTO} del commit {sha[:7]} es {ultimo.get('state')}, no success."
        )
    return True


def _principal(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Estado aprobacion-nivel del control de contratos.")
    sub = parser.add_subparsers(dest="comando", required=True)
    pu = sub.add_parser("publicar")
    pu.add_argument("--sha", required=True)
    pu.add_argument("--estado", required=True, choices=sorted(ESTADOS))
    pu.add_argument("--descripcion", required=True)
    gu = sub.add_parser("guardia")
    gu.add_argument("--sha", required=True)
    args = parser.parse_args(argv)

    cliente = _github.ClienteGitHub.desde_entorno()
    if args.comando == "publicar":
        publicar(cliente, args.sha, args.estado, args.descripcion)
        sys.stdout.write(f"estado {CONTEXTO} publicado: {ESTADOS[args.estado]}\n")
        return 0
    try:
        exigir_aprobacion(cliente, args.sha)
    except GuardiaRechazada as error:
        sys.stderr.write(f"Despliegue rechazado: {error}\n")
        return 1
    sys.stdout.write(f"Guardia superada: {CONTEXTO} es success en {args.sha[:7]}.\n")
    return 0


if __name__ == "__main__":
    sys.exit(_principal())
