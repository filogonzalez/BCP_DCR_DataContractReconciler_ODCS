import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import correr_jobs
import jobs_cambiados as mod

GENERADO = """resources:
  jobs:
    cuentas_saldos__saldo_diario:
      name: "cuentas_saldos · saldo_diario"
      tasks:
        - task_key: cargar
    cuentas_saldos__movimiento_diario:
      name: "x"
"""


class JobsCambiadosTest(unittest.TestCase):
    def test_contratos_desde_rutas_filtra_y_ordena(self):
        rutas = ["contratos/tarjetas_consumos.odcs.yaml", "contratos/cuentas_saldos.odcs.yaml",
                 "politicas/aprobadores.yaml", "contratos/nota.txt", "src/contratos/x.py"]
        self.assertEqual(mod.contratos_desde_rutas(rutas), ["cuentas_saldos", "tarjetas_consumos"])

    def test_claves_de_jobs_del_archivo_generado(self):
        self.assertEqual(mod.claves_de_jobs(GENERADO),
                         ["cuentas_saldos__saldo_diario", "cuentas_saldos__movimiento_diario"])

    def test_claves_para_lee_solo_contratos_con_archivo(self):
        with tempfile.TemporaryDirectory() as raiz:
            carpeta = os.path.join(raiz, "resources", "generados")
            os.makedirs(carpeta)
            for clave in ("cuentas_saldos__saldo_diario", "cuentas_saldos__movimiento_diario", "cuentas__otra"):
                with open(os.path.join(carpeta, clave + ".job.yml"), "w", encoding="utf-8") as archivo:
                    archivo.write("resources:\n  jobs:\n    " + clave + ":\n      name: x\n")
            claves = mod.claves_para(raiz, ["cuentas_saldos", "retirado"])
        self.assertEqual(claves, ["cuentas_saldos__movimiento_diario", "cuentas_saldos__saldo_diario"])

    def test_extraer_run_id_recursivo_y_tolerante(self):
        self.assertEqual(correr_jobs.extraer_run_id('{"run": {"run_id": 123}}'), 123)
        self.assertEqual(correr_jobs.extraer_run_id('[{"x": {"run_id": 7}}]'), 7)
        self.assertIsNone(correr_jobs.extraer_run_id("no es json"))
        self.assertIsNone(correr_jobs.extraer_run_id('{"otro": 1}'))


class CorrerJobsTest(unittest.TestCase):
    def test_correr_registra_resultados_con_ejecutor_falso(self):
        def ejecutor(clave, destino):
            assert destino == "dev"
            if clave == "malo":
                return 1, ""
            return 0, '{"run_id": 42}'

        with redirect_stdout(io.StringIO()):
            resultados = correr_jobs.correr(["bueno", "malo"], "dev", ejecutor)
        self.assertEqual([r["resultado"] for r in resultados], ["correcto", "falla"])
        self.assertEqual(resultados[0]["run_id"], 42)
        self.assertIsNone(resultados[1]["run_id"])

    def test_resumen_en_espanol_sin_enlaces(self):
        resultados = [{"job": "a__b", "codigo": 0, "run_id": 5, "resultado": "correcto"}]
        texto = correr_jobs.resumen_md(resultados, "dev", "abc1234", "9")
        self.assertIn("### Despliegue en dev", texto)
        self.assertIn("Trabajos ejecutados: 1", texto)
        self.assertIn("(ejecución 5)", texto)
        self.assertNotIn("http", texto)

    def test_resumen_con_fallas(self):
        resultados = [{"job": "a", "codigo": 1, "run_id": None, "resultado": "falla"}]
        self.assertIn("con fallas en 1 de 1", correr_jobs.resumen_md(resultados, "pre", "x", ""))


if __name__ == "__main__":
    unittest.main()
