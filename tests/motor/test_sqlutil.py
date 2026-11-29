import unittest

from contratos import sqlutil


class IdentificadoresTest(unittest.TestCase):
    def test_acepta_identificadores_simples(self):
        self.assertEqual(sqlutil.ident("saldo_diario"), "saldo_diario")
        self.assertEqual(sqlutil.tabla("catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_diario"),
                         "catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_diario")

    def test_rechaza_guiones_puntos_y_inyeccion(self):
        for malo in ["bcp-poc", "a b", "x;DROP", "", "1abc", "a`b", "a'b"]:
            with self.subTest(valor=malo), self.assertRaises(sqlutil.ErrorSQL):
                sqlutil.ident(malo)

    def test_tabla_tiene_una_a_tres_partes(self):
        with self.assertRaises(sqlutil.ErrorSQL):
            sqlutil.tabla("a.b.c.d")
        with self.assertRaises(sqlutil.ErrorSQL):
            sqlutil.tabla("a..b")

    def test_grupo_se_cita_con_acento_invertido(self):
        self.assertEqual(sqlutil.grupo("gr_cuentas_saldos_lectura"), "`gr_cuentas_saldos_lectura`")
        with self.assertRaises(sqlutil.ErrorSQL):
            sqlutil.grupo("gr`x")


class LiteralesTest(unittest.TestCase):
    def test_escapa_comillas_y_barras(self):
        self.assertEqual(sqlutil.literal("O'Brien"), "'O''Brien'")
        self.assertEqual(sqlutil.literal("a\\b"), "'a\\\\b'")

    def test_numeros_booleanos_y_nulos(self):
        self.assertEqual(sqlutil.literal(None), "NULL")
        self.assertEqual(sqlutil.literal(True), "TRUE")
        self.assertEqual(sqlutil.literal(3), "3")

    def test_rechaza_caracter_nulo(self):
        with self.assertRaises(sqlutil.ErrorSQL):
            sqlutil.literal("a\x00b")


class TiposTest(unittest.TestCase):
    def test_tipos_permitidos_se_normalizan(self):
        self.assertEqual(sqlutil.tipo_columna("decimal(18, 2)"), "DECIMAL(18,2)")
        self.assertEqual(sqlutil.tipo_columna("STRING"), "STRING")

    def test_rechaza_tipos_fuera_de_lista(self):
        for malo in ["STRING); DROP TABLE x --", "ARRAY<STRING>", "VARCHAR(10)", None]:
            with self.subTest(tipo=malo), self.assertRaises(sqlutil.ErrorSQL):
                sqlutil.tipo_columna(malo)
