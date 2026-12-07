"""Job de publicacion: cuando una version aprobada ya esta desplegada en el ambiente, guarda la ficha del producto y
genera las salidas para Monte Carlo y para el Marketplace privado en el Volume del Estudio.

Lo dispara el Estudio (la app solo lee Unity Catalog; las escrituras pasan por este job)."""

import argparse
import datetime
import json
import logging
import os
import sys

LOG = logging.getLogger("estudio.publicar")


def _rutas(raiz):
    for ruta in (os.path.join(raiz, "app"), os.path.join(raiz, "app", "motor", "src")):
        if ruta not in sys.path:
            sys.path.insert(0, ruta)


def _escribir(ruta, texto):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(texto)
    return ruta


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raiz", required=True)
    ap.add_argument("--catalogo", required=True)
    ap.add_argument("--volumen", required=True, help="catalogo.esquema.volumen del Estudio")
    ap.add_argument("--ambiente", default="dev")
    ap.add_argument("--contrato", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--borrador", default="")
    ap.add_argument("--aprobaciones", default="[]", help="JSON con las aprobaciones del Estudio")
    ap.add_argument("--persona", default="")
    a = ap.parse_args(argv)
    _rutas(a.raiz)
    os.environ.setdefault("BCP_CATALOGO", a.catalogo)

    import yaml
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F
    from pyspark.sql import types as T

    from contratos.contexto import Contexto
    from estudio_app import salidas, vigilancia

    spark = SparkSession.builder.getOrCreate()
    ctx = Contexto(os.path.join(a.raiz, "app", "motor"), a.ambiente)
    filas = (spark.table(ctx.tabla_gobierno("contratos"))
             .where((F.col("contrato_id") == a.contrato) & (F.col("version") == a.version)
                    & (F.col("ambiente") == a.ambiente))
             .orderBy(F.col("vigente_desde").desc()).select("yaml").limit(1).collect())
    if not filas:
        raise SystemExit("La version " + a.version + " de " + a.contrato + " no esta desplegada en " + a.ambiente)
    contrato = yaml.safe_load(filas[0]["yaml"])
    estado = None
    if spark.catalog.tableExists(ctx.tabla_gobierno("cumplimiento")):
        ultimos = (spark.table(ctx.tabla_gobierno("cumplimiento"))
                   .where((F.col("contrato_id") == a.contrato) & (F.col("ambiente") == a.ambiente))
                   .orderBy(F.col("evaluado_en").desc()).limit(20).collect())
        if ultimos:
            corte = ultimos[0]["evaluado_en"]
            estado = vigilancia.resumen([r.asDict() for r in ultimos if r["evaluado_en"] == corte])
    ficha = salidas.ficha(contrato, a.ambiente, json.loads(a.aprobaciones or "[]"), estado)
    campos = ("contrato_id", "version", "ambiente", "titulo", "dominio", "responsable", "ficha_json", "borrador_id",
              "publicado_por")
    esquema = T.StructType([T.StructField(n, T.StringType()) for n in campos]
                           + [T.StructField("publicado_en", T.TimestampType())])
    fila = (a.contrato, a.version, a.ambiente, ficha["titulo"], ficha["dominio"], ficha["responsable"],
            json.dumps(ficha, ensure_ascii=False), a.borrador, a.persona, datetime.datetime.now(datetime.timezone.utc))
    spark.createDataFrame([fila], esquema).write.mode("append").saveAsTable(ctx.tabla_gobierno("fichas"))

    cat, esq, vol = a.volumen.split(".")
    raiz_vol = "/Volumes/" + cat + "/" + esq + "/" + vol
    esquema_logico = next((s.get("schema") for s in contrato.get("servers") or []
                           if s.get("environment") == ctx.ambiente_datos), contrato.get("dataProduct"))
    mc = _escribir(raiz_vol + "/salidas/montecarlo/" + a.contrato + "/" + a.version + ".yaml",
                   salidas.monitores_montecarlo(contrato, esquema_logico))
    mk = _escribir(raiz_vol + "/salidas/marketplace/" + a.contrato + "/" + a.version + ".json",
                   salidas.listing_marketplace(contrato))
    LOG.info("Ficha publicada %s v%s | %s | %s", a.contrato, a.version, mc.split("/salidas/")[1],
             mk.split("/salidas/")[1])


if __name__ == "__main__":
    main()
