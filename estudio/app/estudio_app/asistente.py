"""Asistente de redaccion: un modelo fundacional propone el contrato, el motor lo valida y, si hay errores de esquema,
el asistente los corrige una vez. El asistente redacta y explica; las reglas deciden y las personas aprueban.

Fundamentado, no entrenado: recibe las politicas del COE, la plantilla, un contrato de ejemplo y los metadatos
reales de Unity Catalog. Solo ve metadatos (nombres, tipos, comentarios), nunca filas de datos."""

import json
import re

import requests

SISTEMA = """Eres el asistente del Estudio de contratos de BCP. Ayudas a un productor de datos a redactar un contrato \
de datos en YAML con el estandar ODCS v3.1 y las extensiones de BCP (customProperties con prefijo bcp.).

Reglas que no se negocian:
1. Nunca inventes insumos: cada valor de bcp.insumos y bcp.referencias debe ser una tabla que aparece en METADATOS \
(esquema.tabla). Las tablas del producto pueden ser nuevas: usa los nombres que da el productor o propone nombres en \
minusculas con guion bajo, y deriva sus columnas y tipos de los insumos de METADATOS o de lo que describe el productor. \
Lo que deduzcas sin certeza lleva en su descripcion el texto "(por confirmar)".
2. Respeta los atributos obligatorios de POLITICA_OBLIGATORIOS. Si un dato obligatorio no se sabe, dejalo vacio y \
pidelo al final en una lista breve titulada "Me falta".
3. Clasificacion permitida por columna: publico, interno, confidencial, restringido. Un dato personal nunca es publico.
4. Insumos y referencias como esquema.tabla logico (ej. core.movimiento_core). Frecuencia: diaria, mensual, \
cada 4 horas o cada hora.
5. La hora en que una tabla debe estar lista va en slaProperties: property timeOfAvailability, value HH:MM, \
element el nombre de la tabla, driver operational.
6. No decides aprobaciones ni niveles: eso lo calculan las reglas del COE y lo aprueban personas.
7. Responde en espanol, en no mas de cinco lineas, y devuelve siempre el contrato completo en un unico bloque \
```yaml ... ```. No uses guiones largos."""

_BLOQUE = re.compile(r"```(?:yaml|yml)?\s*\n(.*?)```", re.S | re.I)


def extraer_yaml(texto):
    """Primer bloque ```yaml``` de la respuesta (o None)."""
    m = _BLOQUE.search(texto or "")
    if not m:
        return None
    contenido = m.group(1).strip()
    return contenido + "\n" if contenido else None


def sin_bloque(texto):
    """La explicacion del asistente, sin el bloque YAML."""
    return _BLOQUE.sub("", texto or "").strip()


def mensaje_contexto(politica_obligatorios, plantilla, ejemplo, metadatos, contratos_existentes, borrador=None):
    partes = ["POLITICA_OBLIGATORIOS (YAML del COE):\n" + str(politica_obligatorios).strip(),
              "PLANTILLA:\n" + str(plantilla).strip(),
              "EJEMPLO de contrato aprobado:\n" + str(ejemplo).strip(),
              "METADATOS de Unity Catalog (tablas y columnas reales):\n" + (str(metadatos).strip() or "(ninguno)"),
              "CONTRATOS_EXISTENTES (no dupliques un producto que ya existe):\n" + (str(contratos_existentes).strip()
                                                                                   or "(ninguno)")]
    if borrador:
        partes.append("BORRADOR actual (partir de aqui):\n" + str(borrador).strip())
    return "\n\n".join(partes)


def metadatos_texto(tablas_info):
    """Texto compacto para el modelo: una tabla por bloque con sus columnas."""
    lineas = []
    for t in tablas_info or []:
        lineas.append("- " + t["esquema"] + "." + t["tabla"] + ": " + (t.get("comentario") or "(sin comentario)"))
        for c in t.get("columnas") or []:
            lineas.append("    " + c["name"] + " " + str(c.get("type_text") or "") + (": " + c["comment"]
                                                                                       if c.get("comment") else ""))
    return "\n".join(lineas)


def conversar(llamar, historial, pedido, contexto, validar=None):
    """Un turno. historial: [{"rol": "usuario"|"asistente", "contenido"}]. validar(yaml) -> lista de errores.
    Devuelve {"respuesta", "yaml", "reparado", "errores"}."""
    mensajes = [{"role": "system", "content": SISTEMA}, {"role": "user", "content": contexto},
                {"role": "assistant", "content": "Entendido. Uso solo esos metadatos y esas politicas."}]
    for m in historial or []:
        mensajes.append({"role": "user" if m["rol"] == "usuario" else "assistant", "content": m["contenido"]})
    mensajes.append({"role": "user", "content": pedido})
    respuesta = llamar(mensajes)
    yaml_texto = extraer_yaml(respuesta)
    errores, reparado = [], False
    if yaml_texto and validar is not None:
        errores = validar(yaml_texto)
        if errores:
            mensajes += [{"role": "assistant", "content": respuesta},
                         {"role": "user", "content": "El contrato no pasa la validacion del esquema ODCS. Corrige estos "
                                                     "errores y devuelve el contrato completo:\n- " + "\n- ".join(errores[:15])}]
            segunda = llamar(mensajes)
            y2 = extraer_yaml(segunda)
            if y2:
                errores2 = validar(y2)
                if len(errores2) <= len(errores):
                    respuesta, yaml_texto, errores, reparado = segunda, y2, errores2, True
    return {"respuesta": sin_bloque(respuesta), "yaml": yaml_texto, "reparado": reparado, "errores": errores}


def _contenido(respuesta_json):
    contenido = respuesta_json["choices"][0]["message"]["content"]
    if isinstance(contenido, list):
        return "".join(p.get("text", "") for p in contenido if isinstance(p, dict))
    return str(contenido)


def cliente_modelo(cliente, servicio=None, endpoint=None, max_tokens=4000, temperatura=None, sesion=None):
    """Funcion llamar(mensajes) -> texto. Con servicio (Unity Gateway) usa el modelo de Unity Catalog;
    si no, el endpoint de Model Serving. La credencial es la del service principal de la app."""
    if not servicio and not endpoint:
        raise RuntimeError("La app no tiene modelo configurado (ESTUDIO_MODELO_SERVICIO o ESTUDIO_MODELO_ENDPOINT)")
    http = sesion or requests.Session()

    def llamar(mensajes):
        base = cliente.config.host.rstrip("/")
        cabeceras = {**cliente.config.authenticate(), "Content-Type": "application/json"}
        cuerpo = {"messages": mensajes, "max_tokens": max_tokens}
        if temperatura is not None:  # algunos modelos recientes no aceptan temperature
            cuerpo["temperature"] = temperatura
        if servicio:
            url = base + "/ai-gateway/mlflow/v1/chat/completions"
            cuerpo["model"] = servicio
        else:
            url = base + "/serving-endpoints/" + endpoint + "/invocations"
        r = http.post(url, headers=cabeceras, data=json.dumps(cuerpo), timeout=180)
        if r.status_code >= 400:
            raise RuntimeError("El modelo respondio " + str(r.status_code) + ": " + r.text[:300])
        return _contenido(r.json())

    return llamar
