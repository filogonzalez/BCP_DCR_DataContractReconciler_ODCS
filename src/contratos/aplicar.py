"""aplicar: DDL contract-first de tablas de producto, comentarios, etiquetas, permisos y mascaras.

Nunca borra columnas ni tablas. --plan solo calcula las sentencias y los conteos.
"""

from dataclasses import dataclass, field

from contratos import sqlutil
from contratos.reglas import plural

FUNCION_MASCARA = "mascara_parcial"


@dataclass
class Plan:
    ambiente: str
    sentencias: list = field(default_factory=list)
    tablas_crear: int = 0
    columnas_agregar: int = 0
    etiquetas: int = 0
    permisos: int = 0
    mascaras: int = 0
    advertencias: list = field(default_factory=list)

    def a_dict(self):
        return {
            "ambiente": self.ambiente,
            "tablas_crear": self.tablas_crear,
            "columnas_agregar": self.columnas_agregar,
            "etiquetas": self.etiquetas,
            "permisos": self.permisos,
            "mascaras": self.mascaras,
            "advertencias": list(self.advertencias),
            "sentencias": list(self.sentencias),
        }


def _definicion_columna(col):
    definicion = sqlutil.ident(col.nombre) + " " + sqlutil.tipo_columna(col.tipo)
    if col.descripcion:
        definicion += " COMMENT " + sqlutil.literal(col.descripcion)
    return definicion


def _sql_etiquetas(pares):
    return ", ".join(sqlutil.literal(k) + " = " + sqlutil.literal(v) for k, v in pares)


def planificar(contexto, contratos, catalogo=None, grupos=None):
    """Calcula el plan. catalogo y grupos pueden ser None (sin Databricks): entonces todo se considera nuevo."""
    amb = contexto.ambiente_datos
    plan = Plan(ambiente=contexto.ambiente)
    vistos = set()

    def agregar(sql):
        if sql in vistos:
            return False
        vistos.add(sql)
        plan.sentencias.append(sql)
        return True

    funcion = contexto.tabla_gobierno(FUNCION_MASCARA)
    grupo_sensible = contexto.grupo("datos_sensibles")
    mascara_usada = False

    for c in sorted(contratos, key=lambda x: str(x.id)):
        if c.estado != "active":
            continue
        logico = c.esquema_para(amb)
        if not logico:
            plan.advertencias.append("El contrato " + str(c.id) + " no tiene servidor para " + amb)
            continue
        # Catalogo y esquema fisicos salen de Contexto (prefijo del ambiente); el contrato solo da el logico.
        cat = contexto.catalogo
        esq = sqlutil.ident(contexto.esquema_fisico(logico))
        pares_esquema = [("bcp_producto", c.producto), ("bcp_dominio", c.dominio)]
        lector = getattr(catalogo, "etiquetas_esquema", None) if catalogo is not None else None
        actuales_esquema = lector(cat, contexto.esquema_fisico(logico)) if lector else {}
        pares_esquema = [(k, v) for k, v in pares_esquema
                         if v is not None and str(actuales_esquema.get(k)) != str(v)]
        if pares_esquema and agregar("ALTER SCHEMA " + cat + "." + esq + " SET TAGS (" + _sql_etiquetas(pares_esquema) + ")"):
            plan.etiquetas += len(pares_esquema)

        for t in c.tablas:
            completo = contexto.tabla_fisica(logico, t.nombre)
            existe = bool(catalogo is not None and catalogo.tabla_existe(completo))
            actuales = {} if not existe else catalogo.columnas(completo)
            tags_columna = {} if not existe else catalogo.etiquetas_columna(completo)

            if not existe:
                definiciones = [_definicion_columna(col) for col in t.columnas]
                if agregar("CREATE TABLE IF NOT EXISTS " + completo + " (" + ", ".join(definiciones) + ")"):
                    plan.tablas_crear += 1
            else:
                for col in t.columnas:
                    if col.nombre not in actuales:
                        if agregar("ALTER TABLE " + completo + " ADD COLUMNS (" + _definicion_columna(col) + ")"):
                            plan.columnas_agregar += 1
                    elif str(actuales[col.nombre]).upper() != sqlutil.tipo_columna(col.tipo):
                        plan.advertencias.append(completo + "." + col.nombre + " tiene otro tipo en el catalogo; no se altera")

            if t.descripcion:
                agregar("COMMENT ON TABLE " + completo + " IS " + sqlutil.literal(t.descripcion))

            deseadas = [("bcp_producto", c.producto), ("bcp_modulo", t.modulo), ("bcp_contrato_id", c.id),
                        ("bcp_contrato_version", c.version), ("bcp_frecuencia", t.frecuencia),
                        ("bcp_dominio", c.dominio), ("bcp_generado_por", "contratos")]
            actuales_tabla = {} if not existe or catalogo is None else catalogo.etiquetas_tabla(completo)
            cambios = [(k, v) for k, v in deseadas if v is not None and str(actuales_tabla.get(k)) != str(v)]
            if cambios and agregar("ALTER TABLE " + completo + " SET TAGS (" + _sql_etiquetas(cambios) + ")"):
                plan.etiquetas += len(cambios)

            for col in t.columnas:
                if col.descripcion and existe:
                    agregar("ALTER TABLE " + completo + " ALTER COLUMN " + sqlutil.ident(col.nombre)
                            + " COMMENT " + sqlutil.literal(col.descripcion))
                pares_col = [("bcp_clasificacion", col.clasificacion),
                             ("bcp_dato_personal", "true" if col.personal else "false")]
                pares_col = [(k, v) for k, v in pares_col if v is not None]
                actual_col = tags_columna.get(col.nombre, {})
                cambios_col = [(k, v) for k, v in pares_col if str(actual_col.get(k)) != str(v)]
                if cambios_col and agregar("ALTER TABLE " + completo + " ALTER COLUMN " + sqlutil.ident(col.nombre)
                                           + " SET TAGS (" + _sql_etiquetas(cambios_col) + ")"):
                    plan.etiquetas += len(cambios_col)
                if col.personal:
                    if grupo_sensible is None:
                        plan.advertencias.append("No hay grupo de datos sensibles configurado; sin mascara para "
                                                 + completo + "." + col.nombre)
                    else:
                        mascara_usada = True
                        if agregar("ALTER TABLE " + completo + " ALTER COLUMN " + sqlutil.ident(col.nombre)
                                   + " SET MASK " + funcion):
                            plan.mascaras += 1

            grupo = c.grupo_lectura
            if grupo:
                existe = None if grupos is None else grupos.existe(grupo)
                if existe is None:
                    plan.advertencias.append("No se verifico el grupo " + grupo + " para " + str(c.id))
                elif not existe:
                    plan.advertencias.append("El grupo " + grupo + " no existe; sin permisos de lectura para "
                                             + str(c.id))
                else:
                    gsql = sqlutil.grupo(grupo)
                    if agregar("GRANT USE CATALOG ON CATALOG " + cat + " TO " + gsql):
                        plan.permisos += 1
                    if agregar("GRANT USE SCHEMA ON SCHEMA " + cat + "." + esq + " TO " + gsql):
                        plan.permisos += 1
                    if agregar("GRANT SELECT ON TABLE " + completo + " TO " + gsql):
                        plan.permisos += 1

    if mascara_usada:
        plan.sentencias.insert(0, "CREATE OR REPLACE FUNCTION " + funcion
                               + "(valor STRING) RETURNS STRING RETURN CASE WHEN is_account_group_member("
                               + sqlutil.literal(grupo_sensible) + ") THEN valor ELSE concat(substring(valor, 1, 1), '***') END")
    return plan


def aplicar(plan, ejecutor):
    """Ejecuta el plan en orden. Devuelve cuantas sentencias se ejecutaron."""
    for sql in plan.sentencias:
        ejecutor.ejecutar(sql)
    return len(plan.sentencias)


def resumen(plan):
    partes = []
    if plan.tablas_crear:
        partes.append(plural(plan.tablas_crear, "tabla nueva", "tablas nuevas"))
    if plan.columnas_agregar:
        partes.append(plural(plan.columnas_agregar, "columna nueva", "columnas nuevas"))
    if plan.etiquetas:
        partes.append(plural(plan.etiquetas, "etiqueta", "etiquetas"))
    if plan.permisos:
        partes.append(plural(plan.permisos, "permiso", "permisos"))
    if plan.mascaras:
        partes.append(plural(plan.mascaras, "máscara", "máscaras"))
    return ", ".join(partes) if partes else "sin cambios de DDL, etiquetas ni permisos"
