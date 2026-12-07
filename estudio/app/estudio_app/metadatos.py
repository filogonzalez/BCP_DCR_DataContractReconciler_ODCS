"""Lectura de Unity Catalog para el Estudio: tablas, columnas, contratos registrados y activos de negocio.

Todo pasa por el ejecutor del motor (SQL warehouse) con nombres resueltos por el Contexto, nunca escritos a mano."""

import copy

TIPO_LOGICO = (("DECIMAL", "number"), ("DOUBLE", "number"), ("FLOAT", "number"), ("BIGINT", "integer"),
               ("SMALLINT", "integer"), ("TINYINT", "integer"), ("INT", "integer"), ("BOOLEAN", "boolean"),
               ("TIMESTAMP", "timestamp"), ("DATE", "date"), ("ARRAY", "array"), ("STRUCT", "object"),
               ("MAP", "object"))


def tipo_logico(tipo_fisico):
    t = str(tipo_fisico or "").upper()
    for prefijo, logico in TIPO_LOGICO:
        if t.startswith(prefijo):
            return logico
    return "string"


class Metadatos:
    def __init__(self, ejecutor, contexto):
        self.ejecutor = ejecutor
        self.contexto = contexto

    def _vista(self, nombre):
        return self.contexto.catalogo + ".information_schema." + nombre

    def esquemas_logicos(self):
        return sorted(self.contexto.esquemas)

    def tablas(self, esquema_logico):
        filas = self.ejecutor.ejecutar(
            "SELECT table_name, comment FROM IDENTIFIER(:v) WHERE table_schema = :e ORDER BY table_name",
            {"v": self._vista("tables"), "e": self.contexto.esquema_fisico(esquema_logico)})
        return [{"tabla": f["table_name"], "comentario": f.get("comment") or ""} for f in filas]

    def columnas(self, esquema_logico, tabla):
        filas = self.ejecutor.ejecutar(
            "SELECT column_name, full_data_type, comment, is_nullable FROM IDENTIFIER(:v) "
            "WHERE table_schema = :e AND table_name = :t ORDER BY ordinal_position",
            {"v": self._vista("columns"), "e": self.contexto.esquema_fisico(esquema_logico), "t": tabla})
        return [{"name": f["column_name"], "type_text": str(f.get("full_data_type") or "").upper(),
                 "comment": f.get("comment") or "", "nullable": str(f.get("is_nullable")).upper() == "YES"}
                for f in filas]

    def contratos_vigentes(self, ambiente=None):
        ambiente = ambiente or self.contexto.ambiente
        return self.ejecutor.ejecutar(
            "SELECT contrato_id, version, nombre, dominio, producto, responsable, yaml, commit_sha, pr_numero, "
            "CAST(vigente_desde AS STRING) AS vigente_desde FROM IDENTIFIER(:t) "
            "WHERE ambiente = :a AND es_vigente = true ORDER BY contrato_id",
            {"t": self.contexto.tabla_gobierno("contratos"), "a": ambiente})

    def version_registrada(self, contrato_id, version, ambiente=None):
        """Fila del registro si esa version del contrato quedo desplegada en el ambiente (vigente o no)."""
        ambiente = ambiente or self.contexto.ambiente
        filas = self.ejecutor.ejecutar(
            "SELECT contrato_id, version, es_vigente, commit_sha, pr_numero, "
            "CAST(vigente_desde AS STRING) AS vigente_desde FROM IDENTIFIER(:t) "
            "WHERE contrato_id = :c AND version = :v AND ambiente = :a ORDER BY vigente_desde DESC LIMIT 1",
            {"t": self.contexto.tabla_gobierno("contratos"), "c": contrato_id, "v": version, "a": ambiente})
        return filas[0] if filas else None

    def activos_negocio(self, producto):
        return self.ejecutor.ejecutar(
            "SELECT producto, tabla, columna, dominio, responsable, steward, terminos, clasificacion, certificacion, "
            "descripcion_negocio, aprobado FROM IDENTIFIER(:t) WHERE producto = :p",
            {"t": self.contexto.tabla_collibra("activos_negocio"), "p": producto})


def esqueleto(producto, esquema_logico, tablas_info, activos=None):
    """Contrato ODCS desde tablas de Unity Catalog (lo tecnico) y activos de Collibra (lo de negocio).
    tablas_info: [{"tabla", "comentario", "columnas": [{"name", "type_text", "comment", "nullable"}]}].
    Devuelve (contrato, faltantes)."""
    from contratos import collibra
    schema = []
    for info in tablas_info:
        cols = []
        for c in info.get("columnas") or []:
            col = {"name": c["name"], "physicalType": c.get("type_text") or "",
                   "logicalType": tipo_logico(c.get("type_text")), "description": c.get("comment") or "",
                   "classification": ""}
            if c.get("nullable") is False:
                col["required"] = True
            cols.append(col)
        schema.append({"name": info["tabla"], "physicalName": info["tabla"], "logicalType": "object",
                       "description": info.get("comentario") or "",
                       "customProperties": [{"property": "bcp.modulo", "value": ""},
                                            {"property": "bcp.frecuencia", "value": "diaria"},
                                            {"property": "bcp.horario", "value": ""},
                                            {"property": "bcp.insumos", "value": []},
                                            {"property": "bcp.transformacion",
                                             "value": "transformaciones/" + producto + "/" + info["tabla"] + ".sql"}],
                       "properties": cols})
    contrato = {"apiVersion": "v3.1.0", "kind": "DataContract", "id": producto, "name": producto, "version": "0.1.0",
                "status": "draft", "tenant": "BCP", "domain": "", "dataProduct": producto,
                "description": {"purpose": "", "usage": "", "limitations": ""},
                "team": {"name": "", "members": []},
                "servers": [{"server": "dev", "type": "databricks", "environment": "dev", "catalog": "bcp_dev",
                             "schema": esquema_logico}],
                "slaProperties": [{"property": "availability", "value": 99.5, "unit": "percent"}],
                "customProperties": [{"property": "bcp.grupo_lectura", "value": ""},
                                     {"property": "bcp.slo_disponibilidad", "value": "99.5"},
                                     {"property": "bcp.usos_permitidos", "value": []},
                                     {"property": "bcp.consumidores", "value": []}],
                "schema": schema}
    faltantes = []
    if activos:
        propuestos, faltantes = collibra.completar(contrato, activos)
        contrato = aplicar_propuestas(contrato, propuestos)
        por_columna = {(a.get("tabla"), a.get("columna")): a for a in activos if a.get("columna")}
        for t in contrato["schema"]:
            for c in t["properties"]:
                a = por_columna.get((t["name"], c["name"]))
                if a and a.get("clasificacion") and not c.get("classification"):
                    c["classification"] = a["clasificacion"]
                if a and a.get("descripcion_negocio") and not c.get("description"):
                    c["description"] = a["descripcion_negocio"]
        stewards = sorted({a.get("steward") for a in activos if a.get("steward")})
        if stewards and not any(m.get("role") == "steward" for m in contrato["team"]["members"]):
            contrato["team"]["members"].append({"username": stewards[0], "role": "steward"})
    return contrato, faltantes


def aplicar_propuestas(contrato, propuestos):
    """Version en memoria de collibra.aplicar_propuestas (no escribe archivos)."""
    datos = copy.deepcopy(contrato)
    for clave, valor in propuestos.items():
        if clave == "domain":
            datos["domain"] = valor
        elif clave == "description.purpose":
            datos.setdefault("description", {})["purpose"] = valor
        elif clave == "team.members.owner":
            datos.setdefault("team", {}).setdefault("members", []).insert(0, {"username": valor, "role": "owner"})
    return datos
