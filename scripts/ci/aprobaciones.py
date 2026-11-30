"""Aprobaciones por comentario /aprobar, estado aprobacion-nivel y decision del control.

Reglas:
- Un /aprobar cuenta solo para el commit que era la cabeza del PR cuando se escribio el comentario.
- Un aprobador debe figurar en politicas/aprobadores.yaml para ese rol.
- La autoaprobacion (el autor del PR aprueba su propio PR) solo se acepta si
  permitir_autoaprobacion es true, y entonces se etiqueta como modo demo.
- Cada nivel exige los roles de niveles[NIVEL] de la politica. NIVEL_1 exige un
  responsable_producto por cada producto del cambio.

Subcomandos: responder, sincronizar, estado, decidir, preparar-cuerpo, promotor.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime

import _github
import comentario
import estado as estado_mod
import etiquetas
import politica

MARCADOR = comentario.MARCADOR_CONTROL
ESTADO_RE = re.compile(r"<!-- control-contratos-estado: (\{.*?\}) -->")
NIVELES = ("NIVEL_1", "NIVEL_2", "NIVEL_3")
ROL_PRODUCTO = "responsable_producto"


def parsear_comando(texto: str | None) -> dict | None:
    lineas = (texto or "").strip().splitlines()
    if not lineas:
        return None
    partes = lineas[0].split()
    if not partes or partes[0].lower() != "/aprobar":
        return None
    if len(partes) < 2:
        return {"rol": None, "producto": None}
    rol = partes[1].lower()
    producto = partes[2].lower() if len(partes) > 2 else None
    return {"rol": rol, "producto": producto if rol == ROL_PRODUCTO else None}


def texto_comando(rol: str, producto: str | None) -> str:
    return f"/aprobar {rol}" + (f" {producto}" if producto else "")


def fecha(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def validar_aprobador(pol: dict, usuario: str, rol: str | None, producto: str | None, autor: str):
    """Devuelve (valido, motivo). motivo es 'ok', 'demo' o la razon del rechazo en espanol."""
    if rol is None:
        return False, "falta el rol. Use /aprobar coe, /aprobar gobierno o /aprobar responsable_producto <producto>."
    if rol == ROL_PRODUCTO:
        if not producto:
            return False, "indique el producto: /aprobar responsable_producto <producto>."
        permitidos = politica.usuarios_rol(pol, rol, producto)
        if not permitidos:
            return False, f"el producto {producto} no tiene responsable definido en la política."
    else:
        permitidos = politica.usuarios_rol(pol, rol)
        if permitidos is None:
            return False, f"el rol {rol} no existe en la política."
    if usuario not in permitidos:
        return False, "el usuario no figura como aprobador de ese rol."
    if usuario == autor:
        if not politica.permitir_autoaprobacion(pol):
            return False, "la autoaprobación no está permitida por la política."
        return True, "demo"
    return True, "ok"


def requisitos(pol: dict, nivel: str, productos) -> list | None:
    roles = politica.roles_del_nivel(pol, nivel)
    if roles is None:
        return None
    salida = []
    for rol in roles:
        if rol == ROL_PRODUCTO:
            salida.extend((rol, p) for p in sorted(set(productos or [])))
        else:
            salida.append((rol, None))
    return salida


def faltantes(req: list, validas: list) -> list:
    cubiertos = {(v["rol"], v["producto"]) for v in validas}
    return [par for par in req if par not in cubiertos]


def sha_vigente(commits: list, momento: datetime) -> str | None:
    """Cabeza del PR en un momento: el ultimo commit con fecha de commit <= momento."""
    elegido = None
    for item in sorted(commits, key=lambda c: c["fecha"]):
        if item["fecha"] <= momento:
            elegido = item["sha"]
    return elegido


def aprobaciones_validas(pol: dict, comentarios: list, commits: list, sha: str, autor: str) -> list:
    filas = []
    for comen in comentarios:
        if comentario.es_comentario_bot(comen):
            continue
        cmd = parsear_comando(comen.get("body"))
        if cmd is None or cmd["rol"] is None:
            continue
        usuario = (comen.get("user") or {}).get("login", "")
        momento = fecha(comen["created_at"])
        if sha_vigente(commits, momento) != sha:
            continue
        valido, motivo = validar_aprobador(pol, usuario, cmd["rol"], cmd["producto"], autor)
        if valido:
            filas.append({
                "rol": cmd["rol"],
                "producto": cmd["producto"],
                "usuario": usuario,
                "demo": motivo == "demo",
            })
    return filas


def leer_control(comentarios: list) -> dict | None:
    """Estado del ultimo control: lo escribe el bot en el comentario fijo."""
    for comen in reversed(comentarios):
        if not comentario.es_comentario_bot(comen):
            continue
        cuerpo = str(comen.get("body") or "")
        if not cuerpo.lstrip().startswith(MARCADOR):
            continue
        hallazgos = ESTADO_RE.findall(cuerpo)
        if hallazgos:
            try:
                return json.loads(hallazgos[-1])
            except json.JSONDecodeError:
                return None
    return None


def _texto_bloqueo(resultado: str | None) -> str:
    if resultado == "ERROR":
        return "Error del control de contratos. Revise el job control-contratos."
    return "Bloqueado por el control de contratos. Revise el informe del PR."


def estado_pr(cliente, numero: int, sha: str, pol: dict, nivel: str, productos, autor: str,
              resultado: str | None = None, publicar: bool = True) -> dict:
    if nivel not in NIVELES:
        estado, descripcion, faltan, validas = "fallo", _texto_bloqueo(resultado), [], []
    else:
        comentarios = cliente.paginar(f"/issues/{numero}/comments")
        commits = [
            {"sha": c["sha"], "fecha": fecha(c["commit"]["committer"]["date"])}
            for c in cliente.paginar(f"/pulls/{numero}/commits")
        ]
        validas = aprobaciones_validas(pol, comentarios, commits, sha, autor)
        req = requisitos(pol, nivel, productos)
        if req is None:
            raise ValueError(f"la politica no define el nivel {nivel}")
        faltan = faltantes(req, validas)
        if faltan:
            estado = "pendiente"
            descripcion = "Faltan aprobaciones: " + "; ".join(texto_comando(r, p) for r, p in faltan)
        else:
            estado = "exito"
            descripcion = f"{nivel.replace('_', ' ')}: aprobaciones completas para este commit."
    if publicar:
        estado_mod.publicar(cliente, sha, estado, descripcion)
    return {"estado": estado, "descripcion": descripcion, "faltantes": faltan, "validas": validas}


def responder(cliente, evento: dict, pol: dict) -> str:
    """Procesa un comentario /aprobar nuevo. Responde en el PR y actualiza el estado."""
    numero = int(evento["issue"]["number"])
    cmd = parsear_comando(evento["comment"]["body"])
    if cmd is None:
        return "ignorado"
    usuario = evento["comment"]["user"]["login"]
    pr = cliente.json("GET", f"/pulls/{numero}")
    if pr.get("state") != "open":
        comentario.publicar(cliente, numero, "El PR está cerrado. No se registran aprobaciones.")
        return "cerrado"
    sha = pr["head"]["sha"]
    autor = pr["user"]["login"]
    control = leer_control(cliente.paginar(f"/issues/{numero}/comments"))
    if control is None:
        texto = "Todavía no hay control de contratos para este PR. Espere a que termine el job control-contratos."
        resultado_accion = "sin_control"
    elif control.get("sha") != sha:
        texto = "El control de contratos corresponde a otro commit. Espere a que termine el job para el commit actual."
        resultado_accion = "otro_commit"
    elif control.get("nivel") not in NIVELES:
        texto = "El PR está bloqueado por el control de contratos. Corrija los errores y espere el nuevo control."
        resultado_accion = "bloqueado"
    else:
        nivel = control["nivel"]
        productos = control.get("productos") or []
        rol, producto = cmd["rol"], cmd["producto"]
        valido, motivo = validar_aprobador(pol, usuario, rol, producto, autor)
        if not valido:
            texto = f"Aprobación no registrada: {motivo}"
            resultado_accion = "rechazada"
        elif (rol, producto) not in (requisitos(pol, nivel, productos) or []):
            texto = f"El rol {texto_comando(rol, producto)} no se requiere en {nivel}. No se registra."
            resultado_accion = "no_requerida"
        else:
            cubierto = estado_pr(cliente, numero, sha, pol, nivel, productos, autor,
                                 control.get("resultado"))
            partes = [f"Aprobación registrada para el commit {sha[:7]} con el rol {texto_comando(rol, producto)}."]
            if motivo == "demo":
                partes.append("Modo demo: aprobación propia permitida por la política.")
            partes.append(cubierto["descripcion"])
            texto = " ".join(partes)
            resultado_accion = "registrada"
    comentario.publicar(cliente, numero, texto)
    return resultado_accion


def sincronizar(cliente, numero: int, sha: str, pol: dict) -> str:
    """Al llegar un commit nuevo: recalcula el estado con el control de ese commit, o queda pendiente."""
    control = leer_control(cliente.paginar(f"/issues/{numero}/comments"))
    if control is None or control.get("sha") != sha:
        estado_mod.publicar(cliente, sha, "pendiente", "Esperando el control de contratos para este commit.")
        return "esperando"
    pr = cliente.json("GET", f"/pulls/{numero}")
    if pr.get("state") != "open":
        return "cerrado"
    estado_pr(cliente, numero, sha, pol, control.get("nivel"), control.get("productos") or [],
              pr["user"]["login"], control.get("resultado"))
    return control.get("nivel", "")


def decidir(codigo: str, previo: bool, evidencia: dict | None, motivo: str = "") -> dict:
    """Resultado global del control a partir del codigo de validar (0, 1, 2) y de la evidencia."""
    productos = sorted({c.get("contrato_id") for c in (evidencia or {}).get("contratos", []) if c.get("contrato_id")}
                       | {p for p in (evidencia or {}).get("productos_extra", []) or [] if p})
    if codigo == "1":
        nivel, resultado = "BLOQUEADO", "BLOQUEADO"
    elif codigo == "0" and previo and evidencia and evidencia.get("resultado_global") == "APROBABLE" \
            and evidencia.get("nivel_global") in NIVELES:
        nivel, resultado = evidencia["nivel_global"], "APROBABLE"
    else:
        nivel, resultado = "BLOQUEADO", "ERROR"
        if not motivo:
            motivo = "El control no produjo un resultado aprobable"
    return {
        "resultado": resultado,
        "nivel": nivel,
        "etiqueta": etiquetas.etiqueta_de_nivel(nivel),
        "productos": ",".join(productos),
        "motivo": motivo if resultado == "ERROR" else "",
    }


def preparar_cuerpo(informe: str | None, resultado: str, nivel: str, productos, sha: str, motivo: str = "") -> str:
    if informe and informe.strip():
        base = informe.strip()
    elif resultado == "APROBABLE":
        base = "### Control de contratos\n**Resultado: aprobable.** No se generó el informe completo."
    elif resultado == "BLOQUEADO":
        base = "### Control de contratos\n**Resultado: bloqueado.** No se generó el informe. Revise el job control-contratos."
    else:
        base = "### Control de contratos\n**Resultado: error del control.** Revise el job control-contratos."
    if resultado == "ERROR" and motivo:
        base += f"\n\n**Motivo:** {motivo.rstrip('.')}."
    texto = comentario.asegurar_marcador(base, MARCADOR).rstrip()
    datos = {"nivel": nivel, "productos": sorted(set(productos or [])), "resultado": resultado, "sha": sha}
    linea = json.dumps(datos, sort_keys=True, ensure_ascii=False)
    return f"{texto}\n\n<!-- control-contratos-estado: {linea} -->\n"


def promotor(pol: dict, usuario: str) -> bool:
    return usuario in politica.usuarios_promocion(pol)


def _principal(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Aprobaciones y estado del control de contratos.")
    sub = parser.add_subparsers(dest="comando", required=True)
    politicas_defecto = "politicas/aprobadores.yaml"

    re_ = sub.add_parser("responder")
    re_.add_argument("--evento", required=True)
    re_.add_argument("--politicas", default=politicas_defecto)

    sy = sub.add_parser("sincronizar")
    sy.add_argument("--pr", type=int, required=True)
    sy.add_argument("--sha", required=True)
    sy.add_argument("--politicas", default=politicas_defecto)

    es = sub.add_parser("estado")
    es.add_argument("--pr", type=int, required=True)
    es.add_argument("--sha", required=True)
    es.add_argument("--nivel", required=True)
    es.add_argument("--productos", default="")
    es.add_argument("--resultado", default="")
    es.add_argument("--politicas", default=politicas_defecto)

    de = sub.add_parser("decidir")
    de.add_argument("--codigo", default="")
    de.add_argument("--previo", choices=("ok", "fallo"), required=True)
    de.add_argument("--evidencia", default="evidencia.json")
    de.add_argument("--motivo", default="")

    pc = sub.add_parser("preparar-cuerpo")
    pc.add_argument("--informe", default="informe.md")
    pc.add_argument("--salida", required=True)
    pc.add_argument("--resultado", required=True)
    pc.add_argument("--nivel", required=True)
    pc.add_argument("--productos", default="")
    pc.add_argument("--sha", required=True)
    pc.add_argument("--motivo", default="")

    pr_ = sub.add_parser("promotor")
    pr_.add_argument("--usuario", required=True)
    pr_.add_argument("--politicas", default=politicas_defecto)

    args = parser.parse_args(argv)

    if args.comando == "decidir":
        evidencia = None
        try:
            with open(args.evidencia, encoding="utf-8") as archivo:
                evidencia = json.load(archivo)
        except (OSError, json.JSONDecodeError):
            evidencia = None
        salida = decidir(args.codigo, args.previo == "ok", evidencia, args.motivo)
        for clave in ("resultado", "nivel", "etiqueta", "productos", "motivo"):
            _github.escribir_salida(clave, salida[clave])
        return 0

    if args.comando == "preparar-cuerpo":
        try:
            with open(args.informe, encoding="utf-8") as archivo:
                informe = archivo.read()
        except OSError:
            informe = None
        productos = [p for p in args.productos.split(",") if p]
        texto = preparar_cuerpo(informe, args.resultado, args.nivel, productos, args.sha, args.motivo)
        with open(args.salida, "w", encoding="utf-8") as archivo:
            archivo.write(texto)
        return 0

    pol = politica.cargar_archivo(args.politicas) if hasattr(args, "politicas") else {}
    if args.comando == "promotor":
        if promotor(pol, args.usuario):
            sys.stdout.write("promotor autorizado\n")
            return 0
        sys.stderr.write("El usuario no figura en promocion_pre de la política.\n")
        return 1

    cliente = _github.ClienteGitHub.desde_entorno()
    if args.comando == "responder":
        with open(args.evento, encoding="utf-8") as archivo:
            evento = json.load(archivo)
        sys.stdout.write(f"aprobacion: {responder(cliente, evento, pol)}\n")
        return 0
    if args.comando == "sincronizar":
        sys.stdout.write(f"sincronizacion: {sincronizar(cliente, args.pr, args.sha, pol)}\n")
        return 0
    if args.comando == "estado":
        pr = cliente.json("GET", f"/pulls/{args.pr}")
        productos = [p for p in args.productos.split(",") if p]
        resumen = estado_pr(cliente, args.pr, args.sha, pol, args.nivel, productos,
                            pr["user"]["login"], args.resultado or None)
        sys.stdout.write(f"estado {resumen['estado']}: {resumen['descripcion']}\n")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(_principal())
