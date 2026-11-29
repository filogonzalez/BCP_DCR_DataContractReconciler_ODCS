"""Genera las carpetas de escenarios a partir del contrato v1.3.0. Ejecutar desde la raiz del repo.

Cada escenario: base/ (como en main), cambio/ (como en el PR), uc.json, linaje.json, ia.json, esperado.json.
En modo sin Databricks, el registro de contratos es base/contratos/.
"""
import copy
import json
import pathlib
import shutil
import sys

import yaml

RAIZ = pathlib.Path(__file__).resolve().parents[2]
DESTINO = RAIZ / "tests" / "escenarios"
sys.path.insert(0, str(RAIZ / "src"))

from contratos.contexto import Contexto, cargar_config  # noqa: E402

# Nombres fisicos de los fixtures salen de la configuracion de pruebas (catalogo neutro, prefijos del ambiente).
CTX = Contexto(RAIZ, "dev", config=cargar_config(RAIZ, DESTINO / "config_pruebas.yaml"))


def N(completo_logico):
    """esquema.tabla logico -> nombre fisico del ambiente dev de pruebas."""
    esquema, tabla = completo_logico.split(".")
    return CTX.tabla_fisica(esquema, tabla)


def cargar(ruta):
    return yaml.safe_load((RAIZ / ruta).read_text(encoding="utf-8"))


def volcar(obj, ruta):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(yaml.safe_dump(obj, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")


def cp(prop, valor):
    return {"property": prop, "value": valor}


def columna(nombre, tipo, logico, descripcion, clasificacion, **extra):
    c = {"name": nombre, "physicalType": tipo, "logicalType": logico, "description": descripcion}
    if clasificacion is not None:
        c["classification"] = clasificacion
    c.update(extra)
    return c


def tabla(nombre, descripcion, modulo, frecuencia, horario, insumos, referencias, columnas, calidad):
    props = [cp("bcp.modulo", modulo), cp("bcp.frecuencia", frecuencia)]
    if horario:
        props.append(cp("bcp.horario", horario))
    props.append(cp("bcp.insumos", insumos))
    if referencias:
        props.append(cp("bcp.referencias", referencias))
    producto = "cuentas_saldos" if modulo != "tarjetas" else "tarjetas_consumos"
    props.append(cp("bcp.transformacion", f"transformaciones/{producto}/{nombre}.sql"))
    return {"name": nombre, "physicalName": nombre, "logicalType": "object", "description": descripcion,
            "customProperties": props, "properties": columnas, "quality": calidad}


def calidad(desc, query):
    return {"type": "sql", "description": desc, "query": query, "mustBe": 0}


def buscar(contrato, nombre):
    return next(t for t in contrato["schema"] if t["name"] == nombre)


def fijar(t, prop, valor):
    for p in t["customProperties"]:
        if p["property"] == prop:
            p["value"] = valor
            return
    t["customProperties"].append(cp(prop, valor))


def quitar(t, prop):
    t["customProperties"] = [p for p in t["customProperties"] if p["property"] != prop]


v13 = cargar("contratos/cuentas_saldos.odcs.yaml")

v14 = copy.deepcopy(v13)
v14["version"] = "1.4.0"
v14["schema"].append(tabla(
    "saldo_prom_mensual", "Saldo promedio del mes por cuenta.", "ahorros", "mensual", "07:00",
    ["cuentas_saldos.saldo_diario"], [],
    [columna("mes", "DATE", "date", "Primer dia del mes.", "interno", required=True, primaryKey=True, primaryKeyPosition=1),
     columna("cuenta_id", "STRING", "string", "Identificador interno de la cuenta.", "confidencial", required=True, primaryKey=True, primaryKeyPosition=2),
     columna("saldo_promedio", "DECIMAL(18,2)", "number", "Promedio de los saldos de cierre del mes.", "confidencial")],
    [calidad("Sin saldos promedio nulos", "SELECT COUNT(*) FROM ${object} WHERE saldo_promedio IS NULL")]))


def v15_con(cambio):
    c = copy.deepcopy(v14)
    c["version"] = "1.5.0"
    cambio(c)
    return c


def b1(c):
    t = buscar(c, "saldo_diario")
    fijar(t, "bcp.frecuencia", "cada_4_horas")
    quitar(t, "bcp.horario")


def b2(c):
    b1(c)
    t = buscar(c, "saldo_diario")
    fijar(t, "bcp.insumos", ["core.movimiento_intradia"])
    fijar(t, "bcp.transformacion", "transformaciones/cuentas_saldos/saldo_diario_intradia.sql")


def email(c):
    buscar(c, "saldo_diario")["properties"].append(
        columna("email_titular", "STRING", "string", "Correo electronico del titular de la cuenta.", "interno"))


def dup_det(c):
    base = buscar(c, "saldo_diario")
    c["schema"].append(tabla(
        "saldos_cierre_cuenta", "Saldo de cierre diario de cada cuenta.", "ahorros", "diaria", "06:15",
        ["core.movimiento_core"], ["core.cuentas"], copy.deepcopy(base["properties"]),
        [calidad("Sin saldos nulos", "SELECT COUNT(*) FROM ${object} WHERE saldo_cierre IS NULL")]))


def dup_gris(c):
    c["schema"].append(tabla(
        "posicion_cuentas_dia", "Posicion de saldos al cierre del dia por cuenta.", "ahorros", "diaria", "06:20",
        ["core.movimiento_core"], ["core.cuentas"],
        [columna("dia_proceso", "DATE", "date", "Dia de proceso.", "interno"),
         columna("nro_cuenta", "STRING", "string", "Numero interno de cuenta.", "confidencial"),
         columna("monto_final", "DECIMAL(18,2)", "number", "Monto al final del dia.", "confidencial"),
         columna("tipo_moneda", "STRING", "string", "Moneda.", "interno"),
         columna("oficina_codigo", "STRING", "string", "Codigo de oficina.", "interno"),
         columna("origen", "STRING", "string", "Sistema de origen.", "interno")],
        [calidad("Sin montos nulos", "SELECT COUNT(*) FROM ${object} WHERE monto_final IS NULL")]))


tarjetas = {
    "apiVersion": "v3.1.0", "kind": "DataContract", "id": "tarjetas_consumos", "name": "Consumos de tarjetas",
    "version": "1.0.0", "status": "active", "tenant": "BCP", "domain": "banca_personas", "dataProduct": "tarjetas_consumos",
    "description": {"purpose": "Consumos diarios de tarjetas por titular y por comercio, para analitica comercial.",
                    "usage": "Analitica comercial y de riesgos.", "limitations": "El nombre del titular esta enmascarado."},
    "team": {"name": "Equipo Tarjetas", "members": [{"username": "equipo.tarjetas", "role": "owner"},
                                                     {"username": "steward.banca_personas", "role": "steward"}]},
    "servers": [{"server": "dev", "type": "databricks", "environment": "dev", "catalog": "bcp_dev", "schema": "tarjetas_consumos"},
                {"server": "pre", "type": "databricks", "environment": "pre", "catalog": "bcp_pre", "schema": "tarjetas_consumos"}],
    "slaProperties": [{"property": "availability", "value": 99.0, "unit": "percent"}],
    "customProperties": [cp("bcp.grupo_lectura", "gr_tarjetas_consumos_lectura"), cp("bcp.slo_disponibilidad", "99.0"),
                         cp("bcp.usos_permitidos", ["analitica_comercial"]), cp("bcp.consumidores", ["marketing", "riesgo"])],
    "schema": [
        tabla("consumo_diario", "Consumo diario por tarjeta y titular.", "tarjetas", "diaria", "07:00",
              ["core.consumos_tarjeta"], [],
              [columna("fecha", "DATE", "date", "Fecha del consumo.", "interno", required=True, primaryKey=True, primaryKeyPosition=1),
               columna("tarjeta_id", "STRING", "string", "Identificador interno de la tarjeta.", "confidencial", required=True, primaryKey=True, primaryKeyPosition=2),
               columna("cliente_id", "STRING", "string", "Identificador interno del cliente.", "confidencial"),
               columna("nombre_titular", "STRING", "string", "Nombre del titular, enmascarado.", "restringido",
                       customProperties=[cp("bcp.dato_personal", True), cp("bcp.mascara", "parcial")]),
               columna("total_consumo", "DECIMAL(18,2)", "number", "Suma de consumos del dia.", "confidencial"),
               columna("num_consumos", "BIGINT", "integer", "Numero de consumos del dia.", "interno")],
              [calidad("Sin consumos negativos", "SELECT COUNT(*) FROM ${object} WHERE total_consumo < 0")]),
        tabla("consumo_por_comercio", "Consumo diario por rubro y comercio.", "tarjetas", "diaria", "07:30",
              ["core.consumos_tarjeta"], [],
              [columna("fecha", "DATE", "date", "Fecha del consumo.", "interno", required=True),
               columna("rubro", "STRING", "string", "Rubro del comercio.", "interno"),
               columna("comercio", "STRING", "string", "Nombre del comercio.", "interno"),
               columna("total_consumo", "DECIMAL(18,2)", "number", "Suma de consumos.", "interno"),
               columna("num_consumos", "BIGINT", "integer", "Numero de consumos.", "interno")],
              [calidad("Sin rubros vacios", "SELECT COUNT(*) FROM ${object} WHERE rubro IS NULL")])]}

UC = {
    "catalogo": CTX.catalogo,
    "tablas": {
        N("core.agencias"): {"etiquetas": {"bcp_frecuencia": "mensual"}},
        N("core.clientes"): {"etiquetas": {"bcp_frecuencia": "diaria"}},
        N("core.cuentas"): {"etiquetas": {"bcp_frecuencia": "diaria"}},
        N("core.movimiento_core"): {"etiquetas": {"bcp_frecuencia": "diaria"}},
        N("core.movimiento_intradia"): {"etiquetas": {"bcp_frecuencia": "horaria"}},
        N("core.consumos_tarjeta"): {"etiquetas": {"bcp_frecuencia": "diaria"}},
        N("cuentas_saldos.saldo_diario"): {"etiquetas": {"producto": "cuentas_saldos"}},
        N("cuentas_saldos.movimiento_diario"): {"etiquetas": {"producto": "cuentas_saldos"}},
        N("riesgo.exposicion_diaria"): {"etiquetas": {}},
    },
    "grupos": ["gr_cuentas_saldos_lectura", "gr_tarjetas_consumos_lectura", "gr_datos_sensibles"],
    "clasificacion_detectada": {N("cuentas_saldos.saldo_diario") + ".cuenta_id": "class.bank_account_number"},
}
UC_CON_PROM = copy.deepcopy(UC)
UC_CON_PROM["tablas"][N("cuentas_saldos.saldo_prom_mensual")] = {"etiquetas": {"producto": "cuentas_saldos"}}

SD = N("cuentas_saldos.saldo_diario")
LINAJE = [
    {"source_table_full_name": SD, "target_table_full_name": N("riesgo.exposicion_diaria"),
     "entity_type": "JOB", "entity_id": "101", "entity_nombre": "[dev] consumidor_riesgo"},
    {"source_table_full_name": SD, "target_table_full_name": None,
     "entity_type": "DASHBOARD_V3", "entity_id": "01f0saldosagencia", "entity_nombre": "Saldos por agencia"},
    {"source_table_full_name": SD, "target_table_full_name": N("cuentas_saldos.saldo_prom_mensual"),
     "entity_type": "JOB", "entity_id": "102", "entity_nombre": "[dev] cuentas_saldos · saldo_prom_mensual"},
    {"source_table_full_name": SD, "target_table_full_name": CTX.tabla_gobierno("calidad_resultados"),
     "entity_type": "JOB", "entity_id": "103", "entity_nombre": "ruido: gobierno"},
    {"source_table_full_name": SD, "target_table_full_name": None,
     "entity_type": "DBSQL_QUERY", "entity_id": "q-ci", "entity_nombre": "ruido: consulta del CI"},
    {"source_table_full_name": SD, "target_table_full_name": SD,
     "entity_type": "NOTEBOOK", "entity_id": "n1", "entity_nombre": "ruido: la misma tabla"},
]

ESCENARIOS = {
    "a_tabla_nueva": (v13, [v14], UC, {"resultado": "APROBABLE", "nivel": "NIVEL_1", "codigos": [], "dependientes": 0,
                                       "disparadores_incluye": ["cambio_aditivo"], "disparadores_excluye": ["cambio_incompatible", "dependientes_afectados"], "evidencia_ia": False}),
    "b1_frecuencia_bloqueada": (v14, [v15_con(b1)], UC_CON_PROM, {"resultado": "BLOQUEADO", "nivel": "BLOQUEADO", "codigos": ["B03"], "dependientes": 3,
                                       "disparadores_incluye": ["cambia.frecuencia"], "disparadores_excluye": [], "evidencia_ia": False}),
    "b2_insumo_intradia": (v14, [v15_con(b2)], UC_CON_PROM, {"resultado": "APROBABLE", "nivel": "NIVEL_2", "codigos": [], "dependientes": 3,
                                       "disparadores_incluye": ["cambia.frecuencia", "cambia.insumos", "dependientes_afectados"], "disparadores_excluye": ["cambio_incompatible"], "evidencia_ia": False}),
    "seguridad_email": (v14, [v15_con(email)], UC_CON_PROM, {"resultado": "BLOQUEADO", "nivel": "BLOQUEADO", "codigos": ["B04"], "dependientes": 3,
                                       "disparadores_incluye": ["cambio_aditivo"], "disparadores_excluye": [], "evidencia_ia": False}),
    "duplicado_deterministico": (v14, [v15_con(dup_det)], UC_CON_PROM, {"resultado": "APROBABLE", "nivel": "NIVEL_3", "codigos": [], "dependientes": 0,
                                       "disparadores_incluye": ["cambio_aditivo", "posible_duplicado"], "disparadores_excluye": [], "evidencia_ia": False}),
    "duplicado_zona_gris": (v14, [v15_con(dup_gris)], UC_CON_PROM, {"resultado": "APROBABLE", "nivel": "NIVEL_1", "codigos": [], "dependientes": 0,
                                       "disparadores_incluye": ["cambio_aditivo"], "disparadores_excluye": ["posible_duplicado"], "evidencia_ia": True}),
    "onboarding_tarjetas": (v14, [v14, tarjetas], UC_CON_PROM, {"resultado": "APROBABLE", "nivel": "NIVEL_3", "codigos": [], "dependientes": 0,
                                       "disparadores_incluye": ["publica_a_nuevos_consumidores"], "disparadores_excluye": ["cambio_incompatible"], "evidencia_ia": False}),
}

for nombre, (base, cambios, uc, esperado) in ESCENARIOS.items():
    carpeta = DESTINO / nombre
    if carpeta.exists():
        shutil.rmtree(carpeta)
    volcar(base, carpeta / "base" / "contratos" / f"{base['id']}.odcs.yaml")
    for archivo in (RAIZ / "politicas").glob("*.yaml"):
        destino = carpeta / "base" / "politicas" / archivo.name
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(archivo, destino)
    for c in cambios:
        volcar(c, carpeta / "cambio" / "contratos" / f"{c['id']}.odcs.yaml")
    (carpeta / "uc.json").write_text(json.dumps(uc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (carpeta / "linaje.json").write_text(json.dumps(LINAJE, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (carpeta / "ia.json").write_text(json.dumps({"ai_similarity": 0.91}, indent=2) + "\n", encoding="utf-8")
    (carpeta / "esperado.json").write_text(json.dumps(esperado, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    sys.stdout.write(f"{nombre}: ok\n")
