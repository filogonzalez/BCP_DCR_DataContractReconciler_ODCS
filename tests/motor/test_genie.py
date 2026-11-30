"""Espacio de Genie generado desde genie/espacio.yaml: forma de serialized_space, ids, orden y marcadores."""

import contextlib
import copy
import io
import json
import pathlib
import re
import tempfile
import unittest

import yaml

from contratos import cli, genie
from tests.motor import ayuda

RAIZ = ayuda.RAIZ
ID = re.compile(r"^[0-9a-f]{32}$")


def _espec():
    return genie.cargar(RAIZ)


def _espacio():
    return genie.espacio(_espec())


class EspacioTest(unittest.TestCase):
    def test_es_determinista(self):
        self.assertEqual(genie.texto_yaml(_espec()), genie.texto_yaml(_espec()))

    def test_version_y_secciones(self):
        espacio = _espacio()
        self.assertEqual(espacio["version"], 2)
        self.assertIn("sample_questions", espacio["config"])
        self.assertEqual(len(espacio["instructions"]["text_instructions"]), 1)

    def test_ids_hexadecimales_unicos_y_ordenados(self):
        espacio = _espacio()
        preguntas = espacio["config"]["sample_questions"]
        instrucciones = espacio["instructions"]
        grupos = [preguntas, instrucciones["example_question_sqls"], instrucciones["join_specs"],
                  instrucciones["text_instructions"]]
        for grupo in grupos:
            ids = [e["id"] for e in grupo]
            self.assertEqual(ids, sorted(ids))
            for valor in ids:
                self.assertRegex(valor, ID)
        de_instrucciones = [e["id"] for g in grupos[1:] for e in g]
        self.assertEqual(len(set(de_instrucciones)), len(de_instrucciones))

    def test_tablas_ordenadas_con_variables_del_bundle(self):
        tablas = _espacio()["data_sources"]["tables"]
        identificadores = [t["identifier"] for t in tablas]
        self.assertEqual(identificadores, sorted(identificadores))
        self.assertLessEqual(len(tablas), 30)
        for tabla in tablas:
            self.assertTrue(tabla["identifier"].startswith("${var.catalogo}.${var.esquema_gobierno}.v_"))
            columnas = [c["column_name"] for c in tabla.get("column_configs", [])]
            self.assertEqual(columnas, sorted(columnas))

    def test_campos_de_texto_son_listas(self):
        espacio = _espacio()
        for pregunta in espacio["config"]["sample_questions"]:
            self.assertIsInstance(pregunta["question"], list)
        for ejemplo in espacio["instructions"]["example_question_sqls"]:
            self.assertIsInstance(ejemplo["question"], list)
            self.assertIsInstance(ejemplo["sql"], list)
        for tabla in espacio["data_sources"]["tables"]:
            for columna in tabla.get("column_configs", []):
                for campo in ("description", "synonyms"):
                    if campo in columna:
                        self.assertIsInstance(columna[campo], list)

    def test_sql_de_ejemplo_calificado_y_sin_marcadores(self):
        for ejemplo in _espacio()["instructions"]["example_question_sqls"]:
            sql = "".join(ejemplo["sql"])
            self.assertNotIn("{catalogo}", sql)
            self.assertNotIn("{esquema_gobierno}", sql)
            self.assertIn("${var.catalogo}.${var.esquema_gobierno}.v_", sql)

    def test_union_con_etiqueta_de_relacion(self):
        union = _espacio()["instructions"]["join_specs"][0]
        self.assertEqual(len(union["sql"]), 2)
        self.assertTrue(union["sql"][1].startswith("--rt=FROM_RELATIONSHIP_TYPE_"))

    def test_instrucciones_breves(self):
        texto = "".join(_espacio()["instructions"]["text_instructions"][0]["content"])
        self.assertLess(len(texto), 2000)
        self.assertIn("## Instructions you must follow when providing summaries", texto)

    def test_recurso_del_bundle(self):
        doc = yaml.safe_load(genie.texto_yaml(_espec()))
        recurso = doc["resources"]["genie_spaces"][genie.CLAVE]
        self.assertEqual(recurso["warehouse_id"], "${var.warehouse_id}")
        self.assertEqual(recurso["parent_path"], "${var.carpeta_raiz}/tableros")
        self.assertIsInstance(recurso["serialized_space"], dict)
        json.dumps(recurso["serialized_space"])

    def test_el_tablero_enlaza_este_espacio(self):
        tablero = json.loads((RAIZ / "dashboards" / "contratos_datos.lvdash.json").read_text(encoding="utf-8"))
        enlace = tablero["uiSettings"]["genieSpace"]
        self.assertTrue(enlace["isEnabled"])
        self.assertEqual(enlace["overrideId"], "${resources.genie_spaces." + genie.CLAVE + ".id}")


class ValidacionTest(unittest.TestCase):
    def test_vista_sin_marcadores_es_error(self):
        espec = copy.deepcopy(_espec())
        espec["sql_ejemplo"][0]["sql"] = "SELECT 1 FROM v_ejecuciones"
        with self.assertRaises(genie.ErrorGenie):
            genie.espacio(espec)

    def test_vista_fuera_del_espacio_es_error(self):
        espec = copy.deepcopy(_espec())
        espec["sql_ejemplo"][0]["sql"] = "SELECT 1 FROM {catalogo}.{esquema_gobierno}.v_inexistente"
        with self.assertRaises(genie.ErrorGenie):
            genie.espacio(espec)

    def test_origen_sin_marcadores_es_error(self):
        espec = copy.deepcopy(_espec())
        espec["origen"] = {"catalogo": "catalogo_fijo", "esquema": "{esquema_gobierno}"}
        with self.assertRaises(genie.ErrorGenie):
            genie.espacio(espec)

    def test_pregunta_repetida_es_error(self):
        espec = copy.deepcopy(_espec())
        espec["preguntas_ejemplo"].append(espec["preguntas_ejemplo"][0])
        with self.assertRaises(genie.ErrorGenie):
            genie.espacio(espec)

    def test_union_con_relacion_desconocida_es_error(self):
        espec = copy.deepcopy(_espec())
        espec["uniones"][0]["relacion"] = "MUCHOS"
        with self.assertRaises(genie.ErrorGenie):
            genie.espacio(espec)


class GenerarTest(unittest.TestCase):
    def test_generar_escribe_el_espacio(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as raiz:
            ayuda.raiz_temporal(raiz, con_genie=True)
            with contextlib.redirect_stdout(io.StringIO()) as salida:
                codigo = cli.main(["--raiz", raiz, "--sin-databricks", "generar", "--salida", tmp])
            nombres = sorted(p.name for p in pathlib.Path(tmp).iterdir())
        self.assertEqual(codigo, 0)
        self.assertIn(genie.ARCHIVO, nombres)
        self.assertIn(genie.ARCHIVO, salida.getvalue())

    def test_sin_especificacion_no_escribe_nada(self):
        with tempfile.TemporaryDirectory() as raiz, tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(genie.generar(raiz, pathlib.Path(tmp)))


if __name__ == "__main__":
    unittest.main()
