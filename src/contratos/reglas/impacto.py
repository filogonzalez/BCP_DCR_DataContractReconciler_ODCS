"""IMPACTO: activos que dependen de tablas cuya definicion cambio. Dependientes de contratos y de linaje, sin duplicados."""

from contratos.reglas import Hallazgo, plural


def evaluar(ctx):
    if not ctx.tablas_cambiadas:
        return [Hallazgo("IMPACTO", "ok", None, "Ninguna tabla existente cambio su definicion",
                         {"dependientes": 0}, False)]
    head = ctx.contrato
    cambiadas = {}
    for nombre in ctx.tablas_cambiadas:
        tabla = head.tabla(nombre)
        if tabla is None:
            continue
        cambiadas[ctx.clave_esquema(head, nombre)] = ctx.nombre_completo(head, nombre)

    encontrados = {}
    orden = []

    def agregar(clave, dependiente):
        if clave not in encontrados:
            encontrados[clave] = dependiente
            orden.append(clave)

    # Dependientes declarados en contratos del repo y del registro (insumos o referencias).
    for contrato in ctx.contratos.values():
        for tabla in contrato.tablas:
            declarados = set(tabla.insumos) | set(tabla.referencias)
            for clave_esq, completo_origen in cambiadas.items():
                if clave_esq not in declarados:
                    continue
                completo = ctx.nombre_completo(contrato, tabla.nombre)
                if completo == completo_origen:
                    continue
                agregar(completo, {"nombre": ctx.clave_esquema(contrato, tabla.nombre),
                                   "tipo": "tabla", "via": "contrato",
                                   "por": "contrato " + str(contrato.id), "completo": completo})

    # Dependientes desde linaje: tablas destino y tableros, sin contar jobs ni consultas.
    sin_linaje = ctx.linaje is None
    # Solo se excluyen las tablas de gobierno (contratos, control, Collibra): no todo el catalogo.
    excluidos = (ctx.contexto.catalogo + "." + ctx.contexto.esquema_gobierno + ".",
                 ctx.contexto.catalogo + "." + ctx.contexto.esquema_collibra + ".")
    if not sin_linaje:
        for completo_origen in cambiadas.values():
            for fila in ctx.linaje.filas(completo_origen) or []:
                tipo_entidad = fila.get("entity_type")
                destino = fila.get("target_table_full_name")
                if tipo_entidad == "DASHBOARD_V3":
                    nombre = fila.get("entity_nombre")
                    if not nombre:
                        resolver = getattr(ctx.linaje, "nombre_tablero", None)
                        nombre = resolver(fila.get("entity_id")) if resolver else str(fila.get("entity_id"))
                        if nombre is None:  # tablero borrado: ya no depende de la tabla
                            continue
                    agregar("tablero:" + nombre, {"nombre": nombre, "tipo": "tablero", "via": "linaje",
                                                  "por": "tablero " + str(fila.get("entity_id")),
                                                  "completo": None})
                    continue
                if not destino or destino == completo_origen or destino.startswith(excluidos):
                    continue
                # Nombre logico para mostrar; ocultar tambien cubre tablas de otros esquemas del catalogo.
                nombre = ctx.contexto.ocultar(destino)
                por = tipo_entidad.lower() + " " + str(fila.get("entity_id")) if tipo_entidad else "linaje"
                agregar(destino, {"nombre": nombre, "tipo": "tabla", "via": "linaje", "por": por,
                                  "completo": destino})

    dependientes = []
    for clave in orden:
        dependientes.append(encontrados[clave])
    dependientes.sort(key=lambda d: (d["nombre"], d["tipo"]))
    ctx.dependientes = dependientes
    if dependientes:
        ctx.disparadores.add("dependientes_afectados")

    detalle_linaje = ("" if not sin_linaje else "; linaje no disponible, solo insumos declarados")
    if dependientes:
        lista = "; ".join("{} ({}, {})".format(d["nombre"], d["tipo"], d["via"]) for d in dependientes)
        mensaje = plural(len(dependientes), "activo dependiente", "activos dependientes") + ": " + lista + detalle_linaje
    else:
        mensaje = "sin activos dependientes" + detalle_linaje
    estado = "advertencia" if dependientes else ("omitida" if sin_linaje else "ok")
    return [Hallazgo("IMPACTO", estado, None, mensaje,
                     {"dependientes": len(dependientes), "linaje": not sin_linaje}, False)]
