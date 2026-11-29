import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import unittest

import plan_resumen as mod


PLAN = {
    "plan_version": 2,
    "plan": {
        "resources.jobs.cuentas_saldos__saldo_diario": {"action": "create"},
        "resources.jobs.cuentas_saldos__movimiento_diario": {"action": "update"},
        "resources.jobs.riesgo__viejo": {"action": "delete"},
        "resources.jobs.tarjetas__consumo": {"action": "recreate"},
        "resources.jobs.cuentas_saldos__cobertura": {"action": "skip"},
        "resources.dashboards.saldos": {"action": "skip"},
        "resources.jobs.extra": {"action": "acción rara"},
    },
}


class PlanResumenTest(unittest.TestCase):
    def test_cuenta_cada_accion(self):
        resumen = mod.resumir(PLAN)
        self.assertEqual(resumen["conteo"], {"create": 1, "update": 1, "delete": 1, "recreate": 1, "skip": 2})
        self.assertEqual(resumen["desconocidas"], ["resources.jobs.extra"])

    def test_skip_no_aparece_en_la_lista_de_cambios(self):
        texto = mod.a_markdown(mod.resumir(PLAN), "dev")
        self.assertNotIn("cobertura", texto)
        self.assertIn("- crear: jobs.cuentas_saldos__saldo_diario", texto)
        self.assertIn("- borrar: jobs.riesgo__viejo", texto)
        self.assertIn("**Plan del bundle en dev:**", texto)
        self.assertIn("sin cambios: 2", texto)

    def test_plan_sin_cambios(self):
        vacio = {"plan_version": 2, "plan": {"resources.jobs.a": {"action": "skip"}}}
        texto = mod.a_markdown(mod.resumir(vacio), "pre")
        self.assertIn("crear 0, actualizar 0, recrear 0, borrar 0", texto)

    def test_version_no_soportada(self):
        with self.assertRaises(ValueError):
            mod.resumir({"plan_version": 1, "plan": {}})


if __name__ == "__main__":
    unittest.main()
