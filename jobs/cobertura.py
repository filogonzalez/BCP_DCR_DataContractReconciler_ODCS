"""Punto de entrada del job semanal de cobertura.

Registra en bcp_gob_gobierno.cobertura qué tablas de los catálogos del ambiente tienen contrato.
Con --seco solo se resuelven nombres.
"""

import argparse
import json
import logging
import os
import sys

AMBIENTES = ("local", "dev", "pre")


def leer_argumentos(argv=None):
    parser = argparse.ArgumentParser(description="Registra la cobertura de contratos del ambiente.")
    parser.add_argument("--raiz", required=True, help="Raiz del repositorio en el workspace.")
    parser.add_argument("--ambiente", required=True, choices=AMBIENTES)
    parser.add_argument("--catalogo", required=False, default=None, help="Catalogo fisico de Unity Catalog. Se copia a BCP_CATALOGO antes de crear el Contexto.")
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
    if args.seco:
        datos = {
            "tarea": "cobertura",
            "ambiente": args.ambiente,
            "catalogo": getattr(contexto, "catalogo_logico", None),
        }
        sys.stdout.write(json.dumps(datos, ensure_ascii=False, sort_keys=True) + "\n")
        return 0

    from pyspark.sql import SparkSession
    from contratos import cobertura
    from contratos.adaptadores import SparkEjecutor

    ejecutor = SparkEjecutor(SparkSession.builder.getOrCreate())
    cobertura.registrar(contexto, ejecutor)
    logging.info("Cobertura registrada para el ambiente %s", args.ambiente)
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
        logging.error("El registro de cobertura falló. %s", texto_seguro(contexto, exc))
        return 1


if __name__ == "__main__":
    # En tareas de Python serverless, sys.exit(0) cuenta como excepcion: solo se sale con codigo distinto de cero.
    _codigo = main()
    if _codigo:
        sys.exit(_codigo)
