import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import os
import unittest

import politica

RAIZ_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class PoliticaTest(unittest.TestCase):
    def test_subconjunto_yaml_con_comentarios_listas_y_anidados(self):
        texto = """
# comentario completo
permitir_autoaprobacion: true   # comentario al final
roles:
  responsable_producto:
    cuentas_saldos: [ana, \"luis\"]
  coe: [carla]
niveles:
  NIVEL_2:
    - carla
    - \"gob\"
numero: 3
vacio:
"""
        datos = politica.cargar(texto)
        self.assertIs(datos["permitir_autoaprobacion"], True)
        self.assertEqual(datos["roles"]["responsable_producto"]["cuentas_saldos"], ["ana", "luis"])
        self.assertEqual(datos["roles"]["coe"], ["carla"])
        self.assertEqual(datos["niveles"]["NIVEL_2"], ["carla", "gob"])
        self.assertEqual(datos["numero"], 3)
        self.assertIsNone(datos["vacio"])

    def test_archivo_real_del_repositorio(self):
        datos = politica.cargar_archivo(os.path.join(RAIZ_REPO, "politicas", "aprobadores.yaml"))
        self.assertTrue(politica.permitir_autoaprobacion(datos))
        self.assertEqual(politica.usuarios_rol(datos, "coe"), ["filogonzalez"])
        self.assertEqual(politica.usuarios_rol(datos, "responsable_producto", "cuentas_saldos"), ["filogonzalez"])
        self.assertEqual(politica.roles_del_nivel(datos, "NIVEL_3"), ["coe", "gobierno"])
        self.assertEqual(politica.usuarios_promocion(datos), ["filogonzalez"])

    def test_usuarios_rol_desconocido_y_producto_obligatorio(self):
        datos = politica.cargar("roles:\n  responsable_producto:\n    p1: [a]\n  coe: [b]\n")
        self.assertIsNone(politica.usuarios_rol(datos, "rol_que_no_existe"))
        self.assertIsNone(politica.usuarios_rol(datos, "responsable_producto"))
        self.assertEqual(politica.usuarios_rol(datos, "responsable_producto", "otro"), [])

    def test_construcciones_no_soportadas_fallan(self):
        with self.assertRaises(ValueError):
            politica.cargar("clave: |\n  texto\n")
        with self.assertRaises(ValueError):
            politica.cargar("a: 1\n\tb: 2\n")
        with self.assertRaises(ValueError):
            politica.cargar("linea sin dos puntos\n")

    def test_sin_contenido_devuelve_vacio(self):
        self.assertEqual(politica.cargar("# solo comentarios\n"), {})


if __name__ == "__main__":
    unittest.main()
