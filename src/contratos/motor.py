"""Orquesta el control: lee contratos base y head, corre las reglas y arma el resultado por contrato."""

import datetime
import logging
import os
import uuid
from dataclasses import dataclass, field

from contratos import MOTOR_VERSION, parser, politica
from contratos.reglas import ContextoCambio
from contratos.reglas import clasificacion, compatibilidad, duplicados, esquema, impacto, insumos, seguridad

LOG = logging.getLogger("contratos.motor")

REGLAS = (
    esquema.esquema_odcs,
    esquema.completitud,
    compatibilidad.evaluar,
    insumos.evaluar_insumos,
    insumos.evaluar_frecuencia,
    seguridad.evaluar,
    impacto.evaluar,
    duplicados.evaluar,
    clasificacion.evaluar,
)


@dataclass
class ResultadoContrato:
    contrato_id: str
    version_base: str | None
    version_nueva: str
    hallazgos: list = field(default_factory=list)
    disparadores: list = field(default_factory=list)
    dependientes: list = field(default_factory=list)
    codigos: list = field(default_factory=list)
    resultado: str = "APROBABLE"
    nivel: str = "NIVEL_1"

    @property
    def evidencia_ia(self):
        return any(h.es_evidencia_ia for h in self.hallazgos)


def evaluar_contrato(ctx, hoy=None):
    hoy = hoy or datetime.date.today()
    hallazgos = []
    for regla in REGLAS:
        hallazgos.extend(regla(ctx))
    codigos = set()
    for h in hallazgos:
        if h.estado != "falla" or not h.codigo:
            continue
        exc = politica.excepcion(ctx.politicas.excepciones, ctx.contrato.id, h.codigo, hoy)
        if exc is not None:
            h.estado = "advertencia"
            h.mensaje += " (excepcion " + str(exc.get("excepcion_id")) + " vigente hasta " + str(exc.get("vence_en")) + ")"
            h.detalle["excepcion"] = exc.get("excepcion_id")
        else:
            codigos.add(h.codigo)
    bloqueado = bool(codigos)
    nivel = "BLOQUEADO" if bloqueado else politica.nivel(ctx.politicas.aprobacion, ctx.disparadores)
    dependientes = [{k: d[k] for k in ("nombre", "tipo", "via", "por")} for d in ctx.dependientes]
    return ResultadoContrato(
        contrato_id=str(ctx.contrato.id),
        version_base=None if ctx.base is None else ctx.base.version,
        version_nueva=ctx.contrato.version,
        hallazgos=hallazgos,
        disparadores=sorted(ctx.disparadores),
        dependientes=dependientes,
        codigos=sorted(codigos),
        resultado="BLOQUEADO" if bloqueado else "APROBABLE",
        nivel=nivel,
    )


def _coincide(ruta, filtros):
    base = os.path.basename(ruta)
    return any(ruta == f or ruta.endswith("/" + f) or base == os.path.basename(f) for f in filtros)


def validar(contexto, git, base_ref, head_ref, politicas, uc=None, linaje=None, grupos=None, ia=None,
            contratos=None, hoy=None):
    """Evalua cada contrato cambiado entre base_ref y head_ref. Devuelve lista de ResultadoContrato."""
    archivos = git.archivos_cambiados(base_ref, head_ref)
    rutas = [r for r in archivos if r.startswith("contratos/") and r.endswith(".odcs.yaml")]
    if contratos:
        rutas = [r for r in rutas if _coincide(r, contratos)]

    head_por_ruta, base_por_ruta = {}, {}
    for ruta in git.listar(head_ref, "contratos"):
        texto = git.leer(head_ref, ruta)
        if texto is not None:
            head_por_ruta[ruta] = parser.cargar_texto(texto)
    for ruta in git.listar(base_ref, "contratos"):
        texto = git.leer(base_ref, ruta)
        if texto is not None:
            base_por_ruta[ruta] = parser.cargar_texto(texto)

    head_por_id = {c.id: c for c, _e in head_por_ruta.values()}
    registro_por_id = {c.id: c for c, _e in base_por_ruta.values()}
    todos = dict(registro_por_id)
    todos.update(head_por_id)

    resultados = []
    for ruta in sorted(rutas):
        if ruta not in head_por_ruta:
            LOG.warning("Contrato borrado, no se valida: %s", ruta)
            continue
        contrato, errores = head_por_ruta[ruta]
        base = base_por_ruta[ruta][0] if ruta in base_por_ruta else None
        ctx = ContextoCambio(
            contexto=contexto,
            contrato=contrato,
            base=base,
            contratos=todos,
            politicas=politicas,
            uc=uc,
            linaje=linaje,
            grupos=grupos,
            ia=ia,
            archivos_cambiados=archivos,
            errores_esquema=errores,
        )
        resultados.append(evaluar_contrato(ctx, hoy=hoy))
    return sorted(resultados, key=lambda r: r.contrato_id)


def resumen(resultados):
    """(resultado_global, nivel_global): BLOQUEADO si algun contrato bloquea; si no, el nivel mas alto."""
    if not resultados:
        return "APROBABLE", "NIVEL_1"
    if any(r.resultado == "BLOQUEADO" for r in resultados):
        return "BLOQUEADO", "BLOQUEADO"
    mayor = max(resultados, key=lambda r: politica.ORDEN_NIVEL.get(r.nivel, 1))
    return "APROBABLE", mayor.nivel


def identificador(meta):
    """Id deterministico de la ejecucion: mismo PR, commit, ambiente y refs dan el mismo id."""
    clave = "|".join(str(meta.get(k)) for k in ("repositorio", "pr", "sha", "ambiente", "base_ref", "head_ref"))
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "contratos:" + clave))


def evidencia(resultados, meta):
    """Diccionario de evidencia.json (determinista: sin marcas de tiempo)."""
    global_resultado, global_nivel = resumen(resultados)
    return {
        "ejecucion_id": identificador(meta),
        "motor_version": MOTOR_VERSION,
        "politica_version": meta.get("politica_version"),
        "origen": meta.get("origen"),
        "repositorio": meta.get("repositorio"),
        "pr": meta.get("pr"),
        "sha": meta.get("sha"),
        "ambiente": meta.get("ambiente"),
        "resultado_global": global_resultado,
        "nivel_global": global_nivel,
        "contratos": [
            {
                "contrato_id": r.contrato_id,
                "version_base": r.version_base,
                "version_nueva": r.version_nueva,
                "resultado": r.resultado,
                "nivel": r.nivel,
                "disparadores": r.disparadores,
                "codigos": r.codigos,
                "reglas": [h.a_dict() for h in r.hallazgos],
                "dependientes": r.dependientes,
            }
            for r in resultados
        ],
    }
