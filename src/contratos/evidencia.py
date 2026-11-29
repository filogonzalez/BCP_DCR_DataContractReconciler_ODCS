"""Evidencia en Databricks: control_ejecuciones, control_resultados y aprobaciones (helper puro + escritura)."""

import json

from contratos.sqlrunner import Expr, insertar


def escribir_ejecucion(contexto, ejecutor, datos, duracion_ms=0):
    """Escribe una fila por contrato en control_ejecuciones y una por regla en control_resultados."""
    eid = datos["ejecucion_id"]
    tabla_ej = contexto.tabla_gobierno("control_ejecuciones")
    tabla_res = contexto.tabla_gobierno("control_resultados")
    for c in datos["contratos"]:
        insertar(ejecutor, tabla_ej, {
            "ejecucion_id": eid, "origen": datos.get("origen"), "repositorio": datos.get("repositorio"),
            "pr_numero": datos.get("pr"), "commit_sha": datos.get("sha"), "rama": datos.get("rama"),
            "contrato_id": c["contrato_id"], "version_base": c.get("version_base"),
            "version_nueva": c.get("version_nueva"), "resultado": c["resultado"], "nivel": c["nivel"],
            "reglas_disparadas": json.dumps(c.get("disparadores", [])), "dependientes": len(c.get("dependientes", [])),
            "motor_version": datos.get("motor_version"), "politica_version": datos.get("politica_version"),
            "ambiente": datos.get("ambiente"), "duracion_ms": int(duracion_ms),
            "iniciado_en": Expr("current_timestamp()"),
        }, {"pr_numero": "CAST({p} AS INT)", "reglas_disparadas": "from_json({p}, 'ARRAY<STRING>')",
            "dependientes": "CAST({p} AS INT)", "politica_version": "CAST({p} AS INT)",
            "duracion_ms": "CAST({p} AS BIGINT)"})
        for r in c["reglas"]:
            insertar(ejecutor, tabla_res, {
                "ejecucion_id": eid, "contrato_id": c["contrato_id"], "regla_id": r["regla_id"],
                "estado": r["estado"], "codigo": r.get("codigo"), "mensaje": r["mensaje"],
                "detalle": json.dumps(r.get("detalle", {}), sort_keys=True, ensure_ascii=False),
                "es_evidencia_ia": "true" if r.get("es_evidencia_ia") else "false",
                "registrado_en": Expr("current_timestamp()"),
            }, {"es_evidencia_ia": "CAST({p} AS BOOLEAN)"})


def registrar_aprobacion(contexto, ejecutor, pr, sha, rol, usuario, nivel, modo_demo=False):
    insertar(ejecutor, contexto.tabla_gobierno("aprobaciones"), {
        "pr_numero": pr, "commit_sha": sha, "rol": rol, "usuario": usuario, "nivel": nivel,
        "modo_demo": "true" if modo_demo else "false", "aprobado_en": Expr("current_timestamp()"),
    }, {"pr_numero": "CAST({p} AS INT)", "modo_demo": "CAST({p} AS BOOLEAN)"})


def _autorizados(aprobadores, rol, producto):
    roles = aprobadores.get("roles", {})
    valor = roles.get(rol)
    if isinstance(valor, dict):
        valor = valor.get(producto)
    return set(valor or [])


def niveles_satisfechos(aprobaciones, sha, aprobadores, producto, autor=None):
    """Niveles cuyos roles tienen aprobacion valida sobre el commit actual.

    aprobaciones: lista de dicts con rol, usuario y commit_sha. Aprobaciones de otro commit no cuentan.
    La autoaprobacion solo cuenta si permitir_autoaprobacion es true.
    """
    permitir = aprobadores.get("permitir_autoaprobacion") is True

    def valida(a):
        if a.get("commit_sha") != sha:
            return False
        if a.get("usuario") not in _autorizados(aprobadores, a.get("rol"), producto):
            return False
        return permitir or a.get("usuario") != autor

    satisfechos = set()
    for nivel, roles in (aprobadores.get("niveles") or {}).items():
        if roles and all(any(a.get("rol") == rol and valida(a) for a in aprobaciones) for rol in roles):
            satisfechos.add(nivel)
    return satisfechos
