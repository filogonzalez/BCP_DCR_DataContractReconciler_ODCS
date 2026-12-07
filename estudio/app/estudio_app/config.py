"""Configuracion del Estudio desde variables de entorno. Ningun nombre fisico vive en el codigo ni en el repositorio:
el catalogo sale del nombre completo del Volume, que la plataforma inyecta desde el recurso de la app.
Las credenciales no pasan por variables de entorno: se leen del secret scope en tiempo de ejecucion (entrega.py)."""

import os
import pathlib

RAIZ_APP = pathlib.Path(__file__).resolve().parent.parent
ZONA_HORARIA = "America/Lima"
SECRET_SCOPE = "bcp-estudio"
CLAVE_GITHUB = "github_token"


def raiz_motor():
    """Carpeta con el motor de contratos copiado por preparar.sh (src, politicas, vendor, config)."""
    return pathlib.Path(os.environ.get("ESTUDIO_RAIZ_MOTOR", str(RAIZ_APP / "motor")))


def _partes_volumen():
    """(catalogo, esquema, volumen) desde ESTUDIO_VOLUMEN. La plataforma inyecta el recurso Volume de la app como
    ruta (/Volumes/catalogo/esquema/volumen); los jobs y las pruebas pueden pasar catalogo.esquema.volumen."""
    valor = os.environ.get("ESTUDIO_VOLUMEN", "").strip()
    if valor.startswith("/"):
        partes = [p for p in valor.split("/") if p]
        if len(partes) == 4 and partes[0] == "Volumes":
            return tuple(partes[1:])
    elif valor.count(".") == 2 and all(valor.split(".")):
        return tuple(valor.split("."))
    raise RuntimeError("ESTUDIO_VOLUMEN debe ser /Volumes/catalogo/esquema/volumen o catalogo.esquema.volumen; "
                       "revise el recurso Volume de la app")


def volumen_nombre():
    """catalogo.esquema.volumen del Volume del Estudio."""
    return ".".join(_partes_volumen())


def catalogo():
    return os.environ.get("BCP_CATALOGO") or _partes_volumen()[0]


def volumen_ruta():
    return "/Volumes/" + "/".join(_partes_volumen())


def asegurar_entorno_motor():
    """El motor resuelve el catalogo fisico desde BCP_CATALOGO; en la app se deriva del Volume."""
    if not os.environ.get("BCP_CATALOGO"):
        os.environ["BCP_CATALOGO"] = catalogo()


def warehouse_id():
    return os.environ.get("DATABRICKS_WAREHOUSE_ID")


def modelo_endpoint():
    """Endpoint de Model Serving del modelo fundacional (recurso serving_endpoint)."""
    return os.environ.get("ESTUDIO_MODELO_ENDPOINT")


def modelo_servicio():
    """Servicio de modelo de Unity Catalog (Unity Gateway), opcional. Si existe, tiene prioridad."""
    return os.environ.get("ESTUDIO_MODELO_SERVICIO")


def github_repo():
    return os.environ.get("ESTUDIO_GITHUB_REPO")


def ambiente():
    return os.environ.get("ESTUDIO_AMBIENTE", "dev")


def almacen_local():
    """Modo de prueba: el estado del flujo en SQLite en memoria en lugar de Lakebase (pruebas de interfaz)."""
    return os.environ.get("ESTUDIO_ALMACEN") == "sqlite"
