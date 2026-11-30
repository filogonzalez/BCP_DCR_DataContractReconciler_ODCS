import unittest

from contratos import aplicar, parser
from contratos.adaptadores.falsos import CatalogoFalso, GruposFalsos
from tests.motor import ayuda

ONBOARDING = ayuda.ESCENARIOS / "onboarding_tarjetas" / "cambio" / "contratos"


def _contratos_repo():
    return [parser.cargar_archivo(ayuda.RAIZ / "contratos" / "cuentas_saldos.odcs.yaml")[0]]


def _tarjetas():
    return parser.cargar_archivo(ONBOARDING / "tarjetas_consumos.odcs.yaml")[0]


class PlanTest(unittest.TestCase):
    def test_tablas_nuevas_crean_tablas_permisos_y_etiquetas(self):
        plan = aplicar.planificar(ayuda.contexto(), _contratos_repo(), catalogo=CatalogoFalso(),
                                  grupos=GruposFalsos(["gr_cuentas_saldos_lectura"]))
        self.assertEqual(plan.tablas_crear, 2)
        self.assertEqual(plan.columnas_agregar, 0)
        # USE CATALOG y USE SCHEMA una vez, y SELECT por cada tabla
        self.assertEqual(plan.permisos, 4)
        self.assertGreater(plan.etiquetas, 0)
        self.assertEqual(plan.mascaras, 0)
        self.assertEqual(plan.advertencias, [])

    def test_etiquetas_del_esquema_ya_aplicadas_no_se_proponen(self):
        ctx = ayuda.contexto()
        esquema = ctx.catalogo + "." + ctx.esquema_fisico("cuentas_saldos")
        aplicadas = {esquema: {"bcp_producto": "cuentas_saldos", "bcp_dominio": "banca_personas"}}
        con = aplicar.planificar(ctx, _contratos_repo(), catalogo=CatalogoFalso(esquemas=aplicadas),
                                 grupos=GruposFalsos(["gr_cuentas_saldos_lectura"]))
        sin = aplicar.planificar(ctx, _contratos_repo(), catalogo=CatalogoFalso(),
                                 grupos=GruposFalsos(["gr_cuentas_saldos_lectura"]))
        self.assertEqual(sin.etiquetas - con.etiquetas, 2)
        self.assertFalse(any(sql.startswith("ALTER SCHEMA") for sql in con.sentencias))

    def test_no_hay_sentencias_destructivas(self):
        plan = aplicar.planificar(ayuda.contexto(), _contratos_repo(), catalogo=CatalogoFalso(),
                                  grupos=GruposFalsos(["gr_cuentas_saldos_lectura"]))
        for sql in plan.sentencias:
            self.assertNotIn("DROP", sql.upper())
            self.assertNotIn("RENAME", sql.upper())

    def test_tabla_existente_solo_agrega_columnas_faltantes(self):
        existentes = {
            "catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_diario": {"etiquetas": {}},
            "catalogo_pruebas.bcp_dev_cuentas_saldos.movimiento_diario": {"etiquetas": {}},
        }
        columnas = {
            "catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_diario": {"fecha": "DATE", "cuenta_id": "STRING",
                                                        "agencia_id": "STRING", "moneda": "STRING"},
            "catalogo_pruebas.bcp_dev_cuentas_saldos.movimiento_diario": {"fecha": "DATE", "cuenta_id": "STRING",
                                                             "total_abonos": "DECIMAL(18,2)",
                                                             "total_cargos": "DECIMAL(18,2)",
                                                             "num_movimientos": "BIGINT"},
        }
        plan = aplicar.planificar(ayuda.contexto(), _contratos_repo(),
                                  catalogo=CatalogoFalso(tablas=existentes, columnas=columnas),
                                  grupos=GruposFalsos([]))
        self.assertEqual(plan.tablas_crear, 0)
        self.assertEqual(plan.columnas_agregar, 1)  # saldo_cierre
        self.assertTrue(any("ADD COLUMNS" in s for s in plan.sentencias))
        self.assertEqual(plan.permisos, 0)
        self.assertTrue(any("no existe" in a for a in plan.advertencias))

    def test_columna_personal_recibe_mascara(self):
        plan = aplicar.planificar(ayuda.contexto(), [_tarjetas()], catalogo=CatalogoFalso(),
                                  grupos=GruposFalsos(["gr_tarjetas_consumos_lectura"]))
        self.assertEqual(plan.mascaras, 1)
        self.assertTrue(any("SET MASK" in s and "nombre_titular" in s for s in plan.sentencias))
        self.assertTrue(any(s.startswith("CREATE OR REPLACE FUNCTION") for s in plan.sentencias))
        self.assertEqual(plan.sentencias[0].split("(")[0].split()[-1].count("."), 2)

    def test_plan_es_determinista(self):
        a = aplicar.planificar(ayuda.contexto(), _contratos_repo(), catalogo=CatalogoFalso(),
                               grupos=GruposFalsos(["gr_cuentas_saldos_lectura"])).a_dict()
        b = aplicar.planificar(ayuda.contexto(), _contratos_repo(), catalogo=CatalogoFalso(),
                               grupos=GruposFalsos(["gr_cuentas_saldos_lectura"])).a_dict()
        self.assertEqual(a, b)

    def test_sin_grupo_se_advierte_sin_permisos(self):
        plan = aplicar.planificar(ayuda.contexto(), _contratos_repo(), catalogo=CatalogoFalso(),
                                  grupos=GruposFalsos([]))
        self.assertEqual(plan.permisos, 0)
        self.assertTrue(plan.advertencias)


if __name__ == "__main__":
    unittest.main()
