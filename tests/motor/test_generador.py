import pathlib
import tempfile
import unittest

import yaml

from contratos import generador, modelo, parser
from tests.motor import ayuda

GOLDEN = pathlib.Path(__file__).resolve().parent / "golden"
CLAVES = ["cuentas_saldos__movimiento_diario", "cuentas_saldos__saldo_diario"]


def _contrato():
    return parser.cargar_archivo(ayuda.RAIZ / "contratos" / "cuentas_saldos.odcs.yaml")[0]


class CronTest(unittest.TestCase):
    def test_mapeo_de_frecuencias(self):
        self.assertEqual(modelo.cron("horaria", None), "0 0 * * * ?")
        self.assertEqual(modelo.cron("cada_4_horas", None), "0 0 0/4 * * ?")
        self.assertEqual(modelo.cron("diaria", "06:30"), "0 30 6 * * ?")
        self.assertEqual(modelo.cron("semanal", "07:00"), "0 0 7 ? * MON")
        self.assertEqual(modelo.cron("mensual", "07:15"), "0 15 7 1 * ?")

    def test_diaria_sin_horario_es_error(self):
        with self.assertRaises(modelo.ErrorContrato):
            modelo.cron("diaria", None)


class GeneradorTest(unittest.TestCase):
    def test_salida_coincide_con_el_golden(self):
        archivos = generador.archivos(_contrato(), "America/Lima")
        self.assertEqual(sorted(archivos), [c + ".job.yml" for c in CLAVES])
        for nombre, texto in archivos.items():
            self.assertEqual(texto, (GOLDEN / nombre).read_text(encoding="utf-8"))

    def test_es_determinista(self):
        self.assertEqual(generador.archivos(_contrato(), "America/Lima"),
                         generador.archivos(_contrato(), "America/Lima"))

    def test_un_job_por_archivo_con_encabezado(self):
        for nombre, texto in generador.archivos(_contrato(), "America/Lima").items():
            self.assertTrue(texto.startswith("# Generado desde contratos/cuentas_saldos.odcs.yaml"))
            self.assertEqual(list(yaml.safe_load(texto)["resources"]["jobs"]), [nombre[:-len(".job.yml")]])

    def test_es_yaml_de_bundle_con_un_job_por_tabla(self):
        doc = yaml.safe_load(generador.texto_yaml(_contrato(), "America/Lima"))
        jobs = doc["resources"]["jobs"]
        self.assertEqual(sorted(jobs), ["cuentas_saldos__movimiento_diario", "cuentas_saldos__saldo_diario"])
        job = jobs["cuentas_saldos__saldo_diario"]
        self.assertEqual(job["schedule"]["quartz_cron_expression"], "0 0 6 * * ?")
        self.assertEqual([t["task_key"] for t in job["tasks"]], ["cargar", "validar_calidad", "certificar"])
        self.assertEqual(job["tags"]["generado_por"], "contratos")
        self.assertNotIn("pause", job)

    def test_generar_escribe_solo_contratos_activos(self):
        with tempfile.TemporaryDirectory() as tmp:
            escritos = generador.generar([_contrato()], pathlib.Path(tmp) / "gen", "America/Lima")
            self.assertEqual([p.name for p in escritos], [c + ".job.yml" for c in CLAVES])

    def test_generar_borra_solo_jobs_generados_que_ya_no_existen(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = pathlib.Path(tmp)
            viejo = carpeta / "cuentas_saldos__retirada.job.yml"
            viejo.write_text(generador.ENCABEZADO.format(contrato="cuentas_saldos") + "resources: {}\n", encoding="utf-8")
            ajeno = carpeta / "manual.job.yml"
            ajeno.write_text("resources: {}\n", encoding="utf-8")
            generador.generar([_contrato()], carpeta, "America/Lima")
            self.assertFalse(viejo.exists())
            self.assertTrue(ajeno.exists())


if __name__ == "__main__":
    unittest.main()
