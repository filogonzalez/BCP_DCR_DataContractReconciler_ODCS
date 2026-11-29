"""Ejecuta los trabajos de contratos cambiados en un target y registra los ids de ejecucion.

Uso: correr_jobs.py --jobs F --target dev --salida-json R --salida-md M
Sale con 1 si algun trabajo falla. Escribe en GITHUB_OUTPUT: run_ids (separados por espacio), falla.
La salida de la CLI se lee solo para el id de ejecucion; nunca se imprime (puede traer enlaces).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

import _github


def extraer_run_id(texto: str):
    try:
        datos = json.loads(texto)
    except (TypeError, ValueError):
        return None

    def buscar(nodo):
        if isinstance(nodo, dict):
            valor = nodo.get("run_id")
            if isinstance(valor, int):
                return valor
            for hijo in nodo.values():
                hallado = buscar(hijo)
                if hallado is not None:
                    return hallado
        elif isinstance(nodo, list):
            for hijo in nodo:
                hallado = buscar(hijo)
                if hallado is not None:
                    return hallado
        return None

    return buscar(datos)


def ejecutar_real(clave: str, destino: str):
    proceso = subprocess.run(
        ["databricks", "bundle", "run", clave, "-t", destino, "-o", "json"],
        capture_output=True, text=True, check=False,
    )
    return proceso.returncode, proceso.stdout


def correr(claves, destino: str, ejecutor=ejecutar_real) -> list:
    resultados = []
    for clave in claves:
        codigo, salida = ejecutor(clave, destino)
        resultado = "correcto" if codigo == 0 else "falla"
        resultados.append({
            "job": clave,
            "codigo": codigo,
            "run_id": extraer_run_id(salida),
            "resultado": resultado,
        })
        sys.stdout.write(f"trabajo {clave}: {resultado}\n")
    return resultados


def resumen_md(resultados: list, destino: str, sha7: str, pr: str) -> str:
    fallidos = [r for r in resultados if r["resultado"] != "correcto"]
    if not resultados:
        estado = "correcto. No hubo trabajos de contratos cambiados que ejecutar."
    elif fallidos:
        estado = f"con fallas en {len(fallidos)} de {len(resultados)} trabajos."
    else:
        estado = f"correcto. Trabajos ejecutados: {len(resultados)}."
    lineas = [
        f"### Despliegue en {destino}",
        f"**Resultado:** {estado}",
        f"Commit del PR: {sha7}" + (f". PR {pr}." if pr else "."),
    ]
    for r in resultados:
        id_txt = f" (ejecución {r['run_id']})" if r["run_id"] is not None else ""
        lineas.append(f"- {r['job']}: {r['resultado']}{id_txt}")
    return "\n".join(lineas) + "\n"


def _principal(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Ejecuta trabajos de contratos en un target.")
    parser.add_argument("--jobs", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--salida-json", required=True)
    parser.add_argument("--salida-md", required=True)
    parser.add_argument("--sha7", default="")
    parser.add_argument("--pr", default="")
    args = parser.parse_args(argv)
    with open(args.jobs, encoding="utf-8") as archivo:
        claves = [linea.strip() for linea in archivo if linea.strip()]
    resultados = correr(claves, args.target)
    with open(args.salida_json, "w", encoding="utf-8") as archivo:
        json.dump(resultados, archivo, indent=2, sort_keys=True)
    with open(args.salida_md, "w", encoding="utf-8") as archivo:
        archivo.write(resumen_md(resultados, args.target, args.sha7, args.pr))
    ids = [str(r["run_id"]) for r in resultados if r["run_id"] is not None]
    fallo = any(r["resultado"] != "correcto" for r in resultados)
    _github.escribir_salida("run_ids", " ".join(ids))
    _github.escribir_salida("falla", "true" if fallo else "false")
    return 1 if fallo else 0


if __name__ == "__main__":
    sys.exit(_principal())
