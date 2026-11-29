import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import io
import os
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout

import estilo as mod

GUION_LARGO = "\u2014"
GUION_MEDIO = "\u2013"
TILDE = "\x7e"
NOMBRES = ["acmecorp", "lumen", "globex"]
ENTORNO = {"NOMBRES_PROHIBIDOS": "acmecorp,lumen:propio,globex"}


def reglas(ruta, texto):
    return sorted({h.regla for h in mod.revisar_texto(ruta, texto)})


@mock.patch.dict(os.environ, ENTORNO)
class EstiloPositivosTest(unittest.TestCase):
    def test_guion_largo_y_medio_en_cualquier_texto(self):
        self.assertEqual(reglas("a.md", "uno " + GUION_LARGO + " dos"), ["guion_largo"])
        self.assertEqual(reglas("a.txt", "rango 1" + GUION_MEDIO + "2"), ["guion_medio"])

    def test_tilde_de_aproximacion(self):
        self.assertEqual(reglas("a.md", "tarda " + TILDE + "5 minutos"), ["tilde_aproximacion"])
        self.assertEqual(reglas("a.yaml", "rango 5" + TILDE + "10"), ["tilde_aproximacion"])
        self.assertEqual(reglas("a.sql", "dura " + TILDE + " 3 dias"), ["tilde_aproximacion"])

    def test_nombres_de_otros_clientes_con_acentos_y_mayusculas(self):
        for nombre in NOMBRES:
            self.assertIn("nombre_no_permitido", reglas("a.md", "Caso " + nombre.upper() + " aqui"))
        self.assertIn("nombre_no_permitido", reglas("a.md", "Glóbex en la demo"))

    def test_nombre_propio_solo_con_mayuscula(self):
        self.assertIn("nombre_no_permitido", reglas("a.md", "Caso Lumen en la demo"))
        self.assertEqual(reglas("a.md", "la luz en lumen bajo"), [])

    def test_el_mensaje_no_repite_el_nombre(self):
        hallazgos = mod.revisar_texto("a.md", NOMBRES[0].upper())
        self.assertTrue(hallazgos)
        for hallazgo in hallazgos:
            self.assertNotIn(NOMBRES[0], hallazgo.mensaje.lower())


@mock.patch.dict(os.environ, ENTORNO)
class EstiloNegativosTest(unittest.TestCase):
    def test_texto_limpio_sin_hallazgos(self):
        texto = "Control de contratos: 5 de 6 atributos, rango 5 a 10, aprox. cinco minutos.\n"
        self.assertEqual(mod.revisar_texto("a.md", texto), [])

    def test_palabra_que_contiene_nombre_no_coincide(self):
        self.assertEqual(reglas("a.md", NOMBRES[1] + "xyz y " + NOMBRES[0] + "sos"), [])

    def test_tilde_en_extension_no_textual_no_se_marca(self):
        self.assertEqual(reglas("a.csv", "valor " + TILDE + "5"), [])

    def test_tilde_no_numerica_no_se_marca(self):
        self.assertEqual(reglas("a.md", "use la " + TILDE + "casa"), [])

    def test_rutas_ignoradas(self):
        self.assertTrue(mod.ignorada("vendor/odcs/x.json"))
        self.assertTrue(mod.ignorada(".base/src/x.py"))
        self.assertTrue(mod.ignorada("docs/imagen.png"))
        self.assertFalse(mod.ignorada("docs/CICD.md"))

    def test_binario_se_omite(self):
        self.assertTrue(mod.es_binario(b"abc\x00def"))
        self.assertFalse(mod.es_binario("texto".encode("utf-8")))


@mock.patch.dict(os.environ, ENTORNO)
class EstiloArchivosYCliTest(unittest.TestCase):
    def test_cli_codigos_de_salida(self):
        with tempfile.TemporaryDirectory() as carpeta:
            limpio = os.path.join(carpeta, "limpio.md")
            sucio = os.path.join(carpeta, "sucio.md")
            binario = os.path.join(carpeta, "dato.bin")
            with open(limpio, "w", encoding="utf-8") as f:
                f.write("Todo bien.\n")
            with open(sucio, "w", encoding="utf-8") as f:
                f.write("malo " + GUION_LARGO + "\n")
            with open(binario, "wb") as f:
                f.write(b"\x00" + GUION_LARGO.encode("utf-8"))
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                self.assertEqual(mod._principal([limpio, binario]), 0)
                self.assertEqual(mod._principal([sucio]), 1)
            self.assertIn("guion_largo", buffer.getvalue())
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(mod._principal([os.path.join(carpeta, "no_existe.md")]), 2)

    def test_vendor_no_se_revisa_aunque_tenga_hallazgos(self):
        # Las rutas llegan relativas desde git, por eso el cambio de carpeta.
        anterior = os.getcwd()
        with tempfile.TemporaryDirectory() as carpeta:
            os.makedirs(os.path.join(carpeta, "vendor"))
            with open(os.path.join(carpeta, "vendor", "x.md"), "w", encoding="utf-8") as f:
                f.write(GUION_LARGO)
            os.chdir(carpeta)
            try:
                hallazgos, revisados = mod.revisar_archivos(["vendor/x.md"])
            finally:
                os.chdir(anterior)
        self.assertEqual((hallazgos, revisados), ([], 0))


if __name__ == "__main__":
    unittest.main()
