"""Resume el plan de `databricks bundle plan -o json` en espanol.

Formato esperado: {"plan_version": 2, "plan": {"resources.jobs.x": {"action": "create|update|delete|recreate|skip"}}}
Uso: plan_resumen.py --plan plan.json --ambiente dev [--salida-md F]
"""
from __future__ import annotations

import argparse
import json
import sys

ACCIONES = ("create", "update", "delete", "recreate", "skip")
ETIQUETAS = {
    "create": "crear",
    "update": "actualizar",
    "delete": "borrar",
    "recreate": "recrear",
    "skip": "sin cambios",
}


def resumir(plan_json: dict) -> dict:
    if plan_json.get("plan_version") != 2:
        raise ValueError(f"version de plan no soportada: {plan_json.get('plan_version')}")
    plan = plan_json.get("plan") or {}
    recursos = {accion: [] for accion in ACCIONES}
    desconocidas = []
    for clave in sorted(plan):
        accion = (plan[clave] or {}).get("action", "")
        if accion in recursos:
            recursos[accion].append(clave)
        else:
            desconocidas.append(clave)
    return {
        "conteo": {accion: len(recursos[accion]) for accion in ACCIONES},
        "recursos": recursos,
        "desconocidas": desconocidas,
    }


def _nombre(clave: str) -> str:
    return clave[len("resources."):] if clave.startswith("resources.") else clave


def a_markdown(resumen: dict, ambiente: str) -> str:
    conteo = resumen["conteo"]
    partes = [f"{ETIQUETAS[a]} {conteo[a]}" for a in ("create", "update", "recreate", "delete")]
    lineas = [
        f"**Plan del bundle en {ambiente}:** " + ", ".join(partes) + f" (sin cambios: {conteo['skip']}).",
    ]
    for accion in ("create", "update", "recreate", "delete"):
        for clave in resumen["recursos"][accion]:
            lineas.append(f"- {ETIQUETAS[accion]}: {_nombre(clave)}")
    if resumen["desconocidas"]:
        lineas.append(f"- acciones no reconocidas: {len(resumen['desconocidas'])}, revise el plan completo.")
    return "\n".join(lineas) + "\n"


def _principal(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Resumen del plan del bundle.")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--ambiente", default="dev")
    parser.add_argument("--salida-md")
    args = parser.parse_args(argv)
    with open(args.plan, encoding="utf-8") as archivo:
        resumen = resumir(json.load(archivo))
    texto = a_markdown(resumen, args.ambiente)
    if args.salida_md:
        with open(args.salida_md, "w", encoding="utf-8") as archivo:
            archivo.write(texto)
    else:
        sys.stdout.write(texto)
    return 0


if __name__ == "__main__":
    sys.exit(_principal())
