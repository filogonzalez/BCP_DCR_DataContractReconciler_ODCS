"""Pruebas del Estudio de contratos: plantilla y Excel, revision previa con el motor, flujo de aprobacion,
asistente, entrega a GitHub, salidas y vigilancia. Corren sin red y sin Databricks."""

import datetime
import io
import json
import unittest
import zipfile

import yaml

import ayuda_estudio as ay

from estudio_app import asistente, entrega, flujo, metadatos, plantilla, revision, salidas, vigilancia, xlsx  # noqa: E402

LIMA = vigilancia.LIMA


class XlsxTest(unittest.TestCase):
    def test_ida_y_vuelta(self):
        b = xlsx.escribir([("Hoja", [["a", "b"], ["x & y", 3], ["", "z"]])])
        self.assertEqual(xlsx.leer(b)["Hoja"], [["a", "b"], ["x & y", "3"], ["", "z"]])

    def test_cadenas_compartidas(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("xl/workbook.xml", '<workbook xmlns:r="r"><sheets><sheet name="H" sheetId="1" r:id="rId1"/>'
                                          "</sheets></workbook>")
            z.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="rId1" '
                                                     'Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr("xl/sharedStrings.xml", "<sst><si><t>hola</t></si><si><r><t>mun</t></r><r><t>do</t></r></si></sst>")
            z.writestr("xl/worksheets/sheet1.xml", '<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>'
                                                   '<c r="C1" t="s"><v>1</v></c></row></sheetData></worksheet>')
        self.assertEqual(xlsx.leer(buf.getvalue())["H"], [["hola", "", "mundo"]])

    def test_rechaza_doctype(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("xl/workbook.xml", '<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><workbook/>')
            z.writestr("xl/_rels/workbook.xml.rels", "<Relationships/>")
        with self.assertRaises(ValueError):
            xlsx.leer(buf.getvalue())


class PlantillaTest(unittest.TestCase):
    def test_plantilla_vacia_trae_ejemplo(self):
        contrato, avisos = plantilla.desde_excel(plantilla.plantilla_excel("cuentas_x"))
        self.assertEqual(contrato["id"], "cuentas_x")
        self.assertEqual([t["name"] for t in contrato["schema"]], ["saldo_diario"])
        self.assertEqual(contrato["schema"][0]["properties"][0]["name"], "fecha")
        self.assertIn({"property": "timeOfAvailability", "value": "09:00", "element": "saldo_diario",
                       "driver": "operational", "description": "Lista antes de las 09:00 (America/Lima)"},
                      contrato["slaProperties"])
        self.assertEqual(avisos, [])

    def test_contrato_a_excel_y_de_vuelta(self):
        original = yaml.safe_load((ay.RAIZ_REPO / "tests" / "fixtures" / "contratos" / "cuentas_saldos.odcs.yaml")
                                  .read_text(encoding="utf-8"))
        vuelta, _ = plantilla.desde_excel(plantilla.a_excel(original))
        self.assertEqual(vuelta["id"], original["id"])
        self.assertEqual([t["name"] for t in vuelta["schema"]], [t["name"] for t in original["schema"]])
        self.assertEqual([c["name"] for c in vuelta["schema"][0]["properties"]],
                         [c["name"] for c in original["schema"][0]["properties"]])
        self.assertEqual(len(vuelta["schema"][0]["quality"]), len(original["schema"][0]["quality"]))

    def test_plantilla_yaml_es_odcs(self):
        datos = yaml.safe_load(plantilla.plantilla_yaml("nuevo"))
        self.assertEqual(datos["apiVersion"], "v3.1.0")
        self.assertEqual(datos["id"], "nuevo")


class RevisionTest(unittest.TestCase):
    def _revisar(self, escenario):
        cambio, base, otros = ay.textos_escenario(escenario)
        return revision.revisar(ay.servicios(escenario), cambio, base, otros)

    def test_coincide_con_el_motor_en_los_escenarios(self):
        for escenario in ("a_tabla_nueva", "b1_frecuencia_bloqueada", "b2_insumo_intradia", "onboarding_tarjetas"):
            with self.subTest(escenario=escenario):
                r = self._revisar(escenario)
                esp = ay.esperado(escenario)
                self.assertEqual(r.resultado, esp["resultado"])
                self.assertEqual(r.nivel, esp["nivel"])
                self.assertEqual(r.codigos, esp["codigos"])

    def test_ruta_por_nivel(self):
        self.assertEqual(self._revisar("a_tabla_nueva").ruta, [revision.ROL_HUB])
        self.assertEqual(self._revisar("onboarding_tarjetas").ruta, [revision.ROL_HUB, revision.ROL_CUSTODIO])
        self.assertTrue(self._revisar("b1_frecuencia_bloqueada").bloqueado)

    def test_diferencias_legibles(self):
        r = self._revisar("a_tabla_nueva")
        self.assertTrue(any(d.startswith("Tabla nueva") for d in r.diferencias), r.diferencias)

    def test_yaml_invalido(self):
        r = revision.revisar(ay.servicios(), "a: [1, 2", None, [])
        self.assertFalse(r.valido)
        self.assertTrue(r.bloqueado)

    def test_ida_y_vuelta_dict(self):
        r = self._revisar("a_tabla_nueva")
        self.assertEqual(revision.Revision.desde_dict(r.a_dict()).a_dict(), r.a_dict())


class FlujoTest(unittest.TestCase):
    def setUp(self):
        self.alm = ay.almacen_sqlite()
        self.bid = self.alm.crear_borrador("cuentas_saldos", "1.4.0", "asistente", "id: x\n", "equipo.cuentas")

    def _rev(self, ruta, bloqueado=False):
        return revision.Revision(True, "BLOQUEADO" if bloqueado else "APROBABLE", "BLOQUEADO" if bloqueado else
                                 "NIVEL_1", ruta, codigos=["B03"] if bloqueado else [])

    def test_no_envia_bloqueado(self):
        with self.assertRaises(flujo.ErrorFlujo):
            flujo.enviar(self.alm, self.alm.obtener(self.bid), self._rev([], bloqueado=True), "p", "u")

    def test_hub_aprueba_y_queda_aprobado(self):
        flujo.enviar(self.alm, self.alm.obtener(self.bid), self._rev([revision.ROL_HUB]), "p", "u")
        b = self.alm.obtener(self.bid)
        self.assertEqual(b["estado"], "en_revision")
        with self.assertRaises(flujo.ErrorFlujo):
            flujo.decidir(self.alm, b, revision.ROL_CUSTODIO, "aprobado", "", "c", "u", True)
        self.assertEqual(flujo.decidir(self.alm, b, revision.ROL_HUB, "aprobado", "ok", "h", "u", True), "aprobado")
        self.assertEqual(self.alm.obtener(self.bid)["estado"], "aprobado")

    def test_rechazo_y_nueva_ronda(self):
        ruta = [revision.ROL_HUB, revision.ROL_CUSTODIO]
        flujo.enviar(self.alm, self.alm.obtener(self.bid), self._rev(ruta), "p", "u")
        b = self.alm.obtener(self.bid)
        self.assertEqual(flujo.decidir(self.alm, b, revision.ROL_HUB, "aprobado", "", "h", "u", True), "en_revision")
        with self.assertRaises(flujo.ErrorFlujo):
            flujo.decidir(self.alm, self.alm.obtener(self.bid), revision.ROL_CUSTODIO, "rechazado", "", "c", "u", True)
        self.assertEqual(flujo.decidir(self.alm, self.alm.obtener(self.bid), revision.ROL_CUSTODIO, "rechazado",
                                       "falta clasificar", "c", "u", True), "rechazado")
        flujo.enviar(self.alm, self.alm.obtener(self.bid), self._rev(ruta), "p", "u")
        self.assertEqual(flujo.pendientes(self.alm, self.alm.obtener(self.bid)), ruta)

    def test_subir_version(self):
        self.assertEqual(flujo.subir_version("1.3.0"), "1.4.0")
        self.assertEqual(flujo.subir_version("1.3.2", "parche"), "1.3.3")
        self.assertEqual(flujo.subir_version("1.3.0", "mayor"), "2.0.0")


class AsistenteTest(unittest.TestCase):
    def test_extraer_yaml(self):
        texto = "Listo.\n```yaml\nid: x\nversion: 1.0.0\n```\nMe falta: dominio"
        self.assertEqual(asistente.extraer_yaml(texto), "id: x\nversion: 1.0.0\n")
        self.assertEqual(asistente.sin_bloque(texto), "Listo.\n\nMe falta: dominio")

    def test_repara_una_vez(self):
        respuestas = iter(["Va.\n```yaml\nid: x\n```", "Corregido.\n```yaml\nid: x\nversion: 1.0.0\n```"])
        llamadas = []

        def llamar(mensajes):
            llamadas.append(mensajes)
            return next(respuestas)

        r = asistente.conversar(llamar, [], "Hazlo", "CTX", validar=lambda y: [] if "version" in y else ["falta version"])
        self.assertTrue(r["reparado"])
        self.assertIn("version", r["yaml"])
        self.assertEqual(len(llamadas), 2)
        self.assertEqual(llamadas[0][0]["role"], "system")


class EntregaTest(unittest.TestCase):
    def test_cuerpo_sin_correos(self):
        b = {"contrato_id": "cuentas_saldos", "version": "1.4.0", "borrador_id": "abc123def456"}
        rev = {"resultado": "APROBABLE", "nivel": "NIVEL_1", "ruta": ["hub"], "diferencias": ["Tabla nueva: t"]}
        dec = [{"rol": "hub", "decision": "aprobado", "persona": "hub.productivizacion", "modo_demo": True,
                "comentario": "ok"}]
        texto = entrega.cuerpo_pr(b, rev, dec, revision.ETIQUETA_ROL)
        self.assertNotIn("@", texto)
        self.assertIn("Hub de Productivización", texto)
        self.assertEqual(entrega.nombre_rama("cuentas_saldos", "1.4.0", "abc123def456"),
                         "estudio/cuentas_saldos-v1-4-0-abc123")

    def test_crear_pr_en_orden(self):
        llamadas = []

        class R:
            def __init__(self, codigo, cuerpo):
                self.status_code, self._c, self.text = codigo, cuerpo, json.dumps(cuerpo)

            def json(self):
                return self._c

        class Sesion:
            def request(self, metodo, url, **kw):
                llamadas.append((metodo, url.split("/repos/o/r")[1]))
                if url.endswith("/git/ref/heads/main"):
                    return R(200, {"object": {"sha": "s0"}})
                if "/contents/" in url and metodo == "GET":
                    return R(200, {"sha": "s1"})
                if url.endswith("/pulls") and metodo == "GET":
                    return R(200, [])
                if url.endswith("/pulls") and metodo == "POST":
                    return R(201, {"number": 9, "html_url": "https://github.com/o/r/pull/9"})
                return R(201, {})

        pr = entrega.GitHub("o/r", "t", sesion=Sesion()).crear_pr("contratos/x.odcs.yaml", "id: x\n", "estudio/x",
                                                                  "t", "c", "m")
        self.assertEqual(pr["numero"], 9)
        self.assertEqual([m for m, _ in llamadas], ["GET", "POST", "GET", "PUT", "GET", "POST"])


class SalidasTest(unittest.TestCase):
    def setUp(self):
        self.contrato = yaml.safe_load((ay.RAIZ_REPO / "tests" / "fixtures" / "contratos" / "cuentas_saldos.odcs.yaml")
                                       .read_text(encoding="utf-8"))
        self.contrato.setdefault("slaProperties", []).append(
            {"property": "timeOfAvailability", "value": "09:00", "element": "saldo_diario"})

    def test_ficha_sin_detalles_de_seguridad(self):
        f = salidas.ficha(self.contrato)
        self.assertEqual(f["contrato_id"], "cuentas_saldos")
        self.assertEqual(f["tablas"][0]["disponible_antes_de"], "09:00")
        self.assertNotIn("grupo_lectura", json.dumps(f))

    def test_monitores_y_listing(self):
        mc = yaml.safe_load(salidas.monitores_montecarlo(self.contrato))
        self.assertEqual(mc["montecarlo"]["freshness"][0]["deadline"]["time"], "09:00")
        self.assertTrue(mc["montecarlo"]["custom_sql"])
        self.assertNotIn("${object}", json.dumps(mc))
        listing = json.loads(salidas.listing_marketplace(self.contrato))
        self.assertEqual(listing["share"]["tables"], ["saldo_diario", "movimiento_diario"])


class VigilanciaTest(unittest.TestCase):
    def setUp(self):
        self.contrato = {"id": "c", "version": "1.0.0",
                         "slaProperties": [{"property": "timeOfAvailability", "value": "09:00", "element": "t"}],
                         "schema": [{"name": "t", "customProperties": [{"property": "bcp.frecuencia",
                                                                       "value": "diaria"}]}]}

    def _estado(self, escrituras, ahora):
        res = vigilancia.evaluar(self.contrato, {"t": escrituras}, ahora)
        return {r["regla"]: r["estado"] for r in res}

    def test_a_tiempo(self):
        hoy = datetime.datetime(2026, 12, 7, 8, 30, tzinfo=LIMA)
        self.assertEqual(self._estado([hoy], hoy + datetime.timedelta(hours=2))["disponibilidad"], "cumple")

    def test_sin_carga_despues_de_la_hora(self):
        ahora = datetime.datetime(2026, 12, 7, 10, 0, tzinfo=LIMA)
        ayer = ahora - datetime.timedelta(days=1)
        estados = self._estado([ayer], ahora)
        self.assertEqual(estados["disponibilidad"], "incumple")
        self.assertEqual(estados["frescura"], "cumple")

    def test_pendiente_antes_de_la_hora(self):
        ahora = datetime.datetime(2026, 12, 7, 8, 0, tzinfo=LIMA)
        self.assertEqual(self._estado([], ahora)["disponibilidad"], "pendiente")

    def test_tarde(self):
        carga = datetime.datetime(2026, 12, 7, 9, 30, tzinfo=LIMA)
        self.assertEqual(self._estado([carga], carga + datetime.timedelta(minutes=5))["disponibilidad"], "incumple")

    def test_resumen(self):
        self.assertEqual(vigilancia.resumen([{"estado": "cumple"}, {"estado": "incumple"}]), "incumple")
        self.assertEqual(vigilancia.resumen([]), "sin_reglas")


class MetadatosTest(unittest.TestCase):
    def test_esqueleto_con_collibra(self):
        tablas = [{"tabla": "saldo_diario", "comentario": "Saldo",
                   "columnas": [{"name": "cuenta_id", "type_text": "STRING", "comment": "", "nullable": False},
                                {"name": "saldo", "type_text": "DECIMAL(18,2)", "comment": "Saldo", "nullable": True}]}]
        activos = [{"producto": "cuentas_saldos", "tabla": "saldo_diario", "columna": None, "dominio": "banca_personas",
                    "responsable": "equipo.cuentas", "steward": "steward.bp", "descripcion_negocio": "Saldos"},
                   {"producto": "cuentas_saldos", "tabla": "saldo_diario", "columna": "cuenta_id",
                    "clasificacion": "confidencial"}]
        c, faltantes = metadatos.esqueleto("cuentas_saldos", "cuentas_saldos", tablas, activos)
        self.assertEqual(c["domain"], "banca_personas")
        self.assertEqual(c["team"]["members"][0], {"username": "equipo.cuentas", "role": "owner"})
        cols = c["schema"][0]["properties"]
        self.assertEqual(cols[0]["classification"], "confidencial")
        self.assertTrue(cols[0]["required"])
        self.assertEqual(cols[1]["logicalType"], "number")
        self.assertEqual(faltantes, [])


class MigracionesTest(unittest.TestCase):
    def test_orden(self):
        from lakebase.migrations import aplicar
        self.assertEqual([p.stem for p in aplicar.pendientes(set())][:1], ["0001_inicial"])
        self.assertEqual(aplicar.pendientes({"0001_inicial"}), [])


if __name__ == "__main__":
    unittest.main()


class ConfigVolumenTest(unittest.TestCase):
    """La plataforma inyecta el recurso Volume como ruta (/Volumes/c/e/v); los jobs reciben c.e.v."""

    def _con(self, valor):
        import os
        from unittest import mock
        from estudio_app import config
        entorno = {"ESTUDIO_VOLUMEN": valor}
        with mock.patch.dict(os.environ, entorno, clear=False):
            os.environ.pop("BCP_CATALOGO", None)
            return config.volumen_nombre(), config.volumen_ruta(), config.catalogo()

    def test_ruta_inyectada_por_la_plataforma(self):
        self.assertEqual(self._con("/Volumes/cat_x/bcp_gob_gobierno/archivos_estudio"),
                         ("cat_x.bcp_gob_gobierno.archivos_estudio", "/Volumes/cat_x/bcp_gob_gobierno/archivos_estudio",
                          "cat_x"))

    def test_nombre_con_puntos(self):
        self.assertEqual(self._con("cat_x.bcp_gob_gobierno.archivos_estudio")[1],
                         "/Volumes/cat_x/bcp_gob_gobierno/archivos_estudio")

    def test_valor_invalido(self):
        from estudio_app import config
        for malo in ("", "/Volumes/solo/dos", "a.b"):
            with self.subTest(valor=malo):
                with self.assertRaises(RuntimeError):
                    self._con(malo)
                self.assertTrue(config)
