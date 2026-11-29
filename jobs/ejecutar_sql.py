"""Punto de entrada de los jobs de preparacion: ejecuta un archivo SQL del proyecto.

Lo usan setup_datos (gobierno y setup), consumidor_riesgo. El archivo se resuelve
contra --raiz y los placeholders se sustituyen en contratos.sqlrunner.
Con --seco solo se resuelven nombres y se revisa que el archivo exista.
"""

import argparse
import json
import logging
import os
import sys

AMBIENTES = ("local", "dev", "pre")


def leer_argumentos(argv=None):
    parser = argparse.ArgumentParser(description="Ejecuta un archivo SQL con el motor de contratos.")
    parser.add_argument("--raiz", required=True, help="Raiz del repositorio en el workspace.")
    parser.add_argument("--ambiente", required=True, choices=AMBIENTES)
    parser.add_argument("--catalogo", required=False, default=None, help="Catalogo fisico de Unity Catalog. Se copia a BCP_CATALOGO antes de crear el Contexto.")
    parser.add_argument("--archivo", required=True, help="Ruta del SQL, relativa a --raiz.")
    parser.add_argument("--seco", action="store_true", help="Solo resuelve nombres, sin Spark.")
    return parser.parse_args(argv)


def preparar_ruta(raiz):
    sys.path.insert(0, os.path.join(os.path.abspath(raiz), "src"))


def crear_contexto(args):
    from contratos.contexto import Contexto

    if args.catalogo:
        os.environ["BCP_CATALOGO"] = args.catalogo
    return Contexto(raiz=args.raiz, ambiente=args.ambiente, permitir_sin_entorno=args.seco)


def texto_seguro(contexto, exc):
    if contexto is None:
        return "Revise la configuración del ambiente (BCP_CATALOGO y ambientes.yaml)."
    return contexto.ocultar(str(exc))


def ejecutar(args, contexto):
    existe = os.path.isfile(os.path.join(os.path.abspath(args.raiz), args.archivo))
    if args.seco:
        datos = {
            "tarea": "ejecutar_sql",
            "ambiente": args.ambiente,
            "archivo": args.archivo,
            "archivo_existe": existe,
            "catalogo": getattr(contexto, "catalogo_logico", None),
        }
        sys.stdout.write(json.dumps(datos, ensure_ascii=False, sort_keys=True) + "\n")
        return 0 if existe else 2

    from pyspark.sql import SparkSession
    from contratos import sqlrunner
    from contratos.adaptadores import SparkEjecutor

    ejecutor = SparkEjecutor(SparkSession.builder.getOrCreate())
    sqlrunner.ejecutar_archivo(contexto, ejecutor, args.archivo)
    logging.info("Archivo SQL ejecutado: %s", args.archivo)
    return 0


def main(argv=None):
    args = leer_argumentos(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(levelname)s %(message)s")
    preparar_ruta(args.raiz)
    contexto = None
    try:
        contexto = crear_contexto(args)
        return ejecutar(args, contexto)
    except Exception as exc:
        logging.error("La ejecución del SQL falló. %s", texto_seguro(contexto, exc))
        return 1


if __name__ == "__main__":
    # En tareas de Python serverless, sys.exit(0) cuenta como excepcion: solo se sale con codigo distinto de cero.
    _codigo = main()
    if _codigo:
        sys.exit(_codigo)
