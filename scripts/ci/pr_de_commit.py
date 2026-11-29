"""Resuelve el PR mergeado de un commit (o de un numero de PR) para el despliegue y la promocion.

Uso: pr_de_commit.py resolver (--sha S | --pr N) [--rama main] [--permitir-sin-pr]
Escribe en GITHUB_OUTPUT: pr, head_sha, merge_sha, autor. Con --permitir-sin-pr, un commit sin PR mergeado
no es un error: las salidas quedan vacias, se deja un aviso y el workflow omite el despliegue.
"""
from __future__ import annotations

import argparse
import sys

import _github


class SinPrMergeado(RuntimeError):
    """No hay un PR mergeado a la rama indicada para la entrada dada."""


def _resumen(pr: dict) -> dict:
    return {
        "pr": int(pr["number"]),
        "head_sha": pr["head"]["sha"],
        "merge_sha": pr.get("merge_commit_sha") or "",
        "autor": (pr.get("user") or {}).get("login", ""),
        "rama": (pr.get("base") or {}).get("ref", ""),
    }


def _mergeado(pr: dict, rama: str) -> bool:
    return bool(pr.get("merged_at")) and (pr.get("base") or {}).get("ref") == rama


def pr_para_commit(cliente, sha: str, rama: str = "main") -> dict:
    """El primer PR mergeado a la rama cuyo commit de merge es el sha dado."""
    for pr in cliente.json("GET", f"/commits/{sha}/pulls") or []:
        if _mergeado(pr, rama):
            return _resumen(pr)
    raise SinPrMergeado(f"El commit {sha[:7]} no corresponde a un PR mergeado a {rama}.")


def pr_por_numero(cliente, numero: int, rama: str = "main") -> dict:
    pr = cliente.json("GET", f"/pulls/{numero}")
    if not _mergeado(pr, rama):
        raise SinPrMergeado(f"El PR {numero} no esta mergeado a {rama}.")
    return _resumen(pr)


def _principal(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Resuelve el PR de un commit o numero de PR.")
    sub = parser.add_subparsers(dest="comando", required=True)
    re_ = sub.add_parser("resolver")
    grupo = re_.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--sha")
    grupo.add_argument("--pr", type=int)
    re_.add_argument("--rama", default="main")
    re_.add_argument("--permitir-sin-pr", action="store_true",
                     help="Solo con --sha: sin PR mergeado, salidas vacias y codigo 0")
    args = parser.parse_args(argv)

    cliente = _github.ClienteGitHub.desde_entorno()
    try:
        resumen = pr_por_numero(cliente, args.pr, args.rama) if args.pr else pr_para_commit(cliente, args.sha, args.rama)
    except SinPrMergeado as error:
        if args.permitir_sin_pr and args.sha:
            sys.stdout.write(f"::notice::{error} No hay nada que desplegar.\n")
            for clave in ("pr", "head_sha", "merge_sha", "autor"):
                _github.escribir_salida(clave, "")
            return 0
        sys.stderr.write(f"{error}\n")
        return 1
    for clave in ("pr", "head_sha", "merge_sha", "autor"):
        _github.escribir_salida(clave, resumen[clave])
    return 0


if __name__ == "__main__":
    sys.exit(_principal())
