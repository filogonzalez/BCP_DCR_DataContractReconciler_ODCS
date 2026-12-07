"""Flujo de un borrador: borrador -> en_revision -> aprobado | rechazado -> en_pr -> integrado -> desplegado -> publicado.

Reglas: no se envia un borrador bloqueado; solo aprueban los roles de su ruta; un rechazo lo devuelve al productor;
cuenta solo la ronda vigente (decisiones posteriores al ultimo envio)."""

import datetime

from estudio_app import revision as rev

ETIQUETA_ESTADO = {
    "borrador": "Borrador", "en_revision": "En revisión", "rechazado": "Rechazado", "aprobado": "Aprobado",
    "en_pr": "En PR", "integrado": "Integrado", "desplegado": "Desplegado", "publicado": "Publicado",
}
EDITABLE = ("borrador", "rechazado")


class ErrorFlujo(ValueError):
    pass


def _utc(t):
    if t is None:
        return None
    if isinstance(t, str):
        t = datetime.datetime.fromisoformat(t)
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)


def puede_editar(b):
    return b["estado"] in EDITABLE


def enviar(almacen, b, revision, persona, usuario):
    if not puede_editar(b):
        raise ErrorFlujo("Solo se envia un borrador o un rechazado")
    if revision.bloqueado:
        raise ErrorFlujo("La revision previa bloquea el cambio: " + ", ".join(revision.codigos or ["YAML invalido"]))
    almacen.actualizar(b["borrador_id"], estado="en_revision", revision=revision.a_dict(), nivel=revision.nivel,
                       ruta=list(revision.ruta))
    almacen.evento(b["borrador_id"], "enviado", {"nivel": revision.nivel, "ruta": list(revision.ruta)}, persona, usuario)


def ultimo_envio(almacen, borrador_id):
    envios = [e for e in almacen.eventos(borrador_id, limite=200) if e["tipo"] == "enviado"]
    return max((_utc(e["ocurrido_en"]) for e in envios), default=None)


def ronda(almacen, b):
    desde = ultimo_envio(almacen, b["borrador_id"])
    return [d for d in almacen.decisiones(b["borrador_id"]) if desde is None or _utc(d["decidido_en"]) >= desde]


def pendientes(almacen, b):
    aprobados = {d["rol"] for d in ronda(almacen, b) if d["decision"] == "aprobado"}
    return [r for r in (b.get("ruta") or []) if r not in aprobados]


def decidir(almacen, b, rol, decision, comentario, persona, usuario, modo_demo):
    if b["estado"] != "en_revision":
        raise ErrorFlujo("El borrador no esta en revision")
    if rol not in (b.get("ruta") or []):
        raise ErrorFlujo("El rol " + rev.ETIQUETA_ROL.get(rol, rol) + " no aprueba este cambio")
    if decision not in ("aprobado", "rechazado"):
        raise ErrorFlujo("Decision no valida")
    if decision == "rechazado" and not (comentario or "").strip():
        raise ErrorFlujo("Un rechazo necesita un comentario para el productor")
    if rol not in pendientes(almacen, b):
        raise ErrorFlujo("Ese rol ya aprobo en esta ronda")
    almacen.decidir(b["borrador_id"], rol, decision, comentario, persona, usuario, modo_demo)
    almacen.evento(b["borrador_id"], decision, {"rol": rol, "comentario": comentario}, persona, usuario)
    if decision == "rechazado":
        almacen.actualizar(b["borrador_id"], estado="rechazado")
        return "rechazado"
    if not pendientes(almacen, almacen.obtener(b["borrador_id"])):
        almacen.actualizar(b["borrador_id"], estado="aprobado")
        almacen.evento(b["borrador_id"], "aprobado_total", {"ruta": b.get("ruta")}, persona, usuario)
        return "aprobado"
    return "en_revision"


def subir_version(version, parte="menor"):
    partes = [int(p) if str(p).isdigit() else 0 for p in str(version or "0.0.0").split(".")[:3]]
    while len(partes) < 3:
        partes.append(0)
    if parte == "mayor":
        partes = [partes[0] + 1, 0, 0]
    elif parte == "parche":
        partes[2] += 1
    else:
        partes = [partes[0], partes[1] + 1, 0]
    return ".".join(str(p) for p in partes)
