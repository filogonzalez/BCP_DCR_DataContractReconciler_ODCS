"""Modelo del contrato ODCS que usa el motor y constantes del dominio (frecuencias, clasificacion, cron)."""

import re
from dataclasses import dataclass, field

FRECUENCIA_MINUTOS = {"horaria": 60, "cada_4_horas": 240, "diaria": 1440, "semanal": 10080, "mensual": 43200}
FRECUENCIA_TEXTO = {
    "horaria": "cada hora",
    "cada_4_horas": "cada 4 horas",
    "diaria": "una vez al día",
    "semanal": "una vez a la semana",
    "mensual": "una vez al mes",
}
CLASIFICACIONES = ("publico", "interno", "confidencial", "restringido")
ORDEN_CLASIFICACION = {nombre: i for i, nombre in enumerate(CLASIFICACIONES)}
CLASIFICACION_PERSONAL = ("confidencial", "restringido")
_PERSONAL = re.compile(r"email|correo|dni|documento|telefono|celular|nombre_completo|nombre_titular|direccion")
_HORA = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class ErrorContrato(ValueError):
    """El contrato no puede interpretarse."""


def _lista(valor):
    if valor is None:
        return []
    if isinstance(valor, list):
        return [str(x) for x in valor]
    return [str(valor)]


def _props(lista):
    props = {}
    for item in lista or []:
        if isinstance(item, dict) and "property" in item:
            props[str(item["property"])] = item.get("value")
    return props


def cron(frecuencia, horario):
    """Expresion Quartz (America/Lima) para la frecuencia del contrato."""
    if frecuencia == "horaria":
        return "0 0 * * * ?"
    if frecuencia == "cada_4_horas":
        return "0 0 0/4 * * ?"
    if frecuencia not in ("diaria", "semanal", "mensual"):
        raise ErrorContrato("Frecuencia no valida: " + str(frecuencia))
    m = _HORA.match(str(horario or ""))
    if not m:
        raise ErrorContrato("Se requiere bcp.horario en formato HH:MM para la frecuencia " + frecuencia)
    hh, mm = int(m.group(1)), int(m.group(2))
    if frecuencia == "diaria":
        return "0 {} {} * * ?".format(mm, hh)
    if frecuencia == "semanal":
        return "0 {} {} ? * MON".format(mm, hh)
    return "0 {} {} 1 * ?".format(mm, hh)


def es_personal(nombre, props):
    """Dato personal por marca explicita o por nombre de columna."""
    return props.get("bcp.dato_personal") is True or bool(_PERSONAL.search(str(nombre).lower()))


@dataclass
class Columna:
    nombre: str
    tipo: str | None
    descripcion: str | None
    clasificacion: str | None
    requerido: bool
    clave_primaria: bool
    posicion_clave: int | None
    props: dict
    crudo: dict

    @property
    def personal(self):
        return es_personal(self.nombre, self.props)

    @property
    def mascara(self):
        return self.props.get("bcp.mascara")


@dataclass
class Tabla:
    nombre: str
    descripcion: str | None
    props: dict
    columnas: list
    calidad: list
    crudo: dict

    @property
    def frecuencia(self):
        return self.props.get("bcp.frecuencia")

    @property
    def horario(self):
        return self.props.get("bcp.horario")

    @property
    def modulo(self):
        return self.props.get("bcp.modulo")

    @property
    def insumos(self):
        return _lista(self.props.get("bcp.insumos"))

    @property
    def referencias(self):
        return _lista(self.props.get("bcp.referencias"))

    def columna(self, nombre):
        return next((c for c in self.columnas if c.nombre == nombre), None)


@dataclass
class Contrato:
    id: str | None
    version: str
    nombre: str | None
    estado: str | None
    dominio: str | None
    producto: str | None
    responsable: str | None
    descripcion: str | None
    servidores: list
    props: dict
    slas: list
    tablas: list
    crudo: dict = field(repr=False)

    def _servidor(self, ambiente, clave):
        for s in self.servidores:
            if s.get("environment") == ambiente:
                return s.get(clave)
        return None

    def catalogo_para(self, ambiente):
        return self._servidor(ambiente, "catalog")

    def esquema_para(self, ambiente):
        return self._servidor(ambiente, "schema")

    @property
    def grupo_lectura(self):
        return self.props.get("bcp.grupo_lectura")

    @property
    def slo(self):
        return self.props.get("bcp.slo_disponibilidad")

    @property
    def consumidores(self):
        return _lista(self.props.get("bcp.consumidores"))

    def tabla(self, nombre):
        return next((t for t in self.tablas if t.nombre == nombre), None)


def _tabla(t):
    props = _props(t.get("customProperties"))
    columnas = []
    for c in t.get("properties") or []:
        if not isinstance(c, dict):
            continue
        cprops = _props(c.get("customProperties"))
        columnas.append(Columna(
            nombre=str(c.get("name")),
            tipo=c.get("physicalType"),
            descripcion=c.get("description"),
            clasificacion=c.get("classification"),
            requerido=c.get("required") is True,
            clave_primaria=c.get("primaryKey") is True,
            posicion_clave=c.get("primaryKeyPosition"),
            props=cprops,
            crudo=c,
        ))
    return Tabla(
        nombre=str(t.get("physicalName") or t.get("name")),
        descripcion=t.get("description"),
        props=props,
        columnas=columnas,
        calidad=[q for q in (t.get("quality") or []) if isinstance(q, dict)],
        crudo=t,
    )


def desde_dict(datos):
    """Convierte el YAML cargado en un Contrato. Tolerante: el esquema se valida aparte."""
    if not isinstance(datos, dict):
        raise ErrorContrato("El contrato debe ser un mapa YAML")
    team = datos.get("team") if isinstance(datos.get("team"), dict) else {}
    miembros = team.get("members") if isinstance(team.get("members"), list) else []
    responsable = next((m.get("username") for m in miembros
                        if isinstance(m, dict) and m.get("role") == "owner"), None)
    desc = datos.get("description") if isinstance(datos.get("description"), dict) else {}
    version = datos.get("version")
    return Contrato(
        id=datos.get("id"),
        version="" if version is None else str(version),
        nombre=datos.get("name"),
        estado=datos.get("status"),
        dominio=datos.get("domain"),
        producto=datos.get("dataProduct"),
        responsable=responsable,
        descripcion=desc.get("purpose"),
        servidores=[s for s in (datos.get("servers") or []) if isinstance(s, dict)],
        props=_props(datos.get("customProperties")),
        slas=datos.get("slaProperties") or [],
        tablas=[_tabla(t) for t in (datos.get("schema") or []) if isinstance(t, dict)],
        crudo=datos,
    )
