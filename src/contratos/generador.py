"""generar: resources/generados/<contrato_id>__<tabla>.job.yml, un archivo por job, YAML determinista (INTERFAZ 8)."""

import pathlib

import yaml

from contratos import modelo


class ErrorGenerador(ValueError):
    """El contrato no permite generar sus jobs."""


def job(contrato, tabla, zona_horaria):
    try:
        expresion = modelo.cron(tabla.frecuencia, tabla.horario)
    except modelo.ErrorContrato as exc:
        raise ErrorGenerador(contrato.id + "." + tabla.nombre + ": " + str(exc)) from exc
    parametros = ["--raiz", "${workspace.file_path}", "--ambiente", "${bundle.target}",
                  "--catalogo", "${var.catalogo}", "--contrato", str(contrato.id), "--tabla", tabla.nombre]
    tareas = [
        {"task_key": "cargar",
         "spark_python_task": {"python_file": "../../jobs/ejecutar_tabla.py", "parameters": list(parametros)},
         "environment_key": "motor"},
        {"task_key": "validar_calidad", "depends_on": [{"task_key": "cargar"}],
         "spark_python_task": {"python_file": "../../jobs/validar_calidad.py", "parameters": list(parametros)},
         "environment_key": "motor"},
        {"task_key": "certificar", "depends_on": [{"task_key": "validar_calidad"}],
         "spark_python_task": {"python_file": "../../jobs/certificar.py", "parameters": list(parametros)},
         "environment_key": "motor"},
    ]
    return {
        "name": str(contrato.id) + " · " + tabla.nombre,
        "description": "Generado desde el contrato " + str(contrato.id) + " v" + contrato.version + ". No editar.",
        "tags": {
            "producto": str(contrato.id),
            "modulo": tabla.modulo or "",
            "contrato_version": contrato.version,
            "generado_por": "contratos",
        },
        "performance_target": "STANDARD",
        "schedule": {"quartz_cron_expression": expresion, "timezone_id": zona_horaria},
        "tasks": tareas,
        "environments": [
            {"environment_key": "motor",
             "spec": {"environment_version": "3", "dependencies": ["pyyaml>=6", "jsonschema>=4.20"]}},
        ],
    }


def documento(contrato, zona_horaria):
    jobs = {}
    for tabla in contrato.tablas:
        jobs[clave(contrato, tabla)] = job(contrato, tabla, zona_horaria)
    return {"resources": {"jobs": jobs}}


ENCABEZADO = "# Generado desde contratos/{contrato}.odcs.yaml por contratos generar. No editar.\n"


def clave(contrato, tabla):
    return str(contrato.id) + "__" + tabla.nombre


def _yaml(documento_):
    return yaml.safe_dump(documento_, sort_keys=True, allow_unicode=True, default_flow_style=False, width=120)


def texto_yaml(contrato, zona_horaria):
    """Todos los jobs del contrato en un solo documento (para revisar o comparar)."""
    return _yaml(documento(contrato, zona_horaria))


def archivos(contrato, zona_horaria):
    """Nombre de archivo y texto de cada job del contrato: un job por archivo, como recomienda el bundle."""
    encabezado = ENCABEZADO.format(contrato=contrato.id)
    salida = {}
    for tabla in contrato.tablas:
        documento_ = {"resources": {"jobs": {clave(contrato, tabla): job(contrato, tabla, zona_horaria)}}}
        salida[clave(contrato, tabla) + ".job.yml"] = encabezado + _yaml(documento_)
    return salida


def _es_generado(ruta):
    try:
        with ruta.open(encoding="utf-8") as archivo:
            primera = archivo.readline()
    except OSError:
        return False
    return primera.startswith("# Generado desde contratos/") and primera.rstrip().endswith("No editar.")


def generar(contratos, salida, zona_horaria):
    """Escribe un archivo por job de cada contrato activo y borra los jobs generados que ya no existen.

    Solo borra archivos .job.yml con el encabezado del generador. Devuelve las rutas escritas.
    """
    carpeta = pathlib.Path(salida)
    carpeta.mkdir(parents=True, exist_ok=True)
    escritos = []
    for contrato in sorted(contratos, key=lambda c: str(c.id)):
        if contrato.estado != "active":
            continue
        for nombre, texto in sorted(archivos(contrato, zona_horaria).items()):
            ruta = carpeta / nombre
            ruta.write_text(texto, encoding="utf-8")
            escritos.append(ruta)
    vigentes = {r.name for r in escritos}
    for ruta in sorted(carpeta.glob("*.job.yml")):
        if ruta.name not in vigentes and _es_generado(ruta):
            ruta.unlink()
    return escritos
