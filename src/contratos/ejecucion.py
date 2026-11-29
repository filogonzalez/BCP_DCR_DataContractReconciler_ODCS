"""Puntos de entrada de los jobs generados: cargar, validar_calidad y certificar.

contrato puede ser un Contrato o un id (se lee contratos/<id>.odcs.yaml desde contexto.raiz).
tabla puede ser un Tabla o el nombre fisico de la tabla.
"""

import logging
import pathlib
import uuid

from contratos import parser, sqlrunner, sqlutil
from contratos.modelo import Contrato
from contratos.sqlrunner import Expr, insertar

LOG = logging.getLogger("contratos.ejecucion")


class ErrorCalidad(RuntimeError):
    """Una regla de calidad no se cumple, o la consulta de calidad no es valida."""


def _contrato(contexto, contrato):
    if isinstance(contrato, Contrato):
        return contrato
    ruta = pathlib.Path(contexto.raiz) / "contratos" / (str(contrato) + ".odcs.yaml")
    return parser.cargar_archivo(ruta)[0]


def _tabla(contrato, tabla):
    nombre = getattr(tabla, "nombre", tabla)
    encontrada = contrato.tabla(nombre)
    if encontrada is None:
        raise ErrorCalidad("La tabla " + str(nombre) + " no esta en el contrato " + str(contrato.id))
    return encontrada


def _completo(contexto, contrato, tabla):
    """Nombre fisico de la tabla: catalogo y prefijo del ambiente salen de Contexto."""
    esquema = contrato.esquema_para(contexto.ambiente_datos) or contrato.producto
    return sqlutil.tabla(contexto.tabla_fisica(esquema, tabla.nombre))


def ejecutar_tabla(contexto, ejecutor, contrato, tabla):
    """Corre la transformacion de la tabla (INSERT OVERWRITE). Devuelve cuantas sentencias se ejecutaron."""
    c = _contrato(contexto, contrato)
    t = _tabla(c, tabla)
    ruta = t.props.get("bcp.transformacion")
    if not ruta:
        raise ErrorCalidad("La tabla " + t.nombre + " no declara bcp.transformacion")
    sentencias = sqlrunner.sentencias_de_archivo(contexto, ruta)
    if not sentencias or not sentencias[0].upper().startswith("INSERT OVERWRITE"):
        raise ErrorCalidad("La transformacion " + ruta + " debe empezar con INSERT OVERWRITE")
    for sentencia in sentencias:
        ejecutor.ejecutar(sentencia)
    return len(sentencias)


def validar_calidad(contexto, ejecutor, contrato, tabla, job_run_id=None):
    """Evalua las reglas sql de calidad, escribe calidad_resultados y falla si alguna no cumple."""
    c = _contrato(contexto, contrato)
    t = _tabla(c, tabla)
    completo = _completo(contexto, c, t)
    ejecucion = str(uuid.uuid4())
    filas = []
    for i, regla in enumerate(t.calidad):
        sql = str(regla.get("query") or "").strip()
        if not sql:
            continue
        if ";" in sql or not sql.upper().startswith("SELECT"):
            raise ErrorCalidad("Consulta de calidad no valida en " + t.nombre)
        resultado = ejecutor.ejecutar(sql.replace("${object}", completo))
        valor = None
        if resultado:
            primera = list(resultado[0].values())
            valor = float(primera[0]) if primera and primera[0] is not None else None
        esperado = regla.get("mustBe")
        cumple = valor is not None and esperado is not None and float(valor) == float(esperado)
        fila = {
            "ejecucion_calidad_id": ejecucion,
            "ambiente": contexto.ambiente,
            "contrato_id": str(c.id),
            "version": c.version,
            "tabla": t.nombre,
            "regla": regla.get("description") or ("regla " + str(i + 1)),
            "resultado": "ok" if cumple else "falla",
            "valor": valor,
            "esperado": str(esperado),
            "job_run_id": job_run_id,
            "evaluado_en": Expr("current_timestamp()"),
        }
        insertar(ejecutor, contexto.tabla_gobierno("calidad_resultados"), fila,
                 {"valor": "CAST({p} AS DOUBLE)", "job_run_id": "CAST({p} AS BIGINT)"})
        filas.append(fila)
    fallidas = [f["regla"] for f in filas if f["resultado"] == "falla"]
    if fallidas:
        raise ErrorCalidad("Reglas de calidad no cumplidas en " + t.nombre + ": " + "; ".join(fallidas))
    return filas


def certificar(contexto, ejecutor, contrato, tabla):
    """Certifica con la etiqueta de sistema; si no hay permiso, usa certificacion=certificado. Devuelve el metodo."""
    c = _contrato(contexto, contrato)
    t = _tabla(c, tabla)
    completo = _completo(contexto, c, t)
    try:
        ejecutor.ejecutar("ALTER TABLE " + completo + " SET TAGS ('system.certification_status' = 'certified')")
        return "system.certification_status"
    except Exception as exc:  # sin permiso sobre la etiqueta de sistema
        LOG.warning("Etiqueta de sistema no disponible en %s: %s", completo, exc)
    ejecutor.ejecutar("ALTER TABLE " + completo + " SET TAGS ('bcp_certificacion' = 'certificado')")
    return "bcp_certificacion"
