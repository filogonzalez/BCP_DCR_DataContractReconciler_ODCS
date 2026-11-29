"""ESQUEMA_ODCS (validacion contra el esquema vendorizado) y COMPLETITUD (atributos obligatorios)."""

from contratos.reglas import Hallazgo, atributo_presente


def esquema_odcs(ctx):
    errores = ctx.errores_esquema
    if errores:
        extra = "" if len(errores) == 1 else " (y " + str(len(errores) - 1) + " mas)"
        return [Hallazgo("ESQUEMA_ODCS", "falla", "B01",
                         "El contrato no cumple el esquema ODCS: " + errores[0] + extra,
                         {"errores": list(errores)}, False)]
    return [Hallazgo("ESQUEMA_ODCS", "ok", None, "El contrato cumple el esquema ODCS v3.1.0", {}, False)]


def completitud(ctx):
    obligatorios = ctx.politicas.obligatorios
    crudo = ctx.contrato.crudo
    faltan = []
    total = 0

    def revisar(objeto, rutas, etiqueta):
        nonlocal total
        for ruta in rutas:
            total += 1
            if not atributo_presente(objeto, ruta):
                faltan.append(etiqueta + " " + ruta)

    revisar(crudo, obligatorios.get("contrato", []), "contrato")
    for tabla in crudo.get("schema") or []:
        if not isinstance(tabla, dict):
            continue
        nombre = str(tabla.get("physicalName") or tabla.get("name") or "?")
        revisar(tabla, obligatorios.get("tabla", []), "tabla " + nombre)
        for columna in tabla.get("properties") or []:
            if isinstance(columna, dict):
                revisar(columna, obligatorios.get("columna", []),
                        "columna " + nombre + "." + str(columna.get("name")))
    if faltan:
        extra = "" if len(faltan) <= 5 else "; y " + str(len(faltan) - 5) + " mas"
        mensaje = ("Faltan " + str(len(faltan)) + " de " + str(total) + " atributos obligatorios: "
                   + "; ".join(faltan[:5]) + extra)
        return [Hallazgo("COMPLETITUD", "falla", "B01", mensaje, {"faltan": faltan, "total": total}, False)]
    return [Hallazgo("COMPLETITUD", "ok", None, str(total) + " de " + str(total) + " atributos obligatorios",
                     {"total": total}, False)]
