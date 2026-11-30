"""CLI: python -m contratos <comando>. Codigos de salida: 0 aprobable o correcto, 1 bloqueado, 2 error."""

import argparse
import datetime
import json
import logging
import os
import pathlib
import sys

import yaml

from contratos import MOTOR_VERSION, cobertura, collibra, evidencia, generador, genie, informe, motor, parser
from contratos import politica, registro, sqlrunner
from contratos.adaptadores import falsos
from contratos.aplicar import aplicar, planificar, resumen
from contratos.contexto import AMBIENTES, Contexto, ErrorConfiguracion, cargar_config
from contratos.modelo import ErrorContrato

CODIGO_APROBABLE = 0
CODIGO_BLOQUEADO = 1
CODIGO_ERROR = 2


class ErrorUso(RuntimeError):
    """Argumentos o modo de ejecucion no permitidos."""


def _salida(texto):
    sys.stdout.write(texto)


def _error(texto):
    sys.stderr.write(texto.rstrip("\n") + "\n")


def _parser():
    p = argparse.ArgumentParser(prog="contratos", description="Control de contratos de datos")
    p.add_argument("--raiz", default=os.getcwd(), help="Raiz del repositorio")
    p.add_argument("--ambiente", default="dev", choices=AMBIENTES)
    p.add_argument("--sin-databricks", action="store_true", help="Modo offline con fakes")
    p.add_argument("--politicas", default=None, help="Carpeta de politicas (por defecto politicas/)")
    p.add_argument("--config", default=None, help="Configuracion alternativa (por defecto config/ambientes.yaml)")
    # Las opciones globales tambien se aceptan despues del subcomando (como las usa el CI).
    comunes = argparse.ArgumentParser(add_help=False)
    comunes.add_argument("--config", default=argparse.SUPPRESS)
    comunes.add_argument("--raiz", default=argparse.SUPPRESS)
    comunes.add_argument("--ambiente", default=argparse.SUPPRESS, choices=AMBIENTES)
    comunes.add_argument("--sin-databricks", action="store_true", default=argparse.SUPPRESS)
    comunes.add_argument("--politicas", default=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="comando", required=True)
    _add_parser = sub.add_parser

    def _con_comunes(nombre, **kwargs):
        kwargs.setdefault("parents", [comunes])
        return _add_parser(nombre, **kwargs)

    sub.add_parser = _con_comunes

    imp = sub.add_parser("importar")
    imp.add_argument("--tabla", nargs="+", required=True)
    imp.add_argument("--producto", required=True)
    imp.add_argument("--salida", required=True)
    imp.add_argument("--tableinfo-json", default=None)

    com = sub.add_parser("completar")
    com.add_argument("contrato")
    com.add_argument("--desde", choices=["collibra"], required=True)
    com.add_argument("--escribir", action="store_true")

    val = sub.add_parser("validar")
    val.add_argument("--base-ref", required=True)
    val.add_argument("--head-ref", required=True)
    val.add_argument("--contrato", nargs="*", default=None)
    val.add_argument("--registrar-evidencia", action="store_true")
    val.add_argument("--pr", type=int, default=None)
    val.add_argument("--sha", default=None)
    val.add_argument("--repositorio", default=None)
    val.add_argument("--salida-md", default=None)
    val.add_argument("--salida-json", default=None)
    val.add_argument("--escenario", default=None,
                     help="Solo con --sin-databricks: carpeta con uc.json, linaje.json e ia.json")

    gen = sub.add_parser("generar")
    gen.add_argument("--salida", default="resources/generados")

    apl = sub.add_parser("aplicar")
    apl.add_argument("--plan", action="store_true")
    apl.add_argument("--salida-json", default=None)

    anx = sub.add_parser("anexar-plan")
    anx.add_argument("--informe", required=True)
    anx.add_argument("--plan-bundle", default=None)
    anx.add_argument("--plan-uc", default=None)

    reg = sub.add_parser("registrar")
    reg.add_argument("--sha", required=True)
    reg.add_argument("--pr", type=int, default=None)
    reg.add_argument("--run-ids", nargs="*", type=int, default=[])

    sub.add_parser("cobertura")

    col = sub.add_parser("collibra-sync")
    col.add_argument("--direccion", required=True, choices=["uc_a_collibra", "collibra_a_uc"])

    sql = sub.add_parser("sql")
    sql.add_argument("--archivo", required=True)
    return p


def _contexto(args):
    """Contexto del ambiente. Con --escenario y sin --config se usa la configuracion de pruebas (catalogo neutro)."""
    raiz = pathlib.Path(args.raiz)
    ruta = args.config
    if ruta is None and getattr(args, "escenario", None):
        ruta = raiz / "tests" / "escenarios" / "config_pruebas.yaml"
    config = cargar_config(raiz, ruta) if ruta else None
    return Contexto(raiz, args.ambiente, config=config, permitir_sin_entorno=args.sin_databricks)


def _ocultar(contexto, exc):
    """Mensaje de error sin nombres fisicos (el catalogo fisico no se muestra)."""
    texto = str(exc)
    return texto if contexto is None else contexto.ocultar(texto)


def _ejecutor(args):
    """Ejecutor real (SQL Warehouse) o None en modo offline."""
    if args.sin_databricks:
        return None
    from contratos.adaptadores.ejecutor import WarehouseEjecutor
    from databricks.sdk import WorkspaceClient
    warehouse = os.environ.get("DATABRICKS_WAREHOUSE_ID")
    if not warehouse:
        raise ErrorUso("Falta la variable DATABRICKS_WAREHOUSE_ID")
    return WarehouseEjecutor(WorkspaceClient(), warehouse)


def _requiere_databricks(ejecutor, comando):
    if ejecutor is None:
        raise ErrorUso("El comando " + comando + " requiere Databricks; quite --sin-databricks")


def _carpeta(raiz, ref):
    """En modo offline, un ref es una carpeta con contratos/ (ruta absoluta o relativa a la raiz)."""
    ruta = pathlib.Path(ref)
    return ruta if ruta.is_absolute() else pathlib.Path(raiz) / ruta


def _politicas(args, raiz):
    carpeta = pathlib.Path(args.politicas) if args.politicas else pathlib.Path(raiz) / "politicas"
    return politica.cargar_politicas(carpeta)


def _contratos_activos(raiz):
    carpeta = pathlib.Path(raiz) / "contratos"
    return [parser.cargar_archivo(r)[0] for r in sorted(carpeta.glob("*.odcs.yaml"))]


def _cmd_validar(args, contexto):
    raiz = pathlib.Path(args.raiz)
    politicas = _politicas(args, raiz)
    ejecutor = _ejecutor(args)
    if args.sin_databricks:
        git = falsos.GitCarpetas({args.base_ref: _carpeta(raiz, args.base_ref),
                                  args.head_ref: _carpeta(raiz, args.head_ref)})
        fixture = falsos.cargar_fixture(args.escenario) if args.escenario else None
        uc = fixture["catalogo"] if fixture else None
        linaje = fixture["linaje"] if fixture else None
        grupos = fixture["grupos"] if fixture else None
        ia = fixture["ia"] if fixture else None
    else:
        from contratos.adaptadores import git as git_mod
        from contratos.adaptadores.catalogo import CatalogoUC
        from contratos.adaptadores.grupos import Grupos
        from contratos.adaptadores.ia import IA
        from contratos.adaptadores.linaje import Linaje
        from databricks.sdk import WorkspaceClient
        git = git_mod.GitCLI(raiz)
        uc = CatalogoUC(ejecutor)
        cliente = WorkspaceClient()
        linaje = Linaje(ejecutor, cliente=cliente)
        grupos = Grupos(cliente)
        ia = IA(ejecutor) if contexto.ia.get("duplicados_habilitado", True) else None
    hoy = datetime.date.today()
    resultados = motor.validar(contexto, git, args.base_ref, args.head_ref, politicas, uc=uc, linaje=linaje,
                               grupos=grupos, ia=ia, contratos=args.contrato, hoy=hoy)
    meta = {
        "origen": "pr" if args.pr else "local",
        "repositorio": args.repositorio,
        "pr": args.pr,
        "sha": args.sha,
        "ambiente": contexto.ambiente,
        "base_ref": args.base_ref,
        "head_ref": args.head_ref,
        "politica_version": politicas.aprobacion.get("version"),
        "motor_version": MOTOR_VERSION,
    }
    eid = motor.identificador(meta)
    fuera = motor.fuera_de_contrato(git.archivos_cambiados(args.base_ref, args.head_ref), resultados, politicas)
    texto = informe.markdown(resultados, eid, args.sha, fuera)
    datos = motor.evidencia(resultados, meta, fuera)
    if args.salida_md:
        pathlib.Path(args.salida_md).write_text(texto, encoding="utf-8")
    else:
        _salida(texto)
    if args.salida_json:
        pathlib.Path(args.salida_json).write_text(informe.evidencia_json(datos), encoding="utf-8")
    if args.registrar_evidencia:
        if ejecutor is None:
            logging.getLogger("contratos").warning("Modo sin Databricks: la evidencia no se registra")
        else:
            evidencia.escribir_ejecucion(contexto, ejecutor, datos)
    global_resultado, _nivel = motor.resumen(resultados, fuera)
    return CODIGO_BLOQUEADO if global_resultado == "BLOQUEADO" else CODIGO_APROBABLE


def _cmd_generar(args, contexto):
    salida = pathlib.Path(args.raiz) / args.salida
    escritos = generador.generar(_contratos_activos(args.raiz), salida, contexto.zona_horaria)
    espacio = genie.generar(args.raiz, salida)
    if espacio is not None:
        escritos.append(espacio)
    for ruta in escritos:
        _salida(str(ruta) + "\n")
    return CODIGO_APROBABLE


def _cmd_aplicar(args, contexto):
    ejecutor = _ejecutor(args)
    contratos = _contratos_activos(args.raiz)
    if args.plan:
        if ejecutor is None:
            catalogo, grupos = None, None
        else:
            from contratos.adaptadores.catalogo import CatalogoUC
            from contratos.adaptadores.grupos import Grupos
            from databricks.sdk import WorkspaceClient
            catalogo, grupos = CatalogoUC(ejecutor), Grupos(WorkspaceClient())
        plan = planificar(contexto, contratos, catalogo=catalogo, grupos=grupos)
        datos = plan.a_dict()
        datos["sentencias"] = [contexto.ocultar(s) for s in datos["sentencias"]]
        datos["advertencias"] = [contexto.ocultar(a) for a in datos["advertencias"]]
        datos["resumen"] = resumen(plan)
        texto = json.dumps(datos, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
        if args.salida_json:
            pathlib.Path(args.salida_json).write_text(texto, encoding="utf-8")
        _salida("Plan " + contexto.ambiente + ": " + datos["resumen"] + "\n")
        return CODIGO_APROBABLE
    _requiere_databricks(ejecutor, "aplicar")
    from contratos.adaptadores.catalogo import CatalogoUC
    from contratos.adaptadores.grupos import Grupos
    from databricks.sdk import WorkspaceClient
    plan = planificar(contexto, contratos, catalogo=CatalogoUC(ejecutor), grupos=Grupos(WorkspaceClient()))
    n = aplicar(plan, ejecutor)
    _salida("Aplicadas " + str(n) + " sentencias en " + contexto.ambiente + "\n")
    return CODIGO_APROBABLE


def _cmd_anexar(args):
    texto = pathlib.Path(args.informe).read_text(encoding="utf-8")
    bundle = json.loads(pathlib.Path(args.plan_bundle).read_text(encoding="utf-8")) if args.plan_bundle else None
    uc = json.loads(pathlib.Path(args.plan_uc).read_text(encoding="utf-8")) if args.plan_uc else None
    pathlib.Path(args.informe).write_text(informe.anexar_plan(texto, bundle, uc), encoding="utf-8")
    return CODIGO_APROBABLE


def _cmd_registrar(args, contexto):
    ejecutor = _ejecutor(args)
    _requiere_databricks(ejecutor, "registrar")
    raiz = pathlib.Path(args.raiz)
    pares = []
    for ruta in sorted((raiz / "contratos").glob("*.odcs.yaml")):
        texto = ruta.read_text(encoding="utf-8")
        pares.append((parser.cargar_texto(texto)[0], texto))
    excepciones = politica.cargar_politicas(raiz / "politicas").excepciones
    n = registro.registrar(contexto, ejecutor, pares, args.sha, args.pr, args.run_ids, excepciones)
    _salida("Registrados " + str(n) + " contratos\n")
    return CODIGO_APROBABLE


def _cmd_completar(args, contexto):
    ejecutor = _ejecutor(args)
    _requiere_databricks(ejecutor, "completar")
    ruta = pathlib.Path(args.contrato)
    if not ruta.is_file():
        ruta = pathlib.Path(args.raiz) / "contratos" / (args.contrato + ".odcs.yaml")
    crudo = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    producto = crudo.get("dataProduct")
    activos = ejecutor.ejecutar("SELECT * FROM IDENTIFIER(:tabla) WHERE producto = :p",
                                {"tabla": contexto.tabla_collibra("activos_negocio"), "p": producto})
    propuestos, faltantes = collibra.completar(crudo, activos)
    for clave in sorted(propuestos):
        _salida("propuesto " + clave + ": " + str(propuestos[clave]) + "\n")
    for clave in faltantes:
        _salida("faltante " + clave + "\n")
    if args.escribir and propuestos:
        collibra.aplicar_propuestas(ruta, propuestos)
    return CODIGO_APROBABLE


def _cmd_importar(args, contexto):
    tablas = []
    if args.tableinfo_json:
        datos = json.loads(pathlib.Path(args.tableinfo_json).read_text(encoding="utf-8"))
        for info in datos:
            tablas.append(info)
    else:
        ejecutor = _ejecutor(args)
        _requiere_databricks(ejecutor, "importar")
        from databricks.sdk import WorkspaceClient
        cliente = WorkspaceClient()
        for nombre in args.tabla:
            esquema_logico, _punto, tabla = nombre.partition(".")
            info = cliente.tables.get(contexto.tabla_fisica(esquema_logico, tabla))
            tablas.append({"full_name": info.full_name, "comment": info.comment,
                           "columns": [{"name": c.name, "type_text": c.type_text, "comment": c.comment,
                                        "nullable": c.nullable} for c in (info.columns or [])]})
    schema = []
    for info in tablas:
        nombre = str(info["full_name"]).split(".")[-1]
        props = [{"property": "bcp.modulo", "value": ""}]
        cols = []
        for c in info.get("columns") or []:
            col = {"name": c["name"], "physicalType": c.get("type_text"), "logicalType": "string",
                   "description": c.get("comment") or ""}
            cols.append(col)
        schema.append({"name": nombre, "physicalName": nombre, "logicalType": "object",
                       "description": info.get("comment") or "", "customProperties": props, "properties": cols})
    contrato = {"apiVersion": "v3.1.0", "kind": "DataContract", "id": args.producto, "name": args.producto,
                "version": "0.1.0", "status": "draft", "dataProduct": args.producto, "schema": schema}
    pathlib.Path(args.salida).write_text(yaml.safe_dump(contrato, sort_keys=False, allow_unicode=True, width=120),
                                         encoding="utf-8")
    return CODIGO_APROBABLE


def _cmd_cobertura(args, contexto):
    ejecutor = _ejecutor(args)
    _requiere_databricks(ejecutor, "cobertura")
    filas = cobertura.registrar(contexto, ejecutor)
    _salida("Cobertura escrita: " + str(len(filas)) + " tablas\n")
    return CODIGO_APROBABLE


def _cmd_collibra(args, contexto):
    ejecutor = _ejecutor(args)
    _requiere_databricks(ejecutor, "collibra-sync")
    conteo = collibra.sincronizar(contexto, ejecutor, args.direccion)
    _salida("Sincronizacion " + args.direccion + ": " + json.dumps(conteo, sort_keys=True) + "\n")
    return CODIGO_APROBABLE


def _cmd_sql(args, contexto):
    ejecutor = _ejecutor(args)
    _requiere_databricks(ejecutor, "sql")
    n = sqlrunner.ejecutar_archivo(contexto, ejecutor, args.archivo)
    _salida("Ejecutadas " + str(n) + " sentencias de " + args.archivo + "\n")
    return CODIGO_APROBABLE


def main(argv=None):
    """Punto de entrada reutilizable (el notebook lo llama en proceso). Devuelve el codigo de salida."""
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    args = _parser().parse_args(argv)
    contexto = None
    try:
        contexto = _contexto(args)
        if args.comando == "validar":
            return _cmd_validar(args, contexto)
        if args.comando == "generar":
            return _cmd_generar(args, contexto)
        if args.comando == "aplicar":
            return _cmd_aplicar(args, contexto)
        if args.comando == "anexar-plan":
            return _cmd_anexar(args)
        if args.comando == "registrar":
            return _cmd_registrar(args, contexto)
        if args.comando == "completar":
            return _cmd_completar(args, contexto)
        if args.comando == "importar":
            return _cmd_importar(args, contexto)
        if args.comando == "cobertura":
            return _cmd_cobertura(args, contexto)
        if args.comando == "collibra-sync":
            return _cmd_collibra(args, contexto)
        if args.comando == "sql":
            return _cmd_sql(args, contexto)
        raise ErrorUso("Comando desconocido: " + str(args.comando))
    except (ErrorUso, ErrorConfiguracion, ErrorContrato, politica.ErrorPolitica, sqlrunner.ErrorSQLArchivo,
            OSError, ValueError, KeyError, yaml.YAMLError) as exc:
        _error("Error: " + _ocultar(contexto, exc))
        return CODIGO_ERROR
    except Exception as exc:  # cualquier fallo inesperado sale con codigo 2, sin traza en la salida
        _error("Error inesperado: " + exc.__class__.__name__ + ": " + _ocultar(contexto, exc))
        return CODIGO_ERROR
