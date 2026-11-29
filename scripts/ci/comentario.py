"""Comentarios de PR: publicar uno nuevo, o actualizar el comentario fijo por marcador.

Uso:
  comentario.py upsert --pr N --marcador M --archivo F
  comentario.py publicar --pr N (--archivo F | --texto T)
  comentario.py resumen --archivo F
"""
from __future__ import annotations

import argparse
import sys

import _github

MARCADOR_CONTROL = "<!-- control-contratos -->"


def asegurar_marcador(cuerpo: str, marcador: str) -> str:
    if cuerpo.lstrip().startswith(marcador):
        return cuerpo.lstrip()
    return marcador + "\n" + cuerpo.lstrip()


def es_comentario_bot(comentario: dict) -> bool:
    usuario = comentario.get("user") or {}
    return usuario.get("type") == "Bot" or str(usuario.get("login", "")).endswith("[bot]")


def buscar_comentario(comentarios: list, marcador: str) -> dict | None:
    """El comentario fijo: lo escribio un bot y empieza con el marcador. Gana el mas reciente."""
    candidatos = [
        c for c in comentarios
        if es_comentario_bot(c) and str(c.get("body") or "").lstrip().startswith(marcador)
    ]
    return candidatos[-1] if candidatos else None


def upsert(cliente, numero: int, marcador: str, cuerpo: str) -> tuple[str, int]:
    texto = asegurar_marcador(_github.ocultar_enlaces_espacio(cuerpo), marcador)
    comentarios = cliente.paginar(f"/issues/{numero}/comments")
    existente = buscar_comentario(comentarios, marcador)
    if existente is not None:
        cliente.json("PATCH", f"/issues/comments/{existente['id']}", {"body": texto})
        return "actualizado", int(existente["id"])
    nuevo = cliente.json("POST", f"/issues/{numero}/comments", {"body": texto})
    return "creado", int(nuevo["id"])


def publicar(cliente, numero: int, texto: str) -> int:
    nuevo = cliente.json(
        "POST", f"/issues/{numero}/comments",
        {"body": _github.ocultar_enlaces_espacio(texto)},
    )
    return int(nuevo["id"])


def _principal(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Comentarios de PR del control de contratos.")
    sub = parser.add_subparsers(dest="comando", required=True)

    up = sub.add_parser("upsert", help="Crear o actualizar el comentario fijo")
    up.add_argument("--pr", type=int, required=True)
    up.add_argument("--marcador", default=MARCADOR_CONTROL)
    up.add_argument("--archivo", required=True)

    pu = sub.add_parser("publicar", help="Publicar un comentario nuevo")
    pu.add_argument("--pr", type=int, required=True)
    grupo = pu.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--archivo")
    grupo.add_argument("--texto")

    re_ = sub.add_parser("resumen", help="Agregar el archivo al resumen del job")
    re_.add_argument("--archivo", required=True)

    args = parser.parse_args(argv)
    if args.comando == "resumen":
        with open(args.archivo, encoding="utf-8") as archivo:
            _github.escribir_resumen(archivo.read())
        return 0

    cliente = _github.ClienteGitHub.desde_entorno()
    if args.comando == "upsert":
        with open(args.archivo, encoding="utf-8") as archivo:
            accion, identificador = upsert(cliente, args.pr, args.marcador, archivo.read())
        sys.stdout.write(f"comentario fijo {accion} ({identificador})\n")
        return 0
    if args.archivo:
        with open(args.archivo, encoding="utf-8") as archivo:
            texto = archivo.read()
    else:
        texto = args.texto
    identificador = publicar(cliente, args.pr, texto)
    sys.stdout.write(f"comentario publicado ({identificador})\n")
    return 0


if __name__ == "__main__":
    sys.exit(_principal())
