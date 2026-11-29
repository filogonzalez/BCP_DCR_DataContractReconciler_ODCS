import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import unittest

from apoyo import comentario, pagina_unica, cliente
import comentario as mod

MARCA = "<!-- control-contratos -->"


class ComentarioTest(unittest.TestCase):
    def test_asegurar_marcador_lo_antepone_si_falta(self):
        self.assertEqual(mod.asegurar_marcador("Hola", MARCA), MARCA + "\nHola")
        self.assertTrue(mod.asegurar_marcador(MARCA + "\nX", MARCA).startswith(MARCA + "\nX"))

    def test_buscar_comentario_exige_bot_y_marcador_y_toma_el_mas_reciente(self):
        comentarios = [
            comentario(MARCA + "\nviejo", bot=True, cid=1),
            comentario(MARCA + "\nfalso de una persona", login="otra", cid=2),
            comentario("sin marca", bot=True, cid=3),
            comentario(MARCA + "\nreciente", bot=True, cid=4),
        ]
        encontrado = mod.buscar_comentario(comentarios, MARCA)
        self.assertEqual(encontrado["id"], 4)

    def test_buscar_comentario_sin_coincidencia_devuelve_none(self):
        self.assertIsNone(mod.buscar_comentario([comentario("hola", bot=True)], MARCA))

    def test_upsert_crea_cuando_no_existe(self):
        cli, transp = cliente({
            ("GET", "/issues/12/comments"): pagina_unica([comentario("otro", bot=True, cid=5)]),
            ("POST", "/issues/12/comments"): (201, {"id": 77}),
        })
        accion, identificador = mod.upsert(cli, 12, MARCA, "### Resumen")
        self.assertEqual((accion, identificador), ("creado", 77))
        cuerpo = transp.llamadas_a("POST", "/issues/12/comments")[0]["cuerpo"]["body"]
        self.assertTrue(cuerpo.startswith(MARCA + "\n### Resumen"))

    def test_upsert_actualiza_el_existente(self):
        cli, transp = cliente({
            ("GET", "/issues/12/comments"): pagina_unica([comentario(MARCA + "\nviejo", bot=True, cid=9)]),
            ("PATCH", "/issues/comments/9"): (200, {"id": 9}),
        })
        accion, identificador = mod.upsert(cli, 12, MARCA, "nuevo texto")
        self.assertEqual((accion, identificador), ("actualizado", 9))
        self.assertEqual(transp.llamadas_a("POST", "/issues/12/comments"), [])
        self.assertIn("nuevo texto", transp.llamadas_a("PATCH", "/issues/comments/9")[0]["cuerpo"]["body"])

    def test_publicar_oculta_enlaces_del_espacio_de_trabajo(self):
        cli, transp = cliente({("POST", "/issues/3/comments"): (201, {"id": 1})})
        mod.publicar(cli, 3, "Vea https://adb-1.azuredatabricks.net/x")
        cuerpo = transp.llamadas_a("POST", "/issues/3/comments")[0]["cuerpo"]["body"]
        self.assertNotIn("azuredatabricks", cuerpo)


if __name__ == "__main__":
    unittest.main()
