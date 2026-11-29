"""Ayudas comunes de las pruebas: rutas del repo, fixtures y ejecucion offline de validar."""

import pathlib

from contratos import motor, politica
from contratos.adaptadores import falsos
from contratos.contexto import Contexto, cargar_config

RAIZ = pathlib.Path(__file__).resolve().parents[2]
ESCENARIOS = RAIZ / "tests" / "escenarios"
CONFIG_PRUEBAS = ESCENARIOS / "config_pruebas.yaml"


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
