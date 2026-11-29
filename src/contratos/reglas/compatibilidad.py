"""COMPATIBILIDAD: compara contra la version base. Solo fija disparadores; no bloquea."""

from contratos.reglas import Hallazgo, plural


def _mayor(version):
    return str(version).split(".")[0]


def evaluar(ctx):
    head = ctx.contrato
    base = ctx.base
    disparadores = ctx.disparadores

    if base is None:
        disparadores.add("publica_a_nuevos_consumidores")
        ctx.tablas_nuevas.update(t.nombre for t in head.tablas)
        return [Hallazgo("COMPATIBILIDAD", "ok", None,
                         "Contrato nuevo " + str(head.id) + " v" + head.version + ", sin version base", {}, False)]

    if any(p.startswith("politicas/") for p in ctx.archivos_cambiados):
        disparadores.add("cambia_politicas")

    incompatibles = []
    aditivos = []
    base_tablas = {t.nombre: t for t in base.tablas}
    head_tablas = {t.nombre: t for t in head.tablas}

    for nombre in sorted(set(base_tablas) - set(head_tablas)):
        incompatibles.append("se elimina la tabla " + nombre)
    for nombre in sorted(set(head_tablas) - set(base_tablas)):
        aditivos.append("tabla nueva " + nombre)
        ctx.tablas_nuevas.add(nombre)

    for nombre in sorted(set(base_tablas) & set(head_tablas)):
        bt, ht = base_tablas[nombre], head_tablas[nombre]
        if bt.crudo != ht.crudo:
            ctx.tablas_cambiadas.add(nombre)
        if bt.frecuencia != ht.frecuencia:
            disparadores.add("cambia.frecuencia")
        if sorted(bt.insumos) != sorted(ht.insumos):
            disparadores.add("cambia.insumos")
        base_cols = {c.nombre: c for c in bt.columnas}
        head_cols = {c.nombre: c for c in ht.columnas}
        for col in sorted(set(base_cols) - set(head_cols)):
            incompatibles.append("se elimina la columna " + nombre + "." + col)
        for col in sorted(set(head_cols) - set(base_cols)):
            aditivos.append("columna nueva " + nombre + "." + col)
        for col in sorted(set(base_cols) & set(head_cols)):
            bc, hc = base_cols[col], head_cols[col]
            if bc.tipo != hc.tipo:
                incompatibles.append("cambia el tipo de " + nombre + "." + col)
            if not bc.requerido and hc.requerido:
                incompatibles.append("pasa a obligatoria la columna " + nombre + "." + col)
            if (bc.clave_primaria, bc.posicion_clave) != (hc.clave_primaria, hc.posicion_clave):
                incompatibles.append("cambia la clave primaria en " + nombre + "." + col)
            if bc.clasificacion != hc.clasificacion:
                disparadores.add("cambia.clasificacion")
            if bc.mascara != hc.mascara or bc.personal != hc.personal:
                disparadores.add("cambia.mascara")

    if base.crudo.get("slaProperties") != head.crudo.get("slaProperties") or base.slo != head.slo:
        disparadores.add("cambia.slo")
    if base.grupo_lectura != head.grupo_lectura:
        disparadores.add("cambia.grupo_lectura")
    if set(head.consumidores) - set(base.consumidores):
        disparadores.add("publica_a_nuevos_consumidores")

    if incompatibles:
        disparadores.add("cambio_incompatible")
    elif base.crudo != head.crudo:
        disparadores.add("cambio_aditivo")

    mensajes = []
    if aditivos:
        mensajes.append("Cambios aditivos: " + "; ".join(aditivos))
    if incompatibles:
        mensajes.append("Cambios incompatibles: " + "; ".join(incompatibles))
    estado = "ok"
    if incompatibles and _mayor(base.version) == _mayor(head.version):
        estado = "advertencia"
        mensajes.append("hay cambios incompatibles sin cambio de version mayor")
    elif base.crudo != head.crudo and base.version == head.version:
        estado = "advertencia"
        mensajes.append("el contrato cambio sin subir la version")
    if not mensajes:
        mensajes.append("sin cambios estructurales frente a la version " + base.version)
    return [Hallazgo("COMPATIBILIDAD", estado, None, ". ".join(mensajes),
                     {"incompatibles": incompatibles, "aditivos": aditivos,
                      "version_base": base.version, "version_nueva": head.version}, False)]
