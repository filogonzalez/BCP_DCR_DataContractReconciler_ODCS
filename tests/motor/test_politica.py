import datetime
import unittest

from contratos import politica
from tests.motor import ayuda


class NivelTest(unittest.TestCase):
    def setUp(self):
        self.config = politica.cargar_politicas(ayuda.RAIZ / "politicas").aprobacion

    def test_aditivo_es_nivel_1(self):
        self.assertEqual(politica.nivel(self.config, {"cambio_aditivo"}), "NIVEL_1")

    def test_incompatible_es_nivel_2(self):
        self.assertEqual(politica.nivel(self.config, {"cambio_incompatible"}), "NIVEL_2")

    def test_cambio_de_insumo_es_nivel_2(self):
        self.assertEqual(politica.nivel(self.config, {"cambia.insumos", "cambio_aditivo"}), "NIVEL_2")

    def test_posible_duplicado_es_nivel_3(self):
        self.assertEqual(politica.nivel(self.config, {"posible_duplicado", "cambio_aditivo"}), "NIVEL_3")

    def test_gana_el_nivel_mas_alto(self):
        disparadores = {"cambio_aditivo", "cambia.frecuencia", "publica_a_nuevos_consumidores"}
        self.assertEqual(politica.nivel(self.config, disparadores), "NIVEL_3")

    def test_dependientes_solo_suben_con_mayor_que_0(self):
        self.assertEqual(politica.nivel(self.config, {"cambio_aditivo"}), "NIVEL_1")
        self.assertEqual(politica.nivel(self.config, {"dependientes_afectados"}), "NIVEL_2")

    def test_sin_disparadores_es_nivel_1(self):
        self.assertEqual(politica.nivel(self.config, set()), "NIVEL_1")


class ExcepcionTest(unittest.TestCase):
    def _lista(self, vence):
        return [{"excepcion_id": "EX-1", "contrato_id": "cuentas_saldos", "regla_codigo": "B03",
                 "motivo": "x", "aprobado_por": "coe", "aprobado_en": "2026-11-01", "vence_en": vence,
                 "activa": True}]

    def test_excepcion_vigente_levanta_el_bloqueo(self):
        hoy = datetime.date(2026, 11, 26)
        self.assertIsNotNone(politica.excepcion(self._lista("2026-12-31"), "cuentas_saldos", "B03", hoy))

    def test_excepcion_vencida_no_levanta_nada(self):
        hoy = datetime.date(2026, 11, 26)
        self.assertIsNone(politica.excepcion(self._lista("2026-11-01"), "cuentas_saldos", "B03", hoy))

    def test_excepcion_de_otro_contrato_o_regla_no_aplica(self):
        hoy = datetime.date(2026, 11, 26)
        self.assertIsNone(politica.excepcion(self._lista("2026-12-31"), "otro", "B03", hoy))
        self.assertIsNone(politica.excepcion(self._lista("2026-12-31"), "cuentas_saldos", "B02", hoy))

    def test_politicas_del_repo_se_cargan(self):
        p = politica.cargar_politicas(ayuda.RAIZ / "politicas")
        self.assertEqual(p.aprobacion["version"], 3)
        self.assertIn("contrato", p.obligatorios)
        self.assertEqual(p.excepciones, [])


if __name__ == "__main__":
    unittest.main()
