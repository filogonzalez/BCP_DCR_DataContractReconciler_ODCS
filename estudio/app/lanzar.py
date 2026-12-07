"""Arranca el Estudio: aplica las migraciones de Lakebase con el service principal de la app (asi crea y es dueno
del esquema estudio) y luego inicia Streamlit en el puerto que asigna Databricks Apps (DATABRICKS_APP_PORT).
El comando de app.yaml no pasa por una shell, por eso el puerto se resuelve aqui."""

import logging
import os
import sys

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    log = logging.getLogger("estudio.lanzar")
    log.info("Variables de Lakebase presentes: %s", ", ".join(sorted(k for k in os.environ if k.startswith(("PG", "LAKEBASE")))) or "ninguna")

    def _forma(valor):
        """Forma de un valor de configuracion, sin mostrarlo."""
        if valor is None:
            return "ausente"
        if valor == "":
            return "vacio"
        if valor.isdigit():
            return "numero"
        if valor.startswith("/"):
            return "ruta con %d segmentos" % len([p for p in valor.split("/") if p])
        return "texto con %d puntos" % valor.count(".")

    for clave in ("DATABRICKS_WAREHOUSE_ID", "ESTUDIO_VOLUMEN", "ESTUDIO_MODELO_ENDPOINT", "ESTUDIO_JOB_PUBLICAR",
                  "ESTUDIO_JOB_VIGILANCIA", "ESTUDIO_GITHUB_REPO", "ESTUDIO_AMBIENTE"):
        log.info("Configuracion recibida %s: %s", clave, _forma(os.environ.get(clave)))
    try:
        from estudio_app import config
        config.catalogo()
        config.volumen_ruta()
        log.info("Configuracion del Estudio resuelta: catalogo y Volume listos")
    except Exception as exc:
        log.error("Configuracion del Estudio incompleta: %s", exc)
    try:
        from databricks.sdk import WorkspaceClient

        from estudio_app import almacen
        from lakebase.migrations import aplicar
        nuevas = aplicar.aplicar(almacen.engine_lakebase(WorkspaceClient()))
        log.info("Migraciones de Lakebase aplicadas: %s", ", ".join(nuevas) or "ninguna pendiente")
    except Exception:
        log.exception("No se pudieron aplicar las migraciones de Lakebase; la app arranca y lo reintenta al usarse")
    puerto = os.environ.get("DATABRICKS_APP_PORT", "8000")
    os.execvp(sys.executable, [sys.executable, "-m", "streamlit", "run", "app.py", "--server.port", puerto,
                               "--server.address", "0.0.0.0"])
