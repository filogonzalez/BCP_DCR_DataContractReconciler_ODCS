"""SEGURIDAD (B04: dato personal sin clasificacion suficiente) y advertencia si el grupo de lectura no existe."""

from contratos import modelo
from contratos.reglas import Hallazgo


def evaluar(ctx):
    problemas = []
    for tabla in ctx.contrato.tablas:
        for col in tabla.columnas:
            if col.personal and col.clasificacion not in modelo.CLASIFICACION_PERSONAL:
                problemas.append(
                    tabla.nombre + "." + col.nombre + " es dato personal y esta clasificado como "
                    + (col.clasificacion or "sin clasificar"))
    advertencias = []
    grupo = ctx.contrato.grupo_lectura
    if grupo:
        existe = None if ctx.grupos is None else ctx.grupos.existe(grupo)
        if existe is None:
            advertencias.append("no se verifico el grupo de lectura " + grupo)
        elif not existe:
            advertencias.append("el grupo de lectura " + grupo + " no existe en la cuenta; el permiso se aplica cuando exista")
    if problemas:
        mensaje = "; ".join(problemas)
        if advertencias:
            mensaje += ". Advertencia: " + "; ".join(advertencias)
        return [Hallazgo("SEGURIDAD", "falla", "B04", mensaje, {"problemas": problemas}, False)]
    if advertencias:
        return [Hallazgo("SEGURIDAD", "advertencia", None, "; ".join(advertencias),
                         {"advertencias": advertencias}, False)]
    if grupo is None and ctx.grupos is None:
        return [Hallazgo("SEGURIDAD", "omitida", None, "Sin grupo de lectura declarado", {}, False)]
    return [Hallazgo("SEGURIDAD", "ok", None, "Datos personales clasificados y grupo de lectura verificado",
                     {}, False)]
