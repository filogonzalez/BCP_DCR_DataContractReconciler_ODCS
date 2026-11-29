import tempfile
import pathlib
import unittest

from contratos import sqlrunner
from contratos.adaptadores.falsos import EjecutorFalso
from tests.motor import ayuda


class DividirTest(unittest.TestCase):
    def test_divide_por_punto_y_coma(self):
        partes = sqlrunner.dividir("SELECT 1; SELECT 2;\n SELECT 3")
        self.assertEqual(partes, ["SELECT 1", "SELECT 2", "SELECT 3"])

    def test_no_divide_dentro_de_literales(self):
        partes = sqlrunner.dividir("INSERT INTO t VALUES ('a;b'); SELECT 'x'';y'")
        self.assertEqual(partes, ["INSERT INTO t VALUES ('a;b')", "SELECT 'x'';y'"])

    def test_respeta_escape_con_barra_invertida(self):
        partes = sqlrunner.dividir("SELECT 'a\\';b'; SELECT 2")
        self.assertEqual(partes, ["SELECT 'a\\';b'", "SELECT 2"])

    def test_no_divide_dentro_de_identificadores_citados(self):
        partes = sqlrunner.dividir("SELECT `a;b` FROM t; SELECT 1")
        self.assertEqual(partes, ["SELECT `a;b` FROM t", "SELECT 1"])

    def test_quita_comentarios_de_linea_completa(self):
        partes = sqlrunner.dividir("-- cabecera\nSELECT 1;\n-- nada\n")
        self.assertEqual(partes, ["SELECT 1"])

    def test_literal_sin_cerrar_es_error(self):
        with self.assertRaises(sqlrunner.ErrorSQLArchivo):
            sqlrunner.dividir("SELECT 'abc; SELECT 1")


class SustituirTest(unittest.TestCase):
    def setUp(self):
        self.valores = ayuda.contexto().marcadores()

    def test_reemplaza_marcadores_conocidos(self):
        texto = sqlrunner.sustituir("SELECT * FROM {catalogo}.{esquema_gobierno}.x", self.valores)
        self.assertIn("catalogo_pruebas.bcp_gob_gobierno.x", texto)

    def test_llave_desconocida_fuera_de_literal_falla(self):
        with self.assertRaises(sqlrunner.ErrorSQLArchivo):
            sqlrunner.sustituir("SELECT {otro} FROM t", self.valores)

    def test_llaves_dentro_de_literal_se_permiten(self):
        texto = sqlrunner.sustituir("SELECT '{ejemplo}' FROM {catalogo}.a.b", self.valores)
        self.assertIn("'{ejemplo}'", texto)

    def test_faltan_valores_es_error(self):
        with self.assertRaises(sqlrunner.ErrorSQLArchivo):
            sqlrunner.sustituir("SELECT 1", {"catalogo": "catalogo_pruebas"})


class InsertarTest(unittest.TestCase):
    def test_valores_van_como_parametros_nombrados(self):
        sql, params = sqlrunner.sentencia_insertar(
            "catalogo_pruebas.bcp_gob_gobierno.control_resultados",
            {"contrato_id": "x'; DROP TABLE t; --", "pr_numero": 7, "marca": sqlrunner.Expr("current_timestamp()")},
            {"pr_numero": "CAST({p} AS INT)"})
        self.assertNotIn("DROP", sql)
        self.assertIn(":p0", sql)
        self.assertIn("CAST(:p1 AS INT)", sql)
        self.assertIn("current_timestamp()", sql)
        self.assertEqual(params["p0"], "x'; DROP TABLE t; --")
        self.assertEqual(params["tabla"], "catalogo_pruebas.bcp_gob_gobierno.control_resultados")

    def test_columna_invalida_falla(self):
        with self.assertRaises(Exception):
            sqlrunner.sentencia_insertar("a.b.c", {"mala-col": 1})


class EjecutarArchivoTest(unittest.TestCase):
    def test_ejecuta_sentencias_con_marcadores_sustituidos(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = pathlib.Path(tmp)
            (raiz / "sql").mkdir()
            (raiz / "sql" / "x.sql").write_text(
                "CREATE TABLE IF NOT EXISTS {catalogo}.{esquema_gobierno}.t (a STRING);\n"
                "INSERT INTO {core}.movimiento_core SELECT 'ok;no';\n", encoding="utf-8")
            from contratos.contexto import Contexto
            ctx = Contexto(raiz, "dev", config=ayuda.config_pruebas())
            ejecutor = EjecutorFalso()
            n = sqlrunner.ejecutar_archivo(ctx, ejecutor, "sql/x.sql")
        self.assertEqual(n, 2)
        self.assertIn("catalogo_pruebas.bcp_gob_gobierno.t", ejecutor.sentencias[0][0])
        self.assertIn("catalogo_pruebas.bcp_dev_core.movimiento_core", ejecutor.sentencias[1][0])
        self.assertIn("'ok;no'", ejecutor.sentencias[1][0])
