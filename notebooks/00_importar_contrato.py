# Databricks notebook source
# MAGIC %md
# MAGIC # Importar un contrato desde una tabla de Unity Catalog
# MAGIC
# MAGIC Este cuaderno crea un borrador de contrato ODCS a partir de una tabla existente, por dos caminos, para compararlos:
# MAGIC
# MAGIC 1. **datacontract-cli**: lee el TableInfo que devuelve el SDK de Databricks y ejecuta `datacontract import databricks`.
# MAGIC 2. **Motor de contratos del proyecto**: ejecuta `importar`, que es el camino que usa el repositorio.
# MAGIC
# MAGIC Ninguno de los dos pasos modifica Unity Catalog. El resultado es un borrador: el responsable lo revisa, completa los atributos obligatorios y lo entrega mediante un pull request.

# COMMAND ----------

# MAGIC %pip install "datacontract-cli[databricks]>=1,<2"

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Parámetros
# MAGIC
# MAGIC - **tabla**: nombre en formato `esquema.tabla`, sin catálogo.
# MAGIC - **catalogo**: catálogo lógico, `bcp_dev` o `bcp_pre`. Debe corresponder al ambiente. El catálogo físico no se escribe aquí: llega por la variable de entorno `BCP_CATALOGO`.
# MAGIC - **ambiente**: `local`, `dev` o `pre`. El motor lo usa para resolver nombres.
# MAGIC - **producto**: producto de datos al que pertenecerá el contrato.
# MAGIC - **raiz**: opcional. Si queda vacío, se deduce desde la ubicación de este cuaderno.

# COMMAND ----------

dbutils.widgets.text("tabla", "core.cuentas", "Tabla esquema.tabla")
dbutils.widgets.text("catalogo", "bcp_dev", "Catálogo lógico (bcp_dev o bcp_pre)")
dbutils.widgets.dropdown("ambiente", "dev", ["local", "dev", "pre"], "Ambiente")
dbutils.widgets.text("producto", "cuentas_saldos", "Producto")
dbutils.widgets.text("raiz", "", "Raíz del repositorio (opcional)")

# COMMAND ----------

import html
import json
import os
import shutil
import subprocess
import sys
import tempfile

from databricks.sdk import WorkspaceClient


def raiz_desde_cuaderno():
    ruta = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
    # El cuaderno vive en <raiz>/notebooks, por eso se suben dos niveles.
    return os.path.dirname(os.path.dirname("/Workspace" + ruta))


tabla = dbutils.widgets.get("tabla").strip()
catalogo_logico = dbutils.widgets.get("catalogo").strip()
ambiente = dbutils.widgets.get("ambiente").strip()
producto = dbutils.widgets.get("producto").strip()
raiz = dbutils.widgets.get("raiz").strip() or raiz_desde_cuaderno()

# Los nombres lógicos son los que se muestran. El catálogo físico solo llega por BCP_CATALOGO.
PREFIJO_POR_CATALOGO = {"bcp_dev": "bcp_dev_", "bcp_pre": "bcp_pre_"}
CATALOGO_POR_AMBIENTE = {"local": "bcp_dev", "dev": "bcp_dev", "pre": "bcp_pre"}

if catalogo_logico not in PREFIJO_POR_CATALOGO:
    raise ValueError("El catálogo debe ser bcp_dev o bcp_pre, no: " + catalogo_logico)
if CATALOGO_POR_AMBIENTE.get(ambiente) != catalogo_logico:
    raise ValueError("El catálogo " + catalogo_logico + " no corresponde al ambiente " + ambiente + ".")
esquema_logico, _, nombre_de_tabla = tabla.partition(".")
if not esquema_logico or not nombre_de_tabla:
    raise ValueError("La tabla debe tener el formato esquema.tabla, por ejemplo core.cuentas.")

catalogo_fisico = os.environ.get("BCP_CATALOGO", "").strip()
if not catalogo_fisico:
    raise ValueError("Falta la variable de entorno BCP_CATALOGO, que contiene el catálogo físico de Unity Catalog. Configúrela en el clúster o en el job.")

nombre_logico = catalogo_logico + "." + tabla
nombre_fisico = catalogo_fisico + "." + PREFIJO_POR_CATALOGO[catalogo_logico] + esquema_logico + "." + nombre_de_tabla

ruta_src = os.path.join(raiz, "src")
if not os.path.isdir(ruta_src):
    raise ValueError("No se encontró src/ bajo la raíz: " + raiz)
sys.path.insert(0, ruta_src)

displayHTML("<p>Tabla: <code>" + html.escape(nombre_logico) + "</code>, ambiente <code>" + html.escape(ambiente) + "</code></p>")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Paso 1: TableInfo con el SDK de Databricks
# MAGIC
# MAGIC El SDK usa la autenticación por defecto del cuaderno. El TableInfo se guarda como JSON temporal para entregarlo a datacontract-cli.

# COMMAND ----------

directorio = tempfile.mkdtemp(prefix="importar_contrato_")
ruta_tableinfo = os.path.join(directorio, "tableinfo.json")

info = WorkspaceClient().tables.get(full_name=nombre_fisico).as_dict()
with open(ruta_tableinfo, "w", encoding="utf-8") as salida:
    json.dump(info, salida, ensure_ascii=False, indent=2, sort_keys=True)

displayHTML("<p>TableInfo guardado con " + str(len(info.get("columns", []))) + " columnas.</p>")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Paso 2: datacontract-cli
# MAGIC
# MAGIC Ejecuta `datacontract import databricks` sobre el JSON del paso anterior y muestra el YAML que produce.

# COMMAND ----------

def mostrar_yaml(titulo, ruta):
    with open(ruta, encoding="utf-8") as entrada:
        texto = entrada.read()
    displayHTML("<h3>" + html.escape(titulo) + "</h3><pre>" + html.escape(texto) + "</pre>")


ruta_datacontract = os.path.join(directorio, "datacontract_borrador.yaml")
ejecutable = shutil.which("datacontract") or os.path.join(os.path.dirname(sys.executable), "datacontract")
subprocess.run(
    [ejecutable, "import", "databricks", "--source", ruta_tableinfo, "--output", ruta_datacontract],
    check=True,
)
mostrar_yaml("Borrador de datacontract-cli", ruta_datacontract)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Paso 3: motor de contratos del proyecto
# MAGIC
# MAGIC Ejecuta `importar` del motor, con la autenticación por defecto del cuaderno, para comparar con el borrador anterior. Ambos borradores son insumos para el responsable; ninguno se aplica solo.

# COMMAND ----------

import contratos.cli as cli

ruta_motor = os.path.join(directorio, "contrato_motor.yaml")
argumentos = [
    "--raiz", raiz,
    "--ambiente", ambiente,
    "importar",
    "--tabla", tabla,
    "--producto", producto,
    "--salida", ruta_motor,
]
codigo = cli.main(argumentos)
if codigo != 0:
    raise RuntimeError("El comando importar terminó con código " + str(codigo))
mostrar_yaml("Borrador del motor de contratos", ruta_motor)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Qué comparar
# MAGIC
# MAGIC - Las columnas y sus tipos deben coincidir con la tabla.
# MAGIC - Las columnas personales (correo, documento, teléfono, nombre del titular) deben quedar clasificadas como confidencial o restringido.
# MAGIC - La frecuencia, el horario y los insumos no vienen de la tabla: el responsable los declara en el contrato.
