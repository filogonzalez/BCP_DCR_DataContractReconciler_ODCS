"""Plantilla de contrato en Excel y en YAML, y conversion Excel <-> contrato ODCS v3.1 con las extensiones de BCP.

El Excel es una vista para quien hoy trabaja en hojas de calculo; la fuente de verdad es el YAML ODCS."""

import yaml

from estudio_app import xlsx

HOJA_CONTRATO = "Contrato"
HOJA_TABLAS = "Tablas"
HOJA_COLUMNAS = "Columnas"
HOJA_CALIDAD = "Calidad"
HOJA_INSTRUCCIONES = "Instrucciones"

CAMPOS_CONTRATO = [
    ("id", "Identificador del producto, en minusculas y con guion bajo (ej. cuentas_saldos)"),
    ("nombre", "Nombre del producto para la ficha"),
    ("version", "Version del contrato (ej. 1.0.0)"),
    ("dominio", "Dominio de negocio (ej. banca_personas)"),
    ("producto", "Producto de datos (normalmente igual al id)"),
    ("proposito", "Para que sirve el producto"),
    ("uso", "Usos permitidos y restricciones"),
    ("limitaciones", "Lo que el producto no incluye"),
    ("equipo", "Nombre del equipo responsable"),
    ("responsable", "Usuario responsable del producto"),
    ("steward", "Custodio de datos del dominio"),
    ("grupo_lectura", "Grupo de lectura que otorga el acceso"),
    ("slo_disponibilidad", "Disponibilidad objetivo en porcentaje (ej. 99.5)"),
    ("usos_permitidos", "Lista separada por comas (ej. analitica_interna, reportes_gestion)"),
    ("consumidores", "Areas consumidoras, separadas por comas"),
]
COLUMNAS_TABLAS = ["tabla", "descripcion", "modulo", "frecuencia", "horario", "disponible_antes_de", "insumos",
                   "referencias", "transformacion"]
COLUMNAS_COLUMNAS = ["tabla", "columna", "tipo_fisico", "tipo_logico", "descripcion", "clasificacion", "requerida",
                     "clave_primaria"]
COLUMNAS_CALIDAD = ["tabla", "descripcion", "consulta_sql", "debe_ser"]
INSTRUCCIONES = [
    ["Plantilla de contrato de datos de BCP (ODCS v3.1)"],
    ["1. Complete la hoja Contrato con los datos del producto."],
    ["2. Una fila por tabla en Tablas. Frecuencia: diaria, mensual, cada 4 horas, cada hora."],
    ["3. Una fila por columna en Columnas. Clasificacion: publico, interno, confidencial, restringido."],
    ["4. Reglas de calidad en Calidad: una consulta que cuenta filas malas y el valor que debe dar (normalmente 0)."],
    ["5. Suba el archivo en el Estudio de contratos: lo convierte a YAML y lo revisa antes de pedir aprobacion."],
    ["Las listas (insumos, referencias, usos) van separadas por comas. Insumos como esquema.tabla."],
]


def _lista(texto):
    return [p.strip() for p in str(texto or "").split(",") if p.strip()]


def _si(texto):
    return str(texto or "").strip().lower() in ("si", "sí", "s", "true", "1", "x", "yes")


def plantilla_excel(contrato_id=""):
    """Bytes de la plantilla, con una fila de ejemplo por hoja. contrato_id prellena el id si se conoce."""
    hojas = [
        (HOJA_INSTRUCCIONES, INSTRUCCIONES),
        (HOJA_CONTRATO, [["campo", "valor", "ayuda"]] + [[c, contrato_id if c == "id" else "", ayuda] for c, ayuda in CAMPOS_CONTRATO]),
        (HOJA_TABLAS, [COLUMNAS_TABLAS,
                       ["saldo_diario", "Saldo al cierre del dia por cuenta", "ahorros", "diaria", "06:00", "09:00",
                        "core.movimiento_core", "core.cuentas", "transformaciones/<producto>/saldo_diario.sql"]]),
        (HOJA_COLUMNAS, [COLUMNAS_COLUMNAS,
                         ["saldo_diario", "fecha", "DATE", "date", "Fecha del saldo", "interno", "si", "si"]]),
        (HOJA_CALIDAD, [COLUMNAS_CALIDAD,
                        ["saldo_diario", "Sin saldos nulos",
                         "SELECT COUNT(*) FROM ${object} WHERE saldo_cierre IS NULL", "0"]]),
    ]
    anchos = {HOJA_INSTRUCCIONES: [110], HOJA_CONTRATO: [22, 50, 70], HOJA_TABLAS: [22, 40, 14, 14, 10, 18, 30, 24, 44],
              HOJA_COLUMNAS: [22, 22, 16, 14, 44, 16, 10, 14], HOJA_CALIDAD: [22, 36, 70, 10]}
    return xlsx.escribir(hojas, anchos)


def plantilla_yaml(contrato_id="nuevo_producto"):
    """Esqueleto YAML con los atributos obligatorios de BCP; los valores vacios los completa el productor."""
    datos = {
        "apiVersion": "v3.1.0", "kind": "DataContract", "id": contrato_id, "name": "", "version": "0.1.0",
        "status": "draft", "tenant": "BCP", "domain": "", "dataProduct": contrato_id,
        "description": {"purpose": "", "usage": "", "limitations": ""},
        "team": {"name": "", "members": [{"username": "", "role": "owner"}, {"username": "", "role": "steward"}]},
        "servers": [{"server": "dev", "type": "databricks", "environment": "dev", "catalog": "bcp_dev",
                     "schema": contrato_id}],
        "slaProperties": [{"property": "availability", "value": 99.5, "unit": "percent"}],
        "customProperties": [{"property": "bcp.grupo_lectura", "value": ""},
                             {"property": "bcp.slo_disponibilidad", "value": "99.5"},
                             {"property": "bcp.usos_permitidos", "value": []},
                             {"property": "bcp.consumidores", "value": []}],
        "schema": [{
            "name": "tabla_1", "physicalName": "tabla_1", "logicalType": "object", "description": "",
            "customProperties": [{"property": "bcp.modulo", "value": ""}, {"property": "bcp.frecuencia", "value": "diaria"},
                                 {"property": "bcp.horario", "value": "06:00"}, {"property": "bcp.insumos", "value": []},
                                 {"property": "bcp.transformacion", "value": ""}],
            "properties": [{"name": "columna_1", "physicalType": "STRING", "logicalType": "string", "description": "",
                            "classification": "interno"}],
        }],
    }
    return a_yaml(datos)


def a_yaml(datos):
    return yaml.safe_dump(datos, sort_keys=False, allow_unicode=True, width=120)


def _filas_a_dicts(filas):
    if not filas:
        return []
    cabecera = [str(c).strip().lower() for c in filas[0]]
    salida = []
    for fila in filas[1:]:
        if not any(str(v).strip() for v in fila):
            continue
        salida.append({cabecera[i]: (fila[i] if i < len(fila) else "") for i in range(len(cabecera)) if cabecera[i]})
    return salida


def desde_excel(datos_xlsx):
    """Bytes de un Excel con la plantilla -> (dict ODCS, avisos). Los avisos dicen que falto o se ignoro."""
    hojas = xlsx.leer(datos_xlsx)
    avisos = []
    faltan = [h for h in (HOJA_CONTRATO, HOJA_TABLAS, HOJA_COLUMNAS) if h not in hojas]
    if faltan:
        raise ValueError("El Excel no tiene las hojas de la plantilla: " + ", ".join(faltan))
    campos = {}
    for fila in hojas[HOJA_CONTRATO][1:]:
        if fila and str(fila[0]).strip():
            campos[str(fila[0]).strip().lower()] = fila[1] if len(fila) > 1 else ""
    cid = str(campos.get("id") or "").strip()
    if not cid:
        raise ValueError("La hoja Contrato no tiene id")
    miembros = []
    if campos.get("responsable"):
        miembros.append({"username": campos["responsable"], "role": "owner"})
    if campos.get("steward"):
        miembros.append({"username": campos["steward"], "role": "steward"})
    props = [{"property": "bcp.grupo_lectura", "value": campos.get("grupo_lectura", "")},
             {"property": "bcp.slo_disponibilidad", "value": str(campos.get("slo_disponibilidad") or "")},
             {"property": "bcp.usos_permitidos", "value": _lista(campos.get("usos_permitidos"))},
             {"property": "bcp.consumidores", "value": _lista(campos.get("consumidores"))}]
    contrato = {
        "apiVersion": "v3.1.0", "kind": "DataContract", "id": cid, "name": campos.get("nombre") or cid,
        "version": campos.get("version") or "0.1.0", "status": "draft", "tenant": "BCP",
        "domain": campos.get("dominio", ""), "dataProduct": campos.get("producto") or cid,
        "description": {"purpose": campos.get("proposito", ""), "usage": campos.get("uso", ""),
                        "limitations": campos.get("limitaciones", "")},
        "team": {"name": campos.get("equipo", ""), "members": miembros},
        "servers": [{"server": "dev", "type": "databricks", "environment": "dev", "catalog": "bcp_dev",
                     "schema": campos.get("producto") or cid}],
        "customProperties": props,
        "schema": [],
    }
    slas = []
    try:
        slo = float(str(campos.get("slo_disponibilidad") or "").replace(",", "."))
        slas.append({"property": "availability", "value": slo, "unit": "percent"})
    except ValueError:
        pass
    columnas = _filas_a_dicts(hojas.get(HOJA_COLUMNAS, []))
    calidad = _filas_a_dicts(hojas.get(HOJA_CALIDAD, []))
    for t in _filas_a_dicts(hojas.get(HOJA_TABLAS, [])):
        nombre = str(t.get("tabla") or "").strip()
        if not nombre:
            continue
        tprops = [{"property": "bcp.modulo", "value": t.get("modulo", "")},
                  {"property": "bcp.frecuencia", "value": t.get("frecuencia", "")},
                  {"property": "bcp.horario", "value": t.get("horario", "")},
                  {"property": "bcp.insumos", "value": _lista(t.get("insumos"))}]
        if _lista(t.get("referencias")):
            tprops.append({"property": "bcp.referencias", "value": _lista(t.get("referencias"))})
        tprops.append({"property": "bcp.transformacion", "value": t.get("transformacion", "")})
        props_col = []
        for c in columnas:
            if str(c.get("tabla") or "").strip() != nombre:
                continue
            col = {"name": c.get("columna", ""), "physicalType": c.get("tipo_fisico", ""),
                   "logicalType": c.get("tipo_logico") or "string", "description": c.get("descripcion", ""),
                   "classification": c.get("clasificacion", "")}
            if _si(c.get("requerida")):
                col["required"] = True
            if _si(c.get("clave_primaria")):
                col["primaryKey"] = True
            props_col.append(col)
        if not props_col:
            avisos.append("La tabla " + nombre + " no tiene columnas en la hoja Columnas")
        tabla = {"name": nombre, "physicalName": nombre, "logicalType": "object", "description": t.get("descripcion", ""),
                 "customProperties": tprops, "properties": props_col}
        reglas = []
        for q in calidad:
            if str(q.get("tabla") or "").strip() != nombre or not q.get("consulta_sql"):
                continue
            valor = str(q.get("debe_ser") or "0").strip()
            reglas.append({"type": "sql", "description": q.get("descripcion", ""), "query": q["consulta_sql"],
                           "mustBe": int(valor) if valor.lstrip("-").isdigit() else valor})
        if reglas:
            tabla["quality"] = reglas
        contrato["schema"].append(tabla)
        if str(t.get("disponible_antes_de") or "").strip():
            slas.append({"property": "timeOfAvailability", "value": str(t["disponible_antes_de"]).strip(),
                         "element": nombre, "driver": "operational",
                         "description": "Lista antes de las " + str(t["disponible_antes_de"]).strip() + " (America/Lima)"})
    if slas:
        contrato["slaProperties"] = slas
    if not contrato["schema"]:
        avisos.append("El Excel no tiene tablas en la hoja Tablas")
    return contrato, avisos


def _prop(lista, clave, defecto=""):
    for p in lista or []:
        if isinstance(p, dict) and p.get("property") == clave:
            return p.get("value", defecto)
    return defecto


def _texto_lista(valor):
    if isinstance(valor, list):
        return ", ".join(str(v) for v in valor)
    return "" if valor is None else str(valor)


def a_excel(contrato):
    """Contrato ODCS (dict) -> bytes de Excel con la misma estructura de la plantilla."""
    miembros = (contrato.get("team") or {}).get("members") or []
    rol = {m.get("role"): m.get("username") for m in miembros if isinstance(m, dict)}
    props = contrato.get("customProperties") or []
    desc = contrato.get("description") or {}
    valores = {"id": contrato.get("id"), "nombre": contrato.get("name"), "version": contrato.get("version"),
               "dominio": contrato.get("domain"), "producto": contrato.get("dataProduct"),
               "proposito": desc.get("purpose"), "uso": desc.get("usage"), "limitaciones": desc.get("limitations"),
               "equipo": (contrato.get("team") or {}).get("name"), "responsable": rol.get("owner"),
               "steward": rol.get("steward"), "grupo_lectura": _prop(props, "bcp.grupo_lectura"),
               "slo_disponibilidad": _prop(props, "bcp.slo_disponibilidad"),
               "usos_permitidos": _texto_lista(_prop(props, "bcp.usos_permitidos", [])),
               "consumidores": _texto_lista(_prop(props, "bcp.consumidores", []))}
    hoja_contrato = [["campo", "valor", "ayuda"]] + [[c, _texto_lista(valores.get(c)), a] for c, a in CAMPOS_CONTRATO]
    disponible = {s.get("element"): s.get("value") for s in contrato.get("slaProperties") or []
                  if isinstance(s, dict) and s.get("property") == "timeOfAvailability"}
    tablas, columnas, calidad = [COLUMNAS_TABLAS], [COLUMNAS_COLUMNAS], [COLUMNAS_CALIDAD]
    for t in contrato.get("schema") or []:
        tp = t.get("customProperties") or []
        tablas.append([t.get("name"), t.get("description"), _prop(tp, "bcp.modulo"), _prop(tp, "bcp.frecuencia"),
                       _prop(tp, "bcp.horario"), disponible.get(t.get("name"), ""),
                       _texto_lista(_prop(tp, "bcp.insumos", [])), _texto_lista(_prop(tp, "bcp.referencias", [])),
                       _prop(tp, "bcp.transformacion")])
        for c in t.get("properties") or []:
            columnas.append([t.get("name"), c.get("name"), c.get("physicalType"), c.get("logicalType"),
                             c.get("description"), c.get("classification"), "si" if c.get("required") else "",
                             "si" if c.get("primaryKey") else ""])
        for q in t.get("quality") or []:
            calidad.append([t.get("name"), q.get("description"), q.get("query"), str(q.get("mustBe", ""))])
    return xlsx.escribir([(HOJA_INSTRUCCIONES, INSTRUCCIONES), (HOJA_CONTRATO, hoja_contrato), (HOJA_TABLAS, tablas),
                          (HOJA_COLUMNAS, columnas), (HOJA_CALIDAD, calidad)],
                         {HOJA_INSTRUCCIONES: [110], HOJA_CONTRATO: [22, 50, 70], HOJA_TABLAS: [22, 40, 14, 14, 10, 18, 30, 24, 44],
                          HOJA_COLUMNAS: [22, 22, 16, 14, 44, 16, 10, 14], HOJA_CALIDAD: [22, 36, 70, 10]})
