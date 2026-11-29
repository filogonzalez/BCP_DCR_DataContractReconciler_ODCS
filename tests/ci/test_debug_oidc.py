import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import base64
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import debug_oidc as mod

SECRETO = "eyJ.token.secreto-no-imprimir"


def jwt_sintetico(reclamos):
    def b64(datos):
        return base64.urlsafe_b64encode(json.dumps(datos).encode()).decode().rstrip("=")
    return b64({"alg": "RS256"}) + "." + b64(reclamos) + ".firma"


class DebugOidcTest(unittest.TestCase):
    def test_decodifica_reclamos_sin_relleno(self):
        token = jwt_sintetico({"sub": "repo:dueno/repo-prueba:environment:dev", "aud": "x", "iss": "iss"})
        reclamos = mod.decodificar_jwt(token)
        self.assertEqual(reclamos["sub"], "repo:dueno/repo-prueba:environment:dev")

    def test_token_mal_formado(self):
        with self.assertRaises(ValueError):
            mod.decodificar_jwt("no-es-jwt")

    def test_oculta_valores_del_espacio_de_trabajo(self):
        visibles = dict(mod.reclamos_visibles({
            "sub": "repo:dueno/repo-prueba:ref:refs/heads/main",
            "aud": "https://adb-1.azuredatabricks.net",
            "iss": "https://token.actions.githubusercontent.com",
        }))
        self.assertEqual(visibles["aud"], mod.MARCA_OCULTA)
        self.assertEqual(visibles["iss"], "https://token.actions.githubusercontent.com")
        self.assertEqual(mod.redactar(None), "(ausente)")
        self.assertEqual(mod.redactar(["a", "b"]), "a,b")

    def test_url_con_audiencia(self):
        self.assertEqual(mod.url_con_audiencia("https://x/?v=2", ""), "https://x/?v=2")
        self.assertEqual(mod.url_con_audiencia("https://x/?v=2", "api://a b"), "https://x/?v=2&audience=api%3A%2F%2Fa+b")

    def test_salida_nunca_contiene_el_token(self):
        entorno = {"ACTIONS_ID_TOKEN_REQUEST_URL": "https://ej/?v=2", "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "p"}
        with mock.patch.dict(os.environ, entorno, clear=True), \
                mock.patch.object(mod, "solicitar_token", return_value=jwt_sintetico({"sub": "s", "iss": "i"})), \
                redirect_stdout(io.StringIO()) as salida:
            codigo = mod._principal()
        self.assertEqual(codigo, 0)
        texto = salida.getvalue()
        self.assertEqual(sorted(linea.split(":")[0] for linea in texto.splitlines()), ["aud", "iss", "sub"])
        self.assertNotIn(SECRETO, texto)
        self.assertNotIn(".firma", texto)

    def test_sin_entorno_oidc_sale_con_error(self):
        with mock.patch.dict(os.environ, {}, clear=True), redirect_stderr(io.StringIO()):
            self.assertEqual(mod._principal(), 2)


if __name__ == "__main__":
    unittest.main()
