import copy
import unittest

import yaml

from contratos import parser, politica
from contratos.adaptadores.falsos import CatalogoFalso, GruposFalsos, IAFalsa, LinajeFalso
from contratos.reglas import ContextoCambio, clasificacion, compatibilidad, duplicados, esquema, impacto
from contratos.reglas import insumos, seguridad
from tests.motor import ayuda

PRODUCTO = ayuda.RAIZ / "contratos" / "cuentas_saldos.odcs.yaml"


def _contrato(datos=None):
    if datos is None:
        return parser.cargar_archivo(PRODUCTO)[0]
    return parser.cargar_texto(yaml.safe_dump(datos, sort_keys=False, allow_unicode=True))[0]


def _datos_base():
    return yaml.safe_load(PRODUCTO.read_text(encoding="utf-8"))


def _politicas():
    return politica.cargar_politicas(ayuda.RAIZ / "politicas")


def _ctx(head, base=None, contratos=None, uc=None, linaje=None, grupos=None, ia=None, errores=None):
    contratos = dict(contratos or {})
    contratos[str(head.id)] = head
    return ContextoCambio(contexto=ayuda.contexto(), contrato=head, base=base, contratos=contratos,
                          politicas=_politicas(), uc=uc, linaje=linaje, grupos=grupos, ia=ia,
                          errores_esquema=errores or [])


UC_BASE = {
    "catalogo_pruebas.bcp_dev_core.movimiento_core": {"etiquetas": {"bcp_frecuencia": "diaria"}},
    "catalogo_pruebas.bcp_dev_core.cuentas": {"etiquetas": {"bcp_frecuencia": "diaria"}},
    "catalogo_pruebas.bcp_dev_core.movimiento_intradia": {"etiquetas": {"bcp_frecuencia": "horaria"}},
}


class CompletitudTest(unittest.TestCase):
    def test_contrato_completo_cumple(self):
        h = esquema.completitud(_ctx(_contrato()))[0]
        self.assertEqual(h.estado, "ok")
        n = h.detalle["total"]
        self.assertEqual(h.mensaje, str(n) + " de " + str(n) + " atributos obligatorios")

    def test_falta_el_responsable_bloquea_con_b01(self):
        datos = _datos_base()
        datos["team"]["members"] = [m for m in datos["team"]["members"] if m["role"] != "owner"]
        h = esquema.completitud(_ctx(_contrato(datos)))[0]
        self.assertEqual((h.estado, h.codigo), ("falla", "B01"))
        self.assertIn("team.members[role=owner]", h.mensaje)

    def test_columna_sin_clasificacion_bloquea(self):
        datos = _datos_base()
        del datos["schema"][0]["properties"][0]["classification"]
        h = esquema.completitud(_ctx(_contrato(datos)))[0]
        self.assertEqual(h.codigo, "B01")
        self.assertIn("columna saldo_diario.fecha classification", h.mensaje)


class EsquemaTest(unittest.TestCase):
    def test_errores_de_esquema_son_b01(self):
        h = esquema.esquema_odcs(_ctx(_contrato(), errores=["raiz: falta la propiedad requerida apiVersion"]))[0]
        self.assertEqual((h.estado, h.codigo), ("falla", "B01"))


class CompatibilidadTest(unittest.TestCase):
    def _cambio(self, mutar):
        base = _contrato()
        datos = _datos_base()
        mutar(datos)
        head = _contrato(datos)
        ctx = _ctx(head, base=base)
        compatibilidad.evaluar(ctx)
        return ctx

    def test_quitar_columna_es_incompatible(self):
        def mutar(d):
            d["schema"][0]["properties"] = [c for c in d["schema"][0]["properties"] if c["name"] != "moneda"]
        ctx = self._cambio(mutar)
        self.assertIn("cambio_incompatible", ctx.disparadores)
        self.assertNotIn("cambio_aditivo", ctx.disparadores)

    def test_cambiar_tipo_es_incompatible(self):
        def mutar(d):
            d["schema"][0]["properties"][4]["physicalType"] = "DECIMAL(20,2)"
        self.assertIn("cambio_incompatible", self._cambio(mutar).disparadores)

    def test_columna_pasa_a_requerida_es_incompatible(self):
        def mutar(d):
            d["schema"][0]["properties"][2]["required"] = True
        self.assertIn("cambio_incompatible", self._cambio(mutar).disparadores)

    def test_columna_nueva_es_aditiva_y_marca_tabla_cambiada(self):
        def mutar(d):
            d["schema"][0]["properties"].append({"name": "x", "physicalType": "STRING", "logicalType": "string",
                                                 "description": "x", "classification": "interno"})
        ctx = self._cambio(mutar)
        self.assertNotIn("cambio_incompatible", ctx.disparadores)
        self.assertIn("cambio_aditivo", ctx.disparadores)
        self.assertEqual(ctx.tablas_cambiadas, {"saldo_diario"})

    def test_cambio_de_frecuencia_e_insumos_se_detecta(self):
        def mutar(d):
            props = d["schema"][0]["customProperties"]
            for p in props:
                if p["property"] == "bcp.frecuencia":
                    p["value"] = "cada_4_horas"
                if p["property"] == "bcp.insumos":
                    p["value"] = ["core.movimiento_intradia"]
        ctx = self._cambio(mutar)
        self.assertIn("cambia.frecuencia", ctx.disparadores)
        self.assertIn("cambia.insumos", ctx.disparadores)

    def test_cambio_de_clasificacion_y_mascara(self):
        def mutar(d):
            d["schema"][0]["properties"][4]["classification"] = "restringido"
        self.assertIn("cambia.clasificacion", self._cambio(mutar).disparadores)

    def test_contrato_nuevo_publica_a_nuevos_consumidores(self):
        ctx = _ctx(_contrato())
        compatibilidad.evaluar(ctx)
        self.assertIn("publica_a_nuevos_consumidores", ctx.disparadores)

    def test_version_sin_subir_es_advertencia(self):
        base = _contrato()
        datos = _datos_base()
        datos["schema"][0]["properties"].append({"name": "x", "physicalType": "STRING", "logicalType": "string",
                                                 "description": "x", "classification": "interno"})
        h = compatibilidad.evaluar(_ctx(_contrato(datos), base=base))[0]
        self.assertEqual(h.estado, "advertencia")


class InsumosTest(unittest.TestCase):
    def test_insumo_que_no_existe_bloquea_con_b02(self):
        ctx = _ctx(_contrato(), uc=CatalogoFalso(tablas={}))
        h = insumos.evaluar_insumos(ctx)[0]
        self.assertEqual((h.estado, h.codigo), ("falla", "B02"))

    def test_insumo_existente_en_uc_pasa(self):
        ctx = _ctx(_contrato(), uc=CatalogoFalso(tablas=UC_BASE))
        self.assertEqual(insumos.evaluar_insumos(ctx)[0].estado, "ok")

    def test_sin_catalogo_es_omitida(self):
        h = insumos.evaluar_insumos(_ctx(_contrato()))[0]
        self.assertEqual(h.estado, "omitida")


class FrecuenciaTest(unittest.TestCase):
    def test_tabla_mas_lenta_que_insumo_bloquea_b03(self):
        datos = _datos_base()
        props = datos["schema"][0]["customProperties"]
        for p in props:
            if p["property"] == "bcp.frecuencia":
                p["value"] = "cada_4_horas"
        ctx = _ctx(_contrato(datos), uc=CatalogoFalso(tablas=UC_BASE))
        h = insumos.evaluar_frecuencia(ctx)[0]
        self.assertEqual((h.estado, h.codigo), ("falla", "B03"))
        self.assertIn("una vez al día", h.mensaje)

    def test_tabla_mas_rapida_que_insumo_pasa(self):
        datos = _datos_base()
        for p in datos["schema"][0]["customProperties"]:
            if p["property"] == "bcp.insumos":
                p["value"] = ["core.movimiento_intradia"]
        ctx = _ctx(_contrato(datos), uc=CatalogoFalso(tablas=UC_BASE))
        self.assertEqual(insumos.evaluar_frecuencia(ctx)[0].estado, "ok")

    def test_frecuencia_del_insumo_sale_de_su_contrato_si_existe(self):
        # saldo_diario es insumo de saldo_prom_mensual y tiene contrato: su frecuencia manda sobre la etiqueta.
        ctx = _ctx(_contrato(), uc=CatalogoFalso(tablas=UC_BASE))
        minutos, etiqueta, origen = ctx.frecuencia_de("catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_diario")
        self.assertEqual((minutos, etiqueta), (1440, "diaria"))
        self.assertTrue(origen.startswith("contrato"))


class SeguridadTest(unittest.TestCase):
    def _con_clase(self, clase):
        datos = _datos_base()
        datos["schema"][0]["properties"].append({"name": "email_titular", "physicalType": "STRING",
                                                 "logicalType": "string", "description": "Correo.",
                                                 "classification": clase})
        return _ctx(_contrato(datos), grupos=GruposFalsos(["gr_cuentas_saldos_lectura"]))

    def test_dato_personal_interno_bloquea_b04(self):
        h = seguridad.evaluar(self._con_clase("interno"))[0]
        self.assertEqual((h.estado, h.codigo), ("falla", "B04"))

    def test_dato_personal_confidencial_pasa(self):
        self.assertEqual(seguridad.evaluar(self._con_clase("confidencial"))[0].estado, "ok")

    def test_grupo_ausente_es_advertencia_no_bloqueo(self):
        ctx = _ctx(_contrato(), grupos=GruposFalsos([]))
        h = seguridad.evaluar(ctx)[0]
        self.assertEqual(h.estado, "advertencia")
        self.assertIsNone(h.codigo)
        self.assertIn("gr_cuentas_saldos_lectura", h.mensaje)


class ImpactoTest(unittest.TestCase):
    """Usa los contratos reales del escenario b1 (base v1.4.0, cambio v1.5.0 con frecuencia cambiada)."""

    def _ctx_impacto(self, linaje_filas):
        carpeta = ayuda.ESCENARIOS / "b1_frecuencia_bloqueada"
        base = parser.cargar_archivo(carpeta / "base" / "contratos" / "cuentas_saldos.odcs.yaml")[0]
        head = parser.cargar_archivo(carpeta / "cambio" / "contratos" / "cuentas_saldos.odcs.yaml")[0]
        ctx = _ctx(head, base=base, uc=CatalogoFalso(tablas=UC_BASE),
                   linaje=LinajeFalso(linaje_filas) if linaje_filas is not None else None,
                   contratos={"cuentas_saldos": head})
        compatibilidad.evaluar(ctx)
        return ctx

    def _fila(self, destino, tipo, nombre=None, entidad_id="1"):
        return {"source_table_full_name": "catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_diario",
                "target_table_full_name": destino, "entity_type": tipo, "entity_id": entidad_id,
                "entity_nombre": nombre}

    def test_deduplica_y_excluye_ruido(self):
        filas = [
            self._fila("catalogo_pruebas.bcp_dev_riesgo.exposicion_diaria", "JOB", entidad_id="101"),
            self._fila("catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_prom_mensual", "JOB", entidad_id="102"),
            self._fila("catalogo_pruebas.bcp_gob_gobierno.calidad_resultados", "JOB", entidad_id="103"),
            self._fila(None, "DBSQL_QUERY", entidad_id="q"),
            self._fila("catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_diario", "NOTEBOOK", entidad_id="n"),
            self._fila(None, "DASHBOARD_V3", nombre="Saldos por agencia", entidad_id="d1"),
        ]
        ctx = self._ctx_impacto(filas)
        impacto.evaluar(ctx)
        nombres = sorted(d["nombre"] for d in ctx.dependientes)
        self.assertEqual(nombres, sorted(["Saldos por agencia", "cuentas_saldos.saldo_prom_mensual",
                                          "riesgo.exposicion_diaria"]))
        via = {d["nombre"]: d["via"] for d in ctx.dependientes}
        self.assertEqual(via["cuentas_saldos.saldo_prom_mensual"], "contrato")
        self.assertIn("dependientes_afectados", ctx.disparadores)

    def test_sin_linaje_usa_solo_contratos_y_avisa(self):
        ctx = self._ctx_impacto(None)
        h = impacto.evaluar(ctx)[0]
        self.assertIn("linaje no disponible", h.mensaje)
        self.assertEqual([(d["nombre"], d["via"]) for d in ctx.dependientes],
                         [("cuentas_saldos.saldo_prom_mensual", "contrato")])

    def test_tabla_sin_cambio_no_tiene_impacto(self):
        ctx = _ctx(_contrato())
        self.assertEqual(impacto.evaluar(ctx)[0].mensaje, "Ninguna tabla existente cambio su definicion")
        self.assertEqual(ctx.dependientes, [])


class DuplicadosTest(unittest.TestCase):
    def test_similitud_identica_supera_el_umbral(self):
        t = _contrato().tabla("saldo_diario")
        s = duplicados.similitud(t, _contrato(), t, _contrato())
        # Los pesos del INTERFAZ suman 1.10 (0.30+0.20+0.35+0.15+0.10): el puntaje crudo llega a 1.10.
        self.assertGreaterEqual(s, 0.40)
        self.assertLessEqual(s, 1.10)

    def test_similitud_es_simetrica(self):
        a = _contrato().tabla("saldo_diario")
        b = _contrato().tabla("movimiento_diario")
        c = _contrato()
        self.assertEqual(duplicados.similitud(a, c, b, c), duplicados.similitud(b, c, a, c))

    def test_tabla_derivada_de_su_insumo_no_es_duplicado(self):
        datos = _datos_base()
        nueva = copy.deepcopy(datos["schema"][0])
        nueva["name"] = nueva["physicalName"] = "saldo_copia"
        for p in nueva["customProperties"]:
            if p["property"] == "bcp.insumos":
                p["value"] = ["cuentas_saldos.saldo_diario"]
        datos["schema"].append(nueva)
        head = _contrato(datos)
        ctx = _ctx(head, base=_contrato(), ia=IAFalsa(0.9))
        compatibilidad.evaluar(ctx)
        h = [x for x in duplicados.evaluar(ctx) if "saldo_copia" in x.mensaje][0]
        self.assertIn("no es un duplicado", h.mensaje)
        self.assertNotIn("posible_duplicado", ctx.disparadores)

    def test_zona_gris_sin_ia_queda_omitida(self):
        datos = _datos_base()
        datos["schema"].append({"name": "posicion_cuentas_dia", "physicalName": "posicion_cuentas_dia",
                                "logicalType": "object", "description": "Posicion.",
                                "customProperties": [{"property": "bcp.modulo", "value": "ahorros"},
                                                     {"property": "bcp.frecuencia", "value": "diaria"},
                                                     {"property": "bcp.horario", "value": "06:20"},
                                                     {"property": "bcp.insumos", "value": ["core.movimiento_core"]},
                                                     {"property": "bcp.transformacion",
                                                      "value": "transformaciones/cuentas_saldos/x.sql"}],
                                "properties": [{"name": "monto_final", "physicalType": "DECIMAL(18,2)",
                                                "logicalType": "number", "description": "m",
                                                "classification": "confidencial"}]})
        ctx = _ctx(_contrato(datos), base=_contrato())
        compatibilidad.evaluar(ctx)
        hallazgos = duplicados.evaluar(ctx)
        self.assertTrue(any(h.estado == "omitida" for h in hallazgos), [h.mensaje for h in hallazgos])


class ClasificacionIATest(unittest.TestCase):
    def test_coincidencia_no_genera_evidencia(self):
        uc = CatalogoFalso(clasificacion={"catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_diario.cuenta_id": "class.bank_account_number"})
        h = clasificacion.evaluar(_ctx(_contrato(), uc=uc))[0]
        self.assertEqual(h.estado, "ok")
        self.assertFalse(h.es_evidencia_ia)

    def test_discrepancia_es_evidencia_sin_bloqueo(self):
        uc = CatalogoFalso(clasificacion={"catalogo_pruebas.bcp_dev_cuentas_saldos.saldo_diario.agencia_id": "class.email_address"})
        h = clasificacion.evaluar(_ctx(_contrato(), uc=uc))[0]
        self.assertEqual(h.estado, "advertencia")
        self.assertTrue(h.es_evidencia_ia)
        self.assertIsNone(h.codigo)

    def test_sin_catalogo_es_omitida(self):
        self.assertEqual(clasificacion.evaluar(_ctx(_contrato()))[0].estado, "omitida")


if __name__ == "__main__":
    unittest.main()


class IARealTest(unittest.TestCase):
    """El adaptador real apaga la IA ante el primer fallo y no propaga la excepcion."""

    def test_fallo_de_ai_similarity_devuelve_none_y_apaga(self):
        from contratos.adaptadores.ia import IA

        class EjecutorQueFalla:
            llamadas = 0

            def ejecutar(self, sql, parametros=None):
                EjecutorQueFalla.llamadas += 1
                raise RuntimeError("PERMISSION_DENIED")

        ia = IA(EjecutorQueFalla())
        with self.assertLogs("contratos.adaptadores.ia", level="WARNING"):
            self.assertIsNone(ia.similitud("a", "b"))
        self.assertFalse(ia.disponible)
        self.assertIsNone(ia.similitud("a", "b"))
        self.assertEqual(EjecutorQueFalla.llamadas, 1)

    def test_puntaje_valido(self):
        from contratos.adaptadores.ia import IA

        class Ejecutor:
            def ejecutar(self, sql, parametros=None):
                return [{"puntaje": "0.83"}]

        self.assertAlmostEqual(IA(Ejecutor()).similitud("a", "b"), 0.83)


class GruposRealTest(unittest.TestCase):
    def test_fallo_al_listar_grupos_devuelve_none(self):
        from contratos.adaptadores.grupos import Grupos

        class Cliente:
            class groups:
                @staticmethod
                def list(attributes=None):
                    raise RuntimeError("PERMISSION_DENIED")

        with self.assertLogs("contratos.adaptadores.grupos", level="WARNING"):
            self.assertIsNone(Grupos(Cliente()).existe("gr_x"))


class LinajeRealTableroTest(unittest.TestCase):
    """nombre_tablero: nombre visible, borrado o en papelera como None, error de permisos conserva el id."""

    def _linaje(self, respuesta):
        from contratos.adaptadores.linaje import Linaje

        class Lakeview:
            llamadas = 0

            def get(self, dashboard_id):
                Lakeview.llamadas += 1
                if isinstance(respuesta, Exception):
                    raise respuesta
                return respuesta

        class Cliente:
            lakeview = Lakeview()

        return Linaje(None, cliente=Cliente()), Lakeview

    def test_nombre_visible_y_cache(self):
        import types
        linaje, api = self._linaje(types.SimpleNamespace(display_name="[dev] Saldos por agencia", lifecycle_state="ACTIVE"))
        self.assertEqual(linaje.nombre_tablero("01abc"), "[dev] Saldos por agencia")
        self.assertEqual(linaje.nombre_tablero("01abc"), "[dev] Saldos por agencia")
        self.assertEqual(api.llamadas, 1)

    def test_papelera_y_borrado_son_none(self):
        import types
        linaje, _ = self._linaje(types.SimpleNamespace(display_name="x", lifecycle_state="TRASHED"))
        self.assertIsNone(linaje.nombre_tablero("01abc"))

        class NotFound(Exception):
            pass

        linaje, _ = self._linaje(NotFound("no existe"))
        self.assertIsNone(linaje.nombre_tablero("01abc"))

    def test_sin_permiso_conserva_el_id(self):
        class PermissionDenied(Exception):
            pass

        linaje, _ = self._linaje(PermissionDenied("sin permiso"))
        with self.assertLogs("contratos.linaje", level="WARNING"):
            self.assertEqual(linaje.nombre_tablero("01abc"), "01abc")
