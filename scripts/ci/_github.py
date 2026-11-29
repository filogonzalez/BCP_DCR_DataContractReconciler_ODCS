"""Cliente minimo de la API REST de GitHub, solo con la biblioteca estandar.

El token se lee de GITHUB_TOKEN y nunca se imprime. La capa HTTP es inyectable
(transporte) para que las pruebas usen respuestas sinteticas.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.github.com"
POR_PAGINA = 100
MAXIMO_PAGINAS = 50
MARCA_OCULTA = "<enlace omitido>"

# Enlaces o dominios del espacio de trabajo de Databricks. Se ocultan antes de publicar.
_PATRON_ESPACIO = re.compile(
    r"https?://\S*databricks\S*"
    r"|[\w-]+(?:\.[\w-]+)*\.(?:azuredatabricks|databricks)\.(?:net|com)\S*",
    re.IGNORECASE,
)


class ErrorGitHub(RuntimeError):
    """Respuesta de error de la API. El mensaje nunca incluye el token."""

    def __init__(self, metodo: str, ruta: str, estado: int, mensaje: str):
        super().__init__(f"GitHub {metodo} {ruta} respondió {estado}: {mensaje}")
        self.metodo = metodo
        self.ruta = ruta
        self.estado = estado
        self.mensaje = mensaje


def _transporte_urllib(metodo, url, cabeceras, cuerpo):
    peticion = urllib.request.Request(url, data=cuerpo, headers=cabeceras, method=metodo)
    try:
        with urllib.request.urlopen(peticion, timeout=60) as respuesta:
            return respuesta.status, respuesta.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")


class ClienteGitHub:
    """Operaciones sobre un repositorio dueño/nombre."""

    def __init__(self, repositorio: str, token: str, transporte=None, base: str = API_BASE):
        if "/" not in repositorio:
            raise ValueError("El repositorio debe tener la forma dueño/nombre.")
        self.repositorio = repositorio
        self._token = token
        self._transporte = transporte or _transporte_urllib
        self._base = base.rstrip("/")

    @classmethod
    def desde_entorno(cls) -> "ClienteGitHub":
        token = os.environ.get("GITHUB_TOKEN", "")
        repositorio = os.environ.get("REPOSITORIO") or os.environ.get("GITHUB_REPOSITORY", "")
        if not token or not repositorio:
            raise RuntimeError("Faltan GITHUB_TOKEN o el repositorio (REPOSITORIO o GITHUB_REPOSITORY).")
        return cls(repositorio, token)

    def _cabeceras(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "contratos-ci",
            "Content-Type": "application/json",
        }

    def pedir(self, metodo: str, ruta: str, cuerpo=None, query=None):
        """Devuelve (estado HTTP, datos JSON o None). Lanza ErrorGitHub si el estado es >= 400."""
        url = f"{self._base}/repos/{self.repositorio}{ruta}"
        if query:
            url += "?" + urllib.parse.urlencode(query)
        datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
        estado, texto = self._transporte(metodo, url, self._cabeceras(), datos)
        cuerpo_json = None
        if texto:
            try:
                cuerpo_json = json.loads(texto)
            except json.JSONDecodeError:
                cuerpo_json = None
        if estado >= 400:
            mensaje = cuerpo_json.get("message", "") if isinstance(cuerpo_json, dict) else ""
            raise ErrorGitHub(metodo, ruta, estado, mensaje)
        return estado, cuerpo_json

    def json(self, metodo: str, ruta: str, cuerpo=None, query=None):
        return self.pedir(metodo, ruta, cuerpo, query)[1]

    def paginar(self, ruta: str, query=None) -> list:
        """Recorre una lista paginada por numero de pagina."""
        resultados: list = []
        pagina = 1
        while True:
            parametros = dict(query or {})
            parametros.update(per_page=POR_PAGINA, page=pagina)
            datos = self.json("GET", ruta, query=parametros)
            if not isinstance(datos, list):
                raise ErrorGitHub("GET", ruta, 200, "la respuesta paginada no es una lista")
            resultados.extend(datos)
            if len(datos) < POR_PAGINA or pagina >= MAXIMO_PAGINAS:
                return resultados
            pagina += 1


def leer_evento(ruta: str | None = None) -> dict:
    ruta = ruta or os.environ.get("GITHUB_EVENT_PATH", "")
    if not ruta:
        raise RuntimeError("No hay evento: falta GITHUB_EVENT_PATH.")
    with open(ruta, encoding="utf-8") as archivo:
        return json.load(archivo)


def escribir_salida(clave: str, valor) -> None:
    """Escribe una salida de paso. Sin GITHUB_OUTPUT imprime clave=valor en la salida estandar."""
    texto = "" if valor is None else str(valor)
    ruta = os.environ.get("GITHUB_OUTPUT")
    if not ruta:
        sys.stdout.write(f"{clave}={texto}\n")
        return
    with open(ruta, "a", encoding="utf-8") as archivo:
        if "\n" in texto:
            delimitador = "FIN_" + clave.upper()
            archivo.write(f"{clave}<<{delimitador}\n{texto}\n{delimitador}\n")
        else:
            archivo.write(f"{clave}={texto}\n")


def escribir_resumen(texto: str) -> None:
    """Agrega texto al resumen del job (con enlaces del espacio de trabajo ocultos)."""
    limpio = ocultar_enlaces_espacio(texto).rstrip() + "\n"
    ruta = os.environ.get("GITHUB_STEP_SUMMARY")
    if not ruta:
        sys.stdout.write(limpio)
        return
    with open(ruta, "a", encoding="utf-8") as archivo:
        archivo.write(limpio)


MARCA_CATALOGO = "<catalogo>"


def ocultar_enlaces_espacio(texto: str) -> str:
    """Oculta enlaces del espacio de trabajo y el nombre del catalogo fisico (variable BCP_CATALOGO)."""
    limpio = _PATRON_ESPACIO.sub(MARCA_OCULTA, texto or "")
    catalogo = os.environ.get("BCP_CATALOGO", "").strip()
    if len(catalogo) >= 3:
        limpio = re.sub(re.escape(catalogo), MARCA_CATALOGO, limpio, flags=re.IGNORECASE)
    return limpio
