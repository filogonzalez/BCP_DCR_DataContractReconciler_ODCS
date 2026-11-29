"""DUPLICADOS: puntaje determinista de similitud para tablas nuevas. Solo el puntaje decide el nivel; la IA es evidencia.

Puntaje = 0.30 nombre + 0.20 tokens + 0.35 columnas + 0.15 tipos (pares nombre-tipo) + 0.10 mismo dominio.
Se compara la tabla registrada mas parecida. Si esa tabla es insumo declarado de la nueva, la nueva se deriva
de ella y no se evalua como duplicado. Si cae en la zona gris, se pide segunda opinion a la IA.
"""

from difflib import SequenceMatcher

from contratos.reglas import Hallazgo


SOLAPE_MINIMO = 0.5


def _jaccard(a, b):
    a, b = set(a), set(b)
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def similitud(tabla_a, contrato_a, tabla_b, contrato_b):
    nombre = SequenceMatcher(None, tabla_a.nombre, tabla_b.nombre).ratio()
    tokens = _jaccard(tabla_a.nombre.split("_"), tabla_b.nombre.split("_"))
    cols = _jaccard([c.nombre for c in tabla_a.columnas], [c.nombre for c in tabla_b.columnas])
    tipos = _jaccard([(c.nombre, c.tipo) for c in tabla_a.columnas], [(c.nombre, c.tipo) for c in tabla_b.columnas])
    dominio = 0.10 if contrato_a.dominio is not None and contrato_a.dominio == contrato_b.dominio else 0.0
    total = 0.30 * nombre + 0.20 * tokens + 0.35 * cols + 0.15 * tipos + dominio
    return round(total, 4)


def _descripcion(tabla, contrato):
    columnas = ", ".join(c.nombre for c in tabla.columnas)
    return "Tabla " + tabla.nombre + " del contrato " + str(contrato.id) + ". " + (tabla.descripcion or "") + " Columnas: " + columnas


def evaluar(ctx):
    nuevas = [t for t in ctx.contrato.tablas if t.nombre in ctx.tablas_nuevas]
    if not nuevas:
        return [Hallazgo("DUPLICADOS", "ok", None, "Sin tablas nuevas que comparar", {}, False)]
    indice = ctx.indice()
    umbral = ctx.contexto.umbral_duplicado()
    gris_bajo, gris_alto = ctx.contexto.zona_gris()
    resultados = []
    for tabla in nuevas:
        completo_nueva = ctx.nombre_completo(ctx.contrato, tabla.nombre)
        mejor = None
        candidatos = []
        for completo, (otra, contrato_otra) in indice.items():
            if completo == completo_nueva:
                continue
            # Dos tablas nuevas del mismo contrato en el mismo PR son hermanas, no duplicados.
            if contrato_otra.id == ctx.contrato.id and otra.nombre in ctx.tablas_nuevas:
                continue
            puntaje = similitud(tabla, ctx.contrato, otra, contrato_otra)
            clave = (-puntaje, completo)
            candidatos.append((clave, completo, otra, contrato_otra, puntaje))
            if mejor is None or clave < mejor[0]:
                mejor = (clave, completo, otra, contrato_otra, puntaje)
        if mejor is None:
            resultados.append(Hallazgo("DUPLICADOS", "ok", None,
                                       tabla.nombre + ": no hay tablas registradas con las que comparar",
                                       {"tabla": tabla.nombre}, False))
            continue
        _clave, completo, otra, contrato_otra, puntaje = mejor
        referencia = ctx.clave_esquema(contrato_otra, otra.nombre)
        insumos_nueva = set(tabla.insumos)
        if referencia in insumos_nueva:
            resultados.append(Hallazgo("DUPLICADOS", "ok", None,
                                       tabla.nombre + " se deriva de " + referencia + "; no es un duplicado",
                                       {"tabla": tabla.nombre, "derivada_de": referencia}, False))
            continue
        detalle = {"tabla": tabla.nombre, "candidata": referencia, "puntaje": puntaje}
        solape = _jaccard([c.nombre for c in tabla.columnas], [c.nombre for c in otra.columnas])
        detalle["solape_columnas"] = round(solape, 4)
        # Sin solape real de columnas, un puntaje alto (por nombre o dominio) no basta para un posible duplicado.
        if puntaje >= umbral and solape >= SOLAPE_MINIMO:
            resultados.append(Hallazgo("DUPLICADOS", "advertencia", None,
                                       "posible duplicado de " + referencia + " (puntaje " + "{:.2f}".format(puntaje) + ")",
                                       detalle, False))
            ctx.disparadores.add("posible_duplicado")
            continue
        # La segunda opinion de IA solo se pide dentro del mismo modulo, donde un duplicado semantico es plausible.
        if gris_bajo <= puntaje and (tabla.modulo or "") == (otra.modulo or ""):
            if ctx.ia is None:
                resultados.append(Hallazgo("DUPLICADOS", "omitida", None,
                                           tabla.nombre + ": zona gris sin acceso a la IA", detalle, False))
                continue
            # Se consulta a la IA por los tres candidatos mas cercanos del mismo modulo y se reporta el mas parecido.
            cercanos = [c for c in sorted(candidatos, key=lambda c: c[0])
                        if gris_bajo <= c[4] and (c[2].modulo or "") == (tabla.modulo or "")
                        and ctx.clave_esquema(c[3], c[2].nombre) not in insumos_nueva][:3]
            ia, elegido = None, None
            for c in cercanos:
                valor = ctx.ia.similitud(_descripcion(tabla, ctx.contrato), _descripcion(c[2], c[3]))
                if valor is not None and (ia is None or valor > ia):
                    ia, elegido = valor, c
            if elegido is not None:
                _clave, completo, otra, contrato_otra, puntaje = elegido
                referencia = ctx.clave_esquema(contrato_otra, otra.nombre)
                detalle.update({"candidata": referencia, "puntaje": puntaje})
            detalle["ia_similitud"] = ia
            estado = "advertencia" if ia is not None and ia >= umbral else "ok"
            resultados.append(Hallazgo("DUPLICADOS", estado, None,
                                       "Segunda opinion de IA sobre " + tabla.nombre + " y " + referencia
                                       + ": similitud " + ("n/d" if ia is None else "{:.2f}".format(ia))
                                       + ". No cambia el nivel",
                                       detalle, True))
            continue
        resultados.append(Hallazgo("DUPLICADOS", "ok", None,
                                   tabla.nombre + ": sin duplicados (puntaje mas alto " + "{:.2f}".format(puntaje) + ")",
                                   detalle, False))
    return resultados
