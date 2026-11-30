"""Informe Markdown del control (INTERFAZ 7.2), evidencia.json y resumen del plan de despliegue."""

import json

from contratos.reglas import ETIQUETA_REGLA, ICONOS, plural

MARCADOR = "<!-- control-contratos -->"
ETIQUETA_NIVEL = {
    "NIVEL_1": "NIVEL 1 · aprueba el responsable del producto",
    "NIVEL_2": "NIVEL 2 · aprueba el COE",
    "NIVEL_3": "NIVEL 3 · aprueban el COE y Gobierno de datos",
    "BLOQUEADO": "BLOQUEADO · corrige los fallos antes de pedir aprobación",
}
VERBO_ACCION = {"create": "crear", "update": "actualizar", "delete": "borrar", "recreate": "recrear"}


def _celda(texto):
    return str(texto).replace("|", "/").replace("\n", " ")


def _texto_hallazgo(h):
    prefijo = h.codigo + " · " if h.codigo else ""
    return _celda(prefijo + h.mensaje)


def _titulo(r):
    if r.version_base is None:
        return "### Control de contratos · " + r.contrato_id + " v" + r.version_nueva + " (contrato nuevo)"
    return "### Control de contratos · " + r.contrato_id + " v" + r.version_base + " → v" + r.version_nueva


def _seccion(r, ejecucion_id, sha):
    lineas = [_titulo(r), "**Resultado: " + ETIQUETA_NIVEL.get(r.nivel, r.nivel) + "**", "",
              "| | Regla | Resultado |", "|---|---|---|"]
    for h in r.hallazgos:
        lineas.append("| " + ICONOS[h.estado] + " | " + ETIQUETA_REGLA.get(h.regla_id, h.regla_id) + " | "
                      + _texto_hallazgo(h) + " |")
    lineas.append("")
    if r.dependientes:
        lista = "; ".join("{} ({}, {})".format(d["nombre"], d["tipo"], d["via"]) for d in r.dependientes)
        lineas.append("**Impacto:** " + plural(len(r.dependientes), "activo dependiente", "activos dependientes")
                      + ": " + lista)
    else:
        lineas.append("**Impacto:** sin activos dependientes")
    ia = [h.mensaje for h in r.hallazgos if h.es_evidencia_ia]
    if ia:
        lineas.append("**Evidencia IA (no decide):** " + "; ".join(ia))
    corto = (ejecucion_id or "")[:8]
    commit = (sha or "")[:7] or "sin commit"
    lineas.append("**Evidencia:** ejecución " + corto + " · contrato v" + r.version_nueva + " · commit " + commit)
    return lineas


def _lista_rutas(rutas, maximo=6):
    visibles = ", ".join("`" + _celda(r) + "`" for r in rutas[:maximo])
    resto = len(rutas) - maximo
    return visibles + (" y " + plural(resto, "archivo más", "archivos más") if resto > 0 else "")


def _seccion_fuera(fuera):
    lineas = ["### Cambios fuera de los contratos", "**Resultado: " + ETIQUETA_NIVEL.get(fuera.nivel, fuera.nivel) + "**", ""]
    if fuera.plataforma:
        lineas.append("**Reglas del control o plataforma:** " + _lista_rutas(fuera.plataforma)
                      + ". Las reglas del control no cambian sin el COE, y el PR se evalúa con las de main.")
    if fuera.productos:
        lineas.append("**Transformaciones sin cambio de contrato:** " + ", ".join(fuera.productos)
                      + ". Aprueba el responsable de cada producto.")
    return lineas


def markdown(resultados, ejecucion_id, sha, fuera=None):
    """Texto del informe. La primera linea es el marcador de sticky comment; las secciones van separadas por una linea en blanco."""
    hay_fuera = fuera is not None and not fuera.vacio
    if not resultados and not hay_fuera:
        return MARCADOR + "\n### Control de contratos · sin cambios en contratos\n"
    bloques = ["\n".join(_seccion(r, ejecucion_id, sha)) for r in resultados]
    if hay_fuera:
        bloques.append("\n".join(_seccion_fuera(fuera)))
    return MARCADOR + "\n" + "\n\n".join(bloques) + "\n"


def evidencia_json(datos):
    return json.dumps(datos, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def resumen_plan(plan_bundle=None, plan_uc=None):
    """Linea '**Plan en <ambiente>:** ...' a partir del plan del bundle (JSON de bundle plan) y del plan UC."""
    cuenta = {}
    for clave, datos in sorted(((plan_bundle or {}).get("plan") or {}).items()):
        partes = clave.split(".")
        recurso = partes[1] if len(partes) > 1 else "recurso"
        accion = (datos or {}).get("action")
        if accion in VERBO_ACCION:
            cuenta[(accion, recurso)] = cuenta.get((accion, recurso), 0) + 1
    partes_txt = []
    for (accion, recurso) in sorted(cuenta):
        n = cuenta[(accion, recurso)]
        singular = recurso[:-1] if recurso.endswith("s") else recurso
        partes_txt.append(VERBO_ACCION[accion] + " " + plural(n, singular, recurso))
    uc = plan_uc or {}
    if uc.get("tablas_crear"):
        partes_txt.append("crear " + plural(uc["tablas_crear"], "tabla", "tablas"))
    if uc.get("columnas_agregar"):
        partes_txt.append("agregar " + plural(uc["columnas_agregar"], "columna", "columnas"))
    if uc.get("etiquetas"):
        partes_txt.append(plural(uc["etiquetas"], "etiqueta", "etiquetas"))
    if uc.get("permisos"):
        partes_txt.append(plural(uc["permisos"], "permiso", "permisos"))
    if uc.get("mascaras"):
        partes_txt.append(plural(uc["mascaras"], "máscara", "máscaras"))
    ambiente = uc.get("ambiente") or "dev"
    return "**Plan en " + ambiente + ":** " + (", ".join(partes_txt) if partes_txt else "sin cambios")


def anexar_plan(texto_informe, plan_bundle=None, plan_uc=None):
    """Devuelve el informe con la linea del plan al final."""
    return texto_informe.rstrip("\n") + "\n\n" + resumen_plan(plan_bundle, plan_uc) + "\n"
