"""Rutas y utilidades comunes de las pruebas del Estudio (sin red, sin Databricks)."""

import json
import pathlib
import sys

RAIZ_REPO = pathlib.Path(__file__).resolve().parents[2]
RAIZ_APP = RAIZ_REPO / "estudio" / "app"
ESCENARIOS = RAIZ_REPO / "tests" / "escenarios"
for ruta in (str(RAIZ_APP), str(RAIZ_REPO / "src")):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)


def servicios(escenario=None):
    from contratos.adaptadores import falsos
    from contratos.contexto import cargar_config
    from estudio_app.revision import Servicios
    config = cargar_config(RAIZ_REPO, ESCENARIOS / "config_pruebas.yaml")
    fx = falsos.cargar_fixture(ESCENARIOS / escenario) if escenario else {}
    return Servicios(RAIZ_REPO, "dev", config=config, uc=fx.get("catalogo"), linaje=fx.get("linaje"),
                     grupos=fx.get("grupos"), ia=fx.get("ia"))


def textos_escenario(escenario):
    """(texto_cambio, texto_base o None, otros textos base) del escenario del motor."""
    carpeta = ESCENARIOS / escenario
    cambios = sorted((carpeta / "cambio" / "contratos").glob("*.odcs.yaml"))
    bases = {p.name: p.read_text(encoding="utf-8") for p in (carpeta / "base" / "contratos").glob("*.odcs.yaml")}
    distintos = [c for c in cambios if bases.get(c.name) != c.read_text(encoding="utf-8")]
    cambio = (distintos or cambios)[0]
    return cambio.read_text(encoding="utf-8"), bases.get(cambio.name), list(bases.values())


def esperado(escenario):
    return json.loads((ESCENARIOS / escenario / "esperado.json").read_text(encoding="utf-8"))


def almacen_sqlite():
    from sqlalchemy import create_engine, event
    from sqlalchemy.pool import StaticPool
    from estudio_app import almacen
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _adjuntar(conn, _rec):
        conn.execute("ATTACH DATABASE ':memory:' AS estudio")

    almacen.META.create_all(engine)
    return almacen.Almacen(engine)
