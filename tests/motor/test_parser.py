import copy
import pathlib
import unittest

import yaml

from contratos import modelo, parser
from tests.motor import ayuda


def _base():
    return yaml.safe_load((ayuda.RAIZ / "contratos" / "cuentas_saldos.odcs.yaml").read_text(encoding="utf-8"))


class ValidacionPositivaTest(unittest.TestCase):
    def test_contrato_del_repo_cumple_el_esquema(self):
        contrato, errores = parser.cargar_archivo(ayuda.RAIZ / "contratos" / "cuentas_saldos.odcs.yaml")
        self.assertEqual(errores, [])
        self.assertEqual(contrato.id, "cuentas_saldos")
        self.assertEqual(contrato.version, "1.3.0")
        self.assertEqual({t.nombre for t in contrato.tablas}, {"saldo_diario", "movimiento_diario"})

    def test_modelo_expone_servidores_por_ambiente(self):
        contrato, _ = parser.cargar_archivo(ayuda.RAIZ / "contratos" / "cuentas_saldos.odcs.yaml")
        self.assertEqual(contrato.catalogo_para("dev"), "bcp_dev")
        self.assertEqual(contrato.esquema_para("pre"), "cuentas_saldos")
        self.assertIsNone(contrato.catalogo_para("local"))

    def test_fixture_nuevo_cumple_el_esquema(self):
        contrato, errores = parser.cargar_archivo(
            ayuda.ESCENARIOS / "onboarding_tarjetas" / "cambio" / "contratos" / "tarjetas_consumos.odcs.yaml")
        self.assertEqual(errores, [])
        self.assertEqual(contrato.grupo_lectura, "gr_tarjetas_consumos_lectura")


class ValidacionNegativaTest(unittest.TestCase):
    def _errores(self, datos):
        return parser.errores_esquema(datos)

    def test_falta_una_propiedad_requerida(self):
        datos = _base()
        del datos["apiVersion"]
        errores = self._errores(datos)
        self.assertTrue(errores)
        self.assertTrue(any("falta la propiedad requerida" in e and "apiVersion" in e for e in errores), errores)

    def test_mensajes_estan_en_espanol(self):
        datos = _base()
        datos["kind"] = 5
        errores = self._errores(datos)
        self.assertTrue(errores)
        for e in errores:
            self.assertNotIn("is a required", e)
            self.assertNotIn("is not of type", e)

    def test_propiedad_de_nivel_superior_no_permitida(self):
        datos = _base()
        datos["campo_inventado"] = "x"
        errores = self._errores(datos)
        self.assertTrue(any("propiedad no permitida" in e for e in errores), errores)

    def test_yaml_que_no_es_mapa_es_error(self):
        with self.assertRaises(modelo.ErrorContrato):
            parser.cargar_texto("- solo\n- una lista\n")

    def test_yaml_roto_es_error(self):
        with self.assertRaises(modelo.ErrorContrato):
            parser.cargar_texto("id: [sin cerrar\n")
