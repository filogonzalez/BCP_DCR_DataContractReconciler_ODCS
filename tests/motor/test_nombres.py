"""Nombres logicos y fisicos: catalogo por variable de entorno, prefijos por ambiente, nombres mostrados,
marcadores SQL y exclusion de linaje por esquema. Ninguna prueba necesita BCP_CATALOGO."""

import contextlib
import copy
import io
import json
import os
import pathlib
import re
import tempfile
import unittest
from unittest import mock

from contratos import cli, generador, informe, motor, parser, politica, sqlrunner
from contratos.adaptadores import falsos
from contratos.contexto import Contexto, ErrorConfiguracion, cargar_config
from tests.motor import ayuda

RAIZ = ayuda.RAIZ
ESQUEMAS_LOGICOS = ("core", "cuentas_saldos", "tarjetas_consumos", "riesgo")
CATALOGO_ENV = "catalogo_entorno_prueba"


def _sin_variable():
    entorno = {k: v for k, v in os.environ.items() if k != "BCP_CATALOGO"}
    return mock.patch.dict(os.environ, entorno, clear=True)


def _con_variable(valor=CATALOGO_ENV):
    return mock.patch.dict(os.environ, {"BCP_CATALOGO": valor})


def _config_real():
    return cargar_config(RAIZ)


class EntornoTest(unittest.TestCase):
    def test_falta_la_variable_es_error_en_espanol(self):
        with _sin_variable():
            with self.assertRaises(ErrorConfiguracion) as caso:
                Contexto(RAIZ, "dev", config=_config_real())
        self.assertIn("BCP_CATALOGO", str(caso.exception))
        self.assertIn("Falta la variable", str(caso.exception))

    def test_la_variable_resuelve_el_catalogo_fisico_y_el_de_gobierno(self):
        with _con_variable():
            ctx = Contexto(RAIZ, "dev", config=_config_real())
        self.assertEqual(ctx.catalogo, CATALOGO_ENV)
        self.assertEqual(ctx.catalogo_gob, CATALOGO_ENV)
        self.assertEqual(ctx.catalogo_logico, "bcp_dev")
        self.assertEqual(ctx.prefijo_esquema, "bcp_dev_")

    def test_pre_usa_prefijo_y_catalogo_logico_de_pre(self):
        with _con_variable():
            ctx = Contexto(RAIZ, "pre", config=_config_real())
            self.assertEqual(ctx.catalogo_logico, "bcp_pre")
            self.assertEqual(ctx.tabla_fisica("cuentas_saldos", "saldo_diario"),
                             CATALOGO_ENV + ".bcp_pre_cuentas_saldos.saldo_diario")

    def test_sin_entorno_permitido_cae_a_catalogo_local(self):
        with _sin_variable():
            ctx = Contexto(RAIZ, "dev", config=_config_real(), permitir_sin_entorno=True)
        self.assertEqual(ctx.catalogo, "catalogo_local")
        self.assertEqual(ctx.tabla_fisica("core", "movimiento_core"), "catalogo_local.bcp_dev_core.movimiento_core")

    def test_gobierno_y_ambiente_deben_ser_el_mismo_catalogo(self):
        cfg = copy.deepcopy(_config_real())
        cfg["gobierno"]["catalogo"] = "otro_catalogo"
        with _con_variable():
            with self.assertRaises(ErrorConfiguracion):
                Contexto(RAIZ, "dev", config=cfg)

    def test_generar_offline_funciona_sin_variable(self):
        with _sin_variable(), tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as raiz:
            ayuda.raiz_temporal(raiz)
            with contextlib.redirect_stdout(io.StringIO()):
                codigo = cli.main(["--raiz", raiz, "--sin-databricks", "generar", "--salida", tmp])
            escritos = sorted(pathlib.Path(tmp).glob("*.job.yml"))
            texto = escritos[0].read_text(encoding="utf-8") if escritos else ""
        self.assertEqual(codigo, 0)
        self.assertEqual([p.name for p in escritos],
                         ["cuentas_saldos__movimiento_diario.job.yml", "cuentas_saldos__saldo_diario.job.yml"])
        self.assertIn("--catalogo", texto)
        self.assertIn("${var.catalogo}", texto)


class NombresTest(unittest.TestCase):
    def setUp(self):
        self.ctx = ayuda.contexto()
        self.cat = self.ctx.catalogo

    def test_tabla_fisica_lleva_el_prefijo_del_ambiente(self):
        self.assertEqual(self.ctx.tabla_fisica("core", "movimiento_core"), "catalogo_pruebas.bcp_dev_core.movimiento_core")
        self.assertEqual(self.ctx.tabla_fisica("riesgo", "exposicion_diaria"),
                         "catalogo_pruebas.bcp_dev_riesgo.exposicion_diaria")

    def test_gobierno_no_lleva_prefijo(self):
        self.assertEqual(self.ctx.tabla_gobierno("calidad_resultados"),
                         "catalogo_pruebas.bcp_gob_gobierno.calidad_resultados")

    def test_esquema_no_declarado_es_error(self):
        with self.assertRaises(ErrorConfiguracion):
            self.ctx.esquema_fisico("otro")

    def test_logico_de_tabla_del_ambiente(self):
        self.assertEqual(self.ctx.logico("catalogo_pruebas.bcp_dev_riesgo.exposicion_diaria"),
                         "riesgo.exposicion_diaria")

    def test_logico_de_gobierno_conserva_el_esquema_de_gobierno(self):
        self.assertEqual(self.ctx.logico("catalogo_pruebas.bcp_gob_gobierno.calidad_resultados"),
                         "bcp_gob_gobierno.calidad_resultados")

    def test_logico_de_otro_ambiente_o_catalogo_no_cambia(self):
        self.assertEqual(self.ctx.logico("catalogo_pruebas.bcp_pre_core.x"), "catalogo_pruebas.bcp_pre_core.x")
        self.assertEqual(self.ctx.logico("otro_catalogo.bcp_dev_core.x"), "otro_catalogo.bcp_dev_core.x")

    def test_ocultar_no_deja_pasar_el_catalogo_fisico(self):
        texto = self.ctx.ocultar("Falla en catalogo_pruebas.bcp_dev_core.movimiento_core y en catalogo_pruebas")
        self.assertEqual(texto, "Falla en core.movimiento_core y en bcp_dev")
        self.assertNotIn("catalogo_pruebas", self.ctx.ocultar("catalogo_pruebas.bcp_gob_otro.z"))

    def test_marcadores_tienen_un_esquema_por_nombre_logico(self):
        marcadores = self.ctx.marcadores()
        for logico in ESQUEMAS_LOGICOS:
            self.assertEqual(marcadores[logico], "catalogo_pruebas.bcp_dev_" + logico)
        for clave in ("catalogo", "catalogo_gob", "esquema_gobierno", "esquema_collibra", "ambiente"):
            self.assertIn(clave, marcadores)

    def test_sustitucion_de_esquema_logico(self):
        texto = sqlrunner.sustituir("INSERT OVERWRITE {core}.movimiento_core SELECT 1", self.ctx.marcadores())
        self.assertEqual(texto, "INSERT OVERWRITE catalogo_pruebas.bcp_dev_core.movimiento_core SELECT 1")

    def test_marcador_de_esquema_con_valor_invalido_falla(self):
        valores = dict(self.ctx.marcadores(), core="una.dos.tres")
        with self.assertRaises(sqlrunner.ErrorSQLArchivo):
            sqlrunner.sustituir("SELECT 1 FROM {core}.x", valores)


class SqlTest(unittest.TestCase):
    def _archivos(self):
        for carpeta in (RAIZ / "sql", RAIZ / "transformaciones"):
            yield from sorted(carpeta.rglob("*.sql"))

    def test_no_hay_create_catalog(self):
        for ruta in sorted((RAIZ / "sql").rglob("*.sql")):
            self.assertNotIn("CREATE CATALOG", ruta.read_text(encoding="utf-8").upper(), str(ruta))

    def test_esquemas_logicos_no_llevan_catalogo_literal(self):
        patron = re.compile(r"\{catalogo\}\.(core|cuentas_saldos|tarjetas_consumos|riesgo)\b")
        for ruta in self._archivos():
            self.assertIsNone(patron.search(ruta.read_text(encoding="utf-8")), str(ruta))

    def test_solo_marcadores_conocidos(self):
        conocidos = set(self.ctx_marcadores())
        for ruta in self._archivos():
            usados = set(re.findall(r"\{([A-Za-z_]+)\}", ruta.read_text(encoding="utf-8")))
            self.assertLessEqual(usados, conocidos, str(ruta))

    def test_todos_los_archivos_se_sustituyen(self):
        for ruta in self._archivos():
            relativa = ruta.relative_to(RAIZ).as_posix()
            sentencias = sqlrunner.sentencias_de_archivo(ayuda.contexto(), relativa)
            self.assertTrue(sentencias, relativa)
            for sentencia in sentencias:
                self.assertNotIn("CREATE CATALOG", sentencia.upper(), relativa)

    def ctx_marcadores(self):
        return ayuda.contexto().marcadores()


class ImpactoPorEsquemaTest(unittest.TestCase):
    SD = "catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_diario"

    def _filas(self):
        def fila(destino, tipo, eid, nombre):
            return {"source_table_full_name": self.SD, "target_table_full_name": destino, "entity_type": tipo,
                    "entity_id": eid, "entity_nombre": nombre}
        return [
            fila("catalogo_pruebas.bcp_dev_riesgo.exposicion_diaria", "JOB", "101", "consumidor"),
            fila("catalogo_pruebas.bcp_dev_tarjetas_consumos.consumo_diario", "JOB", "104", "tarjetas"),
            fila("catalogo_pruebas.bcp_gob_gobierno.calidad_resultados", "JOB", "103", "gobierno"),
            fila("catalogo_pruebas.bcp_gob_collibra_mock.activos_negocio", "JOB", "105", "collibra"),
            fila("catalogo_pruebas.bcp_gob_otro.z", "JOB", "106", "otro esquema del catalogo"),
            fila(None, "DASHBOARD_V3", "tab1", "Saldos por agencia"),
        ]

    def _dependientes(self):
        carpeta = ayuda.ESCENARIOS / "b2_insumo_intradia"
        git = falsos.GitCarpetas({"base": carpeta / "base", "cambio": carpeta / "cambio"})
        fx = falsos.cargar_fixture(carpeta)
        politicas = politica.cargar_politicas(carpeta / "base" / "politicas")
        resultados = motor.validar(ayuda.contexto(), git, "base", "cambio", politicas, uc=fx["catalogo"],
                                   linaje=falsos.LinajeFalso(self._filas()), grupos=fx["grupos"], ia=fx["ia"])
        return resultados, next(r for r in resultados if r.contrato_id == "cuentas_saldos")

    def test_solo_se_excluye_gobierno_y_collibra(self):
        _resultados, r = self._dependientes()
        nombres = [d["nombre"] for d in r.dependientes]
        self.assertNotIn("bcp_gob_gobierno.calidad_resultados", nombres)
        self.assertNotIn("bcp_gob_collibra_mock.activos_negocio", nombres)
        self.assertIn("riesgo.exposicion_diaria", nombres)
        self.assertIn("tarjetas_consumos.consumo_diario", nombres)
        self.assertIn("bcp_dev.bcp_gob_otro.z", nombres)
        self.assertIn("Saldos por agencia", nombres)

    def test_evidencia_e_informe_solo_muestran_nombres_logicos(self):
        resultados, _r = self._dependientes()
        datos = motor.evidencia(resultados, {"ambiente": "dev", "repositorio": "r", "pr": 1, "sha": "abc"})
        texto_json = json.dumps(datos, ensure_ascii=False)
        texto_md = informe.markdown(resultados, "eid", "abc")
        self.assertNotIn("catalogo_pruebas", texto_json)
        self.assertNotIn("catalogo_pruebas", texto_md)
        self.assertIn("riesgo.exposicion_diaria", texto_md)


class GeneradorTest(unittest.TestCase):
    def test_cada_tarea_recibe_el_catalogo_del_bundle(self):
        carpeta = ayuda.ESCENARIOS / "a_tabla_nueva" / "base" / "contratos"
        contrato = sorted(carpeta.glob("*.odcs.yaml"))[0]
        datos = parser.cargar_archivo(contrato)[0]
        texto = generador.texto_yaml(datos, "America/Lima")
        # 2 tablas por 3 tareas: cada tarea lleva --catalogo ${var.catalogo}
        self.assertEqual(texto.count("- --catalogo"), 6)
        self.assertEqual(texto.count("- ${var.catalogo}"), 6)


if __name__ == "__main__":
    unittest.main()
