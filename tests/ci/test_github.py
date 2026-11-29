import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import _github
from apoyo import Transporte, cliente, pagina_unica


class ClienteGitHubTest(unittest.TestCase):
    def test_pedir_devuelve_json_y_envia_cabeceras_sin_mostrar_token(self):
        cli, transp = cliente({("GET", "/pulls/7"): (200, {"number": 7})})
        _, datos = cli.pedir("GET", "/pulls/7")
        self.assertEqual(datos, {"number": 7})
        cabeceras = transp.llamadas[0]["cabeceras"]
        self.assertEqual(cabeceras["Authorization"], "Bearer token-falso-no-real")
        self.assertEqual(cabeceras["User-Agent"], "contratos-ci")

    def test_error_no_incluye_token_y_expone_mensaje(self):
        cli, _ = cliente({("POST", "/statuses/abc"): (422, {"message": "Validation Failed"})})
        with self.assertRaises(_github.ErrorGitHub) as contexto:
            cli.json("POST", "/statuses/abc", {"state": "success"})
        self.assertEqual(contexto.exception.estado, 422)
        self.assertNotIn("token-falso", str(contexto.exception))
        self.assertIn("Validation Failed", str(contexto.exception))

    def test_paginar_concatena_paginas(self):
        primera = [{"n": i} for i in range(100)]
        segunda = [{"n": 100}, {"n": 101}]
        cli, transp = cliente({("GET", "/issues/1/comments"): lambda q: (
            200, primera if q["page"] == "1" else segunda)})
        todos = cli.paginar("/issues/1/comments")
        self.assertEqual(len(todos), 102)
        self.assertEqual(len(transp.llamadas_a("GET", "/issues/1/comments")), 2)

    def test_paginar_rechaza_respuesta_que_no_es_lista(self):
        cli, _ = cliente({("GET", "/x"): (200, {"a": 1})})
        with self.assertRaises(_github.ErrorGitHub):
            cli.paginar("/x")

    def test_desde_entorno_exige_token_y_repositorio(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "", "REPOSITORIO": "a/b"}, clear=True):
            with self.assertRaises(RuntimeError):
                _github.ClienteGitHub.desde_entorno()

    def test_repositorio_invalido(self):
        with self.assertRaises(ValueError):
            _github.ClienteGitHub("sin-barra", "t", transporte=Transporte())


class SalidasTest(unittest.TestCase):
    def test_escribir_salida_multilinea_usa_delimitador(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, "salida.txt")
            with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": ruta}):
                _github.escribir_salida("texto", "linea uno\nlinea dos")
                _github.escribir_salida("simple", "valor")
            with open(ruta, encoding="utf-8") as archivo:
                contenido = archivo.read()
        self.assertIn("texto<<FIN_TEXTO\nlinea uno\nlinea dos\nFIN_TEXTO\n", contenido)
        self.assertIn("simple=valor\n", contenido)

    def test_escribir_salida_sin_archivo_imprime_clave_valor(self):
        buffer = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=True), redirect_stdout(buffer):
            _github.escribir_salida("nivel", "NIVEL_2")
        self.assertEqual(buffer.getvalue(), "nivel=NIVEL_2\n")

    def test_ocultar_enlaces_espacio_oculta_el_catalogo_fisico(self):
        with mock.patch.dict(os.environ, {"BCP_CATALOGO": "catalogo_fisico_prueba"}):
            limpio = _github.ocultar_enlaces_espacio("Tabla catalogo_fisico_prueba.bcp_dev_x.t creada")
        self.assertNotIn("catalogo_fisico_prueba", limpio)
        self.assertIn("<catalogo>.bcp_dev_x.t", limpio)

    def test_sin_variable_de_catalogo_no_cambia_el_texto(self):
        entorno = {k: v for k, v in os.environ.items() if k != "BCP_CATALOGO"}
        with mock.patch.dict(os.environ, entorno, clear=True):
            self.assertEqual(_github.ocultar_enlaces_espacio("bcp_dev_x.t"), "bcp_dev_x.t")

    def test_ocultar_enlaces_espacio_oculta_host_y_conserva_texto(self):
        texto = ("Revise https://adb-123.11.azuredatabricks.net/?o=1 y "
                 "adb-9.9.azuredatabricks.net. Use databricks bundle deploy. "
                 "Vea https://github.com/dueno/repo-prueba/pull/3")
        limpio = _github.ocultar_enlaces_espacio(texto)
        self.assertNotIn("azuredatabricks", limpio)
        self.assertIn("databricks bundle deploy", limpio)
        self.assertIn("https://github.com/dueno/repo-prueba/pull/3", limpio)

    def test_leer_evento_lee_json(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, "evento.json")
            with open(ruta, "w", encoding="utf-8") as archivo:
                json.dump({"issue": {"number": 4}}, archivo)
            self.assertEqual(_github.leer_evento(ruta)["issue"]["number"], 4)


if __name__ == "__main__":
    unittest.main()
