"""INSUMOS (B02: existencia de insumos y referencias) y FRECUENCIA (B03: la tabla no puede ser mas lenta que su insumo)."""

from contratos import modelo
from contratos.reglas import Hallazgo, plural


def _existe(ctx, completo, conocidas):
    if completo in conocidas:
        return True
    return ctx.uc is not None and ctx.uc.tabla_existe(completo)


def evaluar_insumos(ctx):
    head = ctx.contrato
    indice = ctx.indice()
    conocidas = set(indice)
    problemas = []
    total = 0
    sin_catalogo = False
    for tabla in head.tablas:
        for ref in tabla.insumos + tabla.referencias:
            total += 1
            completo = ctx.referencia_completa(ref)
            if completo is None:
                problemas.append(tabla.nombre + " usa " + ref + ", que no es esquema.tabla de un esquema declarado")
                continue
            if completo in conocidas:
                continue
            if ctx.uc is None:
                sin_catalogo = True
                continue
            if not ctx.uc.tabla_existe(completo):
                problemas.append(tabla.nombre + " usa " + ref + ", que no existe en Unity Catalog")
    if problemas:
        return [Hallazgo("INSUMOS", "falla", "B02", "Insumo inexistente: " + "; ".join(problemas),
                         {"problemas": problemas}, False)]
    if sin_catalogo:
        return [Hallazgo("INSUMOS", "omitida", None,
                         "Sin acceso al catalogo: no se verificaron insumos fuera de los contratos", {}, False)]
    return [Hallazgo("INSUMOS", "ok", None,
                     str(total) + " de " + str(total) + " insumos y referencias existen", {"total": total}, False)]


def evaluar_frecuencia(ctx):
    head = ctx.contrato
    incumplen = []
    evaluados = 0
    sin_dato = []
    for tabla in head.tablas:
        minutos_tabla = modelo.FRECUENCIA_MINUTOS.get(tabla.frecuencia)
        if minutos_tabla is None:
            continue
        for ins in tabla.insumos:
            completo = ctx.referencia_completa(ins)
            minutos_in, etiqueta_in, _origen = (None, None, None)
            if completo is not None:
                minutos_in, etiqueta_in, _origen = ctx.frecuencia_de(completo)
            if minutos_in is None:
                sin_dato.append(ins)
                continue
            evaluados += 1
            if minutos_tabla < minutos_in:
                incumplen.append(
                    tabla.nombre + " pide " + modelo.FRECUENCIA_TEXTO[tabla.frecuencia]
                    + ", pero su insumo " + ins.split(".")[-1] + " se actualiza " + modelo.FRECUENCIA_TEXTO[etiqueta_in])
    if incumplen:
        return [Hallazgo("FRECUENCIA", "falla", "B03", "; ".join(incumplen), {"incumplen": incumplen}, False)]
    if evaluados == 0:
        return [Hallazgo("FRECUENCIA", "omitida", None,
                         "No hay frecuencia declarada para los insumos", {"sin_dato": sin_dato}, False)]
    return [Hallazgo("FRECUENCIA", "ok", None,
                     plural(evaluados, "relacion tabla insumo cumple la frecuencia",
                            "relaciones tabla insumo cumplen la frecuencia"),
                     {"evaluados": evaluados, "sin_dato": sin_dato}, False)]
