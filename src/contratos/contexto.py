"""Contexto de ejecucion: raiz del repositorio, ambiente y nombres resueltos desde config/ambientes.yaml.

Los contratos y el SQL usan nombres logicos: catalogo bcp_dev o bcp_pre, esquema core, cuentas_saldos...
El catalogo fisico no esta en el repositorio: llega por variables de entorno (valores env:NOMBRE en la
configuracion). Los esquemas fisicos llevan el prefijo del ambiente (bcp_dev_core); los de gobierno no.
"""

import os
import pathlib
import re

import yaml

from contratos import sqlutil

AMBIENTES = ("local", "dev", "pre")
CATALOGO_LOCAL = "catalogo_local"
PREFIJO_ENV = "env:"
MARCADORES_BASE = ("catalogo", "catalogo_gob", "esquema_gobierno", "esquema_collibra", "ambiente")


class ErrorConfiguracion(Exception):
    """La configuracion del repositorio no permite resolver nombres."""


def cargar_config(raiz, ruta=None):
    """Lee config/ambientes.yaml de la raiz, o la ruta indicada (por ejemplo la configuracion de pruebas)."""
    archivo = pathlib.Path(ruta) if ruta else pathlib.Path(raiz) / "config" / "ambientes.yaml"
    if not archivo.is_file():
        raise ErrorConfiguracion("No existe la configuracion " + str(archivo))
    datos = yaml.safe_load(archivo.read_text(encoding="utf-8"))
    if not isinstance(datos, dict) or "ambientes" not in datos or "gobierno" not in datos:
        raise ErrorConfiguracion("La configuracion " + str(archivo) + " esta incompleta")
    return datos


def _resolver(valor, permitir_sin_entorno, campo):
    """Un valor env:NOMBRE se lee de os.environ. Sin variable: error, o catalogo_local si se permite."""
    if not isinstance(valor, str) or not valor.startswith(PREFIJO_ENV):
        return valor
    nombre = valor[len(PREFIJO_ENV):]
    real = os.environ.get(nombre)
    if real:
        return real
    if permitir_sin_entorno:
        return CATALOGO_LOCAL
    raise ErrorConfiguracion("Falta la variable de entorno " + nombre + " con el catalogo fisico (" + campo
                             + "). Configure el secreto BCP_CATALOGO del CI o exporte la variable.")


class Contexto:
    """Nombres logicos y fisicos por ambiente. Ningun codigo arma nombres fisicos a mano: todo pasa por aqui."""

    def __init__(self, raiz, ambiente="dev", config=None, permitir_sin_entorno=False):
        if ambiente not in AMBIENTES:
            raise ErrorConfiguracion("Ambiente no valido: " + str(ambiente))
        self.raiz = pathlib.Path(raiz)
        self.ambiente = ambiente
        # local solo sirve para construir: los servidores de contrato se resuelven como dev.
        self.ambiente_datos = "dev" if ambiente == "local" else ambiente
        self.config = config if config is not None else cargar_config(self.raiz)
        ambientes = self.config["ambientes"]
        if ambiente not in ambientes:
            raise ErrorConfiguracion("El ambiente " + ambiente + " no existe en config/ambientes.yaml")
        entorno = ambientes[ambiente]
        gobierno = self.config["gobierno"]
        if "catalogo_logico" not in entorno or "prefijo_esquema" not in entorno:
            raise ErrorConfiguracion("El ambiente " + ambiente + " debe declarar catalogo_logico y prefijo_esquema")
        self.catalogo_logico = sqlutil.ident(entorno["catalogo_logico"])
        self.prefijo_esquema = str(entorno["prefijo_esquema"])
        if self.prefijo_esquema:
            sqlutil.ident(self.prefijo_esquema + "x")
        self.catalogo = sqlutil.ident(_resolver(entorno.get("catalogo"), permitir_sin_entorno,
                                                "ambientes." + ambiente + ".catalogo"))
        self.catalogo_gob = sqlutil.ident(_resolver(gobierno.get("catalogo"), permitir_sin_entorno,
                                                    "gobierno.catalogo"))
        if self.catalogo_gob != self.catalogo:
            raise ErrorConfiguracion("El catalogo de gobierno y el del ambiente deben ser el mismo catalogo fisico")
        self.esquema_gobierno = sqlutil.ident(gobierno["esquema_gobierno"])
        self.esquema_collibra = sqlutil.ident(gobierno["esquema_collibra"])
        self.esquemas = {k: sqlutil.ident(v) for k, v in (self.config.get("esquemas") or {}).items()}
        for clave in self.esquemas:
            if clave in MARCADORES_BASE:
                raise ErrorConfiguracion("El esquema logico " + clave + " usa un nombre reservado")
        self.grupos = {k: sqlutil.ident(v) for k, v in (self.config.get("grupos") or {}).items()}
        self.ia = dict(self.config.get("ia") or {})
        self.zona_horaria = self.config.get("zona_horaria", "America/Lima")

    def esquema_fisico(self, logico):
        """Esquema fisico de un esquema logico del ambiente: prefijo del ambiente mas el nombre de config."""
        if logico not in self.esquemas:
            raise ErrorConfiguracion("El esquema " + str(logico) + " no esta declarado en esquemas de config/ambientes.yaml")
        return self.prefijo_esquema + self.esquemas[logico]

    def tabla_fisica(self, esquema_logico, tabla):
        """catalogo.prefijo_esquema.tabla. Solo se usa con esquemas logicos (core.movimiento_core)."""
        return self.catalogo + "." + self.esquema_fisico(esquema_logico) + "." + sqlutil.ident(tabla)

    def logico(self, completo_fisico):
        """Nombre que se muestra: esquema.tabla para tablas de este ambiente o de gobierno; si no, sin cambio."""
        partes = str(completo_fisico).split(".")
        if len(partes) != 3 or partes[0] != self.catalogo:
            return completo_fisico
        esquema, tabla = partes[1], partes[2]
        if esquema in (self.esquema_gobierno, self.esquema_collibra):
            return esquema + "." + tabla
        for logico, fisico in self.esquemas.items():
            if self.prefijo_esquema + fisico == esquema:
                return logico + "." + tabla
        return completo_fisico

    def ocultar(self, texto):
        """Reemplaza nombres fisicos de este catalogo por nombres logicos, para mensajes, logs y evidencia."""
        def reemplazo(m):
            partes = m.group(0).split(".")
            if len(partes) >= 2 and partes[1] in (self.esquema_gobierno, self.esquema_collibra):
                return ".".join(partes[1:])
            for logico, fisico in self.esquemas.items():
                if len(partes) >= 2 and self.prefijo_esquema + fisico == partes[1]:
                    if len(partes) == 3:
                        return logico + "." + partes[2]
                    return self.catalogo_logico + "." + logico
            return ".".join([self.catalogo_logico] + partes[1:])

        patron = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(self.catalogo) + r"(?![A-Za-z0-9_])(?:\.[A-Za-z0-9_]+){0,2}")
        return patron.sub(reemplazo, str(texto))

    def marcadores(self):
        """Valores de los marcadores de los archivos SQL (INTERFAZ seccion 4)."""
        valores = {
            "catalogo": self.catalogo,
            "catalogo_gob": self.catalogo_gob,
            "esquema_gobierno": self.esquema_gobierno,
            "esquema_collibra": self.esquema_collibra,
            "ambiente": self.ambiente,
        }
        for logico in self.esquemas:
            valores[logico] = self.catalogo + "." + self.esquema_fisico(logico)
        return valores

    def tabla_gobierno(self, tabla):
        return self.catalogo_gob + "." + self.esquema_gobierno + "." + sqlutil.ident(tabla)

    def tabla_collibra(self, tabla):
        return self.catalogo_gob + "." + self.esquema_collibra + "." + sqlutil.ident(tabla)

    def grupo(self, clave):
        """Nombre del grupo de cuenta por clave logica (por ejemplo datos_sensibles)."""
        return self.grupos.get(clave)

    def umbral_duplicado(self):
        return float(self.ia.get("umbral_duplicado", 0.40))

    def zona_gris(self):
        bajo, alto = self.ia.get("zona_gris", [0.10, 0.40])
        return float(bajo), float(alto)

    def duplicados_habilitado(self):
        return self.ia.get("duplicados_habilitado", True) is True

    def clasificacion_habilitada(self):
        return self.ia.get("clasificacion_habilitada", True) is True
