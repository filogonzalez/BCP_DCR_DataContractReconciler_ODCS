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
