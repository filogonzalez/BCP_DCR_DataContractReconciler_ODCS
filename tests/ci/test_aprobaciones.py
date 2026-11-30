import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import json
import unittest
from datetime import datetime

from apoyo import (POLITICA_PRUEBA, cliente, comentario, json_copia, pagina_unica,
                            politica_sin_autoaprobacion)
import aprobaciones as mod

MARCA = mod.MARCADOR
SHA1 = "a" * 40
SHA2 = "b" * 40
AUTOR = "filogonzalez"


def commits_dos_pasos():
    return [
        {"sha": SHA1, "fecha": datetime.fromisoformat("2026-11-20T09:00:00+00:00")},
        {"sha": SHA2, "fecha": datetime.fromisoformat("2026-11-21T09:00:00+00:00")},
    ]


def estado_control(nivel="NIVEL_2", productos=("cuentas_saldos",), sha=SHA2, resultado="APROBABLE"):
    datos = {"nivel": nivel, "productos": list(productos), "resultado": resultado, "sha": sha}
    return comentario(MARCA + "\ninforme\n<!-- control-contratos-estado: "
                      + json.dumps(datos) + " -->", bot=True, cid=100)


class ParseoYValidacionTest(unittest.TestCase):
    def test_parsear_comando_formas(self):
        self.assertIsNone(mod.parsear_comando("hola /aprobar coe"))
        self.assertEqual(mod.parsear_comando("/aprobar coe"), {"rol": "coe", "producto": None})
        self.assertEqual(mod.parsear_comando("/APROBAR gobierno"), {"rol": "gobierno", "producto": None})
        self.assertEqual(mod.parsear_comando("/aprobar responsable_producto cuentas_saldos\nmas"),
                         {"rol": "responsable_producto", "producto": "cuentas_saldos"})
        self.assertEqual(mod.parsear_comando("/aprobar"), {"rol": None, "producto": None})
        self.assertIsNone(mod.parsear_comando("/aprobarX coe"))

    def test_usuario_fuera_de_politica_se_rechaza(self):
        ok, motivo = mod.validar_aprobador(POLITICA_PRUEBA, "intruso", "coe", None, AUTOR)
        self.assertFalse(ok)
        self.assertIn("no figura", motivo)

    def test_autoaprobacion_demo_cuando_la_politica_lo_permite(self):
        ok, motivo = mod.validar_aprobador(POLITICA_PRUEBA, AUTOR, "coe", None, AUTOR)
        self.assertEqual((ok, motivo), (True, "demo"))

    def test_autoaprobacion_rechazada_si_la_politica_no_la_permite(self):
        ok, motivo = mod.validar_aprobador(politica_sin_autoaprobacion(), AUTOR, "coe", None, AUTOR)
        self.assertFalse(ok)
        self.assertIn("autoaprobación no está permitida", motivo)

    def test_responsable_de_producto_exige_producto_y_usuario_del_producto(self):
        ok, _ = mod.validar_aprobador(POLITICA_PRUEBA, AUTOR, "responsable_producto", None, "otro")
        self.assertFalse(ok)
        ok, _ = mod.validar_aprobador(POLITICA_PRUEBA, "otra.persona", "responsable_producto",
                                      "cuentas_saldos", "otro")
        self.assertFalse(ok)
        ok, motivo = mod.validar_aprobador(POLITICA_PRUEBA, AUTOR, "responsable_producto",
                                           "cuentas_saldos", "otro")
        self.assertEqual((ok, motivo), (True, "ok"))

    def test_rol_inexistente_y_sin_rol(self):
        self.assertFalse(mod.validar_aprobador(POLITICA_PRUEBA, AUTOR, "rol_x", None, "x")[0])
        self.assertFalse(mod.validar_aprobador(POLITICA_PRUEBA, AUTOR, None, None, "x")[0])


class RequisitosPorNivelTest(unittest.TestCase):
    def test_requisitos_por_nivel(self):
        self.assertEqual(mod.requisitos(POLITICA_PRUEBA, "NIVEL_1", ["cuentas_saldos", "tarjetas_consumos"]),
                         [("responsable_producto", "cuentas_saldos"), ("responsable_producto", "tarjetas_consumos")])
        self.assertEqual(mod.requisitos(POLITICA_PRUEBA, "NIVEL_2", ["x"]), [("coe", None)])
        self.assertEqual(mod.requisitos(POLITICA_PRUEBA, "NIVEL_3", []), [("coe", None), ("gobierno", None)])
        self.assertIsNone(mod.requisitos(POLITICA_PRUEBA, "NIVEL_7", []))

    def test_faltantes_nivel_3_requiere_coe_y_gobierno(self):
        validas = [{"rol": "coe", "producto": None}]
        req = mod.requisitos(POLITICA_PRUEBA, "NIVEL_3", [])
        self.assertEqual(mod.faltantes(req, validas), [("gobierno", None)])
        validas.append({"rol": "gobierno", "producto": None})
        self.assertEqual(mod.faltantes(req, validas), [])


class VinculoAlShaTest(unittest.TestCase):
    def test_sha_vigente_en_cada_momento(self):
        commits = commits_dos_pasos()
        self.assertIsNone(mod.sha_vigente(commits, datetime.fromisoformat("2026-11-19T00:00:00+00:00")))
        self.assertEqual(mod.sha_vigente(commits, datetime.fromisoformat("2026-11-20T12:00:00+00:00")), SHA1)
        self.assertEqual(mod.sha_vigente(commits, datetime.fromisoformat("2026-11-22T00:00:00+00:00")), SHA2)

    def test_aprobacion_solo_cuenta_para_el_sha_de_su_momento(self):
        commits = commits_dos_pasos()
        comentarios = [
            comentario("/aprobar coe", login="carla_otra", creado="2026-11-20T12:00:00Z", cid=1),
        ]
        pol = json_copia(POLITICA_PRUEBA)
        pol["roles"]["coe"] = ["carla_otra", AUTOR]
        self.assertEqual(len(mod.aprobaciones_validas(pol, comentarios, commits, SHA1, AUTOR)), 1)
        self.assertEqual(mod.aprobaciones_validas(pol, comentarios, commits, SHA2, AUTOR), [])

    def test_aprobaciones_ignoran_bots_y_texto_que_no_es_comando(self):
        commits = commits_dos_pasos()
        comentarios = [
            comentario("/aprobar coe", bot=True, creado="2026-11-22T00:00:00Z", cid=1),
            comentario("me parece bien", creado="2026-11-22T00:00:00Z", cid=2),
            comentario("/aprobar coe", creado="2026-11-22T00:00:00Z", cid=3),
        ]
        validas = mod.aprobaciones_validas(POLITICA_PRUEBA, comentarios, commits, SHA2, AUTOR)
        self.assertEqual([(v["rol"], v["demo"]) for v in validas], [("coe", True)])


class ControlYEstadoTest(unittest.TestCase):
    def _cliente_pr(self, comentarios, head=SHA2, estado_pr="open"):
        return cliente({
            ("GET", "/pulls/9"): (200, {"number": 9, "state": estado_pr, "head": {"sha": head},
                                        "user": {"login": AUTOR}}),
            ("GET", "/issues/9/comments"): pagina_unica(comentarios),
            ("GET", "/pulls/9/commits"): pagina_unica([
                {"sha": SHA1, "commit": {"committer": {"date": "2026-11-20T09:00:00Z"}}},
                {"sha": SHA2, "commit": {"committer": {"date": "2026-11-21T09:00:00Z"}}},
            ]),
            ("POST", f"/statuses/{SHA2}"): (201, {}),
            ("POST", "/issues/9/comments"): (201, {"id": 55}),
        })

    def test_estado_pendiente_nombra_los_comandos_que_faltan(self):
        cli, transp = self._cliente_pr([estado_control()])
        resumen = mod.estado_pr(cli, 9, SHA2, POLITICA_PRUEBA, "NIVEL_3", ["cuentas_saldos"], AUTOR)
        self.assertEqual(resumen["estado"], "pendiente")
        self.assertIn("/aprobar coe", resumen["descripcion"])
        self.assertIn("/aprobar gobierno", resumen["descripcion"])
        self.assertEqual(transp.llamadas_a("POST", f"/statuses/{SHA2}")[0]["cuerpo"]["state"], "pending")

    def test_autoaprobacion_demo_completa_nivel_2(self):
        comentarios = [estado_control(nivel="NIVEL_2"),
                       comentario("/aprobar coe", creado="2026-11-22T00:00:00Z", cid=7)]
        cli, transp = self._cliente_pr(comentarios)
        resumen = mod.estado_pr(cli, 9, SHA2, POLITICA_PRUEBA, "NIVEL_2", ["cuentas_saldos"], AUTOR)
        self.assertEqual(resumen["estado"], "exito")
        self.assertEqual(transp.llamadas_a("POST", f"/statuses/{SHA2}")[0]["cuerpo"]["state"], "success")

    def test_nivel_1_exige_responsable_por_cada_producto(self):
        comentarios = [comentario("/aprobar responsable_producto cuentas_saldos",
                                  creado="2026-11-22T00:00:00Z", cid=8)]
        cli, _ = self._cliente_pr(comentarios)
        resumen = mod.estado_pr(cli, 9, SHA2, POLITICA_PRUEBA, "NIVEL_1",
                                ["cuentas_saldos", "tarjetas_consumos"], AUTOR, publicar=False)
        self.assertEqual(resumen["estado"], "pendiente")
        self.assertIn("/aprobar responsable_producto tarjetas_consumos", resumen["descripcion"])

    def test_bloqueado_o_error_es_fallo_sin_consultar_aprobaciones(self):
        cli, transp = self._cliente_pr([])
        resumen = mod.estado_pr(cli, 9, SHA2, POLITICA_PRUEBA, "BLOQUEADO", [], AUTOR, "ERROR")
        self.assertEqual(resumen["estado"], "fallo")
        self.assertIn("error del control", resumen["descripcion"].lower())
        self.assertEqual(transp.llamadas_a("GET", "/issues/9/comments"), [])

    def test_leer_control_ignora_estados_falsificados_por_personas(self):
        falso = comentario(MARCA + "\n<!-- control-contratos-estado: {\"nivel\": \"NIVEL_1\", \"sha\": \"x\"} -->",
                           login="atacante", cid=2)
        self.assertIsNone(mod.leer_control([falso]))
        real = estado_control(nivel="NIVEL_3")
        self.assertEqual(mod.leer_control([falso, real])["nivel"], "NIVEL_3")

    def test_responder_registra_y_confirma_en_modo_demo(self):
        cli, transp = self._cliente_pr([estado_control(nivel="NIVEL_2")])
        evento = {"issue": {"number": 9}, "comment": {"body": "/aprobar coe",
                                                       "user": {"login": AUTOR}}}
        accion = mod.responder(cli, evento, POLITICA_PRUEBA)
        self.assertEqual(accion, "registrada")
        cuerpo = transp.llamadas_a("POST", "/issues/9/comments")[-1]["cuerpo"]["body"]
        self.assertIn("Aprobación registrada", cuerpo)
        self.assertIn("Modo demo", cuerpo)
        self.assertNotIn("azuredatabricks", cuerpo)

    def test_responder_sin_control_o_con_control_de_otro_commit(self):
        evento = {"issue": {"number": 9}, "comment": {"body": "/aprobar coe", "user": {"login": AUTOR}}}
        cli, transp = self._cliente_pr([])
        self.assertEqual(mod.responder(cli, evento, POLITICA_PRUEBA), "sin_control")
        cli, transp = self._cliente_pr([estado_control(sha=SHA1)])
        self.assertEqual(mod.responder(cli, evento, POLITICA_PRUEBA), "otro_commit")
        self.assertEqual(transp.llamadas_a("POST", f"/statuses/{SHA2}"), [])

    def test_responder_rechaza_usuario_no_autorizado(self):
        evento = {"issue": {"number": 9}, "comment": {"body": "/aprobar coe", "user": {"login": "intruso"}}}
        cli, transp = self._cliente_pr([estado_control(nivel="NIVEL_2")])
        self.assertEqual(mod.responder(cli, evento, POLITICA_PRUEBA), "rechazada")
        self.assertIn("no figura", transp.llamadas_a("POST", "/issues/9/comments")[-1]["cuerpo"]["body"])

    def test_sincronizar_sin_control_del_commit_deja_pendiente(self):
        cli, transp = self._cliente_pr([estado_control(sha=SHA1)])
        self.assertEqual(mod.sincronizar(cli, 9, SHA2, POLITICA_PRUEBA), "esperando")
        self.assertEqual(transp.llamadas_a("POST", f"/statuses/{SHA2}")[0]["cuerpo"]["state"], "pending")


class DecisionYCuerpoTest(unittest.TestCase):
    def evidencia(self, resultado="APROBABLE", nivel="NIVEL_2"):
        return {"resultado_global": resultado, "nivel_global": nivel,
                "contratos": [{"contrato_id": "cuentas_saldos"}, {"contrato_id": "cuentas_saldos"}]}

    def test_decidir_aprobable(self):
        salida = mod.decidir("0", True, self.evidencia())
        self.assertEqual((salida["resultado"], salida["nivel"], salida["etiqueta"]),
                         ("APROBABLE", "NIVEL_2", "nivel-2"))
        self.assertEqual(salida["productos"], "cuentas_saldos")

    def test_decidir_suma_productos_de_transformaciones_sin_contrato(self):
        evidencia = {"resultado_global": "APROBABLE", "nivel_global": "NIVEL_1", "contratos": [],
                     "productos_extra": ["tarjetas_consumos"]}
        salida = mod.decidir("0", True, evidencia)
        self.assertEqual((salida["nivel"], salida["productos"]), ("NIVEL_1", "tarjetas_consumos"))

    def test_decidir_bloqueado_con_codigo_1(self):
        salida = mod.decidir("1", True, self.evidencia("BLOQUEADO", "BLOQUEADO"))
        self.assertEqual((salida["resultado"], salida["etiqueta"]), ("BLOQUEADO", "bloqueado"))

    def test_decidir_error_si_el_previo_fallo_o_no_hay_codigo(self):
        salida = mod.decidir("0", False, self.evidencia(), "Falló el linter")
        self.assertEqual(salida["resultado"], "ERROR")
        self.assertEqual(salida["motivo"], "Falló el linter")
        self.assertEqual(mod.decidir("", False, None)["resultado"], "ERROR")
        self.assertEqual(mod.decidir("2", True, self.evidencia())["resultado"], "ERROR")

    def test_preparar_cuerpo_tiene_marcador_y_estado_legible(self):
        texto = mod.preparar_cuerpo("### Control\ncontenido", "APROBABLE", "NIVEL_2",
                                    ["cuentas_saldos"], SHA2)
        self.assertTrue(texto.startswith(MARCA + "\n### Control"))
        comentarios = [comentario(texto, bot=True, cid=3)]
        self.assertEqual(mod.leer_control(comentarios)["nivel"], "NIVEL_2")

    def test_preparar_cuerpo_sin_informe_y_con_error(self):
        texto = mod.preparar_cuerpo(None, "ERROR", "BLOQUEADO", [], SHA2, "El motor falló.")
        self.assertIn("error del control", texto)
        self.assertIn("**Motivo:** El motor falló.", texto)
        self.assertIn("Revise el job control-contratos", texto)

    def test_promotor_resuelve_el_rol_a_sus_usuarios(self):
        # promocion_pre: [coe] significa que pueden promover los usuarios del rol coe.
        self.assertTrue(mod.promotor(POLITICA_PRUEBA, AUTOR))
        self.assertFalse(mod.promotor(POLITICA_PRUEBA, "intruso"))
        self.assertFalse(mod.promotor({"promocion_pre": []}, AUTOR))


if __name__ == "__main__":
    unittest.main()
