"""Cambios fuera de los contratos: las reglas del control y la plataforma exigen al COE; una transformacion
cambiada sin cambio de contrato exige al responsable del producto; docs, tableros y pruebas no suben el nivel."""

import pathlib
import types
import unittest

from contratos import informe, motor, politica
from tests.motor import ayuda

POLITICAS = politica.cargar_politicas(ayuda.RAIZ / "politicas")


def _resultado(contrato_id, nivel="NIVEL_1", resultado="APROBABLE"):
    return types.SimpleNamespace(contrato_id=contrato_id, nivel=nivel, resultado=resultado)


class FueraDeContratoTest(unittest.TestCase):
    def test_politicas_motor_y_ci_exigen_al_coe(self):
        for ruta in ("politicas/aprobadores.yaml", "config/ambientes.yaml", "src/contratos/motor.py",
                     "scripts/ci/estado.py", ".github/workflows/desplegar.yml", "vendor/odcs/x.json",
                     "jobs/certificar.py", "resources/base/tableros.yml", "databricks.yml",
                     "estudio/app/app.py", "estudio/resources/app.yml"):
            fuera = motor.fuera_de_contrato([ruta], [], POLITICAS)
            self.assertEqual(fuera.plataforma, [ruta])
            self.assertEqual(fuera.nivel, "NIVEL_2", ruta)

    def test_docs_tableros_genie_y_pruebas_no_suben_el_nivel(self):
        rutas = ["docs/DEMO.md", "README.md", "dashboards/contratos_datos.lvdash.json", "genie/espacio.yaml",
                 "tests/motor/test_genie.py"]
        fuera = motor.fuera_de_contrato(rutas, [], POLITICAS)
        self.assertTrue(fuera.vacio)
        self.assertIsNone(fuera.nivel)
        self.assertEqual(motor.resumen([], fuera), ("APROBABLE", "NIVEL_1"))

    def test_transformacion_sin_contrato_pide_al_responsable(self):
        fuera = motor.fuera_de_contrato(["transformaciones/tarjetas_consumos/consumo_diario.sql"], [], POLITICAS)
        self.assertEqual((fuera.productos, fuera.nivel), (["tarjetas_consumos"], "NIVEL_1"))

    def test_transformacion_con_su_contrato_la_cubre_el_contrato(self):
        archivos = ["contratos/cuentas_saldos.odcs.yaml", "transformaciones/cuentas_saldos/saldo_prom_mensual.sql"]
        fuera = motor.fuera_de_contrato(archivos, [_resultado("cuentas_saldos")], POLITICAS)
        self.assertTrue(fuera.vacio)

    def test_resumen_toma_el_nivel_mas_alto_y_respeta_el_bloqueo(self):
        fuera = motor.fuera_de_contrato(["politicas/aprobacion.yaml"], [], POLITICAS)
        self.assertEqual(motor.resumen([_resultado("cuentas_saldos")], fuera), ("APROBABLE", "NIVEL_2"))
        self.assertEqual(motor.resumen([_resultado("x", "NIVEL_3")], fuera), ("APROBABLE", "NIVEL_3"))
        bloqueado = _resultado("x", "BLOQUEADO", "BLOQUEADO")
        self.assertEqual(motor.resumen([bloqueado], fuera), ("BLOQUEADO", "BLOQUEADO"))

    def test_politica_sin_disparador_no_baja_del_nivel_2(self):
        sin_disparador = types.SimpleNamespace(aprobacion={"nivel_1": {"cambio_aditivo": True}})
        fuera = motor.fuera_de_contrato(["politicas/aprobacion.yaml"], [], sin_disparador)
        self.assertEqual(fuera.nivel, "NIVEL_2")

    def test_evidencia_e_informe(self):
        fuera = motor.fuera_de_contrato(["scripts/ci/estado.py", "transformaciones/tarjetas_consumos/a.sql"], [],
                                        POLITICAS)
        datos = motor.evidencia([], {"pr": 1, "sha": "a" * 40}, fuera)
        self.assertEqual(datos["nivel_global"], "NIVEL_2")
        self.assertEqual(datos["productos_extra"], ["tarjetas_consumos"])
        self.assertEqual(datos["fuera_de_contrato"]["plataforma"], ["scripts/ci/estado.py"])
        texto = informe.markdown([], "e" * 36, "a" * 40, fuera)
        self.assertIn("### Cambios fuera de los contratos", texto)
        self.assertIn("NIVEL 2", texto)
        self.assertIn("`scripts/ci/estado.py`", texto)
        self.assertIn("tarjetas_consumos", texto)

    def test_sin_cambios_mantiene_el_informe_breve(self):
        texto = informe.markdown([], "e" * 36, "a" * 40, motor.FueraDeContrato())
        self.assertIn("sin cambios en contratos", texto)


if __name__ == "__main__":
    unittest.main()
