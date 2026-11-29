import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import unittest

from apoyo import cliente, pagina_unica
import estado as mod


class EstadoTest(unittest.TestCase):
    def test_recortar_respeta_el_limite(self):
        texto = "palabra " * 60
        recortado = mod.recortar(texto)
        self.assertLessEqual(len(recortado), mod.LIMITE_DESCRIPCION)
        self.assertTrue(recortado.endswith("."))

    def test_publicar_mapea_estados_a_github(self):
        cli, transp = cliente({("POST", "/statuses/abc123"): (201, {})})
        cuerpo = mod.publicar(cli, "abc123", "exito", "Listo")
        enviado = transp.llamadas_a("POST", "/statuses/abc123")[0]["cuerpo"]
        self.assertEqual(enviado["state"], "success")
        self.assertEqual(enviado["context"], "aprobacion-nivel")
        self.assertEqual(cuerpo, enviado)

    def test_publicar_rechaza_estado_desconocido(self):
        cli, _ = cliente()
        with self.assertRaises(ValueError):
            mod.publicar(cli, "abc", "raro", "x")

    def test_exigir_aprobacion_usa_el_estado_mas_reciente_del_contexto(self):
        estados = [
            {"context": "otro", "state": "failure"},
            {"context": "aprobacion-nivel", "state": "success"},
            {"context": "aprobacion-nivel", "state": "pending"},
        ]
        cli, _ = cliente({("GET", "/commits/abc/statuses"): pagina_unica(estados)})
        self.assertTrue(mod.exigir_aprobacion(cli, "abc"))

    def test_exigir_aprobacion_rechaza_si_no_es_success(self):
        cli, _ = cliente({("GET", "/commits/abc/statuses"): pagina_unica(
            [{"context": "aprobacion-nivel", "state": "pending"}])})
        with self.assertRaises(mod.GuardiaRechazada):
            mod.exigir_aprobacion(cli, "abc")

    def test_exigir_aprobacion_rechaza_si_no_hay_estado(self):
        cli, _ = cliente({("GET", "/commits/abc/statuses"): pagina_unica([])})
        with self.assertRaises(mod.GuardiaRechazada):
            mod.exigir_aprobacion(cli, "abc")


if __name__ == "__main__":
    unittest.main()
