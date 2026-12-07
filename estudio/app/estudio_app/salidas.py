"""Una fuente, varias salidas: la ficha del producto, los monitores para Monte Carlo y el listing del Marketplace privado,
todo desde el mismo contrato. Los formatos de Monte Carlo y del listing son de referencia: se ajustan a la libreria
de BCP y al API de su Marketplace privado cuando los conozcamos."""

import json

import yaml

VENTANA_FRECUENCIA_MIN = {"cada hora": 90, "cada 4 horas": 300, "diaria": 1560, "semanal": 11520, "mensual": 46080}


def _props(lista):
    return {p.get("property"): p.get("value") for p in lista or [] if isinstance(p, dict)}


def _rol(contrato, rol):
    for m in (contrato.get("team") or {}).get("members") or []:
        if isinstance(m, dict) and m.get("role") == rol:
            return m.get("username")
    return None


def disponibilidad(contrato):
    """{tabla: "HH:MM"} desde slaProperties timeOfAvailability."""
    return {s.get("element"): str(s.get("value")) for s in contrato.get("slaProperties") or []
            if isinstance(s, dict) and s.get("property") == "timeOfAvailability" and s.get("element")}


def ficha(contrato, ambiente="dev", aprobaciones=None, cumplimiento=None):
    """Lo publicable del producto. Nunca detalles de infraestructura ni de seguridad (grupos, mascaras)."""
    props = _props(contrato.get("customProperties"))
    desc = contrato.get("description") or {}
    hora = disponibilidad(contrato)
    tablas = []
    for t in contrato.get("schema") or []:
        tp = _props(t.get("customProperties"))
        tablas.append({"tabla": t.get("name"), "descripcion": t.get("description") or "", "modulo": tp.get("bcp.modulo"),
                       "frecuencia": tp.get("bcp.frecuencia"), "disponible_antes_de": hora.get(t.get("name")),
                       "columnas": len(t.get("properties") or []), "reglas_calidad": len(t.get("quality") or [])})
    modulos = sorted({t["modulo"] for t in tablas if t.get("modulo")})
    return {
        "contrato_id": contrato.get("id"), "version": contrato.get("version"), "ambiente": ambiente,
        "titulo": contrato.get("name") or contrato.get("id"), "dominio": contrato.get("domain"),
        "producto": contrato.get("dataProduct"), "descripcion": desc.get("purpose") or "",
        "uso": desc.get("usage") or "", "limitaciones": desc.get("limitations") or "",
        "responsable": _rol(contrato, "owner"), "steward": _rol(contrato, "steward"),
        "equipo": (contrato.get("team") or {}).get("name"), "slo_disponibilidad": props.get("bcp.slo_disponibilidad"),
        "usos_permitidos": props.get("bcp.usos_permitidos") or [], "modulos": modulos, "tablas": tablas,
        "aprobaciones": aprobaciones or [], "cumplimiento": cumplimiento,
    }


def monitores_montecarlo(contrato, esquema_logico=None):
    """Monitores como codigo desde el contrato: frescura por tabla y una regla SQL por cada regla de calidad."""
    esquema = esquema_logico or contrato.get("dataProduct") or contrato.get("id")
    hora = disponibilidad(contrato)
    frescura, sql = [], []
    for t in contrato.get("schema") or []:
        nombre = t.get("name")
        tp = _props(t.get("customProperties"))
        frecuencia = str(tp.get("bcp.frecuencia") or "diaria")
        monitor = {"name": contrato.get("id") + "_" + nombre + "_frescura",
                   "description": "Frescura de " + nombre + " segun su contrato (" + frecuencia + ")",
                   "table": esquema + "." + nombre,
                   "freshness_threshold_minutes": VENTANA_FRECUENCIA_MIN.get(frecuencia, 1560)}
        if hora.get(nombre):
            monitor["deadline"] = {"time": hora[nombre], "timezone": "America/Lima",
                                   "description": "Lista antes de las " + hora[nombre]}
        frescura.append(monitor)
        for i, q in enumerate(t.get("quality") or [], start=1):
            if q.get("type") != "sql" or not q.get("query"):
                continue
            sql.append({"name": contrato.get("id") + "_" + nombre + "_calidad_" + str(i),
                        "description": q.get("description") or "Regla de calidad del contrato",
                        "sql": str(q["query"]).replace("${object}", esquema + "." + nombre),
                        "alert_condition": {"operator": "NOT_EQUAL", "threshold": q.get("mustBe", 0)}})
    documento = {"montecarlo": {"namespace": "contratos_" + str(contrato.get("id")),
                                "freshness": frescura, "custom_sql": sql}}
    cabecera = ("# Generado desde el contrato " + str(contrato.get("id")) + " v" + str(contrato.get("version"))
                + " por el Estudio de contratos.\n# Formato de referencia: se ajusta a la libreria de BCP que llama a"
                " Monte Carlo.\n")
    return cabecera + yaml.safe_dump(documento, sort_keys=False, allow_unicode=True, width=120)


def listing_marketplace(contrato):
    """Estructura de referencia de un listing privado: resumen, detalle y las tablas que se comparten."""
    f = ficha(contrato)
    return json.dumps({
        "nota": "Estructura de referencia generada desde el contrato; se ajusta al API del Marketplace privado de BCP.",
        "summary": {"name": f["titulo"], "subtitle": f["descripcion"][:120], "listing_type": "PRIVATE",
                    "categories": [f["dominio"]] if f["dominio"] else []},
        "detail": {"description": f["descripcion"] + ("\n\nUso: " + f["uso"] if f["uso"] else ""),
                   "terms": "Usos permitidos: " + ", ".join(str(u) for u in f["usos_permitidos"]),
                   "owner": f["responsable"], "version": f["version"],
                   "update_frequency": sorted({str(t["frecuencia"]) for t in f["tablas"] if t.get("frecuencia")})},
        "share": {"name": "contrato_" + str(f["contrato_id"]), "tables": [t["tabla"] for t in f["tablas"]]},
    }, ensure_ascii=False, indent=2)
