"""Aplica las migraciones SQL de esta carpeta, en orden, una sola vez cada una (tabla estudio.migraciones).

Lo ejecuta la app al arrancar con su service principal, que asi crea y es dueno del esquema `estudio`."""

import pathlib

CARPETA = pathlib.Path(__file__).resolve().parent


def pendientes(aplicadas):
    return [p for p in sorted(CARPETA.glob("*.sql")) if p.stem not in aplicadas]


def aplicar(engine):
    """engine: SQLAlchemy Engine sobre Lakebase (Postgres). Devuelve la lista de migraciones aplicadas ahora."""
    nuevas = []
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS estudio")
        conn.exec_driver_sql("CREATE TABLE IF NOT EXISTS estudio.migraciones (version TEXT PRIMARY KEY, "
                             "aplicada_en TIMESTAMPTZ NOT NULL DEFAULT now())")
        aplicadas = {fila[0] for fila in conn.exec_driver_sql("SELECT version FROM estudio.migraciones")}
        for archivo in pendientes(aplicadas):
            conn.exec_driver_sql(archivo.read_text(encoding="utf-8"))
            conn.exec_driver_sql("INSERT INTO estudio.migraciones (version) VALUES (%(v)s)", {"v": archivo.stem})
            nuevas.append(archivo.stem)
    return nuevas
