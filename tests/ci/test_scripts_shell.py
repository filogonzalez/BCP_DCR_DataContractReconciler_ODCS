import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import os
import shutil
import subprocess
import tempfile
import unittest

from apoyo import RAIZ

CARPETA = os.path.join(RAIZ, "scripts", "ci")
BASH = shutil.which("bash")


@unittest.skipIf(BASH is None, "bash no disponible")
class ScriptsShellTest(unittest.TestCase):
    def _autenticar(self, entorno):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta_env = os.path.join(carpeta, "github_env")
            open(ruta_env, "w").close()
            base = {"PATH": os.environ.get("PATH", ""), "GITHUB_ENV": ruta_env,
                    "DATABRICKS_HOST": "https://adb-1.azuredatabricks.net",
                    "DATABRICKS_CLIENT_ID": "cliente-id"}
            base.update(entorno)
            proceso = subprocess.run([BASH, os.path.join(CARPETA, "autenticar.sh")],
                                     env=base, capture_output=True, text=True)
            with open(ruta_env, encoding="utf-8") as archivo:
                contenido = archivo.read()
            return proceso, contenido

    def test_runner_propio_aisla_home_y_guarda_token_en_archivo_temporal(self):
        with tempfile.TemporaryDirectory() as temporal:
            proceso, contenido = self._autenticar({"AUTH_MODO": "secreto", "DATABRICKS_CLIENT_SECRET": "x",
                                                   "RUNNER_ENVIRONMENT": "self-hosted", "RUNNER_TEMP": temporal})
        self.assertEqual(proceso.returncode, 0)
        self.assertIn("HOME=" + os.path.join(temporal, "casa-ci"), contenido)
        self.assertIn("DATABRICKS_AUTH_STORAGE=plaintext", contenido)
        self.assertIn("DATABRICKS_CONFIG_FILE=" + os.path.join(temporal, "databrickscfg-ci"), contenido)

    def test_runner_de_github_no_cambia_home(self):
        proceso, contenido = self._autenticar({"AUTH_MODO": "oidc", "RUNNER_ENVIRONMENT": "github-hosted"})
        self.assertEqual(proceso.returncode, 0)
        self.assertNotIn("HOME=", contenido)
        self.assertIn("DATABRICKS_CONFIG_FILE=", contenido)

    def test_modo_oidc_activa_github_oidc_sin_secreto(self):
        proceso, contenido = self._autenticar({"AUTH_MODO": "oidc"})
        self.assertEqual(proceso.returncode, 0)
        self.assertIn("DATABRICKS_AUTH_TYPE=github-oidc", contenido)
        self.assertNotIn("CLIENT_SECRET", contenido)
        self.assertNotIn("azuredatabricks", proceso.stdout + proceso.stderr)

    def test_modo_secreto_exporta_el_secreto_y_no_lo_imprime(self):
        proceso, contenido = self._autenticar({"AUTH_MODO": "secreto", "DATABRICKS_CLIENT_SECRET": "s3cr3to"})
        self.assertEqual(proceso.returncode, 0)
        self.assertIn("DATABRICKS_CLIENT_SECRET=s3cr3to", contenido)
        self.assertNotIn("s3cr3to", proceso.stdout + proceso.stderr)

    def test_modo_secreto_sin_secreto_falla(self):
        proceso, _ = self._autenticar({"AUTH_MODO": "secreto"})
        self.assertNotEqual(proceso.returncode, 0)

    def test_modo_invalido_falla(self):
        proceso, _ = self._autenticar({"AUTH_MODO": "otro"})
        self.assertNotEqual(proceso.returncode, 0)

    def test_ejecutar_oculta_enlaces_y_conserva_el_codigo(self):
        proceso = subprocess.run(
            [BASH, os.path.join(CARPETA, "ejecutar.sh"), "prueba", "sh", "-c",
             "echo https://adb-9.azuredatabricks.net/x; exit 3"],
            capture_output=True, text=True)
        self.assertEqual(proceso.returncode, 3)
        self.assertNotIn("azuredatabricks", proceso.stdout)
        self.assertIn("<enlace omitido>", proceso.stdout)


    def test_ejecutar_oculta_id_del_espacio_e_ip(self):
        mensaje = ("Error: Source IP address: 172.16.10.129 is blocked by Databricks IP ACL for workspace: "
                   "1234567890123456 [ReqId: x]; ver ?o=1234567890123456; version 1.18.0")
        proceso = subprocess.run(
            [BASH, os.path.join(CARPETA, "ejecutar.sh"), "prueba", "sh", "-c", "echo '" + mensaje + "'; exit 1"],
            capture_output=True, text=True)
        self.assertEqual(proceso.returncode, 1)
        self.assertNotIn("1234567890123456", proceso.stdout)
        self.assertNotIn("172.16.10.129", proceso.stdout)
        self.assertIn("workspace: <id omitido>", proceso.stdout)
        self.assertIn("<ip omitida>", proceso.stdout)
        self.assertIn("version 1.18.0", proceso.stdout)

if __name__ == "__main__":
    unittest.main()
