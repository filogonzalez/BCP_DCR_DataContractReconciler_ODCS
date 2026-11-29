"""Una prueba por carpeta de tests/escenarios: cada clave de esperado.json se verifica contra el motor offline."""

import json
import unittest

from tests.motor import ayuda


def _resumen(resultados):
    codigos = sorted({c for r in resultados for c in r.codigos})
    dependientes = sum(len(r.dependientes) for r in resultados)
    disparadores = {d for r in resultados for d in r.disparadores}
    evidencia_ia = any(r.evidencia_ia for r in resultados)
    resultado = "BLOQUEADO" if any(r.resultado == "BLOQUEADO" for r in resultados) else "APROBABLE"
    niveles = [r.nivel for r in resultados]
    orden = {"NIVEL_1": 1, "NIVEL_2": 2, "NIVEL_3": 3, "BLOQUEADO": 4}
    nivel = max(niveles, key=lambda n: orden[n]) if niveles else "NIVEL_1"
    return {"resultado": resultado, "nivel": nivel, "codigos": codigos, "dependientes": dependientes,
            "disparadores": disparadores, "evidencia_ia": evidencia_ia}


def _prueba(nombre):
    def prueba(self):
        carpeta = ayuda.ESCENARIOS / nombre
        esperado = json.loads((carpeta / "esperado.json").read_text(encoding="utf-8"))
        real = _resumen(ayuda.validar_escenario(nombre))
        self.assertEqual(real["resultado"], esperado["resultado"], nombre)
        self.assertEqual(real["nivel"], esperado["nivel"], nombre)
        self.assertEqual(real["codigos"], sorted(esperado["codigos"]), nombre)
        self.assertEqual(real["dependientes"], esperado["dependientes"], nombre)
        for disparador in esperado["disparadores_incluye"]:
            self.assertIn(disparador, real["disparadores"], nombre)
        for disparador in esperado["disparadores_excluye"]:
            self.assertNotIn(disparador, real["disparadores"], nombre)
        self.assertEqual(real["evidencia_ia"], esperado["evidencia_ia"], nombre)
    return prueba


class EscenariosTest(unittest.TestCase):
    pass


for _nombre in sorted(p.name for p in ayuda.ESCENARIOS.iterdir() if (p / "esperado.json").is_file()):
    setattr(EscenariosTest, "test_" + _nombre, _prueba(_nombre))


if __name__ == "__main__":
    unittest.main()
