import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import unittest

from apoyo import cliente, pagina_unica
import etiquetas as mod


class EtiquetasTest(unittest.TestCase):
    def test_cambios_quita_otros_niveles_y_respeta_ajenas(self):
        agregar, quitar = mod.cambios(["nivel-1", "documentacion", "bloqueado"], "nivel-2")
        self.assertEqual(agregar, ["nivel-2"])
        self.assertEqual(quitar, ["bloqueado", "nivel-1"])

    def test_cambios_sin_trabajo_si_ya_esta(self):
        self.assertEqual(mod.cambios(["nivel-3"], "nivel-3"), ([], []))

    def test_etiqueta_de_nivel_y_error_con_desconocido(self):
        self.assertEqual(mod.etiqueta_de_nivel("BLOQUEADO"), "bloqueado")
        self.assertEqual(mod.etiqueta_de_nivel("NIVEL_3"), "nivel-3")
        with self.assertRaises(ValueError):
            mod.etiqueta_de_nivel("NIVEL_9")

    def test_fijar_llama_a_la_api_con_quitar_y_agregar(self):
        cli, transp = cliente({
            ("GET", "/issues/5/labels"): pagina_unica([{"name": "nivel-1"}, {"name": "ajena"}]),
            ("DELETE", "/issues/5/labels/nivel-1"): (200, []),
            ("POST", "/issues/5/labels"): (200, []),
        })
        agregar, quitar = mod.fijar(cli, 5, "NIVEL_2")
        self.assertEqual((agregar, quitar), (["nivel-2"], ["nivel-1"]))
        self.assertEqual(transp.llamadas_a("POST", "/issues/5/labels")[0]["cuerpo"], {"labels": ["nivel-2"]})

    def test_nivel_desde_etiquetas(self):
        self.assertEqual(mod.nivel_desde_etiquetas(["nivel-2", "x"]), "NIVEL_2")
        self.assertIsNone(mod.nivel_desde_etiquetas(["x"]))


if __name__ == "__main__":
    unittest.main()
