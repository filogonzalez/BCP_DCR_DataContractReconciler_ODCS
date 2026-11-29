import glob
import os
import re
import unittest

from apoyo import RAIZ
import estilo

try:
    import yaml
except ImportError:  # PyYAML solo se usa en pruebas locales y en CI
    yaml = None

CARPETA_WF = os.path.join(RAIZ, ".github", "workflows")
CARPETA_CI = os.path.join(RAIZ, "scripts", "ci")
ESPERADOS = {
    "control-contratos.yml": {"pull_request"},
    "aprobacion-nivel.yml": {"issue_comment", "pull_request"},
    "desplegar.yml": {"push", "workflow_dispatch"},
    "promover.yml": {"issue_comment", "workflow_dispatch"},
    "debug-oidc.yml": {"workflow_dispatch"},
}
PATRON_ESCRITURA_PRINT = "pri" + "nt("


def _cargar(nombre):
    with open(os.path.join(CARPETA_WF, nombre), encoding="utf-8") as archivo:
        return yaml.safe_load(archivo)


def _disparadores(doc):
    return doc.get(True, doc.get("on")) or {}


def _bloques_run(nodo):
    if isinstance(nodo, dict):
        for clave, valor in nodo.items():
            if clave == "run" and isinstance(valor, str):
                yield valor
            else:
                yield from _bloques_run(valor)
    elif isinstance(nodo, list):
        for hijo in nodo:
            yield from _bloques_run(hijo)


@unittest.skipIf(yaml is None, "PyYAML no disponible")
class WorkflowsTest(unittest.TestCase):
    def test_cada_workflow_existe_y_parsea_con_sus_disparadores(self):
        for nombre, esperados in ESPERADOS.items():
            with self.subTest(workflow=nombre):
                doc = _cargar(nombre)
                self.assertEqual(set(_disparadores(doc)), esperados)

    def test_permisos_minimos_y_timeouts_en_cada_job(self):
        for nombre in ESPERADOS:
            doc = _cargar(nombre)
            self.assertEqual(doc.get("permissions"), {}, nombre)
            for job, cuerpo in doc["jobs"].items():
                with self.subTest(workflow=nombre, job=job):
                    self.assertIn("timeout-minutes", cuerpo)
                    self.assertIn("permissions", cuerpo)

    def test_concurrencia_por_pr_y_por_ambiente(self):
        control = _cargar("control-contratos.yml")
        self.assertIn("estado-pr-", control["concurrency"]["group"])
        self.assertFalse(control["concurrency"]["cancel-in-progress"])
        desplegar = _cargar("desplegar.yml")
        self.assertEqual(desplegar["jobs"]["desplegar"]["concurrency"]["group"], "despliegue-dev")
        promover = _cargar("promover.yml")
        self.assertEqual(promover["jobs"]["promover"]["concurrency"]["group"], "despliegue-pre")

    def test_ambientes_de_despliegue(self):
        self.assertEqual(_cargar("desplegar.yml")["jobs"]["desplegar"]["environment"], "dev")
        self.assertEqual(_cargar("promover.yml")["jobs"]["promover"]["environment"], "pre")

    def test_auth_oidc_solo_donde_hay_databricks(self):
        for nombre in ("control-contratos.yml", "desplegar.yml", "promover.yml", "debug-oidc.yml"):
            doc = _cargar(nombre)
            for job, cuerpo in doc["jobs"].items():
                permisos = cuerpo["permissions"]
                if "id-token" in permisos:
                    self.assertEqual(permisos["id-token"], "write", (nombre, job))

    def test_texto_de_evento_nunca_se_interpola_en_run(self):
        for ruta in glob.glob(os.path.join(CARPETA_WF, "*.yml")):
            with open(ruta, encoding="utf-8") as archivo:
                doc = yaml.safe_load(archivo)
            for bloque in _bloques_run(doc):
                with self.subTest(archivo=os.path.basename(ruta)):
                    self.assertNotRegex(bloque, r"\$\{\{[^}]*(comment\.body|issue\.title|pull_request\.title|head_ref)")

    def test_scripts_referenciados_existen(self):
        for ruta in glob.glob(os.path.join(CARPETA_WF, "*.yml")):
            with open(ruta, encoding="utf-8") as archivo:
                texto = archivo.read()
            for referencia in set(re.findall(r"(?:\.base/)?scripts/ci/([A-Za-z_]+\.(?:py|sh))", texto)):
                with self.subTest(script=referencia, archivo=os.path.basename(ruta)):
                    self.assertTrue(os.path.isfile(os.path.join(CARPETA_CI, referencia)))

    def test_control_usa_el_motor_y_scripts_de_main(self):
        with open(os.path.join(CARPETA_WF, "control-contratos.yml"), encoding="utf-8") as archivo:
            texto = archivo.read()
        self.assertIn("git archive origin/main src politicas scripts/ci", texto)
        self.assertIn("PYTHONPATH: .base/src", texto)
        self.assertIn("--registrar-evidencia", texto)
        self.assertIn("bundle validate --strict -t dev", texto)


class EstiloDeArchivosPropios(unittest.TestCase):
    def test_archivos_propios_cumplen_el_estilo(self):
        rutas = glob.glob(os.path.join(CARPETA_WF, "*.yml")) + glob.glob(os.path.join(CARPETA_CI, "*.py")) \
            + glob.glob(os.path.join(CARPETA_CI, "*.sh")) + [os.path.join(RAIZ, "docs", "CICD.md")] \
            + glob.glob(os.path.join(RAIZ, "tests", "ci", "*.py"))
        existentes = [r for r in rutas if os.path.isfile(r)]
        hallazgos = []
        for ruta in existentes:
            texto = estilo.leer_texto(ruta)
            if texto is not None:
                hallazgos.extend(estilo.revisar_texto(ruta, texto))
        self.assertEqual([(os.path.basename(h.ruta), h.linea, h.regla) for h in hallazgos], [])

    def test_scripts_no_usan_la_llamada_de_impresion(self):
        for ruta in glob.glob(os.path.join(CARPETA_CI, "*.py")) + glob.glob(os.path.join(RAIZ, "tests", "ci", "*.py")):
            with open(ruta, encoding="utf-8") as archivo:
                self.assertNotIn(PATRON_ESCRITURA_PRINT, archivo.read(), os.path.basename(ruta))


if __name__ == "__main__":
    unittest.main()
