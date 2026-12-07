"""Job de vigilancia: evalua los contratos vigentes del ambiente contra lo observado en sus tablas y guarda un
resultado por tabla y regla en la tabla de cumplimiento. Una alerta SQL avisa al Hub si algo incumple.

Las escrituras salen del historial Delta de cada tabla. Escribe con DataFrames (sin SQL de escritura a mano)."""

import argparse
import datetime
import logging
import os
import sys

LOG = logging.getLogger("estudio.vigilancia")
ESCRITURAS_SIMPLES = {"WRITE", "MERGE", "STREAMING UPDATE", "UPDATE", "DELETE", "TRUNCATE", "COPY INTO"}


def es_escritura(operacion):
    """Operaciones del historial Delta que cambian datos (incluye las de tipo ... AS SELECT)."""
    op = str(operacion or "").upper()
    return op in ESCRITURAS_SIMPLES or op.endswith("AS SELECT")


def _rutas(raiz):
    for ruta in (os.path.join(raiz, "app"), os.path.join(raiz, "app", "motor", "src")):
        if ruta not in sys.path:
            sys.path.insert(0, ruta)


def escrituras(spark, nombre, limite=60):
    """Marcas de tiempo (UTC) de las ultimas escrituras de una tabla Delta. Sin tabla o sin permiso: lista vacia."""
    from pyspark.sql import functions as F
    try:
        from delta.tables import DeltaTable
        filas = (DeltaTable.forName(spark, nombre).history(limite)
                 .select(F.col("timestamp").cast("double").alias("ts"), "operation").collect())
    except Exception as exc:  # tabla ausente o sin historial: queda como "sin escrituras"
        LOG.warning("Sin historial para %s (%s)", nombre.split(".")[-1], type(exc).__name__)
        return []
    return [datetime.datetime.fromtimestamp(f["ts"], tz=datetime.timezone.utc) for f in filas
            if es_escritura(f["operation"]) and f["ts"] is not None]


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raiz", required=True, help="Carpeta del bundle del Estudio en el workspace")
    ap.add_argument("--catalogo", required=True)
    ap.add_argument("--ambiente", default="dev")
    a = ap.parse_args(argv)
    _rutas(a.raiz)
    os.environ.setdefault("BCP_CATALOGO", a.catalogo)

    import yaml
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F
    from pyspark.sql import types as T

    from contratos import parser
    from contratos.contexto import Contexto
    from estudio_app import vigilancia

    spark = SparkSession.builder.getOrCreate()
    ctx = Contexto(os.path.join(a.raiz, "app", "motor"), a.ambiente)
    registro = (spark.table(ctx.tabla_gobierno("contratos"))
                .where((F.col("ambiente") == a.ambiente) & F.col("es_vigente"))
                .select("contrato_id", "version", "yaml").collect())
    ahora = datetime.datetime.now(datetime.timezone.utc)
    filas = []
    for fila in registro:
        datos = yaml.safe_load(fila["yaml"])
        modelo, _errores = parser.cargar_texto(fila["yaml"])
        esquema = modelo.esquema_para(ctx.ambiente_datos) or modelo.producto
        observadas = {}
        for t in datos.get("schema") or []:
            fisica = ctx.tabla_fisica(esquema, t.get("physicalName") or t.get("name"))
            observadas[t.get("name")] = escrituras(spark, fisica)
        for r in vigilancia.evaluar(datos, observadas, ahora):
            filas.append({**r, "ambiente": a.ambiente, "evaluado_en": ahora})
    campos = ("contrato_id", "version", "tabla", "regla", "esperado", "observado", "estado", "mensaje", "ambiente")
    esquema_df = T.StructType([T.StructField(n, T.StringType()) for n in campos]
                              + [T.StructField("evaluado_en", T.TimestampType())])
    columnas = [f.name for f in esquema_df.fields]
    df = spark.createDataFrame([tuple(f.get(c) for c in columnas) for f in filas], esquema_df)
    df.write.mode("append").option("mergeSchema", "true").saveAsTable(ctx.tabla_gobierno("cumplimiento"))
    incumple = [f for f in filas if f["estado"] == "incumple"]
    LOG.info("Contratos %d, resultados %d, incumplimientos %d", len(registro), len(filas), len(incumple))
    for f in incumple:
        LOG.info("INCUMPLE %s %s %s: %s", f["contrato_id"], f["tabla"], f["regla"], f["mensaje"])


if __name__ == "__main__":
    main()
