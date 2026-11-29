"""registrar: versiones SCD2 en gobierno.contratos, contrato_activos, despliegues y espejo de excepciones."""

import hashlib
import json
import os
import uuid

from contratos.sqlrunner import Expr, insertar


def _sha256(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def registrar_contrato(contexto, ejecutor, contrato, texto_yaml, sha, pr):
    tabla = contexto.tabla_gobierno("contratos")
    ejecutor.ejecutar(
        "UPDATE IDENTIFIER(:tabla) SET es_vigente = false, vigente_hasta = current_timestamp() "
        "WHERE contrato_id = :cid AND ambiente = :amb AND es_vigente = true",
        {"tabla": tabla, "cid": str(contrato.id), "amb": contexto.ambiente})
    insertar(ejecutor, tabla, {
        "contrato_id": str(contrato.id), "version": contrato.version, "estado": contrato.estado,
        "dominio": contrato.dominio, "producto": contrato.producto, "nombre": contrato.nombre,
        "responsable": contrato.responsable, "yaml": texto_yaml, "hash_contenido": _sha256(texto_yaml),
        "commit_sha": sha, "pr_numero": pr, "ambiente": contexto.ambiente,
        "vigente_desde": Expr("current_timestamp()"), "vigente_hasta": None, "es_vigente": Expr("true"),
    }, {"pr_numero": "CAST({p} AS INT)"})


def registrar_activos(contexto, ejecutor, contrato):
    tabla = contexto.tabla_gobierno("contrato_activos")
    ejecutor.ejecutar(
        "UPDATE IDENTIFIER(:tabla) SET es_vigente = false WHERE contrato_id = :cid AND ambiente = :amb "
        "AND es_vigente = true",
        {"tabla": tabla, "cid": str(contrato.id), "amb": contexto.ambiente})
    for t in contrato.tablas:
        clases = [c.clasificacion for c in t.columnas if c.clasificacion]
        orden = {"publico": 0, "interno": 1, "confidencial": 2, "restringido": 3}
        maxima = max(clases, key=lambda x: orden.get(x, -1)) if clases else None
        insertar(ejecutor, tabla, {
            "contrato_id": str(contrato.id), "version": contrato.version, "ambiente": contexto.ambiente,
            "tabla": t.nombre,
            "nombre_completo": contexto.tabla_fisica(contrato.esquema_para(contexto.ambiente_datos) or contrato.producto,
                                                     t.nombre),
            "modulo": t.modulo, "frecuencia": t.frecuencia,
            "insumos": json.dumps(t.insumos), "clasificacion_max": maxima,
            "es_vigente": Expr("true"), "registrado_en": Expr("current_timestamp()"),
        }, {"insumos": "from_json({p}, 'ARRAY<STRING>')"})


def registrar_despliegue(contexto, ejecutor, contrato, sha, pr, run_ids, resultado="exito"):
    identificador = str(uuid.uuid5(uuid.NAMESPACE_URL, "|".join([contexto.ambiente, str(sha), str(contrato.id)])))
    insertar(ejecutor, contexto.tabla_gobierno("despliegues"), {
        "despliegue_id": identificador, "ambiente": contexto.ambiente, "commit_sha": sha, "pr_numero": pr,
        "contrato_id": str(contrato.id), "version": contrato.version, "recursos_crear": 0,
        "recursos_actualizar": 0, "recursos_borrar": 0, "resultado": resultado,
        "run_ids": json.dumps([int(r) for r in run_ids]),
        "desplegado_por": os.environ.get("GITHUB_ACTOR", "contratos"),
        "iniciado_en": Expr("current_timestamp()"), "terminado_en": Expr("current_timestamp()"),
    }, {"pr_numero": "CAST({p} AS INT)", "run_ids": "from_json({p}, 'ARRAY<BIGINT>')"})
    return identificador


def espejo_excepciones(contexto, ejecutor, excepciones):
    tabla = contexto.tabla_gobierno("excepciones")
    for exc in excepciones:
        ejecutor.ejecutar("DELETE FROM IDENTIFIER(:tabla) WHERE excepcion_id = :id",
                          {"tabla": tabla, "id": str(exc["excepcion_id"])})
        insertar(ejecutor, tabla, {
            "excepcion_id": str(exc["excepcion_id"]), "contrato_id": str(exc.get("contrato_id")),
            "regla_codigo": exc.get("regla_codigo"), "motivo": exc.get("motivo"),
            "aprobado_por": exc.get("aprobado_por"), "aprobado_en": str(exc.get("aprobado_en")),
            "vence_en": str(exc.get("vence_en")), "activa": Expr("true"),
            "registrado_en": Expr("current_timestamp()"),
        }, {"aprobado_en": "CAST({p} AS DATE)", "vence_en": "CAST({p} AS DATE)"})
    return len(excepciones)


def registrar(contexto, ejecutor, contratos_textos, sha, pr, run_ids, excepciones):
    """contratos_textos: lista de (Contrato, texto_yaml) de los contratos activos del commit."""
    contador = 0
    for contrato, texto in contratos_textos:
        if contrato.estado != "active":
            continue
        registrar_contrato(contexto, ejecutor, contrato, texto, sha, pr)
        registrar_activos(contexto, ejecutor, contrato)
        registrar_despliegue(contexto, ejecutor, contrato, sha, pr, run_ids)
        contador += 1
    espejo_excepciones(contexto, ejecutor, excepciones)
    return contador


