"""CLASIFICACION_IA: compara la clasificacion declarada con las etiquetas class.* del catalogo. Solo evidencia."""

from contratos import modelo
from contratos.reglas import Hallazgo

# Nivel de clasificacion minimo que sugiere cada etiqueta class.* detectada por el catalogo.
CLASE_SUGERIDA = {
    "class.bank_account_number": "confidencial",
    "class.email_address": "restringido",
    "class.person_name": "restringido",
    "class.national_id": "restringido",
    "class.phone_number": "restringido",
    "class.postal_address": "restringido",
}


def evaluar(ctx):
    if ctx.uc is None or not ctx.contexto.clasificacion_habilitada():
        return [Hallazgo("CLASIFICACION_IA", "omitida", None,
                         "Sin acceso a las etiquetas de clasificacion del catalogo", {}, False)]
    discrepancias = []
    for tabla in ctx.contrato.tablas:
        completo = ctx.nombre_completo(ctx.contrato, tabla.nombre)
        etiquetas = ctx.uc.etiquetas_columna(completo) or {}
        for col in tabla.columnas:
            for clave in sorted((etiquetas.get(col.nombre) or {}).keys()):
                sugerida = CLASE_SUGERIDA.get(clave)
                if sugerida is None or col.clasificacion is None:
                    continue
                if modelo.ORDEN_CLASIFICACION[sugerida] > modelo.ORDEN_CLASIFICACION.get(col.clasificacion, -1):
                    discrepancias.append(
                        tabla.nombre + "." + col.nombre + " esta declarada " + col.clasificacion
                        + " pero el catalogo detecta " + clave + " (sugiere " + sugerida + ")")
    if discrepancias:
        return [Hallazgo("CLASIFICACION_IA", "advertencia", None, "; ".join(discrepancias),
                         {"discrepancias": discrepancias}, True)]
    return [Hallazgo("CLASIFICACION_IA", "ok", None,
                     "La clasificacion declarada coincide con las etiquetas detectadas", {}, False)]
