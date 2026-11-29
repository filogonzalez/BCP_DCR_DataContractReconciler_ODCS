"""Collibra (mock en Unity Catalog): completar desde activos de negocio y sincronizacion de dos vias con sync_log.

Un solo escritor por atributo: la sincronizacion escribe dominio, responsable, steward y terminos.
Clasificacion: si hay diferencia se registra como conflicto y nunca se sobreescribe.
"""

import json
import logging
import pathlib
import uuid

import yaml

from contratos import modelo, parser, sqlutil
from contratos.sqlrunner import Expr, insertar

LOG = logging.getLogger("contratos.collibra")
ORDEN = modelo.ORDEN_CLASIFICACION


def completar(crudo, activos):
    """Propone valores para atributos vacios del contrato a partir de activos_negocio (lista de dicts).

    Devuelve (propuestos, faltantes): propuestos es el dict a escribir; faltantes lista lo que sigue vacio.
    """
    propuestos = {}
    activos_tabla = [a for a in activos if a.get("columna") is None]
    primero = activos_tabla[0] if activos_tabla else {}
    if not crudo.get("domain") and primero.get("dominio"):
        propuestos["domain"] = primero["dominio"]
    desc = crudo.get("description") if isinstance(crudo.get("description"), dict) else {}
    if not desc.get("purpose") and primero.get("descripcion_negocio"):
        propuestos["description.purpose"] = primero["descripcion_negocio"]
    miembros = (crudo.get("team") or {}).get("members") or []
    if not any(m.get("role") == "owner" for m in miembros if isinstance(m, dict)) and primero.get("responsable"):
        propuestos["team.members.owner"] = primero["responsable"]
    faltantes = []
    for clave in ("domain", "description.purpose", "team.members.owner"):
        if clave not in propuestos and not _tiene(crudo, clave):
            faltantes.append(clave)
    return propuestos, faltantes


def _tiene(crudo, clave):
    if clave == "team.members.owner":
        return any(m.get("role") == "owner" for m in ((crudo.get("team") or {}).get("members") or [])
                   if isinstance(m, dict))
    if clave == "description.purpose":
        return bool((crudo.get("description") or {}).get("purpose"))
    return bool(crudo.get(clave))


def aplicar_propuestas(ruta, propuestos):
    """Escribe las propuestas en el YAML del contrato (pierde comentarios; solo con --escribir)."""
    ruta = pathlib.Path(ruta)
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    for clave, valor in propuestos.items():
        if clave == "domain":
            datos["domain"] = valor
        elif clave == "description.purpose":
            datos.setdefault("description", {})["purpose"] = valor
        elif clave == "team.members.owner":
            datos.setdefault("team", {}).setdefault("members", []).append({"username": valor, "role": "owner"})
    ruta.write_text(yaml.safe_dump(datos, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")


def _log(contexto, ejecutor, direccion, activo, atributo, estado, mensaje, intento=1):
    insertar(ejecutor, contexto.tabla_collibra("sync_log"), {
        "sync_id": str(uuid.uuid4()), "direccion": direccion, "activo": activo, "atributo": atributo,
        "estado": estado, "mensaje": mensaje, "intento": intento, "registrado_en": Expr("current_timestamp()"),
    }, {"intento": "CAST({p} AS INT)"})


def _activos_negocio(contexto, ejecutor):
    return ejecutor.ejecutar("SELECT * FROM IDENTIFIER(:tabla)", {"tabla": contexto.tabla_collibra("activos_negocio")})


def _clase_maxima(tabla):
    clases = [c.clasificacion for c in tabla.columnas if c.clasificacion in ORDEN]
    return max(clases, key=lambda x: ORDEN[x]) if clases else None


def sincronizar(contexto, ejecutor, direccion):
    """Sincroniza en una direccion. Devuelve conteos por estado de sync_log."""
    if direccion not in ("uc_a_collibra", "collibra_a_uc"):
        raise ValueError("Direccion no valida: " + str(direccion))
    conteo = {"ok": 0, "error": 0, "reintento": 0, "conflicto": 0}
    negocio = _activos_negocio(contexto, ejecutor)
    por_tabla = {(a.get("producto"), a.get("tabla")): a for a in negocio if a.get("columna") is None}
    if direccion == "uc_a_collibra":
        for contrato in _contratos_repo(contexto):
            if contrato.estado != "active":
                continue
            for t in contrato.tablas:
                nombre = contexto.tabla_fisica(contrato.esquema_para(contexto.ambiente_datos) or contrato.producto,
                                               t.nombre)
                columnas = {c.nombre: {"tipo": c.tipo, "clasificacion": c.clasificacion} for c in t.columnas}
                ejecutor.ejecutar("DELETE FROM IDENTIFIER(:tabla) WHERE nombre_completo = :n",
                                  {"tabla": contexto.tabla_collibra("activos_tecnicos"), "n": nombre})
                insertar(ejecutor, contexto.tabla_collibra("activos_tecnicos"), {
                    "nombre_completo": nombre, "tipo": "TABLE", "columnas": json.dumps(columnas, sort_keys=True),
                    "etiquetas": json.dumps({"producto": contrato.producto, "contrato_id": contrato.id},
                                            sort_keys=True),
                    "insumos": json.dumps(t.insumos), "sincronizado_en": Expr("current_timestamp()"),
                }, {"insumos": "from_json({p}, 'ARRAY<STRING>')"})
                _log(contexto, ejecutor, direccion, contexto.logico(nombre), "tecnico", "ok",
                     "Activo tecnico actualizado")
                conteo["ok"] += 1
                negocio_t = por_tabla.get((contrato.producto, t.nombre))
                if negocio_t is not None and negocio_t.get("clasificacion") not in (None, _clase_maxima(t)):
                    _log(contexto, ejecutor, direccion, contexto.logico(nombre), "clasificacion", "conflicto",
                         "Clasificacion de Collibra " + str(negocio_t.get("clasificacion"))
                         + " distinta de la del contrato " + str(_clase_maxima(t)) + "; no se sobreescribe")
                    conteo["conflicto"] += 1
        return conteo

    for a in negocio:
        activo = str(a.get("producto")) + "." + str(a.get("tabla"))
        if a.get("columna") is not None:
            continue
        if a.get("aprobado") is not True:
            _log(contexto, ejecutor, direccion, activo, "dominio", "reintento",
                 "omitido: pendiente de aprobacion en Collibra", intento=1)
            conteo["reintento"] += 1
            continue
        try:
            completo = contexto.tabla_fisica(str(a.get("producto")), str(a.get("tabla")))
            ejecutor.ejecutar("ALTER TABLE " + _tabla_sql(completo) + " SET TAGS ('bcp_dominio' = "
                              + _literal(a.get("dominio")) + ")")
            _log(contexto, ejecutor, direccion, activo, "dominio", "ok", "Dominio aplicado desde Collibra")
            conteo["ok"] += 1
        except Exception as exc:  # cualquier fallo queda en sync_log para reintento
            LOG.warning("Fallo al sincronizar %s: %s", activo, contexto.ocultar(exc))
            _log(contexto, ejecutor, direccion, activo, "dominio", "error", contexto.ocultar(exc)[:300])
            conteo["error"] += 1
    return conteo


def _tabla_sql(completo):
    return sqlutil.tabla(completo)


def _literal(valor):
    return sqlutil.literal(valor)


def _contratos_repo(contexto):
    carpeta = pathlib.Path(contexto.raiz) / "contratos"
    contratos = []
    for ruta in sorted(carpeta.glob("*.odcs.yaml")):
        contratos.append(parser.cargar_archivo(ruta)[0])
    return contratos

