"""Contexto de un cambio y tipos comunes de las reglas. Cada modulo de regla expone funciones que devuelven Hallazgo."""

import re
from dataclasses import dataclass, field

from contratos import modelo, sqlutil
from contratos.contexto import ErrorConfiguracion

ESTADOS = ("ok", "advertencia", "falla", "omitida")
ICONOS = {"ok": "✅", "advertencia": "⚠️", "falla": "⛔", "omitida": "➖"}
ETIQUETA_REGLA = {
    "ESQUEMA_ODCS": "Esquema ODCS",
    "COMPLETITUD": "Completitud",
    "COMPATIBILIDAD": "Compatibilidad",
    "INSUMOS": "Insumos",
    "FRECUENCIA": "Frecuencia",
    "SEGURIDAD": "Seguridad",
    "IMPACTO": "Impacto",
    "DUPLICADOS": "Duplicados",
    "CLASIFICACION_IA": "Clasificacion (IA)",
}


@dataclass
class Hallazgo:
    regla_id: str
    estado: str
    codigo: str | None
    mensaje: str
    detalle: dict = field(default_factory=dict)
    es_evidencia_ia: bool = False

    def a_dict(self):
        return {
            "regla_id": self.regla_id,
            "estado": self.estado,
            "codigo": self.codigo,
            "mensaje": self.mensaje,
            "detalle": self.detalle,
            "es_evidencia_ia": self.es_evidencia_ia,
        }


@dataclass
class Politicas:
    aprobacion: dict
    obligatorios: dict
    excepciones: list
    aprobadores: dict


@dataclass
class ContextoCambio:
    contexto: object
    contrato: modelo.Contrato
    base: modelo.Contrato | None
    contratos: dict
    politicas: Politicas
    uc: object = None
    linaje: object = None
    grupos: object = None
    ia: object = None
    archivos_cambiados: list = field(default_factory=list)
    errores_esquema: list = field(default_factory=list)
    disparadores: set = field(default_factory=set)
    dependientes: list = field(default_factory=list)
    tablas_nuevas: set = field(default_factory=set)
    tablas_cambiadas: set = field(default_factory=set)
    _indice: dict | None = field(default=None, repr=False)

    def esquema_logico(self, contrato):
        """Esquema logico de un contrato para el ambiente activo (servers de config/ambientes)."""
        return contrato.esquema_para(self.contexto.ambiente_datos) or contrato.producto

    def nombre_completo(self, contrato, fisico):
        """Nombre fisico catalogo.prefijo_esquema.tabla de una tabla de contrato, resuelto por Contexto."""
        return self.contexto.tabla_fisica(self.esquema_logico(contrato), fisico)

    def clave_esquema(self, contrato, fisico):
        """esquema.tabla logico, la forma en que los contratos escriben sus insumos."""
        return self.esquema_logico(contrato) + "." + fisico

    def indice(self):
        """Mapa nombre completo -> (Tabla, Contrato) de todos los contratos conocidos (repo gana sobre registro)."""
        if self._indice is None:
            indice = {}
            for contrato in self.contratos.values():
                for tabla in contrato.tablas:
                    indice[self.nombre_completo(contrato, tabla.nombre)] = (tabla, contrato)
            self._indice = indice
        return self._indice

    def referencia_completa(self, ref):
        """Convierte esquema.tabla logico de un insumo en nombre fisico. None si no es un esquema declarado."""
        partes = str(ref).split(".")
        if len(partes) != 2:
            return None
        try:
            return self.contexto.tabla_fisica(partes[0], partes[1])
        except (sqlutil.ErrorSQL, ErrorConfiguracion):
            return None

    def frecuencia_de(self, tabla_completa):
        """(minutos, etiqueta, origen) de una tabla: contrato si lo tiene; si no, etiqueta bcp_frecuencia."""
        indice = self.indice()
        if tabla_completa in indice:
            tabla, contrato = indice[tabla_completa]
            if tabla.frecuencia in modelo.FRECUENCIA_MINUTOS:
                return modelo.FRECUENCIA_MINUTOS[tabla.frecuencia], tabla.frecuencia, "contrato " + str(contrato.id)
        if self.uc is not None:
            etiqueta = self.uc.etiquetas_tabla(tabla_completa).get("bcp_frecuencia")
            if etiqueta in modelo.FRECUENCIA_MINUTOS:
                return modelo.FRECUENCIA_MINUTOS[etiqueta], etiqueta, "etiqueta del catalogo"
        return None, None, None


def plural(n, singular, plural_):
    return "{} {}".format(n, singular if n == 1 else plural_)


def ruta_de_atributo(obj, ruta):
    """Valor de una ruta tipo 'a.b', 'a.lista[clave=valor]' o 'customProperties[bcp.x]' en un dict."""
    partes = []
    actual = ""
    dentro = False
    for c in ruta:
        if c == "[":
            dentro = True
        elif c == "]":
            dentro = False
        if c == "." and not dentro:
            partes.append(actual)
            actual = ""
            continue
        actual += c
    partes.append(actual)
    valor = obj
    for seg in partes:
        m = re.match(r"^([^\[\]]+)(?:\[([^\]]+)\])?$", seg)
        if not m:
            return None
        clave, filtro = m.group(1), m.group(2)
        if not isinstance(valor, dict) or clave not in valor:
            return None
        valor = valor[clave]
        if filtro is None:
            continue
        if not isinstance(valor, list):
            return None
        if "=" in filtro:
            k, v = filtro.split("=", 1)
            valor = [x for x in valor if isinstance(x, dict) and str(x.get(k)) == v]
        else:
            coincidencias = [x for x in valor if isinstance(x, dict) and x.get("property") == filtro]
            valor = coincidencias[0].get("value") if coincidencias else None
    return valor


def atributo_presente(obj, ruta):
    valor = ruta_de_atributo(obj, ruta)
    return valor not in (None, "", [], {})
