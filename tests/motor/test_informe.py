import json
import unittest

from contratos import informe, motor
from contratos.reglas import Hallazgo
from tests.motor import ayuda


def _resultado(nivel="NIVEL_1", resultado="APROBABLE", hallazgos=None, dependientes=None, base="1.3.0"):
    return motor.ResultadoContrato(
        contrato_id="cuentas_saldos", version_base=base, version_nueva="1.4.0",
        hallazgos=hallazgos if hallazgos is not None else [
            Hallazgo("COMPLETITUD", "ok", None, "18 de 18 atributos obligatorios"),
            Hallazgo("FRECUENCIA", "falla", "B03", "saldo_diario pide cada 4 horas"),
            Hallazgo("SEGURIDAD", "omitida", None, "sin grupo"),
            Hallazgo("CLASIFICACION_IA", "advertencia", None, "discrepancia", {}, True),
        ],
        dependientes=dependientes or [],
        codigos=[],
        resultado=resultado,
        nivel=nivel,
    )


class InformeTest(unittest.TestCase):
    def test_primera_linea_es_el_marcador(self):
        texto = informe.markdown([_resultado()], "abcd1234efgh", "1234567890")
        self.assertEqual(texto.splitlines()[0], "<!-- control-contratos -->")
        self.assertEqual(texto.splitlines()[1], "### Control de contratos · cuentas_saldos v1.3.0 → v1.4.0")

    def test_iconos_por_estado(self):
        texto = informe.markdown([_resultado()], "abcd1234", "1234567")
        self.assertIn("| ✅ | Completitud | 18 de 18 atributos obligatorios |", texto)
        self.assertIn("| ⛔ | Frecuencia | B03 · saldo_diario pide cada 4 horas |", texto)
        self.assertIn("| ➖ | Seguridad | sin grupo |", texto)
        self.assertIn("| ⚠️ | Clasificacion (IA) | discrepancia |", texto)

    def test_resultado_con_nivel_en_espanol(self):
        texto = informe.markdown([_resultado(nivel="NIVEL_1")], "abcd1234", "1234567")
        self.assertIn("**Resultado: NIVEL 1 · aprueba el responsable del producto**", texto)
        bloqueado = informe.markdown([_resultado(nivel="BLOQUEADO", resultado="BLOQUEADO")], "abcd1234", "1234567")
        self.assertIn("**Resultado: BLOQUEADO · corrige los fallos antes de pedir aprobación**", bloqueado)

    def test_impacto_evidencia_ia_y_evidencia(self):
        deps = [{"nombre": "riesgo.exposicion_diaria", "tipo": "tabla", "via": "linaje", "por": "job 101"}]
        texto = informe.markdown([_resultado(dependientes=deps)], "0050bdbc1234", "abc1234def")
        self.assertIn("**Impacto:** 1 activo dependiente: riesgo.exposicion_diaria (tabla, linaje)", texto)
        self.assertIn("**Evidencia IA (no decide):** discrepancia", texto)
        self.assertIn("**Evidencia:** ejecución 0050bdbc · contrato v1.4.0 · commit abc1234", texto)

    def test_sin_dependientes_y_sin_sha(self):
        texto = informe.markdown([_resultado()], "abcd1234", None)
        self.assertIn("**Impacto:** sin activos dependientes", texto)
        self.assertIn("commit sin commit", texto)

    def test_sin_cambios_produce_marcador_y_aviso(self):
        texto = informe.markdown([], "x", None)
        self.assertEqual(texto.splitlines()[0], "<!-- control-contratos -->")
        self.assertIn("sin cambios en contratos", texto)

    def test_texto_sin_guiones_largos_ni_tilde_aproximada(self):
        texto = informe.markdown([_resultado()], "abcd1234", "1234567")
        self.assertNotIn("\u2014", texto)
        self.assertNotIn("\u2013", texto)
        self.assertNotIn("\x7e", texto)

    def test_evidencia_json_es_determinista_y_sin_marcas_de_tiempo(self):
        meta = {"repositorio": "r", "pr": 1, "sha": "s", "ambiente": "dev", "base_ref": "base",
                "head_ref": "cambio", "politica_version": 3, "motor_version": "0.1.0", "origen": "pr"}
        a = motor.evidencia([_resultado()], meta)
        b = motor.evidencia([_resultado()], meta)
        self.assertEqual(informe.evidencia_json(a), informe.evidencia_json(b))
        self.assertEqual(a["ejecucion_id"], motor.identificador(meta))
        self.assertNotIn("iniciado", informe.evidencia_json(a))
        self.assertEqual(json.loads(informe.evidencia_json(a))["resultado_global"], "APROBABLE")


class PlanResumenTest(unittest.TestCase):
    def test_resumen_del_bundle_y_del_uc(self):
        bundle = {"plan_version": 2, "plan": {
            "resources.jobs.cuentas_saldos__saldo_diario": {"action": "create"},
            "resources.jobs.cuentas_saldos__movimiento_diario": {"action": "update"},
            "resources.jobs.otro": {"action": "skip"},
        }}
        uc = {"ambiente": "dev", "tablas_crear": 1, "columnas_agregar": 0, "etiquetas": 3, "permisos": 1,
              "mascaras": 0}
        linea = informe.resumen_plan(bundle, uc)
        self.assertEqual(linea, "**Plan en dev:** crear 1 job, actualizar 1 job, crear 1 tabla, 3 etiquetas, 1 permiso")

    def test_sin_cambios(self):
        self.assertEqual(informe.resumen_plan({"plan": {}}, {"ambiente": "pre"}), "**Plan en pre:** sin cambios")

    def test_anexar_agrega_la_linea_al_final(self):
        texto = informe.markdown([_resultado()], "abcd1234", "1234567")
        nuevo = informe.anexar_plan(texto, None, {"ambiente": "dev", "mascaras": 2})
        self.assertTrue(nuevo.rstrip().endswith("**Plan en dev:** 2 máscaras"))
        self.assertEqual(nuevo.splitlines()[0], "<!-- control-contratos -->")


if __name__ == "__main__":
    unittest.main()
