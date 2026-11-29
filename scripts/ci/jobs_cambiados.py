"""Contratos cambiados, claves de trabajos generados y ids de ejecucion.

Uso:
  jobs_cambiados.py contratos --merge SHA          (escribe contratos=a,b en GITHUB_OUTPUT)
  jobs_cambiados.py claves --raiz R --contratos a,b --salida F
Convencion: contratos/<contrato_id>.odcs.yaml; trabajos generados resources/generados/<contrato_id>__<tabla>.job.yml.
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import subprocess
import sys

import _github

SUFIJO = ".odcs.yaml"
_CLAVE_JOB = re.compile(r"^    ([A-Za-z0-9_]+__[A-Za-z0-9_]+):\s*$")


def contratos_desde_rutas(rutas) -> list:
    ids = set()
    for ruta in rutas:
        ruta = ruta.strip().replace("\\", "/")
        if ruta.startswith("contratos/") and ruta.endswith(SUFIJO):
            base = os.path.basename(ruta)
            ids.add(base[: -len(SUFIJO)])
    return sorted(ids)


def claves_de_jobs(texto: str) -> list:
    """Claves de job de un archivo generado (bloque resources.jobs, sangria de 4 espacios)."""
    return [m.group(1) for linea in texto.splitlines() if (m := _CLAVE_JOB.match(linea))]


def claves_para(raiz: str, contratos) -> list:
    """Claves de los jobs generados de cada contrato: un archivo <contrato>__<tabla>.job.yml por job."""
    carpeta = os.path.join(raiz, "resources", "generados")
    claves = []
    for contrato in contratos:
        for ruta in sorted(glob.glob(os.path.join(carpeta, glob.escape(contrato) + "__*.job.yml"))):
            with open(ruta, encoding="utf-8") as archivo:
                claves.extend(claves_de_jobs(archivo.read()))
    return sorted(set(claves))


def contratos_del_merge(sha: str) -> list:
    salida = subprocess.run(
        ["git", "diff", "--name-only", f"{sha}^", sha, "--", "contratos"],
        capture_output=True, text=True, check=True,
    ).stdout
    return contratos_desde_rutas(salida.splitlines())


def _principal(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Contratos y trabajos afectados por un despliegue.")
    sub = parser.add_subparsers(dest="comando", required=True)
    co = sub.add_parser("contratos")
    co.add_argument("--merge", required=True)
    cl = sub.add_parser("claves")
    cl.add_argument("--raiz", default=".")
    cl.add_argument("--contratos", default="")
    cl.add_argument("--salida", required=True)
    args = parser.parse_args(argv)

    if args.comando == "contratos":
        ids = contratos_del_merge(args.merge)
        _github.escribir_salida("contratos", ",".join(ids))
        return 0
    contratos = [c for c in args.contratos.split(",") if c]
    claves = claves_para(args.raiz, contratos)
    with open(args.salida, "w", encoding="utf-8") as archivo:
        archivo.write("".join(clave + "\n" for clave in claves))
    sys.stdout.write(f"trabajos a ejecutar: {len(claves)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(_principal())
