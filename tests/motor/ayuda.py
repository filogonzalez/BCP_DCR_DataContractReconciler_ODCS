"""Ayudas comunes de las pruebas: rutas del repo, fixtures y ejecucion offline de validar."""

import pathlib
import shutil

from contratos import motor, politica
from contratos.adaptadores import falsos
from contratos.contexto import Contexto, cargar_config

RAIZ = pathlib.Path(__file__).resolve().parents[2]
ESCENARIOS = RAIZ / "tests" / "escenarios"
CONFIG_PRUEBAS = ESCENARIOS / "config_pruebas.yaml"
# Copia fija del contrato cuentas_saldos v1.3.0. Las pruebas no leen contratos/: un PR de contrato lo cambia.
CONTRATO_PRUEBA = RAIZ / "tests" / "fixtures" / "contratos" / "cuentas_saldos.odcs.yaml"


def config_pruebas():
    """Configuracion de pruebas: catalogo fisico neutro (catalogo_pruebas), sin variables de entorno."""
    return cargar_config(RAIZ, CONFIG_PRUEBAS)


def contexto(ambiente="dev"):
    return Contexto(RAIZ, ambiente, config=config_pruebas())


def validar_escenario(nombre):
    """Corre el control offline sobre una carpeta de escenario. Devuelve la lista de ResultadoContrato."""
    carpeta = ESCENARIOS / nombre
    git = falsos.GitCarpetas({"base": carpeta / "base", "cambio": carpeta / "cambio"})
    fx = falsos.cargar_fixture(carpeta)
    politicas = politica.cargar_politicas(carpeta / "base" / "politicas")
    return motor.validar(contexto(), git, "base", "cambio", politicas, uc=fx["catalogo"], linaje=fx["linaje"],
                         grupos=fx["grupos"], ia=fx["ia"])


def raiz_temporal(destino, con_genie=False):
    """Raiz minima para correr la CLI: config del repo y el contrato fijo de pruebas (sin leer contratos/)."""
    destino = pathlib.Path(destino)
    (destino / "config").mkdir(parents=True, exist_ok=True)
    shutil.copy(RAIZ / "config" / "ambientes.yaml", destino / "config" / "ambientes.yaml")
    (destino / "contratos").mkdir(exist_ok=True)
    shutil.copy(CONTRATO_PRUEBA, destino / "contratos" / CONTRATO_PRUEBA.name)
    if con_genie:
        (destino / "genie").mkdir(exist_ok=True)
        shutil.copy(RAIZ / "genie" / "espacio.yaml", destino / "genie" / "espacio.yaml")
    return destino
