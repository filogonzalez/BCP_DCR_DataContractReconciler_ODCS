import contextlib
import io
import pathlib
import unittest

from contratos import cli
from tests.motor import ayuda

RAIZ_SRC = ayuda.RAIZ / "src" / "contratos"
PROHIBIDO_LLAMADA = "print" + "("


def _cli(*argv):
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo = cli.main(list(argv))
    return codigo, salida.getvalue()


class CliTest(unittest.TestCase):
    def _validar(self, caso, *extra):
        carpeta = ayuda.ESCENARIOS / caso
        return _cli("--raiz", str(ayuda.RAIZ), "--sin-databricks", "--politicas", str(carpeta / "base" / "politicas"),
                    "validar", "--base-ref", str(carpeta / "base"), "--head-ref", str(carpeta / "cambio"),
                    "--escenario", str(carpeta), *extra)

    def test_aprobable_sale_con_cero(self):
        codigo, salida = self._validar("a_tabla_nueva")
        self.assertEqual(codigo, 0)
        self.assertTrue(salida.startswith("<!-- control-contratos -->\n"))

    def test_bloqueado_sale_con_uno(self):
        codigo, _ = self._validar("b1_frecuencia_bloqueada")
        self.assertEqual(codigo, 1)

    def test_error_de_configuracion_sale_con_dos(self):
        codigo, _ = _cli("--raiz", "/ruta/que/no/existe", "--sin-databricks", "validar",
                         "--base-ref", "a", "--head-ref", "b")
        self.assertEqual(codigo, 2)

    def test_comando_que_requiere_databricks_sale_con_dos_en_offline(self):
        codigo, _ = _cli("--raiz", str(ayuda.RAIZ), "--sin-databricks", "registrar", "--sha", "abc")
        self.assertEqual(codigo, 2)

    def test_salida_json_y_md_se_escriben(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            md = pathlib.Path(tmp) / "informe.md"
            js = pathlib.Path(tmp) / "evidencia.json"
            codigo, salida = self._validar("seguridad_email", "--salida-md", str(md), "--salida-json", str(js))
            self.assertEqual(codigo, 1)
            self.assertEqual(salida, "")
            self.assertTrue(md.read_text(encoding="utf-8").startswith("<!-- control-contratos -->"))
            self.assertIn("BLOQUEADO", js.read_text(encoding="utf-8"))


class EstiloTest(unittest.TestCase):
    def _archivos(self):
        for ruta in list(RAIZ_SRC.rglob("*.py")) + list((ayuda.RAIZ / "tests" / "motor").rglob("*.py")):
            yield ruta

    def test_sin_guiones_largos_ni_tilde_aproximada_en_el_codigo(self):
        for ruta in self._archivos():
            texto = ruta.read_text(encoding="utf-8")
            for caracter in ("\u2014", "\u2013", "\x7e"):
                self.assertNotIn(caracter, texto, str(ruta) + " contiene " + repr(caracter))

    def test_no_se_usa_la_llamada_de_impresion_en_el_paquete(self):
        for ruta in RAIZ_SRC.rglob("*.py"):
            self.assertNotIn(PROHIBIDO_LLAMADA, ruta.read_text(encoding="utf-8"), str(ruta))

    def test_sql_del_paquete_no_se_arma_con_f_strings(self):
        for ruta in RAIZ_SRC.rglob("*.py"):
            for linea in ruta.read_text(encoding="utf-8").splitlines():
                if "SELECT" in linea or "INSERT" in linea or "ALTER" in linea:
                    self.assertFalse(linea.lstrip().startswith(("f\"", "f'")), str(ruta) + ": " + linea)


if __name__ == "__main__":
    unittest.main()
